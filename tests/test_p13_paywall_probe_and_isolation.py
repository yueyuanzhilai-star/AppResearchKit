"""P13 自动化测试套件：付费墙订阅弹出探测与安全取消、窗口竖屏规范化与后台非干扰能力。

严格离线隔离，不触发真实点击、不修改 data/ 资料库。
"""
import json
import os
import subprocess
import unittest

from research import device, explorer


class TestP13PaywallProbeAndIsolation(unittest.TestCase):
    def test_01_paywall_probe_then_cancel_storekit_then_close_paywall(self):
        exp = explorer.AutoExplorer(allow_permissions=True, probe_subscription=True)
        paywall_boxes = [
            {"t": "×", "x": 0.91, "y": 0.09, "w": 0.06, "h": 0.04},
            {"t": "Unlock Pro", "x": 0.5, "y": 0.25, "w": 0.5, "h": 0.05},
            {"t": "$39.99/year", "x": 0.5, "y": 0.58, "w": 0.4, "h": 0.04},
            {"t": "Restore Purchases", "x": 0.5, "y": 0.93, "w": 0.4, "h": 0.03},
            {"t": "Start Free Trial", "x": 0.5, "y": 0.82, "w": 0.72, "h": 0.06},
        ]
        paywall_text = "Unlock Pro\n$39.99/year\nStart Free Trial\nRestore Purchases"

        # 1. 首次到达付费墙：探测点击一次主订阅 CTA（绝不点 Restore/Terms）
        d1 = exp.decide_next_action(
            img=None,
            ocr_text=paywall_text,
            ocr_boxes=paywall_boxes,
            ui_tree={},
            tags=["paywall"],
            page_key="paywall|unlockpro",
        )
        self.assertEqual(d1["action"], "click")
        self.assertTrue(d1.get("probePurchase"))
        self.assertIn("探测订阅弹出", d1["label"])
        self.assertAlmostEqual(d1["y"], 0.82, places=2)
        self.assertTrue(exp.awaiting_purchase_dismiss)

        # 2. StoreKit 系统支付弹窗弹出：严格点击「取消」，绝不点确认/Touch ID
        d2 = exp.decide_next_action(
            img=None,
            ocr_text="App内购买\nAnnual Pro $39.99\n使用 Touch ID 支付",
            ocr_boxes=[],
            ui_tree={
                "systemDialog": {
                    "bundleId": "com.apple.storekituiservice",
                    "buttons": [
                        {"label": "确认购买", "absX": 520, "absY": 540},
                        {"label": "取消", "absX": 380, "absY": 540},
                    ],
                }
            },
            tags=[],
            page_key="sys|storekit",
        )
        self.assertEqual(d2["action"], "click_abs")
        self.assertEqual(d2["absX"], 380.0)
        self.assertIn("关闭订阅支付弹窗", d2["label"])
        self.assertFalse(exp.awaiting_purchase_dismiss)

        # 3. 回到原付费墙：不再重复探测，直接点击 × 关闭进入免费功能页
        d3 = exp.decide_next_action(
            img=None,
            ocr_text=paywall_text,
            ocr_boxes=paywall_boxes,
            ui_tree={},
            tags=["paywall"],
            page_key="paywall|unlockpro",
        )
        self.assertEqual(d3["action"], "click")
        self.assertFalse(d3.get("probePurchase", False))
        self.assertAlmostEqual(d3["x"], 0.91, places=2)
        self.assertAlmostEqual(d3["y"], 0.09, places=2)

    def test_02_storekit_fallback_esc_and_hard_stop_guardrail(self):
        exp = explorer.AutoExplorer(allow_permissions=True, probe_subscription=True)
        exp.awaiting_purchase_dismiss = True
        storekit_ui = {
            "systemDialog": {
                "bundleId": "com.apple.amsuipaymentviewservice",
                "buttons": [{"label": "Confirm Subscription", "absX": 500, "absY": 500}],
            }
        }
        # 前两次尝试 Esc 关闭（绝不点击 Confirm Subscription）
        d1 = exp.decide_next_action(img=None, ocr_text="Confirm Subscription", ocr_boxes=[], ui_tree=storekit_ui, tags=[], page_key="sk1")
        self.assertEqual(d1["action"], "key")
        self.assertEqual(d1["keycode"], 53)
        d2 = exp.decide_next_action(img=None, ocr_text="Confirm Subscription", ocr_boxes=[], ui_tree=storekit_ui, tags=[], page_key="sk1")
        self.assertEqual(d2["action"], "key")
        self.assertEqual(d2["keycode"], 53)
        # 第三次仍未消退则强制熔断停止
        d3 = exp.decide_next_action(img=None, ocr_text="Confirm Subscription", ocr_boxes=[], ui_tree=storekit_ui, tags=[], page_key="sk1")
        self.assertEqual(d3["action"], "stop")
        self.assertEqual(d3["stopReason"], "purchase_popup_blocked")

    def test_03_probe_subscription_disabled_goes_straight_to_close(self):
        exp = explorer.AutoExplorer(allow_permissions=True, probe_subscription=False)
        d = exp.decide_next_action(
            img=None,
            ocr_text="Unlock Pro\n$39.99/year\nSubscribe",
            ocr_boxes=[
                {"t": "Close", "x": 0.90, "y": 0.10, "w": 0.10, "h": 0.04},
                {"t": "Subscribe", "x": 0.50, "y": 0.85, "w": 0.65, "h": 0.06},
            ],
            ui_tree={},
            tags=["paywall"],
            page_key="paywall|nopro",
        )
        self.assertEqual(d["action"], "click")
        self.assertEqual(d["label"], "Close")
        self.assertFalse(d.get("probePurchase", False))

    def test_04_media_helper_resize_window_command_safe_json(self):
        if not os.path.isfile(device.HELPER_BIN): self.skipTest("macOS bin/media_helper not built in clean checkout")
        proc = subprocess.run(
            [device.HELPER_BIN, "mac-resize-window", "com.nonexistent.fakeapp.p13", "393", "852"],
            capture_output=True, text=True, timeout=8,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout.strip() or "{}")
        self.assertIn("ok", data)
        self.assertIn("resized", data)
        self.assertFalse(data["resized"])

        py_res = device.mac_resize_window("com.nonexistent.fakeapp.p13", 393, 852)
        self.assertIsInstance(py_res, dict)
        self.assertFalse(py_res.get("resized"))


if __name__ == "__main__":
    unittest.main()
