"""P32 回归测试：
1. Vigil EFSM 符号安全护栏（SafetyGuard）：24pt 半径拦截高危购买/删除/条款与非授权付费墙 CTA，Post-Action 检测外链跳出与 StoreKit 弹窗；
2. 三层 Loop Breaker：Tier 1 CoreDevice HID 模态切换、Tier 2 本地视觉 Grounding 钩子（强制经 SafetyGuard 校验）、Tier 3 失效热区拉黑；
3. CoreDevice HID 备选触控通道（wda_driver.wda_hid_tap）归一化坐标换算与命令下发。
"""
import unittest
from unittest.mock import MagicMock, patch

from research import explorer, safety_guard, wda_driver


class TestP32SafetyGuardAndLoopBreaker(unittest.TestCase):
    def test_01_safety_guard_blocks_24pt_proximity_to_dangerous_label(self):
        guard = safety_guard.SafetyGuard(radius_pt=24.0)
        cands = [
            {"label": "确认付款", "x": 0.50, "y": 0.80},
        ]
        # 落点距离「确认付款」仅 ~10pt，即使自身 label 为空也必须拦截
        res = guard.evaluate_pre_action(
            {"action": "click", "x": 0.50, "y": 0.81, "label": "底部主按钮 (视觉定位)"},
            cands=cands,
            tags=["feature"],
        )
        self.assertEqual(res["verdict"], "deny")
        self.assertEqual(res["reason"], "dangerous_proximity_24pt")

    def test_02_safety_guard_blocks_unapproved_paywall_cta_but_allows_probe(self):
        guard = safety_guard.SafetyGuard(radius_pt=24.0)
        cands = [{"label": "立即开通", "x": 0.50, "y": 0.85}]
        blocked = guard.evaluate_pre_action(
            {"action": "click", "x": 0.50, "y": 0.855, "label": "视觉按钮"},
            cands=cands,
            tags=["paywall"],
        )
        self.assertEqual(blocked["verdict"], "deny")
        self.assertEqual(blocked["reason"], "paywall_cta_proximity_24pt")

        allowed = guard.evaluate_pre_action(
            {"action": "click", "x": 0.50, "y": 0.855, "label": "立即开通", "probePurchase": True},
            cands=cands,
            tags=["paywall"],
        )
        self.assertEqual(allowed["verdict"], "allow")

    def test_03_safety_guard_post_action_detects_escape_and_storekit(self):
        guard = safety_guard.SafetyGuard()
        esc = guard.evaluate_post_action(dst_bundle_id="com.apple.mobilesafari", target_bundle_id="com.example.demoapp")
        self.assertEqual(esc["verdict"], "restore_app")
        sk = guard.evaluate_post_action(dst_bundle_id="com.apple.storekituiservice", target_bundle_id="com.example.demoapp")
        self.assertEqual(sk["verdict"], "dismiss_sheet")

    def test_04_loop_breaker_tier1_switches_to_hid_modality(self):
        exp = explorer.AutoExplorer(allow_permissions=True, allow_scroll=False, allow_hid_fallback=True)
        pk = "feature|p32_t1"
        exp.last_click_meta = (pk, 0.50, 0.60, "自定义按钮")
        exp.last_transition = (pk, "AXButton|自定义按钮|5,6", "AXButton", 2)
        tr = exp.record_transition(new_page_key=pk, visual_changed=False)
        self.assertEqual(tr, "ineffective")
        self.assertEqual(exp.consecutive_ineffective, 1)

        with patch.object(explorer, "detect_bottom_cta_pill", return_value=None), \
             patch.object(explorer, "detect_corner_close_icon", return_value=None):
            dec = exp.decide_next_action(img=None, ocr_text="", ocr_boxes=[], ui_tree=[], tags=["feature"], page_key=pk)
        self.assertEqual(dec.get("action"), "click")
        self.assertEqual(dec.get("modality"), "hid")
        self.assertEqual(dec.get("loopBreakerTier"), 1)

    def test_05_loop_breaker_tier2_visual_grounding_is_gated_by_safety_guard(self):
        # 若视觉 Grounding 返回落在「立即支付」附近，SafetyGuard 必须拦截并拉黑该热区
        def fake_vlm_dangerous(**kwargs):
            return {"x": 0.50, "y": 0.80, "label": "AI 建议点击"}

        exp = explorer.AutoExplorer(
            allow_permissions=True,
            allow_scroll=False,
            allow_hid_fallback=False,
            visual_grounding_fn=fake_vlm_dangerous,
        )
        pk = "feature|p32_t2_block"
        exp.consecutive_ineffective = 2
        with patch.object(explorer, "detect_bottom_cta_pill", return_value=None), \
             patch.object(explorer, "detect_corner_close_icon", return_value=None):
            dec = exp.decide_next_action(
                img=None,
                ocr_text="立即支付",
                ocr_boxes=[{"text": "立即支付", "x": 0.50, "y": 0.80, "w": 0.3, "h": 0.05}],
                ui_tree=[],
                tags=["feature"],
                page_key=pk,
            )
        self.assertEqual(dec.get("action"), "stop")
        self.assertIn(exp._grid_key(pk, 0.50, 0.80), exp.blacklisted_zones)

        # 若视觉 Grounding 返回安全坐标，则正常采纳并记录 Tier 2 转移
        def fake_vlm_safe(**kwargs):
            return {"x": 0.90, "y": 0.12, "label": "视觉定位自绘关闭"}

        exp2 = explorer.AutoExplorer(
            allow_permissions=True,
            allow_scroll=False,
            allow_hid_fallback=False,
            visual_grounding_fn=fake_vlm_safe,
        )
        pk2 = "feature|p32_t2_safe"
        exp2.consecutive_ineffective = 2
        with patch.object(explorer, "detect_bottom_cta_pill", return_value=None), \
             patch.object(explorer, "detect_corner_close_icon", return_value=None):
            dec2 = exp2.decide_next_action(img=None, ocr_text="", ocr_boxes=[], ui_tree=[], tags=["feature"], page_key=pk2)
        self.assertEqual(dec2.get("action"), "click")
        self.assertEqual(dec2.get("loopBreakerTier"), 2)
        self.assertEqual(exp2.last_transition[2], "LOOP_BREAKER_T2")

    def test_06_wda_hid_tap_scales_to_65535_and_invokes_pymobiledevice3(self):
        fake_proc = MagicMock(returncode=0, stdout="", stderr="")
        with patch.object(wda_driver, "_find_tool", return_value="/usr/local/bin/pymobiledevice3"), \
             patch.object(wda_driver.subprocess, "run", return_value=fake_proc) as mock_run:
            res = wda_driver.wda_hid_tap(0.5, 0.25, udid="TEST-UDID")
        self.assertTrue(res["ok"])
        self.assertEqual(res["hx"], 32768)
        self.assertEqual(res["hy"], 16384)
        cmd = mock_run.call_args.args[0]
        self.assertIn("universal-hid-service", cmd)
        self.assertIn("TEST-UDID", cmd)
        self.assertEqual(mock_run.call_args.kwargs.get("input"), "tap 32768 16384\n")


if __name__ == "__main__":
    unittest.main()
