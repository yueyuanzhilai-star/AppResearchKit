# -*- coding: utf-8 -*-
"""P14 回归测试：采集台半途录制「停止并丢弃」与就地删除流程功能。"""
from contextlib import redirect_stdout
import io
import json
import os
import shutil
import tempfile
import unittest

import research.capture as capture
import research.mcp_server as mcp_server
import research.store as store
import research.web2app as web2app

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestP14DiscardCapture(unittest.TestCase):
    def setUp(self):
        self._orig_data = store.DATA_DIR
        self._orig_apps = store.APPS_DIR
        self._tmp = tempfile.mkdtemp(prefix="appr_p14_")
        store.DATA_DIR = self._tmp
        store.APPS_DIR = os.path.join(self._tmp, "apps")
        os.makedirs(store.APPS_DIR, exist_ok=True)
        store.save_app({"bundleId": "com.test.p14", "name": "P14 Test App"})

    def tearDown(self):
        store.DATA_DIR = self._orig_data
        store.APPS_DIR = self._orig_apps
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_capturer_stop_discard_deletes_session_and_resets_state(self):
        cap = capture.Capturer()
        sess = store.create_session("com.test.p14", "半途录制测试", device="local-mac", device_kind="mac")
        sid = sess["id"]
        self.assertIsNotNone(store.get_session("com.test.p14", sid))

        cap.state.update({
            "running": True,
            "bundleId": "com.test.p14",
            "sessionId": sid,
            "frames": 3,
            "shots": 12,
        })
        cap._active_sid = sid

        res = cap.stop(discard=True)
        self.assertTrue(res["discarded"])
        self.assertEqual(res["deletedSessionId"], sid)
        self.assertFalse(res["running"])
        self.assertIsNone(res["sessionId"])
        self.assertIsNone(res["bundleId"])
        self.assertEqual(res["frames"], 0)
        self.assertIsNone(store.get_session("com.test.p14", sid))
        self.assertFalse(cap._discard.is_set())

    def test_capturer_stop_keep_preserves_session(self):
        cap = capture.Capturer()
        sess = store.create_session("com.test.p14", "保留录制测试", device="local-mac", device_kind="mac")
        sid = sess["id"]
        cap.state.update({
            "running": False,
            "bundleId": "com.test.p14",
            "sessionId": sid,
            "frames": 2,
        })
        res = cap.stop(discard=False)
        self.assertNotIn("discarded", res)
        self.assertIsNotNone(store.get_session("com.test.p14", sid))

    def test_web2app_stop_discard_deletes_session_and_resets_state(self):
        wcap = web2app.Web2AppCapturer()
        sess = store.create_session("com.test.p14", "Web2App 半途测试", device="chrome-mobile", device_kind="web2app")
        sid = sess["id"]
        wcap.state.update({
            "running": True,
            "bundleId": "com.test.p14",
            "sessionId": sid,
            "frames": 2,
        })
        wcap._active_sid = sid

        res = wcap.stop(discard=True)
        self.assertTrue(res["discarded"])
        self.assertEqual(res["deletedSessionId"], sid)
        self.assertFalse(res["running"])
        self.assertIsNone(res["sessionId"])
        self.assertIsNone(store.get_session("com.test.p14", sid))
        self.assertFalse(wcap._discard_event.is_set())

    def test_frontend_and_server_wiring(self):
        with open(os.path.join(REPO_ROOT, "research", "server.py"), "r", encoding="utf-8") as f:
            srv = f.read()
        self.assertIn('capturer.stop(discard=bool(b.get("discard", False)))', srv)
        self.assertIn('web2app.web_capturer.stop(discard=bool(b.get("discard", False)))', srv)

        with open(os.path.join(REPO_ROOT, "web", "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        for marker in (
            'id="discardBtn"',
            'id="w2aDiscardBtn"',
            'id="delLastCapBtn"',
            'id="delLastW2aBtn"',
            'id="capSessionsBox"',
            "function renderCapSessions(",
            "async function loadCapSessions(",
            "discard: true",
        ):
            self.assertIn(marker, js, "missing frontend marker: %s" % marker)

    def test_mcp_invariants_preserved(self):
        buf1 = io.StringIO()
        with redirect_stdout(buf1):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        init_res = json.loads(buf1.getvalue().strip())
        self.assertEqual(init_res["result"]["serverInfo"]["version"], "2.2.0")
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = json.loads(buf2.getvalue().strip())["result"]["tools"]
        self.assertEqual(len(tools), 29)
        self.assertEqual([t["name"] for t in tools if t["name"].startswith("delete_")], [])

    def test_reload_trigger_respects_active_capture(self):
        import research.server as server
        trig = server._reload_trigger_path()
        self.assertFalse(server._should_trigger_reload(trig, 0.0))
        with open(trig, "w", encoding="utf-8") as f:
            f.write("reload")
        orig_running = capture.capturer.state.get("running")
        try:
            capture.capturer.state["running"] = True
            self.assertFalse(server._should_trigger_reload(trig, 0.0))
            capture.capturer.state["running"] = False
            self.assertTrue(server._should_trigger_reload(trig, 0.0))
            mtime = os.path.getmtime(trig)
            self.assertFalse(server._should_trigger_reload(trig, mtime))
        finally:
            capture.capturer.state["running"] = orig_running


if __name__ == "__main__":
    unittest.main()
