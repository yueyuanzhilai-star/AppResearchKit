"""核心拆解分析引擎（P11）：严格只读、零写盘、零外部 API。

整合四类高价值拆解视角：
1. frictionAudit：冷启动转化摩擦与权限弹出时机体检（启动 → 权限 → 问卷 → 登录 → 首墙 → 关墙 → 二次弹墙 → 订阅解锁）
2. entitlementMatrix：免费版 vs 订阅后权限边界对照（免费可见模块、额度/水印/锁标限制、订阅新增解锁能力）
3. paywallComparison：多堵付费墙策略对比（首堵付费墙 vs 关墙挽留 vs App 内二次弹墙 vs 取消挽留）
4. draftTeardown：基于一手实录与商店/评论数据一键生成 8 维结构化拆解初稿（带 [#帧号] 实证锚点）
"""
import copy
import re

from . import chapters, monetization, post_paywall, pricing, store

_LIMIT_CUES = (
    "pro only", "upgrade to pro", "unlock all", "limit reached", "daily limit",
    "free limit", "watermark", "credits left", "remaining", "locked", "premium only",
    "升级", "解锁全部", "仅限会员", "会员专享", "免费次数", "剩余次数", "额度", "去水印", "水印", "上限", "受限",
)

_SLOT_LABELS = {
    "cold_launch": "首堵付费墙",
    "exit_offer": "关墙挽留",
    "inapp_paywall": "App 内二次弹墙",
    "settings_upgrade": "设置页升级",
    "cancel_save": "取消订阅挽留",
}


def _extract_prices_from_anatomy(ana, raw_text=""):
    prices = []
    for p in (ana.get("plans") or []):
        pr = (p.get("price") or "").strip()
        cy = (p.get("cycle") or "").strip()
        if pr:
            prices.append("%s%s" % (pr, ("/" + cy) if cy else ""))
    if not prices and raw_text:
        for m in re.findall(r"(?:US\$|\$|¥|￥|€|£)\s?\d+(?:[.,]\d{1,2})?", raw_text):
            if m not in prices:
                prices.append(m.strip())
    return prices[:4]


def _extract_min_price_num(prices):
    nums = []
    for p in (prices or []):
        m = re.search(r"(\d+(?:\.\d{1,2})?)", str(p).replace(",", "."))
        if m:
            try:
                nums.append(float(m.group(1)))
            except ValueError:
                pass
    return min(nums) if nums else None


def _classify_paywall_slot(frame, phase_id, seen_inapp):
    cp_node = (frame.get("checkpoint") or {}).get("node") if isinstance(frame.get("checkpoint"), dict) else ""
    ct = (frame.get("chapterType") or "").strip()
    pl = (frame.get("placement") or "").strip()
    tags = set(frame.get("tags") or [])

    if phase_id == "post_sub":
        if cp_node == "secondary_cancel" or ct in ("cancel_flow", "exit_offer") or pl == "cancel_save":
            return "cancel_save"
        return "inapp_paywall"

    if cp_node == "inapp_paywall" or pl in ("feature_gate", "usage_quota", "export_gate", "banner_upsell", "secondary_paywall"):
        return "inapp_paywall"
    if pl == "settings_upgrade":
        return "settings_upgrade"
    if cp_node == "exit_offer" or ct == "exit_offer" or pl == "exit_offer" or ("offer" in tags and ct != "paywall"):
        return "exit_offer"
    if seen_inapp:
        return "inapp_paywall"
    return "cold_launch"


def _build_paywall_comparison(bid, analyzed_by_phase):
    items = []
    slot_counts = {k: 0 for k in _SLOT_LABELS}

    for phase_id in ("pre_sub", "post_sub"):
        for s in (analyzed_by_phase.get(phase_id) or []):
            sid = s.get("id") or ""
            ss = post_paywall._norm_sub_state(s.get("subState"))
            vis = [f for f in (s.get("frames") or []) if not f.get("hidden")]
            seen_inapp = False
            for pos, f in enumerate(vis, 1):
                ct = (f.get("chapterType") or "").strip()
                tags = set(f.get("tags") or [])
                cp_node = (f.get("checkpoint") or {}).get("node") if isinstance(f.get("checkpoint"), dict) else ""
                is_pw = (
                    ct in ("paywall", "exit_offer", "cancel_flow")
                    or bool(tags & {"paywall", "offer"})
                    or cp_node in ("paywall", "exit_offer", "inapp_paywall", "secondary_cancel")
                )
                if is_pw:
                    slot = _classify_paywall_slot(f, phase_id, seen_inapp)
                    slot_counts[slot] = slot_counts.get(slot, 0) + 1
                    ana = f.get("paywallAnatomy")
                    if not isinstance(ana, dict) or not ana:
                        try:
                            ana = monetization.extract_paywall_anatomy(f)
                        except Exception:
                            ana = {}
                    raw_txt = f.get("ocrText") or ""
                    prices = _extract_prices_from_anatomy(ana, raw_txt)
                    disc = (ana.get("discountBadge") or "").strip()
                    if not disc:
                        dm = re.search(r"(\d{1,2}%\s*(?:off|discount)|省\s*\d+%|立减\s*\d+%?|半价|50%)", raw_txt, re.I)
                        if dm:
                            disc = dm.group(1)
                    trial_txt = (ana.get("trialText") or "").strip()
                    if not trial_txt:
                        tm = re.search(r"(\d+\s*(?:day|days|天|日)\s*(?:free|免费)?\s*(?:trial|试用|體驗|体验)?)", raw_txt, re.I)
                        if tm:
                            trial_txt = tm.group(1).strip()
                    cta_txt = (ana.get("ctaText") or "").strip()
                    items.append({
                        "slot": slot,
                        "slotLabel": _SLOT_LABELS.get(slot, slot),
                        "phase": phase_id,
                        "subState": ss,
                        "sessionId": sid,
                        "frameIdx": f.get("idx"),
                        "step": pos,
                        "t": f.get("t", 0),
                        "thumbUrl": store.frame_url(bid, sid, f["thumb"]) if f.get("thumb") else "",
                        "pricePoints": prices,
                        "minPrice": _extract_min_price_num(prices),
                        "trialText": trial_txt,
                        "discountText": disc,
                        "ctaText": cta_txt[:40],
                        "hasClose": bool(ana.get("hasCloseButton")) or (f.get("chapterType") != "paywall") or ("hard_paywall" not in (f.get("patterns") or [])),
                        "note": (f.get("note") or ((f.get("checkpoint") or {}).get("note") if isinstance(f.get("checkpoint"), dict) else "") or "").strip()[:120],
                    })
                if post_paywall._is_inapp_frame(f):
                    seen_inapp = True

    cold_prices = [x["minPrice"] for x in items if x["slot"] == "cold_launch" and x["minPrice"] is not None]
    later_prices = [x["minPrice"] for x in items if x["slot"] in ("exit_offer", "inapp_paywall") and x["minPrice"] is not None]
    price_drop = bool(cold_prices and later_prices and min(later_prices) < min(cold_prices))
    has_exit = slot_counts.get("exit_offer", 0) > 0
    has_inapp = slot_counts.get("inapp_paywall", 0) > 0

    strat_parts = []
    if slot_counts.get("cold_launch", 0):
        strat_parts.append("冷启动首墙 %d 处" % slot_counts["cold_launch"])
    if has_exit:
        strat_parts.append("关墙挽留 %d 处" % slot_counts["exit_offer"])
    if has_inapp:
        strat_parts.append("App 内二次弹墙 %d 处" % slot_counts["inapp_paywall"])
    if slot_counts.get("cancel_save", 0):
        strat_parts.append("取消挽留 %d 处" % slot_counts["cancel_save"])
    if price_drop:
        strat_parts.append("检测到后续墙/挽留降价策略")

    return {
        "count": len(items),
        "items": items[:16],
        "slotCounts": slot_counts,
        "hasExitOffer": has_exit,
        "hasSecondaryPaywall": has_inapp,
        "priceDropDetected": price_drop,
        "strategySummary": " · ".join(strat_parts) if strat_parts else "暂未捕捉到付费墙画面",
    }


def _build_entitlement_matrix(bid, analyzed_by_phase, cmp_res):
    free_tabs = []
    free_highlights = []
    free_limits = []
    seen_free_tab = set()
    seen_limit_key = set()

    for s in (analyzed_by_phase.get("pre_sub") or []):
        sid = s.get("id") or ""
        vis = [f for f in (s.get("frames") or []) if not f.get("hidden")]
        for f in vis:
            if post_paywall._is_inapp_frame(f):
                for tb in post_paywall._extract_tab_labels(f):
                    kl = tb.lower()
                    if kl not in seen_free_tab:
                        seen_free_tab.add(kl)
                        free_tabs.append(tb)
                raw = (f.get("ocrText") or "").strip()
                note = (f.get("note") or ((f.get("checkpoint") or {}).get("note") if isinstance(f.get("checkpoint"), dict) else "") or "").strip()
                first_line = next((ln.strip()[:48] for ln in raw.splitlines() if ln.strip()), "")
                lbl = note or first_line or f.get("chapterTitle") or "免费态页面"
                if len(free_highlights) < 8:
                    free_highlights.append({
                        "sessionId": sid,
                        "frameIdx": f.get("idx"),
                        "label": lbl[:60],
                        "chapterType": f.get("chapterType") or "",
                    })
                low = (raw + " " + note).lower()
                for cue in _LIMIT_CUES:
                    if cue in low:
                        lkey = "%s:%s" % (f.get("idx"), cue)
                        if lkey not in seen_limit_key and len(free_limits) < 8:
                            seen_limit_key.add(lkey)
                            snippet = note or next((ln.strip()[:64] for ln in raw.splitlines() if cue in ln.lower()), cue)
                            free_limits.append({
                                "sessionId": sid,
                                "frameIdx": f.get("idx"),
                                "cue": cue,
                                "text": snippet,
                            })
                        break

    trial_ana = (cmp_res or {}).get("trialAnalysis") or {}
    unlock_diff = (cmp_res or {}).get("unlockDiff") or {}
    paid_tabs = list(trial_ana.get("navigationTabs") or [])
    added_tabs = list(((unlock_diff.get("tabs") or {}).get("added")) or [])
    if not added_tabs and paid_tabs and free_tabs:
        ft_low = {t.lower() for t in free_tabs}
        added_tabs = [t for t in paid_tabs if t.lower() not in ft_low]

    paid_highlights = []
    for s in (analyzed_by_phase.get("post_sub") or []):
        sid = s.get("id") or ""
        for f in (s.get("frames") or []):
            if f.get("hidden"):
                continue
            if (f.get("chapterType") or "") in ("home", "feature", "post_purchase", "retention"):
                note = (f.get("note") or ((f.get("checkpoint") or {}).get("note") if isinstance(f.get("checkpoint"), dict) else "") or "").strip()
                raw = (f.get("ocrText") or "").strip()
                first_line = next((ln.strip()[:48] for ln in raw.splitlines() if ln.strip()), "")
                if len(paid_highlights) < 8:
                    paid_highlights.append({
                        "sessionId": sid,
                        "frameIdx": f.get("idx"),
                        "label": (note or first_line or f.get("chapterTitle") or "Pro 解锁页")[:60],
                        "chapterType": f.get("chapterType") or "",
                    })

    return {
        "hasFreeInApp": bool(free_highlights or free_tabs or free_limits),
        "hasPostSub": bool(analyzed_by_phase.get("post_sub")),
        "freeTabs": free_tabs[:8],
        "paidTabs": paid_tabs[:8],
        "addedTabs": added_tabs[:8],
        "freeHighlights": free_highlights,
        "paidHighlights": paid_highlights,
        "freeLimits": free_limits,
        "settingsContrast": unlock_diff.get("settingsContrast") or {},
        "secondaryMonetization": list(trial_ana.get("secondaryMonetization") or [])[:5],
    }


def _build_friction_audit(analyzed_by_phase, journey, cmp_res, pw_cmp):
    all_sessions = (analyzed_by_phase.get("pre_sub") or []) + (analyzed_by_phase.get("post_sub") or [])
    agg = chapters.aggregate_app_funnel(all_sessions)
    fn = agg.get("funnel") or {}
    perm_tl = (journey or {}).get("permissionTimeline") or {"count": 0, "events": [], "summary": ""}

    has_forced_signup = any(
        (f.get("chapterType") == "signup" or "signup" in (f.get("tags") or []))
        for s in (analyzed_by_phase.get("pre_sub") or [])
        for f in (s.get("frames") or []) if not f.get("hidden")
    )
    close_delay = None
    for s in (analyzed_by_phase.get("pre_sub") or []):
        uxm = s.get("uxMetrics") or {}
        cd = uxm.get("paywallCloseDelaySec") or uxm.get("closeDelaySec")
        if cd is not None:
            close_delay = cd
            break

    ttfv = ((cmp_res or {}).get("trialAnalysis") or {}).get("timeToFirstValueSec")
    pre_nodes = ((journey or {}).get("phases") or {}).get("pre_sub", {}).get("nodes") or []
    post_nodes = ((journey or {}).get("phases") or {}).get("post_sub", {}).get("nodes") or []

    # 串联冷启动 → 关墙 → 订阅解锁核心节点时间线
    timeline = []
    for nd in pre_nodes:
        if nd.get("covered"):
            samp = nd.get("sample") or {}
            timeline.append({
                "id": nd["id"],
                "label": nd["short"],
                "phase": "pre_sub",
                "frameIdx": samp.get("frameIdx"),
                "sessionId": samp.get("sessionId") or "",
                "t": samp.get("t", 0),
                "kind": "paywall" if nd["id"] in ("paywall", "exit_offer", "inapp_paywall") else ("perm" if nd["id"] == "permission" else "normal"),
            })
    for nd in post_nodes:
        if nd.get("covered") and nd["id"] in ("post_purchase", "home", "feature", "secondary_cancel"):
            samp = nd.get("sample") or {}
            timeline.append({
                "id": nd["id"],
                "label": nd["short"],
                "phase": "post_sub",
                "frameIdx": samp.get("frameIdx"),
                "sessionId": samp.get("sessionId") or "",
                "t": samp.get("t", 0),
                "kind": "post",
            })

    insights = []
    risk_score = 0
    high_perms = [e for e in (perm_tl.get("events") or []) if e.get("risk") == "high"]
    inapp_perms = [e for e in (perm_tl.get("events") or []) if e.get("stage") == "after_paywall_inapp"]
    if high_perms:
        risk_score += 2
        p_names = "、".join(sorted({e["permType"] for e in high_perms}))
        insights.append("冷启动前 2 步即弹出「%s」权限，首屏流失风险偏高" % p_names)
    elif inapp_perms:
        insights.append("权限弹窗延后至进入 App 后按需触发（低摩擦、利好转化）")

    ob_steps = fn.get("onboardingSteps") or 0
    if ob_steps >= 8:
        risk_score += 1
        insights.append("冷启动引导较长（%d 步），需配合强价值预热防中途流失" % ob_steps)
    elif ob_steps > 0:
        insights.append("冷启动引导紧凑（%d 步，含 %d 步问卷）" % (ob_steps, fn.get("quizSteps") or 0))

    if fn.get("paywallModel") == "hard":
        risk_score += 1
        insights.append("首堵付费墙偏硬墙策略（%s），对冷流量转化压迫强但易拉高差评" % (
            ("第 %d 步 / %ss" % (fn["firstPaywallStep"], fn.get("firstPaywallTime", 0))) if fn.get("firstPaywallStep") else "冷启动"
        ))
    elif fn.get("firstPaywallStep"):
        insights.append("首堵付费墙出现在第 %d 步（%ss），形态为「%s」" % (
            fn["firstPaywallStep"], fn.get("firstPaywallTime", 0), fn.get("paywallModelLabel") or "软墙",
        ))

    if has_forced_signup:
        risk_score += 1
        insights.append("未订阅冷启动路径含登录/注册节点，增加一道漏斗损耗")
    if (pw_cmp or {}).get("hasExitOffer"):
        insights.append("关墙后配有挽留弹窗，承接首墙未转化用户")
    if (pw_cmp or {}).get("hasSecondaryPaywall"):
        insights.append("进入 App 后设置了二次触发付费墙，通过功能锁/额度持续收割免费用户")

    risk_level = "high" if risk_score >= 3 else ("mid" if risk_score >= 1 else "low")
    return {
        "timeline": timeline,
        "permissionTimeline": perm_tl,
        "metrics": {
            "onboardingSteps": ob_steps,
            "quizSteps": fn.get("quizSteps") or 0,
            "firstPaywallStep": fn.get("firstPaywallStep"),
            "firstPaywallTime": fn.get("firstPaywallTime"),
            "paywallModel": fn.get("paywallModel") or "",
            "paywallModelLabel": fn.get("paywallModelLabel") or "待实录",
            "hasForcedSignup": has_forced_signup,
            "closeDelaySec": close_delay,
            "timeToFirstValueSec": ttfv,
            "totalFrames": fn.get("totalFrames") or 0,
            "patterns": [chapters.PATTERN_MAP[p]["name"] for p in (agg.get("patterns") or []) if p in chapters.PATTERN_MAP],
        },
        "riskLevel": risk_level,
        "insights": insights[:6],
    }


def _build_draft_teardown(app, rev_data, friction, ent, pw_cmp):
    """基于一手实录、定价与评论，生成 8 维结构化拆解初稿（带 [#帧号] 实证）。"""
    pr = pricing.analyze_app_pricing(app)
    iaps = pr.get("items") or []
    m = friction.get("metrics") or {}
    perm_tl = friction.get("permissionTimeline") or {}
    rev_sum = (rev_data or {}).get("summary") or {}
    pains = rev_sum.get("painCounts") or {}
    pain_labels = rev_sum.get("painLabels") or {}

    # 1. positioning
    pos_parts = []
    if app.get("category"):
        pos_parts.append("品类：%s" % app["category"])
    if app.get("subtitle"):
        pos_parts.append("商店副标题主打「%s」" % app["subtitle"])
    if app.get("rating"):
        pos_parts.append("当前评分 ★%s（%s 条）" % (app["rating"], app.get("ratingCount") or 0))
    positioning = "；".join(pos_parts) + "。" if pos_parts else ""

    # 2. differentiation
    diff_parts = []
    if ent.get("paidTabs"):
        diff_parts.append("核心导航结构：%s" % " / ".join(ent["paidTabs"][:5]))
    elif ent.get("freeTabs"):
        diff_parts.append("免费态可见模块：%s" % " / ".join(ent["freeTabs"][:5]))
    if (app.get("releaseCadence") or {}).get("cadenceLabel"):
        diff_parts.append("迭代节奏：%s" % app["releaseCadence"]["cadenceLabel"])
    if (app.get("deviceFamilies") or []):
        diff_parts.append("设备覆盖：%s" % "/".join(app["deviceFamilies"][:3]))
    differentiation = "；".join(diff_parts) + "。" if diff_parts else ""

    # 3. permissionFriction
    pf_parts = []
    if perm_tl.get("events"):
        ev_txts = [
            "%s（#%s · 第%d步 · %s）" % (e["permType"], e["frameIdx"], e["step"], e["stageLabel"])
            for e in perm_tl["events"][:4]
        ]
        pf_parts.append("权限弹出节点：%s" % "；".join(ev_txts))
    else:
        pf_parts.append("当前实录未捕捉到明显系统权限弹窗")
    if m.get("hasForcedSignup"):
        pf_parts.append("未订阅冷启动存在登录/注册摩擦")
    if m.get("closeDelaySec") is not None:
        pf_parts.append("首墙关闭按钮延迟约 %ss" % m["closeDelaySec"])
    permission_friction = "。".join(pf_parts) + "。"

    # 4. uxHighlights
    ux_parts = []
    if m.get("onboardingSteps"):
        ux_parts.append("冷启动引导 %d 步（含 %d 步问卷）" % (m["onboardingSteps"], m.get("quizSteps") or 0))
    if m.get("timeToFirstValueSec") is not None:
        ux_parts.append("付费后到达首值时间约 %ss" % m["timeToFirstValueSec"])
    if m.get("patterns"):
        ux_parts.append("识别到转化/UX 模式：%s" % "、".join(m["patterns"][:6]))
    ux_highlights = "；".join(ux_parts) + "。" if ux_parts else ""

    # 5. entitlementGates
    eg_parts = []
    if ent.get("freeTabs"):
        eg_parts.append("关墙后免费可见模块：%s" % "、".join(ent["freeTabs"][:5]))
    if ent.get("freeLimits"):
        lim_txts = ["[#%s] %s" % (x["frameIdx"], x["text"][:32]) for x in ent["freeLimits"][:3]]
        eg_parts.append("免费限制/锁点：%s" % "；".join(lim_txts))
    if ent.get("addedTabs"):
        eg_parts.append("订阅后新增解锁模块：%s" % "、".join(ent["addedTabs"][:4]))
    inapp_pws = [x for x in (pw_cmp.get("items") or []) if x["slot"] == "inapp_paywall"]
    if inapp_pws:
        eg_parts.append("App 内二次弹墙 %d 处（如 [#%s] %s）" % (
            len(inapp_pws), inapp_pws[0]["frameIdx"], "/".join(inapp_pws[0].get("pricePoints") or []) or "场景化转化墙",
        ))
    entitlement_gates = "；".join(eg_parts) + "。" if eg_parts else ""

    # 6. monetization
    mon_parts = []
    if m.get("firstPaywallStep"):
        mon_parts.append("首墙位于第 %d 步（%ss · %s）" % (
            m["firstPaywallStep"], m.get("firstPaywallTime") or 0, m.get("paywallModelLabel") or "-",
        ))
    if pw_cmp.get("count"):
        mon_parts.append("多墙分布：%s" % pw_cmp["strategySummary"])
    if iaps:
        sku_brief = " / ".join("%s %s" % (x.get("name") or "", x.get("price") or "") for x in iaps[:3])
        mon_parts.append("主力 SKU：%s" % sku_brief)
    if pr.get("strategyTags"):
        mon_parts.append("定价特征：%s" % "、".join(pr["strategyTags"][:4]))
    monetization_txt = "；".join(mon_parts) + "。" if mon_parts else ""

    # 7. growthRetention
    gr_parts = []
    if ent.get("secondaryMonetization"):
        gr_parts.append("付费后二次变现：%s" % "、".join(str(x)[:30] for x in ent["secondaryMonetization"][:2]))
    sc = ent.get("settingsContrast") or {}
    if sc.get("freeShowsUpgradeBanner") and sc.get("trialShowsUpgradeBanner") is False:
        gr_parts.append("设置页已区分订阅态（订阅后自动隐藏升级横幅）")
    if (pw_cmp.get("slotCounts") or {}).get("cancel_save"):
        gr_parts.append("配备取消订阅挽留流程")
    growth_retention = "；".join(gr_parts) + "。" if gr_parts else ""

    # 8. opportunities
    opp_parts = []
    if pains:
        top_pains = sorted(pains.items(), key=lambda kv: -kv[1])[:3]
        opp_parts.append("1–2★ 高频差评痛点：%s" % "、".join("%s(%d)" % (pain_labels.get(k, k), v) for k, v in top_pains))
    if friction.get("insights"):
        opp_parts.append("流程摩擦观察：%s" % friction["insights"][0])
    opportunities = "；".join(opp_parts) + "。" if opp_parts else ""

    return {
        "positioning": positioning,
        "differentiation": differentiation,
        "permissionFriction": permission_friction,
        "uxHighlights": ux_highlights,
        "entitlementGates": entitlement_gates,
        "monetization": monetization_txt,
        "growthRetention": growth_retention,
        "opportunities": opportunities,
    }


def build_app_teardown_brief(bid, app=None, sessions=None):
    """构建单 App 完整核心拆解总览（严格只读、零写盘）。"""
    app = app or store.get_app(bid)
    if not app:
        raise LookupError("未找到应用: %s" % bid)
    sess_list = sessions if sessions is not None else store.list_sessions(bid)

    analyzed_by_phase = {"pre_sub": [], "post_sub": []}
    for raw_s in sess_list:
        sc = copy.deepcopy(raw_s)
        if sc.get("frames"):
            chapters.analyze_session(sc)
        ss = post_paywall._norm_sub_state(sc.get("subState"))
        phase = "post_sub" if ss in ("trial", "paid") else "pre_sub"
        analyzed_by_phase[phase].append(sc)

    journey = post_paywall.build_app_journey(bid, app=app, sessions=sess_list)
    try:
        cmp_res = post_paywall.compare_free_vs_trial(bid)
    except Exception:
        cmp_res = {}
    rev_data = store.get_reviews(bid) or {}

    pw_cmp = _build_paywall_comparison(bid, analyzed_by_phase)
    ent = _build_entitlement_matrix(bid, analyzed_by_phase, cmp_res)
    friction = _build_friction_audit(analyzed_by_phase, journey, cmp_res, pw_cmp)
    draft = _build_draft_teardown(app, rev_data, friction, ent, pw_cmp)

    return {
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "journey": journey,
        "frictionAudit": friction,
        "entitlementMatrix": ent,
        "paywallComparison": pw_cmp,
        "draftTeardown": draft,
    }


def _extract_sdk_sets(sess):
    tel = (sess or {}).get("telemetrySummary") or {}
    all_sdks = {str(x.get("sdk") or "").strip() for x in (tel.get("detectedSdks") or []) if x.get("sdk")}
    ai_sdks = {str(x.get("sdk") or "").strip() for x in (tel.get("aiBackends") or []) if x.get("sdk")}
    early_sdks = {str(x.get("sdk") or "").strip() for x in (tel.get("prePermissionTrackers") or []) if x.get("sdk")}
    return all_sdks, ai_sdks, early_sdks


def _extract_chapter_types(sess):
    chs = []
    for ch in ((sess or {}).get("chapters") or []):
        ct = str(ch.get("type") or "").strip().lower()
        if ct and ct not in chs:
            chs.append(ct)
    return chs


def _extract_theme_summary(sess):
    dt = (sess or {}).get("designTokensSummary") or {}
    colors = dt.get("colors") if isinstance(dt.get("colors"), dict) else dt
    return {
        "isDark": bool(colors.get("isDark")) if "isDark" in colors else None,
        "primaryAccent": str(colors.get("primaryAccent") or "").strip() or None,
    }


def compare_teardown_sessions(baseline_sess, candidate_sess):
    """P41 离线双会话拆解对比引擎（100% 本地，Python 3.9 兼容）。

    对比两次拆解会话（同一竞品跨版本，或竞品 A vs 竞品 B），自动计算：
    1. 首启摩擦度与 Time-to-Value 变化（帧数、到达价值/付费墙步数、阻力墙增减）
    2. 零解密 SDK、AI 推理后端与权限前归因追踪器增删
    3. App Store 3.1.2 付费墙合规风险分与暗模式规则变化
    4. Apple HIG & WCAG 2.1 AA 无障碍评分与问题变化
    5. 章节漏斗与视觉明暗/主强调色变化
    """
    from . import design_guard, insights

    base = baseline_sess or {}
    cand = candidate_sess or {}
    b_frames = list(base.get("frames") or [])
    c_frames = list(cand.get("frames") or [])

    b_fr = base.get("onboardingFriction") or insights.analyze_onboarding_friction(b_frames, base.get("chapters"))
    c_fr = cand.get("onboardingFriction") or insights.analyze_onboarding_friction(c_frames, cand.get("chapters"))

    b_pw = base.get("paywallAudit312") or monetization.audit_paywall_compliance_312(b_frames, base.get("chapters"))
    c_pw = cand.get("paywallAudit312") or monetization.audit_paywall_compliance_312(c_frames, cand.get("chapters"))

    b_a11y = base.get("accessibilityAudit") or design_guard.audit_accessibility_hig(b_frames, base.get("designTokensSummary"))
    c_a11y = cand.get("accessibilityAudit") or design_guard.audit_accessibility_hig(c_frames, cand.get("designTokensSummary"))

    b_sdks, b_ai, b_early = _extract_sdk_sets(base)
    c_sdks, c_ai, c_early = _extract_sdk_sets(cand)

    b_walls = set(b_fr.get("wallsBeforeValue") or [])
    c_walls = set(c_fr.get("wallsBeforeValue") or [])

    b_pw_rules = {f["ruleId"] for f in (b_pw.get("findings") or []) if f.get("ruleId")}
    c_pw_rules = {f["ruleId"] for f in (c_pw.get("findings") or []) if f.get("ruleId")}

    b_a11y_rules = {f["ruleId"] for f in (b_a11y.get("findings") or []) if f.get("ruleId")}
    c_a11y_rules = {f["ruleId"] for f in (c_a11y.get("findings") or []) if f.get("ruleId")}

    b_chs = _extract_chapter_types(base)
    c_chs = _extract_chapter_types(cand)
    b_theme = _extract_theme_summary(base)
    c_theme = _extract_theme_summary(cand)

    def _opt_delta(new_v, old_v):
        if new_v is None or old_v is None:
            return None
        return int(new_v) - int(old_v)

    onboarding_diff = {
        "baselineFrames": len(b_frames),
        "candidateFrames": len(c_frames),
        "deltaFrames": len(c_frames) - len(b_frames),
        "baselineFrictionScore": int(b_fr.get("frictionScore") or 0),
        "candidateFrictionScore": int(c_fr.get("frictionScore") or 0),
        "deltaFrictionScore": int(c_fr.get("frictionScore") or 0) - int(b_fr.get("frictionScore") or 0),
        "deltaTapsToFirstValue": _opt_delta(c_fr.get("tapsToFirstValue"), b_fr.get("tapsToFirstValue")),
        "deltaTapsToPaywall": _opt_delta(c_fr.get("tapsToPaywall"), b_fr.get("tapsToPaywall")),
        "addedWalls": sorted(c_walls - b_walls),
        "removedWalls": sorted(b_walls - c_walls),
    }

    telemetry_diff = {
        "addedSdks": sorted(c_sdks - b_sdks),
        "removedSdks": sorted(b_sdks - c_sdks),
        "addedAiBackends": sorted(c_ai - b_ai),
        "removedAiBackends": sorted(b_ai - c_ai),
        "addedPrePermissionTrackers": sorted(c_early - b_early),
        "removedPrePermissionTrackers": sorted(b_early - c_early),
    }

    paywall_diff = {
        "baselineRiskScore": int(b_pw.get("riskScore") or 0),
        "candidateRiskScore": int(c_pw.get("riskScore") or 0),
        "deltaRiskScore": int(c_pw.get("riskScore") or 0) - int(b_pw.get("riskScore") or 0),
        "addedRules": sorted(c_pw_rules - b_pw_rules),
        "resolvedRules": sorted(b_pw_rules - c_pw_rules),
    }

    a11y_diff = {
        "baselineA11yScore": int(b_a11y.get("a11yScore") or 100),
        "candidateA11yScore": int(c_a11y.get("a11yScore") or 100),
        "deltaA11yScore": int(c_a11y.get("a11yScore") or 100) - int(b_a11y.get("a11yScore") or 100),
        "addedIssues": sorted(c_a11y_rules - b_a11y_rules),
        "resolvedIssues": sorted(b_a11y_rules - c_a11y_rules),
    }

    visual_diff = {
        "addedChapters": [x for x in c_chs if x not in b_chs],
        "removedChapters": [x for x in b_chs if x not in c_chs],
        "themeFlipped": (
            b_theme["isDark"] is not None
            and c_theme["isDark"] is not None
            and b_theme["isDark"] != c_theme["isDark"]
        ),
        "baselineAccent": b_theme["primaryAccent"],
        "candidateAccent": c_theme["primaryAccent"],
        "accentChanged": bool(
            b_theme["primaryAccent"]
            and c_theme["primaryAccent"]
            and b_theme["primaryAccent"].upper() != c_theme["primaryAccent"].upper()
        ),
    }

    highlights = []
    if telemetry_diff["addedAiBackends"] or telemetry_diff["removedAiBackends"]:
        parts = []
        if telemetry_diff["addedAiBackends"]:
            parts.append("新增 " + ", ".join(telemetry_diff["addedAiBackends"]))
        if telemetry_diff["removedAiBackends"]:
            parts.append("移除 " + ", ".join(telemetry_diff["removedAiBackends"]))
        highlights.append("AI 推理栈变更：" + "；".join(parts))
    if telemetry_diff["addedPrePermissionTrackers"]:
        highlights.append("新增权限前偷跑归因 SDK：" + ", ".join(telemetry_diff["addedPrePermissionTrackers"]))
    if paywall_diff["deltaRiskScore"] != 0:
        highlights.append("3.1.2 付费墙风险分变化：%+d 分（%d -> %d）" % (
            paywall_diff["deltaRiskScore"], paywall_diff["baselineRiskScore"], paywall_diff["candidateRiskScore"]
        ))
    if onboarding_diff["deltaFrictionScore"] != 0:
        highlights.append("首启摩擦评分变化：%+d 分（%d -> %d）" % (
            onboarding_diff["deltaFrictionScore"], onboarding_diff["baselineFrictionScore"], onboarding_diff["candidateFrictionScore"]
        ))
    if a11y_diff["deltaA11yScore"] != 0:
        highlights.append("Apple HIG 无障碍评分变化：%+d 分（%d -> %d）" % (
            a11y_diff["deltaA11yScore"], a11y_diff["baselineA11yScore"], a11y_diff["candidateA11yScore"]
        ))
    if visual_diff["themeFlipped"]:
        highlights.append("明暗基调发生切换（Light <-> Dark）")

    return {
        "baselineId": base.get("id") or base.get("name") or "baseline",
        "candidateId": cand.get("id") or cand.get("name") or "candidate",
        "onboarding": onboarding_diff,
        "telemetry": telemetry_diff,
        "paywall312": paywall_diff,
        "accessibility": a11y_diff,
        "visual": visual_diff,
        "highlights": highlights,
    }


def render_teardown_diff_md(diff):
    """将 compare_teardown_sessions 的结果渲染为可直接贴入 GitHub PR / Notion 的 Markdown Diff 报告。"""
    d = diff or {}
    ob = d.get("onboarding") or {}
    tel = d.get("telemetry") or {}
    pw = d.get("paywall312") or {}
    a11y = d.get("accessibility") or {}
    vis = d.get("visual") or {}

    lines = [
        "# Teardown Diff — `%s` -> `%s`" % (d.get("baselineId") or "baseline", d.get("candidateId") or "candidate"),
        "",
        "| Dimension | Baseline | Candidate | Delta |",
        "| --- | --- | --- | --- |",
        "| Captured Frames | %d | %d | %+d |" % (ob.get("baselineFrames", 0), ob.get("candidateFrames", 0), ob.get("deltaFrames", 0)),
        "| Onboarding Friction (0-100) | %d | %d | %+d |" % (ob.get("baselineFrictionScore", 0), ob.get("candidateFrictionScore", 0), ob.get("deltaFrictionScore", 0)),
        "| App Store 3.1.2 Risk (0-100) | %d | %d | %+d |" % (pw.get("baselineRiskScore", 0), pw.get("candidateRiskScore", 0), pw.get("deltaRiskScore", 0)),
        "| Apple HIG A11y Score (0-100) | %d | %d | %+d |" % (a11y.get("baselineA11yScore", 100), a11y.get("candidateA11yScore", 100), a11y.get("deltaA11yScore", 0)),
        "",
    ]

    if d.get("highlights"):
        lines += ["## Key Shifts", ""]
        for h in d["highlights"]:
            lines.append("- %s" % h)
        lines.append("")

    if tel.get("addedSdks") or tel.get("removedSdks"):
        lines += ["## Zero-Decryption SDK & AI Stack Diff", ""]
        if tel.get("addedSdks"):
            lines.append("- **Added SDKs**: %s" % ", ".join(tel["addedSdks"]))
        if tel.get("removedSdks"):
            lines.append("- **Removed SDKs**: %s" % ", ".join(tel["removedSdks"]))
        if tel.get("addedAiBackends"):
            lines.append("- **Added AI Backends**: %s" % ", ".join(tel["addedAiBackends"]))
        if tel.get("removedAiBackends"):
            lines.append("- **Removed AI Backends**: %s" % ", ".join(tel["removedAiBackends"]))
        lines.append("")

    if pw.get("addedRules") or pw.get("resolvedRules") or ob.get("addedWalls") or ob.get("removedWalls"):
        lines += ["## Compliance & Friction Walls Diff", ""]
        if pw.get("addedRules"):
            lines.append("- **New 3.1.2 Flags**: %s" % ", ".join(pw["addedRules"]))
        if pw.get("resolvedRules"):
            lines.append("- **Resolved 3.1.2 Flags**: %s" % ", ".join(pw["resolvedRules"]))
        if ob.get("addedWalls"):
            lines.append("- **Added Pre-Value Walls**: %s" % ", ".join(ob["addedWalls"]))
        if ob.get("removedWalls"):
            lines.append("- **Removed Pre-Value Walls**: %s" % ", ".join(ob["removedWalls"]))
        lines.append("")

    if vis.get("accentChanged") or vis.get("themeFlipped"):
        lines += ["## Visual Theme Diff", ""]
        if vis.get("themeFlipped"):
            lines.append("- **Theme Polarity**: Flipped (Light <-> Dark)")
        if vis.get("accentChanged"):
            lines.append("- **Primary Accent**: `%s` -> `%s`" % (vis.get("baselineAccent"), vis.get("candidateAccent")))
        lines.append("")

    return "\n".join(lines).strip() + "\n"
