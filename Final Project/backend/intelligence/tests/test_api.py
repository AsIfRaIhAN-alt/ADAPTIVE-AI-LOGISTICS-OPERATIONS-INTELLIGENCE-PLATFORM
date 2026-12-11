from inventory.models import Item, Transaction

from intelligence.demo import COLD_START_ITEM, seed_organization
from intelligence.models import ItemMemory

from .helpers import ApiTestCase, make_org, make_user


class DemoOrgTests(ApiTestCase):
    """End-to-end checks on an organization filled with the synthetic demo data."""

    @classmethod
    def setUpTestData(cls):
        cls.org, cls.admin = make_org("Demo Campus Shop", "demo_admin")
        seed_organization(cls.org, user=cls.admin)

    def setUp(self):
        super().setUp()
        self.login_as(self.admin)

    def test_dashboard(self):
        r = self.client.get("/api/dashboard/")
        self.assertEqual(r.status_code, 200, r.content)
        k = r.json()["kpis"]
        self.assertGreater(k["stock_value"], 0)
        self.assertGreater(k["understock"], 0)
        self.assertGreater(k["overstock"], 0)
        self.assertEqual(len(r.json()["finance_trend"]), 12)

    def test_forecasts_with_cold_start(self):
        data = self.client.get("/api/forecast/").json()
        by_name = {i["name"]: i for i in data["items"]}
        self.assertEqual(len(by_name["A4 Paper Ream"]["demand"]["months"]), 3)
        self.assertNotEqual(by_name["A4 Paper Ream"]["demand"]["confidence"], "low")
        self.assertEqual(by_name[COLD_START_ITEM]["demand"]["confidence"], "low")
        self.assertIsNotNone(by_name["Soybean Oil 1L"]["price"])

    def test_recommendations_explain_themselves(self):
        plan = self.client.get("/api/recommendations/").json()
        levels = {p["risk"]["level"] for p in plan["items"]}
        self.assertIn("understock", levels)
        self.assertTrue(levels & {"overstock", "expiry"})
        for p in plan["items"]:
            self.assertTrue(p["reasons"])
        a4 = next(p for p in plan["items"] if p["item"] == "A4 Paper Ream")
        self.assertTrue(a4["personalization"]["applied"])  # demo has 6 confirmed decisions

    def test_alerts_rfm_finance(self):
        types = {a["type"] for a in self.client.get("/api/alerts/").json()}
        self.assertIn("understock", types)
        rfm = self.client.get("/api/rfm/").json()
        self.assertGreaterEqual(len(rfm["segments"]), 4)
        self.assertEqual(sum(sum(row) for row in rfm["grid"]), len(rfm["customers"]))
        fin = self.client.get("/api/finance/").json()
        self.assertEqual(len(fin["months"]), 12)

    def test_dismiss_alert(self):
        first = self.client.get("/api/alerts/").json()[0]
        self.client.post("/api/alerts/", {"key": first["key"]}, format="json")
        keys = [a["key"] for a in self.client.get("/api/alerts/").json()]
        self.assertNotIn(first["key"], keys)

    def test_decision_requires_reason_and_updates_memory(self):
        item = Item.objects.get(organization=self.org, name="Instant Noodles")
        r = self.client.post("/api/decisions/", {"item": item.id, "action": "modify", "final_qty": 10},
                             format="json")
        self.assertEqual(r.status_code, 400)
        before = ItemMemory.objects.get(organization=self.org, item=item).decisions
        r = self.client.post("/api/decisions/", {"item": item.id, "action": "accept", "record_purchase": True},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        if body["recommended_qty"] > 0:
            self.assertEqual(ItemMemory.objects.get(organization=self.org, item=item).decisions, before + 1)
            self.assertTrue(Transaction.objects.filter(pk=body["purchase_id"]).exists())
        self.assertEqual(len(self.client.get("/api/decisions/").json()), 13)

    def test_model_card(self):
        r = self.client.get("/api/models/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("demand", r.json())

    def test_department_head_permissions(self):
        head = make_user(self.org, "head1", "dept_head")
        self.login_as(head)
        self.assertEqual(self.client.get("/api/recommendations/").status_code, 200)
        self.assertEqual(self.client.get("/api/rfm/").status_code, 403)
        self.assertEqual(self.client.get("/api/invoices/").status_code, 403)

    def test_exports(self):
        for kind in ("recommendations", "forecasts", "rfm", "sales"):
            r = self.client.get(f"/api/export/{kind}/")
            self.assertEqual(r.status_code, 200, kind)
            self.assertGreater(len(r.content.decode("utf-8-sig").splitlines()), 2, kind)


class NewFeatureTests(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.admin = make_org("Insight Shop", "insight_admin")
        seed_organization(cls.org, user=cls.admin)

    def setUp(self):
        super().setUp()
        self.login_as(self.admin)

    def test_one_click_purchase_orders(self):
        r = self.client.post("/api/purchase-orders/", {}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        orders = r.json()
        self.assertTrue(orders)
        names = [o["supplier"]["name"] for o in orders if o["supplier"]]
        self.assertEqual(len(names), len(set(names)))  # one order per supplier
        po = orders[0]
        self.assertIn("wa.me", po["whatsapp_url"])
        # ordered items are no longer recommended again
        plan = {p["item_id"]: p for p in self.client.get("/api/recommendations/").json()["items"]}
        first = po["lines"][0]
        self.assertGreaterEqual(plan[first["item_id"]]["on_order"], first["quantity"])
        self.assertEqual(self.client.post(f"/api/purchase-orders/{po['id']}/send/").json()["status"], "sent")
        before = Transaction.objects.filter(organization=self.org, kind="purchase").count()
        r = self.client.post(f"/api/purchase-orders/{po['id']}/receive/", {"lines": []}, format="json")
        self.assertEqual(r.json()["status"], "received")
        self.assertEqual(Transaction.objects.filter(organization=self.org, kind="purchase").count(),
                         before + len(po["lines"]))

    def test_whatif(self):
        r = self.client.post("/api/whatif/", {"demand_pct": 30, "budget": 1000}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertGreaterEqual(body["after"]["total_cost"], body["before"]["total_cost"])
        self.assertTrue(body["after"]["over_budget"])

    def test_insight_endpoints(self):
        self.assertEqual(len(self.client.get("/api/cashflow/").json()["weeks"]), 8)
        profit = self.client.get("/api/profit/").json()
        self.assertTrue(profit["items"])
        self.assertIn("class", profit["items"][0])
        self.assertTrue(self.client.get("/api/pricing/").json()["items"])
        acc = self.client.get("/api/accuracy/").json()
        self.assertIsNotNone(acc["overall_pct"])
        fc = self.client.get("/api/forecast/").json()["items"]
        self.assertTrue(any(i["buy_calendar"] for i in fc))
        r = self.client.patch("/api/finance/settings/", {"cash_on_hand": 50000, "target_margin_pct": 25}, format="json")
        self.assertEqual(r.status_code, 200)
