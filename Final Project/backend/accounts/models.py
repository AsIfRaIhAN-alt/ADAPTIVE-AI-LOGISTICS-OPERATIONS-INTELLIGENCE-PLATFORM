from django.conf import settings
from django.db import models

from .roles import ADMIN, ROLE_CHOICES


class Organization(models.Model):
    TYPE_CHOICES = [
        ("education", "Educational institution"),
        ("retail", "Retail shop / supershop"),
        ("other", "Other"),
    ]
    name = models.CharField(max_length=150, unique=True)
    org_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="education")
    currency = models.CharField(max_length=8, default="BDT")
    monthly_budget = models.DecimalField(
        max_digits=14, decimal_places=2, default=0,
        help_text="Monthly purchasing budget. 0 means no budget is set.",
    )
    cash_on_hand = models.DecimalField(max_digits=14, decimal_places=2, default=0,
                                       help_text="Cash and bank balance today, used by the cash-flow forecast.")
    target_margin_pct = models.DecimalField(max_digits=5, decimal_places=2, default=20,
                                            help_text="Profit margin the price advisor aims for.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Profile(models.Model):
    THEME_CHOICES = [("light", "Light"), ("dark", "Dark"), ("system", "System")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="members")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ADMIN)
    display_name = models.CharField(max_length=120, blank=True)
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default="system")

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class OrgOwned(models.Model):
    """Base class for every record that belongs to one organization (NFR3)."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="+")

    class Meta:
        abstract = True
