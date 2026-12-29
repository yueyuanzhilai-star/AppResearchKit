"""P29 回归测试：
1. explorer.py 补全底部胶囊按钮（6.5）、长页面滚动（8.8）与弹窗角标关闭（9）的 last_transition 记录；
2. wda_driver.py 中 wda_accept_alert / wda_dismiss_alert 接入 _call_with_session 自愈且透传 img_size。
"""
import unittest
from unittest.mock import patch

from research import explorer, wda_driver


class TestP29TransitionAndAlertHeal(unittest.TestCase):
    def test_01_scroll_sets_last_transition(self):
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        with patch.object(explorer, "detect_bottom_cta_pill", return_value=None), \
             patch.object(explorer, "detect_corner_close_icon", return_value=None):
            dec = exp.decide_next_action(
                img=None,
                ocr_text="",
                ocr_boxes=[],
                ui_tree=[],
                tags=["feature"],
                page_key="feature|p29_scroll",
            )
        self.assertEqual(dec.get("action"), "scroll")
        self.assertIsNotNone(exp.last_transition)
        self.assertEqual(exp.last_transition[0], "feature|p29_scroll")
        self.assertEqual(exp.last_transition[2], "SCROLL")

    def test_02_bottom_cta_pill_sets_last_transition(self):
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=False)
        with patch.object(explorer, "detect_bottom_cta_pill", return_value=(0.50, 0.86)), \
             patch.object(explorer, "detect_corner_close_icon", return_value=None):
            dec = exp.decide_next_action(
                img=object(),
                ocr_text="",
                ocr_boxes=[],
                ui_tree=[],
                tags=["onboarding"],
                page_key="onboarding|p29_pill",
            )
        self.assertEqual(dec.get("action"), "click")
        self.assertIsNotNone(exp.last_transition)
        self.assertEqual(exp.last_transition[0], "onboarding|p29_pill")
        self.assertEqual(exp.last_transition[2], "PILL")

    def test_03_modal_corner_close_sets_last_transition(self):
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=False)
        with patch.object(explorer, "detect_bottom_cta_pill", return_value=None), \
             patch.object(explorer, "detect_corner_close_icon", return_value=(0.91, 0.16, "right")):
            dec = exp.decide_next_action(
                img=object(),
                ocr_text="",
                ocr_boxes=[],
                ui_tree=[],
                tags=["feature"],
                page_key="feature|p29_modal",
            )
        self.assertEqual(dec.get("action"), "click")
        self.assertIsNotNone(exp.last_transition)
        self.assertEqual(exp.last_transition[0], "feature|p29_modal")
        self.assertEqual(exp.last_transition[2], "MODAL_CLOSE")

    def test_04_accept_alert_recovers_stale_session_and_forwards_img_size(self):
        calls = []

        def fake_http(method, path, payload=None, base_url=None, timeout=4.0):
            calls.append((method, path))
            if len(calls) == 1:
                raise RuntimeError("session does not exist")
            raise RuntimeError("no such alert")

        with patch.object(wda_driver, "ensure_session", side_effect=["s-old", "s-new"]), \
             patch.object(wda_driver, "reset_session", return_value="s-new") as mock_reset, \
             patch.object(wda_driver, "_http_json", side_effect=fake_http), \
             patch.object(wda_driver, "wda_tap", return_value={"ok": True}) as mock_tap:
            res = wda_driver.wda_accept_alert(
                button_name="允许",
                fallback_xy=(0.5, 0.6),
                img_size=(1179, 2556),
            )
        self.assertTrue(res.get("ok"))
        self.assertEqual(mock_reset.call_count, 1)
        mock_tap.assert_called_once()
        self.assertEqual(mock_tap.call_args.kwargs.get("img_size"), (1179, 2556))

    def test_05_dismiss_alert_recovers_stale_session_and_forwards_img_size(self):
        calls = []

        def fake_http(method, path, payload=None, base_url=None, timeout=4.0):
            calls.append((method, path))
            if len(calls) == 1:
                raise RuntimeError("invalid session id")
            raise RuntimeError("no such alert")

        with patch.object(wda_driver, "ensure_session", side_effect=["s-old", "s-new"]), \
             patch.object(wda_driver, "reset_session", return_value="s-new") as mock_reset, \
             patch.object(wda_driver, "_http_json", side_effect=fake_http), \
             patch.object(wda_driver, "wda_tap", return_value={"ok": True}) as mock_tap:
            res = wda_driver.wda_dismiss_alert(
                button_name="取消",
                fallback_xy=None,
                img_size=(1179, 2556),
            )
        self.assertTrue(res.get("ok"))
        self.assertEqual(mock_reset.call_count, 1)
        mock_tap.assert_called_once()
        self.assertEqual(mock_tap.call_args.kwargs.get("img_size"), (1179, 2556))


if __name__ == "__main__":
    unittest.main()
