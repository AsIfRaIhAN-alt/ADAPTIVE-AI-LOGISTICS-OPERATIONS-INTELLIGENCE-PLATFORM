from django.db.models import Count, Max, Q, Sum
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from inventory.views import OrgScopedViewSet

from .models import Customer, Expense, Invoice
from .serializers import CustomerSerializer, ExpenseSerializer, InvoiceSerializer, PaymentSerializer


class CustomerViewSet(OrgScopedViewSet):
    model = Customer
    serializer_class = CustomerSerializer
    read_perm = "customers"
    write_perm = "customers"

    def get_queryset(self):
        qs = super().get_queryset().annotate(
            n_invoices=Count("invoices"),
            spent=Sum("invoices__total"),
            paid=Sum("invoices__paid_amount"),
            last_date=Max("invoices__date"),
        )
        q = self.request.query_params.get("q")
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q))
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.request.method == "GET":
            from intelligence.services import customer_segments
            ctx["segments"] = customer_segments(self.org())
        return ctx

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        customer = self.get_object()
        invoices = Invoice.objects.filter(organization=self.org(), customer=customer).prefetch_related("lines__item")
        return Response(InvoiceSerializer(invoices[:100], many=True, context={"request": request}).data)


class InvoiceViewSet(OrgScopedViewSet):
    model = Invoice
    serializer_class = InvoiceSerializer
    read_perm = "sales_view"
    write_perm = "sales_edit"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset().select_related("customer").prefetch_related("lines__item")
        params = self.request.query_params
        if params.get("customer"):
            qs = qs.filter(customer_id=params["customer"])
        if params.get("status") == "unpaid":
            from django.db.models import F
            qs = qs.filter(paid_amount__lt=F("total"))
        if params.get("from"):
            qs = qs.filter(date__gte=params["from"])
        if params.get("to"):
            qs = qs.filter(date__lte=params["to"])
        if params.get("q"):
            qs = qs.filter(Q(number__icontains=params["q"]) | Q(customer__name__icontains=params["q"]))
        return qs[: int(params.get("limit", 200))] if self.action == "list" else qs

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        invoice = self.get_object()
        s = PaymentSerializer(data=request.data, context={"invoice": invoice})
        s.is_valid(raise_exception=True)
        invoice.paid_amount += s.validated_data["amount"]
        invoice.save(update_fields=["paid_amount"])
        return Response(InvoiceSerializer(invoice, context={"request": request}).data, status=status.HTTP_200_OK)


class ExpenseViewSet(OrgScopedViewSet):
    model = Expense
    serializer_class = ExpenseSerializer
    read_perm = "finance"
    write_perm = "finance"

    def get_queryset(self):
        qs = super().get_queryset().select_related("department")
        return qs[:300] if self.action == "list" else qs
