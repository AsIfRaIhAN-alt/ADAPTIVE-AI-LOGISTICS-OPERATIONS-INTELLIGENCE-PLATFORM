from django.conf import settings
from django.db import models

from accounts.models import OrgOwned
from inventory.models import Item, Supplier, Transaction


class ItemMemory(OrgOwned):
    """Organizational Memory (SRS: Org_Profile): how this organization really
    orders an item compared with the recommendation (FR13)."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="memory")
    factor = models.FloatField(default=1.0)
    decisions = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("organization", "item")]


class Recommendation(OrgOwned):
    """Snapshot of a recommendation at the moment a user decided on it."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="recommendations")
    recommended_qty = models.PositiveIntegerField()
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    risk_level = models.CharField(max_length=20)
    urgency = models.CharField(max_length=10)
    order_by = models.DateField(null=True, blank=True)
    reasons = models.JSONField(default=list)
    snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Decision(OrgOwned):
    """The user's final decision on a recommendation (FR12, FR17)."""

    ACCEPT, MODIFY, REJECT = "accept", "modify", "reject"
    ACTION_CHOICES = [(ACCEPT, "Accepted"), (MODIFY, "Modified"), (REJECT, "Rejected")]

    recommendation = models.OneToOneField(Recommendation, on_delete=models.CASCADE, related_name="decision")
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    final_qty = models.PositiveIntegerField()
    reason = models.CharField(max_length=500, blank=True)
    learn = models.BooleanField(default=True, help_text="User confirmed the decision may be learned from")
    learned = models.BooleanField(default=False)
    purchase = models.ForeignKey(Transaction, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decided_at"]


class AlertDismissal(OrgOwned):
    key = models.CharField(max_length=160)
    dismissed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("organization", "key")]


class PurchaseOrder(OrgOwned):
    """An order to one supplier, usually created in one click from the purchase plan."""

    DRAFT, SENT, RECEIVED, CANCELLED = "draft", "sent", "received", "cancelled"
    STATUS_CHOICES = [(DRAFT, "Draft"), (SENT, "Sent"), (RECEIVED, "Received"), (CANCELLED, "Cancelled")]
    OPEN = (DRAFT, SENT)

    number = models.CharField(max_length=40)
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=DRAFT)
    expected_date = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("organization", "number")]

    @property
    def total(self):
        return sum((ln.quantity * ln.unit_price for ln in self.lines.all()), 0)


class PurchaseOrderLine(models.Model):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="+")
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    received_qty = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)


class ForecastSnapshot(OrgOwned):
    """The first forecast made for an item and month, kept to measure accuracy later."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    month = models.CharField(max_length=7)  # YYYY-MM the forecast is for
    predicted = models.FloatField()
    low = models.FloatField()
    high = models.FloatField()
    method = models.CharField(max_length=30)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("organization", "item", "month")]


class MarketSnapshot(OrgOwned):
    """One web-research result for an item, made by the market agent."""

    OK, ERROR = "ok", "error"
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="market_snapshots")
    status = models.CharField(max_length=10, default=OK)
    checked_at = models.DateTimeField(auto_now_add=True)
    trigger = models.CharField(max_length=20, default="schedule")  # new_item, schedule, manual
    price_low = models.FloatField(null=True, blank=True)
    price_typical = models.FloatField(null=True, blank=True)
    price_high = models.FloatField(null=True, blank=True)
    price_trend = models.CharField(max_length=10, default="unknown")
    demand_signal = models.CharField(max_length=10, default="unknown")
    confidence = models.CharField(max_length=10, default="low")
    data = models.JSONField(default=dict)  # notes, summary, sources, queries, usage
    error = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-checked_at"]
        indexes = [models.Index(fields=["organization", "item", "checked_at"])]


class TcbReport(models.Model):
    """A downloaded TCB daily retail price report (shared by all organizations)."""

    report_date = models.DateField(null=True, blank=True)
    file_url = models.URLField(max_length=500, blank=True)
    rows = models.JSONField(default=dict)  # parsed report: items, lag_dates
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fetched_at"]
