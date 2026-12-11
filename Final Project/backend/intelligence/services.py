"""Connects stored data to the machine-learning code.

All functions take an Organization and only read that organization's data
(NFR3). An Analysis object memoizes the expensive steps (forecasts, plan) so
one request never computes them twice.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Avg, Count, F, Min, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from inventory.models import Department, Item, Supplier, SupplierPrice, Transaction
from inventory.stock import stock_levels
from sales.models import Customer, Expense, Invoice, InvoiceLine

from .ml import anomaly, insights, planning, rfm
from .ml.registry import get_models
from .models import AlertDismissal, ForecastSnapshot, ItemMemory, PurchaseOrder, PurchaseOrderLine

MAX_HISTORY_MONTHS = 48


# ----------------------------------------------------------------------------- #
# Month helpers
# ----------------------------------------------------------------------------- #
def add_months(year: int, month: int, k: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + k
    return idx // 12, idx % 12 + 1


def month_label(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def month_range(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    out, cur = [], start
    while cur <= end:
        out.append(cur)
        cur = add_months(cur[0], cur[1], 1)
    return out


def first_of_month(day: date) -> date:
    return day.replace(day=1)


def models_bundle():
    return get_models(getattr(settings, "ACE_MODEL_DIR", None))


def _f(v) -> float:
    return float(v or 0)


# ----------------------------------------------------------------------------- #
# Analysis context
# ----------------------------------------------------------------------------- #
class Analysis:
    def __init__(self, org, today: date | None = None, scenario: dict | None = None):
        """scenario (what-if planner): demand_pct, price_pct, extra_delivery_days, budget,
        category_demand_pct {category name: pct}. Nothing is saved for a scenario."""
        self.org = org
        self.scenario = scenario or {}
        self.today = today or timezone.localdate()
        self.current = (self.today.year, self.today.month)
        self.last_complete = add_months(*self.current, -1)
        self._memo: dict = {}

    def memo(self, key, fn):
        if key not in self._memo:
            self._memo[key] = fn()
        return self._memo[key]

    # -------- raw data --------
    @property
    def items(self) -> list[Item]:
        return self.memo("items", lambda: list(
            Item.objects.filter(organization=self.org, is_active=True).select_related("category")))

    @property
    def stock(self) -> dict[int, float]:
        return self.memo("stock", lambda: stock_levels(self.org))

    @property
    def demand_history(self) -> dict[int, dict]:
        return self.memo("demand_history", self._demand_history)

    def _demand_history(self):
        cutoff = first_of_month(self.today)
        totals = defaultdict(float)
        cons = (Transaction.objects.filter(organization=self.org, kind=Transaction.CONSUMPTION, date__lt=cutoff)
                .annotate(mon=TruncMonth("date")).values("item_id", "mon").annotate(q=Sum("quantity")))
        for r in cons:
            totals[(r["item_id"], r["mon"].year, r["mon"].month)] += _f(r["q"])
        sold = (InvoiceLine.objects.filter(invoice__organization=self.org, invoice__date__lt=cutoff)
                .annotate(mon=TruncMonth("invoice__date")).values("item_id", "mon").annotate(q=Sum("quantity")))
        for r in sold:
            totals[(r["item_id"], r["mon"].year, r["mon"].month)] += _f(r["q"])

        starts: dict[int, date] = {}
        for r in Transaction.objects.filter(organization=self.org).values("item_id").annotate(d=Min("date")):
            starts[r["item_id"]] = r["d"]
        for r in InvoiceLine.objects.filter(invoice__organization=self.org).values("item_id").annotate(
                d=Min("invoice__date")):
            if r["item_id"] not in starts or r["d"] < starts[r["item_id"]]:
                starts[r["item_id"]] = r["d"]

        earliest = add_months(*self.last_complete, -(MAX_HISTORY_MONTHS - 1))
        out = {}
        for item in self.items:
            start = starts.get(item.id)
            if start is None:
                out[item.id] = {"labels": [], "values": [], "last_month": self.last_complete[1]}
                continue
            first = max((start.year, start.month), earliest)
            months = month_range(first, self.last_complete)
            out[item.id] = {
                "labels": [month_label(*m) for m in months],
                "values": [round(totals.get((item.id, y, mo), 0.0), 2) for y, mo in months],
                "last_month": self.last_complete[1],
            }
        return out

    @property
    def price_history(self) -> dict[int, dict]:
        return self.memo("price_history", self._price_history)

    def _price_history(self):
        rows = (SupplierPrice.objects.filter(organization=self.org, date__lte=self.today)
                .annotate(mon=TruncMonth("date")).values("item_id", "mon").annotate(p=Avg("unit_price")))
        by_item = defaultdict(dict)
        for r in rows:
            by_item[r["item_id"]][(r["mon"].year, r["mon"].month)] = _f(r["p"])
        out = {}
        earliest = add_months(*self.current, -(MAX_HISTORY_MONTHS - 1))
        for item_id, points in by_item.items():
            first = max(min(points), earliest)
            months = month_range(first, self.current)
            values, last = [], None
            for m in months:
                last = points.get(m, last)
                if last is None:  # first month after the cut-off has no price yet
                    last = next(points[k] for k in sorted(points) if k >= m)
                values.append(round(last, 2))
            out[item_id] = {"labels": [month_label(*m) for m in months], "values": values,
                            "last_month": self.current[1]}
        return out

    @property
    def offers(self) -> dict[int, list[dict]]:
        """Latest price of every supplier for every item (FR18)."""
        def build():
            seen, out = set(), defaultdict(list)
            qs = (SupplierPrice.objects.filter(organization=self.org).select_related("supplier")
                  .order_by("-date", "-id"))
            for p in qs:
                key = (p.item_id, p.supplier_id)
                if key in seen:
                    continue
                seen.add(key)
                s = p.supplier
                out[p.item_id].append({
                    "id": s.id, "name": s.name, "kind": s.kind, "price": _f(p.unit_price),
                    "delivery_days": s.delivery_days, "quality": s.quality_rating,
                    "date": p.date.isoformat(), "stale": (self.today - p.date).days > 90,
                })
            return out
        return self.memo("offers", build)

    @property
    def memory(self) -> dict[int, dict]:
        return self.memo("memory", lambda: {
            m.item_id: {"factor": m.factor, "decisions": m.decisions}
            for m in ItemMemory.objects.filter(organization=self.org)})

    # -------- machine learning --------
    @property
    def forecasts(self) -> dict[int, dict]:
        return self.memo("forecasts", self._forecasts)

    def _forecasts(self):
        demand_model, price_model, _ = models_bundle()
        items = self.items
        dh, ph = self.demand_history, self.price_history
        demand = demand_model.forecast_many(
            [{"history": dh[i.id]["values"], "last_month": dh[i.id]["last_month"]} for i in items])
        with_price = [i for i in items if i.id in ph]
        prices = price_model.forecast_many(
            [{"history": ph[i.id]["values"], "last_month": ph[i.id]["last_month"]} for i in with_price])
        price_by_item = {i.id: p for i, p in zip(with_price, prices)}
        out = {}
        for item, d in zip(items, demand):
            for m in d["months"]:
                m["month"] = month_label(*add_months(*self.last_complete, m["h"]))
            p = price_by_item.get(item.id)
            if p:
                for m in p["months"]:
                    m["month"] = month_label(*add_months(*self.current, m["h"]))
            out[item.id] = {"demand": d, "price": p}
        if not self.scenario:
            self._save_snapshots(out)
        return out

    def _save_snapshots(self, forecasts):
        """Keep the first forecast for each item and month, to measure accuracy later (idea 20)."""
        rows = []
        for item_id, fc in forecasts.items():
            d = fc["demand"]
            if d["method"] == "no_data" or not d["months"]:
                continue
            m = d["months"][0]
            rows.append(ForecastSnapshot(organization=self.org, item_id=item_id, month=m["month"],
                                         predicted=m["point"], low=m["low"], high=m["high"], method=d["method"]))
        if rows:
            ForecastSnapshot.objects.bulk_create(rows, ignore_conflicts=True)

    @property
    def plan(self) -> dict:
        return self.memo("plan", self._plan)

    @property
    def on_order(self) -> dict[int, float]:
        """Quantity in draft or sent purchase orders, not yet received."""
        def build():
            out = defaultdict(float)
            for r in (PurchaseOrderLine.objects.filter(order__organization=self.org, order__status__in=PurchaseOrder.OPEN)
                      .values("item_id").annotate(q=Sum("quantity"))):
                out[r["item_id"]] += _f(r["q"])
            return out
        return self.memo("on_order", build)

    def _scenario_inputs(self, item, demand, offers):
        sc = self.scenario
        if not sc:
            return demand, offers
        cat = item.category.name if item.category else None
        pct = float(sc.get("demand_pct") or 0) + float((sc.get("category_demand_pct") or {}).get(cat, 0) or 0)
        factor = max(0.0, 1 + pct / 100)
        demand = {**demand, "months": [{**m, "point": m["point"] * factor, "low": m["low"] * factor,
                                        "high": m["high"] * factor} for m in demand["months"]]}
        pf = 1 + float(sc.get("price_pct") or 0) / 100
        extra = int(sc.get("extra_delivery_days") or 0)
        offers = [{**o, "price": round(o["price"] * pf, 2), "delivery_days": max(0, (o.get("delivery_days") or 0) + extra)}
                  for o in offers]
        return demand, offers

    def _plan(self):
        plans = []
        for item in self.items:
            fc = self.forecasts[item.id]
            demand, offers = self._scenario_inputs(item, fc["demand"], list(self.offers.get(item.id, [])))
            p = planning.plan_item(
                {"id": item.id, "name": item.name, "unit": item.unit,
                 "shelf_life_days": item.shelf_life_days, "max_stock": item.max_stock},
                self.stock.get(item.id, 0.0), demand, fc["price"],
                offers, self.memory.get(item.id), self.today, on_order=self.on_order.get(item.id, 0.0))
            p["category"] = item.category.name if item.category else None
            plans.append(p)
        budget = dict(self.budget)
        if self.scenario.get("budget") not in (None, ""):
            budget["monthly"] = float(self.scenario["budget"])
            budget["remaining"] = round(budget["monthly"] - budget["spent_this_month"], 2) if budget["monthly"] else None
            budget["utilization_pct"] = (round(budget["spent_this_month"] / budget["monthly"] * 100, 1)
                                         if budget["monthly"] else None)
        summary = planning.apply_budget(plans, budget["remaining"] if budget["monthly"] else None)
        plans.sort(key=lambda p: (-p["priority"], -(p["quantity"] > 0),
                                  p["cover_days"] if p["cover_days"] is not None else 1e9))
        return {"items": plans, "budget": {**budget, **summary}, "generated_for": self.today.isoformat()}

    @property
    def budget(self) -> dict:
        def build():
            start = first_of_month(self.today)
            spent = _f(Transaction.objects.filter(
                organization=self.org, kind=Transaction.PURCHASE, date__gte=start, date__lte=self.today
            ).aggregate(v=Sum(F("quantity") * F("unit_cost")))["v"])
            monthly = _f(self.org.monthly_budget)
            return {"monthly": monthly, "spent_this_month": round(spent, 2),
                    "remaining": round(monthly - spent, 2) if monthly else None,
                    "utilization_pct": round(spent / monthly * 100, 1) if monthly else None}
        return self.memo("budget", build)

    # -------- customers --------
    @property
    def rfm(self) -> dict:
        return self.memo("rfm", lambda: self._rfm(self.today))

    def _rfm(self, as_of: date) -> dict:
        invoices = (Invoice.objects.filter(organization=self.org, customer__isnull=False, date__lte=as_of)
                    .values_list("customer_id", "date", "total"))
        purchases = defaultdict(list)
        for cid, day, total in invoices:
            purchases[cid].append((day, _f(total)))
        customers = []
        for c in Customer.objects.filter(organization=self.org):
            customers.append({"id": c.id, "name": c.name, "kind": c.kind, "phone": c.phone,
                              "purchases": purchases.get(c.id, [])})
        return rfm.compute_rfm(customers, as_of)


# ----------------------------------------------------------------------------- #
# Public service functions used by the views
# ----------------------------------------------------------------------------- #
def forecasts(org, analysis: Analysis | None = None) -> dict:
    a = analysis or Analysis(org)
    _, _, card = models_bundle()
    out = []
    for item in a.items:
        fc = a.forecasts[item.id]
        dh = a.demand_history[item.id]
        ph = a.price_history.get(item.id)
        out.append({
            "id": item.id, "name": item.name, "unit": item.unit,
            "category": item.category.name if item.category else None,
            "stock": a.stock.get(item.id, 0.0),
            "history": {"labels": dh["labels"][-24:], "values": dh["values"][-24:]},
            "price_history": {"labels": ph["labels"][-24:], "values": ph["values"][-24:]} if ph else None,
            "demand": fc["demand"],
            "price": fc["price"],
            "buy_calendar": insights.buy_calendar(ph["labels"], ph["values"]) if ph else None,
        })
    return {"items": out, "model": {"algorithm": card.get("algorithm"), "trained_at": card.get("trained_at"),
                                    "demand": card.get("demand"), "price": card.get("price")}}


def purchase_plan(org, analysis: Analysis | None = None) -> dict:
    return (analysis or Analysis(org)).plan


def alerts(org, analysis: Analysis | None = None, include_dismissed: bool = False) -> list[dict]:
    a = analysis or Analysis(org)
    month = month_label(*a.current)
    found = []
    for p in a.plan["items"]:
        lvl = p["risk"]["level"]
        if lvl in ("understock", "overstock", "expiry"):
            title = {"understock": "Understock risk", "overstock": "Overstock", "expiry": "Expiry risk"}[lvl]
            found.append({
                "key": f"stock:{p['item_id']}:{lvl}:{month}", "type": lvl,
                "severity": p["risk"]["severity"], "title": f"{title}: {p['item']}",
                "message": p["risk"]["text"] + (f" Recommended order: {p['quantity']} {p['unit']}."
                                                if p["quantity"] else ""),
                "item_id": p["item_id"], "page": "recommendations",
            })
        ps = a.forecasts[p["item_id"]]["price"]
        if ps and ps["alert"]:
            up = ps["direction"] == "increase"
            found.append({
                "key": f"price:{p['item_id']}:{ps['direction']}:{month}",
                "type": "price_increase" if up else "price_decrease",
                "severity": "high" if abs(ps["peak_pct"]) >= 10 else "medium",
                "title": f"Price {'increase' if up else 'decrease'} expected: {p['item']}",
                "message": ps["explanation"] + (" Consider buying earlier." if up else
                                                 " Consider delaying non-urgent purchases."),
                "item_id": p["item_id"], "page": "forecast",
            })
    b = a.budget
    if b["monthly"] and b["utilization_pct"] is not None and b["utilization_pct"] >= 90:
        over = b["utilization_pct"] >= 100
        found.append({
            "key": f"budget:org:{'over' if over else 'near'}:{month}", "type": "budget",
            "severity": "high" if over else "medium",
            "title": "Monthly budget exceeded" if over else "Monthly budget almost used",
            "message": f"{b['utilization_pct']:.0f}% of the monthly purchasing budget is used "
                       f"({b['spent_this_month']:,.0f} of {b['monthly']:,.0f}).",
            "item_id": None, "page": "finance",
        })
    for d in department_budgets(org, a):
        if d["utilization_pct"] is not None and d["utilization_pct"] >= 100:
            found.append({
                "key": f"budget:dept:{d['id']}:{month}", "type": "budget", "severity": "medium",
                "title": f"Department over budget: {d['name']}",
                "message": f"{d['name']} has spent {d['spent']:,.0f} of its {d['budget']:,.0f} budget this month.",
                "item_id": None, "page": "finance",
            })
    for flag in anomalies(org, a)[:5]:
        found.append({
            "key": f"anomaly:{flag['transaction_id']}", "type": "anomaly", "severity": flag["severity"],
            "title": f"Unusual purchase: {flag['item']}", "message": " ".join(flag["reasons"]),
            "item_id": flag["item_id"], "page": "alerts",
        })
    from . import market
    found.extend(market.alerts_for(org))
    risky = [c for c in a.rfm["customers"] if c["segment"] in ("Can't Lose Them", "At Risk")]
    if risky:
        found.append({
            "key": f"customers:at_risk:{month}", "type": "customers", "severity": "low",
            "title": f"{len(risky)} valuable customers are slipping away",
            "message": "Customers in the At Risk and Can't Lose Them segments have not bought recently. "
                       "See RFM analysis for suggested actions.",
            "item_id": None, "page": "rfm",
        })
    dismissed = set(AlertDismissal.objects.filter(organization=org).values_list("key", flat=True))
    for f in found:
        f["dismissed"] = f["key"] in dismissed
    if not include_dismissed:
        found = [f for f in found if not f["dismissed"]]
    order = {"high": 0, "medium": 1, "low": 2}
    found.sort(key=lambda f: order[f["severity"]])
    return found


def anomalies(org, analysis: Analysis | None = None) -> list[dict]:
    a = analysis or Analysis(org)

    def build():
        since = a.today - timedelta(days=365)
        rows = list(Transaction.objects.filter(organization=org, kind=Transaction.PURCHASE, date__gte=since)
                    .select_related("item", "supplier"))
        flags = anomaly.detect([{"id": t.id, "item_id": t.item_id, "quantity": _f(t.quantity),
                                 "unit_cost": _f(t.unit_cost)} for t in rows])
        by_id = {t.id: t for t in rows}
        recent = a.today - timedelta(days=120)
        out = []
        for f in flags:
            t = by_id[f["id"]]
            if t.date < recent:
                continue
            out.append({**f, "transaction_id": t.id, "item": t.item.name, "date": t.date.isoformat(),
                        "quantity": _f(t.quantity), "unit_cost": _f(t.unit_cost),
                        "supplier": t.supplier.name if t.supplier else None})
        return out
    return a.memo("anomalies", build)


def rfm_analysis(org, analysis: Analysis | None = None) -> dict:
    a = analysis or Analysis(org)
    data = a.rfm
    earlier = a._rfm(a.today - timedelta(days=90))
    before = {c["id"]: c["segment"] for c in earlier["customers"]}
    rank = {s: i for i, s in enumerate(rfm.SEGMENT_ORDER)}

    # favourite item per customer and best sellers per segment
    fav = defaultdict(lambda: defaultdict(float))
    for cid, item_name, qty in (InvoiceLine.objects.filter(invoice__organization=org, invoice__customer__isnull=False)
                                .values_list("invoice__customer_id", "item__name", "quantity")):
        fav[cid][item_name] += _f(qty)
    seg_items = defaultdict(lambda: defaultdict(float))
    moved = []
    for c in data["customers"]:
        prev = before.get(c["id"])
        c["previous_segment"] = prev
        c["trend"] = ("new" if prev is None else "same" if prev == c["segment"]
                      else "better" if rank[c["segment"]] < rank[prev] else "worse")
        top = sorted(fav[c["id"]].items(), key=lambda kv: -kv[1])
        c["favourite_item"] = top[0][0] if top else None
        for name, q in top[:5]:
            seg_items[c["segment"]][name] += q
        if c["trend"] == "worse":
            moved.append({"id": c["id"], "name": c["name"], "from": prev, "to": c["segment"],
                          "monetary": c["monetary"]})
    for s in data["segments"]:
        s["top_items"] = [n for n, _ in sorted(seg_items[s["segment"]].items(), key=lambda kv: -kv[1])[:3]]
    moved.sort(key=lambda m: -m["monetary"])
    data["moved_down"] = moved[:15]
    data["walk_in_revenue"] = _f(Invoice.objects.filter(organization=org, customer__isnull=True)
                                 .aggregate(v=Sum("total"))["v"])
    return data


def customer_segments(org) -> dict[int, str]:
    return {c["id"]: c["segment"] for c in Analysis(org).rfm["customers"]}


def department_budgets(org, analysis: Analysis | None = None) -> list[dict]:
    a = analysis or Analysis(org)

    def build():
        start = first_of_month(a.today)
        spent = defaultdict(float)
        for r in (Transaction.objects.filter(organization=org, kind=Transaction.PURCHASE, date__gte=start,
                                             department__isnull=False)
                  .values("department_id").annotate(v=Sum(F("quantity") * F("unit_cost")))):
            spent[r["department_id"]] += _f(r["v"])
        for r in (Expense.objects.filter(organization=org, date__gte=start, department__isnull=False)
                  .values("department_id").annotate(v=Sum("amount"))):
            spent[r["department_id"]] += _f(r["v"])
        out = []
        for d in Department.objects.filter(organization=org):
            budget = _f(d.monthly_budget)
            used = spent.get(d.id, 0.0)
            out.append({"id": d.id, "name": d.name, "budget": budget, "spent": round(used, 2),
                        "remaining": round(budget - used, 2) if budget else None,
                        "utilization_pct": round(used / budget * 100, 1) if budget else None})
        return out
    return a.memo("departments", build)


def finance_summary(org, analysis: Analysis | None = None) -> dict:
    a = analysis or Analysis(org)
    months = month_range(add_months(*a.current, -11), a.current)
    start = date(months[0][0], months[0][1], 1)

    def monthly(qs, date_field, value_expr):
        out = defaultdict(float)
        for r in qs.filter(**{f"{date_field}__gte": start}).annotate(mon=TruncMonth(date_field)) \
                .values("mon").annotate(v=value_expr):
            out[(r["mon"].year, r["mon"].month)] = _f(r["v"])
        return out

    revenue = monthly(Invoice.objects.filter(organization=org), "date", Sum("total"))
    purchases = monthly(Transaction.objects.filter(organization=org, kind=Transaction.PURCHASE), "date",
                        Sum(F("quantity") * F("unit_cost")))
    expenses = monthly(Expense.objects.filter(organization=org), "date", Sum("amount"))

    # cost of goods sold = quantity sold x the item's average purchase cost
    avg_cost = {r["item_id"]: _f(r["c"]) for r in Transaction.objects.filter(
        organization=org, kind=Transaction.PURCHASE, unit_cost__isnull=False)
        .values("item_id").annotate(c=Avg("unit_cost"))}
    cogs = defaultdict(float)
    for r in (InvoiceLine.objects.filter(invoice__organization=org, invoice__date__gte=start)
              .annotate(mon=TruncMonth("invoice__date")).values("mon", "item_id").annotate(q=Sum("quantity"))):
        cogs[(r["mon"].year, r["mon"].month)] += _f(r["q"]) * avg_cost.get(r["item_id"], 0.0)

    rows = []
    for m in months:
        rev, cg, ex = revenue.get(m, 0.0), cogs.get(m, 0.0), expenses.get(m, 0.0)
        rows.append({"month": month_label(*m), "revenue": round(rev, 2), "purchases": round(purchases.get(m, 0.0), 2),
                     "cogs": round(cg, 2), "expenses": round(ex, 2), "gross_profit": round(rev - cg, 2),
                     "net_profit": round(rev - cg - ex, 2)})
    receivable = Invoice.objects.filter(organization=org, paid_amount__lt=F("total"))
    debtors = (receivable.filter(customer__isnull=False).values("customer_id", "customer__name")
               .annotate(due=Sum(F("total") - F("paid_amount"))).order_by("-due")[:8])
    by_category = (Expense.objects.filter(organization=org, date__gte=start).values("category")
                   .annotate(v=Sum("amount")).order_by("-v"))
    labels = dict(Expense.CATEGORY_CHOICES)
    return {
        "months": rows,
        "this_month": rows[-1],
        "budget": a.budget,
        "departments": department_budgets(org, a),
        "receivables": round(_f(receivable.aggregate(v=Sum(F("total") - F("paid_amount")))["v"]), 2),
        "top_debtors": [{"id": d["customer_id"], "name": d["customer__name"], "due": _f(d["due"])} for d in debtors],
        "expenses_by_category": [{"category": labels.get(r["category"], r["category"]), "amount": _f(r["v"])}
                                 for r in by_category],
        "currency": org.currency,
    }


def dashboard(org) -> dict:
    a = Analysis(org)
    plan = a.plan["items"]
    price_now = {i: (h["values"][-1] if h["values"] else 0) for i, h in a.price_history.items()}
    stock_value = sum(max(0.0, a.stock.get(p["item_id"], 0)) * price_now.get(p["item_id"], p["unit_price"] or 0)
                      for p in plan)
    fin = finance_summary(org, a)
    this_m, last_m = fin["months"][-1], fin["months"][-2]
    active_since = a.today - timedelta(days=90)
    price_watch = []
    for p in plan:
        ps = a.forecasts[p["item_id"]]["price"]
        if ps and ps["direction"] != "stable":
            price_watch.append({"item_id": p["item_id"], "item": p["item"], "direction": ps["direction"],
                                "pct": ps["peak_pct"], "in_months": ps["peak_h"], "current": ps["current"]})
    price_watch.sort(key=lambda x: -abs(x["pct"]))
    details = _kpi_details(org, a, plan, price_now)
    top_demand = sorted(plan, key=lambda p: -(p["forecast_next_month"] * (p["unit_price"] or 0)))[:6]
    return {
        "today": a.today.isoformat(),
        "currency": org.currency,
        "kpis": {
            "stock_value": round(stock_value, 2),
            "items": len(plan),
            "understock": sum(p["risk"]["level"] == "understock" for p in plan),
            "overstock": sum(p["risk"]["level"] in ("overstock", "expiry") for p in plan),
            "price_alerts": sum(1 for p in plan if (a.forecasts[p["item_id"]]["price"] or {}).get("alert")),
            "revenue_this_month": this_m["revenue"],
            "revenue_last_month": last_m["revenue"],
            "purchases_this_month": this_m["purchases"],
            "net_profit_last_month": last_m["net_profit"],
            "receivables": fin["receivables"],
            "active_customers": Customer.objects.filter(organization=org, invoices__date__gte=active_since)
                                        .distinct().count(),
            "budget": a.budget,
            "planned_spend": a.plan["budget"]["total_cost"],
        },
        "details": details,
        "finance_trend": fin["months"],
        "alerts": alerts(org, a)[:8],
        "price_watch": price_watch[:6],
        "top_items": [{"item_id": p["item_id"], "item": p["item"], "unit": p["unit"], "stock": p["stock"],
                       "forecast": p["forecast_next_month"], "risk": p["risk"]["level"], "cover_days": p["cover_days"]}
                      for p in top_demand],
        "segments": [{"segment": s["segment"], "customers": s["customers"], "color": s["color"]}
                     for s in a.rfm["segments"]],
        "recent_invoices": [
            {"id": i.id, "number": i.number, "date": i.date.isoformat(),
             "customer": i.customer.name if i.customer else None, "total": _f(i.total), "status": i.status}
            for i in Invoice.objects.filter(organization=org).select_related("customer")[:6]],
    }


def supplier_comparison(org, item_id: int, analysis: Analysis | None = None) -> dict:
    """Current and historical prices of one item across its suppliers (FR18)."""
    a = analysis or Analysis(org)
    offers = a.offers.get(item_id, [])
    best, ranked = planning.choose_supplier(offers)
    history = defaultdict(dict)
    for p in (SupplierPrice.objects.filter(organization=org, item_id=item_id)
              .annotate(mon=TruncMonth("date")).values("supplier__name", "mon").annotate(v=Avg("unit_price"))):
        history[p["supplier__name"]][month_label(p["mon"].year, p["mon"].month)] = round(_f(p["v"]), 2)
    labels = sorted({m for h in history.values() for m in h})[-18:]
    return {
        "item_id": item_id,
        "suppliers": ranked,
        "recommended": best["name"] if best else None,
        "history": {"labels": labels,
                    "series": [{"name": n, "values": [h.get(m) for m in labels]} for n, h in history.items()]},
    }



def _kpi_details(org, a: Analysis, plan: list[dict], price_now: dict) -> dict:
    """Breakdowns shown when a dashboard KPI card is hovered or clicked."""
    def row(p, **extra):
        return {"item_id": p["item_id"], "item": p["item"], "unit": p["unit"], "stock": p["stock"],
                "forecast": p["forecast_next_month"], "cover_days": p["cover_days"],
                "severity": p["risk"]["severity"], "text": p["risk"]["text"], **extra}

    values = []
    for p in plan:
        price = price_now.get(p["item_id"], p["unit_price"] or 0)
        values.append({"item_id": p["item_id"], "item": p["item"], "unit": p["unit"], "stock": p["stock"],
                       "unit_price": round(float(price or 0), 2),
                       "value": round(max(0.0, p["stock"]) * float(price or 0), 2)})
    values.sort(key=lambda v: -v["value"])

    under = [row(p, order_qty=p["quantity"], order_by=p["order_by"], urgency=p["urgency"])
             for p in plan if p["risk"]["level"] == "understock"]
    under.sort(key=lambda r: r["cover_days"] if r["cover_days"] is not None else 1e9)
    over = []
    for p in plan:
        if p["risk"]["level"] in ("overstock", "expiry"):
            excess = max(0.0, p["stock"] - p["forecast_next_month"] * 3) if p["risk"]["level"] == "overstock" else None
            over.append(row(p, level=p["risk"]["level"], excess=round(excess, 1) if excess is not None else None))
    over.sort(key=lambda r: -(r["cover_days"] or 0))

    prices = []
    for p in plan:
        ps = a.forecasts[p["item_id"]]["price"]
        if ps and ps["alert"]:
            prices.append({"item_id": p["item_id"], "item": p["item"], "direction": ps["direction"],
                           "pct": ps["peak_pct"], "in_months": ps["peak_h"], "current": ps["current"],
                           "expected": ps["months"][ps["peak_h"] - 1]["price"]})
    prices.sort(key=lambda r: -abs(r["pct"]))

    start = first_of_month(a.today)
    sold = (InvoiceLine.objects.filter(invoice__organization=org, invoice__date__gte=start)
            .values("item__name").annotate(q=Sum("quantity"), v=Sum(F("quantity") * F("unit_price")))
            .order_by("-v")[:8])
    revenue = [{"item": r["item__name"], "quantity": _f(r["q"]), "value": round(_f(r["v"]), 2)} for r in sold]

    debtors = (Invoice.objects.filter(organization=org, paid_amount__lt=F("total"), customer__isnull=False)
               .values("customer__name").annotate(due=Sum(F("total") - F("paid_amount")), n=Count("id"))
               .order_by("-due")[:8])
    walk_in_due = _f(Invoice.objects.filter(organization=org, paid_amount__lt=F("total"), customer__isnull=True)
                     .aggregate(v=Sum(F("total") - F("paid_amount")))["v"])
    receivables = [{"name": d["customer__name"], "due": round(_f(d["due"]), 2), "invoices": d["n"]} for d in debtors]
    if walk_in_due:
        receivables.append({"name": "Walk-in customers", "due": round(walk_in_due, 2), "invoices": None})

    return {"stock_value": values[:8], "understock": under, "overstock": over, "price_alerts": prices,
            "revenue": revenue, "receivables": receivables}


# ----------------------------------------------------------------------------- #
# What-if planner (idea 1)
# ----------------------------------------------------------------------------- #
def _plan_summary(plan: dict) -> dict:
    items = plan["items"]
    to_order = [p for p in items if p["quantity"] > 0]
    b = plan["budget"]
    return {
        "items_to_order": len(to_order),
        "order_now": sum(p["urgency"] == "now" for p in to_order),
        "total_cost": round(sum(p["estimated_cost"] or 0 for p in to_order), 2),
        "understock": sum(p["risk"]["level"] == "understock" for p in items),
        "overstock": sum(p["risk"]["level"] in ("overstock", "expiry") for p in items),
        "budget_remaining": b.get("budget_remaining"),
        "over_budget": b.get("over_budget", False),
        "not_in_budget": sum(p.get("within_budget") is False for p in items),
    }


def whatif(org, scenario: dict) -> dict:
    base = Analysis(org)
    alt = Analysis(org, scenario=scenario)
    # same data and forecasts; the scenario only changes how they are used
    for key in ("items", "stock", "offers", "memory", "budget", "on_order", "demand_history", "price_history",
                "forecasts"):
        alt._memo[key] = getattr(base, key)
    bp, ap = base.plan, alt.plan
    before = {p["item_id"]: p for p in bp["items"]}
    changes = []
    for p in ap["items"]:
        b = before.get(p["item_id"])
        if not b:
            continue
        if b["quantity"] != p["quantity"] or b["risk"]["level"] != p["risk"]["level"] or b.get("within_budget") != p.get("within_budget"):
            changes.append({
                "item_id": p["item_id"], "item": p["item"], "unit": p["unit"],
                "qty_before": b["quantity"], "qty_after": p["quantity"],
                "cost_before": b["estimated_cost"], "cost_after": p["estimated_cost"],
                "risk_before": b["risk"]["level"], "risk_after": p["risk"]["level"],
                "in_budget_after": p.get("within_budget"),
            })
    changes.sort(key=lambda c: -abs((c["cost_after"] or 0) - (c["cost_before"] or 0)))
    return {"scenario": scenario, "before": _plan_summary(bp), "after": _plan_summary(ap), "changes": changes,
            "categories": sorted({i.category.name for i in base.items if i.category})}


# ----------------------------------------------------------------------------- #
# Profit per item (idea 14) and price advisor (idea 15)
# ----------------------------------------------------------------------------- #
def _avg_costs(org) -> dict[int, float]:
    since = timezone.localdate() - timedelta(days=180)
    costs = {r["item_id"]: _f(r["c"]) for r in Transaction.objects.filter(
        organization=org, kind=Transaction.PURCHASE, unit_cost__isnull=False, date__gte=since)
        .values("item_id").annotate(c=Avg("unit_cost"))}
    for r in (Transaction.objects.filter(organization=org, kind=Transaction.PURCHASE, unit_cost__isnull=False)
              .values("item_id").annotate(c=Avg("unit_cost"))):
        costs.setdefault(r["item_id"], _f(r["c"]))
    return costs


def profit_by_item(org, days: int = 90) -> dict:
    a = Analysis(org)
    since = a.today - timedelta(days=days)
    sold = {r["item_id"]: r for r in (InvoiceLine.objects.filter(invoice__organization=org, invoice__date__gte=since)
                                      .values("item_id").annotate(q=Sum("quantity"),
                                                                  v=Sum(F("quantity") * F("unit_price"))))}
    costs = _avg_costs(org)
    rows = []
    for item in a.items:
        r = sold.get(item.id)
        if not r:
            continue
        qty, revenue = _f(r["q"]), _f(r["v"])
        cost = costs.get(item.id, 0.0)
        cogs = qty * cost
        stock = max(0.0, a.stock.get(item.id, 0.0))
        rows.append({
            "item_id": item.id, "item": item.name, "unit": item.unit,
            "category": item.category.name if item.category else None,
            "quantity": round(qty, 1), "revenue": round(revenue, 2), "cost_of_goods": round(cogs, 2),
            "gross_profit": round(revenue - cogs, 2),
            "margin_pct": round((revenue - cogs) / revenue * 100, 1) if revenue else 0.0,
            "profit_per_unit": round((revenue - cogs) / qty, 2) if qty else 0.0,
            "stock": round(stock, 1), "stock_value": round(stock * cost, 2),
            "turnover": round(qty / stock, 2) if stock > 0 else None,
            "days_of_stock": round(stock / (qty / days), 1) if qty > 0 else None,
        })
    insights.classify_profit(rows)
    rows.sort(key=lambda r: -r["gross_profit"])
    total_rev = sum(r["revenue"] for r in rows)
    total_profit = sum(r["gross_profit"] for r in rows)
    running, top_share = 0.0, 0
    for r in rows:  # how many items make 80% of the profit
        if total_profit <= 0 or running >= 0.8 * total_profit:
            break
        running += max(r["gross_profit"], 0)
        top_share += 1
    return {"days": days, "items": rows, "revenue": round(total_rev, 2), "gross_profit": round(total_profit, 2),
            "margin_pct": round(total_profit / total_rev * 100, 1) if total_rev else None,
            "items_making_80pct": top_share, "currency": org.currency}


def price_advisor(org) -> dict:
    a = Analysis(org)
    target = float(org.target_margin_pct or 20)
    costs = _avg_costs(org)
    rows = []
    for item in a.items:
        sell = _f(item.sell_price)
        if sell <= 0:
            continue
        offers = a.offers.get(item.id, [])
        cost_now = min((o["price"] for o in offers), default=costs.get(item.id, 0.0))
        if cost_now <= 0:
            continue
        ps = a.forecasts[item.id]["price"]
        change = (ps["months"][-1]["price"] / ps["current"]) if ps and ps.get("current") else 1.0
        advice = insights.price_advice(cost_now, cost_now * change, sell, target)
        advice.update({"item_id": item.id, "item": item.name, "unit": item.unit,
                       "cost_change_pct": round((change - 1) * 100, 1),
                       "in_months": ps["months"][-1]["h"] if ps else None})
        rows.append(advice)
    order = {"raise": 0, "room": 1, "ok": 2, "no_price": 3}
    rows.sort(key=lambda r: (order[r["status"]], r["margin_future_pct"] if r["margin_future_pct"] is not None else 999))
    return {"target_margin_pct": target, "items": rows, "currency": org.currency}


# ----------------------------------------------------------------------------- #
# Cash-flow forecast (idea 13)
# ----------------------------------------------------------------------------- #
def cash_flow(org, weeks: int = 8) -> dict:
    a = Analysis(org)
    today = a.today
    since = today - timedelta(days=90)
    recent = Invoice.objects.filter(organization=org, date__gte=since, date__lt=today - timedelta(days=30))
    totals = recent.aggregate(t=Sum("total"), p=Sum("paid_amount"))
    paid_ratio = (_f(totals["p"]) / _f(totals["t"])) if _f(totals["t"]) else 1.0
    paid_ratio = min(max(paid_ratio, 0.0), 1.0)

    # expected sales per day from the demand forecast x selling price
    daily_sales = [0.0, 0.0, 0.0]
    for item in a.items:
        price = _f(item.sell_price)
        if price <= 0:
            continue
        for k, m in enumerate(a.forecasts[item.id]["demand"]["months"][:3]):
            daily_sales[k] += m["point"] * price / 30
    expenses_week = _f(Expense.objects.filter(organization=org, date__gte=since).aggregate(v=Sum("amount"))["v"]) / 90 * 7
    purchases_week = _f(Transaction.objects.filter(organization=org, kind=Transaction.PURCHASE, date__gte=since)
                        .aggregate(v=Sum(F("quantity") * F("unit_cost")))["v"]) / 90 * 7
    receivable = _f(Invoice.objects.filter(organization=org, paid_amount__lt=F("total"))
                    .aggregate(v=Sum(F("total") - F("paid_amount")))["v"])

    plan_by_week = defaultdict(float)
    for p in a.plan["items"]:
        if p["quantity"] > 0 and p["estimated_cost"]:
            day = date.fromisoformat(p["order_by"]) if p["order_by"] else today
            plan_by_week[max(0, (day - today).days // 7)] += p["estimated_cost"]
    po_by_week = defaultdict(float)
    for po in PurchaseOrder.objects.filter(organization=org, status__in=PurchaseOrder.OPEN).prefetch_related("lines"):
        day = po.expected_date or today
        po_by_week[max(0, (day - today).days // 7)] += _f(po.total)

    rows = []
    for w in range(weeks):
        start = today + timedelta(days=7 * w)
        month_idx = min(2, ((start.year - today.year) * 12 + start.month - today.month))
        sales = daily_sales[month_idx] * 7
        inflow = {"Cash sales": sales * paid_ratio,
                  "Collections from customers": (receivable * 0.5 / 4 if w < 4 else 0.0)
                  + (sales * (1 - paid_ratio) * 0.7 if w >= 2 else 0.0)}
        if w < 4:
            purchases = plan_by_week.get(w, 0.0) + po_by_week.get(w, 0.0)
        else:
            purchases = purchases_week
        outflow = {"Purchases": purchases, "Expenses": expenses_week}
        rows.append({"label": f"Week {w + 1}", "start": start.isoformat(),
                     "end": (start + timedelta(days=6)).isoformat(),
                     "inflow": {k: round(v, 2) for k, v in inflow.items()},
                     "outflow": {k: round(v, 2) for k, v in outflow.items()}})
    result = insights.project_cash(_f(org.cash_on_hand), rows)
    result.update({
        "cash_set": _f(org.cash_on_hand) != 0, "currency": org.currency,
        "assumptions": [
            f"Sales come from the demand forecast at today's selling prices; {paid_ratio * 100:.0f}% is paid in cash at the till (based on the last 3 months).",
            "Half of what customers owe today is collected over the next 4 weeks; 70% of new credit sales are collected two weeks later.",
            "Weeks 1-4 use the purchase plan and open purchase orders; weeks 5-8 use your average purchase spending.",
            "Expenses use your average weekly expenses over the last 3 months.",
        ],
    })
    if result["goes_negative"]:
        result["warning"] = (f"Cash is expected to fall to {result['lowest_balance']:,.0f} in {result['lowest_week']}. "
                             "Consider postponing non-urgent orders, collecting dues or arranging credit.")
    return result


# ----------------------------------------------------------------------------- #
# Forecast accuracy tracker (idea 20)
# ----------------------------------------------------------------------------- #
def forecast_accuracy(org, months: int = 6) -> dict:
    a = Analysis(org)
    demand_model, _, _ = models_bundle()
    snaps = {(s.item_id, s.month): s for s in ForecastSnapshot.objects.filter(organization=org)}
    jobs, owners = [], []
    items_out = []
    for item in a.items:
        h = a.demand_history[item.id]
        n = len(h["values"])
        if n < 4:
            continue
        pts = []
        for k in range(min(months, n - 3), 0, -1):
            idx = n - k
            label = h["labels"][idx]
            snap = snaps.get((item.id, label))
            point = {"month": label, "actual": h["values"][idx]}
            if snap:
                point.update({"predicted": round(snap.predicted, 1), "low": round(snap.low, 1),
                              "high": round(snap.high, 1), "source": "saved"})
            else:
                last_month = int(h["labels"][idx - 1][5:7])
                jobs.append({"history": h["values"][:idx], "last_month": last_month})
                owners.append(point)
                point["source"] = "backtest"
            pts.append(point)
        items_out.append({"item_id": item.id, "item": item.name, "unit": item.unit, "points": pts})
    if jobs:
        for point, res in zip(owners, demand_model.forecast_many(jobs)):
            m = res["months"][0]
            point.update({"predicted": round(m["point"], 1), "low": round(m["low"], 1), "high": round(m["high"], 1)})
    summary = insights.accuracy_summary(items_out)
    summary["note"] = ("Saved forecasts are compared with what really happened. For months before the system kept "
                       "forecasts, the model is re-run using only the data available at the time (backtest).")
    return summary


# ----------------------------------------------------------------------------- #
# One-click purchase orders
# ----------------------------------------------------------------------------- #
def _next_po_number(org) -> str:
    prefix = f"PO-{timezone.localdate():%y%m}-"
    n = PurchaseOrder.objects.filter(organization=org, number__startswith=prefix).count() + 1
    while PurchaseOrder.objects.filter(organization=org, number=f"{prefix}{n:03d}").exists():
        n += 1
    return f"{prefix}{n:03d}"


def create_orders_from_plan(org, user, item_ids=None, within_budget_only: bool = False) -> list:
    """Group the recommended purchases by supplier and create one draft order per supplier."""
    a = Analysis(org)
    rows = [p for p in a.plan["items"] if p["quantity"] > 0]
    if item_ids:
        wanted = {int(i) for i in item_ids}
        rows = [p for p in rows if p["item_id"] in wanted]
    if within_budget_only:
        rows = [p for p in rows if p.get("within_budget") is not False]
    groups = defaultdict(list)
    for p in rows:
        groups[p["supplier"]["id"] if p["supplier"] else None].append(p)
    suppliers = {s.id: s for s in Supplier.objects.filter(organization=org, id__in=[k for k in groups if k])}
    orders = []
    today = timezone.localdate()
    for sup_id, lines in groups.items():
        sup = suppliers.get(sup_id)
        po = PurchaseOrder.objects.create(
            organization=org, number=_next_po_number(org), supplier=sup, created_by=user,
            expected_date=today + timedelta(days=sup.delivery_days if sup else 3),
            note="Created from the purchase plan")
        PurchaseOrderLine.objects.bulk_create([
            PurchaseOrderLine(order=po, item_id=p["item_id"], quantity=p["quantity"],
                              unit_price=round(p["unit_price"] or 0, 2)) for p in lines])
        orders.append(po)
    return orders


def wa_phone(phone: str) -> str | None:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("880"):
        return digits
    if digits.startswith("01") and len(digits) == 11:
        return "88" + digits
    return digits or None


def order_message(po) -> str:
    org = po.organization
    lines = [f"Purchase order {po.number} from {org.name}", ""]
    for i, ln in enumerate(po.lines.select_related("item").all(), start=1):
        lines.append(f"{i}. {ln.item.name} - {float(ln.quantity):g} {ln.item.unit}"
                     + (f" @ {float(ln.unit_price):,.2f}" if ln.unit_price else ""))
    lines += ["", f"Total: {org.currency} {float(po.total):,.2f}"]
    if po.expected_date:
        lines.append(f"Please deliver by {po.expected_date:%d %b %Y}.")
    lines.append("Thank you.")
    return "\n".join(lines)


def order_payload(po) -> dict:
    from urllib.parse import quote
    lines = list(po.lines.select_related("item").all())
    msg = order_message(po)
    phone = wa_phone(po.supplier.phone) if po.supplier else None
    return {
        "id": po.id, "number": po.number, "status": po.status,
        "supplier": ({"id": po.supplier.id, "name": po.supplier.name, "phone": po.supplier.phone,
                      "email": po.supplier.email, "delivery_days": po.supplier.delivery_days} if po.supplier else None),
        "expected_date": po.expected_date.isoformat() if po.expected_date else None,
        "note": po.note, "created_at": po.created_at, "sent_at": po.sent_at, "received_at": po.received_at,
        "created_by": (po.created_by.profile.display_name or po.created_by.username) if po.created_by else None,
        "total": round(sum(_f(ln.quantity) * _f(ln.unit_price) for ln in lines), 2),
        "lines": [{"id": ln.id, "item_id": ln.item_id, "item": ln.item.name, "unit": ln.item.unit,
                   "quantity": _f(ln.quantity), "unit_price": _f(ln.unit_price),
                   "line_total": round(_f(ln.quantity) * _f(ln.unit_price), 2),
                   "received_qty": None if ln.received_qty is None else _f(ln.received_qty)} for ln in lines],
        "message": msg,
        "whatsapp_url": f"https://wa.me/{phone}?text={quote(msg)}" if phone else f"https://wa.me/?text={quote(msg)}",
        "email_url": (f"mailto:{po.supplier.email}?subject={quote('Purchase order ' + po.number)}&body={quote(msg)}"
                      if po.supplier and po.supplier.email else None),
    }


def receive_order(po, user, received: dict) -> list:
    """Record a purchase for every received line and close the order."""
    today = timezone.localdate()
    created = []
    for ln in po.lines.all():
        qty = received.get(ln.id, ln.quantity)
        ln.received_qty = qty
        ln.save(update_fields=["received_qty"])
        if qty and float(qty) > 0:
            created.append(Transaction.objects.create(
                organization=po.organization, kind=Transaction.PURCHASE, item=ln.item, quantity=qty,
                unit_cost=ln.unit_price, supplier=po.supplier, date=today, note=f"Received on {po.number}",
                created_by=user))
    po.status = PurchaseOrder.RECEIVED
    po.received_at = timezone.now()
    po.save(update_fields=["status", "received_at"])
    return created
