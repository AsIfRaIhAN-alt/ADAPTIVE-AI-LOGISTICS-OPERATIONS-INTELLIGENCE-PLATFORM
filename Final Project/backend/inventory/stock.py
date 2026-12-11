"""Current stock is never typed in directly: it is calculated by replaying
purchases (+), consumption (-), sales (-) and physical counts (set to the
counted amount). On the same day, counts are applied after other movements,
because a count records what is on the shelf at the end of the day.
"""
from collections import defaultdict
from datetime import date

from .models import Transaction


def stock_levels(organization, item_ids=None, as_of: date | None = None,
                 exclude_transaction: int | None = None) -> dict[int, float]:
    from sales.models import InvoiceLine  # local import: sales depends on inventory

    tx = Transaction.objects.filter(organization=organization)
    lines = InvoiceLine.objects.filter(invoice__organization=organization)
    if item_ids is not None:
        tx = tx.filter(item_id__in=list(item_ids))
        lines = lines.filter(item_id__in=list(item_ids))
    if exclude_transaction is not None:
        tx = tx.exclude(pk=exclude_transaction)
    if as_of is not None:
        tx = tx.filter(date__lte=as_of)
        lines = lines.filter(invoice__date__lte=as_of)

    events = defaultdict(list)
    for item_id, kind, qty, day, pk in tx.values_list("item_id", "kind", "quantity", "date", "id"):
        events[item_id].append((day, 1 if kind == Transaction.COUNT else 0, pk, kind, float(qty)))
    for item_id, qty, day, pk in lines.values_list("item_id", "quantity", "invoice__date", "id"):
        events[item_id].append((day, 0, pk, "sale", float(qty)))

    levels: dict[int, float] = {}
    for item_id, evs in events.items():
        evs.sort(key=lambda e: (e[0], e[1], e[2]))
        level = 0.0
        for _, _, _, kind, qty in evs:
            if kind == Transaction.COUNT:
                level = qty
            elif kind == Transaction.PURCHASE:
                level += qty
            else:
                level -= qty
        levels[item_id] = round(level, 2)
    if item_ids is not None:
        for i in item_ids:
            levels.setdefault(i, 0.0)
    return levels


def stock_of(organization, item_id: int, as_of: date | None = None,
             exclude_transaction: int | None = None) -> float:
    return stock_levels(organization, [item_id], as_of, exclude_transaction)[item_id]
