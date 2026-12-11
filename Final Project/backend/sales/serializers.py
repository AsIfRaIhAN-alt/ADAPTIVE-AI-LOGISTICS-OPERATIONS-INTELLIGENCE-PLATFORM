from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from inventory.models import Item
from inventory.serializers import OrgSerializer, not_in_future
from inventory.stock import stock_of

from .models import Customer, Expense, Invoice, InvoiceLine


class CustomerSerializer(OrgSerializer):
    invoices = serializers.IntegerField(source="n_invoices", read_only=True, default=0)
    total_spent = serializers.DecimalField(source="spent", max_digits=14, decimal_places=2, read_only=True, default=0)
    balance = serializers.SerializerMethodField()
    last_purchase = serializers.DateField(source="last_date", read_only=True, default=None)
    segment = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = ["id", "name", "kind", "phone", "email", "address", "invoices", "total_spent", "balance",
                  "last_purchase", "segment", "created_at"]
        read_only_fields = ["created_at"]

    def get_balance(self, obj):
        spent = getattr(obj, "spent", None) or Decimal("0")
        paid = getattr(obj, "paid", None) or Decimal("0")
        return max(Decimal("0"), spent - paid)

    def get_segment(self, obj):
        return (self.context.get("segments") or {}).get(obj.id)


class InvoiceLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    unit = serializers.CharField(source="item.unit", read_only=True)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = InvoiceLine
        fields = ["id", "item", "item_name", "unit", "quantity", "unit_price", "line_total"]


class InvoiceSerializer(OrgSerializer):
    lines = InvoiceLineSerializer(many=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="Walk-in customer")
    status = serializers.CharField(read_only=True)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    paid_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)

    class Meta:
        model = Invoice
        fields = ["id", "number", "customer", "customer_name", "date", "discount", "total", "paid_amount",
                  "balance", "status", "note", "lines", "created_at"]
        read_only_fields = ["total", "created_at"]

    def validate_date(self, value):
        return not_in_future(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is not None:
            return attrs  # lines cannot be edited after the sale; only note/payment
        org = self._org()
        lines = attrs.get("lines") or []
        if not lines:
            raise serializers.ValidationError({"lines": ["Add at least one item."]})
        per_item = defaultdict(Decimal)
        subtotal = Decimal("0")
        for i, line in enumerate(lines):
            item: Item = line["item"]
            if item.organization_id != org.id:
                raise serializers.ValidationError({"lines": [f"Line {i + 1}: item not found."]})
            if line["quantity"] <= 0:
                raise serializers.ValidationError({"lines": [f"Line {i + 1}: quantity must be greater than zero."]})
            if line.get("unit_price") is None:
                line["unit_price"] = item.sell_price
            if line["unit_price"] < 0:
                raise serializers.ValidationError({"lines": [f"Line {i + 1}: price cannot be negative."]})
            per_item[item] += line["quantity"]
            subtotal += line["quantity"] * line["unit_price"]
        for item, qty in per_item.items():
            available = Decimal(str(stock_of(org, item.id, attrs["date"])))
            if qty > available:
                raise serializers.ValidationError(
                    {"lines": [f"{item.name}: only {available:g} {item.unit} in stock on {attrs['date']}."]})
        discount = attrs.get("discount") or Decimal("0")
        if discount < 0 or discount > subtotal:
            raise serializers.ValidationError({"discount": ["Discount must be between 0 and the subtotal."]})
        paid = attrs.get("paid_amount")
        if paid is not None and (paid < 0 or paid > subtotal - discount):
            raise serializers.ValidationError({"paid_amount": ["Paid amount must be between 0 and the total."]})
        number = (attrs.get("number") or "").strip()
        if number and Invoice.objects.filter(organization=org, number=number).exists():
            raise serializers.ValidationError({"number": ["This invoice number already exists."]})
        return attrs

    @transaction.atomic
    def create(self, data):
        lines = data.pop("lines")
        org = data["organization"]
        paid = data.pop("paid_amount", None)
        if not (data.get("number") or "").strip():
            data["number"] = next_invoice_number(org, data["date"])
        invoice = Invoice.objects.create(**data)
        InvoiceLine.objects.bulk_create([InvoiceLine(invoice=invoice, **line) for line in lines])
        invoice.recalculate()
        invoice.paid_amount = invoice.total if paid is None else paid
        invoice.save(update_fields=["total", "paid_amount"])
        return invoice

    def update(self, instance, data):
        instance.note = data.get("note", instance.note)
        instance.save(update_fields=["note"])
        return instance


def next_invoice_number(org, day) -> str:
    prefix = f"INV-{day:%y%m}-"
    n = Invoice.objects.filter(organization=org, number__startswith=prefix).count() + 1
    while Invoice.objects.filter(organization=org, number=f"{prefix}{n:04d}").exists():
        n += 1
    return f"{prefix}{n:04d}"


class PaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)

    def validate_amount(self, value):
        invoice = self.context["invoice"]
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than zero.")
        if value > invoice.balance:
            raise serializers.ValidationError(f"Amount is more than the balance of {invoice.balance}.")
        return value


class ExpenseSerializer(OrgSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)

    class Meta:
        model = Expense
        fields = ["id", "category", "amount", "date", "department", "department_name", "note"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than zero.")
        return value

    def validate_date(self, value):
        return not_in_future(value)
