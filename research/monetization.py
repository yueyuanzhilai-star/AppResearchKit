"""变现工程引擎（100% 本地离线，Python 3.9 兼容）：
1. 7 类付费墙触发位（Placement）自动推断与人工覆写支持；
2. Paywall 版式骨架解构（Hero / 卖点 / 社会认同 / SKU 卡片 / Trial Toggle / CTA / 关闭按钮方位 / Legal）；
3. 跨竞品 Placement 多付费墙触发矩阵聚合；
4. Xcode StoreKit 2 (.storekit v4 JSON) 与 SwiftUI + Cloudflare Workers 远程配置生成与结构校验。
"""
import copy
import re
import uuid

from . import appstore, pricing, store

_PRICE_RE = re.compile(
    r"(?:[$＄¥￥€£]|rmb|usd|hk\$|nt\$|us\$)?\s*\d+(?:[.,]\d{1,2})?(?:\s*(?:元|円|円/月|円/年|rmb|usd))?",
    re.I,
)
_STRICT_PRICE_RE = re.compile(
    r"((?:[$＄¥￥€£]|rmb|usd|hk\$|nt\$|us\$)\s*\d+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?\s*(?:元|円|rmb|usd))",
    re.I,
)
_STATUS_BAR_RE = re.compile(r"^(\d{1,2}:\d{2}|100%?|\d{1,2}%|5g|4g|lte|wifi|wi-fi)$", re.I)

_QUOTA_WORDS = (
    "limit reached", "daily limit", "out of", "no more", "free uses", "quota",
    "credits left", "remaining uses", "upgrade to continue",
    "次数已用完", "次數已用完", "额度已用完", "額度已用完", "已达上限", "已達上限", "今日免费次数",
    "上限に達", "回数制限", "残り0", "無料回数",
)
_CLOSE_TEXT_TOKENS = {
    "×", "✕", "✖", "x", "close", "skip", "later", "not now", "no thanks",
    "maybe later", "跳过", "跳過", "关闭", "關閉", "暂不", "暫不", "閉じる", "スキップ",
}
_CTA_WORDS = (
    "continue", "start free", "start my", "start trial", "try for free", "try free",
    "subscribe", "unlock", "get pro", "get premium", "claim", "redeem", "activate",
    "继续", "繼續", "立即开通", "立即開通", "免费试用", "免費試用", "立即解锁", "立即解鎖", "订阅", "訂閱",
    "続ける", "無料で試す", "登録", "次へ",
)
_TRIAL_TOGGLE_WORDS = (
    "free trial enabled", "enable free trial", "not sure yet", "want a free trial",
    "turn on free trial", "free trial available",
    "开启免费试用", "開啟免費試用", "试用开关", "試用開關", "無料トライアル",
)
_SOCIAL_PROOF_WORDS = (
    "★", "⭐", "reviews", "review", "rating", "million", "users", "downloads",
    "trusted by", "chosen by", "#1", "top rated", "editors' choice",
    "用户选择", "用戶選擇", "好评", "好評", "万用户", "萬用戶", "百万", "百萬", "評価", "レビュー",
)
_LEGAL_KEYWORDS = (
    ("restore", ("restore", "恢复购买", "恢復購買", "購入を復元")),
    ("terms", ("terms", "服务条款", "服務條款", "使用条款", "利用規約")),
    ("privacy", ("privacy", "隐私政策", "隱私政策", "プライバシー")),
    ("auto_renew", ("auto-renew", "autorenew", "renews automatically", "自动续费", "自動續費", "自動更新")),
    ("cancel_anytime", ("cancel anytime", "随时取消", "隨時取消", "いつでもキャンセル")),
)
_BADGE_WORDS = (
    "best value", "most popular", "popular", "recommended", "save ", "% off",
    "最划算", "最受欢迎", "最受歡迎", "推荐", "推薦", "立省", "折", "人気", "お得",
)
_CYCLE_HINTS = (
    ("weekly", ("weekly", "/week", "/wk", "per week", "周", "週", "週間")),
    ("monthly", ("monthly", "/month", "/mo", "per month", "月", "ヶ月", "か月")),
    ("quarterly", ("quarterly", "3 month", "3 months", "季")),
    ("semiannual", ("semiannual", "6 month", "6 months", "半年")),
    ("annual", ("annual", "yearly", "/year", "/yr", "per year", "年", "年間")),
    ("lifetime", ("lifetime", "forever", "one-time", "one time", "终身", "終身", "买断", "買斷", "永久", "買い切り")),
    ("consumable", ("credits", "credit pack", "coins", "tokens", "gems", "top up", "top-up", "点数", "點數", "金币", "金幣", "额度包", "充值", "消耗包")),
)

_STOREKIT_PERIOD_MAP = {
    "weekly": "P1W",
    "monthly": "P1M",
    "quarterly": "P3M",
    "semiannual": "P6M",
    "annual": "P1Y",
}
_VALID_STOREKIT_PERIODS = {"P1W", "P1M", "P2M", "P3M", "P6M", "P1Y"}
_VALID_INTRO_PERIODS = {"P3D", "P1W", "P2W", "P1M", "P2M", "P3M", "P6M", "P1Y"}
_SECONDARY_PACK_WORDS = (
    "credits", "credit pack", "top up", "top-up", "coins", "tokens",
    "点数包", "點數包", "额度包", "額度包", "充值", "加购", "加購", "消耗包",
)


def _contains_any(text_lower, keywords):
    return any(k in text_lower for k in keywords)


def _norm_boxes(frame):
    """返回标准化坐标框列表，每项含 t, x, y, w, h（0~1 归一化）。"""
    raw = (frame or {}).get("ocrBoxes") or []
    out = []
    for b in raw:
        if not isinstance(b, dict):
            continue
        txt = str(b.get("t") if b.get("t") is not None else (b.get("text") or "")).strip()
        if not txt:
            continue
        try:
            x = float(b.get("x") or 0.0)
            y = float(b.get("y") or 0.0)
            w = float(b.get("w") or 0.0)
            h = float(b.get("h") or 0.0)
        except (TypeError, ValueError):
            continue
        out.append({"t": txt, "x": x, "y": y, "w": w, "h": h})
    if out:
        out.sort(key=lambda item: (round(item["y"], 2), round(item["x"], 2)))
        return out
    lines = [ln.strip() for ln in ((frame or {}).get("ocrText") or "").splitlines() if ln.strip()]
    if not lines:
        return []
    n = max(1, len(lines))
    for i, ln in enumerate(lines):
        y = round(0.08 + 0.84 * (i / float(max(1, n - 1))) if n > 1 else 0.5, 3)
        out.append({"t": ln, "x": 0.5, "y": y, "w": 0.6, "h": 0.03, "_synthetic": True})
    return out


def infer_frame_placement(frame, idx_pos, total_frames, prev_frames, session_meta=None):
    """为变现相关帧推断 7 类 Placement；非变现页返回空串。尊重人工 manualPlacement。"""
    if not frame:
        return ""
    if frame.get("manualPlacement") and (frame.get("placement") or "") in store.PLACEMENT_IDS:
        return frame.get("placement")

    ct = (frame.get("chapterType") or "").strip()
    tags = frame.get("tags") or []
    pats = frame.get("patterns") or []
    raw_text = (frame.get("ocrText") or "").strip()
    t = raw_text.lower()

    has_price = bool(_STRICT_PRICE_RE.search(t))
    has_sub_word = _contains_any(t, (
        "subscribe", "free trial", "restore", "auto-renew", "cancel anytime",
        "订阅", "訂閱", "免费试用", "免費試用", "开通会员", "開通會員", "恢复购买",
        "無料トライアル", "サブスク",
    ))
    has_pack_word = _contains_any(t, _SECONDARY_PACK_WORDS)

    is_monetize = (
        ct in ("paywall", "exit_offer", "cancel_flow")
        or ("paywall" in tags)
        or ("offer" in tags and (has_price or has_sub_word or "exit_discount" in pats))
        or (ct not in ("home", "settings", "permission") and ((has_price and (has_sub_word or has_pack_word)) or any(
            p in pats for p in ("trial_timeline", "free_trial_toggle", "weekly_trap", "exit_discount")
        )))
        or (ct in ("home", "feature") and has_price and has_pack_word)
        or ("cancel_save_offer" in pats)
        or ("winback_offer" in pats)
    )
    if not is_monetize:
        return ""

    if ct == "cancel_flow" or "cancel_save_offer" in pats:
        return "cancel_save"

    sess_name = ((session_meta or {}).get("name") or "").lower()
    sess_notes = ((session_meta or {}).get("notes") or "").lower()
    if "winback_offer" in pats or (
        ct in ("exit_offer", "paywall")
        and any(k in (sess_name + " " + sess_notes) for k in ("winback", "回访", "回訪", "回归", "回歸", "流失"))
        and ("exit_discount" in pats or "offer" in tags)
    ):
        return "winback"

    prev_near_pw = any(
        (pf.get("chapterType") in ("paywall", "exit_offer")) or ("paywall" in (pf.get("tags") or []))
        for pf in (prev_frames or [])[-2:]
    )
    if ct == "exit_offer" or (prev_near_pw and ("exit_discount" in pats or "offer" in tags)):
        return "exit_offer"

    if any((pf.get("chapterType") == "settings") or ("settings" in (pf.get("tags") or [])) for pf in (prev_frames or [])[-2:]):
        return "settings_upgrade"

    if _contains_any(t, _QUOTA_WORDS):
        return "usage_quota"

    saw_core = any(
        (pf.get("chapterType") in ("home", "feature"))
        or ("home" in (pf.get("tags") or []))
        or ("feature" in (pf.get("tags") or []))
        for pf in (prev_frames or [])
    )
    if saw_core:
        return "feature_gate"

    return "cold_launch"


def _infer_line_cycle(text_lower):
    for cy, words in _CYCLE_HINTS:
        if any(w in text_lower for w in words):
            return cy
    return "other"


def extract_paywall_anatomy(frame):
    """从付费墙/挽留页拆解结构化版式骨架；非变现页返回 None。"""
    if not frame:
        return None
    ct = (frame.get("chapterType") or "").strip()
    tags = frame.get("tags") or []
    placement = (frame.get("placement") or "").strip()
    if not placement and ct not in ("paywall", "exit_offer", "cancel_flow") and "paywall" not in tags and "offer" not in tags:
        return None

    boxes = _norm_boxes(frame)
    if not boxes:
        return None

    hero = []
    bullets = []
    social_proof = []
    plans = []
    legal_footer = []
    cta_text = ""
    has_trial_toggle = False
    close_hint = {"detected": False, "corner": "none", "text": ""}

    # 1. 关闭按钮侦测（仅扫顶部 20%）
    for b in boxes:
        if b["y"] > 0.20:
            continue
        tl = b["t"].strip().lower()
        if tl in _CLOSE_TEXT_TOKENS or (len(tl) <= 2 and tl in ("x", "×", "✕", "✖")):
            corner = "top-left" if b["x"] < 0.35 else ("top-right" if b["x"] > 0.65 else "top-center")
            close_hint = {"detected": True, "corner": corner, "text": b["t"].strip()}
            break

    # 2. 顶部 Hero 候选取 y <= 0.36 中非状态栏、非价格、字高较大或前排文案
    hero_candidates = []
    for b in boxes:
        txt = b["t"].strip()
        tl = txt.lower()
        if _STATUS_BAR_RE.match(tl):
            continue
        if b["y"] <= 0.36 and tl not in _CLOSE_TEXT_TOKENS and not _STRICT_PRICE_RE.search(tl):
            if len(txt) >= 3 and not _contains_any(tl, ("restore", "terms", "privacy")):
                hero_candidates.append(b)
    hero_candidates.sort(key=lambda b: (-b["h"], b["y"]))
    for b in hero_candidates[:2]:
        if b["t"] not in hero:
            hero.append(b["t"])

    # 3. 逐条拆解卖点 / 社会认同 / 方案卡片 / 试用开关 / CTA / 合规页脚
    seen_plan_keys = set()
    legal_found_ids = set()
    cta_candidates = []

    for b in boxes:
        txt = b["t"].strip()
        tl = txt.lower()
        if _STATUS_BAR_RE.match(tl) or tl in _CLOSE_TEXT_TOKENS:
            continue

        if _contains_any(tl, _TRIAL_TOGGLE_WORDS):
            has_trial_toggle = True

        if _contains_any(tl, _SOCIAL_PROOF_WORDS) and len(social_proof) < 3 and txt not in social_proof:
            social_proof.append(txt)

        # 合规底部条款
        matched_legal = False
        if b["y"] >= 0.72 or _contains_any(tl, ("restore", "terms of", "privacy policy", "恢复购买", "使用条款", "隐私政策")):
            for lid, kws in _LEGAL_KEYWORDS:
                if _contains_any(tl, kws):
                    matched_legal = True
                    if lid not in legal_found_ids:
                        legal_found_ids.add(lid)
                        legal_footer.append(lid)

        # 价格方案识别
        pm = _STRICT_PRICE_RE.search(txt)
        if pm:
            price_txt = pm.group(0).strip()
            pv = appstore._price_value(price_txt)
            cy = _infer_line_cycle(tl)
            badge = ""
            for bw in _BADGE_WORDS:
                if bw in tl:
                    badge = bw.strip().upper()
                    break
            key = (cy, price_txt)
            if key not in seen_plan_keys and len(plans) < 6:
                seen_plan_keys.add(key)
                plans.append({
                    "cycle": cy,
                    "priceText": price_txt,
                    "priceValue": pv,
                    "raw": txt[:90],
                    "badge": badge,
                    "isHighlighted": bool(badge or cy == "annual"),
                })
            continue

        # CTA 按钮文案
        if b["y"] >= 0.55 and _contains_any(tl, _CTA_WORDS) and not matched_legal:
            if len(txt) <= 42:
                cta_candidates.append(b)
            continue

        # 中上部卖点
        if 0.18 <= b["y"] <= 0.68 and not matched_legal and txt not in hero and txt not in social_proof:
            if 4 <= len(txt) <= 90 and not _contains_any(tl, _TRIAL_TOGGLE_WORDS):
                if txt not in bullets and len(bullets) < 6:
                    bullets.append(txt)

    if cta_candidates:
        cta_candidates.sort(key=lambda b: (-b["y"], -b["w"]))
        cta_text = cta_candidates[0]["t"]

    # 汇总结构完整度评分（7 要素）
    checks = [
        ("hero", bool(hero)),
        ("bullets", bool(bullets)),
        ("plans", bool(plans)),
        ("cta", bool(cta_text)),
        ("socialProof", bool(social_proof)),
        ("trialToggle", bool(has_trial_toggle)),
        ("legalFooter", bool(legal_footer)),
    ]
    present = [k for k, ok in checks if ok]
    missing = [k for k, ok in checks if not ok]

    return {
        "placement": placement or ("exit_offer" if ct == "exit_offer" else "cold_launch"),
        "hero": hero,
        "bullets": bullets,
        "socialProof": social_proof,
        "plans": plans,
        "hasTrialToggle": has_trial_toggle,
        "ctaText": cta_text,
        "closeHint": close_hint,
        "legalFooter": legal_footer,
        "structureScore": {
            "score": len(present),
            "maxScore": len(checks),
            "present": present,
            "missing": missing,
        },
    }


def build_placement_matrix(bundle_ids=None):
    """汇总全库或指定 App 的 7 类 Placement 触发矩阵与 PaywallAnatomy 统计。"""
    from . import chapters as ch_mod

    all_bids = list(bundle_ids) if bundle_ids else store.list_app_ids()
    buckets = {
        p["id"]: {
            "id": p["id"],
            "name": p["name"],
            "desc": p["desc"],
            "appCount": 0,
            "frameCount": 0,
            "trialToggleRate": 0.0,
            "topCtas": [],
            "apps": [],
        }
        for p in store.PLACEMENTS
    }
    raw_ctas = {p["id"]: {} for p in store.PLACEMENTS}
    raw_toggles = {p["id"]: [0, 0] for p in store.PLACEMENTS}

    for bid in all_bids:
        app = store.get_app(bid)
        if not app:
            continue
        app_name = app.get("name") or bid
        per_p = {}
        for raw_s in store.list_sessions(bid):
            s = copy.deepcopy(raw_s)
            ch_mod.analyze_session(s)
            vis = [f for f in (s.get("frames") or []) if not f.get("hidden")]
            for pos, f in enumerate(vis, 1):
                pl = (f.get("placement") or "").strip()
                if pl not in buckets:
                    continue
                ana = f.get("paywallAnatomy") or extract_paywall_anatomy(f) or {}
                cta = (ana.get("ctaText") or "").strip()
                if cta:
                    raw_ctas[pl][cta] = raw_ctas[pl].get(cta, 0) + 1
                raw_toggles[pl][1] += 1
                if ana.get("hasTrialToggle"):
                    raw_toggles[pl][0] += 1

                buckets[pl]["frameCount"] += 1
                ent = per_p.setdefault(pl, {
                    "bundleId": bid,
                    "appName": app_name,
                    "iconUrl": "/data/apps/%s/icon.jpg" % store.safe_id(bid),
                    "firstStep": pos,
                    "frameCount": 0,
                    "sampleFrame": {
                        "sessionId": s["id"],
                        "sessionName": s.get("name") or "",
                        "frameIdx": f["idx"],
                        "thumbUrl": store.frame_url(bid, s["id"], f["thumb"]),
                        "url": store.frame_url(bid, s["id"], f["file"]),
                    },
                    "hasTrialToggle": bool(ana.get("hasTrialToggle")),
                    "ctaText": cta,
                    "planCount": len(ana.get("plans") or []),
                })
                ent["frameCount"] += 1
                if pos < ent["firstStep"]:
                    ent["firstStep"] = pos
                if ana.get("hasTrialToggle"):
                    ent["hasTrialToggle"] = True
                if cta and not ent["ctaText"]:
                    ent["ctaText"] = cta

        for pl, ent in per_p.items():
            buckets[pl]["apps"].append(ent)
            buckets[pl]["appCount"] = len(buckets[pl]["apps"])

    matrix = []
    for p in store.PLACEMENTS:
        pid = p["id"]
        b = buckets[pid]
        hit, tot = raw_toggles[pid]
        b["trialToggleRate"] = round((hit / float(tot)) * 100, 1) if tot else 0.0
        b["topCtas"] = [
            {"text": k, "count": v}
            for k, v in sorted(raw_ctas[pid].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        ]
        b["apps"].sort(key=lambda x: (x["firstStep"], x["appName"]))
        matrix.append(b)
    return matrix


def _det_uuid(seed_str):
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, "app-research." + str(seed_str))).upper()


def _format_price_str(val):
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "9.99"
    if num <= 0:
        return "0.99"
    return ("%.2f" % num)


def default_skus_from_competitors(blueprint, competitor_apps):
    """基于蓝图已有配置或标杆竞品报价，推导干净的 StoreKit 2 基准 SKU 集。"""
    bp = blueprint or {}
    existing = ((bp.get("monetization") or {}).get("skus")) or []
    if existing:
        return [dict(x) for x in existing]

    slug = re.sub(r"[^a-z0-9_]", "_", (bp.get("slug") or "app").lower()).strip("_") or "app"
    # 按周期收集竞品 US / 主力价格中位数或参考价
    cycle_prices = {"weekly": [], "monthly": [], "annual": [], "lifetime": []}
    trial_days_seen = []
    for app in (competitor_apps or []):
        pa = pricing.analyze_app_pricing(app)
        for item in (pa.get("items") or []):
            cy = item.get("cycle")
            pv = item.get("priceValue")
            if cy in cycle_prices and pv is not None and 0.49 <= pv <= 399.0:
                if not item.get("isDiscount"):
                    cycle_prices[cy].append(float(pv))
            if item.get("trialDays"):
                trial_days_seen.append(int(item["trialDays"]))

    def _pick(cy, fallback):
        vals = sorted(cycle_prices.get(cy) or [])
        return round(vals[len(vals) // 2], 2) if vals else fallback

    wk = _pick("weekly", 6.99)
    yr = _pick("annual", 39.99)
    mo = _pick("monthly", 12.99)
    lt = _pick("lifetime", 69.99)
    trial_d = sorted(trial_days_seen)[0] if trial_days_seen else 3

    return [
        {
            "productId": "%s.weekly.pro" % slug,
            "referenceName": "Pro Weekly",
            "cycle": "weekly",
            "price": wk,
            "trialDays": trial_d,
            "badge": "",
            "isPrimary": False,
        },
        {
            "productId": "%s.annual.pro" % slug,
            "referenceName": "Pro Annual",
            "cycle": "annual",
            "price": yr,
            "trialDays": trial_d,
            "discountPrice": round(max(4.99, yr * 0.5), 2),
            "badge": "BEST VALUE",
            "isPrimary": True,
        },
        {
            "productId": "%s.monthly.pro" % slug,
            "referenceName": "Pro Monthly",
            "cycle": "monthly",
            "price": mo,
            "trialDays": 0,
            "badge": "",
            "isPrimary": False,
        },
        {
            "productId": "%s.lifetime.pro" % slug,
            "referenceName": "Pro Lifetime",
            "cycle": "lifetime",
            "price": lt,
            "trialDays": 0,
            "badge": "PAY ONCE",
            "isPrimary": False,
        },
    ]


def _storekit_intro_period(trial_days):
    if trial_days in (None, "") or isinstance(trial_days, bool):
        return None
    try:
        d = int(trial_days)
    except (TypeError, ValueError):
        return None
    if d <= 0:
        return None
    fixed = {3: "P3D", 7: "P1W", 14: "P2W", 30: "P1M", 60: "P2M", 90: "P3M"}
    if d in fixed:
        return fixed[d]
    if 1 <= d <= 28:
        return "P%dD" % d
    if d < 14:
        return "P1W"
    if d < 30:
        return "P2W"
    return "P1M"


def generate_storekit_config(blueprint, competitor_apps=None):
    """生成符合 Xcode StoreKit Configuration (.storekit v4 JSON) 规范的配置字典。"""
    bp = blueprint or {}
    slug = (bp.get("slug") or "new-iap-app").strip()
    app_name = (bp.get("name") or slug).strip()
    mon = bp.get("monetization") or {}
    group_name = (mon.get("subscriptionGroup") or "pro_access").strip()
    group_id = _det_uuid("group:" + slug + ":" + group_name)
    skus = default_skus_from_competitors(bp, competitor_apps)

    subscriptions = []
    products = []
    seen_prod_ids = set()
    sub_rank = 0
    for sku in skus:
        pid = (sku.get("productId") or "").strip()
        if not pid or pid in seen_prod_ids:
            continue
        seen_prod_ids.add(pid)
        ref = (sku.get("referenceName") or pid).strip()
        cy = (sku.get("cycle") or "annual").strip().lower()
        price_str = _format_price_str(sku.get("price"))

        if cy in ("lifetime", "consumable"):
            is_cons = (cy == "consumable")
            desc_default = (
                "%s AI render credits pack" % app_name if is_cons
                else "%s Lifetime Pro Access" % app_name
            )
            products.append({
                "displayPrice": price_str,
                "familyShareable": False,
                "internalID": _det_uuid("prod:" + slug + ":" + pid),
                "localizations": [{
                    "description": (sku.get("description") or desc_default)[:55],
                    "displayName": ref,
                    "locale": "en_US",
                }],
                "productID": pid,
                "referenceName": ref,
                "type": "Consumable" if is_cons else "NonConsumable",
            })
            continue

        period = _STOREKIT_PERIOD_MAP.get(cy, "P1Y")
        sub_rank += 1
        intro_period = _storekit_intro_period(sku.get("trialDays"))
        intro_offer = None
        if intro_period:
            intro_offer = {
                "internalID": _det_uuid("intro:" + slug + ":" + pid),
                "numberOfPeriods": 1,
                "paymentMode": "free",
                "subscriptionPeriod": intro_period,
            }
        ad_hoc = []
        if sku.get("discountPrice") not in (None, ""):
            ad_hoc.append({
                "displayPrice": _format_price_str(sku.get("discountPrice")),
                "internalID": _det_uuid("promo:" + slug + ":" + pid),
                "numberOfPeriods": 1,
                "offerID": "%s.winback" % pid,
                "paymentMode": "payUpFront",
                "referenceName": "%s Discount Offer" % ref,
                "subscriptionPeriod": period,
            })

        sub_entry = {
            "adHocOffers": ad_hoc,
            "codeOffers": [],
            "displayPrice": price_str,
            "familyShareable": False,
            "groupNumber": sub_rank,
            "internalID": _det_uuid("sub:" + slug + ":" + pid),
            "introductoryOffer": intro_offer,
            "localizations": [{
                "description": "Unlock all %s Pro features" % app_name,
                "displayName": ref,
                "locale": "en_US",
            }],
            "productID": pid,
            "recurringSubscriptionPeriod": period,
            "referenceName": ref,
            "subscriptionGroupID": group_id,
            "type": "RecurringSubscription",
            "winbackOffers": [],
        }
        subscriptions.append(sub_entry)

    for c_item in (mon.get("consumables") or []):
        if not isinstance(c_item, dict):
            continue
        pid = (c_item.get("productId") or "").strip()
        if not pid or pid in seen_prod_ids:
            continue
        seen_prod_ids.add(pid)
        ref = (c_item.get("referenceName") or pid).strip()
        try:
            credits_n = max(1, int(c_item.get("credits") or 1))
        except (TypeError, ValueError):
            credits_n = 1
        desc = (c_item.get("description") or ("%d cloud AI render credits for %s." % (credits_n, app_name)))[:55]
        products.append({
            "displayPrice": _format_price_str(c_item.get("price")),
            "familyShareable": False,
            "internalID": _det_uuid("prod:" + slug + ":" + pid),
            "localizations": [{
                "description": desc,
                "displayName": ref,
                "locale": "en_US",
            }],
            "productID": pid,
            "referenceName": ref,
            "type": "Consumable",
        })

    return {
        "identifier": _det_uuid("storekit:" + slug),
        "nonRenewingSubscriptions": [],
        "products": products,
        "settings": {
            "_applicationInternalID": "1000000001",
            "_developerTeamID": "TEAMIDPLACEHOLDER",
            "_failTransactionsEnabled": False,
            "_lastSynchronizedDate": 755568000.0,
            "_locale": "en_US",
            "_storefront": "USA",
            "_storeKitErrors": [],
        },
        "subscriptionGroups": [{
            "id": group_id,
            "localizations": [{
                "description": "%s Pro Membership" % app_name,
                "displayName": "%s Pro" % app_name,
                "locale": "en_US",
            }],
            "name": group_name,
            "subscriptions": subscriptions,
        }],
        "version": {
            "major": 4,
            "minor": 0,
        },
    }


def validate_storekit_config(cfg):
    """校验生成的 .storekit JSON 结构是否合法，返回 (ok, errors)。"""
    errs = []
    if not isinstance(cfg, dict):
        return False, ["配置必须是 JSON 对象"]
    for req in ("identifier", "settings", "subscriptionGroups", "version"):
        if req not in cfg:
            errs.append("缺少顶层字段: %s" % req)
    ver = cfg.get("version") or {}
    if not isinstance(ver, dict) or "major" not in ver:
        errs.append("version 字段格式非法")

    groups = cfg.get("subscriptionGroups") or []
    seen_pids = set()
    total_subs = 0
    if not isinstance(groups, list) or not groups:
        errs.append("subscriptionGroups 不能为空")
    else:
        for g in groups:
            if not g.get("id") or not g.get("name"):
                errs.append("订阅组缺少 id 或 name")
            for sub in (g.get("subscriptions") or []):
                total_subs += 1
                pid = (sub.get("productID") or "").strip()
                if not pid:
                    errs.append("存在缺少 productID 的订阅项")
                elif pid in seen_pids:
                    errs.append("重复的 productID: %s" % pid)
                seen_pids.add(pid)
                if sub.get("type") != "RecurringSubscription":
                    errs.append("%s 的 type 必须为 RecurringSubscription" % pid)
                if sub.get("recurringSubscriptionPeriod") not in _VALID_STOREKIT_PERIODS:
                    errs.append("%s 的周期非法: %s" % (pid, sub.get("recurringSubscriptionPeriod")))
                intro = sub.get("introductoryOffer")
                if isinstance(intro, dict):
                    ip = intro.get("subscriptionPeriod")
                    if ip not in _VALID_INTRO_PERIODS and not re.fullmatch(r"P(?:[1-9]|1\d|2[0-8])D", str(ip or "")):
                        errs.append("%s 试用周期非法: %s" % (pid, ip))
                try:
                    if float(sub.get("displayPrice") or 0) <= 0:
                        errs.append("%s displayPrice 必须 > 0" % pid)
                except (TypeError, ValueError):
                    errs.append("%s displayPrice 非数字" % pid)
        if total_subs == 0 and not (cfg.get("products") or []):
            errs.append("至少需包含 1 个订阅项或非消耗/消耗型商品")

    for prod in (cfg.get("products") or []):
        pid = (prod.get("productID") or "").strip()
        if not pid:
            errs.append("products 存在缺少 productID 的商品")
        elif pid in seen_pids:
            errs.append("重复的 productID: %s" % pid)
        seen_pids.add(pid)
        if prod.get("type") not in ("NonConsumable", "Consumable"):
            errs.append("%s 的 type 必须为 NonConsumable 或 Consumable" % pid)
        if "recurringSubscriptionPeriod" in prod:
            errs.append("%s 非周期订阅商品不得包含 recurringSubscriptionPeriod" % pid)
        if prod.get("type") == "Consumable":
            for loc in (prod.get("localizations") or []):
                if len(str((loc or {}).get("description") or "")) > 55:
                    errs.append("%s Consumable localizations.description 超过 55 字符" % pid)
        try:
            if float(prod.get("displayPrice") or 0) <= 0:
                errs.append("%s displayPrice 必须 > 0" % pid)
        except (TypeError, ValueError):
            errs.append("%s displayPrice 非数字" % pid)
    return len(errs) == 0, errs


def _safe_pack_num(val, default, as_int=False):
    if val in (None, ""):
        return default
    if isinstance(val, bool):
        return val
    try:
        return int(val) if (as_int and not isinstance(val, float)) else (int(val) if (as_int and val == int(val)) else (val if as_int else float(val)))
    except (TypeError, ValueError):
        return val


def _extract_consumable_packs(bp, skus):
    mon = (bp or {}).get("monetization") or {}
    packs = []
    seen = set()
    for src_item in list(skus or []) + list(mon.get("consumables") or []):
        if not isinstance(src_item, dict):
            continue
        is_from_cons = src_item in (mon.get("consumables") or [])
        cy = (src_item.get("cycle") or "").strip().lower()
        if not is_from_cons and cy != "consumable":
            continue
        pid = (src_item.get("productId") or "").strip()
        if not pid or pid in seen:
            continue
        seen.add(pid)
        packs.append({
            "productId": pid,
            "referenceName": (src_item.get("referenceName") or pid).strip(),
            "price": _safe_pack_num(src_item.get("price"), 0.99, as_int=False),
            "credits": _safe_pack_num(src_item.get("credits"), 1, as_int=True),
            "description": (src_item.get("description") or "").strip()[:55],
        })
    return packs


def _default_trial_guard(bp):
    mon = (bp or {}).get("monetization") or {}
    custom = mon.get("trialGuard") if isinstance(mon.get("trialGuard"), dict) else {}
    base = {
        "freeDailyQuota": 5,
        "trialBonusCredits": 0,
        "paidBonusCredits": 3,
        "requirePaidForHighCostApi": True,
        "hideUpgradeEntryWhenSubscribed": True,
        "avoidProactiveTrialCancelPush": True,
    }
    base.update(custom)
    return base


def generate_paywall_remote_config(blueprint, competitor_apps=None):
    """生成面向 SwiftUI + Cloudflare Workers 远程下发的 PaywallRemoteConfig.json 契约。"""
    bp = blueprint or {}
    slug = (bp.get("slug") or "new-iap-app").strip()
    skus = default_skus_from_competitors(bp, competitor_apps)
    sub_only = [s for s in skus if (s.get("cycle") or "").strip().lower() != "consumable" and s.get("productId")]
    sub_pids = [s["productId"] for s in sub_only]
    primary_sku = next((s["productId"] for s in sub_only if s.get("isPrimary")), sub_pids[0] if sub_pids else "")
    weekly_sku = next((s["productId"] for s in sub_only if s.get("cycle") == "weekly"), "")
    annual_sku = next((s["productId"] for s in sub_only if s.get("cycle") == "annual"), primary_sku)
    lifetime_sku = next((s["productId"] for s in sub_only if s.get("cycle") == "lifetime"), "")
    consumable_packs = _extract_consumable_packs(bp, skus)
    trial_guard = _default_trial_guard(bp)

    mon = bp.get("monetization") or {}
    custom_placements = {p.get("placement"): p for p in (mon.get("placements") or []) if p.get("placement")}

    placements_cfg = {}
    if sub_only:
        default_specs = [
            ("cold_launch", "timeline_hero", [annual_sku, weekly_sku], annual_sku, True, True, 3.0, "subtle_x", "exit_offer"),
            ("exit_offer", "countdown_discount", [annual_sku], annual_sku, False, False, 0.0, "text_skip", ""),
            ("feature_gate", "benefit_cards", [weekly_sku, annual_sku], weekly_sku or annual_sku, True, True, 0.0, "visible_x", "exit_offer"),
            ("usage_quota", "quota_blocker", [annual_sku, weekly_sku], annual_sku, True, False, 0.0, "visible_x", ""),
            ("settings_upgrade", "multi_tier_matrix", [annual_sku, weekly_sku, lifetime_sku], annual_sku, False, False, 0.0, "visible_x", ""),
            ("cancel_save", "retention_discount", [annual_sku], annual_sku, False, False, 0.0, "visible_x", ""),
        ]
        sub_pid_set = set(sub_pids)
        for pl_id, tpl, sec_list, def_sku, show_toggle, toggle_on, close_delay, close_style, exit_next in default_specs:
            ov = custom_placements.get(pl_id) or {}
            if "skus" in ov and ov.get("skus"):
                sec_clean = [x for x in ov["skus"] if x]
            else:
                sec_clean = [x for x in sec_list if x and x in sub_pid_set]
                if not sec_clean:
                    sec_clean = sub_pids[:2]
            p_sku = ov.get("primarySku") if ov.get("primarySku") is not None else (def_sku or (sec_clean[0] if sec_clean else ""))
            placements_cfg[pl_id] = {
                "enabled": bool(ov.get("enabled", True)),
                "label": (store.PLACEMENT_MAP.get(pl_id) or {}).get("name", pl_id),
                "templateStyle": ov.get("templateStyle") or tpl,
                "primarySku": p_sku,
                "skus": sec_clean,
                "defaultSelectedSku": ov.get("defaultSelectedSku") or p_sku,
                "showTrialToggle": bool(ov.get("showTrialToggle", show_toggle)),
                "trialToggleDefaultOn": bool(ov.get("trialToggleDefaultOn", toggle_on)),
                "closeButtonDelaySec": float(ov.get("closeButtonDelaySec", close_delay)),
                "closeButtonStyle": ov.get("closeButtonStyle") or close_style,
                "ctaCopyKey": "paywall.%s.cta" % pl_id,
                "exitOfferPlacement": ov.get("exitOfferPlacement") if "exitOfferPlacement" in ov else exit_next,
                "fallbackToLocal": True,
            }

    prefix = re.sub(r"[^a-z0-9_]", "_", (bp.get("analyticsPrefix") or slug).lower()).strip("_") or "app"
    return {
        "schemaVersion": "1.0",
        "appSlug": slug,
        "appName": bp.get("name") or slug,
        "bundleId": bp.get("bundleIdDraft") or ("com.stellardigi.%s" % slug.replace("-", "")),
        "subscriptionGroup": mon.get("subscriptionGroup") or "pro_access",
        "defaultLocale": "en-US",
        "targetMarkets": bp.get("targetMarkets") or ["us", "jp", "tw"],
        "catalogSkus": skus,
        "consumablePacks": consumable_packs,
        "trialGuard": trial_guard,
        "placements": placements_cfg,
        "experiments": {
            "onboarding_paywall_v1": {
                "enabled": True,
                "allocation": {"control": 50, "trial_timeline_delay3s": 50},
            }
        },
        "cmsIntegration": {
            "provider": "cloudflare-workers-cms",
            "configEndpointPath": "/api/v1/apps/%s/paywall-config" % slug,
            "eventPrefix": prefix,
            "requireAppAccountTokenUUID": True,
        },
    }


def validate_paywall_remote_config(cfg):
    """校验 PaywallRemoteConfig.json 结构合法性（含 SKU 引用一致性与 trialGuard 类型边界），返回 (ok, errors)。"""
    errs = []
    if not isinstance(cfg, dict):
        return False, ["远程配置必须是 JSON 对象"]
    for req in ("schemaVersion", "appSlug", "bundleId", "subscriptionGroup", "catalogSkus"):
        if not cfg.get(req):
            errs.append("缺少或空字段: %s" % req)

    catalog = cfg.get("catalogSkus") or []
    catalog_pids = {s.get("productId") for s in catalog if isinstance(s, dict) and s.get("productId")}
    has_non_consumable = any(
        isinstance(s, dict) and s.get("productId") and (s.get("cycle") or "").strip().lower() != "consumable"
        for s in catalog
    )
    placements = cfg.get("placements")
    if placements is None or not isinstance(placements, dict):
        errs.append("placements 必须为对象")
    elif has_non_consumable and not placements:
        errs.append("placements 不能为空")
    elif not has_non_consumable and not placements and not (cfg.get("consumablePacks") or []):
        errs.append("placements 与 consumablePacks 不能同时为空")
    if isinstance(placements, dict):
        for k, v in placements.items():
            if not isinstance(v, dict):
                errs.append("placement %s 必须为对象" % k)
                continue
            psku = v.get("primarySku")
            if not psku:
                errs.append("placement %s 缺少 primarySku" % k)
            elif catalog_pids and psku not in catalog_pids:
                errs.append("placement %s 引用了不存在的 primarySku: %s" % (k, psku))
            if not isinstance(v.get("skus"), list) or not v["skus"]:
                errs.append("placement %s 的 skus 不能为空" % k)
            elif catalog_pids:
                for sid in v["skus"]:
                    if sid not in catalog_pids:
                        errs.append("placement %s 包含未在 catalogSkus 注册的 SKU: %s" % (k, sid))
    if "consumablePacks" in cfg:
        packs = cfg.get("consumablePacks")
        if not isinstance(packs, list):
            errs.append("consumablePacks 必须为数组")
        else:
            for idx, pk in enumerate(packs):
                if not isinstance(pk, dict) or not (pk.get("productId") or "").strip():
                    errs.append("consumablePacks[%d] 缺少 productId" % idx)
                    continue
                if isinstance(pk.get("price"), bool):
                    errs.append("consumablePacks[%s] price 非数字" % pk["productId"])
                else:
                    try:
                        if float(pk.get("price") or 0) <= 0:
                            errs.append("consumablePacks[%s] price 必须 > 0" % pk["productId"])
                    except (TypeError, ValueError):
                        errs.append("consumablePacks[%s] price 非数字" % pk["productId"])
                if isinstance(pk.get("credits"), bool):
                    errs.append("consumablePacks[%s] credits 非整数" % pk["productId"])
                else:
                    try:
                        cr_f = float(pk.get("credits"))
                        if cr_f != int(cr_f) or int(cr_f) < 1:
                            errs.append("consumablePacks[%s] credits 必须 >= 1" % pk["productId"])
                    except (TypeError, ValueError):
                        errs.append("consumablePacks[%s] credits 非整数" % pk["productId"])
    if "trialGuard" in cfg:
        tg = cfg.get("trialGuard")
        if not isinstance(tg, dict):
            errs.append("trialGuard 必须为对象")
        else:
            for nk in ("freeDailyQuota", "trialBonusCredits", "paidBonusCredits"):
                if nk in tg:
                    nv = tg.get(nk)
                    if isinstance(nv, bool):
                        errs.append("trialGuard.%s 必须为非负整数" % nk)
                    else:
                        try:
                            if float(nv) != int(nv) or int(nv) < 0:
                                errs.append("trialGuard.%s 必须为非负整数" % nk)
                        except (TypeError, ValueError):
                            errs.append("trialGuard.%s 必须为非负整数" % nk)
            for bk in ("requirePaidForHighCostApi", "hideUpgradeEntryWhenSubscribed", "avoidProactiveTrialCancelPush"):
                if bk in tg and not isinstance(tg.get(bk), bool):
                    errs.append("trialGuard.%s 必须为布尔值" % bk)
    return len(errs) == 0, errs


# ── P37: App Store Guideline 3.1.2 / 2.3.2 Paywall Compliance & Dark-Pattern Audit ──
_P37_TOGGLE_TRIAL_KWS = (
    "free trial enabled",
    "enable free trial",
    "not sure yet",
    "free trial toggle",
    "开启免费试用",
    "免费试用开关",
    "试用已开启",
)
_P37_RESTORE_KWS = ("restore purchase", "restore purchases", "restore", "恢复购买", "恢复订阅")
_P37_TERMS_KWS = ("terms of use", "terms of service", "terms", "eula", "使用条款", "服务条款", "用户协议")
_P37_PRIVACY_KWS = ("privacy policy", "privacy", "隐私政策", "隐私协议")
_P37_TRIAL_OFFER_KWS = (
    "free trial", "days free", "day free", "try free", "first month", "first week",
    "免费试用", "天免费", "首月", "首周",
)
_P37_RENEWAL_DISCLOSURE_KWS = (
    "auto-renew", "auto renew", "automatically renews", "cancel anytime", "then ",
    "after trial", "per year", "per month", "per week", "/year", "/yr", "/month", "/mo", "/week", "/wk",
    "自动续费", "自动续订", "随时取消", "之后", "/年", "/月", "/周",
)
_P37_URGENCY_KWS = (
    "only today", "today only", "limited time", "offer expires", "expires in",
    "last chance", "one-time offer", "one time offer",
    "仅限今日", "限时优惠", "限时特惠", "即将失效", "最后机会", "倒计时",
)
_P37_BREAKDOWN_KWS = ("/week", "/wk", "per week", "/month", "/mo", "per month", "每周", "每月")
_P37_ANNUAL_KWS = ("annual", "yearly", "year", "12 months", "年付", "包年", "年度")
_P37_ANNUAL_TOTAL_KWS = ("billed annually", "billed yearly", "/year", "/yr", "per year", "按年计费", "按年扣费", "/年")
_P37_INCENTIVIZED_REVIEW_KWS = (
    "rate 5 stars", "5-star review", "five star review", "review for reward",
    "五星好评", "给五星", "好评解锁",
)
_P37_COUNTDOWN_RE = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")


def audit_paywall_compliance_312(frames, chapters=None):
    """对采集到的付费墙帧执行 100% 离线 App Store 3.1.2 / 2.3.2 合规与暗模式审计。"""
    frames = [f for f in (frames or []) if isinstance(f, dict)]
    paywall_idxs = set()
    for ch in (chapters or []):
        if isinstance(ch, dict) and ch.get("type") == "paywall":
            for idx in (ch.get("frameIdxs") or []):
                paywall_idxs.add(idx)

    pw_frames = []
    for f in frames:
        idx = f.get("idx")
        tags = [str(t).lower() for t in (f.get("tags") or [])]
        ocr_low = (f.get("ocrText") or "").lower()
        is_pw = (
            idx in paywall_idxs
            or "paywall" in tags
            or (not paywall_idxs and _contains_any(ocr_low, (
                "subscribe", "free trial", "unlock pro", "restore purchase",
                "订阅", "免费试用", "解锁专业版", "恢复购买",
            )))
        )
        if is_pw:
            pw_frames.append(f)

    if not pw_frames:
        return {
            "paywallFrameCount": 0,
            "riskScore": 0,
            "riskLevel": "none",
            "passedChecks": [],
            "findings": [],
            "summary": "未检测到付费墙帧，跳过 3.1.2 审计。",
        }

    combined_low = "\n".join((f.get("ocrText") or "").lower() for f in pw_frames)
    all_idxs = [f.get("idx") for f in pw_frames if f.get("idx") is not None]
    findings = []
    passed = []

    # 1. Free-trial toggle paywall (2026 Apple Guideline 3.1.2 mass-rejection pattern)
    toggle_idxs = [f.get("idx") for f in pw_frames if _contains_any((f.get("ocrText") or "").lower(), _P37_TOGGLE_TRIAL_KWS)]
    if toggle_idxs:
        findings.append({
            "ruleId": "toggle_trial_paywall",
            "guideline": "3.1.2",
            "severity": "high",
            "title": "疑似 Free Trial Toggle 开关付费墙（2026 高频拒审）",
            "detail": "检测到免费试用开关文案；2026 年起 App Review 频繁按 3.1.2 拒绝用开关切换试用/年付的付费墙，建议改用并排透明套餐卡。",
            "frameIdxs": toggle_idxs,
        })
    else:
        passed.append("no_toggle_trial_paywall")

    # 2. Missing Restore Purchases / Terms / Privacy links on paywall
    missing_legal = []
    if not _contains_any(combined_low, _P37_RESTORE_KWS):
        missing_legal.append("Restore Purchases")
    if not _contains_any(combined_low, _P37_TERMS_KWS):
        missing_legal.append("Terms / EULA")
    if not _contains_any(combined_low, _P37_PRIVACY_KWS):
        missing_legal.append("Privacy Policy")
    if missing_legal:
        findings.append({
            "ruleId": "missing_restore_or_legal",
            "guideline": "3.1.2(c)",
            "severity": "high",
            "title": "付费墙缺少必备恢复购买或法务入口",
            "detail": "付费墙可见文本中未检测到：%s。" % "、".join(missing_legal),
            "frameIdxs": all_idxs,
        })
    else:
        passed.append("has_restore_terms_privacy")

    # 3. Free trial / intro offer without post-trial renewal price disclosure
    has_trial_offer = _contains_any(combined_low, _P37_TRIAL_OFFER_KWS)
    has_renewal_info = _contains_any(combined_low, _P37_RENEWAL_DISCLOSURE_KWS)
    if has_trial_offer and not has_renewal_info:
        findings.append({
            "ruleId": "missing_renewal_disclosure",
            "guideline": "3.1.2(c)",
            "severity": "high",
            "title": "展示免费试用或首期优惠但缺少续费价格披露",
            "detail": "付费墙突出展示试用/首期优惠，但未清晰写明试用到期后的周期价格、自动续费或随时取消说明。",
            "frameIdxs": all_idxs,
        })
    else:
        passed.append("has_renewal_disclosure")

    # 4. Fake urgency / countdown scarcity dark pattern
    urgency_idxs = [
        f.get("idx") for f in pw_frames
        if _contains_any((f.get("ocrText") or "").lower(), _P37_URGENCY_KWS)
        or _P37_COUNTDOWN_RE.search(f.get("ocrText") or "")
    ]
    if urgency_idxs:
        findings.append({
            "ruleId": "fake_urgency_scarcity",
            "guideline": "2.3.2 / 3.1.2(a)",
            "severity": "medium",
            "title": "存在倒计时或紧迫感稀缺暗模式文案",
            "detail": "检测到倒计时数字或限时紧迫文案，可能触发 App Review 2.3.2 误导性 UI 审核风险。",
            "frameIdxs": urgency_idxs,
        })
    else:
        passed.append("no_fake_urgency")

    # 5. Annual plan masked as weekly/monthly breakdown without clear annual charge
    has_annual = _contains_any(combined_low, _P37_ANNUAL_KWS)
    has_breakdown = _contains_any(combined_low, _P37_BREAKDOWN_KWS)
    has_annual_total = _contains_any(combined_low, _P37_ANNUAL_TOTAL_KWS)
    if has_annual and has_breakdown and not has_annual_total:
        findings.append({
            "ruleId": "annual_price_masking",
            "guideline": "3.1.2(c) / 2.3.1",
            "severity": "medium",
            "title": "年付套餐拆分展示周/月均价但弱化实际年付扣费",
            "detail": "检测到年付套餐以周/月拆算展示价格，但缺少明确的按年计费总额（billed annually / per year）披露。",
            "frameIdxs": all_idxs,
        })
    else:
        passed.append("clear_annual_billing")

    # 6. Incentivized 5-star review copy
    review_idxs = [
        f.get("idx") for f in pw_frames
        if _contains_any((f.get("ocrText") or "").lower(), _P37_INCENTIVIZED_REVIEW_KWS)
    ]
    if review_idxs:
        findings.append({
            "ruleId": "incentivized_review_copy",
            "guideline": "3.2.2(x) / 5.6.3",
            "severity": "high",
            "title": "检测到诱导五星好评文案",
            "detail": "付费墙或引导流程包含五星好评引导/奖励文案，易触发 3.2.2(x) 拒审。",
            "frameIdxs": review_idxs,
        })
    else:
        passed.append("no_incentivized_review")

    weights = {"high": 25, "medium": 15, "low": 5}
    risk_score = min(100, sum(weights.get(x["severity"], 10) for x in findings))
    if risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 15:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {
        "paywallFrameCount": len(pw_frames),
        "riskScore": risk_score,
        "riskLevel": risk_level,
        "passedChecks": passed,
        "findings": findings,
        "summary": "审计 %d 个付费墙帧：命中 %d 项风险（风险分 %d/100，级别 %s）。" % (
            len(pw_frames), len(findings), risk_score, risk_level
        ),
    }
