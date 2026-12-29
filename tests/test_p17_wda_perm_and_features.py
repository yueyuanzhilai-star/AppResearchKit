# -*- coding: utf-8 -*-
"""P17 回归测试：真机 WDA 权限自动允许（DemoApp 真实照片权限复现 + SpringBoard 原生确认）与未订阅态全功能深度巡航。"""
import unittest
from unittest import mock

from research import explorer, wda_driver


class TestP17WDAPermAndFeatures(unittest.TestCase):
    def test_01_demoapp_real_photo_permission_sheet_auto_allows_full_access(self):
        """复现 DemoApp 实机第 1 帧：wda_ui_tree() + 照片权限弹窗自动点「允许完全访问」而非报错退出。"""
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        ocr_text = (
            "2025\n2026\n允许“DemoApp”访问照片图库？\n"
            "DemoApp 会将你照片整理成年度翻页书，也会帮你清理不需要的照片，删除前都会先经你确认。"
            "需要完全访问权限。你的照片不会离开此设备。\n选择照片\n允许完全访问\n不允许\n开始吧"
        )
        ocr_boxes = [
            {"t": "允许“DemoApp”访问照片图库？", "x": 0.479, "y": 0.268, "w": 0.347, "h": 0.022},
            {"t": "选择照片", "x": 0.5, "y": 0.666, "w": 0.1, "h": 0.023},
            {"t": "允许完全访问", "x": 0.5, "y": 0.725, "w": 0.153, "h": 0.019},
            {"t": "不允许", "x": 0.5, "y": 0.783, "w": 0.083, "h": 0.02},
            {"t": "开始吧", "x": 0.499, "y": 0.898, "w": 0.081, "h": 0.019},
        ]

        # 情况 A：iOS 18 远程隐私面板（/alert/text 为空，通过 WDA elements + OCR 兜底点击「允许完全访问」）
        ui_tree_remote = {"elements": [], "systemDialog": None}
        dec_a = exp.decide_next_action(
            ocr_text=ocr_text, ocr_boxes=ocr_boxes, ui_tree=ui_tree_remote,
            tags=["permission"], page_key="perm|demoapp",
        )
        self.assertEqual(dec_a["action"], "click")
        self.assertEqual(dec_a["label"], "允许完全访问")
        self.assertAlmostEqual(dec_a["x"], 0.5, places=2)
        self.assertAlmostEqual(dec_a["y"], 0.725, places=2)

        # 情况 B：即便传入旧版 list 型 ui_tree 也绝不抛 AttributeError
        exp_legacy = explorer.AutoExplorer(allow_permissions=True)
        dec_legacy = exp_legacy.decide_next_action(
            ocr_text=ocr_text, ocr_boxes=ocr_boxes, ui_tree=[{"role": "AXButton", "title": "允许完全访问", "relX": 0.5, "relY": 0.725}],
            tags=["permission"], page_key="perm|legacy",
        )
        self.assertEqual(dec_legacy["action"], "click")
        self.assertEqual(dec_legacy["label"], "允许完全访问")

        # 情况 C：SpringBoard 原生系统 Alert（通过 WDA /alert/accept 原生点允许）
        exp_sb = explorer.AutoExplorer(allow_permissions=True)
        ui_tree_sb = {
            "elements": [],
            "systemDialog": {
                "bundleId": "com.apple.springboard",
                "text": "允许“DemoApp”访问照片图库？",
                "buttons": [
                    {"label": "选择照片", "wdaAlertButton": "选择照片"},
                    {"label": "允许完全访问", "wdaAlertButton": "允许完全访问"},
                    {"label": "不允许", "wdaAlertButton": "不允许"},
                ],
            },
        }
        dec_sb = exp_sb.decide_next_action(
            ocr_text=ocr_text, ocr_boxes=ocr_boxes, ui_tree=ui_tree_sb,
            tags=["permission"], page_key="perm|sb",
        )
        self.assertEqual(dec_sb["action"], "wda_alert_accept")
        self.assertEqual(dec_sb["button"], "允许完全访问")

    def test_02_storekit_faceid_double_click_sheet_safely_dismissed(self):
        """真机 Face ID / 双击侧边键订阅确认框严格取消，绝不误点确认。"""
        exp = explorer.AutoExplorer(allow_permissions=True, probe_subscription=True)
        exp.awaiting_purchase_dismiss = True
        ui_tree = {
            "elements": [],
            "systemDialog": {
                "bundleId": "com.apple.storekituiservice",
                "text": "App Store 按两下侧边按钮订阅 $29.99/年",
                "buttons": [
                    {"label": "订阅", "wdaAlertButton": "订阅"},
                    {"label": "取消", "wdaAlertButton": "取消"},
                ],
            },
        }
        dec = exp.decide_next_action(
            ocr_text="按两下侧边按钮 每个续期日期前至少一天取消",
            ocr_boxes=[],
            ui_tree=ui_tree,
            tags=[],
            page_key="sys|faceid_pay",
        )
        self.assertEqual(dec["action"], "wda_alert_dismiss")
        self.assertEqual(dec["button"], "取消")
        self.assertFalse(exp.awaiting_purchase_dismiss)

    def test_03_non_trial_app_explores_in_page_features_then_tabs_without_ping_pong_and_scrolls(self):
        """未订阅态进入主界面后：先体验当前页功能卡片 -> 切到下一个 Tab（不回跳旧 Tab）-> 体验新 Tab 功能 -> 上滑浏览更多功能。"""
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        tab1_boxes = [
            {"t": "2026 年度翻页书", "x": 0.32, "y": 0.34, "w": 0.36, "h": 0.06},
            {"t": "智能清理照片", "x": 0.68, "y": 0.52, "w": 0.36, "h": 0.06},
            {"t": "翻页书", "x": 0.20, "y": 0.92, "w": 0.15, "h": 0.04},
            {"t": "清理", "x": 0.50, "y": 0.92, "w": 0.15, "h": 0.04},
            {"t": "设置", "x": 0.80, "y": 0.92, "w": 0.15, "h": 0.04},
        ]

        # 第 1 步：在首页先点核心功能卡片「2026 年度翻页书」
        a1 = exp.decide_next_action(ocr_text="2026 年度翻页书 智能清理照片 翻页书 清理 设置", ocr_boxes=tab1_boxes, tags=["home"], page_key="tab1")
        self.assertEqual(a1["action"], "click")
        self.assertEqual(a1["label"], "2026 年度翻页书")

        # 第 2 步：继续体验首页第 2 个功能「智能清理照片」
        a2 = exp.decide_next_action(ocr_text="2026 年度翻页书 智能清理照片 翻页书 清理 设置", ocr_boxes=tab1_boxes, tags=["home"], page_key="tab1")
        self.assertEqual(a2["action"], "click")
        self.assertEqual(a2["label"], "智能清理照片")

        # 第 3 步：首页已体验 2 个功能，自动切往第 2 个底部 Tab「清理」（自动跳过已所在的第 1 个 Tab「翻页书」）
        a3 = exp.decide_next_action(ocr_text="2026 年度翻页书 智能清理照片 翻页书 清理 设置", ocr_boxes=tab1_boxes, tags=["home"], page_key="tab1")
        self.assertEqual(a3["action"], "click")
        self.assertEqual(a3["label"], "清理")

        # 第 4 步：进入 Tab 2（全新 page_key="tab2"），先体验 Tab 2 内部功能「相似照片清理」，绝不会回点 Tab 1「翻页书」！
        tab2_boxes = [
            {"t": "相似照片清理", "x": 0.50, "y": 0.40, "w": 0.42, "h": 0.06},
            {"t": "翻页书", "x": 0.20, "y": 0.92, "w": 0.15, "h": 0.04},
            {"t": "清理", "x": 0.50, "y": 0.92, "w": 0.15, "h": 0.04},
            {"t": "设置", "x": 0.80, "y": 0.92, "w": 0.15, "h": 0.04},
        ]
        a4 = exp.decide_next_action(ocr_text="相似照片清理 翻页书 清理 设置", ocr_boxes=tab2_boxes, tags=["feature"], page_key="tab2")
        self.assertEqual(a4["action"], "click")
        self.assertEqual(a4["label"], "相似照片清理")

        # 第 5 步：Tab 2 功能体验完，切往第 3 个未访问 Tab「设置」（不回跳 Tab 1 / Tab 2）
        a5 = exp.decide_next_action(ocr_text="相似照片清理 翻页书 清理 设置", ocr_boxes=tab2_boxes, tags=["feature"], page_key="tab2")
        self.assertEqual(a5["action"], "click")
        self.assertEqual(a5["label"], "设置")

        # 第 6 步：所有 Tab 都已访问且当前屏无新按钮时，真机自动上滑探索下方折叠模块
        a6 = exp.decide_next_action(ocr_text="翻页书 清理 设置", ocr_boxes=tab2_boxes[1:], tags=["settings"], page_key="tab3")
        self.assertEqual(a6["action"], "scroll")

    def test_04_wda_accept_alert_and_swipe_http_calls(self):
        recorded = []

        def fake_http(method, path, payload=None, base_url=None, timeout=5.0):
            recorded.append((method, path, payload))
            if path == "/status":
                return {"sessionId": "sid-p17"}
            if path.endswith("/window/size"):
                return {"value": {"width": 1003, "height": 1426}}
            if path.endswith("/alert/text"):
                return {"value": "允许“DemoApp”访问照片图库？"}
            if path.endswith("/wda/alert/buttons"):
                return {"value": ["选择照片", "允许完全访问", "不允许"]}
            if path.startswith("/source"):
                return {"value": '<XCUIElementTypeApplication width="1003" height="1426"/>'}
            return {"value": None}

        wda_driver._cached_session_id = None
        wda_driver._cached_win_size = None
        with mock.patch.object(wda_driver, "_http_json", side_effect=fake_http):
            tree = wda_driver.wda_ui_tree()
            self.assertEqual(tree["systemDialog"]["bundleId"], "com.apple.springboard")
            self.assertEqual(len(tree["systemDialog"]["buttons"]), 3)
            res_acc = wda_driver.wda_accept_alert("允许完全访问")
            self.assertTrue(res_acc["ok"])
            res_sw = wda_driver.wda_swipe(0.5, 0.74, 0.5, 0.28)
            self.assertTrue(res_sw["ok"])

    def test_05_wda_disables_idle_timeout_calibrates_foldable_and_clicks_element_by_label(self):
        """验证：① 自动下发 waitForIdleTimeout=0 防背景轮播动画卡死；② 折叠屏 2006×2852 拒绝 393×852 错误坐标；③ 原生控件名直点「开始吧」。"""
        recorded = []

        def fake_http(method, path, payload=None, base_url=None, timeout=5.0):
            recorded.append((method, path, payload))
            if path == "/status":
                return {"sessionId": "sid-duo"}
            if path.endswith("/appium/settings"):
                return {"value": payload}
            if path.endswith("/window/size"):
                # 模拟旧会话错误返回 393x852，验证 img_size=(2006, 2852) 比例保护自动校准为 1003x1426
                return {"value": {"width": 393, "height": 852}}
            if path.endswith("/wda/screen"):
                return {"value": {"scale": 2}}
            if path.endswith("/elements"):
                if "开始吧" in (payload or {}).get("value", ""):
                    return {"value": [{"ELEMENT": "el-start-btn"}]}
                return {"value": []}
            if path.endswith("/element/el-start-btn/click"):
                return {"value": None}
            return {"value": None}

        wda_driver._cached_session_id = None
        wda_driver._configured_session_id = None
        wda_driver._cached_win_size = None
        wda_driver._cached_screen_scale = None
        with mock.patch.object(wda_driver, "_http_json", side_effect=fake_http):
            # 1) 有匹配控件名时直接走原生 element/click
            r1 = wda_driver.wda_tap(0.498, 0.898, target_label="开始吧", img_size=(2006, 2852))
            self.assertEqual(r1["method"], "element_click")
            # 2) 无匹配控件名时按折叠屏 2006×2852 (@2x -> 1003×1426) 精准换算坐标，绝不落到 (195, 765)
            r2 = wda_driver.wda_tap(0.498, 0.898, target_label="不存在按钮", img_size=(2006, 2852))
            self.assertEqual(r2["win"], (1003, 1426))
            self.assertAlmostEqual(r2["x"], 500, delta=3)
            self.assertAlmostEqual(r2["y"], 1281, delta=3)

        settings_calls = [p for _, path, p in recorded if path.endswith("/appium/settings")]
        self.assertTrue(settings_calls)
        self.assertEqual(settings_calls[0]["settings"]["waitForIdleTimeout"], 0)
        self.assertEqual(settings_calls[0]["settings"]["animationCoolOffTimeout"], 0)

    def test_06_bottom_cta_pill_and_no_clicked_grid_loop(self):
        """P19 回归测试：复现 DemoApp 第 5 帧（OCR 漏掉底部白色“继续”胶囊按钮），验证：① 视觉定位底部居中主按钮优先点击；② OCR 正文点击不再清空底部 clicked_grid 导致死循环。"""
        import os
        from PIL import Image, ImageDraw

        # 1) 合成类似第 5 帧的黑底 + 底部居中白色胶囊主按钮
        img = Image.new("RGB", (600, 852), (5, 10, 6))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([138, 738, 462, 792], radius=27, fill=(255, 255, 255))
        pill = explorer.detect_bottom_cta_pill(img)
        self.assertIsNotNone(pill)
        self.assertAlmostEqual(pill[0], 0.50, delta=0.03)
        self.assertAlmostEqual(pill[1], 0.898, delta=0.03)

        # 2) 若本地存在真实第 5 帧截图，一并验证精准命中底部“继续”按钮
        real_f5 = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "apps", "com.example.demoapp", "sessions", "20261219-145541", "frames", "0005.png",
        )
        if os.path.isfile(real_f5):
            with Image.open(real_f5) as r_im:
                r_im.load()
                r_pill = explorer.detect_bottom_cta_pill(r_im)
            self.assertIsNotNone(r_pill)
            self.assertAlmostEqual(r_pill[0], 0.50, delta=0.04)
            self.assertAlmostEqual(r_pill[1], 0.898, delta=0.03)

        # 3) 当 OCR 漏掉“继续”且仅识别出画面相册缩略图文字时，AutoExplorer 必须先点底部主按钮，绝不先点相册里的文字
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=True)
        ocr_boxes = [
            {"t": "2026", "x": 0.426, "y": 0.379, "w": 0.15, "h": 0.047},
            {"t": "照片缩略图文字", "x": 0.408, "y": 0.228, "w": 0.08, "h": 0.025},
            {"t": "照片按年自动整理，", "x": 0.279, "y": 0.558, "w": 0.245, "h": 0.03},
        ]
        dec = exp.decide_next_action(
            img=img,
            ocr_text="2026 照片按年自动整理，一年一本",
            ocr_boxes=ocr_boxes,
            ui_tree={"elements": [], "systemDialog": None},
            tags=["feature"],
            page_key="feature|frame5",
        )
        self.assertEqual(dec["action"], "click")
        self.assertAlmostEqual(dec["x"], 0.50, delta=0.04)
        self.assertAlmostEqual(dec["y"], 0.898, delta=0.03)
        self.assertIn("底部主按钮", dec["label"])

        # 4) 验证点击普通 OCR 文本不会清空 y>=0.70 的 clicked_grid（防止同页死循环）
        exp.decide_next_action(
            img=img, ocr_text="2026", ocr_boxes=ocr_boxes,
            ui_tree={"elements": []}, tags=["feature"], page_key="feature|frame5",
        )
        self.assertTrue(exp._is_clicked("feature|frame5", pill[0], pill[1]))


if __name__ == "__main__":
    unittest.main()
