from decimal import Decimal

from django.utils import timezone

from intelligence.tests.helpers import ApiTestCase, make_org
from inventory.models import Item, Transaction
from inventory.stock import stock_of

from .models import Customer, Invoice


class SalesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.org, self.admin = make_org()
        self.login_as(self.admin)
        self.today = timezone.localdate()
        self.eggs = Item.objects.create(organization=self.org, name="Brown Eggs", unit="dozen",
                                        sell_price=Decimal("165"))
        Transaction.objects.create(organization=self.org, kind="purchase", item=self.eggs, quantity=50,
                                   unit_cost=Decimal("140"), date=self.today)
        self.customer = Customer.objects.create(organization=self.org, name="Nusrat Jahan")

    def sell(self, qty, **kw):
        data = {"customer": self.customer.id, "date": str(self.today),
                "lines": [{"item": self.eggs.id, "quantity": qty}]}
        data.update(kw)
        return self.client.post("/api/invoices/", data, format="json")

    def test_invoice_reduces_stock_and_uses_sell_price(self):
        r = self.sell(4, discount="10")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(Decimal(body["total"]), Decimal("650"))  # 4 x 165 - 10
        self.assertEqual(body["status"], "paid")
        self.assertTrue(body["number"].startswith("INV-"))
        self.assertEqual(stock_of(self.org, self.eggs.id), 46)

    def test_cannot_sell_more_than_stock(self):
        r = self.sell(60)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 0)

    def test_credit_sale_and_payment(self):
        inv = self.sell(2, paid_amount="100").json()
        self.assertEqual(inv["status"], "partial")
        r = self.client.post(f"/api/invoices/{inv['id']}/pay/", {"amount": "500"}, format="json")
        self.assertEqual(r.status_code, 400)  # more than the balance
        r = self.client.post(f"/api/invoices/{inv['id']}/pay/", {"amount": "230"}, format="json")
        self.assertEqual(r.json()["status"], "paid")

    def test_customer_totals(self):
        self.sell(2)
        self.sell(1, paid_amount="0")
        c = next(c for c in self.client.get("/api/customers/").json() if c["id"] == self.customer.id)
        self.assertEqual(c["invoices"], 2)
        self.assertEqual(Decimal(c["total_spent"]), Decimal("495"))
        self.assertEqual(Decimal(str(c["balance"])), Decimal("165"))
        self.assertIsNotNone(c["segment"])
