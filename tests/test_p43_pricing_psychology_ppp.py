"""P43 回归测试：订阅定价心理学（周付锚点/诱饵档/买断回本）与全球 PPP 本地化溢价审计。"""
import unittest

from research import mcp_server, pricing


class TestP43PricingPsychologyPPP(unittest.TestCase):
    def test_01_extreme_weekly_anchor_decoy_and_ppp_overpricing(self):
        skus = [
            {"cycle": "weekly", "price": 7.99},
            {"cycle": "monthly", "price": 9.99},
            {"cycle": "annual", "price": 49.99},
            {"cycle": "lifetime", "price": 59.99},
        ]
        territories = {
            "US": 49.99,
            "DE": 49.99,
            "JP": 7800,
            "BR": 299.90,
            "IN": 4299,
            "TR": 1799,
        }
        res = pricing.audit_subscription_pricing_psychology(skus, territory_prices=territories)
        self.assertGreaterEqual(res["weeklyToAnnualRatio"], 8.0)
        self.assertTrue(res["monthlyDecoyDetected"])
        self.assertLess(res["lifetimePaybackYears"], 1.5)

        finding_ids = {f["id"] for f in res["findings"]}
        self.assertIn("extreme_weekly_anchor", finding_ids)
        self.assertIn("monthly_decoy_tier", finding_ids)
        self.assertIn("underpriced_lifetime", finding_ids)
        self.assertIn("ppp_localization_gap", finding_ids)

        for cc in ("JP", "BR", "IN", "TR"):
            self.assertIn(cc, res["overpricedTerritories"])
        self.assertNotIn("US", res["overpricedTerritories"])

        md = pricing.render_pricing_psychology_md(res)
        self.assertIn("Global PPP Territory Matrix", md)
        self.assertIn("8.31x", md)
        self.assertIn("BR", md)

    def test_02_well_localized_ppp_has_no_overpriced_territories(self):
        skus = [
            {"cycle": "monthly", "price": 4.99},
            {"cycle": "annual", "price": 49.99},
            {"cycle": "lifetime", "price": 129.99},
        ]
        territories = {
            "US": 49.99,
            "JP": 5000,
            "IN": 1399,
            "BR": 139.90,
        }
        res = pricing.audit_subscription_pricing_psychology(skus, territory_prices=territories)
        self.assertEqual(res["overpricedTerritories"], [])
        finding_ids = {f["id"] for f in res["findings"]}
        self.assertNotIn("ppp_localization_gap", finding_ids)
        self.assertNotIn("underpriced_lifetime", finding_ids)

    def test_03_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
