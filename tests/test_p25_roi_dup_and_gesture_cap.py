import unittest

from research import explorer


class TestP25RoiDupAndGestureCap(unittest.TestCase):
    def test_synthetic_top_roi_box_dropped_while_unique_bottom_roi_kept(self):
        ocr_boxes = [
            # 顶部零尺寸 ROI 占位框（无真实框也应丢弃，防止误点 (0.5, 0.1)）
            {"t": "先试一次", "x": 0.5, "y": 0.1, "w": 0.0, "h": 0.0},
            # 真实底部按钮 + 重复零尺寸 ROI 占位框（仅保留真实框）
            {"t": "连接相册", "x": 0.533, "y": 0.891, "w": 0.104, "h": 0.021},
            {"t": "连接相册", "x": 0.5, "y": 0.89, "w": 0.0, "h": 0.0},
            # 唯一底部零尺寸 ROI 抢救框（如 F#7 只有补扫扫出“继续”）仍应保留
            {"t": "继续", "x": 0.5, "y": 0.897, "w": 0.0, "h": 0.0},
        ]
        cands = explorer._collect_candidates({}, ocr_boxes)
        labels_coords = [(c["label"], c["x"], c["y"]) for c in cands]
        self.assertNotIn(("先试一次", 0.5, 0.1), labels_coords)
        self.assertEqual([c for c in cands if c["label"] == "连接相册"], [c for c in cands if c["label"] == "连接相册" and c["w"] > 0])
        self.assertTrue(any(c["label"] == "继续" and c["y"] == 0.897 for c in cands))

    def test_gesture_swipe_capped_globally_across_ocr_jitter_page_keys(self):
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        ocr_boxes = [
            {"t": "先试一次", "x": 0.159, "y": 0.112, "w": 0.18, "h": 0.036},
            {"t": "先试一次", "x": 0.5, "y": 0.1, "w": 0.0, "h": 0.0},
            {"t": "往右拽出不要的照片", "x": 0.5, "y": 0.25, "w": 0.45, "h": 0.03},
        ]
        # 前两次不同 page_key（模拟相册照片文字抖动）允许右滑
        d1 = exp.decide_next_action(ocr_text="先试一次 往右拽出不要的照片", ocr_boxes=ocr_boxes, tags=["onboarding"], page_key="onboarding|aaa")
        self.assertEqual(d1["action"], "scroll")
        self.assertEqual(d1["label"], "按引导向右滑动")
        tr = exp.record_transition("onboarding|aaa", visual_changed=False)
        self.assertEqual(tr, "ineffective")
        self.assertEqual(exp.utg_summary()["ineffectiveCount"], 1)

        d2 = exp.decide_next_action(ocr_text="先试一次 往右拽出不要的照片", ocr_boxes=ocr_boxes, tags=["onboarding"], page_key="onboarding|bbb")
        self.assertEqual(d2["action"], "scroll")
        exp.record_transition("onboarding|bbb", visual_changed=False)

        # 第 3 次即使 page_key 又抖动成 ccc，也禁止再次无限右滑，且绝不能误点 (0.5, 0.1) 的“先试一次”
        d3 = exp.decide_next_action(ocr_text="先试一次 往右拽出不要的照片", ocr_boxes=ocr_boxes, tags=["onboarding"], page_key="onboarding|ccc")
        self.assertNotEqual(d3.get("label"), "按引导向右滑动")
        self.assertNotEqual(d3.get("label"), "先试一次")


if __name__ == "__main__":
    unittest.main()
