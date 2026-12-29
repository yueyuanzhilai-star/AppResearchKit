import os
import tempfile
import unittest

from PIL import Image, ImageDraw

from research import explorer, store


class TestP24StorePersistAndPillDedup(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory()
        store.set_data_dir(self._tmp.name)

    def tearDown(self):
        store.set_data_dir(self._orig_data_dir)
        self._tmp.cleanup()

    def test_update_session_persists_device_spec_utg_and_auto_actions(self):
        bid = "com.example.demoapp"
        store.save_app({"bundleId": bid, "name": "DemoApp"})
        sess = store.create_session(bid, "自动巡航测试")
        spec = {"rawW": 1505, "rawH": 2139, "logicalW": 1003, "logicalH": 1426, "cropped": False}
        utg = {"nodes": 5, "edges": 4, "ineffectiveCount": 0}
        actions = [{"step": 1, "frameIdx": 1, "action": "auto_click", "label": "连接相册", "x": 0.5, "y": 0.89, "t": 12.3}]
        store.update_session(bid, sess["id"], {
            "deviceSpec": spec,
            "utgSummary": utg,
            "autoActions": actions,
        })
        loaded = store.get_session(bid, sess["id"])
        self.assertEqual(loaded.get("deviceSpec"), spec)
        self.assertEqual(loaded.get("utgSummary"), utg)
        self.assertEqual(loaded.get("autoActions"), actions)

    def test_connect_photos_cta_clicks_button_instead_of_scroll_or_stop(self):
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        ocr_boxes = [
            {"t": "连接相册", "x": 0.533, "y": 0.891, "w": 0.104, "h": 0.021},
            {"t": "连接相册", "x": 0.5, "y": 0.89, "w": 0.0, "h": 0.0},
        ]
        dec = exp.decide_next_action(
            img=None,
            ocr_text="连接相册",
            ocr_boxes=ocr_boxes,
            ui_tree={},
            tags=["feature"],
            page_key="feature|abc123",
        )
        self.assertEqual(dec["action"], "click")
        self.assertIn("连接相册", dec["label"])
        self.assertAlmostEqual(dec["y"], 0.891, delta=0.01)

    def test_detect_bottom_cta_pill_deduplicates_identical_ocr_labels(self):
        img = Image.new("RGB", (360, 720), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        # 绘制居中的高对比度黑色底部主按钮胶囊 (y ≈ 0.89)
        draw.rounded_rectangle([40, 615, 320, 665], radius=24, fill=(18, 18, 18))
        dup_ocr = [
            {"t": "连接相册", "x": 0.533, "y": 0.891, "w": 0.104, "h": 0.021},
            {"t": "连接相册", "x": 0.5, "y": 0.89, "w": 0.0, "h": 0.0},
        ]
        pill = explorer.detect_bottom_cta_pill(img, ocr_boxes=dup_ocr)
        self.assertIsNotNone(pill)
        self.assertAlmostEqual(pill[0], 0.5, delta=0.06)
        self.assertAlmostEqual(pill[1], 0.89, delta=0.03)

        # 两个不同文案的 Tab 仍应被拦截，不误判为单胶囊按钮
        multi_tab_ocr = [
            {"t": "首页", "x": 0.25, "y": 0.89, "w": 0.08, "h": 0.02},
            {"t": "设置", "x": 0.75, "y": 0.89, "w": 0.08, "h": 0.02},
        ]
        self.assertIsNone(explorer.detect_bottom_cta_pill(img, ocr_boxes=multi_tab_ocr))


if __name__ == "__main__":
    unittest.main()
