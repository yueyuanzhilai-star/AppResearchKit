# -*- coding: utf-8 -*-
"""P15 回归测试：macOS 原生桌面 App 布局适配、Swift 壳与 DMG 打包脚本校验。"""
from contextlib import redirect_stdout
import io
import json
import os
import unittest

import research.mcp_server as mcp_server

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestP15DesktopApp(unittest.TestCase):
    def test_desktop_layout_hooks_in_web_assets(self):
        with open(os.path.join(REPO_ROOT, "web", "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        for marker in (
            "function initDesktopLayout()",
            "AppResearchDesktop",
            'classList.add("desktop-app")',
            "window.__apprOpenCmdK = openCmdPalette",
        ):
            self.assertIn(marker, js, "missing desktop JS marker: %s" % marker)

        with open(os.path.join(REPO_ROOT, "web", "style.css"), "r", encoding="utf-8") as f:
            css = f.read()
        for marker in (
            ".desktop-app .topbar",
            ".desktop-app .sidebar-group-lbl",
            ".desktop-app main#view",
        ):
            self.assertIn(marker, css, "missing desktop CSS marker: %s" % marker)

    def test_swift_shell_and_dmg_script_exist(self):
        swift_path = os.path.join(REPO_ROOT, "desktop", "AppResearchDesktop.swift")
        script_path = os.path.join(REPO_ROOT, "scripts", "build_desktop_dmg.sh")
        self.assertTrue(os.path.isfile(swift_path))
        self.assertTrue(os.path.isfile(script_path))

        with open(swift_path, "r", encoding="utf-8") as f:
            swift = f.read()
        for marker in (
            "WKWebView",
            "AppResearchDesktop/1.0",
            "runJavaScriptConfirmPanelWithMessage",
            "runOpenPanelWith",
            "?desktop=1",
            "backendLogHandle",
            "DEVELOPER_DIR",
        ):
            self.assertIn(marker, swift, "missing Swift shell marker: %s" % marker)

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


if __name__ == "__main__":
    unittest.main()
