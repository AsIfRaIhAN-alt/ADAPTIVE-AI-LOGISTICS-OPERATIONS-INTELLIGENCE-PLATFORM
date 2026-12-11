"""Market watch agent.

Runs in a background thread while the server is running, with no user input:

* Free source (always on): the TCB daily retail price report for Dhaka. The
  agent downloads the newest report (at most every few hours), matches each
  watched item to a TCB commodity and records the market price whenever a newer
  report appears. TCB covers essentials only (rice, oil, eggs, sugar, ...).
* Optional paid source: if an Anthropic API key is set in Settings, items that
  TCB does not cover are researched with the Claude API web search tool every
  ACE_MARKET_INTERVAL_DAYS (7) days. Without a key nothing is paid.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, connection
from django.db.models import Avg
from django.utils import timezone

from . import market_client as mc
from . import tcb

log = logging.getLogger("ace.market")
CYCLE_SECONDS = 180          # how often the agent wakes up
ITEMS_PER_CYCLE = 3          # research at most this many items per wake-up
RETRY_AFTER_ERROR = timedelta(hours=12)
TCB_REFRESH = timedelta(hours=6)       # look for a new TCB report this often
TCB_RETRY = timedelta(hours=1)         # after a failed download

_wake = threading.Event()
_started = False
_run_lock = threading.Lock()
_item_locks: dict[int, threading.Lock] = {}
_status = {"last_cycle": None, "last_error": None, "running_item": None,
           "tcb_error": None, "tcb_attempt": None}


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
def _config_path():
    return settings.ACE_MARKET_CONFIG


def load_config() -> dict:
    cfg = {"api_key": "", "model": mc.DEFAULT_MODEL, "enabled": True}
    try:
        cfg.update(json.loads(_config_path().read_text()))
    except (OSError, ValueError):
        pass
    if os.environ.get("ANTHROPIC_API_KEY"):
        cfg["api_key"] = os.environ["ANTHROPIC_API_KEY"]
        cfg["from_env"] = True
    if os.environ.get("ACE_MARKET_MODEL"):
        cfg["model"] = os.environ["ACE_MARKET_MODEL"]
    return cfg


def save_config(**changes) -> dict:
    cfg = {k: v for k, v in load_config().items() if k != "from_env"}
    try:
        stored = json.loads(_config_path().read_text())
    except (OSError, ValueError):
        stored = {}
    stored.update({k: v for k, v in changes.items() if v is not None})
    _config_path().write_text(json.dumps(stored, indent=2))
    cfg.update(stored)
    return cfg


def public_config() -> dict:
    cfg = load_config()
    key = cfg.get("api_key") or ""
    return {
        "configured": bool(key), "key_hint": f"…{key[-4:]}" if len(key) >= 8 else "",
        "from_env": bool(cfg.get("from_env")), "model": cfg.get("model"), "enabled": bool(cfg.get("enabled", True)),
        "interval_days": settings.ACE_MARKET_INTERVAL_DAYS, "worker_running": _started,
        "last_cycle": _status["last_cycle"], "last_error": _status["last_error"],
        "running_item": _status["running_item"], "tcb_error": _status["tcb_error"],
    }


# --------------------------------------------------------------------------- #
# Research
# --------------------------------------------------------------------------- #
def item_context(item) -> dict:
    from inventory.models import SupplierPrice, Transaction
    latest = (SupplierPrice.objects.filter(organization=item.organization, item=item).order_by("-date")
              .values_list("unit_price", flat=True)[:5])
    cost = min((float(p) for p in latest), default=None)
    if cost is None:
        avg = Transaction.objects.filter(organization=item.organization, item=item, kind="purchase",
                                         unit_cost__isnull=False).aggregate(v=Avg("unit_cost"))["v"]
        cost = float(avg) if avg else None
    return {
        "name": item.name, "unit": item.unit, "category": item.category.name if item.category else None,
        "hint": item.market_hint, "our_cost": cost,
        "our_price": float(item.sell_price) if item.sell_price else None,
    }


def latest_report(refresh: bool = False):
    """Newest stored TCB report; download a newer one when due. Returns a TcbReport or None."""
    from .models import TcbReport
    current = TcbReport.objects.order_by("-fetched_at").first()
    now = timezone.now()
    stale = current is None or now - current.fetched_at >= TCB_REFRESH
    recently_failed = _status["tcb_attempt"] and now - _status["tcb_attempt"] < TCB_RETRY
    if (stale or refresh) and not (recently_failed and not refresh):
        _status["tcb_attempt"] = now
        try:
            data = tcb.fetch_latest()
            report_date = data.get("report_date")
            if current and current.file_url == data["file_url"]:
                current.rows = data
                current.save(update_fields=["rows"])
                TcbReport.objects.filter(pk=current.pk).update(fetched_at=now)
                current.refresh_from_db()
            else:
                current = TcbReport.objects.create(
                    report_date=report_date, file_url=data["file_url"][:500], rows=data)
            _status["tcb_error"] = None
        except tcb.TcbError as exc:
            _status["tcb_error"] = str(exc)
        except Exception as exc:  # unexpected file layout etc.
            log.exception("TCB download failed")
            _status["tcb_error"] = f"TCB report could not be read: {exc}"
    return current


def tcb_match(item, report):
    if report is None:
        return None
    return tcb.match_item(item.name, item.unit, report.rows, item.tcb_product, item.tcb_factor)


def research_item(item, trigger: str = "manual", report=None):
    """Update one item's market price now. Uses TCB when it covers the item, otherwise the
    optional Claude API web search. Returns the MarketSnapshot."""
    from .models import MarketSnapshot
    lock = _item_locks.setdefault(item.id, threading.Lock())
    with lock:
        ctx = item_context(item)
        report = report or latest_report(refresh=(trigger == "manual"))
        match = tcb_match(item, report)
        if match:
            found = tcb.findings_from_row(match, report.rows)
        else:
            cfg = load_config()
            if not cfg.get("api_key"):
                reason = ("This item is not in the TCB price list. TCB covers essentials such as rice, flour, "
                          "oil, lentils, sugar, eggs, onions and spices.")
                if report is None:
                    reason = _status["tcb_error"] or "The TCB price report could not be downloaded yet."
                raise mc.MarketError(reason)
            _status["running_item"] = item.name
            try:
                found = mc.research(ctx, cfg["api_key"], cfg.get("model") or mc.DEFAULT_MODEL)
                found["source"] = "claude"
            except Exception as exc:  # network or parsing surprises must not stop the agent
                if not isinstance(exc, mc.MarketError):
                    log.exception("Market research failed for %s", item.name)
                _status["last_error"] = str(exc)
                return MarketSnapshot.objects.create(organization=item.organization, item=item,
                                                     status=MarketSnapshot.ERROR, trigger=trigger, error=str(exc)[:500])
            finally:
                _status["running_item"] = None
        found["comparisons"] = mc.compare(found, ctx["our_cost"], ctx["our_price"])
        found["context"] = {"our_cost": ctx["our_cost"], "our_price": ctx["our_price"]}
        return MarketSnapshot.objects.create(
            organization=item.organization, item=item, status=MarketSnapshot.OK, trigger=trigger,
            price_low=found["price_low"], price_typical=found["price_typical"], price_high=found["price_high"],
            price_trend=found["price_trend"], demand_signal=found["demand_signal"], confidence=found["confidence"],
            data=found)


def due_items(report, limit_ai: int = ITEMS_PER_CYCLE):
    """TCB items when a newer report exists; AI items (only with a key) weekly. New items first."""
    from inventory.models import Item
    from .models import MarketSnapshot
    now = timezone.now()
    interval = timedelta(days=settings.ACE_MARKET_INTERVAL_DAYS)
    has_key = bool(load_config().get("api_key"))
    latest_ok, latest_any = {}, {}
    for s in MarketSnapshot.objects.only("item_id", "status", "checked_at", "data").order_by("checked_at"):
        latest_any[s.item_id] = s
        if s.status == MarketSnapshot.OK:
            latest_ok[s.item_id] = s
    tcb_due, ai_new, ai_old = [], [], []
    report_date = report.rows.get("report_date") if report else None
    for item in Item.objects.filter(is_active=True, market_watch=True).select_related("category", "organization"):
        ok, last = latest_ok.get(item.id), latest_any.get(item.id)
        if tcb_match(item, report):
            if ok is None or (ok.data or {}).get("source") != "tcb" or (ok.data or {}).get("report_date") != report_date:
                tcb_due.append(item)
            continue
        if not has_key:
            continue
        if last and last.status != MarketSnapshot.OK and now - last.checked_at < RETRY_AFTER_ERROR:
            continue
        if ok is None:
            ai_new.append(item)
        elif now - ok.checked_at >= interval:
            ai_old.append((ok.checked_at, item))
    ai_old.sort(key=lambda t: t[0])
    return tcb_due, (ai_new + [i for _, i in ai_old])[:limit_ai]


def run_cycle(limit: int = ITEMS_PER_CYCLE) -> int:
    cfg = load_config()
    if not cfg.get("enabled", True):
        return 0
    if not _run_lock.acquire(blocking=False):
        return 0
    done = 0
    try:
        _tidy_connection()
        report = latest_report()
        tcb_items, ai_items = due_items(report, limit)
        for item in tcb_items:  # free and local: all of them
            try:
                research_item(item, trigger="new_item" if not item.market_snapshots.exists() else "schedule",
                              report=report)
                done += 1
            except mc.MarketError:
                pass
        for item in ai_items:
            snap = research_item(item, trigger="new_item" if not item.market_snapshots.exists() else "schedule",
                                 report=report)
            done += 1
            if snap.status == "error" and "key" in (snap.error or "").lower():
                break  # a bad key fails every item; stop until it is fixed
        _status["last_cycle"] = timezone.now().isoformat(timespec="seconds")
    finally:
        _tidy_connection()
        _run_lock.release()
    return done


def _tidy_connection():
    """Drop stale database connections in the worker thread (never inside a transaction, e.g. in tests)."""
    if not connection.in_atomic_block:
        close_old_connections()


# --------------------------------------------------------------------------- #
# Background worker
# --------------------------------------------------------------------------- #
def wake():
    _wake.set()


def _loop():
    time.sleep(8)  # let the server finish starting
    while True:
        try:
            run_cycle()
        except Exception:  # keep the agent alive whatever happens
            log.exception("Market agent cycle failed")
        _wake.wait(timeout=CYCLE_SECONDS)
        _wake.clear()


def start_worker():
    """Start once, only in the real server process (not in migrate, test or the autoreload parent)."""
    global _started
    if _started or os.environ.get("ACE_MARKET_WORKER", "1") == "0":
        return
    args = " ".join(sys.argv)
    if "runserver" not in args:
        return
    if "--noreload" not in args and os.environ.get("RUN_MAIN") != "true":
        return
    _started = True
    threading.Thread(target=_loop, name="ace-market-agent", daemon=True).start()


# --------------------------------------------------------------------------- #
# Read models for the API
# --------------------------------------------------------------------------- #
def snapshot_payload(s) -> dict:
    d = s.data or {}
    return {
        "id": s.id, "status": s.status, "checked_at": s.checked_at, "trigger": s.trigger, "error": s.error,
        "price_low": s.price_low, "price_typical": s.price_typical, "price_high": s.price_high,
        "price_trend": s.price_trend, "demand_signal": s.demand_signal, "confidence": s.confidence,
        "product_matched": d.get("product_matched"), "unit": d.get("unit"), "summary": d.get("summary"),
        "trend_note": d.get("trend_note"), "demand_note": d.get("demand_note"), "outlook": d.get("outlook"),
        "comparisons": d.get("comparisons", []), "sources": d.get("sources", []), "queries": d.get("queries", []),
        "context": d.get("context", {}), "usage": d.get("usage", {}),
        "source": d.get("source", "claude"), "report_date": d.get("report_date"),
        "history_points": d.get("history_points", []), "explanation": d.get("explanation"),
    }


def overview(org) -> dict:
    from inventory.models import Item
    from .models import MarketSnapshot, TcbReport
    report = TcbReport.objects.order_by("-fetched_at").first()
    has_key = bool(load_config().get("api_key"))
    latest_ok, latest_any = {}, {}
    for s in MarketSnapshot.objects.filter(organization=org).order_by("checked_at"):
        latest_any[s.item_id] = s
        if s.status == MarketSnapshot.OK:
            latest_ok[s.item_id] = s
    ai_next = timedelta(days=settings.ACE_MARKET_INTERVAL_DAYS)
    rows = []
    for item in Item.objects.filter(organization=org, is_active=True).select_related("category"):
        ok, last = latest_ok.get(item.id), latest_any.get(item.id)
        match = tcb_match(item, report)
        source = "tcb" if match else ("ai" if has_key else None)
        rows.append({
            "item_id": item.id, "item": item.name, "unit": item.unit, "watch": item.market_watch,
            "hint": item.market_hint, "category": item.category.name if item.category else None,
            "sell_price": float(item.sell_price) if item.sell_price else None,
            "source": source,
            "tcb": ({"name": match["row"]["name"], "unit": match["row"]["unit"], "factor": match["factor"],
                     "note": match["note"], "manual": bool(item.tcb_product)} if match else None),
            "tcb_choice": {"product": item.tcb_product, "factor": item.tcb_factor},
            "latest": snapshot_payload(ok) if ok else None,
            "last_error": last.error if last and last.status == MarketSnapshot.ERROR and (not ok or last.checked_at > ok.checked_at) else None,
            "next_check": ("with the next TCB report" if source == "tcb" else
                           (ok.checked_at + ai_next).isoformat() if ok and source == "ai" else None),
        })
    rows.sort(key=lambda r: (r["latest"] is None, r["source"] is None,
                             -(len(r["latest"]["comparisons"]) if r["latest"] else 0), r["item"]))
    checked = [r for r in rows if r["latest"]]
    products = []
    if report:
        products = [{"name": i["name"], "unit": i["unit"], "category": i.get("category"),
                     "today": i["prices"].get("today")} for i in report.rows.get("items", [])]
    return {
        "config": public_config(),
        "tcb": {"report_date": report.rows.get("report_date") if report else None,
                "fetched_at": report.fetched_at if report else None,
                "file_url": report.file_url if report else None, "error": _status["tcb_error"],
                "products": products, "listing_url": tcb.LISTING_URL},
        "items": rows,
        "summary": {"watched": sum(r["watch"] for r in rows), "covered": sum(r["source"] == "tcb" for r in rows),
                    "checked": len(checked),
                    "rising": sum(r["latest"]["price_trend"] == "rising" for r in checked),
                    "falling": sum(r["latest"]["price_trend"] == "falling" for r in checked),
                    "attention": sum(1 for r in checked if any(c["severity"] in ("high", "medium")
                                                                 for c in r["latest"]["comparisons"]))},
    }


def history(org, item_id: int) -> list[dict]:
    from .models import MarketSnapshot
    return [snapshot_payload(s) for s in MarketSnapshot.objects.filter(organization=org, item_id=item_id)[:30]]


def alerts_for(org) -> list[dict]:
    """Market findings that should appear in the Alerts list."""
    from .models import MarketSnapshot
    latest = {}
    for s in MarketSnapshot.objects.filter(organization=org, status=MarketSnapshot.OK).select_related("item").order_by("checked_at"):
        latest[s.item_id] = s
    out = []
    for s in latest.values():
        for c in (s.data or {}).get("comparisons", []):
            if c["kind"] in ("overpaying", "priced_high", "market_rising"):
                out.append({
                    "key": f"market:{s.item_id}:{c['kind']}:{s.id}", "type": "market",
                    "severity": c["severity"] if c["severity"] != "low" else "low",
                    "title": {"overpaying": "Paying more than the market", "priced_high": "Priced above the market",
                              "market_rising": "Market price rising"}[c["kind"]] + f": {s.item.name}",
                    "message": c["text"], "item_id": s.item_id, "page": "market",
                })
    return out


def bootstrap_if_needed():
    """Called when the app starts."""
    start_worker()
