"""P41 回归测试：离线双会话拆解 Diff 引擎（跨版本/竞品对比）与 Markdown 报告渲染。"""
import unittest

from research import mcp_server, teardown_engine


class TestP41TeardownSessionDiff(unittest.TestCase):
    def test_01_compare_two_sessions_across_all_dimensions(self):
        baseline = {
            "id": "competitor-v1.0",
            "chapters": [
                {"id": "c1", "type": "splash", "frameIdxs": [1]},
                {"id": "c2", "type": "paywall", "frameIdxs": [2]},
                {"id": "c3", "type": "home", "frameIdxs": [3]},
            ],
            "frames": [
                {"idx": 1, "t": 0.0, "chapterType": "splash"},
                {
                    "idx": 2,
                    "t": 2.0,
                    "chapterType": "paywall",
                    "ocrText": "Enable Free Trial! Annual plan $1.99/week. Expires in 00:05:00!",
                    "a11yElements": [
                        {"role": "button", "accessibilityLabel": "", "rect": {"x": 350, "y": 10, "w": 20, "h": 20}},
                    ],
                },
                {"idx": 3, "t": 4.0, "chapterType": "home"},
            ],
            "telemetrySummary": {
                "detectedSdks": [{"sdk": "OpenAI"}, {"sdk": "RevenueCat"}],
                "aiBackends": [{"sdk": "OpenAI"}],
                "prePermissionTrackers": [],
            },
            "designTokensSummary": {"isDark": False, "primaryAccent": "#2563EB", "contrastRatio": 2.5},
        }

        candidate = {
            "id": "competitor-v2.0",
            "chapters": [
                {"id": "c1", "type": "splash", "frameIdxs": [1]},
                {"id": "c2", "type": "signup", "frameIdxs": [2]},
                {"id": "c3", "type": "paywall", "frameIdxs": [3]},
                {"id": "c4", "type": "home", "frameIdxs": [4]},
            ],
            "frames": [
                {"idx": 1, "t": 0.0, "chapterType": "splash"},
                {"idx": 2, "t": 1.5, "chapterType": "signup"},
                {
                    "idx": 3,
                    "t": 3.0,
                    "chapterType": "paywall",
                    "ocrText": (
                        "Annual Plan $49.99/year billed annually. "
                        "7 days free trial, then $49.99/year. Cancel anytime. "
                        "Restore Purchases Terms Privacy"
                    ),
                    "a11yElements": [
                        {"role": "button", "accessibilityLabel": "Close paywall", "rect": {"x": 330, "y": 60, "w": 44, "h": 44}},
                    ],
                },
                {"idx": 4, "t": 5.0, "chapterType": "home"},
            ],
            "telemetrySummary": {
                "detectedSdks": [{"sdk": "Anthropic Claude"}, {"sdk": "Superwall"}, {"sdk": "AppsFlyer"}],
                "aiBackends": [{"sdk": "Anthropic Claude"}],
                "prePermissionTrackers": [{"sdk": "AppsFlyer"}],
            },
            "designTokensSummary": {"isDark": True, "primaryAccent": "#10B981", "contrastRatio": 11.4},
        }

        diff = teardown_engine.compare_teardown_sessions(baseline, candidate)
        self.assertEqual(diff["onboarding"]["deltaFrames"], 1)
        self.assertIn("signup_wall", diff["onboarding"]["addedWalls"])
        self.assertGreater(diff["onboarding"]["deltaFrictionScore"], 0)

        self.assertEqual(diff["telemetry"]["addedAiBackends"], ["Anthropic Claude"])
        self.assertEqual(diff["telemetry"]["removedAiBackends"], ["OpenAI"])
        self.assertEqual(diff["telemetry"]["addedPrePermissionTrackers"], ["AppsFlyer"])

        self.assertLess(diff["paywall312"]["deltaRiskScore"], 0)
        self.assertIn("toggle_trial_paywall", diff["paywall312"]["resolvedRules"])

        self.assertGreater(diff["accessibility"]["deltaA11yScore"], 0)
        self.assertIn("hig_touch_target_44pt", diff["accessibility"]["resolvedIssues"])

        self.assertTrue(diff["visual"]["themeFlipped"])
        self.assertTrue(diff["visual"]["accentChanged"])

        md = teardown_engine.render_teardown_diff_md(diff)
        self.assertIn("Teardown Diff", md)
        self.assertIn("Anthropic Claude", md)
        self.assertIn("toggle_trial_paywall", md)
        self.assertIn("#2563EB", md)
        self.assertIn("#10B981", md)

    def test_02_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
