# -*- coding: utf-8 -*-
"""P20 回归测试：WDA 会话过期自愈重试、底部 Tab 栏误判防护、引导轮播左滑兜底与实时遥测字段。"""
import unittest
import urllib.error
from unittest import mock

from PIL import Image, ImageDraw

from research import capture, explorer, mcp_server, wda_driver


class TestP20ResilienceAndUpgrades(unittest.TestCase):
    def test_01_wda_tap_and_swipe_recover_from_stale_session_404(self):
        """当旧 WDA sessionId 返回 HTTP 404 (invalid session id) 时，驱动必须自动重建新会话并重试成功。"""
        calls = []
        created = {"n": 0}

        def fake_http(method, path, payload=None, base_url=None, timeout=5.0):
            calls.append((method, path))
            if path == "/status":
                return {"sessionId": "sid-old"}
            if path == "/session":
                created["n"] += 1
                return {"sessionId": "sid-new-%d" % created["n"]}
            if path.endswith("/appium/settings"):
                return {"value": payload}
            if path.endswith("/window/size"):
                return {"value": {"width": 1003, "height": 1426}}
            if "sid-old/actions" in path:
                raise urllib.error.HTTPError(
                    url=wda_driver.build_wda_url() + path,
                    code=404,
                    msg="invalid session id",
                    hdrs=None,
                    fp=None,
                )
            if "sid-new-" in path and path.endswith("/actions"):
                return {"value": None}
            return {"value": None}

        wda_driver.reset_session()
        with mock.patch.object(wda_driver, "_http_json", side_effect=fake_http):
            r_tap = wda_driver.wda_tap(0.5, 0.9, img_size=(2006, 2852))
            self.assertTrue(r_tap["ok"])
            self.assertEqual(created["n"], 1)

            # 再次模拟旧会话过期，验证 wda_swipe 也具备自愈重试
            wda_driver._cached_session_id = "sid-old"
            r_sw = wda_driver.wda_swipe(0.82, 0.55, 0.18, 0.55, img_size=(2006, 2852))
            self.assertTrue(r_sw["ok"])
            self.assertEqual(created["n"], 2)

    def test_02_bottom_cta_pill_rejects_multi_tab_bar(self):
        """若底部亮条区域存在 2 个及以上 OCR 标签（Tab 栏），不得误判为单个居中胶囊主按钮。"""
        img = Image.new("RGB", (600, 852), (10, 12, 16))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([90, 742, 510, 796], radius=24, fill=(250, 250, 250))

        self.assertIsNotNone(explorer.detect_bottom_cta_pill(img))
        tab_ocr = [
            {"t": "首页", "x": 0.25, "y": 0.90, "w": 0.12, "h": 0.03},
            {"t": "设置", "x": 0.75, "y": 0.90, "w": 0.12, "h": 0.03},
        ]
        self.assertIsNone(explorer.detect_bottom_cta_pill(img, ocr_boxes=tab_ocr))

    def test_03_onboarding_carousel_swipe_fallback(self):
        """无前进按钮也无底部胶囊按钮的引导轮播页，在真机模式下自动左滑翻页一次。"""
        dark_img = Image.new("RGB", (600, 852), (12, 16, 20))
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        dec = exp.decide_next_action(
            img=dark_img,
            ocr_text="年度回顾",
            ocr_boxes=[{"t": "年度回顾", "x": 0.50, "y": 0.40, "w": 0.25, "h": 0.04}],
            ui_tree={"elements": []},
            tags=["onboarding"],
            page_key="onboard|carousel1",
        )
        self.assertEqual(dec["action"], "scroll")
        self.assertGreater(dec["fromX"], dec["toX"])
        self.assertIn("左滑", dec["label"])

    def test_04_expanded_forward_cta_words(self):
        exp = explorer.AutoExplorer(allow_permissions=True)
        for phrase in ("开始体验", "立即使用", "Let's Start"):
            dec = exp.decide_next_action(
                ocr_text=phrase,
                ocr_boxes=[{"t": phrase, "x": 0.5, "y": 0.88, "w": 0.3, "h": 0.05}],
                ui_tree={"elements": []},
                tags=["onboarding"],
                page_key="onboard|" + phrase,
            )
            self.assertEqual(dec["action"], "click")
            self.assertEqual(dec["label"], phrase)

    def test_05_capturer_state_exposes_live_telemetry_and_mcp_invariants(self):
        from contextlib import redirect_stdout
        import io, json
        st = capture.Capturer._idle_state()
        self.assertIn("sameFrameActions", st)
        self.assertIn("autoActions", st)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(json.loads(buf.getvalue().strip())["result"]["serverInfo"]["version"], "2.2.0")
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = json.loads(buf2.getvalue().strip())["result"]["tools"]
        self.assertEqual(len(tools), 29)
        self.assertFalse(any(t.get("name", "").startswith("delete_") for t in tools))


if __name__ == "__main__":
    unittest.main()
