"""Market agent API with a fake TCB report and a fake Claude API (no network)."""
import tempfile
from pathlib import Path
from unittest import mock

from django.test import override_settings

from intelligence import market, tcb
from inventory.models import Item

from .helpers import ApiTestCase, make_org
from .test_market_client import fake_response
from .test_tcb import make_report

CONFIG = Path(tempfile.mkdtemp()) / "ai.json"


def fake_tcb():
    data = tcb.parse_report(make_report(), "r.xlsx")
    data["file_url"] = "https://objectstorage.example.com/tcb/2026-12-09.xlsx"
    return data


@override_settings(ACE_MARKET_CONFIG=CONFIG)
class MarketApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        CONFIG.unlink(missing_ok=True)
        market._status.update({"tcb_error": None, "tcb_attempt": None, "last_error": None})
        self.org, self.admin = make_org()
        self.login_as(self.admin)
        self.eggs = Item.objects.create(organization=self.org, name="Brown Eggs", unit="dozen", sell_price=190)
        self.toner = Item.objects.create(organization=self.org, name="Printer Toner 85A", unit="pcs", sell_price=0)
        patcher = mock.patch("intelligence.tcb.fetch_latest", side_effect=fake_tcb)
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)

    def test_tcb_research_is_free_and_automatic(self):
        r = self.client.post(f"/api/market/{self.eggs.id}/")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body["source"], "tcb")
        self.assertEqual((body["price_low"], body["price_high"]), (144.0, 156.0))  # 3 hali per dozen
        self.assertEqual(len(body["history_points"]), 4)
        overview = self.client.get("/api/market/").json()
        self.assertEqual(overview["tcb"]["report_date"], "2026-12-09")
        self.assertTrue(overview["tcb"]["products"])
        row = {r["item_id"]: r for r in overview["items"]}
        self.assertEqual(row[self.eggs.id]["source"], "tcb")
        self.assertIsNone(row[self.toner.id]["source"])  # not in TCB, no key

    def test_uncovered_item_without_key(self):
        r = self.client.post(f"/api/market/{self.toner.id}/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("not in the TCB price list", r.json()["detail"])

    def test_agent_cycle_updates_once_per_report(self):
        Item.objects.create(organization=self.org, name="Soybean Oil 1L", unit="bottle")
        self.assertEqual(market.run_cycle(), 2)  # eggs + oil; toner skipped
        self.assertEqual(market.run_cycle(), 0)  # same report: nothing new

    def test_manual_tcb_choice(self):
        r = self.client.patch(f"/api/items/{self.toner.id}/", {"tcb_product": "চিনি", "tcb_factor": 2}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.client.post(f"/api/market/{self.toner.id}/")
        self.assertEqual(r.json()["price_low"], 250.0)

    def test_optional_claude_for_uncovered_items(self):
        r = self.client.post("/api/market/settings/", {"api_key": "sk-ant-test-1234"}, format="json")
        self.assertNotIn("sk-ant-test-1234", r.content.decode())
        with mock.patch("intelligence.market_client._default_post", return_value=fake_response()):
            r = self.client.post(f"/api/market/{self.toner.id}/")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["source"], "claude")

    def test_run_now(self):
        r = self.client.post("/api/market/run/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("2026-12-09", r.json()["detail"])
