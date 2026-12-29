"""P30 回归测试：
验证 wda_driver.py 中 wda_get_alert、wda_active_app 与 wda_launch_app 回退路径
在遇到过期 WDA Session 时均通过 _call_with_session 自动重建会话并重试，
避免系统弹窗漏检、前台 App 探测失效或冷启动失败。
"""
import unittest
from unittest.mock import patch

from research import wda_driver


class TestP30WdaSessionRecovery(unittest.TestCase):
    def test_01_get_alert_recovers_stale_session(self):
        calls = []

        def fake_http(method, path, payload=None, base_url=None, timeout=1.5):
            calls.append((method, path))
            if path == "/session/s-old/alert/text":
                raise RuntimeError("session does not exist")
            if path == "/session/s-new/alert/text":
                return {"value": "Allow Notifications?"}
            if path == "/session/s-new/wda/alert/buttons":
                return {"value": ["Don't Allow", "Allow"]}
            raise AssertionError("unexpected call: %s %s" % (method, path))

        with patch.object(wda_driver, "ensure_session", side_effect=["s-old", "s-new"]), \
             patch.object(wda_driver, "reset_session", return_value="s-new") as mock_reset, \
             patch.object(wda_driver, "_http_json", side_effect=fake_http):
            alert = wda_driver.wda_get_alert()

        self.assertIsNotNone(alert)
        self.assertEqual(alert["bundleId"], "com.apple.springboard")
        self.assertEqual(len(alert["buttons"]), 2)
        self.assertEqual(mock_reset.call_count, 1)

    def test_02_get_alert_returns_none_on_no_alert_without_reset(self):
        with patch.object(wda_driver, "ensure_session", return_value="s-ok"), \
             patch.object(wda_driver, "reset_session") as mock_reset, \
             patch.object(wda_driver, "_http_json", side_effect=RuntimeError("no such alert")):
            alert = wda_driver.wda_get_alert()

        self.assertIsNone(alert)
        mock_reset.assert_not_called()

    def test_03_active_app_fallback_recovers_stale_session(self):
        def fake_http(method, path, payload=None, base_url=None, timeout=1.5):
            if path == "/wda/activeAppInfo":
                raise RuntimeError("endpoint requires session")
            if path == "/session/s-old/wda/activeAppInfo":
                raise RuntimeError("invalid session id")
            if path == "/session/s-new/wda/activeAppInfo":
                return {"value": {"bundleId": "com.example.demoapp", "name": "DemoApp"}}
            raise AssertionError("unexpected call: %s %s" % (method, path))

        with patch.object(wda_driver, "ensure_session", side_effect=["s-old", "s-new"]), \
             patch.object(wda_driver, "reset_session", return_value="s-new") as mock_reset, \
             patch.object(wda_driver, "_http_json", side_effect=fake_http):
            info = wda_driver.wda_active_app()

        self.assertEqual(info, {"bundleId": "com.example.demoapp", "name": "DemoApp"})
        self.assertEqual(mock_reset.call_count, 1)

    def test_04_launch_app_fallback_recovers_stale_session(self):
        def fake_http(method, path, payload=None, base_url=None, timeout=10.0):
            if path == "/session":
                raise RuntimeError("create session with bundleId failed")
            if path == "/session/s-old/wda/apps/launch":
                raise RuntimeError("session does not exist")
            if path == "/session/s-new/wda/apps/launch":
                return {"value": {}}
            raise AssertionError("unexpected call: %s %s" % (method, path))

        with patch.object(wda_driver, "ensure_session", side_effect=["s-old", "s-new"]), \
             patch.object(wda_driver, "reset_session", return_value="s-new") as mock_reset, \
             patch.object(wda_driver, "_apply_fast_wda_settings") as mock_fast, \
             patch.object(wda_driver, "_http_json", side_effect=fake_http):
            res = wda_driver.wda_launch_app("com.example.demoapp")

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("sessionId"), "s-new")
        self.assertEqual(mock_reset.call_count, 1)
        mock_fast.assert_called_once()


if __name__ == "__main__":
    unittest.main()
