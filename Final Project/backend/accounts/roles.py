"""Roles and what each role may use (FR2, NFR4).

Roles follow the SRS user classes plus the department head added after
requirement elicitation. Finance data is limited to roles that need it.
"""

ADMIN = "admin"
MANAGER = "manager"
PROCUREMENT = "procurement"
FINANCE = "finance"
DEPT_HEAD = "dept_head"

ROLE_CHOICES = [
    (ADMIN, "System Administrator"),
    (MANAGER, "Administrator / Manager"),
    (PROCUREMENT, "Procurement / Store Officer"),
    (FINANCE, "Finance / Accounts"),
    (DEPT_HEAD, "Department Head"),
]
ROLE_LABELS = dict(ROLE_CHOICES)

PERMISSIONS = {
    "dashboard": "View the dashboard",
    "inventory_view": "View items, suppliers and stock",
    "inventory_edit": "Add and edit items, suppliers, prices and stock movements",
    "sales_view": "View sales and invoices",
    "sales_edit": "Create invoices and record payments",
    "customers": "View and edit customers",
    "forecast": "View demand and price forecasts",
    "recommendations": "View purchase recommendations",
    "decide": "Accept, modify or reject recommendations",
    "alerts": "View alerts",
    "rfm": "View RFM customer analysis",
    "finance": "View budgets, revenue, expenses and profit",
    "import_export": "Import and export CSV data",
    "team": "Manage users, departments and organization settings",
}

ALL = set(PERMISSIONS)

ROLE_PERMISSIONS = {
    ADMIN: ALL,
    MANAGER: ALL - {"team"},
    PROCUREMENT: {
        "dashboard", "inventory_view", "inventory_edit", "sales_view", "sales_edit", "customers",
        "forecast", "recommendations", "decide", "alerts", "import_export",
    },
    FINANCE: {
        "dashboard", "inventory_view", "sales_view", "customers", "alerts", "rfm", "finance",
        "recommendations", "import_export",
    },
    DEPT_HEAD: {
        "dashboard", "inventory_view", "forecast", "recommendations", "decide", "alerts", "finance",
    },
}


def has_perm(role: str, key: str) -> bool:
    return key in ROLE_PERMISSIONS.get(role, set())


def permissions_for(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))
