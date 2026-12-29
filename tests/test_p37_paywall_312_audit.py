"""P37 回归测试：App Store Guideline 3.1.2 / 2.3.2 付费墙合规与暗模式离线审计。"""
import unittest

from research import html_report, insights, mcp_server, monetization


class TestP37Paywall312Audit(unittest.TestCase):
    def test_01_compliant_paywall_scores_zero_risk(self):
        frames = [
            {
                "idx": 3,
                "t": 6.5,
                "tags": ["paywall"],
                "ocrText": (
                    "Unlock Pro\n"
                    "Annual Plan: $49.99/year (billed annually)\n"
                    "7 days free trial, then $49.99/year. Auto-renews, cancel anytime.\n"
                    "Restore Purchases  Terms of Use  Privacy Policy"
                ),
            }
        ]
        res = monetization.audit_paywall_compliance_312(frames, [{"type": "paywall", "frameIdxs": [3]}])
        self.assertEqual(res["paywallFrameCount"], 1)
        self.assertEqual(res["riskScore"], 0)
        self.assertEqual(res["riskLevel"], "low")
        self.assertEqual(res["findings"], [])
        self.assertEqual(len(res["passedChecks"]), 6)

    def test_02_dark_pattern_paywall_flags_2026_rejection_rules(self):
        frames = [
            {
                "idx": 2,
                "t": 5.0,
                "tags": ["paywall"],
                "ocrText": (
                    "Limited Time Offer expires in 00:09:42!\n"
                    "Not sure yet? Enable Free Trial\n"
                    "Annual plan only $1.99/week\n"
                    "Try free for 3 days — Start Now\n"
                    "Rate 5 stars to unlock bonus!"
                ),
            }
        ]
        chapters = [{"type": "paywall", "title": "付费墙", "frameIdxs": [2]}]
        res = monetization.audit_paywall_compliance_312(frames, chapters)
        rule_ids = {f["ruleId"] for f in res["findings"]}
        self.assertIn("toggle_trial_paywall", rule_ids)
        self.assertIn("missing_restore_or_legal", rule_ids)
        self.assertIn("fake_urgency_scarcity", rule_ids)
        self.assertIn("annual_price_masking", rule_ids)
        self.assertIn("incentivized_review_copy", rule_ids)
        self.assertEqual(res["riskLevel"], "high")
        self.assertGreaterEqual(res["riskScore"], 75)

        sess = {
            "id": "20261222-150000",
            "deviceName": "Test iPhone",
            "deviceKind": "physical",
            "frames": frames,
            "chapters": chapters,
        }
        md = insights.render_design_md(
            {"name": "DemoPaywall", "bundleId": "com.example.demopaywall", "category": "Utilities"},
            sess=sess,
        )
        self.assertIn("App Store 3.1.2 付费墙合规与暗模式审计", md)
        self.assertIn("Free Trial Toggle", md)

        html_bytes, _stats = html_report.build_session_html_report(
            {"name": "DemoPaywall", "bundleId": "com.example.demopaywall", "category": "Utilities"},
            sess,
            frames,
            lambda _f: "",
        )
        html = html_bytes.decode("utf-8")
        self.assertIn("App Store 3.1.2 付费墙合规审计", html)
        self.assertIn("toggle_trial_paywall", html)

    def test_03_missing_renewal_disclosure_only(self):
        frames = [
            {
                "idx": 1,
                "t": 2.0,
                "tags": ["paywall"],
                "ocrText": "Try free for 7 days! Continue. Restore Purchases Terms Privacy",
            }
        ]
        res = monetization.audit_paywall_compliance_312(frames)
        rule_ids = {f["ruleId"] for f in res["findings"]}
        self.assertEqual(rule_ids, {"missing_renewal_disclosure"})
        self.assertEqual(res["riskLevel"], "medium")

    def test_04_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
