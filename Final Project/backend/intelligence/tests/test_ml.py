"""Tests for the machine-learning core. They need only NumPy and scikit-learn,
so they also run without Django:  python -m unittest intelligence.tests.test_ml
"""
import unittest
from datetime import date

import numpy as np

from intelligence.ml import anomaly, planning, rfm, synthetic
from intelligence.ml.evaluation import compare_models
from intelligence.ml.forecasting import train_models
from intelligence.ml.personalization import MIN_DECISIONS, update_factor


class SharedModels:
    """Train small models once for the whole test module."""
    demand = price = card = None

    @classmethod
    def get(cls):
        if cls.demand is None:
            cls.demand, cls.price, cls.card = train_models(n_series=150, seed=3)
        return cls.demand, cls.price, cls.card


class SyntheticDataTests(unittest.TestCase):
    def test_series_are_positive_and_seasonal(self):
        rng = np.random.default_rng(0)
        s = synthetic.demand_series(rng, 36, 1, base=100, profile="summer", amplitude=1.0, noise_cv=0.01)
        self.assertTrue((s >= 0).all())
        may = s[[4, 16, 28]].mean()
        dec = s[[11, 23, 35]].mean()
        self.assertGreater(may, dec * 1.4)

    def test_prices_drift_up(self):
        rng = np.random.default_rng(1)
        p = synthetic.price_series(rng, 36, 1, base=100, drift=0.02, volatility=0.001, shock_prob=0)
        self.assertGreater(p[-1], p[0] * 1.8)


class ForecastTests(unittest.TestCase):
    def test_models_beat_simple_baselines(self):
        _, _, card = SharedModels.get()
        d = card["demand"]
        self.assertLess(d["wape_gradient_boosting"], d["wape_moving_average_3"])
        self.assertLess(d["wape_gradient_boosting"], d["wape_seasonal_naive"])
        p = card["price"]
        self.assertLess(p["mae_pct_points_gradient_boosting_h3"], p["mae_pct_points_no_change_h3"])

    def test_cold_start_and_no_data(self):
        demand, _, _ = SharedModels.get()
        out = demand.forecast_many([
            {"history": [], "last_month": 5},
            {"history": [10, 12, 14, 16], "last_month": 5},
            {"history": list(range(20, 44)), "last_month": 5},
        ])
        self.assertEqual(out[0]["method"], "no_data")
        self.assertEqual(out[1]["method"], "moving_average")
        self.assertEqual(out[1]["confidence"], "low")
        self.assertAlmostEqual(out[1]["months"][0]["point"], 14.0)
        self.assertIn(out[2]["method"], ("gradient_boosting", "moving_average"))
        for m in out[2]["months"]:
            self.assertLessEqual(m["low"], m["point"])
            self.assertLessEqual(m["point"], m["high"])

    def test_rising_trend_is_followed(self):
        demand, _, _ = SharedModels.get()
        hist = [100 * 1.04 ** i for i in range(24)]
        out = demand.forecast_many([{"history": hist, "last_month": 12}])[0]
        self.assertGreater(out["months"][0]["point"], hist[-6])

    def test_price_alert_on_clear_increase(self):
        _, price, _ = SharedModels.get()
        hist = [100 * 1.03 ** i for i in range(24)]
        out = price.forecast_many([{"history": hist, "last_month": 12}])[0]
        self.assertEqual(out["direction"], "increase")
        self.assertTrue(out["alert"])
        self.assertGreater(out["months"][2]["price"], hist[-1])
        flat = price.forecast_many([{"history": [50.0] * 24, "last_month": 12}])[0]
        self.assertFalse(flat["alert"])


def _demand(point, spread=0.1, method="gradient_boosting"):
    return {"method": method, "confidence": "high",
            "months": [{"h": h, "point": point, "low": point * (1 - spread), "high": point * (1 + spread)}
                       for h in (1, 2, 3)]}


SUPPLIERS = [
    {"id": 1, "name": "Cheap Co", "price": 10.0, "delivery_days": 7, "quality": 3},
    {"id": 2, "name": "Fast Co", "price": 10.4, "delivery_days": 2, "quality": 4},
]


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.item = {"id": 1, "name": "A4 Paper", "unit": "ream", "shelf_life_days": None, "max_stock": None}

    def test_understock_gets_order_now(self):
        plan = planning.plan_item(self.item, 5, _demand(300), None, SUPPLIERS, today=date(2026, 1, 1))
        self.assertEqual(plan["risk"]["level"], "understock")
        self.assertEqual(plan["risk"]["severity"], "high")
        self.assertGreater(plan["quantity"], 300)
        self.assertEqual(plan["urgency"], "now")
        self.assertTrue(plan["reasons"])

    def test_overstock_means_no_purchase(self):
        plan = planning.plan_item(self.item, 2000, _demand(100), None, SUPPLIERS)
        self.assertEqual(plan["risk"]["level"], "overstock")
        self.assertEqual(plan["quantity"], 0)

    def test_expiry_risk(self):
        item = {**self.item, "shelf_life_days": 20}
        plan = planning.plan_item(item, 150, _demand(150), None, SUPPLIERS)
        self.assertEqual(plan["risk"]["level"], "expiry")

    def test_price_increase_buys_ahead_and_decrease_buys_less(self):
        base = planning.plan_item(self.item, 50, _demand(200), None, SUPPLIERS)
        up = {"direction": "increase", "peak_pct": 8.0, "peak_h": 2, "alert": True,
              "explanation": "Price is expected to increase by about 8.0% in 2 months."}
        down = {**up, "direction": "decrease", "peak_pct": -8.0,
                "explanation": "Price is expected to decrease by about 8.0% in 2 months."}
        rising = planning.plan_item(self.item, 50, _demand(200), up, SUPPLIERS)
        falling = planning.plan_item(self.item, 50, _demand(200), down, SUPPLIERS)
        self.assertGreater(rising["quantity"], base["quantity"])
        self.assertGreater(rising["estimated_savings"], 0)
        self.assertLess(falling["quantity"], base["quantity"])

    def test_personalization_applied_after_min_decisions(self):
        few = planning.plan_item(self.item, 0, _demand(100), None, SUPPLIERS, {"factor": 0.75, "decisions": 2})
        many = planning.plan_item(self.item, 0, _demand(100), None, SUPPLIERS,
                                  {"factor": 0.75, "decisions": MIN_DECISIONS})
        self.assertFalse(few["personalization"]["applied"])
        self.assertTrue(many["personalization"]["applied"])
        self.assertAlmostEqual(many["quantity"] / few["quantity"], 0.75, delta=0.03)

    def test_supplier_choice_balances_price_and_delivery(self):
        best, ranked = planning.choose_supplier(SUPPLIERS)
        self.assertEqual(len(ranked), 2)
        far = [{**SUPPLIERS[0], "price": 15.0}, SUPPLIERS[1]]
        self.assertEqual(planning.choose_supplier(far)[0]["name"], "Fast Co")

    def test_budget_marks_urgent_items_first(self):
        a = planning.plan_item({**self.item, "id": 1}, 0, _demand(100), None, SUPPLIERS)
        b = planning.plan_item({**self.item, "id": 2, "name": "Toner"}, 90, _demand(100), None, SUPPLIERS)
        summary = planning.apply_budget([b, a], budget_remaining=a["estimated_cost"] + 1)
        self.assertTrue(summary["over_budget"])
        self.assertTrue(a["within_budget"])
        self.assertFalse(b["within_budget"])


class PersonalizationTests(unittest.TestCase):
    def test_factor_converges_to_habit(self):
        factor, n = 1.0, 0
        for _ in range(12):
            factor, n = update_factor(factor, n, 100, 75)
        self.assertAlmostEqual(factor, 0.75, places=3)
        self.assertEqual(update_factor(0.9, 3, 0, 10), (0.9, 3))

    def test_personalized_model_wins_for_biased_org(self):
        demand, _, _ = SharedModels.get()
        report = compare_models(demand, n_items=10, seed=5)
        org_a = report["organizations"][0]
        self.assertLess(org_a["mae"]["personalized"], org_a["mae"]["generic"])
        self.assertAlmostEqual(org_a["learned_factor"], 0.75, delta=0.08)


class RFMTests(unittest.TestCase):
    def test_scores_and_segments(self):
        today = date(2026, 12, 1)
        customers = [
            {"id": 1, "name": "Best", "purchases": [(date(2026, 11, 30), 900)] * 20},
            {"id": 2, "name": "Gone", "purchases": [(date(2025, 1, 5), 20)]},
            {"id": 3, "name": "Was great", "purchases": [(date(2025, 6, 1), 800)] * 15},
            {"id": 4, "name": "New", "purchases": [(date(2026, 11, 30), 30)]},
            {"id": 5, "name": "Mid", "purchases": [(date(2026, 8, 1), 200)] * 5},
            {"id": 6, "name": "Nobody", "purchases": []},
        ]
        out = rfm.compute_rfm(customers, today)
        seg = {c["name"]: c["segment"] for c in out["customers"]}
        self.assertNotIn("Nobody", seg)
        self.assertEqual(seg["Best"], "Champions")
        self.assertEqual(seg["Gone"], "Lost")
        self.assertIn(seg["Was great"], ("Can't Lose Them", "At Risk"))
        self.assertIn(seg["New"], ("New Customers", "Promising", "Potential Loyalists"))
        self.assertEqual(sum(sum(r) for r in out["grid"]), 5)
        self.assertAlmostEqual(sum(s["share"] for s in out["segments"]), 100, delta=0.5)

    def test_every_grid_cell_has_a_segment(self):
        for r in range(1, 6):
            for fm in range(1, 6):
                self.assertIn(rfm.segment_for(r, fm), rfm.SEGMENTS)

    def test_percentile_scores(self):
        self.assertEqual(list(rfm.percentile_scores([1, 2, 3, 4, 5])), [1, 2, 3, 4, 5])
        self.assertEqual(list(rfm.percentile_scores([1, 2, 3, 4, 5], higher_is_better=False)), [5, 4, 3, 2, 1])
        self.assertEqual(list(rfm.percentile_scores([7])), [3])


class AnomalyTests(unittest.TestCase):
    def test_injected_anomalies_are_found(self):
        """NFR8: at least 70% recall on injected anomalies."""
        rng = np.random.default_rng(4)
        rows, injected = [], set()
        rid = 0
        for item in range(10):
            for _ in range(30):
                rid += 1
                rows.append({"id": rid, "item_id": item, "quantity": float(rng.normal(100, 10)),
                             "unit_cost": float(rng.normal(50, 1.5))})
        for k in range(10):
            row = rows[k * 30 + 5]
            if k % 2:
                row["unit_cost"] *= 1.6
            else:
                row["quantity"] *= 5
            injected.add(row["id"])
        flagged = {f["id"] for f in anomaly.detect(rows)}
        recall = len(flagged & injected) / len(injected)
        self.assertGreaterEqual(recall, 0.7)
        self.assertLessEqual(len(flagged - injected), 5)


if __name__ == "__main__":
    unittest.main()
