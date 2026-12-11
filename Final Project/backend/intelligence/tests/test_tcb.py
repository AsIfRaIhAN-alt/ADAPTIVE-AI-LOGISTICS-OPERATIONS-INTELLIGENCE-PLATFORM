"""TCB parser and matching, with a report built to look like TCB's Bangla Excel sheet (no network)."""
import io
import unittest
from datetime import date

import openpyxl

from intelligence import tcb


def make_report() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ট্রেডিং কর্পোরেশন অব বাংলাদেশ"])
    ws.append(["ঢাকা মহানগরীর খুচরা বাজার দর"])
    ws.append(["পণ্যের নাম", "মাপের একক", "অদ্যকার মূল্য", None, "এক সপ্তাহ পূর্বের মূল্য", None,
               "এক মাস পূর্বের মূল্য", None, "এক বছর পূর্বের মূল্য", None, "মাসিক হ্রাস/বৃদ্ধি (%)"])
    ws.append([None, None, "০৯/১২/২০২৬", None, "০২/১২/২০২৬", None, "০৯/১১/২০২৬", None, "০৯/১২/২০২৫", None, None])
    ws.append(["চাল", None, "সর্বনিম্ন", "সর্বোচ্চ", "সর্বনিম্ন", "সর্বোচ্চ", "সর্বনিম্ন", "সর্বোচ্চ", "সর্বনিম্ন", "সর্বোচ্চ"])
    ws.append(["চাল সরু (নাজির/মিনিকেট)", "প্রতি কেজি", "৭৫", "৮৫", 75, 85, 72, 80, 68, 76, "+৬.২৫"])
    ws.append(["চাল (মোটা)/স্বর্ণা/চায়না ইরি", "প্রতি কেজি", 55, 60, 55, 60, 54, 58, 50, 55, None])
    ws.append(["সয়াবিন তেল (লুজ)", "প্রতি লিটার", 165, 170, 165, 170, 160, 165, 150, 155, None])
    ws.append(["সয়াবিন তেল (বোতল)", "১ লিটার", 185, 190, 185, 190, 175, 180, 165, 167, None])
    ws.append(["সয়াবিন তেল (বোতল)", "৫ লিটার", 900, 920, 900, 920, 860, 880, 800, 820, None])
    ws.append(["পণ্যের নাম", "মাপের একক", None])  # repeated header
    ws.append(["ডিম (ফার্ম)", "প্রতি হালি", 48, 52, 50, 54, 54, 56, 45, 48, None])
    ws.append(["চিনি", "প্রতি কেজি", 125, 130, 125, 130, 125, 130, 130, 135, None])
    ws.append(["সূত্র: টিসিবির বাজার মনিটরিং সেল"])
    ws.append(["Should not be read", "প্রতি কেজি", 1, 2])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TcbTests(unittest.TestCase):
    def setUp(self):
        self.report = tcb.parse_report(make_report(), "report.xlsx")

    def test_parse(self):
        r = self.report
        self.assertEqual(r["report_date"], date(2026, 12, 9).isoformat())
        self.assertEqual(r["lag_dates"]["year"], "2025-12-09")
        names = [i["name"] for i in r["items"]]
        self.assertEqual(len(names), 7)
        self.assertNotIn("Should not be read", names)
        rice = r["items"][0]
        self.assertEqual(rice["prices"]["today"], [75.0, 85.0])  # Bangla digits converted
        self.assertEqual(rice["category"], "চাল")

    def test_match_with_unit_conversion(self):
        eggs = tcb.match_item("Brown Eggs (dozen)", "dozen", self.report)
        self.assertEqual(eggs["factor"], 3.0)
        self.assertEqual(eggs["confidence"], "high")
        f = tcb.findings_from_row(eggs, self.report)
        self.assertEqual((f["price_low"], f["price_high"]), (144.0, 156.0))
        self.assertEqual(f["price_trend"], "falling")

        rice = tcb.match_item("চাল / Miniket Rice 5kg", "bag", self.report)
        self.assertIn("সরু", rice["row"]["name"])
        self.assertEqual(rice["factor"], 5.0)

        oil = tcb.match_item("Soybean Oil 1L", "bottle", self.report)
        self.assertEqual(oil["row"]["unit"], "১ লিটার")
        self.assertEqual(oil["factor"], 1.0)
        self.assertEqual(tcb.findings_from_row(oil, self.report)["price_trend"], "rising")

    def test_not_covered_and_false_friends(self):
        self.assertIsNone(tcb.match_item("Printer Toner 85A", "pcs", self.report))
        self.assertIsNone(tcb.match_item("Lab Gloves (box of 100)", "box", self.report))
        self.assertIsNone(tcb.match_item("Biscuits 500 gram", "pack", self.report))

    def test_manual_choice(self):
        m = tcb.match_item("House rice", "sack", self.report, manual_name="চাল (মোটা)/স্বর্ণা/চায়না ইরি", manual_factor=25)
        self.assertEqual(tcb.findings_from_row(m, self.report)["price_low"], 1375.0)

    def test_listing(self):
        page = """<table><tr><td>Daily Retail Price 08/12/2026</td><td><a href="https://objectstorage.example.com/tcb/a.xlsx">x</a></td></tr>
        <tr><td>Daily Retail Price ০৯/১২/২০২৬</td><td><a href="https://objectstorage.example.com/tcb/b.xlsx">x</a></td></tr></table>"""
        files = tcb.parse_listing(page)
        self.assertEqual(files[0]["url"].rsplit("/", 1)[1], "b.xlsx")
        self.assertEqual(files[0]["listed_date"], "2026-12-09")


if __name__ == "__main__":
    unittest.main()
