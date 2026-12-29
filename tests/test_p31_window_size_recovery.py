"""P31 回归测试：
1. window_size 在缓存命中且比例一致时不触发不必要的 ensure_session；
2. window_size 在遇到过期 WDA 会话时通过 _call_with_session 自动重建并重新读取真实逻辑尺寸。
"""
import unittest
from unittest.mock import patch

from research import wda_driver


class TestP31WindowSizeRecovery(unittest.TestCase):
    def setUp(self):
        with wda_driver._lock:
            wda_driver._cached_win_size = None
            wda_driver._cached_screen_scale = None

    def test_01_cache_hit_skips_ensure_session(self):
        with wda_driver._lock:
            wda_driver._cached_win_size = (393, 852)
        with patch.object(wda_driver, "ensure_session") as mock_ensure:
            sz = wda_driver.window_size(img_size=(1179, 2556))
        self.assertEqual(sz, (393, 852))
        mock_ensure.assert_not_called()

    def test_02_stale_session_recovers_and_reads_real_size(self):
        def fake_http(method, path, payload=None, base_url=None, timeout=3.0):
            if path == "/session/s-old/window/size":
                raise RuntimeError("invalid session id")
            if path == "/session/s-new/window/size":
                return {"value": {"width": 669, "height": 951}}
            raise AssertionError("unexpected call: %s %s" % (method, path))

        with patch.object(wda_driver, "ensure_session", side_effect=["s-old", "s-new"]), \
             patch.object(wda_driver, "reset_session", return_value="s-new") as mock_reset, \
             patch.object(wda_driver, "_http_json", side_effect=fake_http):
            sz = wda_driver.window_size(refresh=True, img_size=(2006, 2852))

        self.assertEqual(sz, (669, 951))
        self.assertEqual(mock_reset.call_count, 1)


if __name__ == "__main__":
    unittest.main()
