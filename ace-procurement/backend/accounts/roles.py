from .models import Profile, RolePermission


PERMISSION_CHOICES = (
    ("dashboard", "Dashboard"),
    ("planning", "Planning"),
    ("forecast", "Demand forecast"),
    ("inventory_view", "View inventory"),
    ("inventory_edit", "Edit inventory"),
    ("transactions_view", "View transactions"),
    ("transactions_edit", "Edit transactions"),
    ("analytics", "Analytics"),
)
PERMISSION_KEYS = tuple(key for key, _ in PERMISSION_CHOICES)

DEFAULT_ROLE_PERMISSIONS = {
    Profile.ROLE_ADMIN: PERMISSION_KEYS,
    Profile.ROLE_PROCUREMENT: PERMISSION_KEYS,
    Profile.ROLE_INVENTORY: (
        "dashboard", "forecast", "inventory_view", "inventory_edit",
        "transactions_view", "transactions_edit",
    ),
    Profile.ROLE_FINANCE: (
        "dashboard", "inventory_view", "transactions_view", "analytics",
    ),
    Profile.ROLE_INSTITUTION: (
        "dashboard", "planning", "forecast", "inventory_view",
        "transactions_view", "analytics",
    ),
}


def permissions_for(profile):
    if profile.role == Profile.ROLE_ADMIN:
        return frozenset(PERMISSION_KEYS)
    role_permissions = RolePermission.objects.filter(
        organization_id=profile.organization_id,
        role=profile.role,
    ).only("permissions").first()
    if role_permissions is None:
        return frozenset(DEFAULT_ROLE_PERMISSIONS[profile.role])
    return frozenset(
        permission for permission in role_permissions.permissions
        if permission in PERMISSION_KEYS
    )
