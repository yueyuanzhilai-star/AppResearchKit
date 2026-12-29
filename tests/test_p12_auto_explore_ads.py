"""P12 回归测试：内置广告自动识别与点叉跳过、全自动巡航默认开启与完整无人工干预链路。"""
import inspect
import unittest
from PIL import Image, ImageDraw

from research import capture, explorer, mcp_server


def _make_ad_image_with_top_right_x():
    img = Image.new("RGB", (360, 780), (24, 24, 30))
    draw = ImageDraw.Draw(img)
    # 在右上角 (x ~ 0.90, y ~ 0.09) 绘制一个明显的白色圆形 + 叉号图标
    cx, cy, r = 324, 70, 14
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(245, 245, 245), width=2)
    draw.line((cx - 6, cy - 6, cx + 6, cy + 6), fill=(255, 255, 255), width=2)
    draw.line((cx + 6, cy - 6, cx - 6, cy + 6), fill=(255, 255, 255), width=2)
    return img


class TestP12AutoExploreAds(unittest.TestCase):
    def test_01_ad_countdown_waits_and_never_clicks_download_cta(self):
        exp = explorer.AutoExplorer(allow_permissions=True)
        # 广告倒计时期间，页面只有「广告」「3秒后可关闭」与危险按钮「立即下载」
        boxes = [
            {"text": "广告", "x": 0.12, "y": 0.10, "w": 0.08, "h": 0.03},
            {"text": "3秒后可关闭", "x": 0.84, "y": 0.10, "w": 0.18, "h": 0.03},
            {"text": "立即下载", "x": 0.50, "y": 0.86, "w": 0.60, "h": 0.07},
        ]
        dec1 = exp.decide_next_action(
            img=Image.new("RGB", (360, 780), (20, 20, 20)),
            ocr_text="广告 3秒后可关闭 立即下载",
            ocr_boxes=boxes,
            ui_tree={},
            tags=[],
            page_key="ad_countdown",
        )
        self.assertEqual(dec1["action"], "wait")
        self.assertTrue(dec1.get("waitFast"))

        # 倒计时结束出现「跳过广告」后，立刻点跳过，不点「立即下载」
        boxes_done = [
            {"text": "广告", "x": 0.12, "y": 0.10, "w": 0.08, "h": 0.03},
            {"text": "跳过广告", "x": 0.88, "y": 0.10, "w": 0.14, "h": 0.04},
            {"text": "立即下载", "x": 0.50, "y": 0.86, "w": 0.60, "h": 0.07},
        ]
        dec2 = exp.decide_next_action(
            img=Image.new("RGB", (360, 780), (20, 20, 20)),
            ocr_text="广告 跳过广告 立即下载",
            ocr_boxes=boxes_done,
            ui_tree={},
            tags=[],
            page_key="ad_skip_ready",
        )
        self.assertEqual(dec2["action"], "click")
        self.assertGreater(dec2["x"], 0.80)
        self.assertLess(dec2["y"], 0.20)
        self.assertEqual(exp.ad_dismissed, 1)

    def test_02_ad_visual_top_right_x_detected_without_ocr_text(self):
        exp = explorer.AutoExplorer(allow_permissions=True)
        img = _make_ad_image_with_top_right_x()
        boxes = [
            {"text": "Sponsored", "x": 0.14, "y": 0.10, "w": 0.18, "h": 0.03},
            {"text": "Install Now", "x": 0.50, "y": 0.88, "w": 0.55, "h": 0.07},
        ]
        dec = exp.decide_next_action(
            img=img,
            ocr_text="Sponsored Install Now",
            ocr_boxes=boxes,
            ui_tree={},
            tags=[],
            page_key="ad_visual_x",
        )
        self.assertEqual(dec["action"], "click")
        self.assertGreater(dec["x"], 0.80)
        self.assertLess(dec["y"], 0.18)
        self.assertIn("广告", dec["label"])

    def test_03_full_hands_free_sequence_ad_perm_onboard_paywall_home(self):
        exp = explorer.AutoExplorer(allow_permissions=True)
        blank = Image.new("RGB", (360, 780), (255, 255, 255))

        # 1) 开屏广告
        d1 = exp.decide_next_action(
            img=blank,
            ocr_text="AdChoices Skip Ad Download",
            ocr_boxes=[
                {"text": "AdChoices", "x": 0.12, "y": 0.10, "w": 0.15, "h": 0.03},
                {"text": "Skip Ad", "x": 0.88, "y": 0.10, "w": 0.14, "h": 0.04},
                {"text": "Download", "x": 0.50, "y": 0.85, "w": 0.50, "h": 0.07},
            ],
            tags=[],
            page_key="s1_ad",
        )
        self.assertEqual(d1["action"], "click")
        self.assertGreater(d1["x"], 0.80)

        # 2) 权限弹窗
        d2 = exp.decide_next_action(
            img=blank,
            ocr_text="App 想要给您发送通知 允许 不允许",
            ocr_boxes=[
                {"text": "不允许", "x": 0.30, "y": 0.62, "w": 0.20, "h": 0.05},
                {"text": "允许", "x": 0.70, "y": 0.62, "w": 0.20, "h": 0.05},
            ],
            tags=["permission"],
            page_key="s2_perm",
        )
        self.assertEqual(d2["action"], "click")
        self.assertGreater(d2["x"], 0.55)

        # 3) 引导页继续
        d3 = exp.decide_next_action(
            img=blank,
            ocr_text="Welcome to App Continue",
            ocr_boxes=[{"text": "Continue", "x": 0.50, "y": 0.85, "w": 0.60, "h": 0.07}],
            tags=["onboarding"],
            page_key="s3_ob",
        )
        self.assertEqual(d3["action"], "click")
        self.assertEqual(d3["label"], "Continue")

        # 4a) 首堵付费墙：首次自动探测点击 Subscribe 触发系统支付弹窗记录
        pw_boxes = [
            {"text": "×", "x": 0.09, "y": 0.09, "w": 0.05, "h": 0.04},
            {"text": "Subscribe", "x": 0.50, "y": 0.85, "w": 0.60, "h": 0.07},
        ]
        d4a = exp.decide_next_action(
            img=blank,
            ocr_text="Unlock Pro $9.99/week Subscribe ×",
            ocr_boxes=pw_boxes,
            tags=["paywall"],
            page_key="s4_pw",
        )
        self.assertEqual(d4a["action"], "click")
        self.assertTrue(d4a.get("probePurchase"))

        # 4b) 系统支付弹窗出现后立即点击取消，绝不确认付款
        d4b = exp.decide_next_action(
            img=blank,
            ocr_text="App内购买 $9.99/week Touch ID",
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
            page_key="s4_storekit",
        )
        self.assertEqual(d4b["action"], "click_abs")
        self.assertEqual(d4b["absX"], 380.0)

        # 4c) 取消支付回到原付费墙后，自动点叉关闭进入免费功能页
        d4 = exp.decide_next_action(
            img=blank,
            ocr_text="Unlock Pro $9.99/week Subscribe ×",
            ocr_boxes=pw_boxes,
            tags=["paywall"],
            page_key="s4_pw",
        )
        self.assertEqual(d4["action"], "click")
        self.assertLess(d4["y"], 0.20)

        # 5) 关墙进入首页自动遍历 Tab
        d5 = exp.decide_next_action(
            img=blank,
            ocr_text="首页 发现 设置",
            ocr_boxes=[
                {"text": "首页", "x": 0.20, "y": 0.92, "w": 0.14, "h": 0.04},
                {"text": "发现", "x": 0.50, "y": 0.92, "w": 0.14, "h": 0.04},
                {"text": "设置", "x": 0.80, "y": 0.92, "w": 0.14, "h": 0.04},
            ],
            tags=["home"],
            page_key="s5_home",
        )
        self.assertEqual(d5["action"], "click")
        self.assertGreaterEqual(d5["y"], 0.84)

    def test_04_defaults_and_mcp_invariants(self):
        import io
        import json
        from contextlib import redirect_stdout

        sig = inspect.signature(capture.Capturer.start)
        self.assertTrue(sig.parameters["auto_explore"].default)
        self.assertEqual(sig.parameters["max_steps"].default, 20)

        buf1 = io.StringIO()
        with redirect_stdout(buf1):
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        init_res = json.loads(buf1.getvalue().strip())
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
