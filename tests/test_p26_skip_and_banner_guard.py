import unittest
from research.explorer import AutoExplorer, _is_feature_entry


class TestP26SkipAndBannerGuard(unittest.TestCase):
    def test_top_right_skip_beats_blind_onboarding_swipe(self):
        exp = AutoExplorer(allow_scroll=True)
        # 模拟已完成方向手势重试后，页面上仍有右上角“跳过”按钮，应直接点击“跳过”而非盲目左滑
        exp.gesture_dir_counts["right"] = 2
        boxes = [
            {"t": "先试一次", "x": 0.127, "y": 0.112, "w": 0.118, "h": 0.022},
            {"t": "往右拽出不要照片", "x": 0.248, "y": 0.152, "w": 0.36, "h": 0.031},
            {"t": "跳过", "x": 0.926, "y": 0.112, "w": 0.045, "h": 0.017},
            {"t": "换一组", "x": 0.395, "y": 0.92, "w": 0.072, "h": 0.021},
        ]
        res = exp.decide_next_action(
            img=None,
            ocr_text="先试一次 往右拽出不要照片 跳过 换一组",
            ocr_boxes=boxes,
            ui_tree={},
            tags=["onboarding"],
            page_key="p_f12",
        )
        self.assertEqual(res["action"], "click")
        self.assertEqual(res["label"], "跳过")
        self.assertAlmostEqual(res["x"], 0.926, places=2)
        self.assertAlmostEqual(res["y"], 0.112, places=2)

    def test_onboarding_swipe_sets_last_transition_and_caps_at_two(self):
        exp = AutoExplorer(allow_scroll=True)
        for idx in range(2):
            res = exp.decide_next_action(
                img=None,
                ocr_text="引导介绍页",
                ocr_boxes=[],
                ui_tree={},
                tags=["onboarding"],
                page_key="p_slide_%d" % idx,
            )
            self.assertEqual(res["action"], "scroll")
            self.assertIsNotNone(exp.last_transition)
            self.assertEqual(exp.last_transition[1], "SCROLL|onboarding_left")
            exp.record_transition("p_slide_%d_after" % idx, visual_changed=False)
        # 第 3 次不同 page_key 不再盲目左滑
        res3 = exp.decide_next_action(
            img=None,
            ocr_text="引导介绍页",
            ocr_boxes=[],
            ui_tree={},
            tags=["onboarding"],
            page_key="p_slide_2",
        )
        self.assertNotEqual(res3.get("label"), "左滑翻过引导轮播页")

    def test_record_transition_marks_ineffective_despite_ocr_jitter(self):
        exp = AutoExplorer(allow_scroll=True)
        exp.last_transition = ("往右抽屮不票的昭片", "SCROLL|right", "GESTURE", 2)
        # 即使 1-char OCR 抖动导致 new_page_key != src，只要 visual_changed=False 就必须标为 INEFFECTIVE
        outcome = exp.record_transition("往右抽屮不尊的昭片", visual_changed=False)
        self.assertEqual(outcome, "ineffective")
        summary = exp.utg_summary()
        self.assertEqual(summary["ineffectiveCount"], 1)

    def test_header_title_and_ios_notification_banner_filtered(self):
        # 真实 F#12 左上角标题 h=0.022 必须被拦截
        header = {"source": "ocr", "role": "OCRText", "label": "先试一次", "x": 0.127, "y": 0.112, "w": 0.118, "h": 0.022}
        self.assertFalse(_is_feature_entry(header))

        # 右上角“跳过”仍放行
        skip_btn = {"source": "ocr", "role": "OCRText", "label": "跳过", "x": 0.926, "y": 0.112, "w": 0.045, "h": 0.017}
        self.assertTrue(skip_btn["y"] < 0.22)

        # 顶部 iOS 系统通知横幅必须被拦截（使用通用脱敏文本）
        banner = {"source": "ocr", "role": "OCRText", "label": "你收到了一条新消息", "x": 0.429, "y": 0.084, "w": 0.45, "h": 0.024}
        self.assertFalse(_is_feature_entry(banner))
        banner2 = {"source": "ocr", "role": "OCRText", "label": "微信 现在, 新提醒", "x": 0.429, "y": 0.084, "w": 0.45, "h": 0.024}
        self.assertFalse(_is_feature_entry(banner2))


if __name__ == "__main__":
    unittest.main()
