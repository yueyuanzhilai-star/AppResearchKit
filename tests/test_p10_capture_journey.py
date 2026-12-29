"""P10 采集台全链路双阶段节点（试用前 / 订阅后）自动化测试套件。

严格隔离临时 DATA_DIR，零污染真实资料库；覆盖：
1. 双阶段 12 节点规格与 checkpoint 归一化
2. _save_processed_frame 写入 checkpoint + chapters.analyze_session 章节保护
3. Capturer.snap() 零参向后兼容与带 checkpoint 打点入队
4. build_app_journey 双阶段进度聚合、阶段切换推荐与零写盘保证
5. build_handoff_payload 任意未订阅流程结束后允许接力切换至试用态
6. store.update_frame 支持 checkpoint 字段及 MCP v2.2.0 / 29 工具红线回归
"""
import os
import tempfile
import unittest

from PIL import Image

from research import capture, chapters, mcp_server, post_paywall, store


def _make_img(color=(240, 244, 250), size=(360, 720)):
    return Image.new("RGB", size, color)


class TestP10CaptureJourney(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory(prefix="appr_p10_test_")
        self.tmp_dir = self._tmp.name
        store.set_data_dir(os.path.join(self.tmp_dir, "data"))
        os.makedirs(store.APPS_DIR, exist_ok=True)
        store.save_app({
            "bundleId": "com.demo.journey",
            "trackId": 990010,
            "name": "Journey Demo",
            "subtitle": "Dual-Phase Capture Test",
            "developer": "Demo Labs",
            "category": "Productivity",
            "storeCountry": "us",
            "currency": "USD",
            "iaps": [
                {"name": "Annual Pro", "price": "$39.99", "priceValue": 39.99, "cycle": "annual", "trialDays": 7},
            ],
        })

    def tearDown(self):
        store.set_data_dir(self._orig_data_dir)
        self._tmp.cleanup()

    def _snapshot_tree(self, root_dir):
        snap = {}
        for dirpath, _, filenames in os.walk(root_dir):
            for fn in filenames:
                fp = os.path.join(dirpath, fn)
                st = os.stat(fp)
                snap[os.path.relpath(fp, root_dir)] = (st.st_size, st.st_mtime_ns)
        return snap

    def test_01_journey_node_specs_and_normalize_checkpoint(self):
        specs = post_paywall.JOURNEY_NODE_SPECS
        self.assertEqual(len(specs), 15)
        pre = [n for n in specs if n["phase"] == "pre_sub"]
        post = [n for n in specs if n["phase"] == "post_sub"]
        self.assertEqual(len(pre), 9)
        self.assertEqual(len(post), 6)
        pre_ids = {n["id"] for n in pre}
        self.assertTrue({"free_home", "free_feature", "inapp_paywall"}.issubset(pre_ids))
        valid_ch = {c["id"] for c in chapters.CHAPTER_TYPES}
        valid_tags = {t["id"] for t in store.TAGS}
        for n in specs:
            self.assertIn(n["chapterType"], valid_ch)
            self.assertIn(n["id"], post_paywall.JOURNEY_NODE_MAP)
            for t in n["defaultTags"]:
                self.assertIn(t, valid_tags)

        # 预设节点 + 自定义备注 + 过滤非法标签
        cp = post_paywall.normalize_checkpoint(
            {"node": "paywall", "note": "首堵年付墙", "tags": ["paywall", "not_a_real_tag", "offer"]},
            sub_state="free",
        )
        self.assertIsNotNone(cp)
        self.assertEqual(cp["node"], "paywall")
        self.assertEqual(cp["phase"], "pre_sub")
        self.assertEqual(cp["chapterType"], "paywall")
        self.assertEqual(cp["note"], "首堵年付墙")
        self.assertIn("paywall", cp["tags"])
        self.assertIn("offer", cp["tags"])
        self.assertNotIn("not_a_real_tag", cp["tags"])

        # 无效输入返回 None
        self.assertIsNone(post_paywall.normalize_checkpoint(None, sub_state="free"))
        self.assertIsNone(post_paywall.normalize_checkpoint({}, sub_state="free"))

        # 自定义标签按 sub_state 自动归属阶段
        cp_custom = post_paywall.normalize_checkpoint({"label": "自定义会员中心"}, sub_state="trial")
        self.assertEqual(cp_custom["phase"], "post_sub")
        self.assertEqual(cp_custom["label"], "自定义会员中心")

    def test_02_save_frame_checkpoint_and_chapter_protection(self):
        bid = "com.demo.journey"
        sess = store.create_session(bid, "未订阅全链路", source="device", sub_state="free")
        sid = sess["id"]

        # 帧 1：无 checkpoint（普通首页）
        fr1 = capture._save_processed_frame(
            bid, sid, _make_img((240, 240, 240)), 0.0,
            manual=False, crop_bezel=False, trigger="auto",
        )[0]
        store.update_frame(bid, sid, fr1["idx"], {"ocrText": "Dashboard Overview"})

        # 帧 2：显式打点为 quiz（即便夹在两个首页之间，也应保持 quiz 章节不被 Pass 2/平滑覆盖）
        cp_quiz = post_paywall.normalize_checkpoint({"node": "quiz", "note": "第2步身高体重"}, sub_state="free")
        fr2 = capture._save_processed_frame(
            bid, sid, _make_img((220, 230, 245)), 3.0,
            manual=True, crop_bezel=False, trigger="checkpoint", checkpoint=cp_quiz,
        )[0]
        store.update_frame(bid, sid, fr2["idx"], {"ocrText": "Dashboard Overview"})

        # 帧 3：无 checkpoint（普通首页）
        fr3 = capture._save_processed_frame(
            bid, sid, _make_img((240, 240, 240)), 6.0,
            manual=False, crop_bezel=False, trigger="auto",
        )[0]
        store.update_frame(bid, sid, fr3["idx"], {"ocrText": "Dashboard Overview"})

        self.assertEqual(fr2["trigger"], "checkpoint")
        self.assertEqual(fr2["checkpoint"]["node"], "quiz")
        self.assertEqual(fr2["note"], "第2步身高体重")
        self.assertEqual(fr2["chapterType"], "quiz")

        updated = capture.refresh_session_chapters(bid, sid)
        fmap = {f["idx"]: f for f in updated["frames"]}
        self.assertEqual(fmap[fr2["idx"]]["chapterType"], "quiz")
        self.assertEqual(fmap[fr2["idx"]]["checkpoint"]["node"], "quiz")

        # store.update_frame 允许更新 checkpoint 字段
        cp_pw = post_paywall.normalize_checkpoint({"node": "paywall"}, sub_state="free")
        patched = store.update_frame(bid, sid, fr3["idx"], {"checkpoint": cp_pw})
        self.assertEqual(patched["checkpoint"]["node"], "paywall")

    def test_03_capturer_snap_backward_compat_and_checkpoint_queue(self):
        cap = capture.Capturer()
        self.assertEqual(cap.state["coveredNodes"], [])
        self.assertIsNone(cap.state["lastCheckpoint"])

        # 旧版无参 snap() 保持兼容
        res_plain = cap.snap()
        self.assertIsNone(res_plain)
        self.assertTrue(cap._force.is_set())
        self.assertIsNone(cap._pending_checkpoint)

        # 带 checkpoint 的 snap() 正确归一化并入队
        cap.state["subState"] = "trial"
        res_cp = cap.snap({"node": "feature", "note": "AI 语音对话"})
        self.assertIsNotNone(res_cp)
        self.assertEqual(res_cp["node"], "feature")
        self.assertEqual(res_cp["phase"], "post_sub")
        self.assertEqual(cap._pending_checkpoint["node"], "feature")
        self.assertEqual(cap._pending_checkpoint["note"], "AI 语音对话")

    def test_04_build_app_journey_dual_phase_and_zero_disk_write(self):
        bid = "com.demo.journey"
        # 阶段 0：尚未录制 -> 推荐从 pre_sub 开始
        j0 = post_paywall.build_app_journey(bid)
        self.assertEqual(j0["totalCovered"], 0)
        self.assertEqual(j0["totalNodes"], 15)
        self.assertEqual(j0["nextRecommendation"]["phase"], "pre_sub")

        # 阶段 1：录制未订阅会话（覆盖 splash + paywall）
        s_free = store.create_session(bid, "未订阅态 · 启动到付费墙", source="device", sub_state="free")
        capture._save_processed_frame(
            bid, s_free["id"], _make_img((245, 245, 245)), 0.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "splash"}, sub_state="free"),
        )
        capture._save_processed_frame(
            bid, s_free["id"], _make_img((235, 235, 245)), 5.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "paywall"}, sub_state="free"),
        )
        capture.refresh_session_chapters(bid, s_free["id"])

        j1 = post_paywall.build_app_journey(bid)
        self.assertEqual(j1["phases"]["pre_sub"]["coveredCount"], 2)
        self.assertEqual(j1["phases"]["post_sub"]["coveredCount"], 0)
        self.assertEqual(j1["latestFreeSessionId"], s_free["id"])
        self.assertEqual(j1["nextRecommendation"]["phase"], "post_sub")
        self.assertEqual(j1["nextRecommendation"]["pairedSessionId"], s_free["id"])

        # 阶段 2：补录订阅后会话（覆盖 post_purchase + home + feature + setup_retention + settings + secondary_cancel）
        s_trial = store.create_session(
            bid, "试用态 · 购后全节点", source="device", sub_state="trial", paired_session_id=s_free["id"],
        )
        for i, node_id in enumerate(("post_purchase", "home", "feature", "setup_retention", "settings", "secondary_cancel"), 1):
            capture._save_processed_frame(
                bid, s_trial["id"], _make_img((200 + i * 5, 220, 240)), float(i * 2),
                manual=True, crop_bezel=False, trigger="checkpoint",
                checkpoint=post_paywall.normalize_checkpoint({"node": node_id}, sub_state="trial"),
            )
        capture.refresh_session_chapters(bid, s_trial["id"])

        # 严格校验 build_app_journey 零写盘
        before = self._snapshot_tree(store.DATA_DIR)
        j2 = post_paywall.build_app_journey(bid)
        after = self._snapshot_tree(store.DATA_DIR)
        self.assertEqual(before, after, "build_app_journey 必须严格只读零写盘")
        self.assertEqual(j2["phases"]["post_sub"]["coveredCount"], 6)
        self.assertEqual(j2["latestPostSessionId"], s_trial["id"])
        self.assertEqual(j2["totalCovered"], 8)
        # 未订阅阶段还缺 4 节点 -> 推荐补齐 pre_sub
        self.assertEqual(j2["nextRecommendation"]["phase"], "pre_sub")

        # 补齐未订阅剩余 7 节点（含关墙后的免费首页、未付费功能权限；二次付费墙通过时序自动命中）-> 推荐 done
        for i, node_id in enumerate(("value_prop", "quiz", "permission", "exit_offer", "free_home", "free_feature"), 3):
            capture._save_processed_frame(
                bid, s_free["id"], _make_img((210, 210 + i * 3, 230)), float(i * 3),
                manual=True, crop_bezel=False, trigger="checkpoint",
                checkpoint=post_paywall.normalize_checkpoint({"node": node_id}, sub_state="free"),
            )
        # 模拟进入免费首页/功能后再次弹出付费墙（不传 checkpoint，验证时序自动归为 inapp_paywall）
        fr_pw2 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((245, 225, 225)), 30.0,
            manual=True, crop_bezel=False, trigger="manual",
        )[0]
        store.update_frame(bid, s_free["id"], fr_pw2["idx"], {"tags": ["paywall"], "placement": "feature_gate"})
        capture.refresh_session_chapters(bid, s_free["id"])
        j3 = post_paywall.build_app_journey(bid)
        self.assertEqual(j3["phases"]["pre_sub"]["coveredCount"], 9)
        self.assertEqual(j3["totalCovered"], 15)
        self.assertEqual(j3["nextRecommendation"]["phase"], "done")

    def test_05_handoff_payload_supports_manual_free_stop(self):
        bid = "com.demo.journey"
        s_free = store.create_session(bid, "未订阅手动停止", source="device", sub_state="free")
        capture._save_processed_frame(
            bid, s_free["id"], _make_img((240, 240, 240)), 0.0,
            manual=True, crop_bezel=False, trigger="manual",
        )
        capture.refresh_session_chapters(bid, s_free["id"])

        hf = post_paywall.build_handoff_payload(bid, s_free["id"], stop_reason="")
        self.assertEqual(hf["subState"], "free")
        self.assertTrue(hf["canSwitchToTrial"])
        self.assertFalse(hf["shouldPrompt"])  # 无付费墙且非硬墙停止，不破坏旧逻辑
        self.assertEqual(hf["freeSessionId"], s_free["id"])

        # 补录含帧的 trial 后 canSwitchToTrial 变为 False
        s_tr = store.create_session(bid, "试用已补录", source="device", sub_state="trial", paired_session_id=s_free["id"])
        capture._save_processed_frame(
            bid, s_tr["id"], _make_img((230, 240, 250)), 0.0,
            manual=True, crop_bezel=False, trigger="manual",
        )
        hf2 = post_paywall.build_handoff_payload(bid, s_free["id"], stop_reason="")
        self.assertTrue(hf2["canSwitchToTrial"])
        self.assertTrue(hf2["hasExistingTrialSession"])
        self.assertFalse(hf2["shouldPrompt"])

    def test_06_mcp_v22_invariants_intact(self):
        sent = []
        orig_send = mcp_server._send
        mcp_server._send = lambda obj: sent.append(obj)
        try:
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
            self.assertEqual(sent[-1]["result"]["serverInfo"]["version"], "2.2.0")
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            tools = sent[-1]["result"]["tools"]
            self.assertEqual(len(tools), 29)
            self.assertFalse(any(t["name"].startswith("delete_") for t in tools))
        finally:
            mcp_server._send = orig_send

    def test_07_permission_auto_allow_and_timing_perception(self):
        from research import explorer
        # 1. AutoExplorer 默认开启 allow_permissions=True，遇到系统/覆层权限弹窗自动点「允许」不卡壳
        exp = explorer.AutoExplorer()
        self.assertTrue(exp.allow_permissions)
        dec_sys = exp.decide_next_action(
            img=None,
            ocr_text="“DemoApp”想要给您发送通知",
            ocr_boxes=[],
            ui_tree={
                "systemDialog": {
                    "bundleId": "com.apple.usernotificationcenter",
                    "buttons": [
                        {"label": "不允许", "absX": 300, "absY": 420},
                        {"label": "允许", "absX": 460, "absY": 420},
                    ],
                },
            },
            tags=[],
            page_key="perm_sys",
        )
        self.assertEqual(dec_sys["action"], "click_abs")
        self.assertIn("允许", dec_sys["label"])

        # 未打 permission 标签但 OCR 含权限提示句时也能自动识别并点 Allow
        dec_ocr = exp.decide_next_action(
            img=None,
            ocr_text="Allow DemoApp to track your activity across other companies' apps and websites?",
            ocr_boxes=[
                {"t": "Ask App Not to Track", "x": 0.5, "y": 0.55, "w": 0.6, "h": 0.05},
                {"t": "Allow", "x": 0.5, "y": 0.63, "w": 0.6, "h": 0.05},
            ],
            ui_tree={},
            tags=[],
            page_key="perm_att",
        )
        self.assertEqual(dec_ocr["action"], "click")
        self.assertEqual(dec_ocr["label"], "Allow")

        # 2. 权限弹出时机感知：区分冷启动即弹（高风险）vs 进 App 按需弹出（低摩擦）
        bid = "com.demo.journey"
        s_free = store.create_session(bid, "未订阅权限时机样本", source="device", sub_state="free")
        f1 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((245, 245, 245)), 1.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "permission", "note": "冷启动 ATT"}, sub_state="free"),
        )[0]
        store.update_frame(bid, s_free["id"], f1["idx"], {"ocrText": "Allow DemoApp to track your activity"})
        capture._save_processed_frame(
            bid, s_free["id"], _make_img((235, 235, 245)), 6.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "paywall"}, sub_state="free"),
        )
        capture._save_processed_frame(
            bid, s_free["id"], _make_img((225, 240, 235)), 12.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "free_home"}, sub_state="free"),
        )
        f4 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((225, 235, 250)), 18.0,
            manual=True, crop_bezel=False, trigger="manual",
        )[0]
        store.update_frame(bid, s_free["id"], f4["idx"], {"ocrText": "DemoApp 想要访问您的相机", "tags": ["permission"]})
        capture.refresh_session_chapters(bid, s_free["id"])

        j = post_paywall.build_app_journey(bid)
        pt = j["permissionTimeline"]
        self.assertEqual(pt["count"], 2)
        self.assertEqual(pt["events"][0]["permType"], "ATT 跟踪")
        self.assertEqual(pt["events"][0]["stage"], "before_onboarding")
        self.assertEqual(pt["events"][0]["risk"], "high")
        self.assertTrue(pt["events"][0]["beforeFirstPaywall"])
        self.assertEqual(pt["events"][1]["permType"], "相机")
        self.assertEqual(pt["events"][1]["stage"], "after_paywall_inapp")
        self.assertEqual(pt["events"][1]["risk"], "low")


if __name__ == "__main__":
    unittest.main()
