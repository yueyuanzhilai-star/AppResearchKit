"""P40 回归测试：W3C Design Tokens (DTCG 2025.10) 导出、Apple 4.3 色相避让与 CSS 变量渲染。"""
import unittest

from research import design_guard, html_report, insights, mcp_server


class TestP40DTCGDesignTokens(unittest.TestCase):
    def test_01_export_dtcg_schema_and_css_vars(self):
        tokens = {
            "colors": {
                "background": "#0B1020",
                "surface": "#151D33",
                "primaryAccent": "#2563EB",
                "textPrimary": "#F8FAFC",
                "isDark": True,
                "contrastRatio": 14.8,
                "paletteHex": ["#0B1020", "#151D33", "#2563EB", "#F8FAFC"],
            },
            "typography": {"h1Ratio": 0.055, "bodyRatio": 0.026, "ctaRatio": 0.032},
            "tokenSource": "pillow_kmeans",
        }
        dtcg = design_guard.export_dtcg_tokens(
            tokens,
            app_meta={"name": "DemoTokens", "bundleId": "com.example.demotokens"},
            apply_43_safe_shift=False,
        )
        self.assertEqual(dtcg["color"]["primaryAccent"]["$type"], "color")
        self.assertEqual(dtcg["color"]["primaryAccent"]["$value"], "#2563EB")
        self.assertEqual(dtcg["dimension"]["radius"]["card"]["$type"], "dimension")
        self.assertEqual(dtcg["typography"]["h1"]["$type"], "typography")
        ext = dtcg["$extensions"]["com.appresearchkit"]
        self.assertEqual(ext["formatVersion"], "DTCG-2025.10")
        self.assertTrue(ext["wcagAA"])
        self.assertFalse(ext["apple43SafeShifted"])

        css = design_guard.render_css_theme_vars(dtcg)
        self.assertIn("--color-primary-accent: #2563EB;", css)
        self.assertIn("--radius-card: 18px;", css)

    def test_02_apple_43_safe_hue_shift_changes_accent_color(self):
        tokens = {"colors": {"primaryAccent": "#2563EB", "background": "#FFFFFF", "textPrimary": "#0F172A"}}
        shifted = design_guard.export_dtcg_tokens(tokens, apply_43_safe_shift=True)
        self.assertNotEqual(shifted["color"]["primaryAccent"]["$value"], "#2563EB")
        self.assertTrue(shifted["$extensions"]["com.appresearchkit"]["apple43SafeShifted"])

    def test_03_design_md_and_html_report_embed_dtcg(self):
        app = {"name": "DemoTokens", "bundleId": "com.example.demotokens", "category": "Productivity"}
        sess = {
            "id": "20261222-182000",
            "deviceName": "Test iPhone",
            "deviceKind": "physical",
            "designTokensSummary": {"background": "#FFFFFF", "primaryAccent": "#2563EB", "contrastRatio": 11.2},
            "frames": [{"idx": 1, "t": 0.0, "chapterType": "home"}],
        }
        md = insights.render_design_md(app, sess=sess, app_tokens={"colors": sess["designTokensSummary"]})
        self.assertIn("W3C Design Tokens (DTCG 2025.10 JSON)", md)
        self.assertIn('"$type": "color"', md)

        html_bytes, _stats = html_report.build_session_html_report(app, sess, sess["frames"], lambda _f: "")
        html_str = html_bytes.decode("utf-8")
        self.assertIn("W3C Design Tokens (DTCG)", html_str)
        self.assertIn("DTCG-2025.10", html_str)

    def test_04_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
