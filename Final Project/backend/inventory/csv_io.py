"""CSV import (FR4, FR5) and export (FR20).

Import is all-or-nothing: every row is validated first and, if any row has an
error, nothing is saved and the faulty rows are listed (UC-03, 3a). Without
commit=true the import only returns a preview.

Files are read as UTF-8 (with or without BOM), so Bangla names work (NFR11).
Exports are UTF-8 with BOM so Excel opens them correctly.
"""
from __future__ import annotations

import csv
import io
from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from .models import Category, Department, Item, Supplier, SupplierPrice, Transaction
from .stock import stock_levels

MAX_ROWS = 20000


class RowError(Exception):
    pass


# ----------------------------------------------------------------------------- #
# Value parsing
# ----------------------------------------------------------------------------- #
def _text(row, key, required=False, max_len=150):
    value = (row.get(key) or "").strip()
    if required and not value:
        raise RowError(f"'{key}' is required.")
    if len(value) > max_len:
        raise RowError(f"'{key}' is longer than {max_len} characters.")
    return value


def _decimal(row, key, required=False, minimum=None, allow_zero=True):
    raw = (row.get(key) or "").strip().replace(",", "")
    if not raw:
        if required:
            raise RowError(f"'{key}' is required.")
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise RowError(f"'{key}' must be a number (got '{raw}').")
    if minimum is not None and value < minimum:
        raise RowError(f"'{key}' cannot be below {minimum}.")
    if not allow_zero and value == 0:
        raise RowError(f"'{key}' must be greater than zero.")
    return value


def _int(row, key, minimum=0, maximum=None):
    value = _decimal(row, key, minimum=minimum)
    if value is None:
        return None
    if value != value.to_integral_value():
        raise RowError(f"'{key}' must be a whole number.")
    if maximum is not None and value > maximum:
        raise RowError(f"'{key}' cannot be above {maximum}.")
    return int(value)


def _date(row, key="date"):
    raw = (row.get(key) or "").strip()
    if not raw:
        raise RowError(f"'{key}' is required.")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y"):
        try:
            value = datetime.strptime(raw, fmt).date()
            break
        except ValueError:
            continue
    else:
        raise RowError(f"'{key}' must be a date like 2026-10-14 (got '{raw}').")
    if value > timezone.localdate():
        raise RowError(f"'{key}' cannot be in the future.")
    return value


def _choice(row, key, choices, default):
    raw = (row.get(key) or "").strip().lower()
    if not raw:
        return default
    valid = {c[0] for c in choices}
    labels = {c[1].lower(): c[0] for c in choices}
    if raw in valid:
        return raw
    if raw in labels:
        return labels[raw]
    raise RowError(f"'{key}' must be one of: {', '.join(sorted(valid))}.")


class Ctx:
    """Lookups by lower-case name for the importing organization."""

    def __init__(self, org, user):
        self.org, self.user = org, user
        self.items = {i.name.lower(): i for i in Item.objects.filter(organization=org)}
        self.suppliers = {s.name.lower(): s for s in Supplier.objects.filter(organization=org)}
        self.departments = {d.name.lower(): d for d in Department.objects.filter(organization=org)}
        self.categories = {c.name.lower(): c for c in Category.objects.filter(organization=org)}

    def item(self, name):
        found = self.items.get(name.lower())
        if not found:
            raise RowError(f"Unknown item '{name}'. Import or add the item first.")
        return found

    def department(self, name):
        if not name:
            return None
        found = self.departments.get(name.lower())
        if not found:
            raise RowError(f"Unknown department '{name}'.")
        return found

    def supplier(self, name, required=False):
        if not name:
            if required:
                raise RowError("'supplier' is required.")
            return None
        found = self.suppliers.get(name.lower())
        if not found:
            raise RowError(f"Unknown supplier '{name}'. Import or add the supplier first.")
        return found


# ----------------------------------------------------------------------------- #
# Importers: parse(row, ctx) -> dict ; save(rows, ctx) -> int
# ----------------------------------------------------------------------------- #
def _parse_item(row, ctx):
    return {
        "name": _text(row, "name", required=True),
        "sku": _text(row, "sku", max_len=60),
        "category": _text(row, "category", max_len=120),
        "unit": _text(row, "unit", max_len=30) or "pcs",
        "sell_price": _decimal(row, "sell_price", minimum=0) or Decimal("0"),
        "shelf_life_days": _int(row, "shelf_life_days", minimum=1),
        "max_stock": _int(row, "max_stock", minimum=1),
    }


def _save_items(rows, ctx):
    for r in rows:
        cat = None
        if r["category"]:
            cat = ctx.categories.get(r["category"].lower())
            if cat is None:
                cat = Category.objects.create(organization=ctx.org, name=r["category"])
                ctx.categories[cat.name.lower()] = cat
        values = {k: r[k] for k in ("sku", "unit", "sell_price", "shelf_life_days", "max_stock")}
        existing = ctx.items.get(r["name"].lower())
        if existing:
            for k, v in values.items():
                setattr(existing, k, v)
            existing.category = cat or existing.category
            existing.save()
        else:
            item = Item.objects.create(organization=ctx.org, name=r["name"], category=cat, **values)
            ctx.items[item.name.lower()] = item
    return len(rows)


def _parse_supplier(row, ctx):
    return {
        "name": _text(row, "name", required=True),
        "kind": _choice(row, "kind", Supplier.KIND_CHOICES, "dealer"),
        "phone": _text(row, "phone", max_len=40),
        "email": _text(row, "email", max_len=254),
        "delivery_days": _int(row, "delivery_days", minimum=0, maximum=365) or 3,
        "quality_rating": _int(row, "quality_rating", minimum=1, maximum=5) or 3,
    }


def _save_suppliers(rows, ctx):
    for r in rows:
        existing = ctx.suppliers.get(r["name"].lower())
        if existing:
            for k, v in r.items():
                setattr(existing, k, v)
            existing.save()
        else:
            s = Supplier.objects.create(organization=ctx.org, **r)
            ctx.suppliers[s.name.lower()] = s
    return len(rows)


def _parse_price(row, ctx):
    supplier_name = _text(row, "supplier", required=True)
    return {
        "item": ctx.item(_text(row, "item", required=True)),
        "supplier_name": supplier_name,
        "unit_price": _decimal(row, "unit_price", required=True, minimum=0, allow_zero=False),
        "date": _date(row),
        "delivery_days": _int(row, "delivery_days", minimum=0, maximum=365),
    }


def _save_prices(rows, ctx):
    objs = []
    for r in rows:
        sup = ctx.suppliers.get(r["supplier_name"].lower())
        if sup is None:  # new suppliers may be introduced by a price list
            sup = Supplier.objects.create(organization=ctx.org, name=r["supplier_name"],
                                          delivery_days=r["delivery_days"] or 3)
            ctx.suppliers[sup.name.lower()] = sup
        elif r["delivery_days"] is not None and sup.delivery_days != r["delivery_days"]:
            sup.delivery_days = r["delivery_days"]
            sup.save(update_fields=["delivery_days"])
        objs.append(SupplierPrice(organization=ctx.org, item=r["item"], supplier=sup,
                                  unit_price=r["unit_price"], date=r["date"]))
    SupplierPrice.objects.bulk_create(objs, batch_size=1000)
    return len(objs)


def _parse_transaction(row, ctx):
    kind = _choice(row, "kind", Transaction.KIND_CHOICES + [("sale", "Sale")], None)
    if kind is None:
        raise RowError("'kind' is required (purchase, consumption or count).")
    if kind == "sale":
        raise RowError("Sales are imported with the 'sales' import type.")
    qty = _decimal(row, "quantity", required=True, minimum=0, allow_zero=(kind == Transaction.COUNT))
    unit_cost = _decimal(row, "unit_cost", minimum=0)
    if kind == Transaction.PURCHASE and unit_cost is None:
        raise RowError("'unit_cost' is required for purchases.")
    return {
        "kind": kind, "item": ctx.item(_text(row, "item", required=True)), "quantity": qty,
        "unit_cost": unit_cost, "supplier": ctx.supplier(_text(row, "supplier")),
        "department": ctx.department(_text(row, "department", max_len=120)),
        "date": _date(row), "note": _text(row, "note", max_len=255),
    }


def _save_transactions(rows, ctx):
    Transaction.objects.bulk_create(
        [Transaction(organization=ctx.org, created_by=ctx.user, **r) for r in rows], batch_size=1000)
    return len(rows)


def _parse_customer(row, ctx):
    from sales.models import Customer
    return {
        "name": _text(row, "name", required=True),
        "kind": _choice(row, "kind", Customer.KIND_CHOICES, "individual"),
        "phone": _text(row, "phone", max_len=40),
        "email": _text(row, "email", max_len=254),
        "address": _text(row, "address", max_len=255),
    }


def _save_customers(rows, ctx):
    from sales.models import Customer
    existing = {c.name.lower(): c for c in Customer.objects.filter(organization=ctx.org)}
    for r in rows:
        c = existing.get(r["name"].lower())
        if c:
            for k, v in r.items():
                setattr(c, k, v)
            c.save()
        else:
            existing[r["name"].lower()] = Customer.objects.create(organization=ctx.org, **r)
    return len(rows)


def _parse_sale(row, ctx):
    return {
        "invoice_number": _text(row, "invoice_number", required=True, max_len=40),
        "date": _date(row),
        "customer": _text(row, "customer"),
        "item": ctx.item(_text(row, "item", required=True)),
        "quantity": _decimal(row, "quantity", required=True, minimum=0, allow_zero=False),
        "unit_price": _decimal(row, "unit_price", required=True, minimum=0),
        "discount": _decimal(row, "discount", minimum=0) or Decimal("0"),
        "paid_amount": _decimal(row, "paid_amount", minimum=0),
    }


def _check_sales(rows, ctx):
    from sales.models import Invoice
    errors = []
    taken = set(Invoice.objects.filter(organization=ctx.org).values_list("number", flat=True))
    first = {}
    for n, r in rows:
        key = r["invoice_number"]
        if key in taken:
            errors.append({"row": n, "message": f"Invoice '{key}' already exists."})
        if key in first and (first[key]["date"] != r["date"] or first[key]["customer"] != r["customer"]):
            errors.append({"row": n, "message": f"Rows of invoice '{key}' must share the same date and customer."})
        first.setdefault(key, r)
    return errors


def _save_sales(rows, ctx):
    from sales.models import Customer, Invoice, InvoiceLine
    customers = {c.name.lower(): c for c in Customer.objects.filter(organization=ctx.org)}
    groups: OrderedDict[str, list] = OrderedDict()
    for r in rows:
        groups.setdefault(r["invoice_number"], []).append(r)
    for number, lines in groups.items():
        head = lines[0]
        cust = None
        if head["customer"]:
            cust = customers.get(head["customer"].lower())
            if cust is None:
                cust = Customer.objects.create(organization=ctx.org, name=head["customer"])
                customers[cust.name.lower()] = cust
        inv = Invoice.objects.create(organization=ctx.org, number=number, customer=cust, date=head["date"],
                                     discount=head["discount"], created_by=ctx.user)
        InvoiceLine.objects.bulk_create([InvoiceLine(invoice=inv, item=r["item"], quantity=r["quantity"],
                                                     unit_price=r["unit_price"]) for r in lines])
        inv.recalculate()
        inv.paid_amount = head["paid_amount"] if head["paid_amount"] is not None else inv.total
        inv.save(update_fields=["total", "paid_amount"])
    return len(groups)


IMPORTERS = {
    "items": {
        "columns": ["name", "sku", "category", "unit", "sell_price", "shelf_life_days", "max_stock"],
        "example": ["A4 Paper Ream", "PAP-A4", "Stationery", "ream", "0", "", "800"],
        "parse": _parse_item, "save": _save_items, "unique": "name",
    },
    "suppliers": {
        "columns": ["name", "kind", "phone", "email", "delivery_days", "quality_rating"],
        "example": ["Rahman Stationers", "dealer", "01700000000", "", "2", "4"],
        "parse": _parse_supplier, "save": _save_suppliers, "unique": "name",
    },
    "prices": {
        "columns": ["item", "supplier", "unit_price", "date", "delivery_days"],
        "example": ["A4 Paper Ream", "Rahman Stationers", "545", "2026-10-14", "2"],
        "parse": _parse_price, "save": _save_prices,
    },
    "transactions": {
        "columns": ["kind", "item", "quantity", "unit_cost", "supplier", "department", "date", "note"],
        "example": ["purchase", "A4 Paper Ream", "200", "545", "Rahman Stationers", "", "2026-10-14", "Bill 0141"],
        "parse": _parse_transaction, "save": _save_transactions,
    },
    "customers": {
        "columns": ["name", "kind", "phone", "email", "address"],
        "example": ["Nusrat Jahan", "student", "01800000000", "", "Hall 2"],
        "parse": _parse_customer, "save": _save_customers, "unique": "name",
    },
    "sales": {
        "columns": ["invoice_number", "date", "customer", "item", "quantity", "unit_price", "discount", "paid_amount"],
        "example": ["INV-IMP-0001", "2026-10-14", "Nusrat Jahan", "Brown Eggs", "2", "165", "0", ""],
        "parse": _parse_sale, "save": _save_sales, "check": _check_sales,
    },
}


def template(kind: str) -> str:
    spec = IMPORTERS[kind]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(spec["columns"])
    w.writerow(spec["example"])
    return buf.getvalue()


def run_import(kind: str, raw: bytes, user, commit: bool = False) -> dict:
    spec = IMPORTERS[kind]
    org = user.profile.organization
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"rows": 0, "errors": [{"row": 0, "message": "The file must be saved as UTF-8 CSV."}],
                "preview": [], "saved": 0}
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {"rows": 0, "errors": [{"row": 0, "message": "The file is empty."}], "preview": [], "saved": 0}
    reader.fieldnames = [(f or "").strip().lower().replace(" ", "_") for f in reader.fieldnames]
    missing = [c for c in spec["columns"] if c not in reader.fieldnames and c in _required(kind)]
    if missing:
        return {"rows": 0, "errors": [{"row": 1, "message": f"Missing column(s): {', '.join(missing)}."}],
                "preview": [], "saved": 0}

    ctx = Ctx(org, user)
    parsed, errors, seen = [], [], {}
    for n, row in enumerate(reader, start=2):  # row 1 is the header
        if n - 1 > MAX_ROWS:
            errors.append({"row": n, "message": f"Files are limited to {MAX_ROWS} rows."})
            break
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        try:
            clean = spec["parse"](row, ctx)
        except RowError as exc:
            errors.append({"row": n, "message": str(exc)})
            continue
        key = spec.get("unique")
        if key:
            low = clean[key].lower()
            if low in seen:
                errors.append({"row": n, "message": f"Duplicate {key} '{clean[key]}' (also on row {seen[low]})."})
                continue
            seen[low] = n
        parsed.append((n, clean))
    if "check" in spec and not errors:
        errors.extend(spec["check"](parsed, ctx))

    preview = [_preview(r) for _, r in parsed[:10]]
    result = {"rows": len(parsed), "errors": errors[:200], "error_count": len(errors), "preview": preview, "saved": 0}
    if errors or not commit or not parsed:
        return result
    with transaction.atomic():
        result["saved"] = spec["save"]([r for _, r in parsed], ctx)
    return result


def _required(kind):
    return {
        "items": ["name"], "suppliers": ["name"], "prices": ["item", "supplier", "unit_price", "date"],
        "transactions": ["kind", "item", "quantity", "date"], "customers": ["name"],
        "sales": ["invoice_number", "date", "item", "quantity", "unit_price"],
    }[kind]


def _preview(r: dict) -> dict:
    out = {}
    for k, v in r.items():
        if hasattr(v, "name"):
            out[k] = v.name
        elif isinstance(v, (Decimal, date)):
            out[k] = str(v)
        else:
            out[k] = v
    return out


# ----------------------------------------------------------------------------- #
# Exporters
# ----------------------------------------------------------------------------- #
def _write(header, rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def export_items(org):
    levels = stock_levels(org)
    return _write(
        ["name", "sku", "category", "unit", "sell_price", "shelf_life_days", "max_stock", "current_stock"],
        [[i.name, i.sku, i.category.name if i.category else "", i.unit, i.sell_price, i.shelf_life_days or "",
          i.max_stock or "", levels.get(i.id, 0)] for i in Item.objects.filter(organization=org).select_related("category")])


def export_suppliers(org):
    return _write(["name", "kind", "phone", "email", "delivery_days", "quality_rating"],
                  [[s.name, s.kind, s.phone, s.email, s.delivery_days, s.quality_rating]
                   for s in Supplier.objects.filter(organization=org)])


def export_prices(org):
    qs = SupplierPrice.objects.filter(organization=org).select_related("item", "supplier").order_by("date")
    return _write(["item", "supplier", "unit_price", "date"],
                  [[p.item.name, p.supplier.name, p.unit_price, p.date] for p in qs])


def export_transactions(org):
    qs = Transaction.objects.filter(organization=org).select_related("item", "supplier", "department").order_by("date", "id")
    return _write(["kind", "item", "quantity", "unit_cost", "supplier", "department", "date", "note"],
                  [[t.kind, t.item.name, t.quantity, t.unit_cost if t.unit_cost is not None else "",
                    t.supplier.name if t.supplier else "", t.department.name if t.department else "", t.date, t.note]
                   for t in qs])


def export_customers(org):
    from sales.models import Customer
    return _write(["name", "kind", "phone", "email", "address"],
                  [[c.name, c.kind, c.phone, c.email, c.address] for c in Customer.objects.filter(organization=org)])


def export_sales(org):
    from sales.models import InvoiceLine
    qs = (InvoiceLine.objects.filter(invoice__organization=org)
          .select_related("invoice", "invoice__customer", "item").order_by("invoice__date", "invoice_id"))
    return _write(["invoice_number", "date", "customer", "item", "quantity", "unit_price", "discount", "paid_amount"],
                  [[ln.invoice.number, ln.invoice.date, ln.invoice.customer.name if ln.invoice.customer else "",
                    ln.item.name, ln.quantity, ln.unit_price, ln.invoice.discount, ln.invoice.paid_amount]
                   for ln in qs])


def export_recommendations(org):
    from intelligence.services import purchase_plan
    plan = purchase_plan(org)
    return _write(
        ["item", "risk", "stock", "forecast_next_month", "cover_days", "recommended_qty", "unit", "supplier",
         "unit_price", "estimated_cost", "order_by", "urgency", "price_outlook", "reasons"],
        [[p["item"], p["risk"]["level"], p["stock"], p["forecast_next_month"], p["cover_days"] or "",
          p["quantity"], p["unit"], p["supplier"]["name"] if p["supplier"] else "", p["unit_price"] or "",
          p["estimated_cost"] or "", p["order_by"] or "", p["urgency"],
          (f"{p['price_signal']['direction']} {p['price_signal']['pct']}%" if p["price_signal"] else "stable"),
          " | ".join(p["reasons"])] for p in plan["items"]])


def export_forecasts(org):
    from intelligence.services import forecasts
    data = forecasts(org)
    rows = []
    for f in data["items"]:
        for m in f["demand"]["months"]:
            price = next((p for p in (f["price"] or {}).get("months", []) if p["h"] == m["h"]), None)
            rows.append([f["name"], m["month"], m["point"], m["low"], m["high"], f["demand"]["method"],
                         price["price"] if price else "", price["pct"] if price else ""])
    return _write(["item", "month", "demand_forecast", "demand_low", "demand_high", "method",
                   "price_forecast", "price_change_pct"], rows)


def export_rfm(org):
    from intelligence.services import rfm_analysis
    data = rfm_analysis(org)
    return _write(["customer", "recency_days", "frequency", "monetary", "r", "f", "m", "rfm_code", "segment", "action"],
                  [[c["name"], c["recency_days"], c["frequency"], c["monetary"], c["r"], c["f"], c["m"],
                    c["rfm_code"], c["segment"], c["action"]] for c in data["customers"]])


EXPORTERS = {
    "items": export_items, "suppliers": export_suppliers, "prices": export_prices,
    "transactions": export_transactions, "customers": export_customers, "sales": export_sales,
    "recommendations": export_recommendations, "forecasts": export_forecasts, "rfm": export_rfm,
}
