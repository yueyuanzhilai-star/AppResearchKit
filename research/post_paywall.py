"""付费后体验拆解、Free vs Trial 差异对比、调研完备度门禁与接力提示引擎（100% 本地离线，Python 3.9 兼容）。"""
import copy
import math
import re

from . import chapters, pricing, store

_STATUS_BAR_RE = re.compile(r"^(\d{1,2}:\d{2}|100%?|\d{1,2}%|5g|4g|lte|wifi|wi-fi|•+)$", re.I)
_PRICE_TEXT_RE = re.compile(r"(?:[$＄¥￥€£]|us\$|rmb|usd|hk\$|nt\$)\s*\d+|\d+(?:\.\d+)?\s*(?:元|円|usd|rmb)", re.I)

_WELCOME_WORDS = chapters.POST_SUB_WELCOME_WORDS
_SETUP_WORDS = (
    "how to", "setup", "set up", "add widget", "step 1", "step 2", "guide", "tutorial",
    "配置向导", "配置嚮導", "添加小组件", "添加小組件", "使用指南", "上手指南", "如何添加", "设置步骤",
)
_UPGRADE_CTA_WORDS = (
    "upgrade to pro", "upgrade now", "go pro", "get pro", "unlock pro", "unlock all",
    "subscribe now", "try pro", "升级pro", "升级至", "升级会员", "升級會員", "开通会员", "開通會員", "订阅会员", "訂閱會員",
)
_UPGRADE_BARE_RE = re.compile(r"\bupgrade\b(?!\s+(?:firmware|os|system|version|available|check))", re.I)
_MANAGE_SUB_WORDS = (
    "manage subscription", "cancel subscription", "my subscription", "subscription settings",
    "管理订阅", "管理訂閱", "取消订阅", "取消訂閱", "我的订阅", "我的訂閱",
)
_RESTORE_WORDS = ("restore", "恢复购买", "恢復購買")
_LANG_WORDS = ("language", "语言", "語言")
_SECONDARY_STRONG_WORDS = (
    "credit pack", "top up", "top-up", "buy more", "extra pack", "ai credits", "render credits",
    "点数包", "點數包", "额度包", "額度包", "充值", "加购", "加購", "消耗包",
)
_SECONDARY_CTX_WORDS = ("credits", "tokens", "coins", "点数", "點數")
_SECONDARY_BUY_CTX = ("buy", "pack", "top up", "top-up", "recharge", "unlock", "purchase", "购买", "購買", "充值", "加购", "加購")
_IGNORE_TAB_TOKENS = {
    "am", "pm", "ok", "done", "back", "next", "skip", "close", "cancel", "save", "continue",
    "继续", "繼續", "下一步", "完成", "取消", "关闭", "關閉", "返回",
}


def _safe_float(v):
    if v in (None, ""):
        return None
    if isinstance(v, bool):
        return None
    try:
        num = float(v)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _is_visible_session(s):
    return any(not f.get("hidden") for f in ((s or {}).get("frames") or []))


def _norm_sub_state(raw):
    s = (raw or "").strip().lower()
    if s in ("free", "trial", "paid"):
        return s
    return "free"


def _contains_any(text_lower, keywords):
    return [k for k in keywords if k in text_lower]


def _extract_tab_labels(frame):
    """从首页/功能页底部区域（y >= 0.84）提取底部导航 Tab 标签。"""
    out = []
    seen = set()
    for b in (frame.get("ocrBoxes") or []):
        if not isinstance(b, dict):
            continue
        try:
            y = float(b.get("y") or 0.0)
        except (TypeError, ValueError):
            continue
        if y < 0.84 or y > 0.97:
            continue
        txt = re.sub(r"\s+", " ", str(b.get("t") if b.get("t") is not None else (b.get("text") or ""))).strip()
        if not txt or len(txt) > 20:
            continue
        tl = txt.lower()
        if _STATUS_BAR_RE.match(tl) or tl in _IGNORE_TAB_TOKENS:
            continue
        if re.fullmatch(r"[\d\W_]+", txt):
            continue
        if tl not in seen:
            seen.add(tl)
            out.append(txt)
    return out


def _extract_highlights(frames, limit=10):
    """从功能/首页帧提取去重后的关键功能标题短语。"""
    out = []
    seen = set()
    for f in frames:
        raw = f.get("ocrText") or ""
        for ln in raw.splitlines():
            s = re.sub(r"\s+", " ", ln).strip()
            sl = s.lower()
            if len(s) < 3 or len(s) > 45:
                continue
            if _STATUS_BAR_RE.match(sl) or _PRICE_TEXT_RE.search(sl):
                continue
            if sl in _IGNORE_TAB_TOKENS or sl in seen:
                continue
            if re.fullmatch(r"[\d\W_]+", s):
                continue
            seen.add(sl)
            out.append(s)
            if len(out) >= limit:
                return out
    return out


def analyze_post_paywall_session(sess, app=None):
    """提取单条流程的付费后体验结构：购后欢迎、首值耗时、底部导航、设置页收敛度与二次变现。"""
    sc = copy.deepcopy(sess or {})
    chapters.analyze_session(sc)
    vis = [f for f in (sc.get("frames") or []) if not f.get("hidden")]
    sub_state = _norm_sub_state(sc.get("subState"))

    welcome_idxs = []
    first_val_sec = None
    t0 = _safe_float(vis[0].get("t")) if vis else None

    nav_tabs = []
    seen_tabs = set()
    setup_idxs = []
    setup_snippets = []
    home_feature_frames = []
    settings_frames = []
    secondary_mon = []

    retention_types = []
    retention_pats = []
    for ch in (sc.get("chapters") or []):
        ct = ch.get("type") or ""
        if ct in ("retention", "growth_loop", "cancel_flow") and ct not in retention_types:
            retention_types.append(ct)
        for p in (ch.get("patterns") or []):
            pm = chapters.PATTERN_MAP.get(p) or {}
            if pm.get("group") in ("growth", "retention", "post") and p not in retention_pats:
                retention_pats.append(p)

    for pos, f in enumerate(vis, 1):
        idx = f.get("idx")
        ct = f.get("chapterType") or ""
        tags = f.get("tags") or []
        pats = f.get("patterns") or []
        ocr = f.get("ocrText") or ""
        ocr_l = ocr.lower()

        is_welcome = False
        if sub_state in ("trial", "paid"):
            is_welcome = (
                ct == "post_purchase"
                or "post_sub_welcome" in pats
                or (pos <= 2 and any(w in ocr_l for w in _WELCOME_WORDS))
            )
        elif pos <= 2 and any(w in ocr_l for w in ("welcome to pro", "thank you for subscribing", "pro unlocked")):
            is_welcome = True
        if is_welcome and idx not in welcome_idxs:
            welcome_idxs.append(idx)

        if first_val_sec is None and (ct in ("home", "feature") or "home" in tags or "feature" in tags):
            ft = _safe_float(f.get("t"))
            if t0 is not None and ft is not None and ft >= t0 and t0 >= 0.0:
                first_val_sec = round(ft - t0, 2)

        if ct in ("home", "feature") or "home" in tags or "feature" in tags:
            home_feature_frames.append(f)
            for tb in _extract_tab_labels(f):
                tbl = tb.lower()
                if tbl not in seen_tabs:
                    seen_tabs.add(tbl)
                    nav_tabs.append(tb)

        if ct == "settings" or "settings" in tags:
            settings_frames.append(f)

        if any(w in ocr_l for w in _SETUP_WORDS):
            if idx not in setup_idxs:
                setup_idxs.append(idx)
            if len(setup_snippets) < 3:
                snip = " / ".join(x.strip() for x in ocr.splitlines() if x.strip())[:140]
                if snip:
                    setup_snippets.append(snip)

        if (sub_state in ("trial", "paid") or ct in ("home", "feature")) and ct not in ("settings", "splash"):
            matched_kws = _contains_any(ocr_l, _SECONDARY_STRONG_WORDS)
            if not matched_kws:
                ctx_hits = _contains_any(ocr_l, _SECONDARY_CTX_WORDS)
                if ctx_hits and (_PRICE_TEXT_RE.search(ocr_l) or any(bw in ocr_l for bw in _SECONDARY_BUY_CTX)):
                    matched_kws = ctx_hits
            if matched_kws:
                snip = " / ".join(x.strip() for x in ocr.splitlines() if x.strip())[:140]
                secondary_mon.append({
                    "idx": idx,
                    "keywords": matched_kws,
                    "snippet": snip,
                })

        for p in pats:
            pm = chapters.PATTERN_MAP.get(p) or {}
            if pm.get("group") in ("growth", "retention", "post") and p not in retention_pats:
                retention_pats.append(p)

    settings_text_l = "\n".join((f.get("ocrText") or "").lower() for f in settings_frames)
    has_settings = len(settings_frames) > 0
    settings_has_text = bool(settings_text_l.strip())
    shows_upgrade = bool(
        has_settings and settings_has_text
        and (any(w in settings_text_l for w in _UPGRADE_CTA_WORDS) or bool(_UPGRADE_BARE_RE.search(settings_text_l)))
    )
    shows_manage = bool(has_settings and any(w in settings_text_l for w in _MANAGE_SUB_WORDS))
    shows_restore = bool(has_settings and any(w in settings_text_l for w in _RESTORE_WORDS))
    shows_lang = bool(has_settings and any(w in settings_text_l for w in _LANG_WORDS))
    clean_settings = bool(sub_state in ("trial", "paid") and has_settings and settings_has_text and not shows_upgrade)

    return {
        "sessionId": sc.get("id") or "",
        "sessionName": sc.get("name") or "",
        "subState": sub_state,
        "pairedSessionId": sc.get("pairedSessionId") or "",
        "hasPostPurchaseWelcome": len(welcome_idxs) > 0,
        "welcomeFrameIdxs": welcome_idxs,
        "timeToFirstValueSec": first_val_sec,
        "navigationTabs": nav_tabs,
        "setupGuidance": {
            "present": len(setup_idxs) > 0,
            "frameIdxs": setup_idxs,
            "snippets": setup_snippets,
        },
        "settingsAudit": {
            "hasSettingsScreen": has_settings,
            "frameIdxs": [f.get("idx") for f in settings_frames],
            "showsUpgradeBanner": shows_upgrade,
            "showsManageSubscription": shows_manage,
            "showsRestoreButton": shows_restore,
            "showsLanguageSwitcher": shows_lang,
            "cleanSubscribedSettings": clean_settings,
        },
        "secondaryMonetization": secondary_mon,
        "retentionHooks": {
            "chapterTypes": retention_types,
            "patterns": retention_pats,
        },
        "unlockedFeatureHighlights": _extract_highlights(home_feature_frames, limit=10),
    }


def _pick_representative_sessions(sessions, free_id="", trial_id=""):
    """从流程列表自动选出最具代表性的 Free 与 Trial/Paid 流程对。"""
    free_s = None
    trial_s = None
    by_id = {s.get("id"): s for s in (sessions or []) if s.get("id")}
    if free_id and free_id not in by_id:
        raise LookupError("未找到指定未订阅流程: %s" % free_id)
    if trial_id and trial_id not in by_id:
        raise LookupError("未找到指定试用/付费流程: %s" % trial_id)
    if free_id and trial_id and free_id == trial_id:
        raise ValueError("对比的两个流程 ID 不能相同: %s" % free_id)

    visible_sessions = [s for s in (sessions or []) if _is_visible_session(s)]
    free_cands = [s for s in visible_sessions if _norm_sub_state(s.get("subState")) == "free"]
    trial_cands = [s for s in visible_sessions if _norm_sub_state(s.get("subState")) in ("trial", "paid")]

    if free_id:
        free_s = by_id[free_id]
    if trial_id:
        trial_s = by_id[trial_id]

    if not free_id and not trial_id and free_cands and trial_cands:
        # 优先挑选真正配对的 Free <-> Trial 有效组合，避免旧版孤立多帧 Free 遮蔽最新配对实验
        free_ids = {s.get("id"): s for s in free_cands}
        paired_couples = [
            (free_ids[t["pairedSessionId"]], t)
            for t in trial_cands
            if (t.get("pairedSessionId") or "") in free_ids
        ]
        if paired_couples:
            def _pair_score(pair):
                fs, ts = pair
                return (
                    1 if _norm_sub_state(ts.get("subState")) == "trial" else 0,
                    len([f for f in (ts.get("frames") or []) if not f.get("hidden")]) + len([f for f in (fs.get("frames") or []) if not f.get("hidden")]),
                    ts.get("createdAt") or "",
                )
            free_s, trial_s = max(paired_couples, key=_pair_score)

    if free_s is None and not free_id and free_cands:
        def _f_score(s):
            sc = copy.deepcopy(s)
            chapters.analyze_session(sc)
            fn = sc.get("funnel") or {}
            vis_n = len([f for f in (sc.get("frames") or []) if not f.get("hidden")])
            return (1 if fn.get("paywallCount", 0) > 0 else 0, vis_n, sc.get("createdAt") or "")
        free_s = max(free_cands, key=_f_score)

    if trial_s is None and not trial_id and trial_cands:
        fid = (free_s or {}).get("id") or ""
        def _t_score(s):
            vis_n = len([f for f in (s.get("frames") or []) if not f.get("hidden")])
            return (
                1 if (fid and s.get("pairedSessionId") == fid) else 0,
                1 if _norm_sub_state(s.get("subState")) == "trial" else 0,
                vis_n,
                s.get("createdAt") or "",
            )
        trial_s = max(trial_cands, key=_t_score)
    return free_s, trial_s


def compare_free_vs_trial(bid, free_session=None, trial_session=None):
    """对比同款 App 下未订阅态 (Free) 与已订阅试用/付费态 (Trial/Paid) 的解锁与体验差异。"""
    app = store.get_app(bid)
    if not app:
        raise LookupError("未找到应用: %s" % bid)
    sessions = store.list_sessions(bid)
    f_id = free_session.get("id") if isinstance(free_session, dict) else (free_session or "")
    t_id = trial_session.get("id") if isinstance(trial_session, dict) else (trial_session or "")
    free_s, trial_s = _pick_representative_sessions(sessions, free_id=f_id, trial_id=t_id)

    missing = []
    if not free_s:
        missing.append("free")
    if not trial_s:
        missing.append("trial")

    if missing:
        rec_txt = (
            "建议先录一段未订阅首启流程，再开 0 元试用作两段式接力对比"
            if "free" in missing and "trial" in missing
            else ("缺少试用/付费态录屏：请在采集台切至「已订阅·试用态」补录核心功能与设置页体验" if "trial" in missing
                  else "缺少未订阅态录屏：请补充一段冷启动引导与首墙流程")
        )
        return {
            "bundleId": bid,
            "appName": app.get("name") or bid,
            "comparable": False,
            "missing": missing,
            "freeSessionId": (free_s or {}).get("id") or "",
            "trialSessionId": (trial_s or {}).get("id") or "",
            "recommendation": rec_txt,
        }

    base_diff = chapters.diff_sessions(free_s, trial_s)
    free_ana = analyze_post_paywall_session(free_s, app=app)
    trial_ana = analyze_post_paywall_session(trial_s, app=app)

    free_tabs_l = {x.lower() for x in free_ana["navigationTabs"]}
    new_tabs = [x for x in trial_ana["navigationTabs"] if x.lower() not in free_tabs_l]

    free_hl_l = {x.lower() for x in free_ana["unlockedFeatureHighlights"]}
    new_hl = [x for x in trial_ana["unlockedFeatureHighlights"] if x.lower() not in free_hl_l][:10]

    fn_free = (base_diff.get("sessionA") or {}).get("funnel") or {}
    fn_trial = (base_diff.get("sessionB") or {}).get("funnel") or {}
    pw_free = int(fn_free.get("paywallCount") or 0)
    pw_trial = int(fn_trial.get("paywallCount") or 0)
    trial_vis_frames = [f for f in (trial_s.get("frames") or []) if not f.get("hidden")]
    trial_reached_core = any(
        ct in ("home", "feature", "post_purchase")
        for ct in (c.get("type") or "" for c in ((base_diff.get("sessionB") or {}).get("chapters") or []))
    ) or any(
        any(tg in (f.get("tags") or []) for tg in ("home", "feature"))
        for f in trial_vis_frames
    )
    hard_unlocked = bool(fn_free.get("paywallModel") == "hard" and pw_trial < pw_free and trial_vis_frames and trial_reached_core)

    sa_free = free_ana["settingsAudit"]
    sa_trial = trial_ana["settingsAudit"]
    settings_contrast = {
        "freeShowsUpgradeBanner": sa_free["showsUpgradeBanner"],
        "trialShowsUpgradeBanner": sa_trial["showsUpgradeBanner"],
        "trialShowsManageSubscription": sa_trial["showsManageSubscription"],
        "cleanSubscribedSettings": sa_trial["cleanSubscribedSettings"],
    }

    takeaways = []
    if hard_unlocked:
        takeaways.append("未订阅态为硬付费墙拦截，开通试用后成功解锁核心功能工作台")
    elif pw_free > pw_trial:
        takeaways.append("试用态付费拦截次数由 %d 次降至 %d 次，体验连贯度明显提升" % (pw_free, pw_trial))
    if trial_ana["hasPostPurchaseWelcome"]:
        takeaways.append("购后设置了专属欢迎/开通确认页（第 %s 帧），强化权益获得感" % ",".join(str(x) for x in trial_ana["welcomeFrameIdxs"]))
    if new_tabs:
        takeaways.append("订阅后新增或显现底部导航入口：%s" % "、".join(new_tabs[:5]))
    if sa_trial["cleanSubscribedSettings"]:
        takeaways.append("已订阅态设置页隐藏了升级弹窗/横幅，仅保留极简管理入口")
    elif sa_trial["hasSettingsScreen"] and sa_trial["showsUpgradeBanner"]:
        takeaways.append("已订阅态设置页仍保留升级横幅（可参考改为折叠或仅在免费态展示）")
    if trial_ana["secondaryMonetization"]:
        takeaways.append("试用/付费后存在二次变现（点数/额度包）触发点 %d 处" % len(trial_ana["secondaryMonetization"]))
    if not takeaways:
        takeaways.append("已完成 Free 与 Trial 两段流程结构化对照，可结合具体截图微调自家付费后工作流")

    return {
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "comparable": True,
        "paired": bool(trial_s.get("pairedSessionId") == free_s.get("id")),
        "freeSessionId": free_s.get("id") or "",
        "trialSessionId": trial_s.get("id") or "",
        "baseDiff": base_diff,
        "freeAnalysis": free_ana,
        "trialAnalysis": trial_ana,
        "unlockDiff": {
            "newNavigationTabs": new_tabs,
            "newFeatureHighlights": new_hl,
            "paywallFrictionRemoved": {
                "freePaywallCount": pw_free,
                "trialPaywallCount": pw_trial,
                "hardPaywallUnlocked": hard_unlocked,
            },
            "settingsContrast": settings_contrast,
            "secondaryMonetization": trial_ana["secondaryMonetization"],
        },
        "takeaways": takeaways[:6],
    }


def evaluate_app_readiness(bid, sessions=None, app=None, trials=None, already_analyzed=False):
    """评估单款 App 的调研完备度（0-100）并生成缺失试用态/临期试用防遗漏告警。"""
    app = app or store.get_app(bid)
    if not app:
        raise LookupError("未找到应用: %s" % bid)
    sess_list = sessions if sessions is not None else store.list_sessions(bid)

    sub_states = []
    has_free = False
    has_trial = False
    has_hard_pw = False
    has_deep_ux = False
    total_vis = 0

    for raw_s in sess_list:
        if already_analyzed and "funnel" in raw_s:
            sc = raw_s
        else:
            sc = copy.deepcopy(raw_s)
            chapters.analyze_session(sc)
        vis_cnt = sum(1 for f in (sc.get("frames") or []) if not f.get("hidden"))
        total_vis += vis_cnt
        if vis_cnt > 0:
            ss = _norm_sub_state(sc.get("subState"))
            if ss not in sub_states:
                sub_states.append(ss)
            if ss == "free":
                has_free = True
            if ss in ("trial", "paid"):
                has_trial = True
        fn = sc.get("funnel") or {}
        if fn.get("paywallModel") == "hard":
            has_hard_pw = True
        ux = sc.get("uxMetrics") or {}
        if ux.get("measuredSource") == "video_5fps" or (ux.get("summary") or {}).get("measuredSource") == "video_5fps":
            has_deep_ux = True

    rev = store.get_reviews(bid) or {}
    has_reviews = bool(rev.get("items"))
    snaps = app.get("storeSnapshots") or {}
    has_multi_country = len(snaps) >= 2
    td = app.get("teardown") or {}
    has_teardown = any((v or "").strip() for v in td.values())

    all_trials = store.list_trials() if trials is None else trials
    active_trials = [
        t for t in all_trials
        if (t.get("bundleId") or "").strip() == bid and t.get("urgency") in ("overdue", "urgent", "active")
    ]
    urgent_trials = [t for t in active_trials if t.get("urgency") in ("overdue", "urgent")]

    score = (
        (25 if has_free else 0)
        + (30 if has_trial else 0)
        + (15 if has_reviews else 0)
        + (10 if has_multi_country else 0)
        + (10 if has_deep_ux else 0)
        + (10 if has_teardown else 0)
    )

    warnings = []
    if total_vis == 0:
        warnings.append({
            "code": "NO_CAPTURE",
            "severity": "high",
            "message": "%s 尚无任何实录截图，无法还原真实首墙与核心交互" % (app.get("name") or bid),
            "action": "capture_free",
        })
    if has_hard_pw and not has_trial:
        warnings.append({
            "code": "HARD_PAYWALL_NO_TRIAL",
            "severity": "high",
            "message": "%s 命中硬付费墙且缺少试用/付费态 (trial) 录屏，付费后核心体验处于盲区" % (app.get("name") or bid),
            "action": "capture_trial",
        })
    elif has_free and not has_trial:
        warnings.append({
            "code": "MISSING_TRIAL_SESSION",
            "severity": "medium",
            "message": "%s 仅录有未订阅态流程，建议补录一段 0 元试用态体验以对照解锁差异" % (app.get("name") or bid),
            "action": "capture_trial",
        })
    elif has_trial and not has_free:
        warnings.append({
            "code": "MISSING_FREE_SESSION",
            "severity": "medium",
            "message": "%s 仅录有试用/付费态流程，建议补充一段未订阅态以完整还原冷启动首墙转化路径" % (app.get("name") or bid),
            "action": "capture_free",
        })
    for t0 in urgent_trials:
        warnings.append({
            "code": "TRIAL_CANCEL_URGENT",
            "severity": "high",
            "message": "%s 有即将到期或超期的免费试用（%s · 最晚 %s 取消）：%s" % (
                app.get("name") or bid, t0.get("planName") or "订阅", t0.get("cancelBy") or "-", t0.get("statusText") or ""
            ),
            "action": "cancel_trial",
            "trialId": t0.get("id") or "",
        })
    if not has_reviews:
        warnings.append({
            "code": "NO_REVIEWS",
            "severity": "low",
            "message": "尚未拉取 App Store 近期评论，建议补充 1–3★ 差评痛点挖掘",
            "action": "fetch_reviews",
        })
    if not has_multi_country:
        warnings.append({
            "code": "SINGLE_COUNTRY_PRICING",
            "severity": "low",
            "message": "当前仅单地区定价数据，建议一键抓齐 US/CN/JP/TW 多区价格矩阵",
            "action": "fetch_snapshots",
        })

    has_high = any(w["severity"] == "high" for w in warnings)
    level = "READY" if (not has_high and score >= 80) else ("PARTIAL" if score >= 40 else "INCOMPLETE")

    return {
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "level": level,
        "score": score,
        "sessionCount": len(sess_list),
        "screenCount": total_vis,
        "hasFreeSession": has_free,
        "hasTrialSession": has_trial,
        "subStates": sub_states,
        "hasHardPaywall": has_hard_pw,
        "hasReviews": has_reviews,
        "hasMultiCountryPricing": has_multi_country,
        "hasDeepUxMetrics": has_deep_ux,
        "hasTeardown": has_teardown,
        "activeTrials": active_trials,
        "warnings": warnings,
    }


def evaluate_blueprint_readiness(slug):
    """聚合评估立项蓝图关联竞品的整体调研完备度与待取消试用风险。"""
    from . import blueprints
    bp = blueprints.get_blueprint(slug)
    if not bp:
        raise LookupError("找不到立项蓝图: %s" % slug)

    bids = []
    seen_bids = set()
    for b in (bp.get("competitorBundleIds") or []):
        bs = str(b or "").strip()
        if bs and bs not in seen_bids:
            seen_bids.add(bs)
            bids.append(bs)

    per_comp = []
    captured_cnt = 0
    trial_cnt = 0
    scores = []
    warnings = []
    all_trials = store.list_trials()

    for bid in bids:
        app_obj = store.get_app(bid)
        if not app_obj:
            scores.append(0)
            warnings.append({
                "code": "COMPETITOR_NOT_IN_LIB",
                "severity": "medium",
                "bundleId": bid,
                "message": "关联竞品 %s 尚未入库" % bid,
            })
            continue
        rd = evaluate_app_readiness(bid, app=app_obj, trials=all_trials)
        per_comp.append(rd)
        scores.append(rd["score"])
        if rd["screenCount"] > 0:
            captured_cnt += 1
        if rd["hasTrialSession"]:
            trial_cnt += 1
        for w in rd["warnings"]:
            if w["severity"] in ("high", "medium"):
                warnings.append(dict(w, bundleId=bid, appName=rd["appName"]))

    if len(per_comp) < 2:
        warnings.append({
            "code": "FEW_COMPETITORS",
            "severity": "high" if len(per_comp) == 0 else "medium",
            "message": "当前仅关联 %d 款入库竞品，建议至少关联 2 款头部竞品再定稿方案" % len(per_comp),
        })
    if per_comp and trial_cnt == 0:
        warnings.append({
            "code": "BLUEPRINT_NO_TRIAL_EVIDENCE",
            "severity": "high",
            "message": "所有关联竞品均无试用/付费态 (trial) 录屏，付费后体验与设置页设计缺一手实证",
        })

    urgent_trials = [t for t in all_trials if t.get("urgency") in ("overdue", "urgent")]
    avg_score = int(round(sum(scores) / float(len(scores)))) if scores else 0
    has_high = any(w.get("severity") == "high" for w in warnings)
    if not per_comp or avg_score < 35:
        status = "INCOMPLETE"
    elif has_high or avg_score < 75:
        status = "WARN"
    else:
        status = "READY"

    return {
        "slug": bp["slug"],
        "name": bp.get("name") or bp["slug"],
        "status": status,
        "score": avg_score,
        "competitorCount": len(per_comp),
        "totalCompetitorCount": len(bids),
        "capturedCompetitorCount": captured_cnt,
        "trialCoveredCompetitorCount": trial_cnt,
        "warnings": warnings,
        "perCompetitor": per_comp,
        "urgentTrials": urgent_trials,
    }


def _pick_suggested_trial_sku(app):
    pa = pricing.analyze_app_pricing(app)
    items = pa.get("items") or []
    trial_items = [x for x in items if x.get("trialDays")]
    pick = None
    if trial_items:
        annual_tr = [x for x in trial_items if x.get("cycle") == "annual"]
        pick = annual_tr[0] if annual_tr else trial_items[0]
    elif items:
        annual_all = [x for x in items if x.get("cycle") == "annual"]
        pick = annual_all[0] if annual_all else items[0]
    days = int((pick or {}).get("trialDays") or (pa.get("trialDaysOptions") or [3])[0] or 3)
    _, days, exp_d, cancel_d = store._compute_trial_dates(None, days)
    return {
        "planName": (pick or {}).get("name") or "Pro 免费试用",
        "price": (pick or {}).get("price") or "",
        "trialDays": max(1, days),
        "country": (app.get("storeCountry") or "us").lower(),
        "expiresAt": exp_d.isoformat(),
        "cancelBy": cancel_d.isoformat(),
    }


def build_handoff_payload(bid, sid, stop_reason="", stop_detail=""):
    """在采集/自动巡航结束时，构造付费墙接力与试用订阅防忘提醒决策负载。"""
    app = store.get_app(bid) or {"bundleId": bid, "name": bid}
    sessions = store.list_sessions(bid)
    cur = next((s for s in sessions if s.get("id") == sid), None) or store.get_session(bid, sid) or {}
    sc = copy.deepcopy(cur)
    if sc.get("frames"):
        chapters.analyze_session(sc)
    fn = sc.get("funnel") or {}
    sub_state = _norm_sub_state(sc.get("subState"))
    has_existing_trial = any(
        _norm_sub_state(s.get("subState")) in ("trial", "paid") and _is_visible_session(s)
        for s in sessions
    )
    hit_paywall = int(fn.get("paywallCount") or 0) > 0 or bool(fn.get("hasExitOffer"))
    reasons_prompt = ("hard_paywall_handoff", "purchase_popup_blocked", "explore_completed", "max_steps_reached", "manual_stop")

    should_prompt = bool(
        sub_state == "free"
        and not has_existing_trial
        and (
            stop_reason in ("hard_paywall_handoff", "purchase_popup_blocked")
            or (stop_reason in reasons_prompt and hit_paywall)
        )
    )

    active_trial = next(
        (t for t in store.list_trials() if (t.get("bundleId") or "").strip() == bid and t.get("urgency") in ("overdue", "urgent", "active")),
        None,
    )
    suggested = _pick_suggested_trial_sku(app)

    if sub_state in ("trial", "paid"):
        headline = "已订阅/试用态流程已保存"
        detail = stop_detail or "可在应用详情页点击「Free vs Trial 解锁对照」查看付费后对比结论。"
    elif stop_reason in ("hard_paywall_handoff", "purchase_popup_blocked"):
        headline = "检测到硬付费墙，已安全暂停 —— 建议接力补录试用后体验"
        detail = stop_detail or "当前流程在付费墙拦截，可手动开启 0 元试用、立即取消续订并切至「试用态」不重杀 App 续录。"
    elif hit_paywall:
        headline = "未订阅流程已录得付费墙 —— 是否顺手体验并记录订阅后功能？"
        detail = stop_detail or "该 App 尚无「已订阅·试用态」对比流程，建议接力补录付费后核心体验并登记防忘取消提醒。"
    else:
        headline = "未订阅流程已保存"
        detail = stop_detail or ""

    return {
        "shouldPrompt": should_prompt,
        "canSwitchToTrial": bool(sub_state == "free"),
        "subState": sub_state,
        "reason": stop_reason or "",
        "headline": headline,
        "detail": detail,
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "freeSessionId": sid or "",
        "hasExistingTrialSession": has_existing_trial,
        "activeTrial": active_trial,
        "suggestedTrial": suggested,
    }


# ---------- 双阶段全链路节点模型（试用前 / 未订阅 vs 试用 / 订阅后） ----------

JOURNEY_NODE_SPECS = [
    # 阶段 1：试用前 / 未订阅（pre_sub / free）
    {
        "id": "splash",
        "phase": "pre_sub",
        "label": "启动页",
        "short": "启动",
        "desc": "冷启动闪屏、品牌首屏或加载欢迎页",
        "chapterType": "splash",
        "matchChapterTypes": ["splash"],
        "defaultTags": ["splash"],
        "matchTags": ["splash"],
    },
    {
        "id": "value_prop",
        "phase": "pre_sub",
        "label": "价值引导",
        "short": "引导",
        "desc": "核心卖点轮播、效果对比、预热背书与定制加载",
        "chapterType": "value_prop",
        "matchChapterTypes": ["value_prop", "warmup", "personalizing"],
        "defaultTags": ["onboarding"],
        "matchTags": ["onboarding"],
    },
    {
        "id": "quiz",
        "phase": "pre_sub",
        "label": "问卷定制",
        "short": "问卷",
        "desc": "目标/习惯多步诊断问答与个性化方案生成",
        "chapterType": "quiz",
        "matchChapterTypes": ["quiz"],
        "defaultTags": ["quiz"],
        "matchTags": ["quiz"],
    },
    {
        "id": "permission",
        "phase": "pre_sub",
        "label": "权限/登录",
        "short": "权限",
        "desc": "通知/ATT/相机系统权限请求或 Apple/邮箱注册登录",
        "chapterType": "permission",
        "matchChapterTypes": ["permission", "signup"],
        "defaultTags": ["permission"],
        "matchTags": ["permission", "signup"],
    },
    {
        "id": "paywall",
        "phase": "pre_sub",
        "label": "首堵付费墙",
        "short": "付费墙",
        "desc": "冷启动主付费墙、多档定价、试用开关或时间轴",
        "chapterType": "paywall",
        "matchChapterTypes": ["paywall"],
        "defaultTags": ["paywall"],
        "matchTags": ["paywall"],
    },
    {
        "id": "exit_offer",
        "phase": "pre_sub",
        "label": "关墙挽留",
        "short": "关墙挽留",
        "desc": "关闭首堵付费墙时的折扣挽留弹窗或二次确认",
        "chapterType": "exit_offer",
        "matchChapterTypes": ["exit_offer"],
        "defaultTags": ["offer"],
        "matchTags": ["offer"],
    },
    {
        "id": "free_home",
        "phase": "pre_sub",
        "label": "关墙首页/模块",
        "short": "免费首页",
        "desc": "关掉付费墙后进入的 App 内部首页、底部各 Tab 模块与升级 Banner 布局",
        "chapterType": "home",
        "matchChapterTypes": ["home"],
        "defaultTags": ["home"],
        "matchTags": ["home"],
    },
    {
        "id": "free_feature",
        "phase": "pre_sub",
        "label": "未付费功能权限",
        "short": "免费权限",
        "desc": "未付费用户的实际可用功能、次数/额度/水印限制及各模块带锁状态",
        "chapterType": "feature",
        "matchChapterTypes": ["feature", "settings"],
        "defaultTags": ["feature"],
        "matchTags": ["feature", "settings"],
    },
    {
        "id": "inapp_paywall",
        "phase": "pre_sub",
        "label": "二次触发付费墙",
        "short": "二次弹墙",
        "desc": "在 App 内部点锁定功能、导出、超额或升级入口时再次弹出的场景化付费墙",
        "chapterType": "paywall",
        "matchChapterTypes": [],
        "defaultTags": ["paywall"],
        "matchTags": [],
    },
    # 阶段 2：试用 / 订阅后（post_sub / trial & paid）
    {
        "id": "post_purchase",
        "phase": "post_sub",
        "label": "购后欢迎",
        "short": "购后欢迎",
        "desc": "开通试用/订阅后的专属欢迎页、权益激活与引导",
        "chapterType": "post_purchase",
        "matchChapterTypes": ["post_purchase"],
        "defaultTags": ["onboarding"],
        "matchTags": [],
    },
    {
        "id": "home",
        "phase": "post_sub",
        "label": "解锁首页",
        "short": "解锁首页",
        "desc": "Pro 状态下的主工作台与完整底部导航 Tab",
        "chapterType": "home",
        "matchChapterTypes": ["home"],
        "defaultTags": ["home"],
        "matchTags": ["home"],
    },
    {
        "id": "feature",
        "phase": "post_sub",
        "label": "核心付费功能",
        "short": "核心功能",
        "desc": "解锁后的 Pro 核心体验、高级模型或导出能力",
        "chapterType": "feature",
        "matchChapterTypes": ["feature"],
        "defaultTags": ["feature"],
        "matchTags": ["feature"],
    },
    {
        "id": "setup_retention",
        "phase": "post_sub",
        "label": "上手/留存",
        "short": "留存组件",
        "desc": "小组件引导、打卡提醒、邀请裂变或配置向导",
        "chapterType": "retention",
        "matchChapterTypes": ["retention", "growth_loop"],
        "defaultTags": ["retention"],
        "matchTags": ["retention", "growth"],
    },
    {
        "id": "settings",
        "phase": "post_sub",
        "label": "已订阅设置",
        "short": "设置页",
        "desc": "已订阅态个人中心、是否隐藏升级入口及订阅管理",
        "chapterType": "settings",
        "matchChapterTypes": ["settings"],
        "defaultTags": ["settings"],
        "matchTags": ["settings"],
    },
    {
        "id": "secondary_cancel",
        "phase": "post_sub",
        "label": "加购/取消挽留",
        "short": "加购挽留",
        "desc": "付费后二次变现点数包，或取消订阅时的挽留折扣",
        "chapterType": "cancel_flow",
        "matchChapterTypes": ["cancel_flow", "paywall", "exit_offer"],
        "defaultTags": ["retention"],
        "matchTags": ["offer"],
    },
]
JOURNEY_NODE_MAP = {n["id"]: n for n in JOURNEY_NODE_SPECS}


def normalize_checkpoint(raw, sub_state=""):
    """标准化一键节点打点载荷，兼容预设 node ID 与自定义标签。返回规范化 dict 或 None。"""
    if not raw:
        return None
    if isinstance(raw, str):
        raw = {"node": raw}
    if not isinstance(raw, dict):
        return None

    node_id = str(raw.get("node") or raw.get("id") or "").strip().lower()
    spec = JOURNEY_NODE_MAP.get(node_id)
    phase = str(raw.get("phase") or (spec["phase"] if spec else "")).strip().lower()
    if phase not in ("pre_sub", "post_sub"):
        ss = _norm_sub_state(sub_state)
        phase = "post_sub" if ss in ("trial", "paid") else "pre_sub"

    label = str(raw.get("label") or (spec["label"] if spec else node_id)).strip()[:40]
    ch_type = str(raw.get("chapterType") or (spec["chapterType"] if spec else "")).strip()
    if ch_type not in chapters.CHAPTER_TYPE_MAP:
        ch_type = spec["chapterType"] if spec else ""

    raw_tags = raw.get("tags")
    tags = []
    if isinstance(raw_tags, list):
        for tg in raw_tags:
            t_clean = str(tg or "").strip()
            if t_clean in store.TAG_MAP and t_clean not in tags:
                tags.append(t_clean)
    if not tags and spec:
        tags = list(spec["defaultTags"])

    note = str(raw.get("note") or "").strip()[:300]
    if not node_id and not label and not ch_type and not tags and not note:
        return None

    return {
        "node": node_id or ch_type or "custom",
        "label": label or (chapters.CHAPTER_TYPE_MAP.get(ch_type, {}).get("name") or "关键节点"),
        "phase": phase,
        "chapterType": ch_type,
        "tags": tags,
        "note": note,
    }


_INAPP_PAYWALL_PLACEMENTS = {
    "feature_gate", "usage_quota", "settings_upgrade",
    "export_gate", "banner_upsell", "secondary_paywall",
}


def _is_inapp_frame(frame):
    """判断单帧是否已进入 App 内部（首页/功能模块/设置页）。"""
    cp = frame.get("checkpoint")
    if isinstance(cp, dict) and cp.get("node") in ("free_home", "free_feature", "home", "feature", "settings"):
        return True
    ct = (frame.get("chapterType") or "").strip()
    if ct in ("home", "feature", "settings"):
        return True
    tags = set(frame.get("tags") or [])
    return bool(tags & {"home", "feature", "settings"})


def _match_frame_to_node(frame, spec, phase, seen_inapp_before=False):
    """判断单帧是否命中指定阶段节点（优先显式 checkpoint，其次章节类型/标签/位置/时序）。"""
    cp = frame.get("checkpoint")
    cp_node = cp.get("node") if isinstance(cp, dict) else ""
    if cp_node == spec["id"]:
        return True
    # 若该帧已显式打点为同阶段其他标准节点，不重复串台命中
    if cp_node and cp_node in JOURNEY_NODE_MAP and JOURNEY_NODE_MAP[cp_node]["phase"] == phase:
        return False

    ct = (frame.get("chapterType") or "").strip()
    tags = set(frame.get("tags") or [])
    pats = set(frame.get("patterns") or [])
    placement = (frame.get("placement") or "").strip()
    nid = spec["id"]

    if phase == "pre_sub":
        if nid == "exit_offer":
            return ct == "exit_offer" or "offer" in tags or "exit_discount" in pats or placement == "exit_offer"
        if nid == "inapp_paywall":
            if placement in _INAPP_PAYWALL_PLACEMENTS:
                return True
            if seen_inapp_before and (ct == "paywall" or "paywall" in tags):
                return True
            return False
        if nid == "paywall":
            if placement in _INAPP_PAYWALL_PLACEMENTS or seen_inapp_before:
                return False
            return ct == "paywall" or "paywall" in tags
        return (ct in spec["matchChapterTypes"]) or bool(tags & set(spec["matchTags"]))

    # post_sub 阶段
    if nid == "post_purchase":
        return ct == "post_purchase" or "post_sub_welcome" in pats
    if nid == "secondary_cancel":
        if ct in ("cancel_flow", "exit_offer") or "cancel_save_offer" in pats:
            return True
        if ct == "paywall" or "paywall" in tags or "offer" in tags:
            return True
        raw_l = (frame.get("ocrText") or "").lower()
        if any(k in raw_l for k in _SECONDARY_STRONG_WORDS):
            return True
        return False
    return (ct in spec["matchChapterTypes"]) or bool(tags & set(spec["matchTags"]))


def evaluate_session_checkpoints(sess):
    """计算单条流程命中的阶段与节点覆盖明细（只读，不修改原 sess）。"""
    sc = copy.deepcopy(sess or {})
    if sc.get("frames"):
        chapters.analyze_session(sc)
    ss = _norm_sub_state(sc.get("subState"))
    phase = "post_sub" if ss in ("trial", "paid") else "pre_sub"
    vis = [f for f in (sc.get("frames") or []) if not f.get("hidden")]
    specs = [n for n in JOURNEY_NODE_SPECS if n["phase"] == phase]
    covered = []
    node_frames = {}
    for sp in specs:
        hits = []
        seen_inapp = False
        for f in vis:
            if _match_frame_to_node(f, sp, phase, seen_inapp_before=seen_inapp):
                hits.append(f.get("idx"))
            if _is_inapp_frame(f):
                seen_inapp = True
        if hits:
            covered.append(sp["id"])
            node_frames[sp["id"]] = hits
    return {
        "phase": phase,
        "subState": ss,
        "coveredNodes": covered,
        "nodeFrames": node_frames,
        "totalNodes": len(specs),
        "coveredCount": len(covered),
    }


def build_app_journey(bid, app=None, sessions=None):
    """构建 App 的双阶段（试用前 vs 试用/订阅后）全链路节点覆盖看板数据（严格只读零写盘）。"""
    app = app or store.get_app(bid)
    if not app:
        raise LookupError("未找到应用: %s" % bid)
    sess_list = sessions if sessions is not None else store.list_sessions(bid)

    analyzed_by_phase = {"pre_sub": [], "post_sub": []}
    for raw_s in sess_list:
        sc = copy.deepcopy(raw_s)
        if sc.get("frames"):
            chapters.analyze_session(sc)
        ss = _norm_sub_state(sc.get("subState"))
        phase = "post_sub" if ss in ("trial", "paid") else "pre_sub"
        analyzed_by_phase[phase].append(sc)

    def _build_phase(phase_id, title, subtitle):
        p_sessions = analyzed_by_phase[phase_id]
        specs = [n for n in JOURNEY_NODE_SPECS if n["phase"] == phase_id]
        nodes_out = []
        covered_cnt = 0
        total_frames = 0
        sess_briefs = []
        for s in p_sessions:
            vis = [f for f in (s.get("frames") or []) if not f.get("hidden")]
            total_frames += len(vis)
            sess_briefs.append({
                "id": s.get("id") or "",
                "name": s.get("name") or "",
                "subState": _norm_sub_state(s.get("subState")),
                "pairedSessionId": s.get("pairedSessionId") or "",
                "frameCount": len(vis),
                "createdAt": s.get("createdAt") or "",
            })

        for sp in specs:
            matches = []
            for s in p_sessions:
                sid = s.get("id") or ""
                sname = s.get("name") or sid
                seen_inapp = False
                for f in (s.get("frames") or []):
                    if f.get("hidden"):
                        continue
                    if _match_frame_to_node(f, sp, phase_id, seen_inapp_before=seen_inapp):
                        matches.append({
                            "sessionId": sid,
                            "sessionName": sname,
                            "frameIdx": f.get("idx"),
                            "t": f.get("t", 0),
                            "thumbUrl": store.frame_url(bid, sid, f["thumb"]) if f.get("thumb") else "",
                            "manual": bool(isinstance(f.get("checkpoint"), dict) and f["checkpoint"].get("node") == sp["id"]),
                        })
                    if _is_inapp_frame(f):
                        seen_inapp = True
            is_cov = len(matches) > 0
            if is_cov:
                covered_cnt += 1
            nodes_out.append({
                "id": sp["id"],
                "phase": phase_id,
                "label": sp["label"],
                "short": sp["short"],
                "desc": sp["desc"],
                "chapterType": sp["chapterType"],
                "defaultTags": list(sp["defaultTags"]),
                "covered": is_cov,
                "count": len(matches),
                "sample": matches[-1] if matches else None,
            })

        pct = int(round(covered_cnt * 100.0 / float(len(specs)))) if specs else 0
        return {
            "id": phase_id,
            "title": title,
            "subtitle": subtitle,
            "sessionCount": len(p_sessions),
            "frameCount": total_frames,
            "coveredCount": covered_cnt,
            "totalNodes": len(specs),
            "coveragePct": pct,
            "latestSessionId": sess_briefs[-1]["id"] if sess_briefs else "",
            "sessions": sess_briefs,
            "nodes": nodes_out,
        }

    pre = _build_phase("pre_sub", "试用前 / 未订阅态", "冷启动 → 首堵付费墙 → 关墙进 App 测各模块权限与二次弹墙")
    post = _build_phase("post_sub", "试用 / 订阅后", "从购后欢迎到解锁功能、设置页与取消挽留")
    perm_timeline = extract_permission_timeline(analyzed_by_phase)

    if pre["sessionCount"] == 0:
        next_rec = {
            "phase": "pre_sub",
            "subState": "free",
            "title": "建议先录制「试用前 / 未订阅态」完整冷启动路径",
            "pairedSessionId": "",
        }
    elif post["sessionCount"] == 0:
        next_rec = {
            "phase": "post_sub",
            "subState": "trial",
            "title": "未订阅路径已就绪，建议开启 0 元试用后接力录制「试用 / 订阅后」节点",
            "pairedSessionId": pre["latestSessionId"],
        }
    elif post["coveredCount"] < post["totalNodes"]:
        missing_post = [n["label"] for n in post["nodes"] if not n["covered"]][:3]
        next_rec = {
            "phase": "post_sub",
            "subState": "trial",
            "title": "订阅后尚缺节点：%s" % "、".join(missing_post),
            "pairedSessionId": pre["latestSessionId"],
        }
    elif pre["coveredCount"] < pre["totalNodes"]:
        missing_pre = [n["label"] for n in pre["nodes"] if not n["covered"]][:3]
        next_rec = {
            "phase": "pre_sub",
            "subState": "free",
            "title": "试用前尚缺节点：%s" % "、".join(missing_pre),
            "pairedSessionId": "",
        }
    else:
        next_rec = {
            "phase": "done",
            "subState": "trial",
            "title": "双阶段 %d 个核心节点已全部覆盖，可直接前往详情页查看 Free vs Trial 拆解" % (
                pre["totalNodes"] + post["totalNodes"],
            ),
            "pairedSessionId": pre["latestSessionId"],
        }

    return {
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "phases": {
            "pre_sub": pre,
            "post_sub": post,
        },
        "totalCovered": pre["coveredCount"] + post["coveredCount"],
        "totalNodes": pre["totalNodes"] + post["totalNodes"],
        "latestFreeSessionId": pre["latestSessionId"],
        "latestPostSessionId": post["latestSessionId"],
        "nextRecommendation": next_rec,
        "permissionTimeline": perm_timeline,
    }


_PERM_TYPE_RULES = (
    ("ATT 跟踪", ("track your activity", "allow tracking", "ask app not to track", "跟踪你在其他", "追蹤你在其他", "请求跟踪", "允许跟踪", "允许追踪")),
    ("推送通知", ("notifications", "发送通知", "發送通知", "推送通知", "开启通知", "允许通知", "通知权限")),
    ("相机", ("camera", "相机", "相機", "拍照")),
    ("相册/照片", ("photos", "photo library", "照片", "相册", "相冊")),
    ("麦克风", ("microphone", "麦克风", "麥克風", "语音权限")),
    ("定位", ("location", "位置", "定位")),
    ("本地网络/蓝牙", ("local network", "bluetooth", "本地网络", "蓝牙", "藍牙", "无线数据")),
    ("通讯录/日历", ("contacts", "calendar", "通讯录", "日历", "行事曆")),
)

_PERM_OCR_HINTS = (
    "would like to send you notifications", "would like to access", "would like to use",
    "would like permission to track", "track your activity", "ask app not to track",
    "想要给您发送通知", "想要向您发送通知", "请求跟踪", "跟踪你在其他", "想访问您的", "使用您的位置",
)


def _classify_permission_type(frame):
    txt = ((frame.get("ocrText") or "") + " " + (frame.get("note") or "")).lower()
    cp = frame.get("checkpoint")
    if isinstance(cp, dict):
        txt += " " + (cp.get("note") or "").lower() + " " + (cp.get("label") or "").lower()
    for label, keys in _PERM_TYPE_RULES:
        if any(k in txt for k in keys):
            return label
    return "系统权限"


def _is_permission_frame(frame):
    cp = frame.get("checkpoint")
    if isinstance(cp, dict) and cp.get("node") == "permission":
        return True
    if (frame.get("chapterType") or "").strip() == "permission":
        return True
    if "permission" in (frame.get("tags") or []):
        return True
    txt = (frame.get("ocrText") or "").lower()
    return any(k in txt for k in _PERM_OCR_HINTS)


def extract_permission_timeline(analyzed_by_phase):
    """感知各权限弹窗在流程中的弹出时机（冷启动即弹 / 引导中 / 付费墙前 / 关墙进 App 后按需弹出）。"""
    events = []
    for phase_id in ("pre_sub", "post_sub"):
        for s in (analyzed_by_phase.get(phase_id) or []):
            vis = [f for f in (s.get("frames") or []) if not f.get("hidden")]
            if not vis:
                continue
            first_pw_pos = None
            first_inapp_pos = None
            for pos, f in enumerate(vis, 1):
                ct = (f.get("chapterType") or "").strip()
                tags = set(f.get("tags") or [])
                cp_node = (f.get("checkpoint") or {}).get("node") if isinstance(f.get("checkpoint"), dict) else ""
                if first_pw_pos is None and (ct == "paywall" or "paywall" in tags or cp_node == "paywall"):
                    first_pw_pos = pos
                if first_inapp_pos is None and _is_inapp_frame(f):
                    first_inapp_pos = pos

            total_steps = len(vis)
            for pos, f in enumerate(vis, 1):
                if not _is_permission_frame(f):
                    continue
                perm_type = _classify_permission_type(f)
                before_pw = (pos < first_pw_pos) if first_pw_pos is not None else None
                if phase_id == "post_sub":
                    stage = "post_sub"
                    stage_label = "订阅/试用后弹出"
                    risk = "low"
                elif first_inapp_pos is not None and pos >= first_inapp_pos:
                    stage = "after_paywall_inapp"
                    stage_label = "进 App 后按需弹出"
                    risk = "low"
                elif pos <= 2 and (first_pw_pos is None or pos < first_pw_pos):
                    stage = "before_onboarding"
                    stage_label = "冷启动即弹"
                    risk = "high"
                elif first_pw_pos is not None and pos == first_pw_pos - 1:
                    stage = "right_before_paywall"
                    stage_label = "付费墙前一步"
                    risk = "mid"
                elif first_pw_pos is not None and pos < first_pw_pos:
                    stage = "during_onboarding"
                    stage_label = "引导/问卷中弹出"
                    risk = "mid"
                else:
                    stage = "pre_sub_other"
                    stage_label = "未订阅流程中"
                    risk = "mid"

                events.append({
                    "phase": phase_id,
                    "sessionId": s.get("id") or "",
                    "frameIdx": f.get("idx"),
                    "step": pos,
                    "totalSteps": total_steps,
                    "t": f.get("t", 0),
                    "permType": perm_type,
                    "stage": stage,
                    "stageLabel": stage_label,
                    "risk": risk,
                    "beforeFirstPaywall": before_pw,
                })

    high_cnt = sum(1 for e in events if e["risk"] == "high")
    inapp_cnt = sum(1 for e in events if e["stage"] == "after_paywall_inapp")
    if not events:
        summary = "暂未捕捉到系统权限弹窗"
    elif high_cnt > 0:
        summary = "检测到 %d 次权限弹窗，其中 %d 次在冷启动首屏即弹（较高流失风险）" % (len(events), high_cnt)
    elif inapp_cnt == len(events):
        summary = "检测到 %d 次权限弹窗，均在进入 App 后按需触发（低摩擦推荐策略）" % len(events)
    else:
        summary = "检测到 %d 次权限弹窗（引导/付费墙前触发为主）" % len(events)

    return {
        "count": len(events),
        "events": events,
        "summary": summary,
    }
