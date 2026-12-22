"""P11 核心拆解引擎升级自动化测试套件。

严格隔离临时 DATA_DIR，零污染真实资料库；覆盖：
1. 8 维结构化拆解字段（含权限弹出时机与免费权限边界）持久化
2. teardown_engine.build_app_teardown_brief：摩擦体检、权限时机、免费/付费权限边界、多堵付费墙降价对比与严格零写盘
3. 证据驱动一键生成 8 维拆解初稿（带 #帧号 引用）与 Markdown 报告增强
4. MCP v2.2.0 / 29 工具红线不变
"""
import os
import tempfile
import unittest

from PIL import Image

from research import capture, mcp_server, post_paywall, store, teardown_engine


def _make_img(color=(240, 244, 250), size=(360, 720)):
    return Image.new("RGB", size, color)


class TestP11TeardownUpgrade(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory(prefix="appr_p11_test_")
        self.tmp_dir = self._tmp.name
        store.set_data_dir(os.path.join(self.tmp_dir, "data"))
        os.makedirs(store.APPS_DIR, exist_ok=True)
        store.save_app({
            "bundleId": "com.demo.teardown",
            "trackId": 990011,
            "name": "Teardown Pro",
            "subtitle": "AI Photo & Video Studio",
            "developer": "Studio Labs",
            "category": "Photo & Video",
            "rating": 4.7,
            "ratingCount": 12400,
            "storeCountry": "us",
            "currency": "USD",
            "iaps": [
                {"name": "Weekly Pro", "price": "$6.99", "priceValue": 6.99, "cycle": "weekly", "trialDays": 3},
                {"name": "Annual Pro", "price": "$39.99", "priceValue": 39.99, "cycle": "annual", "trialDays": 7},
            ],
        })
        store.save_reviews("com.demo.teardown", {
            "country": "us",
            "items": [
                {"rating": 1, "title": "Too expensive", "content": "Paywall pops up everywhere", "pains": ["price"], "version": "2.0", "updated": "2026-12-10"},
            ],
            "summary": {"total": 1, "avgRating": 1.0, "painCounts": {"price": 1}, "painLabels": {"price": "定价过高"}},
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

    def test_01_teardown_fields_8_dims_and_persist(self):
        ids = [f["id"] for f in store.TEARDOWN_FIELDS]
        self.assertEqual(len(ids), 8)
        self.assertIn("permissionFriction", ids)
        self.assertIn("entitlementGates", ids)

        store.update_app("com.demo.teardown", {
            "teardown": {
                "permissionFriction": "第 1 步冷启动弹 ATT",
                "entitlementGates": "免费版限制每日 3 次导出",
            },
        })
        app = store.get_app("com.demo.teardown")
        self.assertEqual(app["teardown"]["permissionFriction"], "第 1 步冷启动弹 ATT")
        self.assertEqual(app["teardown"]["entitlementGates"], "免费版限制每日 3 次导出")

    def test_02_build_app_teardown_brief_and_zero_disk_write(self):
        bid = "com.demo.teardown"
        s_free = store.create_session(bid, "未订阅全链路", source="device", sub_state="free")
        # 1. 冷启动 ATT 权限
        f1 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((240, 240, 245)), 1.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "permission"}, sub_state="free"),
        )[0]
        store.update_frame(bid, s_free["id"], f1["idx"], {"ocrText": "Allow Teardown Pro to track your activity"})
        # 2. 首堵付费墙 ($39.99)
        f2 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((230, 235, 245)), 5.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "paywall"}, sub_state="free"),
        )[0]
        store.update_frame(bid, s_free["id"], f2["idx"], {"ocrText": "Unlock Everything\n$39.99/year\nStart 7-Day Free Trial"})
        # 3. 关墙挽留 ($19.99 50% OFF)
        f3 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((245, 235, 235)), 9.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "exit_offer"}, sub_state="free"),
        )[0]
        store.update_frame(bid, s_free["id"], f3["idx"], {"ocrText": "Wait! 50% OFF Special Offer\n$19.99/year"})
        # 4. 关墙后免费首页 + 水印/额度限制
        f4 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((235, 245, 235)), 14.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "free_home", "note": "免费首页带升级横幅"}, sub_state="free"),
        )[0]
        store.update_frame(bid, s_free["id"], f4["idx"], {"ocrText": "Home\nDaily Limit: 2 exports\nWatermark removed in Pro"})
        # 5. App 内二次弹墙
        f5 = capture._save_processed_frame(
            bid, s_free["id"], _make_img((245, 225, 240)), 20.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "inapp_paywall", "note": "点高清导出弹二次墙"}, sub_state="free"),
        )[0]
        store.update_frame(bid, s_free["id"], f5["idx"], {"ocrText": "Export 4K Pro Only\n$29.99/year"})
        capture.refresh_session_chapters(bid, s_free["id"])

        # 订阅后流程
        s_tr = store.create_session(bid, "试用解锁态", source="device", sub_state="trial", paired_session_id=s_free["id"])
        ft1 = capture._save_processed_frame(
            bid, s_tr["id"], _make_img((220, 240, 245)), 2.0,
            manual=True, crop_bezel=False, trigger="checkpoint",
            checkpoint=post_paywall.normalize_checkpoint({"node": "feature", "note": "解锁 4K 无水印导出"}, sub_state="trial"),
        )[0]
        store.update_frame(bid, s_tr["id"], ft1["idx"], {"ocrText": "4K Studio Export Unlocked"})
        capture.refresh_session_chapters(bid, s_tr["id"])

        # 严格校验只读零写盘
        before = self._snapshot_tree(store.DATA_DIR)
        br = teardown_engine.build_app_teardown_brief(bid)
        after = self._snapshot_tree(store.DATA_DIR)
        self.assertEqual(before, after, "build_app_teardown_brief 必须严格只读零写盘")

        # 摩擦体检与权限时机
        fr = br["frictionAudit"]
        self.assertEqual(fr["permissionTimeline"]["count"], 1)
        self.assertEqual(fr["permissionTimeline"]["events"][0]["permType"], "ATT 跟踪")
        self.assertEqual(fr["permissionTimeline"]["events"][0]["risk"], "high")
        self.assertTrue(len(fr["timeline"]) >= 4)

        # 免费权限边界
        ent = br["entitlementMatrix"]
        self.assertTrue(ent["hasFreeInApp"])
        self.assertTrue(ent["hasPostSub"])
        self.assertTrue(len(ent["freeLimits"]) >= 1)

        # 多堵付费墙对比（检测到降价）
        pwc = br["paywallComparison"]
        self.assertEqual(pwc["count"], 3)
        self.assertTrue(pwc["hasExitOffer"])
        self.assertTrue(pwc["hasSecondaryPaywall"])
        self.assertTrue(pwc["priceDropDetected"])

        # 一键拆解初稿 8 维齐全且带 #帧号 实证
        draft = br["draftTeardown"]
        self.assertEqual(len(draft), 8)
        self.assertIn("ATT 跟踪", draft["permissionFriction"])
        self.assertIn("#", draft["entitlementGates"])
        self.assertIn("定价过高", draft["opportunities"])

        # Markdown 报告包含权限弹出时机与多堵付费墙分布
        md = store.export_app_markdown(bid)
        self.assertIn("权限弹出时机", md)
        self.assertIn("多堵付费墙分布", md)

    def test_03_mcp_v22_invariants_intact(self):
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


if __name__ == "__main__":
    unittest.main()
