"""Tests for the business-insight helpers (no Django needed)."""
import unittest


from intelligence.ml import insights, planning


class InsightTests(unittest.TestCase):
    def test_buy_calendar_finds_cheap_season(self):
        labels, values = [], []
        for i in range(36):
            m = i % 12 + 1
            labels.append(f"{2024 + i // 12}-{m:02d}")
            season = 0.9 if m in (1, 2) else (1.1 if m in (6, 7) else 1.0)
            values.append(100 * 1.01 ** i * season)
        cal = insights.buy_calendar(labels, values)
        self.assertTrue(cal["seasonal"])
        self.assertEqual(set(cal["cheapest"]), {"Jan", "Feb"})
        self.assertEqual(set(cal["dearest"]), {"Jun", "Jul"})
        self.assertAlmostEqual(cal["trend_pct_per_year"], 12.7, delta=2)
        self.assertIsNone(insights.buy_calendar(labels[:6], values[:6]))

    def test_price_advice(self):
        up = insights.price_advice(80, 92, 100, 20)
        self.assertEqual(up["status"], "raise")
        self.assertGreaterEqual(up["suggested_price"], 115)
        self.assertEqual(insights.price_advice(80, 80, 100, 20)["status"], "ok")
        self.assertEqual(insights.price_advice(50, 50, 100, 20)["status"], "room")
        self.assertEqual(insights.round_price(113.2), 115)

    def test_profit_classes(self):
        rows = insights.classify_profit([
            {"gross_profit": 9000, "margin_pct": 25, "turnover": 3},
            {"gross_profit": 8000, "margin_pct": 5, "turnover": 4},
            {"gross_profit": 200, "margin_pct": 30, "turnover": 2},
            {"gross_profit": 100, "margin_pct": 20, "turnover": 0.2},
            {"gross_profit": -50, "margin_pct": -3, "turnover": 1},
        ])
        self.assertEqual([r["class"] for r in rows], ["star", "volume", "niche", "slow", "loss"])

    def test_cash_projection(self):
        res = insights.project_cash(1000, [
            {"label": "W1", "inflow": {"sales": 500}, "outflow": {"purchases": 2000}},
            {"label": "W2", "inflow": {"sales": 800}, "outflow": {}},
        ])
        self.assertEqual(res["closing"], 300)
        self.assertTrue(res["goes_negative"])
        self.assertEqual(res["lowest_week"], "W1")

    def test_accuracy(self):
        self.assertEqual(insights.accuracy_pct([90, 110], [100, 100]), 90.0)
        s = insights.accuracy_summary([{"item": "A", "points": [{"predicted": 100, "actual": 100, "low": 90, "high": 110}]}])
        self.assertEqual(s["overall_pct"], 100.0)
        self.assertEqual(s["within_range_pct"], 100.0)

    def test_on_order_reduces_quantity(self):
        d = {"method": "gradient_boosting", "confidence": "high",
             "months": [{"h": h, "point": 100, "low": 90, "high": 110} for h in (1, 2, 3)]}
        sup = [{"id": 1, "name": "S", "price": 10, "delivery_days": 3, "quality": 4}]
        base = planning.plan_item({"id": 1, "name": "X", "unit": "pcs"}, 0, d, None, sup)
        less = planning.plan_item({"id": 1, "name": "X", "unit": "pcs"}, 0, d, None, sup, on_order=60)
        self.assertEqual(base["quantity"] - less["quantity"], 60)


if __name__ == "__main__":
    unittest.main()
