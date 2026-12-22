# -*- coding: utf-8 -*-
"""P23 回归测试：复现折叠屏 iPhone Duo (1505x2139) 深色页被误裁成 1203x2139 导致点击偏移，以及 F#11 '先试一次 / 往右拽出不要的照片' 误点标题。"""
import unittest

from research import explorer


class TestP23FoldableAndGesture(unittest.TestCase):
    def test_gesture_tutorial_swipes_right_instead_of_clicking_header(self):
        exp = explorer.AutoExplorer(allow_scroll=True)
        ocr_text = "先试一次\n往右拽出不要的照片\n8.13\n1.6 MB\n换一组"
        ocr_boxes = [
            {"text": "先试一次", "x": 0.159, "y": 0.112, "w": 0.22, "h": 0.04},
            {"text": "往右拽出不要的照片", "x": 0.32, "y": 0.16, "w": 0.45, "h": 0.03},
            {"text": "换一组", "x": 0.50, "y": 0.88, "w": 0.20, "h": 0.04},
        ]
        dec = exp.decide_next_action(
            ocr_text=ocr_text,
            ocr_boxes=ocr_boxes,
            ui_tree={"elements": []},
            tags=["feature"],
            page_key="feature|gesture11",
        )
        self.assertEqual(dec["action"], "scroll")
        self.assertLess(dec["fromX"], dec["toX"])
        self.assertIn("右滑动", dec["label"])

    def test_header_title_filtered_from_feature_entries(self):
        hdr = {"source": "ocr", "role": "OCRText", "label": "先试一次", "x": 0.159, "y": 0.112, "w": 0.22, "h": 0.04}
        self.assertFalse(explorer._is_feature_entry(hdr))
        close_btn = {"source": "ocr", "role": "OCRText", "label": "跳过", "x": 0.12, "y": 0.10, "w": 0.10, "h": 0.035}
        self.assertTrue(explorer._is_feature_entry(close_btn))

    def test_capture_disables_bezel_crop_for_auto_explore_and_records_device_spec(self):
        with open("research/capture.py", "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn('allow_crop = bool(crop_bezel and kind == "physical" and not auto_explore)', src)
        self.assertIn('"deviceSpec": spec', src)


if __name__ == "__main__":
    unittest.main()
