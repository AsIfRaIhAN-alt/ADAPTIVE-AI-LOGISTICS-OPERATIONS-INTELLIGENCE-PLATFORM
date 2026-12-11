from decimal import Decimal

from django.conf import settings
from django.db import models

from accounts.models import OrgOwned
from inventory.models import Department, Item


class Customer(OrgOwned):
    KIND_CHOICES = [("individual", "Individual"), ("student", "Student"), ("staff", "Staff"),
                    ("business", "Business")]
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="individual")
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Invoice(OrgOwned):
    """A sale. customer is empty for walk-in sales (not used in RFM)."""

    number = models.CharField(max_length=40)
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    date = models.DateField()
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("organization", "number")]
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["organization", "date"])]

    @property
    def balance(self) -> Decimal:
        return max(Decimal("0"), self.total - self.paid_amount)

    @property
    def status(self) -> str:
        if self.paid_amount >= self.total:
            return "paid"
        return "partial" if self.paid_amount > 0 else "unpaid"

    def recalculate(self):
        subtotal = sum((line.quantity * line.unit_price for line in self.lines.all()), Decimal("0"))
        self.total = max(Decimal("0"), subtotal - self.discount)


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="sale_lines")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    @property
    def line_total(self):
        return self.quantity * self.unit_price


class Expense(OrgOwned):
    CATEGORY_CHOICES = [("rent", "Rent"), ("salary", "Salaries"), ("utilities", "Utilities"),
                        ("transport", "Transport"), ("maintenance", "Maintenance"), ("other", "Other")]
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField()
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
