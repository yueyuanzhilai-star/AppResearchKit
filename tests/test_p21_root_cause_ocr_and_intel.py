# -*- coding: utf-8 -*-
"""P21 治本升级测试：双通道 ROI OCR、年份/碎片噪声过滤、付费墙多档位比价切换与 MCP 不变量。"""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from research import explorer, mcp_server


class TestP21RootCauseAndIntel(unittest.TestCase):
    def test_01_noise_and_fragment_filtering(self):
        # 年份、纯数字、纯标点、缩略图角标碎片都必须被过滤
        for bad in (
            {"source": "ocr", "label": "2025", "x": 0.3, "y": 0.4, "w": 0.12, "h": 0.04},
            {"source": "ocr", "label": "2014", "x": 0.5, "y": 0.4, "w": 0.12, "h": 0.04},
            {"source": "ocr", "label": "42", "x": 0.5, "y": 0.4, "w": 0.08, "h": 0.03},
            {"source": "ocr", "label": "•••", "x": 0.5, "y": 0.4, "w": 0.08, "h": 0.03},
            {"source": "ocr", "label": "a•b", "x": 0.5, "y": 0.4, "w": 0.08, "h": 0.03},
            {"source": "ocr", "label": "小字", "x": 0.5, "y": 0.4, "w": 0.04, "h": 0.02},
        ):
            self.assertFalse(explorer._is_feature_entry(bad), f"应当过滤噪声: {bad}")

        # 真实功能按钮/入口应保留
        for good in (
            {"source": "ocr", "label": "相册导入", "x": 0.5, "y": 0.4, "w": 0.20, "h": 0.05},
            {"source": "ax", "role": "AXButton", "label": "新建相册", "x": 0.5, "y": 0.4, "w": 0.30, "h": 0.06},
            {"source": "ax", "role": "AXButton", "label": "2025", "x": 0.5, "y": 0.4, "w": 0.20, "h": 0.05},
        ):
            if good["label"] == "2025":
                self.assertFalse(explorer._is_feature_entry(good))
            else:
                self.assertTrue(explorer._is_feature_entry(good), f"应当保留功能入口: {good}")

    def test_02_paywall_multi_plan_tier_cycling_before_close(self):
        exp = explorer.AutoExplorer(allow_permissions=True, probe_subscription=False, allow_scroll=False)
        boxes = [
            {"text": "关闭", "x": 0.90, "y": 0.10, "w": 0.08, "h": 0.04},
            {"text": "年度会员 $29.99", "x": 0.50, "y": 0.52, "w": 0.60, "h": 0.08},
            {"text": "月度会员 $4.99", "x": 0.50, "y": 0.66, "w": 0.60, "h": 0.08},
            {"text": "立即开通", "x": 0.50, "y": 0.88, "w": 0.70, "h": 0.07},
        ]
        a1 = exp.decide_next_action(tags=["paywall"], ocr_text="Pro 会员", ocr_boxes=boxes, page_key="pw1")
        self.assertEqual(a1["action"], "click")
        self.assertIn("年度", a1["label"])
        self.assertNotIn("立即开通", a1["label"])

        a2 = exp.decide_next_action(tags=["paywall"], ocr_text="Pro 会员", ocr_boxes=boxes, page_key="pw1")
        self.assertEqual(a2["action"], "click")
        self.assertIn("月度", a2["label"])

        a3 = exp.decide_next_action(tags=["paywall"], ocr_text="Pro 会员", ocr_boxes=boxes, page_key="pw1")
        self.assertEqual(a3["action"], "click")
        self.assertIn("关闭", a3["label"])

    def test_03_media_helper_dual_pass_roi_ocr_present(self):
        swift_path = os.path.join(ROOT, "research", "media_helper.swift")
        bin_path = os.path.join(ROOT, "bin", "media_helper")
        with open(swift_path, "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn("func runOCRPass", src)
        self.assertIn("0.78, 0.98", src)
        self.assertIn("0.04, 0.16", src)
        self.assertIn("usesLanguageCorrection: false", src)
        if os.path.isfile(bin_path): self.assertTrue(os.access(bin_path, os.X_OK))

    def test_04_mcp_invariants_preserved(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        init_res = json.loads(buf.getvalue().strip())
        self.assertEqual(init_res["result"]["serverInfo"]["version"], "2.2.0")

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools_res = json.loads(buf2.getvalue().strip())
        tools = tools_res["result"]["tools"]
        self.assertEqual(len(tools), 29)
        self.assertFalse(any(t["name"].startswith("delete_") for t in tools))


if __name__ == "__main__":
    unittest.main()
