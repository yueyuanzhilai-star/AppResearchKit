"""P36 回归测试：零解密 AI 推理后端 SNI 指纹、扩展 iOS SDK 目录与权限前归因触发审计。"""
import unittest

from research import html_report, insights, mcp_server, telemetry


class TestP36AiSniAndTrackerAudit(unittest.TestCase):
    def test_01_ai_backend_and_expanded_sdk_fingerprints(self):
        cases = [
            ("api.openai.com", "OpenAI API", "ai_backend"),
            ("api.anthropic.com", "Anthropic Claude API", "ai_backend"),
            ("generativelanguage.googleapis.com", "Google Gemini API", "ai_backend"),
            ("api.elevenlabs.io", "ElevenLabs Voice API", "ai_backend"),
            ("queue.fal.run", "Fal.ai", "ai_backend"),
            ("api.deepseek.com", "DeepSeek API", "ai_backend"),
            ("nom.telemetrydeck.com", "TelemetryDeck", "analytics"),
            ("api.stripe.com", "Stripe", "subscription"),
            ("checkout.paddle.com", "Paddle Web2App", "subscription"),
            ("tr.snapchat.com", "Snap Ads", "attribution"),
            ("cdn.configcat.com", "ConfigCat", "experiment"),
        ]
        for domain, expected_sdk, expected_cat in cases:
            m = telemetry.match_sdk(domain)
            self.assertIsNotNone(m, f"Expected match for {domain}")
            self.assertEqual(m["sdk"], expected_sdk)
            self.assertEqual(m["category"], expected_cat)
        self.assertGreaterEqual(len(telemetry.SDK_FINGERPRINTS), 75)

    def test_02_pre_permission_tracker_and_ai_backend_chapter_alignment(self):
        sess = {
            "id": "20261222-120000",
            "deviceName": "Test iPhone",
            "deviceKind": "physical",
            "frames": [
                {"idx": 1, "t": 0.5, "ocrText": "Welcome"},
                {"idx": 2, "t": 4.0, "ocrText": "Allow Tracking?"},
                {"idx": 3, "t": 8.0, "ocrText": "Unlock Pro"},
                {"idx": 4, "t": 12.0, "ocrText": "AI Studio"},
            ],
            "chapters": [
                {"type": "splash", "title": "启动页", "frameIdxs": [1]},
                {"type": "permission", "title": "系统权限", "frameIdxs": [2]},
                {"type": "paywall", "title": "付费墙", "frameIdxs": [3]},
                {"type": "feature", "title": "核心功能", "frameIdxs": [4]},
            ],
        }
        events = [
            {"t": 0.6, "domain": "graph.facebook.com", "kind": "sni"},
            {"t": 0.8, "domain": "api.revenuecat.com", "kind": "sni"},
            {"t": 5.0, "domain": "api.appsflyersdk.com", "kind": "dns"},
            {"t": 12.2, "domain": "api.openai.com", "kind": "sni"},
            {"t": 12.4, "domain": "api.elevenlabs.io", "kind": "sni"},
        ]
        summary = telemetry.align_telemetry_to_chapters(events, sess)
        self.assertEqual(len(summary["aiBackends"]), 2)
        ai_names = {x["sdk"] for x in summary["aiBackends"]}
        self.assertEqual(ai_names, {"OpenAI API", "ElevenLabs Voice API"})

        # Only Meta Ads fired before permission (t=0.6 < 4.0); AppsFlyer fired at 5.0 (after permission)
        # RevenueCat is subscription category, not attribution tracker
        early_names = [x["sdk"] for x in summary["prePermissionTrackers"]]
        self.assertEqual(early_names, ["Meta Ads / SDK"])

        # Verify DESIGN.md and offline HTML report surface both AI stack and pre-permission warning
        sess["telemetrySummary"] = summary
        md = insights.render_design_md(
            {"name": "DemoAI", "bundleId": "com.example.demoai", "category": "Productivity"},
            sess=sess,
        )
        self.assertIn("OpenAI API", md)
        self.assertIn("ElevenLabs Voice API", md)
        self.assertIn("权限前触发归因警示", md)

        html_bytes, _stats = html_report.build_session_html_report(
            {"name": "DemoAI", "bundleId": "com.example.demoai", "category": "Productivity"},
            sess,
            sess["frames"],
            lambda _f: "",
        )
        html = html_bytes.decode("utf-8")
        self.assertIn("AI 推理后端", html)
        self.assertIn("权限前触发归因", html)

    def test_03_mcp_invariants_preserved(self):
        tools = mcp_server._TOOL_DEFS
        self.assertEqual(len(tools), 29)
        delete_tools = [t["name"] for t in tools if str(t.get("name", "")).startswith("delete_")]
        self.assertEqual(delete_tools, [])


if __name__ == "__main__":
    unittest.main()
