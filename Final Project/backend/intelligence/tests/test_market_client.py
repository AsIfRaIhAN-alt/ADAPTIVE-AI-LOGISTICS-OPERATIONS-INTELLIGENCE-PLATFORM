"""Tests for the Claude web-search client with a fake API (no network, no Django)."""
import unittest

from intelligence import market_client as mc

ANSWER = """I found current prices on Chaldal and TCB.
```json
{"product_matched": "Farm brown eggs, 12 pcs", "unit": "dozen", "price_low": "145", "price_typical": 155,
 "price_high": 165, "price_trend": "Falling", "trend_note": "Down about 8% since October.",
 "demand_signal": "normal", "demand_note": "Winter demand is steady.", "outlook": "Likely stable.",
 "confidence": "high", "summary": "Eggs cost 145-165 taka a dozen. Prices are easing."}
```"""


def fake_response(stop="end_turn", text=ANSWER):
    return {
        "type": "message", "stop_reason": stop,
        "content": [
            {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "egg price dhaka"}},
            {"type": "web_search_tool_result", "tool_use_id": "s1", "content": [
                {"type": "web_search_result", "url": "https://chaldal.com/eggs", "title": "Eggs - Chaldal", "page_age": "1 day"},
                {"type": "web_search_result", "url": "https://tcb.gov.bd/prices", "title": "TCB prices"}]},
            {"type": "text", "text": text, "citations": [
                {"type": "web_search_result_location", "url": "https://tcb.gov.bd/prices", "title": "TCB prices", "cited_text": "Egg 145-165"}]},
        ],
        "usage": {"input_tokens": 1200, "output_tokens": 300, "server_tool_use": {"web_search_requests": 1}},
    }


class MarketClientTests(unittest.TestCase):
    def test_parses_findings_sources_and_usage(self):
        calls = []

        def post(body, key):
            calls.append(body)
            self.assertEqual(body["tools"][0]["type"], "web_search_20250305")
            self.assertEqual(key, "k")
            return fake_response()

        out = mc.research({"name": "Brown Eggs (dozen)", "unit": "dozen", "our_cost": 150}, "k", post=post)
        self.assertEqual(len(calls), 1)
        self.assertEqual(out["price_low"], 145.0)
        self.assertEqual(out["price_trend"], "falling")
        self.assertEqual(out["sources"][0]["url"], "https://tcb.gov.bd/prices")  # cited first
        self.assertTrue(out["sources"][0]["cited"])
        self.assertEqual(out["queries"], ["egg price dhaka"])
        self.assertEqual(out["usage"]["searches"], 1)
        self.assertNotIn("```", out["explanation"])

    def test_pause_turn_is_continued(self):
        responses = [fake_response(stop="pause_turn", text="Searching more..."), fake_response()]

        def post(body, key):
            return responses.pop(0)

        out = mc.research({"name": "Rice", "unit": "bag"}, "k", post=post)
        self.assertEqual(out["price_typical"], 155.0)
        self.assertEqual(out["usage"]["input_tokens"], 2400)

    def test_missing_json_raises(self):
        with self.assertRaises(mc.MarketError):
            mc.research({"name": "X"}, "k", post=lambda b, k: fake_response(text="no data found"))

    def test_clean_findings_and_compare(self):
        f = mc.clean_findings({"price_low": 120, "price_high": 100, "price_trend": "weird", "confidence": "HIGH"})
        self.assertEqual((f["price_low"], f["price_high"], f["price_typical"]), (100, 120, 110))
        self.assertEqual(f["price_trend"], "unknown")
        self.assertEqual(f["confidence"], "high")
        kinds = {c["kind"] for c in mc.compare({"price_low": 100, "price_typical": 110, "price_high": 120,
                                                 "price_trend": "rising", "demand_signal": "high"}, 112, 140)}
        self.assertEqual(kinds, {"overpaying", "priced_high", "market_rising", "demand_high"})


if __name__ == "__main__":
    unittest.main()
