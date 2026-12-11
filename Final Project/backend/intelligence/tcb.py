"""Free market prices from TCB (Trading Corporation of Bangladesh).

TCB publishes the Dhaka retail market prices of essential commodities every
working day as a Bangla Excel file, listed at https://tcb.gov.bd/pages/daily-rmps.
Each report has, for every commodity, today's minimum and maximum price and the
prices one week, one month and one year earlier.

This module (pure Python + openpyxl/xlrd, no Django):
* downloads the newest report (keeping TLS verification on; tcb.gov.bd sends an
  incomplete certificate chain, so the missing intermediate is fetched from the
  certificate's own "CA Issuers" address, as browsers do);
* parses the sheet into rows;
* matches a shop item (English or Bangla name) to a TCB commodity and converts
  units, e.g. eggs are priced per হালি (4 pieces) and a dozen is 3 হালি.
"""
from __future__ import annotations

import html
import io
import re
import ssl
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

LISTING_URL = "https://tcb.gov.bd/pages/daily-rmps"
USER_AGENT = "ACE-ProcureIQ/2.0 (shop inventory tool; reads the public TCB daily price list)"
TIMEOUT = 60
CERT_CACHE = Path(tempfile.gettempdir()) / "ace_tcb_intermediate.pem"

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


class TcbError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #
def norm(text) -> str:
    """NFC, no zero-width characters, Bangla digits as ASCII, single spaces, lower case."""
    t = unicodedata.normalize("NFC", str(text or ""))
    t = t.replace("‌", "").replace("‍", "").replace("\xa0", " ").translate(BN_DIGITS)
    return re.sub(r"\s+", " ", t).strip().lower()


def to_num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    m = re.search(r"\d+(?:\.\d+)?", norm(v).replace(",", ""))
    if not m:
        return None
    n = float(m.group())
    return n if n > 0 else None


def to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = norm(v)
    m = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d{2})", t)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"(20\d{2})-(\d{1,2})-(\d{1,2})", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------- #
# HTTP with full certificate verification
# --------------------------------------------------------------------------- #
def _context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    if CERT_CACHE.exists():
        try:
            ctx.load_verify_locations(cadata=CERT_CACHE.read_text())
        except Exception:
            CERT_CACHE.unlink(missing_ok=True)
    return ctx


def _fetch_missing_intermediate(host: str) -> bool:
    """Download the issuer certificate named in the server certificate (AIA), like browsers do."""
    try:
        leaf_pem = ssl.get_server_certificate((host, 443), timeout=TIMEOUT)
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as f:
            f.write(leaf_pem)
            path = f.name
        info = ssl._ssl._test_decode_cert(path)  # stdlib helper that decodes a PEM certificate
        Path(path).unlink(missing_ok=True)
        issuers = [u for u in info.get("caIssuers", ()) if u.startswith("http")]
        for url in issuers:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}),
                                        timeout=TIMEOUT) as resp:
                der = resp.read()
            if der.startswith(b"-----BEGIN"):
                pem = der.decode()
            else:
                pem = ssl.DER_cert_to_PEM_cert(der)
            CERT_CACHE.write_text(pem)
            return True
    except Exception:
        return False
    return False


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=_context()) as resp:
                return resp.read()
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, ssl.SSLCertVerificationError) and attempt == 0:
                host = urllib.parse.urlparse(url).hostname
                if _fetch_missing_intermediate(host):
                    continue
            raise TcbError(f"Could not download {url}: {reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise TcbError(f"Could not download {url}: {exc}") from exc
    raise TcbError(f"Could not download {url}")


# --------------------------------------------------------------------------- #
# Listing page
# --------------------------------------------------------------------------- #
FILE_RE = re.compile(r"""https?://[^"'\s<>]+?\.(?:xlsx|xls)\b""", re.I)
ROW_RE = re.compile(r"<tr\b.*?</tr>", re.I | re.S)


def parse_listing(page: str) -> list[dict]:
    """Report files on the listing page, newest first."""
    out, seen = [], set()
    rows = ROW_RE.findall(page) or [page]
    for row in rows:
        links = FILE_RE.findall(html.unescape(row))
        if not links:
            continue
        text = norm(re.sub(r"<[^>]+>", " ", row))
        listed = to_date(text)
        for link in links:
            if link in seen:
                continue
            seen.add(link)
            out.append({"url": link, "listed_date": listed.isoformat() if listed else None,
                        "title": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(row))).strip()[:200]})
    out.sort(key=lambda r: r["listed_date"] or "", reverse=True)
    return out


def latest_report_url() -> dict:
    page = http_get(f"{LISTING_URL}?page=1&_={int(time.time())}").decode("utf-8", "replace")
    files = parse_listing(page)
    if not files:
        raise TcbError("No price report files were found on the TCB website. The page layout may have changed.")
    return files[0]


# --------------------------------------------------------------------------- #
# Excel report
# --------------------------------------------------------------------------- #
FOOTER = ("তারকা", "যে সকল", "বাজার হতে", "সূত্র")
LAGS = ("today", "week", "month", "year")


def _sheet_rows(data: bytes, url: str = "") -> list[list]:
    if url.lower().endswith(".xls") or data[:4] == b"\xd0\xcf\x11\xe0":
        import xlrd
        book = xlrd.open_workbook(file_contents=data)
        sh = book.sheet_by_index(0)
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    row.append(xlrd.xldate.xldate_as_datetime(cell.value, book.datemode))
                else:
                    row.append(cell.value)
            rows.append(row)
        return rows
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    ws = wb.worksheets[0]
    return [list(r) for r in ws.iter_rows(values_only=True)]


def _find_header(rows):
    for i, row in enumerate(rows[:25]):
        cells = [norm(c) for c in row]
        if any("অদ্যকার" in c or "আজকের" in c for c in cells):
            cols = {}
            for j, c in enumerate(cells):
                if "হ্রাস" in c or "বৃদ্ধি" in c:
                    continue
                if "today" not in cols and ("অদ্যকার" in c or "আজকের" in c):
                    cols["today"] = j
                elif "week" not in cols and "সপ্তাহ" in c:
                    cols["week"] = j
                elif "month" not in cols and "মাস" in c and "মাসিক" not in c:
                    cols["month"] = j
                elif "year" not in cols and "বছর" in c and "বাৎসরিক" not in c and "বার্ষিক" not in c:
                    cols["year"] = j
            return i, cols
    raise TcbError("Could not find the price table in the TCB report.")


def parse_report(data: bytes, url: str = "") -> dict:
    rows = _sheet_rows(data, url)
    h, cols = _find_header(rows)
    width = max(len(r) for r in rows)
    rows = [list(r) + [None] * (width - len(r)) for r in rows]
    dates = {}
    if h + 1 < len(rows):
        for lag, c in cols.items():
            d = to_date(rows[h + 1][c]) or to_date(rows[h + 1][c + 1] if c + 1 < width else None)
            if d:
                dates[lag] = d.isoformat()
    items, category = [], None
    for row in rows[h + 2:]:
        name = norm(row[0]) if row[0] is not None else ""
        if not name:
            continue
        if any(f in name for f in FOOTER):
            break
        if "পণ্যের নাম" in name:
            continue
        unit = str(row[1] or "").strip()
        prices = {}
        for lag, c in cols.items():
            lo, hi = to_num(row[c]), to_num(row[c + 1]) if c + 1 < width else None
            if lo or hi:
                lo, hi = lo or hi, hi or lo
                prices[lag] = [min(lo, hi), max(lo, hi)]
        today_cell = norm(row[cols["today"]]) if "today" in cols else ""
        if "সর্বনিম্ন" in today_cell or (not unit and not prices):
            category = str(row[0]).strip()
            continue
        if "today" not in prices:
            continue
        items.append({"name": str(row[0]).strip(), "unit": unit, "category": category, "prices": prices})
    if not items:
        raise TcbError("The TCB report had no readable prices.")
    return {"report_date": dates.get("today"), "lag_dates": dates, "items": items}


def fetch_latest() -> dict:
    meta = latest_report_url()
    data = http_get(meta["url"])
    report = parse_report(data, meta["url"])
    report["file_url"] = meta["url"]
    report["report_date"] = report["report_date"] or meta.get("listed_date")
    return report


# --------------------------------------------------------------------------- #
# Matching shop items to TCB commodities
# --------------------------------------------------------------------------- #
# english words in the item name -> Bangla words that must appear in the TCB name
COMMODITIES = [
    (("miniket", "nazir", "najir", "fine rice", "chinigura"), ("চাল",), ("সরু", "নাজির", "মিনিকেট")),
    (("medium rice", "paijam", "lota"), ("চাল",), ("মাঝারী", "মাঝারি")),
    (("coarse rice", "swarna", "china iri", "mota"), ("চাল",), ("মোটা",)),
    (("rice", "chal", "চাল"), ("চাল",), ()),
    (("maida", "ময়দা"), ("ময়দা",), ()),
    (("atta", "flour", "আটা"), ("আটা",), ()),
    (("soybean", "soyabean", "soya", "সয়াবিন"), ("সয়াবিন",), ()),
    (("palm oil", "পাম"), ("পাম",), ()),
    (("mustard oil", "সরিষা"), ("সরিষা",), ()),
    (("lentil", "dal", "masur", "মসুর", "ডাল"), ("ডাল",), ("মশুর", "মসুর")),
    (("chickpea", "chola", "chana", "ছোলা"), ("ছোলা",), ()),
    (("sugar", "চিনি"), ("চিনি",), ()),
    (("salt", "লবণ"), ("লবণ",), ()),
    (("egg", "ডিম"), ("ডিম",), ("ফার্ম",)),
    (("onion", "পেঁয়াজ", "পিঁয়াজ"), ("পেঁয়াজ", "পিঁয়াজ"), ("দেশী",)),
    (("garlic", "রসুন"), ("রসুন",), ("দেশী",)),
    (("ginger", "আদা"), ("আদা",), ("দেশী",)),
    (("potato", "আলু"), ("আলু",), ()),
    (("dry chilli", "dried chili", "শুকনা মরিচ"), ("শুকনা মরিচ",), ()),
    (("green chilli", "chili", "chilli", "মরিচ"), ("মরিচ",), ()),
    (("turmeric", "হলুদ"), ("হলুদ",), ()),
    (("cumin", "জিরা"), ("জিরা",), ()),
    (("cinnamon", "দারুচিনি"), ("দারুচিনি",), ()),
    (("cardamom", "এলাচ"), ("এলাচ",), ()),
    (("clove", "লবঙ্গ"), ("লবঙ্গ",), ()),
    (("dates", "khejur", "খেজুর"), ("খেজুর",), ()),
    (("milk powder", "powder milk", "গুঁড়া দুধ"), ("দুধ",), ("গুঁড়া",)),
    (("broiler", "chicken", "মুরগি", "মুরগী"), ("মুরগ",), ("ব্রয়লার",)),
    (("beef", "গরুর মাংস"), ("গরু",), ()),
    (("mutton", "goat meat", "খাসি"), ("খাসি",), ()),
]

QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|কেজি|gm|g|গ্রাম|ml|মিলি|ltr|litre|liter|লিটার|l)\b", re.I)


def quantity(text: str):
    """(amount, dimension) in kg, litre or pieces, or None."""
    t = norm(text)
    m = QTY_RE.search(t)
    if m:
        n, u = float(m.group(1)), m.group(2).lower()
        if u in ("kg", "কেজি"):
            return n, "kg"
        if u in ("g", "gm", "গ্রাম"):
            return n / 1000, "kg"
        if u in ("ml", "মিলি"):
            return n / 1000, "l"
        return n, "l"
    if "হালি" in t:
        return 4.0, "pc"
    if "dozen" in t or "ডজন" in t:
        return 12.0, "pc"
    for word, dim in (("কেজি", "kg"), ("kg", "kg"), ("লিটার", "l"), ("litre", "l"), ("liter", "l")):
        if word in t:
            return 1.0, dim
    if re.search(r"\b(pc|pcs|piece|pieces)\b", t) or "পিস" in t:
        return 1.0, "pc"
    return None


def _has_word(text: str, word: str) -> bool:
    w = norm(word)
    if w.isascii():
        return re.search(rf"(?<![a-z]){re.escape(w)}s?(?![a-z])", text) is not None
    return w in text


def _our_quantity(name: str, unit: str):
    return quantity(name) or quantity(unit)


def match_item(name: str, unit: str, report: dict, manual_name: str = "", manual_factor: float | None = None):
    """Return {"row", "factor", "confidence", "note"} or None when TCB has no such commodity."""
    rows = report.get("items", [])
    if manual_name:
        row = next((r for r in rows if norm(r["name"]) == norm(manual_name)), None)
        if row is None:
            return None
        factor = manual_factor
        if not factor:
            ours, theirs = _our_quantity(name, unit), quantity(row["unit"])
            factor = ours[0] / theirs[0] if ours and theirs and ours[1] == theirs[1] else 1.0
        return {"row": row, "factor": factor, "confidence": "high", "note": "Matched by your choice."}
    n = norm(f"{name} {unit}")
    for en_words, bn_required, bn_preferred in COMMODITIES:
        if not any(_has_word(n, w) for w in en_words):
            continue
        candidates = [r for r in rows if any(norm(b) in norm(r["name"]) for b in bn_required)]
        if not candidates:
            continue
        ours = _our_quantity(name, unit)

        def score(r):
            rn = norm(r["name"] + " " + r["unit"])
            s = sum(2 for p in bn_preferred if norm(p) in rn)
            theirs = quantity(r["unit"]) or quantity(r["name"])
            if ours and theirs and ours[1] == theirs[1]:
                s += 1
                if abs(ours[0] - theirs[0]) < 1e-9:
                    s += 1
            if ("bottle" in n or "বোতল" in n) and "বোতল" in rn:
                s += 2
            if ("loose" in n or "খোলা" in n) and ("খোলা" in rn or "লুজ" in rn):
                s += 2
            return s

        row = max(candidates, key=score)
        theirs = quantity(row["unit"]) or quantity(row["name"])
        if ours and theirs and ours[1] == theirs[1]:
            factor, conf = ours[0] / theirs[0], "high"
            note = f"1 {unit or 'unit'} of yours = {factor:g} × TCB unit ({row['unit']})."
        else:
            factor, conf = manual_factor or 1.0, "medium"
            note = (f"Matched to '{row['name']}' ({row['unit']}). Units could not be compared automatically; "
                    f"set the conversion in Market watch if this is not 1:1.")
        return {"row": row, "factor": factor, "confidence": conf, "note": note}
    return None


def findings_from_row(match: dict, report: dict) -> dict:
    """Turn a matched TCB row into the same findings shape the market agent stores."""
    row, f = match["row"], match["factor"]
    p = {lag: [round(v * f, 2) for v in vals] for lag, vals in row["prices"].items()}
    lo, hi = p["today"]
    typ = round((lo + hi) / 2, 2)

    def mid(lag):
        return round(sum(p[lag]) / 2, 2) if lag in p else None

    month, week, year = mid("month"), mid("week"), mid("year")
    base = month or week
    if base:
        change = (typ / base - 1) * 100
        trend = "rising" if change >= 3 else ("falling" if change <= -3 else "stable")
        since = "a month ago" if month else "a week ago"
        trend_note = f"{'Up' if change > 0 else 'Down'} {abs(change):.1f}% since {since} (from {base:,.2f} to {typ:,.2f})."
        if abs(change) < 0.5:
            trend_note = f"Unchanged since {since} ({typ:,.2f})."
    else:
        trend, trend_note = "unknown", "No earlier price in this report."
    yearly = f" A year ago it was {year:,.2f} ({(typ / year - 1) * 100:+.0f}%)." if year else ""
    history = [{"label": lbl, "date": report.get("lag_dates", {}).get(lag), "low": p[lag][0], "high": p[lag][1],
                "typical": mid(lag)} for lag, lbl in (("year", "1 year ago"), ("month", "1 month ago"),
                                                     ("week", "1 week ago"), ("today", "Today")) if lag in p]
    return {
        "product_matched": f"{row['name']} ({row['unit']})" + (f" × {f:g}" if abs(f - 1) > 1e-9 else ""),
        "unit": row["unit"], "price_low": lo, "price_typical": typ, "price_high": hi,
        "price_trend": trend, "trend_note": trend_note + yearly,
        "demand_signal": "unknown", "demand_note": "",
        "outlook": "", "confidence": match["confidence"],
        "summary": f"Dhaka retail market price is {lo:,.0f}–{hi:,.0f} taka per your unit "
                   f"(TCB, {report.get('report_date') or 'latest report'}).",
        "explanation": match["note"], "history_points": history, "source": "tcb",
        "report_date": report.get("report_date"),
        "sources": [{"url": report.get("file_url") or LISTING_URL, "title": "TCB daily retail market price report",
                     "cited": True, "page_age": report.get("report_date")},
                    {"url": LISTING_URL, "title": "TCB daily market price list", "cited": False}],
        "queries": [], "usage": {},
    }
