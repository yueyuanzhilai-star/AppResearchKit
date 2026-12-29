"""P6 核心能力自动化测试套件（UX 动效反推、Quiz 决策树、微帧延迟、Design Tokens 与 4.3 防撞脸门禁）。

严格隔离临时 DATA_DIR 与 APPR_REPOS_ROOT，零污染真实资料库。
"""
import json
import os
import subprocess
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont

from research import blueprints, capture, chapters, design_guard, mcp_server, store, ux_reverse


def _make_ui_png(path, bg=(245, 247, 250), cta_color=(37, 99, 235), fg=(20, 24, 32),
                 lines=None, draw_close_corner=None, size=(420, 840)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    # 卡片底板
    surf = tuple(max(0, min(255, c + (18 if sum(bg) < 380 else -12))) for c in bg)
    draw.rounded_rectangle([28, 170, size[0] - 28, 540], radius=18, fill=surf)
    y = 195
    for ln in (lines or []):
        draw.text((48, y), ln, fill=fg, font=font)
        y += 48
    # 底部高饱和 CTA 按钮
    draw.rounded_rectangle([36, 670, size[0] - 36, 748], radius=16, fill=cta_color)
    draw.text((155, 702), "CONTINUE", fill=(255, 255, 255), font=font)

    if draw_close_corner == "top-right":
        draw.ellipse([size[0] - 66, 48, size[0] - 24, 90], fill=(120, 125, 138))
        draw.line([size[0] - 55, 59, size[0] - 35, 79], fill=(255, 255, 255), width=4)
        draw.line([size[0] - 35, 59, size[0] - 55, 79], fill=(255, 255, 255), width=4)
    elif draw_close_corner == "top-left":
        draw.ellipse([24, 48, 66, 90], fill=(120, 125, 138))
        draw.line([35, 59, 55, 79], fill=(255, 255, 255), width=4)
        draw.line([55, 59, 35, 79], fill=(255, 255, 255), width=4)
    img.save(path)


class TestP6UxAndGuard(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory(prefix="appr_p6_test_")
        self.tmp_dir = self._tmp.name
        store.set_data_dir(os.path.join(self.tmp_dir, "data"))
        os.makedirs(store.APPS_DIR, exist_ok=True)
        self.repos_tmp = os.path.join(self.tmp_dir, "repos")
        os.makedirs(self.repos_tmp, exist_ok=True)
        self._orig_repos_env = os.environ.get("APPR_REPOS_ROOT")
        os.environ["APPR_REPOS_ROOT"] = self.repos_tmp

        store.save_app({
            "bundleId": "com.comp.white",
            "trackId": 910001,
            "name": "WhiteCopy Translator",
            "subtitle": "Live Voice Translation & Photo Camera",
            "developer": "White Studio",
            "category": "Productivity",
            "storeCountry": "us",
            "currency": "USD",
            "iaps": [
                {"name": "Pro Weekly", "price": "$7.99", "priceValue": 7.99, "offerName": "wk_3d", "cycle": "weekly"},
                {"name": "Pro Annual", "price": "$49.99", "priceValue": 49.99, "offerName": "yr_3d", "cycle": "annual"},
            ],
        })

    def tearDown(self):
        if self._orig_repos_env is None:
            os.environ.pop("APPR_REPOS_ROOT", None)
        else:
            os.environ["APPR_REPOS_ROOT"] = self._orig_repos_env
        store.set_data_dir(self._orig_data_dir)
        self._tmp.cleanup()

    @unittest.skipUnless(os.path.exists(capture.HELPER_BIN), "Requires compiled macOS bin/media_helper")
    def test_01_video_5fps_close_delay_and_fake_loading(self):
        bid = "com.comp.white"
        sess = store.create_session(bid, "5fps 延迟关闭精测", source="video")
        sid = sess["id"]
        sdir = os.path.join(store.sessions_dir(bid), sid)

        # 生成 2 张图片：前 2 秒无关闭按钮，2~4 秒右上角出现 × 按钮
        p_no_x = os.path.join(self.tmp_dir, "pw_no_x.png")
        p_with_x = os.path.join(self.tmp_dir, "pw_with_x.png")
        lines = ["Unlock Pro Features", "$49.99 / year", "Free Trial Included", "Restore Purchases"]
        _make_ui_png(p_no_x, lines=lines, draw_close_corner=None)
        _make_ui_png(p_with_x, lines=lines, draw_close_corner="top-right")

        vid_path = os.path.join(sdir, "video.mp4")
        os.makedirs(sdir, exist_ok=True)
        # 每张图持续 2.0 秒 -> 总时长 4.0 秒，关闭按钮真实出现在 t ≈ 2.0s
        subprocess.run(
            [capture.HELPER_BIN, "test-video", vid_path, "2.0", p_no_x, p_with_x],
            check=True,
            capture_output=True,
        )

        # frames-range 局部抽帧验证
        with tempfile.TemporaryDirectory() as rdir:
            out = subprocess.check_output(
                [capture.HELPER_BIN, "frames-range", vid_path, rdir, "0.0", "3.8", "5.0"],
                text=True,
            )
            parsed = json.loads(out)
            self.assertGreaterEqual(parsed["count"], 12)
            self.assertEqual(parsed["fps"], 5.0)

        # 存入 1 帧 paywall（t=0..4）+ 2 帧连拍假加载，验证 L2 video_5fps 精准测出 ~2.0s 关闭延迟
        for idx_f, (t, t_end, txt, tags, img_src) in enumerate([
            (0.0, 2.5, "Building your personal plan 45%", ["onboarding"], p_no_x),
            (2.5, 5.2, "Building your personal plan 98%", ["onboarding"], p_no_x),
            (5.2, 9.2, "\n".join(lines), ["paywall"], p_no_x),
        ], 1):
            fp = os.path.join(sdir, "frames", "%04d.png" % idx_f)
            tp = os.path.join(sdir, "thumbs", "%04d.jpg" % idx_f)
            with Image.open(img_src) as _im:
                _im.save(fp)
                _im.convert("RGB").save(tp, quality=80)
            store.add_frame(bid, sid, {
                "idx": idx_f, "file": "frames/%04d.png" % idx_f, "thumb": "thumbs/%04d.jpg" % idx_f,
                "t": t, "tEnd": t_end, "tags": tags, "manualTags": True, "ocrText": txt, "hidden": False,
            })

        # 构造一段第 0..2s 无按钮、2..4s 有按钮的视频对应首帧在 t=0 的 paywall 场景
        sess_pw = store.create_session(bid, "纯首墙视频延迟", source="video")
        sid2 = sess_pw["id"]
        sdir2 = os.path.join(store.sessions_dir(bid), sid2)
        os.makedirs(sdir2, exist_ok=True)
        vid2 = os.path.join(sdir2, "video.mp4")
        subprocess.run([capture.HELPER_BIN, "test-video", vid2, "2.0", p_no_x, p_with_x], check=True, capture_output=True)
        fp2 = os.path.join(sdir2, "frames", "0001.png")
        tp2 = os.path.join(sdir2, "thumbs", "0001.jpg")
        with Image.open(p_no_x) as _im:
            _im.save(fp2)
            _im.convert("RGB").save(tp2, quality=80)
        store.update_session(bid, sid2, {"videoFile": "video.mp4", "videoDuration": 4.0})
        store.add_frame(bid, sid2, {
            "idx": 1, "file": "frames/0001.png", "thumb": "thumbs/0001.jpg",
            "t": 0.0, "tEnd": 4.0, "tags": ["paywall"], "manualTags": True, "ocrText": "\n".join(lines), "hidden": False,
        })

        res_ux = ux_reverse.analyze_session_ux(bid, store.get_session(bid, sid2), deep_video=True, persist=True)
        delays = res_ux["microTimings"]["closeDelays"]
        self.assertEqual(len(delays), 1)
        self.assertEqual(delays[0]["method"], "video_5fps")
        self.assertEqual(delays[0]["corner"], "top-right")
        self.assertLessEqual(abs(delays[0]["closeDelaySec"] - 2.0), 0.5)

        # 同时验证连续假加载微帧合并后的 durationSec
        res1 = ux_reverse.analyze_session_ux(bid, store.get_session(bid, sid), deep_video=False)
        self.assertGreaterEqual(res1["microTimings"]["summary"]["totalFakeLoadingSec"], 5.0)
        self.assertEqual(res1["stateMachine"]["nodeCount"], 2)  # 2 个加载帧聚成 1 节点 + 1 付费墙节点

    def test_02_multilang_quiz_tree_and_state_machine(self):
        bid = "com.comp.white"
        sess = store.create_session(bid, "多语问卷与状态机", source="device")
        sid = sess["id"]
        sdir = os.path.join(store.sessions_dir(bid), sid)

        frames_data = [
            (0.0, 2.5, "Welcome to App", ["onboarding"], [
                {"t": "Welcome to App", "x": 0.5, "y": 0.25, "w": 0.6, "h": 0.05},
                {"t": "Continue", "x": 0.5, "y": 0.85, "w": 0.7, "h": 0.06},
            ]),
            # 与上一帧高度重复的微帧，应自动去重合并
            (2.8, 4.0, "Welcome to App", ["onboarding"], [
                {"t": "Welcome to App", "x": 0.5, "y": 0.25, "w": 0.6, "h": 0.05},
                {"t": "Continue", "x": 0.5, "y": 0.85, "w": 0.7, "h": 0.06},
            ]),
            # 日语问卷（不打 manualTags quiz，检验 chapters 多语识别 + Quiz 树抽取）
            (4.2, 8.0, "スキップ\nどんな翻訳サポートが必要ですか？\n音声翻訳\nテキスト翻訳\n写真翻訳\n次へ", [], [
                {"t": "スキップ", "x": 0.86, "y": 0.09, "w": 0.14, "h": 0.03},
                {"t": "どんな翻訳サポートが必要ですか？", "x": 0.5, "y": 0.19, "w": 0.82, "h": 0.05},
                {"t": "音声翻訳", "x": 0.5, "y": 0.36, "w": 0.7, "h": 0.05},
                {"t": "テキスト翻訳", "x": 0.5, "y": 0.48, "w": 0.7, "h": 0.05},
                {"t": "写真翻訳", "x": 0.5, "y": 0.60, "w": 0.7, "h": 0.05},
                {"t": "次へ", "x": 0.5, "y": 0.86, "w": 0.75, "h": 0.06},
            ]),
            (8.2, 12.0, "$49.99/year\nStart Free Trial\nRestore Purchases", ["paywall"], [
                {"t": "$49.99/year", "x": 0.5, "y": 0.5, "w": 0.6, "h": 0.05},
                {"t": "Start Free Trial", "x": 0.5, "y": 0.85, "w": 0.75, "h": 0.06},
            ]),
        ]
        for idx_f, (t, t_end, txt, tags, boxes) in enumerate(frames_data, 1):
            fp = os.path.join(sdir, "frames", "%04d.png" % idx_f)
            tp = os.path.join(sdir, "thumbs", "%04d.jpg" % idx_f)
            _make_ui_png(fp, lines=txt.splitlines()[:3])
            with Image.open(fp) as _im:
                _im.save(tp)
            fr = {
                "idx": idx_f, "file": "frames/%04d.png" % idx_f, "thumb": "thumbs/%04d.jpg" % idx_f,
                "t": t, "tEnd": t_end, "tags": tags, "manualTags": bool(tags),
                "ocrText": txt, "ocrBoxes": capture.compact_ocr_boxes(boxes), "hidden": False,
            }
            if idx_f == 3:
                fr["nextAction"] = {"x": 0.5, "y": 0.48, "label": "テキスト翻訳"}
            store.add_frame(bid, sid, fr)

        rebuilt = capture.refresh_session_chapters(bid, sid)
        self.assertEqual(rebuilt["funnel"]["quizSteps"], 1)

        ux = ux_reverse.analyze_session_ux(bid, rebuilt)
        sm = ux["stateMachine"]
        self.assertEqual(sm["rawFrameCount"], 4)
        self.assertEqual(sm["nodeCount"], 3)  # 前两帧去重合并
        self.assertIn("stateDiagram-v2", sm["mermaid"])
        self.assertIn("-->", sm["mermaid"])

        qt = ux["quizTree"]
        self.assertEqual(qt["questionCount"], 1)
        q1 = qt["questions"][0]
        self.assertIn("どんな翻訳サポートが必要ですか", q1["question"])
        self.assertEqual(q1["selectedOption"], "テキスト翻訳")
        self.assertTrue(q1["skippable"])
        self.assertGreaterEqual(len(q1["options"]), 3)

    def test_03_design_tokens_and_43_visual_guard(self):
        bid = "com.comp.white"
        sess = store.create_session(bid, "视觉查重基线", source="device")
        sid = sess["id"]
        sdir = os.path.join(store.sessions_dir(bid), sid)

        comp_png = os.path.join(sdir, "frames", "0001.png")
        comp_th = os.path.join(sdir, "thumbs", "0001.jpg")
        _make_ui_png(comp_png, bg=(246, 248, 252), cta_color=(37, 99, 235), fg=(15, 23, 42),
                     lines=["WhiteCopy Pro", "$49.99/year", "Continue"])
        with Image.open(comp_png) as _im:
            _im.save(comp_th)
        store.add_frame(bid, sid, {
            "idx": 1, "file": "frames/0001.png", "thumb": "thumbs/0001.jpg",
            "t": 0.0, "tags": ["paywall"], "manualTags": True, "ocrText": "WhiteCopy Pro\n$49.99/year\nContinue",
            "ocrBoxes": [
                {"t": "WhiteCopy Pro", "x": 0.5, "y": 0.22, "w": 0.6, "h": 0.05},
                {"t": "$49.99/year", "x": 0.5, "y": 0.45, "w": 0.5, "h": 0.04},
                {"t": "Continue", "x": 0.5, "y": 0.84, "w": 0.72, "h": 0.06},
            ],
            "hidden": False,
        })

        app_tk = design_guard.extract_app_design_tokens(bid)
        self.assertFalse(app_tk["colors"]["isDark"])
        self.assertGreaterEqual(app_tk["colors"]["contrastRatio"], 4.5)

        # 相同图（放在临时目录模拟待审截图）应触发 BLOCK >= 72
        clone_png = os.path.join(self.tmp_dir, "clone_candidate.png")
        with Image.open(comp_png) as _im:
            _im.save(clone_png)
        rep_block = design_guard.audit_43_visual_similarity(image_path=clone_png)
        self.assertEqual(rep_block["status"], "BLOCK")
        self.assertGreaterEqual(rep_block["maxScore"], 72)

        # 反色 + 琥珀金高差异原创设计（不同背景/色系/排版分布）应触发 PASS < 55
        orig_png = os.path.join(self.tmp_dir, "original_dark_amber.png")
        _make_ui_png(orig_png, bg=(11, 16, 27), cta_color=(245, 158, 11), fg=(248, 250, 252),
                     lines=["Sample CarPlay Widgets", "Parked-Only Cluster"], draw_close_corner="top-left")
        rep_pass = design_guard.audit_43_visual_similarity(image_path=orig_png)
        self.assertEqual(rep_pass["status"], "PASS")
        self.assertLess(rep_pass["maxScore"], 55)

        # 路径越权沙箱阻断
        with self.assertRaises(RuntimeError):
            design_guard.audit_43_visual_similarity(image_path="/etc/hosts")

    def test_04_9_specs_export_and_mcp_v21_25_tools(self):
        # 给竞品补 1 张帧用于 tokens 与 4.3 对比
        bid = "com.comp.white"
        sess = store.create_session(bid, "竞品基线", source="device")
        sid = sess["id"]
        sdir = os.path.join(store.sessions_dir(bid), sid)
        fp = os.path.join(sdir, "frames", "0001.png")
        tp = os.path.join(sdir, "thumbs", "0001.jpg")
        _make_ui_png(fp, bg=(248, 250, 252), cta_color=(37, 99, 235), fg=(15, 23, 42),
                     lines=["WhiteCopy Translator", "$49.99/year", "Continue"])
        Image.open(fp).save(tp)
        store.add_frame(bid, sid, {
            "idx": 1, "file": "frames/0001.png", "thumb": "thumbs/0001.jpg",
            "t": 0.0, "tags": ["paywall"], "manualTags": True,
            "ocrText": "WhiteCopy Translator\n$49.99/year\nContinue", "hidden": False,
        })

        sent = []
        orig_send = mcp_server._send
        mcp_server._send = lambda obj: sent.append(obj)
        try:
            def call_rpc(mid, method, params=None):
                sent.clear()
                mcp_server.handle_message({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})
                return sent[-1]

            init_r = call_rpc(1, "initialize", {"protocolVersion": "2025-06-18"})
            self.assertEqual(init_r["result"]["serverInfo"]["version"], "2.2.0")
            tools_r = call_rpc(2, "tools/list")
            t_names = [t["name"] for t in tools_r["result"]["tools"]]
            self.assertEqual(len(t_names), 29)
            for new_tool in ("get_ux_state_machine", "extract_design_tokens", "check_apple_43_guard"):
                self.assertIn(new_tool, t_names)

            # 创建原创高对比 CarPlay 蓝图并校验 4.3 预检 PASS + 导出 9 件套
            r_up = call_rpc(3, "tools/call", {"name": "upsert_blueprint", "arguments": {
                "slug": "sample-widget-test",
                "name": "Sample CarPlay Widgets",
                "positioning": "Custom CarPlay Dashboard Widgets and Parked Screen",
                "differentiation": "Original dark cockpit theme and WidgetKit native preview",
                "competitorBundleIds": [bid],
                "designTokens": {
                    "isDark": True,
                    "colors": {"background": "#0B101B", "surface": "#151E2E", "primaryAccent": "#F59E0B", "textPrimary": "#F8FAFC"},
                },
                "complianceNotes": ["Parking-Only strict compliance"],
            }})
            self.assertFalse(r_up["result"]["isError"])

            r_g = call_rpc(4, "tools/call", {"name": "check_apple_43_guard", "arguments": {"blueprint_slug": "sample-widget-test"}})
            self.assertFalse(r_g["result"]["isError"])
            g_data = json.loads(r_g["result"]["content"][0]["text"])
            self.assertEqual(g_data["status"], "PASS")

            # 刻意撞色撞名蓝图 -> 应至少 WARN 或 BLOCK
            call_rpc(5, "tools/call", {"name": "upsert_blueprint", "arguments": {
                "slug": "clone-bad-test",
                "name": "WhiteCopy Translator Pro",
                "positioning": "Live Voice Translation & Photo Camera",
                "competitorBundleIds": [bid],
                "designTokens": {
                    "isDark": False,
                    "colors": {"background": "#F8FAFC", "surface": "#ECEFF4", "primaryAccent": "#2563EB", "textPrimary": "#0F172A"},
                },
            }})
            r_bad = call_rpc(6, "tools/call", {"name": "check_apple_43_guard", "arguments": {"blueprint_slug": "clone-bad-test"}})
            bad_data = json.loads(r_bad["result"]["content"][0]["text"])
            self.assertIn(bad_data["status"], ("WARN", "BLOCK"))
            self.assertGreaterEqual(bad_data["maxScore"], 55)

            # 导出 9 件套并核验仓库同步
            r_exp = call_rpc(7, "tools/call", {"name": "export_blueprint_specs", "arguments": {
                "slug": "sample-widget-test", "sync_to_repo_slug": "sample-widget-test",
            }})
            self.assertFalse(r_exp["result"]["isError"])
            exp_data = json.loads(r_exp["result"]["content"][0]["text"])
            self.assertEqual(len(exp_data["export"]["files"]), 9)
            synced_dir = exp_data["export"]["syncedSpecsDir"]
            for fn in blueprints.SPECS_FILENAMES:
                self.assertTrue(os.path.isfile(os.path.join(synced_dir, fn)), fn)

            # 调用新只读工具
            r_ux = call_rpc(8, "tools/call", {"name": "get_ux_state_machine", "arguments": {"bundle_id": bid}})
            self.assertFalse(r_ux["result"]["isError"])
            r_tk = call_rpc(9, "tools/call", {"name": "extract_design_tokens", "arguments": {"bundle_id": bid}})
            self.assertFalse(r_tk["result"]["isError"])
        finally:
            mcp_server._send = orig_send

    def test_05_store_screenshots_offline_tokens_and_43_guard(self):
        bid = "com.carplay.dark.rival"
        store.save_app({
            "bundleId": bid,
            "trackId": 920001,
            "name": "DarkCar Rival",
            "category": "Navigation",
            "storeCountry": "us",
        })
        ss_path = os.path.join(store.app_dir(bid), "store_screenshots", "01.png")
        _make_ui_png(ss_path, bg=(12, 14, 20), cta_color=(239, 68, 68), fg=(248, 250, 252),
                     lines=["DarkCar Widgets", "$6.99/week", "Unlock Pro"])

        # 无任何 session 时，应从本地 store_screenshots/ 离线提取暗色色板
        tk = design_guard.extract_app_design_tokens(bid)
        self.assertEqual(tk.get("tokenSource"), "store_screenshots")
        self.assertGreaterEqual(tk.get("sampledFrames"), 1)
        self.assertTrue(tk["colors"]["isDark"])

        # 相似图应被 store_screenshot 扫描识别为 BLOCK >= 72
        cand_clone = os.path.join(self.tmp_dir, "rival_clone.png")
        with Image.open(ss_path) as _im:
            _im.save(cand_clone)
        rep = design_guard.audit_43_visual_similarity(image_path=cand_clone)
        self.assertEqual(rep["status"], "BLOCK")
        self.assertEqual(rep["topMatches"][0]["kind"], "store_screenshot")
        self.assertGreaterEqual(rep["maxScore"], 72)

        # 反例校验：混合明暗库下高区分度原创棋盘格图应通过 PASS < 55（不因随机 dHash/同暗底噪误杀）
        checker_path = os.path.join(self.tmp_dir, "distinct_checker.png")
        chk_img = Image.new("RGB", (400, 800), (245, 158, 11))
        chk_draw = ImageDraw.Draw(chk_img)
        for yy in range(0, 800, 80):
            for xx in range(0, 400, 80):
                if ((xx // 80) + (yy // 80)) % 2 == 0:
                    chk_draw.rectangle([xx, yy, xx + 80, yy + 80], fill=(16, 185, 129))
        chk_img.save(checker_path)
        rep_ok = design_guard.audit_43_visual_similarity(image_path=checker_path)
        self.assertEqual(rep_ok["status"], "PASS")
        self.assertLess(rep_ok["maxScore"], 55)


if __name__ == "__main__":
    unittest.main()
