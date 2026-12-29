"""P38 回归测试：首启摩擦度（Time-to-Value）离线评分与 Mermaid UTG 流程图导出。"""
import unittest

from research import html_report, insights, mcp_server


class TestP38OnboardingFrictionAndMermaidUTG(unittest.TestCase):
    def test_01_low_friction_flow_scores_low(self):
        frames = [
            {"idx": 1, "t": 0.0, "chapterType": "splash", "nextAction": {"type": "click", "label": "Start"}},
            {"idx": 2, "t": 1.5, "chapterType": "value_prop", "nextAction": {"type": "click", "label": "Continue"}},
            {"idx": 3, "t": 3.0, "chapterType": "permission", "nextAction": {"type": "click", "label": "Allow"}},
            {"idx": 4, "t": 5.0, "chapterType": "home"},
        ]
        res = insights.analyze_onboarding_friction(frames)
        self.assertEqual(res["tapsToFirstValue"], 4)
        self.assertIsNone(res["tapsToPaywall"])
        self.assertEqual(res["coldPermissionCount"], 0)
        self.assertFalse(res["forcedLoginBeforeValue"])
        self.assertEqual(res["frictionLevel"], "low")
        self.assertEqual(res["frictionScore"], 0)

    def test_02_high_friction_flow_flags_all_walls(self):
        frames = [
            {"idx": 1, "t": 0.0, "chapterType": "splash", "nextAction": {"type": "click", "label": "Go (Now)"}},
            {"idx": 2, "t": 1.2, "chapterType": "permission", "nextAction": {"type": "click", "label": "Allow Tracking"}},
            {"idx": 3, "t": 2.4, "chapterType": "signup", "nextAction": {"type": "click", "label": "Continue with Apple"}},
            {"idx": 4, "t": 4.0, "chapterType": "quiz", "nextAction": {"type": "click", "label": "Goal [1]"}},
            {"idx": 5, "t": 5.2, "chapterType": "quiz", "nextAction": {"type": "click", "label": "Next"}},
            {"idx": 6, "t": 6.4, "chapterType": "quiz", "nextAction": {"type": "click", "label": "Next"}},
            {"idx": 7, "t": 7.6, "chapterType": "personalizing", "nextAction": {"type": "click", "label": "Continue"}},
            {"idx": 8, "t": 9.0, "chapterType": "paywall", "nextAction": {"type": "click", "label": "Close"}},
            {"idx": 9, "t": 11.0, "chapterType": "home"},
        ]
        res = insights.analyze_onboarding_friction(frames)
        flag_ids = {f["id"] for f in res["flags"]}
        self.assertIn("forced_login_before_value", flag_ids)
        self.assertIn("cold_permission_prompt", flag_ids)
        self.assertIn("hard_paywall_before_value", flag_ids)
        self.assertIn("long_onboarding_quiz", flag_ids)
        self.assertIn("long_time_to_value", flag_ids)
        self.assertEqual(res["tapsToFirstValue"], 9)
        self.assertEqual(res["tapsToPaywall"], 8)
        self.assertEqual(res["wallCountBeforeValue"], 4)
        self.assertEqual(res["frictionLevel"], "high")
        self.assertGreaterEqual(res["frictionScore"], 60)

        mermaid_src = insights.render_utg_mermaid(frames)
        self.assertTrue(mermaid_src.startswith("flowchart LR"))
        self.assertIn("(3 frames)", mermaid_src)
        self.assertIn("classDef paywall", mermaid_src)
        self.assertNotIn("Goal [1]", mermaid_src)

        sess = {
            "id": "20261222-235900",
            "deviceName": "Test iPhone",
            "deviceKind": "physical",
            "frames": frames,
            "chapters": [
                {"id": "c1", "type": "quiz", "title": "Onboarding Quiz", "frameIdxs": [4, 5, 6]},
                {"id": "c2", "type": "paywall", "title": "Paywall", "frameIdxs": [8]},
            ],
        }
        md = insights.render_design_md(
            {"name": "DemoOnboarding", "bundleId": "com.example.demoonboarding", "category": "Productivity"},
            sess=sess,
        )
        self.assertIn("首启摩擦度与 Time-to-Value 评估", md)
        self.assertIn("```mermaid", md)
        self.assertIn("flowchart LR", md)

        html_bytes, _stats = html_report.build_session_html_report(
            {"name": "DemoOnboarding", "bundleId": "com.example.demoonboarding", "category": "Productivity"},
            sess,
            frames,
            lambda _f: "",
        )
        html_str = html_bytes.decode("utf-8")
        self.assertIn("首启摩擦度与 TTV", html_str)
        self.assertIn("Mermaid UTG 流程图", html_str)
        self.assertIn("forced_login_before_value", html_str)

    def test_03_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
