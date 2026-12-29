import unittest
from research.explorer import AutoExplorer


class TestP27PaywallTierDedup(unittest.TestCase):
    def test_paywall_tiers_do_not_repeat_across_jittering_page_keys(self):
        exp = AutoExplorer(probe_subscription=False, allow_scroll=True)
        boxes = [
            {"t": "终身", "x": 0.217, "y": 0.804, "w": 0.12, "h": 0.04},
            {"t": "年度", "x": 0.500, "y": 0.804, "w": 0.12, "h": 0.04},
            {"t": "月度", "x": 0.780, "y": 0.804, "w": 0.12, "h": 0.04},
            {"t": "关闭", "x": 0.060, "y": 0.105, "w": 0.06, "h": 0.03},
        ]
        # 每次切换档位都模拟新的 page_key（复现 20261219-163159 F#18..F#21 的抖动）
        r1 = exp.decide_next_action(img=None, ocr_text="终身 年度 月度 关闭", ocr_boxes=boxes, ui_tree={}, tags=["paywall"], page_key="pw_1")
        self.assertEqual(r1["action"], "click")
        self.assertEqual(r1["label"], "终身")

        r2 = exp.decide_next_action(img=None, ocr_text="终身 年度 月度 关闭", ocr_boxes=boxes, ui_tree={}, tags=["paywall"], page_key="pw_2")
        self.assertEqual(r2["action"], "click")
        self.assertEqual(r2["label"], "年度")

        # 全局已切换 2 个档位后，即使出现新 page_key 也不再点“终身”/“年度”/“月度”，直接去找关闭按钮
        r3 = exp.decide_next_action(img=None, ocr_text="终身 年度 月度 关闭", ocr_boxes=boxes, ui_tree={}, tags=["paywall"], page_key="pw_3")
        self.assertEqual(r3["action"], "click")
        self.assertEqual(r3["label"], "关闭")


if __name__ == "__main__":
    unittest.main()
