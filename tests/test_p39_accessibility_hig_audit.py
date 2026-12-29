"""P39 回归测试：Apple HIG 44x44pt / WCAG 2.1 AA / VoiceOver 无障碍离线审计。"""
import unittest

from research import design_guard, html_report, insights, mcp_server


class TestP39AccessibilityHIGAudit(unittest.TestCase):
    def test_01_accessible_screen_passes_all_five_checks(self):
        frames = [
            {
                "idx": 1,
                "t": 0.0,
                "a11yElements": [
                    {
                        "role": "button",
                        "accessibilityLabel": "Close paywall",
                        "rect": {"x": 330, "y": 60, "w": 44, "h": 44},
                    },
                    {
                        "role": "button",
                        "accessibilityLabel": "Continue",
                        "rect": {"x": 20, "y": 720, "w": 353, "h": 54},
                    },
                ],
                "ocrBoxes": [
                    {"text": "Start Free Trial", "x": 0.1, "y": 0.2, "w": 0.8, "h": 0.03},
                ],
            }
        ]
        res = design_guard.audit_accessibility_hig(frames, design_tokens={"contrastRatio": 9.2})
        self.assertEqual(res["a11yScore"], 100)
        self.assertEqual(res["status"], "pass")
        self.assertEqual(res["findings"], [])
        self.assertEqual(len(res["passedChecks"]), 5)

    def test_02_flawed_paywall_flags_all_five_a11y_issues(self):
        frames = [
            {
                "idx": 2,
                "t": 3.5,
                "a11yElements": [
                    {
                        "role": "button",
                        "accessibilityLabel": "",
                        "rect": {"x": 0.90, "y": 0.02, "w": 0.05, "h": 0.025},
                    },
                    {
                        "role": "button",
                        "accessibilityLabel": "button",
                        "rect": {"x": 0.05, "y": 0.95, "w": 0.90, "h": 0.03},
                    },
                ],
                "ocrBoxes": [
                    {"text": "Auto-renews at $99.99/yr", "x": 0.1, "y": 0.88, "w": 0.8, "h": 0.009},
                ],
            }
        ]
        tokens = {"colors": {"contrastRatio": 2.4, "background": "#FFFFFF", "primaryAccent": "#CCCCCC"}}
        res = design_guard.audit_accessibility_hig(frames, design_tokens=tokens)
        rule_ids = {f["ruleId"] for f in res["findings"]}
        self.assertEqual(
            rule_ids,
            {
                "hig_touch_target_44pt",
                "voiceover_missing_label",
                "wcag_text_contrast",
                "hig_min_text_size",
                "hig_safe_area_clip",
            },
        )
        self.assertEqual(res["status"], "fail")
        self.assertLess(res["a11yScore"], 60)

        sess = {
            "id": "20261222-235959",
            "deviceName": "Test iPhone",
            "deviceKind": "physical",
            "frames": frames,
            "designTokensSummary": {"contrastRatio": 2.4, "background": "#FFFFFF", "primaryAccent": "#CCCCCC"},
        }
        md = insights.render_design_md(
            {"name": "DemoA11y", "bundleId": "com.example.demoa11y", "category": "Utilities"},
            sess=sess,
            app_tokens=tokens,
        )
        self.assertIn("Apple HIG 与 WCAG 无障碍审计", md)
        self.assertIn("44×44pt", md)

        html_bytes, _stats = html_report.build_session_html_report(
            {"name": "DemoA11y", "bundleId": "com.example.demoa11y", "category": "Utilities"},
            sess,
            frames,
            lambda _f: "",
        )
        html_str = html_bytes.decode("utf-8")
        self.assertIn("Apple HIG &amp; WCAG 无障碍审计", html_str)
        self.assertIn("hig_touch_target_44pt", html_str)

    def test_03_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
