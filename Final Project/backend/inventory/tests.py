from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from intelligence.tests.helpers import ApiTestCase, make_org

from .models import Item
from .stock import stock_of


class InventoryTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.org, self.admin = make_org()
        self.login_as(self.admin)
        self.today = timezone.localdate()
        self.item = self.client.post("/api/items/", {"name": "A4 Paper Ream", "unit": "ream"}, format="json").json()
        self.supplier = self.client.post("/api/suppliers/", {"name": "Rahman Stationers", "delivery_days": 2},
                                         format="json").json()

    def tx(self, kind, qty, **kw):
        data = {"kind": kind, "item": self.item["id"], "quantity": qty, "date": str(self.today)}
        data.update(kw)
        return self.client.post("/api/transactions/", data, format="json")

    def test_stock_is_replayed_from_movements(self):
        self.assertEqual(self.tx("purchase", 100, unit_cost="520", supplier=self.supplier["id"]).status_code, 201)
        self.assertEqual(self.tx("consumption", 30).status_code, 201)
        self.assertEqual(stock_of(self.org, self.item["id"]), 70)
        self.assertEqual(self.tx("count", 65).status_code, 201)
        self.assertEqual(stock_of(self.org, self.item["id"]), 65)
        items = self.client.get("/api/items/").json()
        self.assertEqual(items[0]["stock"], 65)

    def test_invalid_movements_rejected(self):
        r = self.tx("consumption", 5)
        self.assertEqual(r.status_code, 400)
        self.assertIn("quantity", r.json())
        self.assertEqual(self.tx("purchase", 10).status_code, 400)  # unit cost missing
        future = str(self.today + timedelta(days=2))
        self.assertEqual(self.tx("purchase", 10, unit_cost="1", date=future).status_code, 400)
        self.assertEqual(self.tx("purchase", -3, unit_cost="1").status_code, 400)

    def test_editing_consumption_rechecks_stock(self):
        self.tx("purchase", 50, unit_cost="10")
        tid = self.tx("consumption", 20).json()["id"]
        r = self.client.patch(f"/api/transactions/{tid}/", {"quantity": 45}, format="json")
        self.assertEqual(r.status_code, 200)
        r = self.client.patch(f"/api/transactions/{tid}/", {"quantity": 60}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_organization_isolation(self):
        other_org, other_admin = make_org("Other Org", "admin2")
        foreign = Item.objects.create(organization=other_org, name="Secret item")
        self.assertNotIn("Secret item", [i["name"] for i in self.client.get("/api/items/").json()])
        self.assertEqual(self.client.get(f"/api/items/{foreign.id}/").status_code, 404)
        r = self.client.post("/api/transactions/", {"kind": "count", "item": foreign.id, "quantity": 5,
                                                    "date": str(self.today)}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_duplicate_item_name_rejected(self):
        r = self.client.post("/api/items/", {"name": "a4 paper ream"}, format="json")
        self.assertEqual(r.status_code, 400)


class CsvTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.org, self.admin = make_org()
        self.login_as(self.admin)

    def upload(self, kind, text, commit):
        f = SimpleUploadedFile("data.csv", text.encode("utf-8"), content_type="text/csv")
        return self.client.post(f"/api/import/{kind}/", {"file": f, "commit": "true" if commit else "false"},
                                format="multipart")

    def test_preview_then_commit(self):
        csv_text = "name,category,unit,sell_price\nA4 Paper,Stationery,ream,0\nডিম (Eggs),Food,dozen,165\n"
        r = self.upload("items", csv_text, commit=False)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["rows"], 2)
        self.assertEqual(Item.objects.filter(organization=self.org).count(), 0)
        r = self.upload("items", csv_text, commit=True)
        self.assertEqual(r.json()["saved"], 2)
        self.assertTrue(Item.objects.filter(organization=self.org, name="ডিম (Eggs)").exists())

    def test_errors_save_nothing(self):
        Item.objects.create(organization=self.org, name="Toner")
        bad = ("kind,item,quantity,unit_cost,date\n"
               "purchase,Toner,5,3200,2026-01-05\n"
               "purchase,Unknown thing,5,10,2026-01-05\n"
               "purchase,Toner,abc,10,2026-01-05\n")
        r = self.upload("transactions", bad, commit=True)
        self.assertEqual(r.status_code, 400)
        rows = [e["row"] for e in r.json()["errors"]]
        self.assertEqual(rows, [3, 4])
        self.assertEqual(Item.objects.get(name="Toner").transactions.count(), 0)

    def test_template_and_export(self):
        r = self.client.get("/api/import/prices/template/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("unit_price", r.content.decode("utf-8-sig"))
        Item.objects.create(organization=self.org, name="Marker")
        r = self.client.get("/api/export/items/")
        self.assertIn("Marker", r.content.decode("utf-8-sig"))
