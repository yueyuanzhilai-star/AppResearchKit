# -*- coding: utf-8 -*-
"""P16 回归测试：真机 WDA 全自动驱动（XML 解析、HTTP 截屏/点击/关闭弹窗、前后端接线与 MCP 不变量）。"""
import base64
from contextlib import redirect_stdout
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import research.capture as capture
import research.mcp_server as mcp_server
import research.store as store
import research.wda_driver as wda_driver

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<XCUIElementTypeApplication type="XCUIElementTypeApplication" name="Demo" width="393" height="852">
  <XCUIElementTypeButton type="XCUIElementTypeButton" label="Continue" enabled="true" visible="true" x="20" y="740" width="353" height="56"/>
  <XCUIElementTypeButton type="XCUIElementTypeButton" label="HiddenBtn" enabled="true" visible="false" x="10" y="10" width="40" height="40"/>
  <XCUIElementTypeStaticText type="XCUIElementTypeStaticText" label="Start 3-Day Free Trial" enabled="true" visible="true" x="40" y="200" width="313" height="30"/>
</XCUIElementTypeApplication>
"""

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


class TestP16WDADriver(unittest.TestCase):
    def setUp(self):
        wda_driver._cached_session_id = None
        wda_driver._cached_win_size = None
        self._tmp = tempfile.mkdtemp(prefix="appr_p16_")

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)
        wda_driver._cached_session_id = None
        wda_driver._cached_win_size = None

    def test_parse_wda_source_xml_normalizes_and_filters_hidden(self):
        items = wda_driver.parse_wda_source_xml(SAMPLE_XML)
        titles = [x["title"] for x in items]
        self.assertIn("Continue", titles)
        self.assertIn("Start 3-Day Free Trial", titles)
        self.assertNotIn("HiddenBtn", titles)
        cont = [x for x in items if x["title"] == "Continue"][0]
        self.assertEqual(cont["role"], "AXButton")
        self.assertAlmostEqual(cont["relX"], 0.5, places=2)
        self.assertAlmostEqual(cont["relY"], 768.0 / 852.0, places=2)

    def test_wda_status_screenshot_tree_tap_and_dismiss(self):
        recorded = []

        def fake_http(method, path, payload=None, base_url=None, timeout=5.0):
            recorded.append((method, path, payload))
            if path == "/status":
                return {"sessionId": "sid-mock-1", "value": {"os": {"name": "iOS", "version": "18.2"}}}
            if path == "/screenshot":
                return {"value": base64.b64encode(TINY_PNG).decode("ascii")}
            if path.startswith("/source"):
                return {"value": SAMPLE_XML}
            if path.endswith("/window/size"):
                return {"value": {"width": 393, "height": 852}}
            if path == "/session":
                return {"sessionId": "sid-mock-1", "value": {"sessionId": "sid-mock-1"}}
            return {"value": None}

        with mock.patch.object(wda_driver, "_http_json", side_effect=fake_http):
            st = wda_driver.wda_status()
            self.assertTrue(st["connected"])
            self.assertEqual(st["sessionId"], "sid-mock-1")

            png_dest = os.path.join(self._tmp, "shot.png")
            wda_driver.wda_screenshot(png_dest)
            self.assertTrue(os.path.isfile(png_dest))
            with open(png_dest, "rb") as f:
                self.assertEqual(f.read(), TINY_PNG)

            tree = wda_driver.wda_ui_tree()
            self.assertIsInstance(tree, dict)
            self.assertEqual(len(tree["elements"]), 2)

            res = wda_driver.wda_tap(0.5, 0.8)
            self.assertTrue(res["ok"])
            self.assertEqual(res["x"], 196)
            self.assertEqual(res["y"], 682)

            dres = wda_driver.wda_dismiss_alert()
            self.assertTrue(dres["ok"])

        paths = [p for _, p, _ in recorded]
        self.assertIn("/session/sid-mock-1/actions", paths)
        self.assertIn("/session/sid-mock-1/alert/dismiss", paths)

    def test_capturer_rejects_physical_auto_explore_when_wda_offline(self):
        orig_data = store.DATA_DIR
        orig_apps = store.APPS_DIR
        try:
            store.DATA_DIR = self._tmp
            store.APPS_DIR = os.path.join(self._tmp, "apps")
            os.makedirs(store.APPS_DIR, exist_ok=True)
            store.save_app({"bundleId": "com.test.wda", "name": "WDA Test"})
            cap = capture.Capturer()
            with mock.patch.object(wda_driver, "wda_status", return_value={"connected": False, "url": "127.0.0.1:8100"}):
                with self.assertRaises(RuntimeError) as ctx:
                    cap.start("com.test.wda", "00000000-0000000000000000", device_kind="physical", auto_explore=True)
                self.assertIn("WebDriverAgent", str(ctx.exception))
        finally:
            store.DATA_DIR = orig_data
            store.APPS_DIR = orig_apps

    def test_frontend_server_wiring_and_mcp_invariants(self):
        with open(os.path.join(REPO_ROOT, "research", "server.py"), "r", encoding="utf-8") as f:
            srv = f.read()
        self.assertIn('["device", "wda-status"]', srv)
        self.assertIn('["device", "wda-forward"]', srv)

        with open(os.path.join(REPO_ROOT, "web", "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        for marker in ("wdaStatusBar", "refreshWdaBar", "wdaForwardBtn", "device/wda-status", "device/wda-forward"):
            self.assertIn(marker, js)

        buf1 = io.StringIO()
        with redirect_stdout(buf1):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(json.loads(buf1.getvalue().strip())["result"]["serverInfo"]["version"], "2.2.0")
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = json.loads(buf2.getvalue().strip())["result"]["tools"]
        self.assertEqual(len(tools), 29)
        self.assertEqual([t["name"] for t in tools if t["name"].startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
