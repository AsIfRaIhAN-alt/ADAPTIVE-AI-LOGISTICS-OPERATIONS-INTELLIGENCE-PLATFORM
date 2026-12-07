from django.contrib.auth.models import User
from django.db import models


class Organization(models.Model):
    """SRS FR1. org_type is stored so other organization types can be added later."""
    TYPE_EDUCATIONAL = "educational"
    TYPE_CHOICES = [(TYPE_EDUCATIONAL, "Educational institution")]
    FONT_FAMILY_CHOICES = [
        ("inter", "Inter"),
        ("manrope", "Manrope"),
        ("nunito_sans", "Nunito Sans"),
    ]

    name = models.CharField(max_length=120, unique=True)
    org_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default=TYPE_EDUCATIONAL)
    font_family = models.CharField(max_length=20, choices=FONT_FAMILY_CHOICES, default="inter")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Profile(models.Model):
    """Links a Django user to one organization and one role (SRS FR2, NFR3, NFR4)."""
    ROLE_ADMIN = "organization_administrator"
    ROLE_PROCUREMENT = "procurement_officer"
    ROLE_INVENTORY = "inventory_manager"
    ROLE_FINANCE = "finance_department"
    ROLE_INSTITUTION = "institution_management"

    # Compatibility aliases for existing data-entry and demo helpers.
    ROLE_MANAGER = ROLE_PROCUREMENT
    ROLE_STORE = ROLE_INVENTORY
    ROLE_CHOICES = [
        (ROLE_PROCUREMENT, "Procurement Officer"),
        (ROLE_INVENTORY, "Inventory Manager"),
        (ROLE_ADMIN, "Organization Administrator"),
        (ROLE_FINANCE, "Finance Department"),
        (ROLE_INSTITUTION, "Institution Management"),
    ]
    THEME_CHOICES = [
        ("light", "Light"),
        ("dark", "Dark"),
        ("system", "System"),
    ]
    LANGUAGE_CHOICES = [
        ("en", "English"),
        ("bn", "Bangla"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="members")
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)
    display_name = models.CharField(max_length=120, blank=True)
    avatar = models.TextField(blank=True)
    theme = models.CharField(max_length=8, choices=THEME_CHOICES, default="system")
    language = models.CharField(max_length=2, choices=LANGUAGE_CHOICES, default="en")

    def __str__(self):
        return f"{self.user.username} ({self.role}) @ {self.organization.name}"


class RolePermission(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="role_permissions")
    role = models.CharField(max_length=32, choices=Profile.ROLE_CHOICES)
    permissions = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("organization", "role"), name="unique_org_role_permission"),
        ]

    def __str__(self):
        return f"{self.role} @ {self.organization.name}"
