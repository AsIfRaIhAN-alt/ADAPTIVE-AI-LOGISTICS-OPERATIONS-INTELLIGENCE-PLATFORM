from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from accounts.models import OrgOwned


class Department(OrgOwned):
    name = models.CharField(max_length=120)
    monthly_budget = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        unique_together = [("organization", "name")]
        ordering = ["name"]

    def __str__(self):
        return self.name


class Category(OrgOwned):
    name = models.CharField(max_length=120)

    class Meta:
        unique_together = [("organization", "name")]
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Item(OrgOwned):
    """A product or supply. Names accept Bangla and English (NFR11)."""

    name = models.CharField(max_length=150)
    sku = models.CharField(max_length=60, blank=True)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="items")
    unit = models.CharField(max_length=30, default="pcs")
    sell_price = models.DecimalField(max_digits=12, decimal_places=2, default=0,
                                     help_text="Selling price for items sold to customers (0 = not sold).")
    shelf_life_days = models.PositiveIntegerField(null=True, blank=True)
    max_stock = models.PositiveIntegerField(null=True, blank=True, help_text="Storage capacity")
    is_active = models.BooleanField(default=True)
    market_watch = models.BooleanField(default=True, help_text="Let the AI research this item's market price weekly")
    market_hint = models.CharField(max_length=150, blank=True,
                                   help_text="Optional extra words for the market search, e.g. brand or size")
    tcb_product = models.CharField(max_length=200, blank=True,
                                   help_text="TCB commodity name chosen by the user (empty = match automatically)")
    tcb_factor = models.FloatField(null=True, blank=True,
                                   help_text="How many TCB units make one of our units (e.g. 3 when a dozen eggs = 3 hali)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("organization", "name")]
        ordering = ["name"]

    def __str__(self):
        return self.name


class Supplier(OrgOwned):
    KIND_CHOICES = [("corporate", "Corporate"), ("dealer", "Dealer"), ("other", "Other")]
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="dealer")
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    delivery_days = models.PositiveSmallIntegerField(default=3)
    quality_rating = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(5)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("organization", "name")]
        ordering = ["name"]

    def __str__(self):
        return self.name


class SupplierPrice(OrgOwned):
    """A supplier's unit price for an item on a date (FR5, FR18)."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="prices")
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="prices")
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["organization", "item", "date"])]


class Transaction(OrgOwned):
    """Stock movement: a purchase (in), consumption (out) or a physical count."""

    PURCHASE, CONSUMPTION, COUNT = "purchase", "consumption", "count"
    KIND_CHOICES = [(PURCHASE, "Purchase"), (CONSUMPTION, "Consumption / issue"), (COUNT, "Stock count")]

    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="transactions")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    date = models.DateField()
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["organization", "item", "date"])]

    @property
    def total_cost(self):
        if self.kind == self.PURCHASE and self.unit_cost is not None:
            return self.quantity * self.unit_cost
        return None
