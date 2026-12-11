"""Synthetic starter data for a new organization.

Based on the elicitation at the campus supershop and Swapno: office and lab
supplies used by departments, and retail goods (eggs, noodles, drinks,
cosmetics, rice, oil) sold to students and staff. 36 months of history are
generated with the same generators used to train the models, plus:

* customers with different buying behaviour, so every RFM segment appears;
* supplier price lists with inflation, seasons and supply shocks;
* current stock set so the plan shows shortage, overstock and expiry cases;
* a short history for "Lab Gloves" to show the cold-start fallback;
* six confirmed past decisions for two items to show Organizational Memory;
* two unusual purchases for the anomaly detector.

The data is clearly simulated and is labelled as such in the interface.
"""
from __future__ import annotations

import calendar
import random
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
from django.db import transaction
from django.utils import timezone

from inventory.models import Category, Department, Item, Supplier, SupplierPrice, Transaction
from sales.models import Customer, Expense, Invoice, InvoiceLine

from .ml import synthetic
from .ml.personalization import update_factor
from .models import Decision, ItemMemory, Recommendation

HISTORY_MONTHS = 36

DEPARTMENTS = [("CSE Department", 45000), ("Administration Office", 60000),
               ("Science Lab", 55000), ("Campus Store", 0)]

SUPPLIERS = [
    # name, kind, delivery days, quality 1-5, phone
    ("Rahman Stationers", "dealer", 2, 4, "01711-000101"),
    ("Metro Office Supplies Ltd.", "corporate", 5, 5, "01811-000202"),
    ("BioLab Traders", "dealer", 4, 4, "01911-000303"),
    ("CleanPro Distributors", "corporate", 3, 3, "01611-000404"),
    ("FreshFarm Poultry", "dealer", 1, 4, "01511-000505"),
    ("Nova Consumer Goods Ltd.", "corporate", 4, 5, "01311-000606"),
    ("City Wholesale Market", "dealer", 2, 3, "01411-000707"),
]

# name, category, unit, use ("dept" or "sale"), base demand, season profile, amplitude,
# trend, price, price drift, price profile, shelf life, suppliers, department, stock cover (months)
CATALOG = [
    ("A4 Paper Ream", "Stationery", "ream", "dept", 420, "academic", 1.0, 0.006, 520, 0.007, "flat", None,
     ["Rahman Stationers", "Metro Office Supplies Ltd."], "Administration Office", 0.15),
    ("Printer Toner 85A", "Stationery", "pcs", "dept", 22, "academic", 0.8, 0.004, 3200, 0.003, "flat", None,
     ["Metro Office Supplies Ltd.", "Rahman Stationers"], "CSE Department", 1.3),
    ("Whiteboard Marker (box)", "Stationery", "box", "dept", 55, "academic", 1.0, 0.0, 380, 0.004, "flat", None,
     ["Rahman Stationers"], "CSE Department", 5.0),
    ("Lab Ethanol 70%", "Laboratory", "litre", "dept", 60, "academic", 0.9, 0.005, 240, 0.006, "flat", 365,
     ["BioLab Traders"], "Science Lab", 0.9),
    ("Lab Gloves (box of 100)", "Laboratory", "box", "dept", 38, "academic", 0.6, 0.0, 650, 0.004, "flat", None,
     ["BioLab Traders", "Metro Office Supplies Ltd."], "Science Lab", 0.3),
    ("Floor Cleaner 5L", "Cleaning", "can", "dept", 32, "flat", 0.0, 0.0, 850, 0.005, "flat", None,
     ["CleanPro Distributors", "City Wholesale Market"], "Administration Office", 4.5),
    ("Tissue Roll (6 pack)", "Cleaning", "pack", "dept", 210, "academic", 0.5, 0.004, 95, 0.006, "flat", None,
     ["CleanPro Distributors", "City Wholesale Market"], "Administration Office", 1.1),
    ("Brown Eggs (dozen)", "Fresh Food", "dozen", "sale", 300, "winter", 1.0, 0.004, 150, 0.008, "harvest", 21,
     ["FreshFarm Poultry", "City Wholesale Market"], "Campus Store", 1.4),
    ("Instant Noodles", "Packaged Food", "pack", "sale", 640, "academic", 1.0, 0.008, 20, 0.006, "flat", 240,
     ["Nova Consumer Goods Ltd.", "City Wholesale Market"], "Campus Store", 0.2),
    ("Biscuits (family pack)", "Packaged Food", "pack", "sale", 430, "festive", 0.6, 0.004, 45, 0.005, "festive", 180,
     ["Nova Consumer Goods Ltd.", "City Wholesale Market"], "Campus Store", 1.0),
    ("Soft Drink 500ml", "Beverages", "bottle", "sale", 380, "summer", 1.0, 0.006, 32, 0.009, "flat", 270,
     ["Nova Consumer Goods Ltd.", "City Wholesale Market"], "Campus Store", 0.8),
    ("Drinking Water 1L", "Beverages", "bottle", "sale", 720, "summer", 1.0, 0.005, 18, 0.004, "flat", 365,
     ["City Wholesale Market", "Nova Consumer Goods Ltd."], "Campus Store", 0.45),
    ("Body Lotion 200ml", "Cosmetics", "bottle", "sale", 70, "winter", 1.2, 0.01, 230, 0.006, "flat", 720,
     ["Nova Consumer Goods Ltd."], "Campus Store", 1.0),
    ("Face Wash 100ml", "Cosmetics", "tube", "sale", 85, "flat", 0.0, 0.02, 190, 0.008, "flat", 720,
     ["Nova Consumer Goods Ltd.", "City Wholesale Market"], "Campus Store", 3.8),
    ("Shampoo 180ml", "Cosmetics", "bottle", "sale", 80, "festive", 0.8, 0.008, 210, 0.006, "festive", 720,
     ["Nova Consumer Goods Ltd."], "Campus Store", 1.2),
    ("Soybean Oil 1L", "Grocery", "bottle", "sale", 150, "festive", 0.7, 0.004, 165, 0.016, "festive", 365,
     ["City Wholesale Market", "Nova Consumer Goods Ltd."], "Campus Store", 0.7),
    ("চাল / Miniket Rice 5kg", "Grocery", "bag", "sale", 60, "festive", 0.5, 0.0, 380, 0.01, "lean", 365,
     ["City Wholesale Market"], "Campus Store", 1.0),
]
COLD_START_ITEM = "Lab Gloves (box of 100)"
MEMORY_ITEMS = {"A4 Paper Ream": 0.8, "Instant Noodles": 1.15}
MARGIN = 1.22

FIRST_NAMES = ["Nusrat", "Tanvir", "Farhana", "Rakib", "Sadia", "Imran", "Mim", "Arif", "Jannat", "Shuvo",
               "Tasnim", "Fahim", "Rumana", "Sabbir", "Lamia", "Nayeem", "Priya", "Hasib", "Sumaiya", "Rafi",
               "Anika", "Mehedi", "Tania", "Ashik", "Riya", "Zahid", "Nabila", "Kamrul", "Sharmin", "Tushar"]
LAST_NAMES = ["Rahman", "Hossain", "Akter", "Islam", "Ahmed", "Khan", "Chowdhury", "Sarker", "Das", "Karim"]

# persona: (count, monthly visit rate, months active window (from, to) counted back from now)
PERSONAS = {
    "champion": (8, 6.0, (36, 0)),
    "loyal": (10, 3.0, (30, 0)),
    "regular": (12, 1.4, (24, 0)),
    "new": (8, 2.0, (2, 0)),
    "at_risk": (8, 4.0, (30, 5)),
    "hibernating": (8, 0.7, (24, 8)),
    "lost": (6, 0.3, (36, 14)),
}


def _month_start(today: date, back: int) -> date:
    y, m = today.year, today.month
    idx = y * 12 + (m - 1) - back
    return date(idx // 12, idx % 12 + 1, 1)


def _random_day(rng: random.Random, start: date, last_day: date, early_bias: bool = True) -> date:
    """A day in the month of `start`, never after last_day; demand is higher early in the month."""
    days_in = calendar.monthrange(start.year, start.month)[1]
    limit = min(days_in, (last_day - start).days + 1)
    if limit < 1:
        return start
    if early_bias and rng.random() < 0.35:
        return start + timedelta(days=rng.randrange(min(7, limit)))
    return start + timedelta(days=rng.randrange(limit))


@transaction.atomic
def seed_organization(org, user=None, seed: int = 2026, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    rng = random.Random(seed + org.id)
    nrng = np.random.default_rng(seed + org.id)
    last_day = today - timedelta(days=1)

    depts = {name: Department.objects.create(organization=org, name=name, monthly_budget=budget)
             for name, budget in DEPARTMENTS}
    suppliers = {name: Supplier.objects.create(organization=org, name=name, kind=kind, delivery_days=days,
                                               quality_rating=q, phone=phone)
                 for name, kind, days, q, phone in SUPPLIERS}
    categories = {}

    months = [_month_start(today, back) for back in range(HISTORY_MONTHS, -1, -1)]  # incl. current month
    start_month = months[0].month
    items, prices_by_item, demand_by_item = {}, {}, {}
    price_rows, tx_rows = [], []

    for (name, cat, unit, use, base, profile, amp, trend, price, drift, pprofile, shelf, sup_names, dept,
         cover) in CATALOG:
        if cat not in categories:
            categories[cat] = Category.objects.create(organization=org, name=cat)
        demand = synthetic.demand_series(nrng, len(months), start_month, base, trend, profile, amp,
                                         noise_cv=0.09, promo_prob=0.03)
        prices = synthetic.price_series(nrng, len(months), start_month, price, drift, pprofile,
                                        1.6 if pprofile == "harvest" else 1.0,
                                        volatility=0.012, shock_prob=0.04)
        if name == "Soybean Oil 1L":  # recent supply shock: clear upward momentum
            prices[-4:] = prices[-4:] * np.array([1.03, 1.06, 1.10, 1.13])
        if name == "Brown Eggs (dozen)":  # supply glut: prices are already easing
            prices[-3:] = prices[-3:] * np.array([0.99, 0.97, 0.95])
        demand[-1] = round(demand[-1] * min(1.0, last_day.day / calendar.monthrange(today.year, today.month)[1]))
        item = Item.objects.create(
            organization=org, name=name, category=categories[cat], unit=unit, shelf_life_days=shelf,
            sell_price=Decimal(str(round(prices[-1] * MARGIN))) if use == "sale" else Decimal("0"),
            max_stock=int(base * 4),
        )
        items[name] = item
        first_idx = len(months) - 5 if name == COLD_START_ITEM else 0
        prices_by_item[name] = prices
        demand_by_item[name] = (demand, first_idx, use, dept, cover)

        # supplier price lists: each supplier quotes around the market price every month
        offsets = {s: rng.uniform(0.96, 1.06) for s in sup_names}
        for i in range(first_idx, len(months)):
            for s in sup_names:
                quote = prices[i] * offsets[s] * rng.uniform(0.99, 1.01)
                price_rows.append(SupplierPrice(organization=org, item=item, supplier=suppliers[s],
                                                unit_price=Decimal(str(round(quote, 2))),
                                                date=min(months[i] + timedelta(days=rng.randrange(0, 5)), last_day)))

        # opening stock, then monthly purchases that roughly follow demand
        tx_rows.append(Transaction(organization=org, kind=Transaction.COUNT, item=item, date=months[first_idx],
                                   quantity=Decimal(str(int(demand[first_idx] * 0.8))), note="Opening stock"))
        for i in range(first_idx, len(months) - 1):
            s = sup_names[0] if rng.random() < 0.7 else sup_names[-1]
            qty = max(1, int(demand[i] * rng.uniform(0.95, 1.1)))
            cost = prices[i] * offsets[s]
            tx_rows.append(Transaction(
                organization=org, kind=Transaction.PURCHASE, item=item, quantity=Decimal(qty),
                unit_cost=Decimal(str(round(cost, 2))), supplier=suppliers[s], department=depts[dept],
                date=min(months[i] + timedelta(days=rng.randrange(0, 4)), last_day), created_by=user,
            ))
            if use == "dept":
                remaining = int(demand[i])
                parts = rng.randint(3, 5)
                for k in range(parts):
                    q = remaining if k == parts - 1 else int(demand[i] / parts * rng.uniform(0.7, 1.3))
                    q = max(0, min(q, remaining))
                    remaining -= q
                    if q:
                        tx_rows.append(Transaction(
                            organization=org, kind=Transaction.CONSUMPTION, item=item, quantity=Decimal(q),
                            department=depts[dept], date=_random_day(rng, months[i], last_day), created_by=user,
                            note="Issued to department"))
        # some purchases already made this month (shows budget use on the dashboard)
        if last_day >= months[-1] and (dept == "CSE Department" or rng.random() < 0.45):
            s = sup_names[0]
            tx_rows.append(Transaction(
                organization=org, kind=Transaction.PURCHASE, item=item,
                quantity=Decimal(max(1, int(demand[-2] * 0.6))),
                unit_cost=Decimal(str(round(prices[-1] * offsets[s], 2))), supplier=suppliers[s],
                department=depts[dept], date=_random_day(rng, months[-1], last_day, early_bias=False),
                created_by=user))
        # current month consumption for department items
        if use == "dept" and demand[-1] > 0:
            tx_rows.append(Transaction(organization=org, kind=Transaction.CONSUMPTION, item=item,
                                       quantity=Decimal(int(demand[-1])), department=depts[dept],
                                       date=_random_day(rng, months[-1], last_day), created_by=user))

    # two unusual purchases for the anomaly detector
    toner, water = items["Printer Toner 85A"], items["Drinking Water 1L"]
    tx_rows.append(Transaction(organization=org, kind=Transaction.PURCHASE, item=toner, quantity=Decimal(20),
                               unit_cost=Decimal(str(round(prices_by_item[toner.name][-2] * 1.55, 2))),
                               supplier=suppliers["Rahman Stationers"], department=depts["CSE Department"],
                               date=months[-2] + timedelta(days=12), note="Urgent purchase", created_by=user))
    tx_rows.append(Transaction(organization=org, kind=Transaction.PURCHASE, item=water, quantity=Decimal(3600),
                               unit_cost=Decimal(str(round(prices_by_item[water.name][-3], 2))),
                               supplier=suppliers["City Wholesale Market"], department=depts["Campus Store"],
                               date=months[-3] + timedelta(days=18), created_by=user))

    SupplierPrice.objects.bulk_create(price_rows, batch_size=2000)
    Transaction.objects.bulk_create(tx_rows, batch_size=2000)

    n_invoices = _seed_sales(org, user, rng, months, last_day, items, prices_by_item, demand_by_item)
    _seed_expenses(org, rng, months, last_day, depts)

    # current stock: physical count yesterday so the plan shows every risk type
    counts = []
    for name, (demand, first_idx, use, dept, cover) in demand_by_item.items():
        counts.append(Transaction(organization=org, kind=Transaction.COUNT, item=items[name], date=last_day,
                                  quantity=Decimal(int(max(demand[-2], 1) * cover)), note="Monthly stock count",
                                  created_by=user))
    Transaction.objects.bulk_create(counts)

    _seed_memory(org, user, rng, items, demand_by_item, suppliers, today)

    # Budget close to normal monthly spend, so the budget alerts are meaningful
    monthly_spend = sum(float(demand[-2]) * float(prices_by_item[n][-2])
                        for n, (demand, *_rest) in demand_by_item.items())
    org.monthly_budget = Decimal(str(round(monthly_spend * 1.1, -3)))
    org.cash_on_hand = Decimal(str(round(monthly_spend * 0.9, -3)))
    org.save(update_fields=["monthly_budget", "cash_on_hand"])
    return {"items": len(items), "suppliers": len(suppliers), "invoices": n_invoices,
            "transactions": len(tx_rows) + len(counts)}


def _seed_sales(org, user, rng, months, last_day, items, prices_by_item, demand_by_item) -> int:
    # customers with personas
    customers, used = [], set()
    for persona, (count, rate, (active_from, active_to)) in PERSONAS.items():
        for _ in range(count):
            while True:
                name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
                if name not in used:
                    used.add(name)
                    break
            kind = rng.choice(["student", "student", "staff", "individual"])
            c = Customer.objects.create(organization=org, name=name, kind=kind,
                                        phone=f"01{rng.randint(3, 9)}{rng.randint(10000000, 99999999)}")
            customers.append((c, rate * rng.uniform(0.7, 1.3), active_from, active_to))

    sale_items = [n for n, v in demand_by_item.items() if v[2] == "sale"]
    total_months = len(months)
    invoices, line_specs = [], []
    seq = 0
    for i, start in enumerate(months):
        back = total_months - 1 - i
        active = [(c, rate) for c, rate, a_from, a_to in customers if a_to <= back <= a_from]
        # every item's demand this month is split into chunks that become invoice lines
        chunks = []
        for name in sale_items:
            qty = int(demand_by_item[name][0][i])
            n_chunks = max(1, min(14, qty // 8))
            remaining = qty
            for k in range(n_chunks):
                q = remaining if k == n_chunks - 1 else max(1, int(qty / n_chunks * rng.uniform(0.6, 1.4)))
                q = min(q, remaining)
                remaining -= q
                if q > 0:
                    chunks.append((name, q))
        rng.shuffle(chunks)
        n_inv = max(1, len(chunks) // 2)
        month_invoices = []
        weights = [r for _, r in active]
        for _ in range(n_inv):
            seq += 1
            customer = None
            if active and rng.random() < 0.6:
                customer = rng.choices([c for c, _ in active], weights=weights)[0]
            day = _random_day(rng, start, last_day)
            inv = Invoice(organization=org, number=f"INV-{day:%y%m}-{seq:05d}", customer=customer, date=day,
                          created_by=user)
            month_invoices.append(inv)
        for idx, (name, q) in enumerate(chunks):
            unit_price = round(float(prices_by_item[name][i]) * MARGIN)
            line_specs.append((month_invoices[idx % n_inv], items[name], q, unit_price))
        invoices.extend(month_invoices)

    Invoice.objects.bulk_create(invoices, batch_size=1000)
    lines, totals = [], {}
    for inv, item, q, price in line_specs:
        lines.append(InvoiceLine(invoice=inv, item=item, quantity=Decimal(q), unit_price=Decimal(price)))
        totals[inv.pk] = totals.get(inv.pk, 0) + q * price
    InvoiceLine.objects.bulk_create(lines, batch_size=2000)
    for inv in invoices:
        inv.total = Decimal(totals.get(inv.pk, 0))
        recent = (last_day - inv.date).days < 45
        # most sales are paid in cash; some recent customer invoices are on credit
        inv.paid_amount = (Decimal(int(inv.total * Decimal("0.4"))) if inv.customer and recent and rng.random() < 0.25
                           else inv.total)
    Invoice.objects.bulk_update(invoices, ["total", "paid_amount"], batch_size=1000)
    return len(invoices)


def _seed_expenses(org, rng, months, last_day, depts):
    rows = []
    for start in months:
        summer = start.month in (4, 5, 6, 7, 8)
        for cat, base, dept in (("rent", 45000, None), ("salary", 120000, None),
                                ("utilities", 16000 if summer else 11000, None),
                                ("transport", 6000, depts["Campus Store"]),
                                ("maintenance", 4000, depts["Administration Office"])):
            day = min(start + timedelta(days=rng.randrange(0, 10)), last_day)
            if day < start:
                continue
            rows.append(Expense(organization=org, category=cat, amount=Decimal(int(base * rng.uniform(0.9, 1.1))),
                                date=day, department=dept))
    Expense.objects.bulk_create(rows)


def _seed_memory(org, user, rng, items, demand_by_item, suppliers, today):
    """Six confirmed past decisions per item, so Organizational Memory is active."""
    for name, habit in MEMORY_ITEMS.items():
        item = items[name]
        demand = demand_by_item[name][0]
        factor, count = 1.0, 0
        for k in range(6, 0, -1):
            recommended = max(10, int(demand[-1 - k] * rng.uniform(0.9, 1.1)))
            final = max(1, int(round(recommended * habit * rng.uniform(0.96, 1.04))))
            rec = Recommendation.objects.create(
                organization=org, item=item, recommended_qty=recommended, risk_level="understock",
                urgency="soon", reasons=["Simulated past recommendation (demo data)."], snapshot={})
            Recommendation.objects.filter(pk=rec.pk).update(
                created_at=timezone.now() - timedelta(days=30 * k))
            Decision.objects.create(
                organization=org, recommendation=rec, action=Decision.MODIFY, final_qty=final,
                reason="Adjusted to our usual order size (demo data).", learn=True, learned=True,
                decided_by=user)
            factor, count = update_factor(factor, count, recommended, final)
        ItemMemory.objects.create(organization=org, item=item, factor=factor, decisions=count)
