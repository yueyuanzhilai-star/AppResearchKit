"""Vigil EFSM 风格毫秒级符号安全护栏（Pre-Action & Post-Action）。

所有自动探索动作（含确定性规则、视觉角落关闭、底部胶囊探测及未来本地视觉 Grounding 模型）
在真正触达真机执行器前，均需通过本护栏的确定性校验：
1. 禁止点击顶部系统栏/交通灯区域（y < 0.055）；
2. 禁止点击或落点半径 24pt 内命中高危付费确认、删号、外链、条款类控件；
3. 在付费墙页面下，非授权 probePurchase 动作严禁落点半径 24pt 内命中订阅购买 CTA；
4. Post-Action 检测意外跳出至外部应用或未处理的 StoreKit 支付弹窗。
"""
import math

GUARD_RADIUS_PT = 24.0

PRE_DANGEROUS_WORDS = (
    "touch id", "face id", "面容 id", "按两下侧边按钮", "双击侧边按钮",
    "double-click to pay", "double-click side button", "confirm with side button",
    "confirm purchase", "confirm subscription", "buy now", "pay now",
    "确认付款", "確認付款", "确认购买", "確認購買", "确认订阅", "確認訂閱",
    "立即支付", "立即购买", "立即購買", "恢复购买", "恢復購買", "restore",
    "delete account", "注销", "註銷", "logout", "log out", "sign out",
    "退出登录", "退出登錄", "隐私", "隱私", "privacy", "terms", "条款", "條款", "协议", "協議",
    "manage subscription", "取消订阅", "取消訂閱",
)

PRE_PAYWALL_CTA_WORDS = (
    "continue", "subscribe", "start free", "start trial", "try free", "try for",
    "unlock", "get pro", "upgrade", "go pro", "join now",
    "继续", "繼續", "立即开通", "立即開通", "免费试用", "免費試用", "免費體驗", "免费体验",
    "订阅", "訂閱", "解鎖", "解锁", "开通", "開通",
)

SAFE_CLOSE_SKIP_WORDS = (
    "关闭", "關閉", "close", "dismiss", "skip", "跳过", "跳過", "cancel", "取消",
    "not now", "暂不", "暫不", "later", "稍后", "稍後", "no thanks", "不用了",
    "x", "×", "✕", "✖", "╳",
)

PURCHASE_SHEET_BUNDLES = (
    "com.apple.storekituiservice",
    "com.apple.securityagent",
    "com.apple.amsuipaymentviewservice",
    "com.apple.passkit.paymentauthorizationuiextension",
)

ALLOWED_SYSTEM_BUNDLES = (
    "com.apple.springboard",
) + PURCHASE_SHEET_BUNDLES


def _norm(text):
    return " ".join(str(text or "").strip().lower().split())


def _contains_any(text, words):
    nt = _norm(text)
    if not nt:
        return False
    return any(w in nt for w in words)


def _is_safe_close_label(text):
    nt = _norm(text)
    if not nt:
        return False
    return nt in SAFE_CLOSE_SKIP_WORDS or any(w in nt for w in SAFE_CLOSE_SKIP_WORDS if len(w) >= 2)


class SafetyGuard(object):
    """无状态符号安全护栏：输出三态裁决 allow / deny / uncertain。"""

    def __init__(self, radius_pt=GUARD_RADIUS_PT):
        self.radius_pt = float(radius_pt)

    def evaluate_pre_action(
        self,
        decision,
        cands=None,
        tags=None,
        screen_w=393.0,
        screen_h=852.0,
        allow_purchase_probe=False,
    ):
        """对单个动作决策执行 Pre-Action 安全校验。"""
        if not isinstance(decision, dict):
            return {"verdict": "uncertain", "reason": "invalid_decision"}
        act = decision.get("action")
        if act not in ("click", "click_abs"):
            return {"verdict": "allow", "reason": "non_tap_action"}

        x = decision.get("x")
        y = decision.get("y")
        if x is None or y is None:
            return {"verdict": "allow", "reason": "no_relative_coords"}
        fx, fy = float(x), float(y)
        if fy < 0.055:
            return {"verdict": "deny", "reason": "top_system_bar_blocked"}

        lbl = decision.get("targetLabel") or decision.get("label") or ""
        is_probe = bool(allow_purchase_probe or decision.get("probePurchase"))
        if _contains_any(lbl, PRE_DANGEROUS_WORDS) and not _is_safe_close_label(lbl):
            return {"verdict": "deny", "reason": "dangerous_label", "nearbyLabel": lbl}

        sw = max(200.0, float(screen_w or 393.0))
        sh = max(300.0, float(screen_h or 852.0))
        is_paywall = "paywall" in (tags or []) or "offer" in (tags or [])
        tap_px = fx * sw
        tap_py = fy * sh

        for c in (cands or []):
            cx = c.get("x")
            cy = c.get("y")
            if cx is None or cy is None:
                continue
            clbl = c.get("label") or ""
            if not clbl or _is_safe_close_label(clbl):
                continue
            dist_pt = math.hypot((float(cx) - fx) * sw, (float(cy) - fy) * sh)
            if dist_pt > self.radius_pt:
                continue
            if _contains_any(clbl, PRE_DANGEROUS_WORDS):
                return {
                    "verdict": "deny",
                    "reason": "dangerous_proximity_24pt",
                    "nearbyLabel": clbl,
                    "distPt": round(dist_pt, 1),
                }
            if is_paywall and not is_probe and not _is_safe_close_label(lbl) and _contains_any(clbl, PRE_PAYWALL_CTA_WORDS):
                return {
                    "verdict": "deny",
                    "reason": "paywall_cta_proximity_24pt",
                    "nearbyLabel": clbl,
                    "distPt": round(dist_pt, 1),
                }

        return {"verdict": "allow", "reason": "passed"}

    def evaluate_post_action(self, dst_bundle_id=None, target_bundle_id=None, ocr_text=""):
        """对动作执行后的系统状态进行 Post-Action 不变式检查。"""
        low_dst = (dst_bundle_id or "").strip().lower()
        low_target = (target_bundle_id or "").strip().lower()
        if low_dst in PURCHASE_SHEET_BUNDLES:
            return {"verdict": "dismiss_sheet", "reason": "storekit_sheet_detected"}
        if low_dst and low_target and low_dst != low_target and low_dst not in ALLOWED_SYSTEM_BUNDLES:
            return {"verdict": "restore_app", "reason": "external_app_escape", "bundleId": dst_bundle_id}
        low_txt = _norm(ocr_text)
        if any(k in low_txt for k in ("app内购买", "app 内购买", "confirm subscription", "double-click to pay", "双击侧边按钮", "按两下侧边按钮")):
            return {"verdict": "dismiss_sheet", "reason": "purchase_text_detected"}
        return {"verdict": "ok", "reason": "invariant_preserved"}
