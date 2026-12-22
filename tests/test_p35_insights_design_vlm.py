"""P35 回归测试：1-2星差评章节映射、DESIGN.md SwiftUI Token 生成与本地 VLM Slow Path 视觉定位钩子。"""
import json
import unittest
from unittest import mock

from PIL import Image

from research import explorer, insights, vlm_grounding


class TestP35InsightsDesignVlm(unittest.TestCase):
    def test_review_pain_mapping_filters_low_stars_and_maps_to_chapters(self):
        sess = {
            "id": "s_p35_01",
            "chapters": [
                {"id": "ch_onb", "title": "首次引导", "type": "onboarding", "frameIdxs": [1, 2]},
                {"id": "ch_pw", "title": "前置付费墙", "type": "paywall", "frameIdxs": [3]},
                {"id": "ch_home", "title": "主工作台", "type": "home", "frameIdxs": [4]},
            ],
        }
        reviews = [
            {"rating": 1, "title": "Charged after trial!", "content": "Auto-renew scam, hard to cancel subscription."},
            {"rating": 2, "title": "太贵了", "content": "不付费不能用，付费墙太强硬"},
            {"rating": 1, "title": "Onboarding too long", "content": "Questionnaire is confusing and annoying"},
            {"rating": 2, "title": "一直闪退", "content": "打开翻译功能卡顿崩溃"},
            {"rating": 5, "title": "Love it", "content": "Even though subscription is expensive I love this app!"},
        ]
        res = insights.map_reviews_to_chapters(reviews, sess, max_rating=2)
        self.assertEqual(res["totalReviews"], 5)
        self.assertEqual(res["lowStarCount"], 4)

        hotspots = {h["chapterId"]: h for h in res["chapterHotspots"]}
        self.assertIn("ch_pw", hotspots)
        self.assertIn("ch_onb", hotspots)
        self.assertIn("ch_home", hotspots)
        pw_pains = {p["painId"] for p in hotspots["ch_pw"]["topPains"]}
        self.assertIn("billing", pw_pains)
        self.assertIn("price", pw_pains)

    def test_render_design_md_includes_swiftui_tokens_and_insights(self):
        app = {"bundleId": "com.demo.p35", "name": "Demo Studio"}
        sess = {
            "id": "s_p35_02",
            "chapters": [{"id": "ch_1", "title": "前置付费墙", "type": "paywall", "frameIdxs": [1]}],
            "telemetrySummary": {
                "detectedSdks": [{"sdk": "RevenueCat", "category": "subscription", "categoryLabel": "订阅与付费墙", "firstT": 4.2, "chapters": ["前置付费墙"]}]
            },
        }
        fake_tokens = {
            "sampledFrames": 3,
            "tokenSource": "sessions",
            "darkRatio": 0.67,
            "colors": {
                "background": "#0B101B",
                "surface": "#151E2E",
                "primaryAccent": "#38BDF8",
                "textPrimary": "#F8FAFC",
                "isDark": True,
                "contrastRatio": 17.5,
                "paletteHex": ["#0B101B", "#38BDF8", "#F8FAFC"],
            },
            "typography": {"h1Ratio": 0.05, "bodyRatio": 0.025, "ctaRatio": 0.032, "alignment": "center"},
        }
        pain_map = insights.map_reviews_to_chapters(
            [{"rating": 1, "title": "Overpriced", "content": "Paywall blocks everything"}],
            sess,
        )
        md = insights.render_design_md(app, sess=sess, app_tokens=fake_tokens, pain_mapping=pain_map)
        self.assertIn("enum AppDesignTokens", md)
        self.assertIn("#0B101B", md)
        self.assertIn("#38BDF8", md)
        self.assertIn("RevenueCat", md)
        self.assertIn("前置付费墙", md)

    def test_vlm_point_parsing_and_safety_guard_gate(self):
        p1 = vlm_grounding.parse_vlm_point('Here is the button: {"x": 0.91, "y": 0.11, "label": "关闭"}')
        self.assertEqual(p1, {"x": 0.91, "y": 0.11, "label": "关闭"})
        p2 = vlm_grounding.parse_vlm_point("<point>850 120</point>")
        self.assertEqual(p2["x"], 0.85)
        self.assertEqual(p2["y"], 0.12)
        self.assertIsNone(vlm_grounding.parse_vlm_point('{"x": 0.5, "y": 0.02}'))

        fake_resp = mock.MagicMock()
        fake_resp.read.return_value = json.dumps({
            "choices": [{"message": {"content": '{"x": 0.50, "y": 0.85, "label": "立即订阅"}'}}]
        }).encode("utf-8")
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False

        local_ep = "://".join(("http", "127.0.0.1:8080"))
        fn = vlm_grounding.build_vlm_grounding_fn(endpoint_url=local_ep, model="GUI-Owl-1.5-4B")
        self.assertIsNotNone(fn)
        img = Image.new("RGB", (390, 844), (255, 255, 255))

        with mock.patch("urllib.request.urlopen", return_value=fake_resp):
            exp = explorer.AutoExplorer(visual_grounding_fn=fn)
            exp.consecutive_ineffective = 2
            cands = [{"label": "立即订阅 ¥68/年", "x": 0.50, "y": 0.85, "w": 0.6, "h": 0.06, "role": "AXButton"}]
            dec = exp._decide_loop_breaker(img, "VIP", [], ["paywall"], "pw_1", cands)
            self.assertIsNone(dec)
            self.assertIn(exp._grid_key("pw_1", 0.50, 0.85), exp.blacklisted_zones)

        with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")):
            self.assertIsNone(fn(img=img, tags=["onboarding"]))


if __name__ == "__main__":
    unittest.main()
