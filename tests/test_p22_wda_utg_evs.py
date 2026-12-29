# -*- coding: utf-8 -*-
"""P22 治本三件套单元测试：WDA v13 JSON源与参数、结构树哈希、UTG/INEFFECTIVE/EVS/tagLimitMax/防跳出守护。"""
import unittest

from research import explorer, wda_driver


class TestP22WdaAndExplorer(unittest.TestCase):
    def test_fast_wda_settings_has_v13_tuning(self):
        cfg = wda_driver.FAST_WDA_SETTINGS
        self.assertEqual(cfg.get("waitForIdleTimeout"), 0)
        self.assertEqual(cfg.get("animationCoolOffTimeout"), 0)
        self.assertIs(cfg.get("waitForQuiescence"), False)
        self.assertGreaterEqual(float(cfg.get("accessibilityDeadline") or 0), 3.0)
        self.assertIs(cfg.get("useJSONSource"), True)
        self.assertLessEqual(int(cfg.get("snapshotMaxDepth") or 99), 40)
        self.assertEqual(cfg.get("mjpegServerPort"), 9100)
        self.assertIs(cfg.get("reduceMotion"), True)
        self.assertIn("accessible", cfg.get("pageSourceExcludedAttributes") or "")

    def test_parse_wda_source_json_normalizes_foldable(self):
        tree = {
            "type": "XCUIElementTypeApplication",
            "rect": {"x": 0, "y": 0, "width": 1003, "height": 1426},
            "children": [
                {
                    "type": "XCUIElementTypeButton",
                    "label": "继续",
                    "isVisible": True,
                    "isEnabled": True,
                    "rect": {"x": 100, "y": 1220, "width": 803, "height": 100},
                },
                {
                    "type": "XCUIElementTypeStaticText",
                    "label": "隐藏文案",
                    "isVisible": False,
                    "isEnabled": True,
                    "rect": {"x": 100, "y": 400, "width": 200, "height": 40},
                },
            ],
        }
        items = wda_driver.parse_wda_source_json(tree)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["label"], "继续")
        self.assertAlmostEqual(items[0]["x"], 0.5, delta=0.01)
        self.assertAlmostEqual(items[0]["y"], 1270.0 / 1426.0, delta=0.01)

    def test_structure_hash_masks_clock_and_status_bar(self):
        t1 = {
            "elements": [
                {"role": "AXStaticText", "label": "09:41", "x": 0.1, "y": 0.02, "enabled": True},
                {"role": "AXButton", "label": "回顾2026年", "x": 0.5, "y": 0.5, "enabled": True},
                {"role": "AXButton", "label": "12:30 提醒", "x": 0.5, "y": 0.7, "enabled": True},
            ]
        }
        t2 = {
            "elements": [
                {"role": "AXStaticText", "label": "18:05", "x": 0.1, "y": 0.02, "enabled": True},
                {"role": "AXButton", "label": "回顾2025年", "x": 0.5, "y": 0.5, "enabled": True},
                {"role": "AXButton", "label": "23:59 提醒", "x": 0.5, "y": 0.7, "enabled": True},
            ]
        }
        h1 = explorer.compute_structure_hash(t1)
        h2 = explorer.compute_structure_hash(t2)
        self.assertEqual(h1, h2)
        s1 = explorer.compute_structure_sigs(t1)
        s2 = explorer.compute_structure_sigs(t2)
        self.assertGreaterEqual(explorer.tree_jaccard_similarity(s1, s2), 0.85)

    def test_instant_ineffective_and_restore_app(self):
        exp = explorer.AutoExplorer()
        ui = {
            "elements": [
                {"role": "AXButton", "label": "无响应按钮", "x": 0.5, "y": 0.4, "w": 0.4, "h": 0.08, "enabled": True},
                {"role": "AXButton", "label": "有效按钮", "x": 0.5, "y": 0.6, "w": 0.4, "h": 0.08, "enabled": True},
            ]
        }
        d1 = exp.decide_next_action(ui_tree=ui, tags=["home"], page_key="home|abc")
        self.assertEqual(d1["label"], "无响应按钮")
        res = exp.record_transition("home|abc", visual_changed=False)
        self.assertEqual(res, "ineffective")
        self.assertEqual(exp.utg_summary()["ineffectiveCount"], 1)

        d2 = exp.decide_next_action(ui_tree=ui, tags=["home"], page_key="home|abc")
        self.assertEqual(d2["label"], "有效按钮")
        res2 = exp.record_transition(
            "safari|ext",
            visual_changed=True,
            dst_bundle_id="com.apple.mobilesafari",
            target_bundle_id="com.example.demoapp",
        )
        self.assertEqual(res2, "restore_app")
        self.assertEqual(exp.utg_summary()["ineffectiveCount"], 2)

    def test_tag_limit_max_caps_repeated_cards(self):
        exp = explorer.AutoExplorer()
        ui = {
            "elements": [
                {"role": "AXCell", "label": "卡片一", "x": 0.2, "y": 0.32, "w": 0.22, "h": 0.10, "enabled": True},
                {"role": "AXCell", "label": "卡片二", "x": 0.5, "y": 0.32, "w": 0.22, "h": 0.10, "enabled": True},
                {"role": "AXCell", "label": "卡片三", "x": 0.8, "y": 0.32, "w": 0.22, "h": 0.10, "enabled": True},
                {"role": "AXTab", "label": "设置", "x": 0.85, "y": 0.91, "w": 0.15, "h": 0.06, "enabled": True},
            ]
        }
        d1 = exp.decide_next_action(ui_tree=ui, tags=["home"], page_key="home|cards")
        self.assertEqual(d1["label"], "卡片一")
        exp.record_transition("home|cards", visual_changed=True)
        d2 = exp.decide_next_action(ui_tree=ui, tags=["home"], page_key="home|cards")
        self.assertEqual(d2["label"], "卡片二")
        exp.record_transition("home|cards", visual_changed=True)
        # 达到 TAG_LIMIT_MAX=2 后跳过第 3 张同类卡片，转而切换 Tab
        d3 = exp.decide_next_action(ui_tree=ui, tags=["home"], page_key="home|cards")
        self.assertEqual(d3["label"], "设置")


if __name__ == "__main__":
    unittest.main()
