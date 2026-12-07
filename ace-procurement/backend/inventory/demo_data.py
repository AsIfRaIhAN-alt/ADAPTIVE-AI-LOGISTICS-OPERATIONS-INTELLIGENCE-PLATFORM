from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from .models import Item, Supplier, SupplierPrice, Transaction


ITEMS = (
    ("A4 Paper Ream", "ream", 450, 520, 12, 180, 0.08),
    ("Printer Toner", "cartridge", 40, 3200, 12, 55, 0.05),
    ("Whiteboard Marker", "box", 120, 180, 12, 520, -0.03),
    ("Floor Cleaner", "litre", 90, 240, 12, 100, 0.00),
    ("Lab Gloves", "box", 60, 450, 4, 30, 0.04),
)
SUPPLIERS = (
    ("Meridian Corporate Supply", 2, 1.00),
    ("Dhaka Dealer Traders", 4, 0.97),
    ("CampusMart Wholesale", 3, 1.03),
)
DEPARTMENTS = ("CSE", "EEE", "BBA", "Library", "Admin Office")
SEMESTER_START_MONTHS = {1, 5, 9}


def _add_months(value, offset):
    total = value.year * 12 + value.month - 1 + offset
    return date(total // 12, total % 12 + 1, 1)


def create_demo_data(organization, created_by, seed=42):
    """Create clearly synthetic inventory history for a new demo workspace."""
    rng = np.random.default_rng(seed)
    suppliers = [
        (Supplier.objects.create(organization=organization, name=name, delivery_days=days), factor)
        for name, days, factor in SUPPLIERS
    ]
    this_month = date.today().replace(day=1)
    for name, unit, base, price, months, stock_now, drift in ITEMS:
        item = Item.objects.create(organization=organization, name=name, unit=unit)
        first = _add_months(this_month, -months)
        Transaction.objects.create(
            organization=organization,
            item=item,
            kind=Transaction.INVENTORY_COUNT,
            quantity=base * 2,
            date=first,
            created_by=created_by,
        )
        for month_index in range(months):
            month_start = _add_months(first, month_index)
            demand = base * (1.0 + 0.012 * month_index)
            if month_start.month in SEMESTER_START_MONTHS:
                demand *= 1.3
            demand = max(int(demand * rng.normal(1.0, 0.07)), 1)
            supplier, factor = suppliers[month_index % len(suppliers)]
            Transaction.objects.create(
                organization=organization,
                item=item,
                kind=Transaction.PURCHASE,
                quantity=demand,
                unit_price=Decimal(str(round(price * factor, 2))),
                supplier=supplier,
                date=month_start,
                created_by=created_by,
            )
            parts = np.diff(np.sort(np.concatenate(([0], rng.integers(1, demand, 3), [demand]))))
            for index, quantity in enumerate(parts):
                if quantity < 1:
                    continue
                Transaction.objects.create(
                    organization=organization,
                    item=item,
                    kind=Transaction.CONSUMPTION,
                    quantity=int(quantity),
                    department=DEPARTMENTS[(month_index + index) % len(DEPARTMENTS)],
                    date=month_start + timedelta(days=4 + index * 7),
                    created_by=created_by,
                )
        Transaction.objects.create(
            organization=organization,
            item=item,
            kind=Transaction.INVENTORY_COUNT,
            quantity=stock_now,
            date=this_month,
            created_by=created_by,
        )
        for price_index in range(6):
            recorded_on = _add_months(this_month, -(5 - price_index))
            trend = 1 + drift * (price_index / 5)
            for supplier, factor in suppliers:
                SupplierPrice.objects.create(
                    item=item,
                    supplier=supplier,
                    recorded_on=recorded_on,
                    unit_price=Decimal(
                        str(round(price * factor * trend * rng.normal(1.0, 0.005), 2))
                    ),
                )
    return len(ITEMS)
