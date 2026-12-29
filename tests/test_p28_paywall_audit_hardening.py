import unittest
from research.explorer import AutoExplorer


class TestP28PaywallAuditHardening(unittest.TestCase):
    def test_probe_subscription_runs_once_even_if_page_key_jitters(self):
        exp = AutoExplorer(probe_subscription=True, allow_scroll=True)
        boxes = [
            {"t": "继续", "x": 0.500, "y": 0.931, "w": 0.60, "h": 0.06},
            {"t": "终身", "x": 0.217, "y": 0.804, "w": 0.12, "h": 0.04},
        ]
        r1 = exp.decide_next_action(img=None, ocr_text="继续 终身", ocr_boxes=boxes, ui_tree={}, tags=["paywall"], page_key="pw_a")
        self.assertTrue(r1.get("probePurchase"))
        self.assertIn("探测订阅弹出", r1["label"])

        # 即使 page_key 抖动，也不再第二次探测订阅弹窗
        r2 = exp.decide_next_action(img=None, ocr_text="继续 终身", ocr_boxes=boxes, ui_tree={}, tags=["paywall"], page_key="pw_b")
        self.assertFalse(r2.get("probePurchase"))
        self.assertEqual(r2["label"], "终身")

    def test_plan_option_skips_marketing_feature_copy(self):
        exp = AutoExplorer(probe_subscription=False, allow_scroll=True)
        boxes = [
            {"t": "无限年度翻页书", "x": 0.501, "y": 0.439, "w": 0.40, "h": 0.03},
            {"t": "解锁全部年度回忆", "x": 0.501, "y": 0.520, "w": 0.42, "h": 0.03},
            {"t": "年度", "x": 0.500, "y": 0.804, "w": 0.14, "h": 0.04},
        ]
        res = exp.decide_next_action(
            img=None,
            ocr_text="无限年度翻页书 解锁全部年度回忆 年度",
            ocr_boxes=boxes,
            ui_tree={},
            tags=["paywall"],
            page_key="pw_copy",
        )
        self.assertEqual(res["action"], "click")
        self.assertEqual(res["label"], "年度")

    def test_paywall_ax_click_does_not_clear_clicked_grid_bottom_buttons(self):
        exp = AutoExplorer(probe_subscription=False, allow_scroll=True)
        exp.mark_clicked("pw_grid", 0.217, 0.804)
        exp.mark_clicked("pw_grid", 0.500, 0.931)
        ui_tree = {
            "elements": [
                {"role": "AXButton", "label": "终身", "x": 0.217, "y": 0.60, "w": 0.30, "h": 0.08, "enabled": True},
            ]
        }
        res = exp.decide_next_action(img=None, ocr_text="终身", ocr_boxes=[], ui_tree=ui_tree, tags=["paywall"], page_key="pw_grid")
        self.assertEqual(res["action"], "click")
        self.assertTrue(exp._is_clicked("pw_grid", 0.217, 0.804))
        self.assertTrue(exp._is_clicked("pw_grid", 0.500, 0.931))


if __name__ == "__main__":
    unittest.main()
