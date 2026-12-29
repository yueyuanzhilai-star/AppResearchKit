"""P7 核心能力自动化测试套件（付费墙接力、录屏/收件箱 subState、付费后解锁分析、完备度门禁、混合变现与 MCP v2.2.0）。

严格隔离临时 DATA_DIR 与 APPR_REPOS_ROOT，零污染真实资料库。
"""
import datetime
import json
import os
import subprocess
import tempfile
import unittest

from PIL import Image, ImageDraw

from research import blueprints, capture, explorer, mcp_server, monetization, post_paywall, store, watch_inbox


def _make_text_png(path, lines, size=(420, 840)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = Image.new("RGB", size, (245, 247, 250))
    draw = ImageDraw.Draw(img)
    y = 80
    for ln in lines:
        draw.text((40, y), ln, fill=(20, 24, 32))
        y += 60
    img.save(path)


class TestP7TrialAndPostPaywall(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory(prefix="appr_p7_test_")
        self.tmp_dir = self._tmp.name
        store.set_data_dir(os.path.join(self.tmp_dir, "data"))
        os.makedirs(store.APPS_DIR, exist_ok=True)
        self.repos_tmp = os.path.join(self.tmp_dir, "repos")
        os.makedirs(self.repos_tmp, exist_ok=True)
        self._orig_repos_env = os.environ.get("APPR_REPOS_ROOT")
        os.environ["APPR_REPOS_ROOT"] = self.repos_tmp

        store.save_app({
            "bundleId": "com.demo.carhud",
            "trackId": 980001,
            "name": "CarHUD Sync",
            "subtitle": "CarPlay Widgets & OBD",
            "developer": "HUD Labs",
            "category": "Utilities",
            "storeCountry": "us",
            "currency": "USD",
            "iapMin": 6.99,
            "iapMax": 59.99,
            "iaps": [
                {"name": "Weekly Pro", "price": "$6.99", "priceValue": 6.99, "offerName": "hud_weekly_3d", "cycle": "weekly", "trialDays": 3},
                {"name": "Annual Pro", "price": "$39.99", "priceValue": 39.99, "offerName": "hud_annual_3d", "cycle": "annual", "trialDays": 3},
                {"name": "Lifetime Pro", "price": "$59.99", "priceValue": 59.99, "offerName": "hud_lifetime", "cycle": "lifetime"},
            ],
            "storeSnapshots": {
                "us": {"country": "us", "currency": "USD", "iaps": []},
                "jp": {"country": "jp", "currency": "JPY", "iaps": []},
            },
        })
        store.save_reviews("com.demo.carhud", {
            "items": [{"rating": 1, "title": "Paywall locked", "content": "Cannot test without paying", "pains": ["price"], "version": "1.0", "updated": "2026-12-10"}],
            "summary": {"total": 1, "avgRating": 1.0, "painCounts": {"price": 1}, "painLabels": {"price": "定价过高"}},
        })

    def tearDown(self):
        watch_inbox.watcher.stop()
        if self._orig_repos_env is None:
            os.environ.pop("APPR_REPOS_ROOT", None)
        else:
            os.environ["APPR_REPOS_ROOT"] = self._orig_repos_env
        store.set_data_dir(self._orig_data_dir)
        self._tmp.cleanup()

    def _add_frame(self, bid, sid, idx, t, txt, tags, boxes=None):
        sdir = os.path.join(store.sessions_dir(bid), sid)
        fp = os.path.join(sdir, "frames", "%04d.png" % idx)
        tp = os.path.join(sdir, "thumbs", "%04d.jpg" % idx)
        _make_text_png(fp, txt.splitlines()[:5])
        with Image.open(fp) as _im:
            _im.convert("RGB").save(tp, quality=80)
        fr = {
            "idx": idx,
            "file": "frames/%04d.png" % idx,
            "thumb": "thumbs/%04d.jpg" % idx,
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

    def _seed_free_and_trial_sessions(self, bid="com.demo.carhud"):
        # 1. Free 会话：引导 -> 硬付费墙 -> 含升级横幅的设置页
        s_free = store.create_session(bid, "未订阅态 · 硬付费墙", source="device", sub_state="free")
        fid = s_free["id"]
        self._add_frame(bid, fid, 1, 0.0, "Welcome to CarHUD\nContinue", ["onboarding"])
        self._add_frame(bid, fid, 2, 3.0, "Unlock Everything\n$39.99/year\nStart 3-Day Free Trial\nRestore Purchases", ["paywall"])
        self._add_frame(bid, fid, 3, 6.0, "Settings\nUpgrade to Pro\nRestore Purchases", ["settings"], boxes=[
            {"t": "Settings", "x": 0.5, "y": 0.12, "w": 0.4, "h": 0.04},
            {"t": "Upgrade to Pro", "x": 0.5, "y": 0.30, "w": 0.6, "h": 0.05},
        ])
        s_free = capture.refresh_session_chapters(bid, fid)

        # 2. 配对 Trial 会话：购后欢迎 -> 解锁工作台（底部 Tab + 指南 + 二次点数包）-> 极简设置页
        s_trial = store.create_session(bid, "已订阅 Pro 态 · 接力拆解", source="device", sub_state="trial", paired_session_id=fid)
        tid = s_trial["id"]
        self._add_frame(bid, tid, 1, 0.0, "Welcome to Pro\nYou're all set!\nHow to add widget Step 1", ["onboarding"])
        self._add_frame(bid, tid, 2, 4.0, "Cockpit HUD\nLive Speedometer\nAI Co-Pilot\nTop Up Credits\nCockpit\nWidgets\nAI Voice\nSettings", ["home"], boxes=[
            {"t": "Cockpit", "x": 0.15, "y": 0.90, "w": 0.16, "h": 0.04},
            {"t": "Widgets", "x": 0.38, "y": 0.90, "w": 0.16, "h": 0.04},
            {"t": "AI Voice", "x": 0.62, "y": 0.90, "w": 0.16, "h": 0.04},
            {"t": "Settings", "x": 0.85, "y": 0.90, "w": 0.16, "h": 0.04},
        ])
        self._add_frame(bid, tid, 3, 8.0, "Settings\nLanguage\nManage Subscription", ["settings"], boxes=[
            {"t": "Settings", "x": 0.5, "y": 0.12, "w": 0.4, "h": 0.04},
            {"t": "Manage Subscription", "x": 0.5, "y": 0.35, "w": 0.6, "h": 0.05},
        ])
        s_trial = capture.refresh_session_chapters(bid, tid)
        return s_free, s_trial

    def test_01_explorer_handoff_and_paired_session(self):
        exp = explorer.AutoExplorer(allow_permissions=True)
        exp.paywall_waits["paywall|unlock"] = 3
        dec = exp.decide_next_action(
            img=None,
            ocr_text="Unlock Everything\n$39.99/year\nSubscribe",
            ocr_boxes=[{"t": "Subscribe", "x": 0.5, "y": 0.85, "w": 0.7, "h": 0.06}],
            ui_tree={},
            tags=["paywall"],
            page_key="paywall|unlock",
        )
        self.assertEqual(dec["action"], "stop")
        self.assertEqual(dec["stopReason"], "hard_paywall_handoff")

        bid = "com.demo.carhud"
        s_free = store.create_session(bid, "硬付费墙样本", source="device", sub_state="free")
        self._add_frame(bid, s_free["id"], 1, 0.0, "Unlock Everything\n$39.99/year\nSubscribe", ["paywall"])
        capture.refresh_session_chapters(bid, s_free["id"])

        hf = post_paywall.build_handoff_payload(bid, s_free["id"], stop_reason="hard_paywall_handoff")
        self.assertTrue(hf["shouldPrompt"])
        self.assertEqual(hf["freeSessionId"], s_free["id"])
        self.assertEqual(hf["suggestedTrial"]["trialDays"], 3)

        # 补录配对 trial 后不再重复弹窗提醒
        s_tr = store.create_session(bid, "已开试用续录", source="device", sub_state="trial", paired_session_id=s_free["id"])
        self._add_frame(bid, s_tr["id"], 1, 0.0, "Pro Dashboard", ["home"])
        self.assertEqual(s_tr["pairedSessionId"], s_free["id"])
        hf_after = post_paywall.build_handoff_payload(bid, s_free["id"], stop_reason="hard_paywall_handoff")
        self.assertFalse(hf_after["shouldPrompt"])
        self.assertTrue(hf_after["hasExistingTrialSession"])

    @unittest.skipUnless(os.path.exists(capture.HELPER_BIN), "Requires compiled macOS bin/media_helper")
    def test_02_video_import_and_watch_inbox_substate(self):
        bid = "com.demo.carhud"
        img1 = os.path.join(self.tmp_dir, "t1.png")
        img2 = os.path.join(self.tmp_dir, "t2.png")
        _make_text_png(img1, ["Welcome to Pro", "CarHUD Studio"])
        _make_text_png(img2, ["Cockpit Dashboard", "Settings"])

        vid_direct = os.path.join(self.tmp_dir, "direct_trial.mp4")
        subprocess.run([capture.HELPER_BIN, "test-video", vid_direct, "0.6", img1, img2], check=True, capture_output=True)
        sess = capture.import_video_session(bid, vid_direct, name="视频导入试用", sub_state="trial", paired_session_id="free_001")
        self.assertEqual(sess["subState"], "trial")
        self.assertEqual(sess["pairedSessionId"], "free_001")

        # Watch Inbox：文件名含 _trial 自动识别为 trial，未知文件支持 assign_pending 指定 subState
        inbox = os.path.join(self.tmp_dir, "inbox")
        os.makedirs(inbox, exist_ok=True)
        vid_auto = os.path.join(inbox, "CarHUD_Sync_trial_flow.mp4")
        img3 = os.path.join(self.tmp_dir, "t3.png")
        _make_text_png(img3, ["CarHUD Sync Trial Unlocked"])
        subprocess.run([capture.HELPER_BIN, "test-video", vid_auto, "0.6", img3], check=True, capture_output=True)
        rep1 = watch_inbox.scan_once(inbox_path=inbox, check_stability=False)
        self.assertEqual(len(rep1["imported"]), 1)
        self.assertEqual(rep1["imported"][0]["subState"], "trial")

        vid_unknown = os.path.join(inbox, "ScreenRecording_01.mp4")
        img4 = os.path.join(self.tmp_dir, "t4.png")
        _make_text_png(img4, ["Mystery Screen 9988"])
        subprocess.run([capture.HELPER_BIN, "test-video", vid_unknown, "0.6", img4], check=True, capture_output=True)
        rep2 = watch_inbox.scan_once(inbox_path=inbox, check_stability=False)
        self.assertEqual(len(rep2["pendingAdded"]), 1)
        pid = rep2["pendingAdded"][0]["id"]
        assigned = watch_inbox.assign_pending(pid, bid, sub_state="trial")
        self.assertEqual(assigned["session"]["subState"], "trial")

    def test_03_post_paywall_analysis_and_free_vs_trial_diff(self):
        bid = "com.demo.carhud"
        self._seed_free_and_trial_sessions(bid)
        cmp_res = post_paywall.compare_free_vs_trial(bid)
        self.assertTrue(cmp_res["comparable"])
        self.assertTrue(cmp_res["paired"])
        ta = cmp_res["trialAnalysis"]
        self.assertTrue(ta["hasPostPurchaseWelcome"])
        self.assertIsNotNone(ta["timeToFirstValueSec"])
        self.assertIn("Cockpit", ta["navigationTabs"])
        self.assertIn("AI Voice", ta["navigationTabs"])
        self.assertTrue(ta["setupGuidance"]["present"])
        self.assertTrue(ta["settingsAudit"]["cleanSubscribedSettings"])
        self.assertTrue(len(ta["secondaryMonetization"]) >= 1)
        ud = cmp_res["unlockDiff"]
        self.assertTrue(ud["paywallFrictionRemoved"]["hardPaywallUnlocked"])
        self.assertTrue(ud["settingsContrast"]["freeShowsUpgradeBanner"])
        self.assertFalse(ud["settingsContrast"]["trialShowsUpgradeBanner"])
        self.assertTrue(len(cmp_res["takeaways"]) >= 2)

    def test_04_readiness_gate_and_ics_reminder(self):
        bid = "com.demo.carhud"
        # 仅录 free 含硬墙 -> 应报 HARD_PAYWALL_NO_TRIAL (high)
        s_free = store.create_session(bid, "仅未订阅硬墙", source="device", sub_state="free")
        self._add_frame(bid, s_free["id"], 1, 0.0, "Unlock Everything\n$39.99/year\nSubscribe", ["paywall"])
        capture.refresh_session_chapters(bid, s_free["id"])

        rd1 = post_paywall.evaluate_app_readiness(bid)
        codes1 = {w["code"] for w in rd1["warnings"]}
        self.assertIn("HARD_PAYWALL_NO_TRIAL", codes1)
        self.assertFalse(rd1["hasTrialSession"])

        # 登记今日到期试用 -> 触发 TRIAL_CANCEL_URGENT + 验证标准 .ics 文本
        today_str = datetime.date.today().isoformat()
        tr = store.add_trial({
            "bundleId": bid,
            "appName": "CarHUD Sync",
            "planName": "Annual Pro",
            "price": "$39.99",
            "trialDays": 3,
            "startedAt": (datetime.date.today() - datetime.timedelta(days=2)).isoformat(),
            "cancelBy": today_str,
            "linkedSessionId": s_free["id"],
        })
        rd2 = post_paywall.evaluate_app_readiness(bid)
        self.assertIn("TRIAL_CANCEL_URGENT", {w["code"] for w in rd2["warnings"]})

        ics = store.build_trial_ics(tr)
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("BEGIN:VALARM", ics)
        self.assertIn("CarHUD Sync", ics)
        self.assertIn("https://apps.apple.com/account/subscriptions", ics)

        # 补录 trial 并取消试用后应升为 READY
        s_tr = store.create_session(bid, "已录试用", source="device", sub_state="trial")
        self._add_frame(bid, s_tr["id"], 1, 0.0, "Cockpit Workspace", ["home"])
        store.update_app(bid, {"teardown": {"positioning": "已补齐拆解"}})
        store.update_trial(tr["id"], {"status": "cancelled"})
        rd3 = post_paywall.evaluate_app_readiness(bid)
        self.assertEqual(rd3["level"], "READY")
        self.assertGreaterEqual(rd3["score"], 85)

    def test_05_hybrid_monetization_and_p7_blueprint_specs(self):
        bid = "com.demo.carhud"
        self._seed_free_and_trial_sessions(bid)
        bp = blueprints.upsert_blueprint({
            "slug": "demoapp-p7",
            "name": "DemoApp P7",
            "positioning": "AI 智能座舱与 CarPlay 小组件",
            "differentiation": "原生深海钴蓝驾驶舱 + 免费试看模拟器",
            "competitorBundleIds": [bid],
            "monetization": {
                "consumables": [
                    {"productId": "demoapp.ai.credit.1", "referenceName": "1 AI Credit", "price": 0.99, "credits": 1},
                    {"productId": "demoapp.ai.credit.5", "referenceName": "5 AI Credits", "price": 3.99, "credits": 5},
                ],
                "trialGuard": {
                    "freeDailyQuota": 5,
                    "trialBonusCredits": 0,
                    "paidBonusCredits": 3,
                },
            },
        })
        sk = monetization.generate_storekit_config(bp, [store.get_app(bid)])
        ok_sk, errs_sk = monetization.validate_storekit_config(sk)
        self.assertTrue(ok_sk, errs_sk)
        cons_prods = [p for p in (sk.get("products") or []) if p.get("type") == "Consumable"]
        self.assertEqual(len(cons_prods), 2)

        rc = monetization.generate_paywall_remote_config(bp, [store.get_app(bid)])
        ok_rc, errs_rc = monetization.validate_paywall_remote_config(rc)
        self.assertTrue(ok_rc, errs_rc)
        self.assertEqual(len(rc["consumablePacks"]), 2)
        self.assertEqual(rc["trialGuard"]["trialBonusCredits"], 0)
        self.assertEqual(rc["trialGuard"]["paidBonusCredits"], 3)

        # 校验 P7 导出 9 件套：含完备度门禁、付费后实证、ITMS-90626 审查与新 Copy Bank 桶
        res = blueprints.export_blueprint_specs("demoapp-p7", sync_to_repo_slug="demoapp-p7-ios")
        self.assertTrue(res["export"]["valid"])
        self.assertEqual(len(res["export"]["files"]), 9)
        self.assertIn("调研完备度与盲区预警", res["previews"]["prd"])
        self.assertIn("竞品付费后体验与 Free vs Trial 实证", res["previews"]["prd"])
        self.assertIn("SecondaryConsumablePaywall", res["previews"]["stateMachine"])
        self.assertIn("SettingsSubscribed", res["previews"]["stateMachine"])
        self.assertIn("ITMS-90626", res["previews"]["asoChecklist"])
        self.assertIn("ITMS-90183", res["previews"]["asoChecklist"])
        with open(os.path.join(res["export"]["exportDir"], "04_Copy_Bank.json"), encoding="utf-8") as f_cb:
            cb = json.loads(f_cb.read())
        self.assertIn("post_purchase", cb["chapters"])
        self.assertIn("settings_subscribed", cb["chapters"])

    def test_06_mcp_v22_29_tools_and_guardrails(self):
        bid = "com.demo.carhud"
        self._seed_free_and_trial_sessions(bid)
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
            for t in ("get_research_readiness", "get_post_paywall_analysis", "list_trials", "record_trial"):
                self.assertIn(t, t_names)

            # 1. 受控写回 record_trial（新增 + 标记取消）
            r_add = call_rpc(3, "tools/call", {"name": "record_trial", "arguments": {
                "bundle_id": bid,
                "plan_name": "Annual Pro",
                "price": "$39.99",
                "trial_days": 3,
                "note": "MCP 登记试用",
            }})
            self.assertFalse(r_add["result"]["isError"])
            d_add = json.loads(r_add["result"]["content"][0]["text"])
            tid = d_add["trial"]["id"]
            self.assertIn("/reminder.ics", d_add["icsDownloadPath"])

            r_list = call_rpc(4, "tools/call", {"name": "list_trials", "arguments": {"status": "active", "bundle_id": bid}})
            self.assertEqual(json.loads(r_list["result"]["content"][0]["text"])["count"], 1)

            r_upd = call_rpc(5, "tools/call", {"name": "record_trial", "arguments": {
                "trial_id": tid, "status": "cancelled", "note": "已于 Apple 订阅页关闭",
            }})
            self.assertFalse(r_upd["result"]["isError"])
            self.assertEqual(json.loads(r_upd["result"]["content"][0]["text"])["trial"]["status"], "cancelled")

            # 2. 只读完备度与付费后分析工具
            r_rd = call_rpc(6, "tools/call", {"name": "get_research_readiness", "arguments": {"bundle_id": bid}})
            self.assertFalse(r_rd["result"]["isError"])
            self.assertTrue(json.loads(r_rd["result"]["content"][0]["text"])["hasTrialSession"])

            r_pw = call_rpc(7, "tools/call", {"name": "get_post_paywall_analysis", "arguments": {"bundle_id": bid}})
            self.assertFalse(r_pw["result"]["isError"])
            self.assertTrue(json.loads(r_pw["result"]["content"][0]["text"])["comparable"])

            # 3. Resource appr://trials 与审计日志检查
            res_list = call_rpc(8, "resources/list")["result"]["resources"]
            self.assertIn("appr://trials", {r["uri"] for r in res_list})
            res_trials = call_rpc(9, "resources/read", {"uri": "appr://trials"})
            self.assertEqual(len(json.loads(res_trials["result"]["contents"][0]["text"])["trials"]), 1)

            with open(store.mcp_audit_path(), "r", encoding="utf-8") as f:
                audit_lines = f.read().splitlines()
            self.assertGreaterEqual(len(audit_lines), 2)
        finally:
            mcp_server._send = orig_send


if __name__ == "__main__":
    unittest.main()
