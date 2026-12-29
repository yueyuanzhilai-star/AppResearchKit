"""P5 核心能力与红队安全护栏自动化测试套件（隔离临时 DATA_DIR，零污染真实库）。"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from PIL import Image, ImageDraw

from research import blueprints, capture, chapters, legacy_import, mcp_server, monetization, store, watch_inbox


def _make_text_png(path, lines, size=(420, 840)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = Image.new("RGB", size, (245, 247, 250))
    draw = ImageDraw.Draw(img)
    y = 80
    for ln in lines:
        draw.text((40, y), ln, fill=(20, 24, 32))
        y += 60
    img.save(path)


class TestP5Core(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory(prefix="appr_p5_test_")
        self.tmp_dir = self._tmp.name
        store.set_data_dir(os.path.join(self.tmp_dir, "data"))
        os.makedirs(store.APPS_DIR, exist_ok=True)
        self.repos_tmp = os.path.join(self.tmp_dir, "repos")
        os.makedirs(self.repos_tmp, exist_ok=True)
        self._orig_repos_env = os.environ.get("APPR_REPOS_ROOT")
        os.environ["APPR_REPOS_ROOT"] = self.repos_tmp

        # 预置 2 个竞品 App
        store.save_app({
            "bundleId": "com.demo.alpha",
            "trackId": 900001,
            "name": "Alpha Voice",
            "subtitle": "Fast AI Voice Notes",
            "developer": "Alpha Labs",
            "category": "Productivity",
            "storeCountry": "us",
            "currency": "USD",
            "iapMin": 6.99,
            "iapMax": 49.99,
            "estRevenue": 80000,
            "estDownloads": 40000,
            "iaps": [
                {"name": "Pro Weekly", "price": "$6.99", "priceValue": 6.99, "offerName": "alpha_weekly_3d", "cycle": "weekly"},
                {"name": "Pro Annual", "price": "$39.99", "priceValue": 39.99, "offerName": "alpha_annual_3d", "cycle": "annual"},
                {"name": "Special 50% Off", "price": "$19.99", "priceValue": 19.99, "offerName": "alpha_annual_discount", "cycle": "annual"},
            ],
            "storeScreenshots": ["https://example.com/s1.jpg"],
        })
        store.save_reviews("com.demo.alpha", {
            "items": [
                {"rating": 1, "title": "Charged after cancel", "content": "Hard to cancel trial and unexpected billing", "pains": ["billing"], "version": "1.2", "updated": "2026-12-01"},
                {"rating": 2, "title": "Too expensive", "content": "Weekly price is too high", "pains": ["price"], "version": "1.2", "updated": "2026-12-02"},
            ],
            "summary": {"total": 2, "avgRating": 1.5, "painCounts": {"billing": 1, "price": 1}, "painLabels": {"billing": "扣费退费", "price": "定价过高"}},
        })

    def tearDown(self):
        watch_inbox.watcher.stop()
        if self._orig_repos_env is None:
            os.environ.pop("APPR_REPOS_ROOT", None)
        else:
            os.environ["APPR_REPOS_ROOT"] = self._orig_repos_env
        store.set_data_dir(self._orig_data_dir)
        self._tmp.cleanup()

    def _seed_rich_session(self, bid="com.demo.alpha"):
        sess = store.create_session(bid, "首次冷启动与付费墙", source="device")
        sid = sess["id"]
        sdir = os.path.join(store.sessions_dir(bid), sid)
        frames_spec = [
            (0.0, "Welcome to Alpha", ["onboarding"], []),
            (2.5, "What is your main goal?", ["quiz"], []),
            (6.0, "How your free trial works\n$39.99/year BEST VALUE\n$6.99/week\nFree Trial Enabled\nContinue\nRestore Purchases\nTerms Privacy", ["paywall"], [
                {"t": "×", "x": 0.08, "y": 0.06, "w": 0.05, "h": 0.03},
                {"t": "How your free trial works", "x": 0.5, "y": 0.16, "w": 0.72, "h": 0.06},
                {"t": "Unlimited Transcription", "x": 0.5, "y": 0.34, "w": 0.65, "h": 0.03},
                {"t": "$39.99/year BEST VALUE", "x": 0.5, "y": 0.48, "w": 0.62, "h": 0.05},
                {"t": "$6.99/week", "x": 0.5, "y": 0.56, "w": 0.45, "h": 0.04},
                {"t": "Free Trial Enabled", "x": 0.5, "y": 0.64, "w": 0.58, "h": 0.04},
                {"t": "Continue", "x": 0.5, "y": 0.78, "w": 0.75, "h": 0.05},
                {"t": "Restore Purchases Terms Privacy", "x": 0.5, "y": 0.91, "w": 0.7, "h": 0.02},
            ]),
            (9.0, "Special One-Time Offer 50% OFF $19.99/year\nClaim Discount", ["offer"], []),
            (12.0, "Home Library History Explore", ["home"], []),
            (16.0, "Daily limit reached upgrade to continue $6.99/week\nSubscribe", ["paywall"], []),
            (20.0, "Settings Account Manage Subscription", ["settings"], []),
            (23.0, "Before you go pause subscription 50% off\nKeep Pro", ["retention"], []),
        ]
        for i, (t, txt, tags, boxes) in enumerate(frames_spec, 1):
            img_path = os.path.join(sdir, "frames", "%04d.png" % i)
            _make_text_png(img_path, txt.splitlines())
            th_path = os.path.join(sdir, "thumbs", "%04d.jpg" % i)
            with Image.open(img_path) as _im:
                _im.convert("RGB").save(th_path, quality=80)
            fr = {
                "idx": i,
                "file": "frames/%04d.png" % i,
                "thumb": "thumbs/%04d.jpg" % i,
                "t": t,
                "w": 420,
                "h": 840,
                "tags": tags,
                "manualTags": True,
                "note": "",
                "ocrText": txt,
                "hidden": False,
            }
            if boxes:
                fr["ocrBoxes"] = capture.compact_ocr_boxes(boxes)
            store.add_frame(bid, sid, fr)
        return capture.refresh_session_chapters(bid, sid)

    def test_01_ocr_boxes_compact_and_reocr(self):
        boxes = capture.compact_ocr_boxes([
            {"text": "  Hello World ", "x": 0.12345, "y": 0.45678, "w": 0.5, "h": 0.04},
            {"text": "", "x": 0, "y": 0, "w": 0, "h": 0},
        ])
        self.assertEqual(len(boxes), 1)
        self.assertEqual(boxes[0], {"t": "Hello World", "x": 0.123, "y": 0.457, "w": 0.5, "h": 0.04})

        # 真实图片调用 media_helper ocr-boxes + reocr_app 回填
        if not os.path.exists(capture.HELPER_BIN):
            self.skipTest("Requires compiled macOS bin/media_helper")
        sess = store.create_session("com.demo.alpha", "OCR 坐标测试")
        sid = sess["id"]
        sdir = os.path.join(store.sessions_dir("com.demo.alpha"), sid)
        png_p = os.path.join(sdir, "frames", "0001.png")
        th_p = os.path.join(sdir, "thumbs", "0001.jpg")
        _make_text_png(png_p, ["START FREE TRIAL", "$39.99 / YEAR", "CONTINUE"])
        with Image.open(png_p) as _im:
            _im.save(th_p)
        store.add_frame("com.demo.alpha", sid, {
            "idx": 1, "file": "frames/0001.png", "thumb": "thumbs/0001.jpg",
            "t": 0.0, "w": 420, "h": 840, "tags": [], "note": "", "ocrText": "", "hidden": False,
        })
        updated = capture.reocr_app("com.demo.alpha", force_boxes=True)
        self.assertGreaterEqual(updated, 1)
        refreshed = store.get_session("com.demo.alpha", sid)
        fr = refreshed["frames"][0]
        self.assertTrue(len(fr.get("ocrBoxes") or []) >= 1)
        self.assertIn("x", fr["ocrBoxes"][0])

    def test_02_placement_anatomy_and_manual_override(self):
        sess = self._seed_rich_session("com.demo.alpha")
        frames = sess["frames"]
        by_idx = {f["idx"]: f for f in frames}
        self.assertEqual(by_idx[3]["placement"], "cold_launch")
        self.assertEqual(by_idx[4]["placement"], "exit_offer")
        self.assertEqual(by_idx[6]["placement"], "usage_quota")
        self.assertEqual(by_idx[8]["placement"], "cancel_save")

        # 校验有 boxes 与无 boxes 的 anatomy
        ana3 = by_idx[3].get("paywallAnatomy")
        self.assertIsNotNone(ana3)
        self.assertEqual(ana3["closeHint"]["corner"], "top-left")
        self.assertTrue(ana3["hasTrialToggle"])
        self.assertEqual(ana3["ctaText"], "Continue")
        self.assertGreaterEqual(ana3["structureScore"]["score"], 5)

        ana4 = by_idx[4].get("paywallAnatomy")
        self.assertIsNotNone(ana4)
        self.assertTrue(len(ana4["plans"]) >= 1)

        # 验证人工锁定 manualPlacement 不会被 chapters 重算覆盖
        store.update_frame("com.demo.alpha", sess["id"], 6, {"placement": "feature_gate"})
        rebuilt = capture.refresh_session_chapters("com.demo.alpha", sess["id"])
        fr6 = next(f for f in rebuilt["frames"] if f["idx"] == 6)
        self.assertEqual(fr6["placement"], "feature_gate")
        self.assertTrue(fr6["manualPlacement"])

        # Placement 矩阵聚合
        mat = monetization.build_placement_matrix(["com.demo.alpha"])
        self.assertEqual(len(mat), 7)
        cold_row = next(r for r in mat if r["id"] == "cold_launch")
        self.assertEqual(cold_row["appCount"], 1)
        self.assertGreaterEqual(cold_row["frameCount"], 1)

    def test_03_storekit_and_remote_config_validation(self):
        bp = {"slug": "voicemint", "name": "VoiceMint AI", "competitorBundleIds": ["com.demo.alpha"]}
        app = store.get_app("com.demo.alpha")
        sk = monetization.generate_storekit_config(bp, [app])
        ok, errs = monetization.validate_storekit_config(sk)
        self.assertTrue(ok, errs)
        self.assertEqual(sk["version"]["major"], 4)

        # 反向校验：非法周期应拒绝
        bad_sk = json.loads(json.dumps(sk))
        bad_sk["subscriptionGroups"][0]["subscriptions"][0]["recurringSubscriptionPeriod"] = "P99Z"
        ok_bad, errs_bad = monetization.validate_storekit_config(bad_sk)
        self.assertFalse(ok_bad)
        self.assertTrue(len(errs_bad) >= 1)

        rc = monetization.generate_paywall_remote_config(bp, [app])
        ok_rc, errs_rc = monetization.validate_paywall_remote_config(rc)
        self.assertTrue(ok_rc, errs_rc)
        bad_rc = dict(rc, placements={"cold_launch": {"skus": []}})
        self.assertFalse(monetization.validate_paywall_remote_config(bad_rc)[0])

    def test_04_legacy_import_idempotent_and_readonly(self):
        leg_dir = os.path.join(self.tmp_dir, "legacy_src")
        sid = "leg_study_001"
        fdir = os.path.join(leg_dir, "media", sid, "frames")
        os.makedirs(fdir, exist_ok=True)
        _make_text_png(os.path.join(fdir, "frame-00001.jpg"), ["Welcome", "Voice AI"])
        _make_text_png(os.path.join(fdir, "frame-00002.jpg"), ["$29.99/year", "Free Trial", "Restore", "Continue"])

        db_path = os.path.join(leg_dir, "library.sqlite3")
        con = sqlite3.connect(db_path)
        con.execute("CREATE TABLE study (id TEXT PRIMARY KEY, title TEXT, language TEXT, store TEXT, version TEXT, app_ref TEXT, filename TEXT, created TEXT, state TEXT, duration REAL)")
        con.execute("CREATE TABLE step (id INTEGER PRIMARY KEY, study_id TEXT, time REAL, image TEXT, text TEXT, kind TEXT, note TEXT, verified INTEGER)")
        con.execute("INSERT INTO study VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (sid, "Alpha · 引导", "en-US", "US", "1.0", "900001", "", "2026-12-01T00:00:00", "done", 8.0))
        con.execute("INSERT INTO step VALUES (1, ?, 0.0, 'frame-00001.jpg', 'Welcome Voice AI', '待复核', '首屏', 0)", (sid,))
        con.execute("INSERT INTO step VALUES (2, ?, 4.0, 'frame-00002.jpg', '$29.99/year Free Trial Restore Continue', '待复核', '首墙', 0)", (sid,))
        con.commit()
        con.close()

        with open(db_path, "rb") as f:
            before_sha = hashlib.sha256(f.read()).hexdigest()
        rep1 = legacy_import.import_legacy_studies(legacy_dir=leg_dir, offline=True, run_ocr_boxes_backfill=False)
        self.assertEqual(rep1["imported"], 1)
        self.assertEqual(rep1["skipped"], 0)
        self.assertEqual(rep1["importedFrames"], 2)

        # 第 2 次必须 100% 幂等跳过
        rep2 = legacy_import.import_legacy_studies(legacy_dir=leg_dir, offline=True, run_ocr_boxes_backfill=False)
        self.assertEqual(rep2["imported"], 0)
        self.assertEqual(rep2["skipped"], 1)

        with open(db_path, "rb") as f:
            after_sha = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(before_sha, after_sha)

    @unittest.skipUnless(os.path.exists(capture.HELPER_BIN), "Requires compiled macOS bin/media_helper")
    def test_05_watch_inbox_auto_pending_and_dedupe(self):
        inbox = os.path.join(self.tmp_dir, "inbox_test")
        os.makedirs(inbox, exist_ok=True)
        img1 = os.path.join(self.tmp_dir, "v1.png")
        img2 = os.path.join(self.tmp_dir, "v2.png")
        _make_text_png(img1, ["Alpha Welcome"])
        _make_text_png(img2, ["$39.99/year", "Continue", "Restore"])

        # 合成真实小 MP4（依赖 bin/media_helper）
        vid_known = os.path.join(inbox, "Alpha_Voice_onboarding.mp4")
        subprocess.run([capture.HELPER_BIN, "test-video", vid_known, "0.6", img1, img2], check=True, capture_output=True)
        with open(vid_known, "rb") as f:
            vid_copy_bytes = f.read()

        rep1 = watch_inbox.scan_once(inbox_path=inbox, check_stability=False)
        self.assertEqual(len(rep1["imported"]), 1)
        self.assertEqual(rep1["imported"][0]["bundleId"], "com.demo.alpha")
        self.assertFalse(os.path.exists(vid_known))

        # 放相同字节视频应因 SHA-256 去重跳过
        vid_dup = os.path.join(inbox, "Alpha_Voice_dup.mp4")
        with open(vid_dup, "wb") as f:
            f.write(vid_copy_bytes)
        rep_dup = watch_inbox.scan_once(inbox_path=inbox, check_stability=False)
        self.assertEqual(len(rep_dup["imported"]), 0)
        self.assertTrue(any(x["reason"] == "duplicate_sha256" for x in rep_dup["skipped"]))

        # 未知文件名且无法自动识别 -> 进入 pending 并测试人工指派
        img3 = os.path.join(self.tmp_dir, "v3.png")
        _make_text_png(img3, ["Unrecognized Screen 12345"])
        vid_unknown = os.path.join(inbox, "IMG_9999.mp4")
        subprocess.run([capture.HELPER_BIN, "test-video", vid_unknown, "0.6", img3], check=True, capture_output=True)
        rep2 = watch_inbox.scan_once(inbox_path=inbox, check_stability=False)
        self.assertEqual(len(rep2["pendingAdded"]), 1)
        pid = rep2["pendingAdded"][0]["id"]
        assigned = watch_inbox.assign_pending(pid, "com.demo.alpha")
        self.assertEqual(assigned["bundleId"], "com.demo.alpha")
        self.assertEqual(len(watch_inbox.get_status()["pending"]), 0)

    def test_06_blueprints_export_validation_and_sandbox(self):
        sess = self._seed_rich_session("com.demo.alpha")
        store.add_collection_item("col_paywall", {
            "kind": "frame", "bundleId": "com.demo.alpha", "sessionId": sess["id"], "frameIdx": 3, "note": "主参考墙",
        })
        bp = blueprints.upsert_blueprint({
            "slug": "voicemint-ai",
            "name": "VoiceMint AI",
            "positioning": "AI 会议录音转文字助手",
            "differentiation": "清晰试用提示与离线转写保护隐私",
            "competitorBundleIds": ["com.demo.alpha"],
            "collectionIds": ["col_paywall"],
        })
        self.assertEqual(bp["slug"], "voicemint-ai")
        res = blueprints.export_blueprint_specs("voicemint-ai", sync_to_repo_slug="voicemint-ios")
        self.assertTrue(res["export"]["valid"])
        ok_dir, rep = blueprints.validate_exported_specs_dir(res["export"]["exportDir"])
        self.assertTrue(ok_dir, rep)
        synced = res["export"]["syncedSpecsDir"]
        self.assertTrue(os.path.isfile(os.path.join(synced, "03_Products.storekit")))

        # 路径越权红线拦截
        for bad in ("../evil", "a/b", "/etc/passwd", "UPPERCASE"):
            with self.assertRaises(RuntimeError):
                blueprints.resolve_safe_repo_specs_dir(bad)

    def test_07_mcp_v2_22_tools_and_guardrails(self):
        sess = self._seed_rich_session("com.demo.alpha")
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
            self.assertFalse(any(n.startswith("delete_") for n in t_names))

            # 负向护栏：禁止删除工具
            del_r = call_rpc(3, "tools/call", {"name": "delete_app", "arguments": {"bundle_id": "com.demo.alpha"}})
            self.assertEqual(del_r["error"]["code"], -32601)

            # 测试 5 个受控写工具
            r_td = call_rpc(4, "tools/call", {"name": "save_teardown", "arguments": {
                "bundle_id": "com.demo.alpha",
                "teardown": {"positioning": "MCP 写回测试定位"},
            }})
            self.assertFalse(r_td["result"]["isError"])
            self.assertEqual(store.get_app("com.demo.alpha")["teardown"]["positioning"], "MCP 写回测试定位")

            r_ann = call_rpc(5, "tools/call", {"name": "annotate_screen", "arguments": {
                "bundle_id": "com.demo.alpha", "session_id": sess["id"], "idx": 6,
                "note": "MCP 批注额度墙", "placement": "feature_gate",
            }})
            self.assertFalse(r_ann["result"]["isError"])

            r_col = call_rpc(6, "tools/call", {"name": "add_to_collection", "arguments": {
                "collection_id": "col_paywall", "kind": "frame",
                "bundle_id": "com.demo.alpha", "session_id": sess["id"], "frame_idx": 3,
            }})
            self.assertFalse(r_col["result"]["isError"])

            r_up = call_rpc(7, "tools/call", {"name": "upsert_blueprint", "arguments": {
                "slug": "mcp-app", "name": "MCP App", "competitorBundleIds": ["com.demo.alpha"],
            }})
            self.assertFalse(r_up["result"]["isError"])

            # 负向护栏：路径越权 sync_to_repo_slug
            r_bad_exp = call_rpc(8, "tools/call", {"name": "export_blueprint_specs", "arguments": {
                "slug": "mcp-app", "sync_to_repo_slug": "../../escape",
            }})
            self.assertTrue(r_bad_exp["result"]["isError"])

            r_ok_exp = call_rpc(9, "tools/call", {"name": "export_blueprint_specs", "arguments": {
                "slug": "mcp-app", "sync_to_repo_slug": "mcp-app-ios",
            }})
            self.assertFalse(r_ok_exp["result"]["isError"])

            # 新增 4 只读工具与 Resources
            for idx, (tname, targs) in enumerate([
                ("list_blueprints", {}),
                ("get_blueprint", {"slug": "mcp-app"}),
                ("get_paywall_anatomy", {"bundle_id": "com.demo.alpha"}),
                ("get_placement_matrix", {"bundle_ids": ["com.demo.alpha"]}),
            ], 10):
                rr = call_rpc(idx, "tools/call", {"name": tname, "arguments": targs})
                self.assertFalse(rr["result"]["isError"], tname)

            res_list = call_rpc(20, "resources/list")["result"]["resources"]
            uris = {r["uri"] for r in res_list}
            self.assertIn("appr://blueprints", uris)
            self.assertIn("appr://blueprints/mcp-app/prd.md", uris)

            # 审计日志落盘核查
            with open(store.mcp_audit_path(), "r", encoding="utf-8") as f:
                audit_lines = f.read().splitlines()
            self.assertGreaterEqual(len(audit_lines), 6)
        finally:
            mcp_server._send = orig_send


if __name__ == "__main__":
    unittest.main()
