from django.utils import timezone
from rest_framework import serializers

from .models import Category, Department, Item, Supplier, SupplierPrice, Transaction
from .stock import stock_of


class OrgSerializer(serializers.ModelSerializer):
    """Rejects references to records of another organization (NFR3)."""

    def _org(self):
        return self.context["request"].user.profile.organization

    def validate(self, attrs):
        org = self._org()
        for name, value in attrs.items():
            if hasattr(value, "organization_id") and value.organization_id != org.id:
                raise serializers.ValidationError({name: ["Not found."]})
        return attrs


def not_in_future(value):
    if value > timezone.localdate():
        raise serializers.ValidationError("Date cannot be in the future.")
    return value


class DepartmentSerializer(OrgSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "monthly_budget"]

    def validate_name(self, value):
        qs = Department.objects.filter(organization=self._org(), name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A department with this name exists.")
        return value.strip()


class CategorySerializer(OrgSerializer):
    class Meta:
        model = Category
        fields = ["id", "name"]

    def validate_name(self, value):
        qs = Category.objects.filter(organization=self._org(), name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A category with this name exists.")
        return value.strip()


class ItemSerializer(OrgSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    stock = serializers.SerializerMethodField()

    class Meta:
        model = Item
        fields = ["id", "name", "sku", "category", "category_name", "unit", "sell_price",
                  "shelf_life_days", "max_stock", "is_active", "market_watch", "market_hint", "tcb_product", "tcb_factor", "stock"]

    def get_stock(self, obj):
        levels = self.context.get("stock_levels")
        return levels.get(obj.id, 0.0) if levels is not None else None

    def validate_name(self, value):
        qs = Item.objects.filter(organization=self._org(), name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("An item with this name exists.")
        return value.strip()

    def validate_tcb_factor(self, value):
        if value is not None and not 0 < value <= 10000:
            raise serializers.ValidationError("Enter a positive number.")
        return value

    def validate_sell_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Price cannot be negative.")
        return value


class SupplierSerializer(OrgSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "kind", "phone", "email", "delivery_days", "quality_rating"]

    def validate_name(self, value):
        qs = Supplier.objects.filter(organization=self._org(), name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A supplier with this name exists.")
        return value.strip()


class SupplierPriceSerializer(OrgSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)

    class Meta:
        model = SupplierPrice
        fields = ["id", "item", "item_name", "supplier", "supplier_name", "unit_price", "date"]

    def validate_unit_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Price must be greater than zero.")
        return value

    def validate_date(self, value):
        return not_in_future(value)


class TransactionSerializer(OrgSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    unit = serializers.CharField(source="item.unit", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    total_cost = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Transaction
        fields = ["id", "kind", "item", "item_name", "unit", "quantity", "unit_cost", "total_cost",
                  "supplier", "supplier_name", "department", "department_name", "date", "note", "created_at"]
        read_only_fields = ["created_at"]

    def validate_date(self, value):
        return not_in_future(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        qty = attrs.get("quantity", getattr(self.instance, "quantity", None))
        item = attrs.get("item", getattr(self.instance, "item", None))
        day = attrs.get("date", getattr(self.instance, "date", None))
        if qty is None or qty < 0 or (qty == 0 and kind != Transaction.COUNT):
            raise serializers.ValidationError({"quantity": ["Quantity must be greater than zero."]})
        unit_cost = attrs.get("unit_cost", getattr(self.instance, "unit_cost", None))
        if unit_cost is not None and unit_cost < 0:
            raise serializers.ValidationError({"unit_cost": ["Cost cannot be negative."]})
        if kind == Transaction.PURCHASE and unit_cost is None:
            raise serializers.ValidationError({"unit_cost": ["Enter the unit cost of the purchase."]})
        if kind == Transaction.CONSUMPTION and item is not None and day is not None:
            available = stock_of(self._org(), item.id, day,
                                 exclude_transaction=self.instance.pk if self.instance else None)
            if qty > available:
                raise serializers.ValidationError(
                    {"quantity": [f"Only {available:g} {item.unit} in stock on {day}."]})
        return attrs
