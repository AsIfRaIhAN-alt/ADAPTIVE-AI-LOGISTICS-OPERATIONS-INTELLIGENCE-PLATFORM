from datetime import date
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import requires, user_has
from inventory.models import Item, Supplier, Transaction

from . import services
from .ml import personalization
from .ml.registry import train_and_save
from .models import AlertDismissal, Decision, ItemMemory, PurchaseOrder, Recommendation


def _org(request):
    return request.user.profile.organization


class DashboardView(APIView):
    permission_classes = [requires("dashboard")]

    def get(self, request):
        return Response(services.dashboard(_org(request)))


class ForecastView(APIView):
    """Demand (FR9) and price forecasts for every item, or one item with ?item=."""

    permission_classes = [requires("forecast")]

    def get(self, request):
        data = services.forecasts(_org(request))
        item = request.query_params.get("item")
        if item:
            data["items"] = [i for i in data["items"] if str(i["id"]) == item]
            if not data["items"]:
                return Response({"detail": "Item not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(data)


class RecommendationView(APIView):
    """Purchase plan: quantity, timing, supplier and reasoning (FR6, FR11, NFR6)."""

    permission_classes = [requires("recommendations")]

    def get(self, request):
        return Response(services.purchase_plan(_org(request)))


class SupplierComparisonView(APIView):
    permission_classes = [requires("recommendations")]

    def get(self, request, item_id):
        if not Item.objects.filter(organization=_org(request), pk=item_id).exists():
            return Response({"detail": "Item not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(services.supplier_comparison(_org(request), item_id))


class DecisionInput(serializers.Serializer):
    item = serializers.IntegerField()
    action = serializers.ChoiceField(choices=Decision.ACTION_CHOICES)
    final_qty = serializers.IntegerField(required=False, min_value=0)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)
    learn = serializers.BooleanField(default=True)
    record_purchase = serializers.BooleanField(default=False)

    def validate(self, attrs):
        action = attrs["action"]
        if action == Decision.MODIFY and attrs.get("final_qty") is None:
            raise serializers.ValidationError({"final_qty": ["Enter the quantity you will order."]})
        if action in (Decision.MODIFY, Decision.REJECT) and not (attrs.get("reason") or "").strip():
            raise serializers.ValidationError({"reason": ["Please give a reason for changing the recommendation."]})
        return attrs


class DecisionView(APIView):
    """Record the user's decision (FR12, FR17) and update Organizational Memory (FR13)."""

    permission_classes = [requires("decide")]

    def get(self, request):
        qs = (Decision.objects.filter(organization=_org(request))
              .select_related("recommendation__item", "recommendation__supplier", "decided_by"))
        if request.query_params.get("item"):
            qs = qs.filter(recommendation__item_id=request.query_params["item"])
        return Response([{
            "id": d.id, "item_id": d.recommendation.item_id, "item": d.recommendation.item.name,
            "recommended_qty": d.recommendation.recommended_qty, "final_qty": d.final_qty,
            "action": d.action, "reason": d.reason, "learned": d.learned,
            "supplier": d.recommendation.supplier.name if d.recommendation.supplier else None,
            "decided_by": (d.decided_by.profile.display_name or d.decided_by.username) if d.decided_by else None,
            "decided_at": d.decided_at, "purchase_id": d.purchase_id,
        } for d in qs[:200]])

    @transaction.atomic
    def post(self, request):
        org = _org(request)
        s = DecisionInput(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        if data["record_purchase"] and not user_has(request.user, "inventory_edit"):
            return Response({"detail": "Your role cannot record purchases."}, status=status.HTTP_403_FORBIDDEN)
        try:
            item = Item.objects.get(organization=org, pk=data["item"])
        except Item.DoesNotExist:
            return Response({"item": ["Item not found."]}, status=status.HTTP_400_BAD_REQUEST)
        plan = next((p for p in services.purchase_plan(org)["items"] if p["item_id"] == item.id), None)
        if plan is None:
            return Response({"item": ["This item has no recommendation (is it inactive?)."]},
                            status=status.HTTP_400_BAD_REQUEST)
        action = data["action"]
        recommended = plan["quantity"]
        final = recommended if action == Decision.ACCEPT else (0 if action == Decision.REJECT else data["final_qty"])
        supplier = None
        if plan["supplier"]:
            supplier = Supplier.objects.filter(organization=org, pk=plan["supplier"]["id"]).first()
        rec = Recommendation.objects.create(
            organization=org, item=item, recommended_qty=recommended, supplier=supplier,
            unit_price=_dec(plan["unit_price"]) if plan["unit_price"] else None, risk_level=plan["risk"]["level"], urgency=plan["urgency"],
            order_by=plan["order_by"], reasons=plan["reasons"], snapshot=_jsonable(plan))
        decision = Decision.objects.create(
            organization=org, recommendation=rec, action=action, final_qty=final,
            reason=(data.get("reason") or "").strip(), learn=data["learn"], decided_by=request.user)

        # Learn only from confirmed accept/modify decisions on a real recommendation (SRS change FR13)
        memory = None
        if data["learn"] and action != Decision.REJECT and recommended > 0:
            mem, _ = ItemMemory.objects.select_for_update().get_or_create(organization=org, item=item)
            mem.factor, mem.decisions = personalization.update_factor(mem.factor, mem.decisions, recommended, final)
            mem.save()
            decision.learned = True
            memory = {"factor": mem.factor, "decisions": mem.decisions,
                      "applied": personalization.is_applied(mem.decisions)}

        if data["record_purchase"] and final > 0:
            decision.purchase = Transaction.objects.create(
                organization=org, kind=Transaction.PURCHASE, item=item, quantity=final,
                unit_cost=_dec(plan["unit_price"]), supplier=supplier, date=timezone.localdate(),
                note="Recorded from an accepted recommendation", created_by=request.user)
        decision.save()
        return Response({"id": decision.id, "action": action, "recommended_qty": recommended, "final_qty": final,
                         "learned": decision.learned, "memory": memory, "purchase_id": decision.purchase_id},
                        status=status.HTTP_201_CREATED)


def _dec(value) -> Decimal:
    return Decimal(str(round(float(value or 0), 2)))


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


class MemoryView(APIView):
    """Organizational Memory per item."""

    permission_classes = [requires("recommendations")]

    def get(self, request):
        org = _org(request)
        return Response([{
            "item_id": m.item_id, "item": m.item.name, "factor": round(m.factor, 3), "decisions": m.decisions,
            "applied": personalization.is_applied(m.decisions), "updated_at": m.updated_at,
        } for m in ItemMemory.objects.filter(organization=org).select_related("item").order_by("item__name")])

    def delete(self, request):
        """Reset the learned habit of one item (?item=<id>)."""
        if not user_has(request.user, "decide"):
            return Response(status=status.HTTP_403_FORBIDDEN)
        ItemMemory.objects.filter(organization=_org(request), item_id=request.query_params.get("item")).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AlertsView(APIView):
    permission_classes = [requires("alerts")]

    def get(self, request):
        include = request.query_params.get("all") == "1"
        return Response(services.alerts(_org(request), include_dismissed=include))

    def post(self, request):
        """Dismiss ({"key": ..., "dismiss": true}) or restore an alert."""
        key = str(request.data.get("key", ""))[:160]
        if not key:
            return Response({"key": ["Required."]}, status=status.HTTP_400_BAD_REQUEST)
        org = _org(request)
        if request.data.get("dismiss", True) in (False, "false", "0", 0):
            AlertDismissal.objects.filter(organization=org, key=key).delete()
        else:
            AlertDismissal.objects.get_or_create(organization=org, key=key, defaults={"dismissed_by": request.user})
        return Response({"key": key})


class AnomalyView(APIView):
    permission_classes = [requires("alerts")]

    def get(self, request):
        return Response(services.anomalies(_org(request)))


class RFMView(APIView):
    permission_classes = [requires("rfm")]

    def get(self, request):
        return Response(services.rfm_analysis(_org(request)))


class FinanceView(APIView):
    permission_classes = [requires("finance")]

    def get(self, request):
        return Response(services.finance_summary(_org(request)))


class ModelView(APIView):
    """Model card: training data, hold-out accuracy and the FR19 comparison.
    Not shown in the customer-facing interface; available to administrators for the project report."""

    permission_classes = [requires("team")]

    def get(self, request):
        _, _, card = services.models_bundle()
        return Response(card)

    def post(self, request):
        try:
            seed = int(request.data.get("seed", 42))
            n_series = min(max(int(request.data.get("n_series", 500)), 100), 2000)
        except (TypeError, ValueError):
            return Response({"detail": "seed and n_series must be numbers."}, status=status.HTTP_400_BAD_REQUEST)
        card = train_and_save(n_series=n_series, seed=seed,
                              model_dir=getattr(settings, "ACE_MODEL_DIR", None))
        return Response(card, status=status.HTTP_201_CREATED)


# ----------------------------------------------------------------------------- #
# New insight endpoints
# ----------------------------------------------------------------------------- #
class WhatIfView(APIView):
    """Re-plan with changed demand, prices, delivery times or budget; nothing is saved (idea 1)."""

    permission_classes = [requires("recommendations")]

    def post(self, request):
        data = request.data or {}
        try:
            scenario = {
                "demand_pct": float(data.get("demand_pct") or 0),
                "price_pct": float(data.get("price_pct") or 0),
                "extra_delivery_days": int(data.get("extra_delivery_days") or 0),
                "budget": None if data.get("budget") in (None, "") else float(data["budget"]),
                "category_demand_pct": {str(k): float(v) for k, v in (data.get("category_demand_pct") or {}).items()},
            }
        except (TypeError, ValueError):
            return Response({"detail": "Scenario values must be numbers."}, status=status.HTTP_400_BAD_REQUEST)
        if not -90 <= scenario["demand_pct"] <= 300 or not -90 <= scenario["price_pct"] <= 300:
            return Response({"detail": "Changes must be between -90% and +300%."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(services.whatif(_org(request), scenario))


class ProfitView(APIView):
    permission_classes = [requires("finance")]

    def get(self, request):
        try:
            days = min(max(int(request.query_params.get("days", 90)), 7), 365)
        except ValueError:
            days = 90
        return Response(services.profit_by_item(_org(request), days))


class PriceAdvisorView(APIView):
    permission_classes = [requires("finance")]

    def get(self, request):
        return Response(services.price_advisor(_org(request)))


class CashFlowView(APIView):
    permission_classes = [requires("finance")]

    def get(self, request):
        return Response(services.cash_flow(_org(request)))


class FinanceSettingsView(APIView):
    """Cash on hand (cash-flow forecast) and target margin (price advisor)."""

    permission_classes = [requires("finance")]

    def patch(self, request):
        org = _org(request)
        fields = []
        for name, lo, hi in (("cash_on_hand", -1e12, 1e12), ("target_margin_pct", 0, 90)):
            if name in request.data:
                try:
                    value = Decimal(str(request.data[name]))
                except Exception:
                    return Response({name: ["Enter a number."]}, status=status.HTTP_400_BAD_REQUEST)
                if not lo <= value <= hi:
                    return Response({name: [f"Must be between {lo:g} and {hi:g}."]}, status=status.HTTP_400_BAD_REQUEST)
                setattr(org, name, value)
                fields.append(name)
        if fields:
            org.save(update_fields=fields)
        return Response({"cash_on_hand": str(org.cash_on_hand), "target_margin_pct": str(org.target_margin_pct)})


class AccuracyView(APIView):
    permission_classes = [requires("forecast")]

    def get(self, request):
        return Response(services.forecast_accuracy(_org(request)))


# ----------------------------------------------------------------------------- #
# Purchase orders (one-click from the plan)
# ----------------------------------------------------------------------------- #
def _get_order(request, pk):
    return PurchaseOrder.objects.filter(organization=_org(request), pk=pk).select_related(
        "supplier", "created_by__profile", "organization").first()


class PurchaseOrderListView(APIView):
    def get_permissions(self):
        return [requires("recommendations" if self.request.method == "GET" else "decide")()]

    def get(self, request):
        qs = (PurchaseOrder.objects.filter(organization=_org(request))
              .select_related("supplier", "created_by__profile", "organization").prefetch_related("lines__item"))
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response([services.order_payload(po) for po in qs[:200]])

    @transaction.atomic
    def post(self, request):
        """One click: create draft orders (one per supplier) from the purchase plan."""
        items = request.data.get("items") or None
        if items is not None and not isinstance(items, list):
            return Response({"items": ["Send a list of item ids."]}, status=status.HTTP_400_BAD_REQUEST)
        orders = services.create_orders_from_plan(_org(request), request.user, items,
                                                  bool(request.data.get("within_budget_only", False)))
        if not orders:
            return Response({"detail": "Nothing to order: the plan has no items with a recommended quantity."},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response([services.order_payload(po) for po in orders], status=status.HTTP_201_CREATED)


class PurchaseOrderDetailView(APIView):
    def get_permissions(self):
        return [requires("recommendations" if self.request.method == "GET" else "decide")()]

    def get(self, request, pk):
        po = _get_order(request, pk)
        if not po:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(services.order_payload(po))

    @transaction.atomic
    def patch(self, request, pk):
        po = _get_order(request, pk)
        if not po:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if po.status not in PurchaseOrder.OPEN:
            return Response({"detail": "Received or cancelled orders cannot be changed."}, status=status.HTTP_400_BAD_REQUEST)
        data = request.data
        if "note" in data:
            po.note = str(data["note"])[:500]
        if data.get("expected_date"):
            try:
                po.expected_date = date.fromisoformat(str(data["expected_date"]))
            except ValueError:
                return Response({"expected_date": ["Use YYYY-MM-DD."]}, status=status.HTTP_400_BAD_REQUEST)
        if data.get("status") == PurchaseOrder.CANCELLED:
            po.status = PurchaseOrder.CANCELLED
        po.save()
        for line in data.get("lines") or []:
            ln = po.lines.filter(pk=line.get("id")).first()
            if not ln:
                continue
            if line.get("remove"):
                ln.delete()
                continue
            try:
                qty = Decimal(str(line.get("quantity", ln.quantity)))
                price = Decimal(str(line.get("unit_price", ln.unit_price)))
            except Exception:
                return Response({"lines": ["Quantities and prices must be numbers."]}, status=status.HTTP_400_BAD_REQUEST)
            if qty <= 0 or price < 0:
                return Response({"lines": ["Quantity must be above zero and price not negative."]},
                                status=status.HTTP_400_BAD_REQUEST)
            ln.quantity, ln.unit_price = qty, price
            ln.save(update_fields=["quantity", "unit_price"])
        if not po.lines.exists():
            po.status = PurchaseOrder.CANCELLED
            po.save(update_fields=["status"])
        return Response(services.order_payload(po))

    def delete(self, request, pk):
        po = _get_order(request, pk)
        if not po:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if po.status != PurchaseOrder.DRAFT:
            return Response({"detail": "Only draft orders can be deleted; cancel a sent order instead."},
                            status=status.HTTP_400_BAD_REQUEST)
        po.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PurchaseOrderSendView(APIView):
    permission_classes = [requires("decide")]

    def post(self, request, pk):
        po = _get_order(request, pk)
        if not po:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if po.status == PurchaseOrder.DRAFT:
            po.status = PurchaseOrder.SENT
            po.sent_at = timezone.now()
            po.save(update_fields=["status", "sent_at"])
        return Response(services.order_payload(po))


class PurchaseOrderReceiveView(APIView):
    permission_classes = [requires("inventory_edit")]

    @transaction.atomic
    def post(self, request, pk):
        po = _get_order(request, pk)
        if not po:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        if po.status not in PurchaseOrder.OPEN:
            return Response({"detail": "This order is already closed."}, status=status.HTTP_400_BAD_REQUEST)
        received = {}
        for line in request.data.get("lines") or []:
            try:
                qty = Decimal(str(line.get("received_qty")))
            except Exception:
                return Response({"lines": ["Received quantities must be numbers."]}, status=status.HTTP_400_BAD_REQUEST)
            if qty < 0:
                return Response({"lines": ["Received quantity cannot be negative."]}, status=status.HTTP_400_BAD_REQUEST)
            received[int(line.get("id"))] = qty
        created = services.receive_order(po, request.user, received)
        payload = services.order_payload(po)
        payload["purchases_recorded"] = len(created)
        return Response(payload)


# ----------------------------------------------------------------------------- #
# AI market watch (Claude API web search)
# ----------------------------------------------------------------------------- #
class MarketView(APIView):
    permission_classes = [requires("forecast")]

    def get(self, request):
        from . import market
        return Response(market.overview(_org(request)))


class MarketItemView(APIView):
    def get_permissions(self):
        return [requires("forecast" if self.request.method == "GET" else "decide")()]

    def get(self, request, item_id):
        from . import market
        if not Item.objects.filter(organization=_org(request), pk=item_id).exists():
            return Response({"detail": "Item not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(market.history(_org(request), item_id))

    def post(self, request, item_id):
        """Research this item now (takes about 20-60 seconds)."""
        from . import market
        item = Item.objects.filter(organization=_org(request), pk=item_id).select_related("category", "organization").first()
        if not item:
            return Response({"detail": "Item not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            snap = market.research_item(item, trigger="manual")
        except market.mc.MarketError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payload = market.snapshot_payload(snap)
        return Response(payload, status=status.HTTP_201_CREATED if snap.status == "ok" else status.HTTP_502_BAD_GATEWAY)


class MarketSettingsView(APIView):
    permission_classes = [requires("team")]

    def get(self, request):
        from . import market
        return Response(market.public_config())

    def post(self, request):
        from . import market
        key = (request.data.get("api_key") or "").strip()
        model = (request.data.get("model") or "").strip() or None
        enabled = request.data.get("enabled")
        if key and not key.startswith("sk-"):
            return Response({"api_key": ["This does not look like an Anthropic API key (it starts with sk-)."]},
                            status=status.HTTP_400_BAD_REQUEST)
        market.save_config(api_key=key or None, model=model,
                           enabled=None if enabled is None else bool(enabled) and enabled not in ("false", "0"))
        market.wake()
        return Response(market.public_config())

    def delete(self, request):
        from . import market
        market.save_config(api_key="")
        return Response(market.public_config())


class MarketRunView(APIView):
    """Download the newest TCB report and update every covered item now."""

    permission_classes = [requires("decide")]

    def post(self, request):
        from . import market
        report = market.latest_report(refresh=True)
        if report is None:
            return Response({"detail": market._status["tcb_error"] or "The TCB report could not be downloaded."},
                            status=status.HTTP_502_BAD_GATEWAY)
        done = market.run_cycle()
        return Response({"detail": f"TCB report of {report.rows.get('report_date') or 'today'} loaded; "
                                   f"{done} item(s) updated.", **market.public_config()})
