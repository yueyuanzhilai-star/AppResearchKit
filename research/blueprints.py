"""立项蓝图 (Blueprints) 一等公民与 9 件套研发规格包生成器（Python 3.9 兼容）。

将竞品拆解（Pricing / Chapters / Placements / PaywallAnatomy / 差评痛点 / 灵感板）
合成为可直接进入 Xcode (SwiftUI + StoreKit 2 + Cloudflare Workers CMS) 开发的新 App 工程蓝图。
"""
import copy
import hashlib
import io
import json
import os
import re
import shutil
import time
import zipfile

from . import appstore, chapters, design_guard, monetization, post_paywall, pricing, store, ux_reverse

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")
_SAFE_RE = re.compile(r"[^a-z0-9-]+")
_DEFAULT_REPOS_ROOT = os.environ.get("APPR_REPOS_ROOT", os.path.expanduser("~/repos"))

SPECS_FILENAMES = (
    "01_PRD_and_Differentiation.md",
    "02_Flow_StateMachine.mmd",
    "03_Products.storekit",
    "03_PaywallRemoteConfig.json",
    "04_Copy_Bank.json",
    "05_Analytics_Schema.json",
    "06_ASO_and_Review_Checklist.md",
    "07_Design_Tokens.json",
    "08_Apple_43_Guard_Report.json",
)


def normalize_slug(raw):
    s = (raw or "").strip().lower()
    s = _SAFE_RE.sub("-", s).strip("-")
    if not s:
        raise RuntimeError("请提供合法的蓝图标识 slug（如 ai-voice-notes）")
    if len(s) < 2:
        s = s + "-app"
    return s[:49]


def blueprint_path(slug):
    return os.path.join(store.blueprints_dir(), store.safe_id(slug), "blueprint.json")


def exports_root(slug):
    return os.path.join(store.blueprints_dir(), store.safe_id(slug), "exports")


def list_blueprints():
    root = store.blueprints_dir()
    if not os.path.isdir(root):
        return []
    out = []
    for d in sorted(os.listdir(root)):
        bp = store._read(os.path.join(root, d, "blueprint.json"))
        if bp:
            out.append(bp)
    out.sort(key=lambda x: x.get("updatedAt") or x.get("createdAt") or "", reverse=True)
    return out


def get_blueprint(slug):
    s = normalize_slug(slug)
    return store._read(blueprint_path(s))


def _load_competitor_bundle(bids):
    apps = []
    sessions_by_bid = {}
    reviews_by_bid = {}
    for bid in (bids or []):
        app = store.get_app(bid)
        if not app:
            continue
        apps.append(app)
        sess_list = []
        for raw_s in store.list_sessions(bid):
            sc = copy.deepcopy(raw_s)
            chapters.analyze_session(sc)
            sess_list.append(sc)
        sessions_by_bid[bid] = sess_list
        reviews_by_bid[bid] = store.get_reviews(bid) or {}
    return apps, sessions_by_bid, reviews_by_bid


def upsert_blueprint(data):
    """新建或更新立项蓝图（部分更新，未传字段保留原值）。"""
    if not isinstance(data, dict):
        raise RuntimeError("蓝图数据必须是 JSON 对象")
    raw_slug = (data.get("slug") or data.get("name") or "").strip()
    slug = normalize_slug(raw_slug)

    with store._lock:
        existing = get_blueprint(slug) or {}
        now = store.now_iso()
        bp = {
            "slug": slug,
            "name": (data.get("name") or existing.get("name") or slug).strip()[:80],
            "bundleIdDraft": (data.get("bundleIdDraft") or existing.get("bundleIdDraft") or ("com.stellardigi.%s" % slug.replace("-", ""))).strip()[:120],
            "category": (data.get("category") or existing.get("category") or "Productivity").strip()[:60],
            "positioning": (data.get("positioning") if "positioning" in data else existing.get("positioning") or "").strip(),
            "differentiation": (data.get("differentiation") if "differentiation" in data else existing.get("differentiation") or "").strip(),
            "mvpScope": (data.get("mvpScope") if "mvpScope" in data else existing.get("mvpScope") or "").strip(),
            "targetMarkets": list(data.get("targetMarkets") if "targetMarkets" in data else (existing.get("targetMarkets") or ["us", "jp", "tw"])),
            "competitorBundleIds": list(dict.fromkeys(
                [x.strip() for x in (data.get("competitorBundleIds") if "competitorBundleIds" in data else (existing.get("competitorBundleIds") or [])) if x and x.strip()]
            )),
            "collectionIds": list(dict.fromkeys(
                [x.strip() for x in (data.get("collectionIds") if "collectionIds" in data else (existing.get("collectionIds") or [])) if x and x.strip()]
            )),
            "pinnedScreens": list(data.get("pinnedScreens") if "pinnedScreens" in data else (existing.get("pinnedScreens") or [])),
            "analyticsPrefix": re.sub(r"[^a-z0-9_]", "_", (data.get("analyticsPrefix") or existing.get("analyticsPrefix") or slug).lower()).strip("_") or "app",
            "complianceNotes": list(data.get("complianceNotes") if "complianceNotes" in data else (existing.get("complianceNotes") or [])),
            "designTokens": copy.deepcopy(data["designTokens"]) if isinstance(data.get("designTokens"), dict) else (copy.deepcopy(existing.get("designTokens")) if isinstance(existing.get("designTokens"), dict) else {}),
            "exports": list(existing.get("exports") or []),
            "createdAt": existing.get("createdAt") or now,
            "updatedAt": now,
        }
        existing_mon = copy.deepcopy(existing.get("monetization") or {}) if isinstance(existing.get("monetization"), dict) else {}
        if "monetization" in data:
            mon_patch = data.get("monetization")
            if isinstance(mon_patch, dict):
                mon = existing_mon
                for mk, mv in mon_patch.items():
                    mon[mk] = copy.deepcopy(mv)
            else:
                mon = existing_mon
        else:
            mon = existing_mon
        mon.setdefault("subscriptionGroup", "pro_access")
        comp_apps, _, _ = _load_competitor_bundle(bp["competitorBundleIds"])
        if not mon.get("skus"):
            mon["skus"] = monetization.default_skus_from_competitors(bp, comp_apps)
        if not mon.get("placements"):
            rc_tmp = monetization.generate_paywall_remote_config(dict(bp, monetization=mon), comp_apps)
            mon["placements"] = [
                {
                    "placement": pl_id,
                    "enabled": pl_cfg.get("enabled", True),
                    "templateStyle": pl_cfg.get("templateStyle", "benefit_cards"),
                    "primarySku": pl_cfg.get("primarySku", ""),
                    "skus": pl_cfg.get("skus", []),
                    "showTrialToggle": bool(pl_cfg.get("showTrialToggle")),
                    "closeButtonDelaySec": float(pl_cfg.get("closeButtonDelaySec") or 0.0),
                }
                for pl_id, pl_cfg in (rc_tmp.get("placements") or {}).items()
            ]
        bp["monetization"] = mon
        bpath = blueprint_path(slug)
        with store._file_lock(bpath):
            store._write(bpath, bp)
        return bp


def delete_blueprint(slug):
    """删除立项蓝图（仅限 Web UI / CLI 调用，MCP 禁止暴露）。"""
    s = normalize_slug(slug)
    bdir = os.path.dirname(blueprint_path(s))
    with store._lock:
        if not os.path.isdir(bdir):
            return False
        shutil.rmtree(bdir, ignore_errors=True)
        return True


def _aggregate_pain_opportunities(comp_apps, reviews_by_bid):
    agg_counts = {}
    samples = {}
    for app in comp_apps:
        bid = app.get("bundleId")
        rv = reviews_by_bid.get(bid) or {}
        rs = rv.get("summary") or {}
        for k, cnt in (rs.get("painCounts") or {}).items():
            agg_counts[k] = agg_counts.get(k, 0) + int(cnt or 0)
        for item in (rv.get("items") or []):
            if (item.get("rating") or 5) <= 2:
                for p in (item.get("pains") or []):
                    samples.setdefault(p, [])
                    if len(samples[p]) < 3:
                        samples[p].append({
                            "app": app.get("name") or bid,
                            "rating": item.get("rating"),
                            "text": re.sub(r"\s+", " ", item.get("content") or "").strip()[:140],
                        })
    ranked = sorted(agg_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked, samples


def _build_prd_markdown(bp, comp_apps, sessions_by_bid, reviews_by_bid, remote_cfg, readiness=None):
    if readiness is None:
        try:
            readiness = post_paywall.evaluate_blueprint_readiness(bp["slug"])
        except Exception:
            readiness = {}

    lines = [
        "# %s — 0→1 iOS IAP 立项 PRD 与差异化规格" % (bp.get("name") or bp["slug"]),
        "",
        "- **Blueprint Slug**: `%s`" % bp["slug"],
        "- **Draft Bundle ID**: `%s`" % bp.get("bundleIdDraft"),
        "- **Category / Stack**: %s · SwiftUI + StoreKit 2 + Cloudflare Workers CMS" % (bp.get("category") or "Productivity"),
        "- **Target Markets**: %s" % ", ".join(m.upper() for m in (bp.get("targetMarkets") or [])),
        "- **Generated At**: %s" % store.now_iso(),
        "",
        "## 0. 调研完备度与盲区预警（Research Readiness Gate）",
        "",
    ]

    if readiness:
        lines.append("- **整体完备度**: `%s` · 综合得分 `%d / 100` · 已实录竞品 `%d/%d` · 含试用/付费后态竞品 `%d/%d`" % (
            readiness.get("status") or "WARN",
            readiness.get("score") or 0,
            readiness.get("capturedCompetitorCount") or 0,
            readiness.get("competitorCount") or 0,
            readiness.get("trialCoveredCompetitorCount") or 0,
            readiness.get("competitorCount") or 0,
        ))
        for w in (readiness.get("warnings") or []):
            sev = (w.get("severity") or "info").upper()
            lines.append("- **[%s · %s]** %s" % (sev, w.get("code") or "", w.get("message") or ""))
        if not (readiness.get("warnings") or []):
            lines.append("- ✅ 关联竞品均已完成首墙 + 试用态核心体验双段拆解，无高风险调研盲区。")
        lines.append("")
    else:
        lines += ["- 暂未生成调研完备度评分。", ""]

    lines += [
        "## 1. 核心定位与差异化切入点",
        "",
        "- **核心定位**: %s" % (bp.get("positioning") or "待补充：基于标杆竞品差评痛点切入的高转化工具型 IAP 应用"),
        "- **差异化破局点**: %s" % (bp.get("differentiation") or "聚焦轻量化冷启动、明确试用预期与差异化核心工作流，规避高投诉扣费套路"),
        "- **MVP 工程边界**: %s" % (bp.get("mvpScope") or "纯原生 SwiftUI 界面 + StoreKit 2 本地/远程配置双兜底 + Cloudflare Workers 事件归因与付费墙远程配置"),
        "",
        "## 2. 参考竞品横向对比矩阵",
        "",
    ]

    if comp_apps:
        lines += [
            "| 竞品名称 | Bundle ID | 已录态 (Free/Trial) | 引导步数 | 问卷步数 | 首墙位置 / 形态 | 周付锚点倍数 | 估算 RPD | 命中 Placements |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for app in comp_apps:
            bid = app["bundleId"]
            s_list = sessions_by_bid.get(bid) or []
            states_seen = []
            for s in s_list:
                if not any(not f.get("hidden") for f in (s.get("frames") or [])):
                    continue
                ss = post_paywall._norm_sub_state(s.get("subState"))
                if ss not in states_seen:
                    states_seen.append(ss)
            states_lbl = "/".join(states_seen) if states_seen else "未录屏"
            agg = chapters.aggregate_app_funnel(s_list)
            fn = agg.get("funnel") or {}
            ps = pricing.pricing_summary(app)
            rpd = store.compute_rpd(app)
            first_pw = ("#%d (%s)" % (fn["firstPaywallStep"], fn.get("paywallModel", "-"))) if fn.get("firstPaywallStep") else (fn.get("paywallModelLabel") or "-")
            ratio = ("%s×" % ps["weeklyToAnnualRatio"]) if ps.get("weeklyToAnnualRatio") else "-"
            pls = ", ".join(fn.get("placements") or []) or "-"
            lines.append("| %s | `%s` | %s | %d | %d | %s | %s | %s | %s |" % (
                (app.get("name") or bid).replace("|", "/"),
                bid,
                states_lbl,
                fn.get("onboardingSteps") or 0,
                fn.get("quizSteps") or 0,
                first_pw,
                ratio,
                ("$%.2f" % rpd) if rpd is not None else "-",
                pls,
            ))
        lines.append("")
    else:
        lines += ["- 暂未绑定参考竞品，可在蓝图页勾选 2–5 款核心竞品以生成完整对比基线。", ""]

    lines += ["## 2.5 竞品付费后体验与 Free vs Trial 实证", ""]
    trial_ev_lines = []
    for app in comp_apps:
        bid = app["bundleId"]
        s_list = sessions_by_bid.get(bid) or []
        t_sessions = [s for s in s_list if post_paywall._norm_sub_state(s.get("subState")) in ("trial", "paid") and any(not f.get("hidden") for f in (s.get("frames") or []))]
        if not t_sessions:
            continue
        f_sessions = [s for s in s_list if post_paywall._norm_sub_state(s.get("subState")) == "free" and any(not f.get("hidden") for f in (s.get("frames") or []))]
        if f_sessions:
            cmp_res = post_paywall.compare_free_vs_trial(bid)
            ta = cmp_res.get("trialAnalysis") or {}
            ud = cmp_res.get("unlockDiff") or {}
            sa = ta.get("settingsAudit") or {}
            trial_ev_lines.append("### %s (`%s`)" % (app.get("name") or bid, bid))
            trial_ev_lines.append("- **导航 Tab**: %s" % ("、".join(ta.get("navigationTabs") or []) or "未提取到底部 Tab"))
            trial_ev_lines.append("- **购后欢迎 / 首值耗时**: %s · TTFV=%s" % (
                "有专属欢迎页" if ta.get("hasPostPurchaseWelcome") else "直入工作台",
                ("%ss" % ta["timeToFirstValueSec"]) if ta.get("timeToFirstValueSec") is not None else "-",
            ))
            trial_ev_lines.append("- **订阅态设置页体检**: 展示升级横幅=`%s` · 管理订阅=`%s` · 极简收敛=`%s`" % (
                sa.get("showsUpgradeBanner"), sa.get("showsManageSubscription"), sa.get("cleanSubscribedSettings")
            ))
            if ud.get("newNavigationTabs"):
                trial_ev_lines.append("- **试用后新解锁 Tab**: %s" % "、".join(ud["newNavigationTabs"]))
            if ud.get("secondaryMonetization"):
                trial_ev_lines.append("- **二次变现（点数/加购）**: 命中 %d 处（%s）" % (
                    len(ud["secondaryMonetization"]),
                    "；".join(x.get("snippet", "")[:60] for x in ud["secondaryMonetization"][:2]),
                ))
            for tk in (cmp_res.get("takeaways") or [])[:3]:
                trial_ev_lines.append("- 洞察：%s" % tk)
            trial_ev_lines.append("")
        else:
            ta = post_paywall.analyze_post_paywall_session(t_sessions[0], app=app)
            sa = ta.get("settingsAudit") or {}
            trial_ev_lines.append("### %s (`%s` · 仅试用态)" % (app.get("name") or bid, bid))
            trial_ev_lines.append("- **导航 Tab**: %s · **极简设置页**: `%s`" % (
                "、".join(ta.get("navigationTabs") or []) or "-",
                sa.get("cleanSubscribedSettings"),
            ))
            trial_ev_lines.append("")
    if trial_ev_lines:
        lines += trial_ev_lines
    else:
        lines += [
            "- ⚠️ **尚无竞品付费后 (trial/paid) 实录**：请先在拆解库采集台为至少 1 款核心竞品补录「已订阅·试用态」流程，确认解锁清单、导航架构与设置页收敛方式后再定稿研发。",
            "",
        ]

    ranked_pains, pain_samples = _aggregate_pain_opportunities(comp_apps, reviews_by_bid)
    pain_labels = {x["id"]: x["name"] for x in appstore.REVIEW_PAIN_TOPICS}
    lines += ["## 3. 跨竞品差评痛点挖掘与产品切入机会", ""]
    if ranked_pains:
        for pid, cnt in ranked_pains:
            lines.append("- **%s（累计 %d 次负向提及）**" % (pain_labels.get(pid, pid), cnt))
            for smp in (pain_samples.get(pid) or []):
                lines.append("  - [%s · %s★] %s" % (smp["app"], smp["rating"], smp["text"]))
        lines.append("")
    else:
        lines += ["- 暂无缓存差评样本；建议在详情页抓齐竞品 1–3★ 评价后再刷新本规格包。", ""]

    lines += ["## 4. 变现漏斗设计与 Placement 规划", ""]
    for pl_id, pl_cfg in (remote_cfg.get("placements") or {}).items():
        lines.append("- **`%s` (%s)**: 模板 `%s` · 主推 SKU `%s` · Trial Toggle=%s · 关闭延迟=%ss" % (
            pl_id,
            pl_cfg.get("label") or pl_id,
            pl_cfg.get("templateStyle"),
            pl_cfg.get("primarySku"),
            "开启" if pl_cfg.get("showTrialToggle") else "关闭",
            pl_cfg.get("closeButtonDelaySec", 0.0),
        ))
    c_packs = remote_cfg.get("consumablePacks") or []
    if c_packs:
        lines.append("- **消耗型点数加购包 (Consumables)**: %s" % " · ".join(
            "`%s` ($%.2f / %d 点)" % (p.get("productId"), float(p.get("price") or 0), int(p.get("credits") or 1))
            for p in c_packs
        ))
    tg = remote_cfg.get("trialGuard") or {}
    if tg:
        def _tg_int(k, d):
            try:
                return int(tg.get(k, d))
            except (TypeError, ValueError):
                return d
        lines.append("- **防薅与试用期风控 (`trialGuard`)**: Free 每日 `%d` 次 · 试用赠高成本点数 `%d` · 付费赠点数 `%d` · 订阅态隐藏升级入口=`%s` · 禁用 Day-2 主动退订推送=`%s`" % (
            _tg_int("freeDailyQuota", 5),
            _tg_int("trialBonusCredits", 0),
            _tg_int("paidBonusCredits", 3),
            tg.get("hideUpgradeEntryWhenSubscribed", True),
            tg.get("avoidProactiveTrialCancelPush", True),
        ))
    lines += [
        "",
        "## 5. Clean-Room 独立研发与 Apple 4.3 合规原则",
        "",
        "- 仅吸收竞品交互节奏、漏斗位置与定价结构规律，**100% 重写 SwiftUI 组件、原创品牌视觉与自研文案**。",
        "- 禁止共用任何现有产品线的服务器域名、公网 IP、Apple Developer 证书或 Cloudflare 边缘节点。",
        "- 付费墙明确展示免费试用天数、到期自动续费金额与取消方式，避免触发 3.1.2 订阅披露拒审与大量扣费差评。",
    ]
    for cn in (bp.get("complianceNotes") or []):
        txt = str(cn or "").strip()
        if txt:
            lines.append("- %s" % txt)
    lines.append("")
    return "\n".join(lines)


def _build_flow_state_machine_mmd(bp, comp_apps, sessions_by_bid, remote_cfg):
    ob_nodes = []
    qz_nodes = []
    comp_delays = []
    comp_fakes = []
    trial_count = 0
    trial_tabs = []
    clean_settings_hits = 0
    settings_checked = 0
    sec_mon_hits = 0
    app_by_bid = {a["bundleId"]: a for a in (comp_apps or [])}
    for bid, slist in sessions_by_bid.items():
        app = app_by_bid.get(bid)
        for s in (slist or []):
            sm = ux_reverse.extract_session_state_machine(s, app=app)
            if sm.get("onboardingNodeCount"):
                ob_nodes.append(int(sm["onboardingNodeCount"]))
            if sm.get("quizNodeCount"):
                qz_nodes.append(int(sm["quizNodeCount"]))
            mt = ux_reverse.measure_session_micro_timings(bid, s, use_video=False)
            summ = mt.get("summary") or {}
            if summ.get("maxCloseDelaySec") is not None:
                comp_delays.append(float(summ["maxCloseDelaySec"]))
            if summ.get("totalFakeLoadingSec"):
                comp_fakes.append(float(summ["totalFakeLoadingSec"]))
            if post_paywall._norm_sub_state(s.get("subState")) in ("trial", "paid") and any(not f.get("hidden") for f in (s.get("frames") or [])):
                trial_count += 1
                pa = post_paywall.analyze_post_paywall_session(s, app=app)
                for tb in (pa.get("navigationTabs") or []):
                    if tb not in trial_tabs:
                        trial_tabs.append(tb)
                sa = pa.get("settingsAudit") or {}
                if sa.get("hasSettingsScreen"):
                    settings_checked += 1
                    if sa.get("cleanSubscribedSettings"):
                        clean_settings_hits += 1
                if pa.get("secondaryMonetization"):
                    sec_mon_hits += 1
    raw_ob = sorted(ob_nodes)[len(ob_nodes) // 2] if ob_nodes else 4
    raw_qz = sorted(qz_nodes)[len(qz_nodes) // 2] if qz_nodes else 2
    target_ob = max(3, min(8, raw_ob))
    target_qz = max(0, min(6, raw_qz))
    pls = remote_cfg.get("placements") or {}
    cold = pls.get("cold_launch") or {}
    delay_sec = float(cold.get("closeButtonDelaySec") or 3.0)
    ref_delay = ("%.1fs" % sorted(comp_delays)[len(comp_delays) // 2]) if comp_delays else "N/A"
    ref_fake = ("%.1fs" % sorted(comp_fakes)[len(comp_fakes) // 2]) if comp_fakes else "2.0s"

    trial_note = "%% " + (
        "Post-paywall evidence: %d trial/paid sessions | tabs: %s | clean subscribed settings: %d/%d" % (
            trial_count,
            ", ".join(_sanitize_mmd_token(t) for t in trial_tabs[:5]) or "none",
            clean_settings_hits,
            settings_checked,
        )
        if trial_count > 0
        else "WARNING: 0 trial/paid sessions recorded - post-purchase edges are baseline template"
    )
    clean_tabs = [_sanitize_mmd_token(t, 12) for t in trial_tabs[:4]]
    clean_tabs = [t for t in clean_tabs if t]
    if clean_tabs:
        tab_join = "/".join(clean_tabs)[:36].rstrip("/ ")
        home_label = "Start Using Pro (Tabs - %s)" % tab_join
    else:
        home_label = "Start Using Pro"
    use_clean_settings = (clean_settings_hits > 0) or bool((remote_cfg.get("trialGuard") or {}).get("hideUpgradeEntryWhenSubscribed"))
    has_consumables = bool(remote_cfg.get("consumablePacks")) or (sec_mon_hits > 0)
    bp_title = re.sub(r"[\r\n]+", " ", str(bp.get("name") or bp["slug"])).strip()

    lines = [
        "%% " + ("%s — Clean-Room iOS IAP 状态机 (Blueprint: %s)" % (bp_title, bp["slug"])),
        "%% " + ("Competitor deduped median: %d logical onboarding nodes (%d quiz), close delay %s, fake loading %s" % (
            raw_ob, raw_qz, ref_delay, ref_fake
        )),
        trial_note,
        "stateDiagram-v2",
        "    [*] --> Splash: Cold Launch",
        "    Splash --> ValueProp: Brand Ready",
        "    ValueProp --> Quiz: Next (target ~%d logical onboarding nodes)" % target_ob,
        "    Quiz --> Personalizing: Answers Saved (%d quiz steps)" % target_qz,
        "    Personalizing --> PermissionWarmup: Plan Built (est %s)" % ref_fake,
        "    PermissionWarmup --> SystemPermission: Pre-Prompt Accepted",
        "    SystemPermission --> ColdLaunchPaywall: After ATT/Notification",
        "    ColdLaunchPaywall --> PostPurchaseWelcome: Purchase / Trial Success",
        "    ColdLaunchPaywall --> ExitOfferPaywall: Dismiss (delay %.1fs)" % delay_sec,
        "    ExitOfferPaywall --> PostPurchaseWelcome: Claim Discount",
        "    ExitOfferPaywall --> HomeWorkspace: Skip / Free Tier",
        "    PostPurchaseWelcome --> HomeWorkspace: %s" % _sanitize_mmd_label(home_label),
        "    HomeWorkspace --> FeatureGatePaywall: Tap Locked Pro Action",
        "    HomeWorkspace --> UsageQuotaPaywall: Free Quota Exhausted",
        "    FeatureGatePaywall --> HomeWorkspace: Dismiss",
        "    UsageQuotaPaywall --> HomeWorkspace: Dismiss",
    ]
    if has_consumables:
        lines += [
            "    HomeWorkspace --> SecondaryConsumablePaywall: Need Extra AI Credits",
            "    SecondaryConsumablePaywall --> HomeWorkspace: Pack Purchased or Dismiss",
        ]
    if use_clean_settings:
        lines += [
            "    HomeWorkspace --> SettingsSubscribed: Open Settings (Hide Upgrade / Collapsible Drawers)",
            "    SettingsSubscribed --> CancelSaveOffer: Tap Manage/Cancel (Free Tier → SettingsUpgrade)",
        ]
    else:
        lines += [
            "    HomeWorkspace --> SettingsUpgrade: Open Settings → Upgrade",
            "    SettingsUpgrade --> CancelSaveOffer: Tap Manage/Cancel",
        ]
    lines.append("    CancelSaveOffer --> HomeWorkspace: Keep or Return")
    return "\n".join(lines) + "\n"


def _sanitize_mmd_token(txt, max_len=24):
    s = re.sub(r"[\r\n:;{}<>|\"'`\[\]#()]+", " ", str(txt or ""))
    s = s.replace("-->", "→").replace("->", "→")
    return re.sub(r"\s+", " ", s).strip()[:max_len]


def _sanitize_mmd_label(txt):
    s = re.sub(r"[\r\n:;{}<>|\"'`\[\]#]+", " ", str(txt or ""))
    s = s.replace("-->", "→").replace("->", "→")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > 64:
        s = s[:64].rstrip()
        if "(" in s and ")" not in s:
            s = s + ")"
    return s or "Start Using Pro"


def _build_copy_bank(bp, comp_apps, sessions_by_bid):
    buckets = {
        "value_prop": [],
        "quiz": [],
        "permission": [],
        "paywall": [],
        "exit_offer": [],
        "retention": [],
        "post_purchase": [],
        "settings_subscribed": [],
    }
    seen_texts = {k: set() for k in buckets}

    for app in comp_apps:
        bid = app["bundleId"]
        app_name = app.get("name") or bid
        for s in (sessions_by_bid.get(bid) or []):
            lang = s.get("language") or app.get("targetLanguage") or ""
            sub_st = post_paywall._norm_sub_state(s.get("subState"))
            vis_frames = [f for f in (s.get("frames") or []) if not f.get("hidden")]
            for pos, f in enumerate(vis_frames, 1):
                ct = f.get("chapterType") or ""
                if ct == "post_purchase" or (sub_st in ("trial", "paid") and ct in ("home", "feature") and pos <= 2):
                    bkey = "post_purchase"
                elif ct == "settings" and sub_st in ("trial", "paid"):
                    bkey = "settings_subscribed"
                elif ct == "paywall":
                    bkey = "paywall"
                elif ct in ("exit_offer", "cancel_flow"):
                    bkey = "exit_offer"
                elif ct in ("quiz", "personalizing"):
                    bkey = "quiz"
                elif ct in ("permission", "warmup"):
                    bkey = "permission"
                elif ct in ("retention", "growth_loop"):
                    bkey = "retention"
                elif ct in ("value_prop", "splash"):
                    bkey = "value_prop"
                else:
                    bkey = ""
                if not bkey:
                    continue
                raw = (f.get("ocrText") or "").strip()
                if not raw:
                    continue
                snippet = " / ".join(ln.strip() for ln in raw.splitlines() if ln.strip())[:200]
                norm_k = snippet.lower()[:80]
                if norm_k in seen_texts[bkey] or len(buckets[bkey]) >= 12:
                    continue
                seen_texts[bkey].add(norm_k)
                entry = {
                    "sourceApp": app_name,
                    "sourceBundleId": bid,
                    "language": lang,
                    "placement": f.get("placement") or "",
                    "patterns": f.get("patterns") or [],
                    "referenceCopy": snippet,
                    "originalRewriteHint": "提炼结构钩子后用 %s 原创品牌语气重写" % (bp.get("name") or bp["slug"]),
                }
                if f.get("paywallAnatomy"):
                    entry["anatomyHero"] = f["paywallAnatomy"].get("hero") or []
                    entry["anatomyCta"] = f["paywallAnatomy"].get("ctaText") or ""
                buckets[bkey].append(entry)

    # 附带收藏板关联文案
    col_refs = []
    for cid in (bp.get("collectionIds") or []):
        col = store.get_collection(cid, readonly=True)
        if col:
            col_refs.append({"collectionId": cid, "name": col.get("name"), "itemCount": len(col.get("items") or [])})

    return {
        "schemaVersion": "1.0",
        "appSlug": bp["slug"],
        "appName": bp.get("name") or bp["slug"],
        "generatedAt": store.now_iso(),
        "referencedCollections": col_refs,
        "chapters": buckets,
    }


def _build_analytics_schema(bp, remote_cfg):
    prefix = re.sub(r"[^a-z0-9_]", "_", (bp.get("analyticsPrefix") or bp["slug"]).lower()).strip("_") or "app"
    events = [
        {
            "name": "%s_app_open" % prefix,
            "stage": "acquisition",
            "description": "应用冷/热启动，记录启动次数与当前订阅态",
            "requiredProps": ["launch_count", "sub_status", "app_version", "locale"],
            "optionalProps": ["attribution_source", "deeplink_campaign"],
            "cmsMappingHint": "shared-cms.events.app_open",
        },
        {
            "name": "%s_onboarding_step_view" % prefix,
            "stage": "onboarding",
            "description": "冷启动引导页曝光",
            "requiredProps": ["step_index", "step_id", "chapter_type"],
            "optionalProps": ["duration_ms"],
            "cmsMappingHint": "shared-cms.funnel.onboarding_step",
        },
        {
            "name": "%s_quiz_answer" % prefix,
            "stage": "onboarding",
            "description": "诊断问卷作答，用于个性化与分群归因",
            "requiredProps": ["question_id", "answer_value", "step_index"],
            "optionalProps": [],
            "cmsMappingHint": "shared-cms.funnel.quiz_answer",
        },
        {
            "name": "%s_permission_result" % prefix,
            "stage": "onboarding",
            "description": "系统权限弹窗授权结果（ATT / 通知 / 相册）",
            "requiredProps": ["permission_type", "status", "had_pre_prompt"],
            "optionalProps": [],
            "cmsMappingHint": "shared-cms.funnel.permission",
        },
        {
            "name": "%s_paywall_view" % prefix,
            "stage": "monetization",
            "description": "付费墙曝光，严格带出 placement 与远程实验桶",
            "requiredProps": ["placement", "template_style", "primary_sku", "trial_toggle_on"],
            "optionalProps": ["experiment_id", "variant_id", "close_delay_sec"],
            "cmsMappingHint": "shared-cms.paywall.impression",
        },
        {
            "name": "%s_paywall_cta_tap" % prefix,
            "stage": "monetization",
            "description": "点击付费墙主购买/试用 CTA 按钮",
            "requiredProps": ["placement", "selected_sku", "trial_toggle_on"],
            "optionalProps": ["price_display"],
            "cmsMappingHint": "shared-cms.paywall.cta_tap",
        },
        {
            "name": "%s_trial_start" % prefix,
            "stage": "revenue",
            "description": "StoreKit 2 确认免费试用开启（附 appAccountToken）",
            "requiredProps": ["placement", "product_id", "trial_days", "transaction_id"],
            "optionalProps": ["original_transaction_id"],
            "cmsMappingHint": "shared-cms.iap.trial_started",
        },
        {
            "name": "%s_purchase_success" % prefix,
            "stage": "revenue",
            "description": "StoreKit 2 购买/买断验证成功",
            "requiredProps": ["placement", "product_id", "price_value", "currency", "transaction_id"],
            "optionalProps": ["is_intro_offer", "is_promo_offer"],
            "cmsMappingHint": "shared-cms.iap.purchased",
        },
        {
            "name": "%s_paywall_dismiss" % prefix,
            "stage": "monetization",
            "description": "关闭付费墙，触发 Exit Offer 判断",
            "requiredProps": ["placement", "dwell_ms", "triggered_exit_offer"],
            "optionalProps": [],
            "cmsMappingHint": "shared-cms.paywall.dismiss",
        },
        {
            "name": "%s_cancel_save_shown" % prefix,
            "stage": "retention",
            "description": "设置页/取消流程触达挽留优惠页",
            "requiredProps": ["placement", "offer_sku", "accepted"],
            "optionalProps": ["cancel_reason"],
            "cmsMappingHint": "shared-cms.retention.cancel_save",
        },
    ]
    if remote_cfg.get("consumablePacks"):
        events.extend([
            {
                "name": "%s_consumable_purchase" % prefix,
                "stage": "revenue",
                "description": "消耗型点数加购包购买成功并入账 credits",
                "requiredProps": ["product_id", "credits_added", "price_value", "transaction_id"],
                "optionalProps": ["placement"],
                "cmsMappingHint": "shared-cms.iap.consumable_purchased",
            },
            {
                "name": "%s_credit_consumed" % prefix,
                "stage": "engagement",
                "description": "执行高成本功能/AI 请求扣除点数",
                "requiredProps": ["feature_id", "credits_spent", "remaining_credits"],
                "optionalProps": ["sub_status"],
                "cmsMappingHint": "shared-cms.credits.consumed",
            },
        ])
    if remote_cfg.get("trialGuard"):
        events.append({
            "name": "%s_free_quota_blocked" % prefix,
            "stage": "monetization",
            "description": "命中免费每日次数/试用风控上限触发提示",
            "requiredProps": ["quota_type", "daily_limit", "sub_status"],
            "optionalProps": ["placement"],
            "cmsMappingHint": "shared-cms.guard.quota_blocked",
        })
    return {
        "schemaVersion": "1.0",
        "appSlug": bp["slug"],
        "bundleId": bp.get("bundleIdDraft"),
        "eventPrefix": prefix,
        "cmsPipeline": {
            "backend": "cloudflare-workers-shared-cms",
            "identityModel": "anonymous_app_account_token_uuid",
            "placements": sorted(list((remote_cfg.get("placements") or {}).keys())),
        },
        "events": events,
    }


def _build_aso_and_review_checklist(bp, comp_apps, storekit_cfg):
    lines = [
        "# %s — ASO 多区文案框架与 Apple 审前核对清单" % (bp.get("name") or bp["slug"]),
        "",
        "## 1. 标杆竞品多区 Store 元数据与价格参考",
        "",
    ]
    if comp_apps:
        for app in comp_apps:
            lines += [
                "### %s (`%s`)" % (app.get("name") or app["bundleId"], app["bundleId"]),
                "- **副标题**: %s" % (app.get("subtitle") or "-"),
                "- **推广文案**: %s" % (app.get("promotionalText") or "-"),
                "- **主地区 / 内购区间**: %s / %s – %s" % (
                    (app.get("storeCountry") or "-").upper(),
                    app.get("iapMin") or "-",
                    app.get("iapMax") or "-",
                ),
                "- **宣传图数量**: %d 张（建议先提炼前 3 张首屏痛点钩子）" % len(app.get("storeScreenshots") or []),
                "",
            ]
    else:
        lines += ["- 暂无关联竞品，请先在蓝图关联竞品后重新导出。", ""]

    subs = ((storekit_cfg.get("subscriptionGroups") or [{}])[0]).get("subscriptions") or []
    prods = storekit_cfg.get("products") or []
    lines += [
        "## 2. 本应用拟配置内购 SKU 清单",
        "",
    ]
    for s in subs:
        intro = s.get("introductoryOffer") or {}
        lines.append("- `%s` · %s · 周期 `%s` · 展示价 `%s`%s" % (
            s.get("productID"),
            s.get("referenceName"),
            s.get("recurringSubscriptionPeriod"),
            s.get("displayPrice"),
            (" · 试用 %s" % intro.get("subscriptionPeriod")) if intro else "",
        ))
    for p in prods:
        ptype = p.get("type") or "NonConsumable"
        if ptype == "Consumable":
            lines.append("- `%s` · %s · 消耗型点数包 · 展示价 `%s`（⚠️ ASC 商品描述严格 `<= 55` 字符）" % (
                p.get("productID"), p.get("referenceName"), p.get("displayPrice")
            ))
        else:
            lines.append("- `%s` · %s · 一次性买断 · 展示价 `%s`" % (
                p.get("productID"), p.get("referenceName"), p.get("displayPrice")
            ))

    lines += [
        "",
        "## 3. Apple App Review 审前必查核对表（2.1 / 3.1.2 / 4.2 / 4.3 / 5.1.1 / ITMS 硬门禁）",
        "",
        "- [ ] **Guideline 2.1 (App Completeness & Release 包净化)**: 所有付费 SKU 在 StoreKit 2 沙盒与审核环境可正常拉价、购买、恢复购买 (`Transaction.currentEntitlements` + `AppStore.sync()`)；**Release 归档 `.ipa` 内严禁残留 `.storekit` 沙盒文件**。",
        "- [ ] **ITMS-90626 (AppIntents 零 Siri 商标词)**: 全部 `AppIntent`、`AppShortcutsProvider` 及中英文 `.xcstrings` 描述与示例词严禁包含 `siri`（改用 `voice command` / `shortcut` / `语音快捷指令`）。",
        "- [ ] **ITMS-90183 / ITMS-91053 (包类型与隐私清单)**: 主 App 与 WidgetKit 扩展 `CFBundlePackageType` 必须使用 `$(PRODUCT_BUNDLE_PACKAGE_TYPE)`（编译为 `APPL` / `XPC!`），且双端均配备 `PrivacyInfo.xcprivacy`（如 `UserDefaults` API 原因 `CA92.1`）。",
        "- [ ] **Guideline 3.1.2 (Subscriptions & 商业化体验)**: 付费墙清晰展示订阅标题、周期、价格（非仅折合周/日价小字）、免费试用转自动续费提醒、隐私政策与使用条款链接、Restore Purchases 入口；商业化阶段**禁用试用 Day-2 主动退订推送**，**已订阅/试用态在设置页隐藏升级入口与挽留弹窗**，试用期不赠送高成本云端额度 (`trialBonusCredits=0`)。",
        "- [ ] **Guideline 4.2 (无外设/无车机审核兜底)**: 涉及车载/外设硬件能力时，必须在 iPhone 端内置 1:1 模拟器或离线演示模式，确保审核员无需实车/硬件即可完整验收。",
        "- [ ] **Guideline 4.3 (Spam / Copycat 防关联与区域隔离)**:",
        "  - [ ] 使用独立全新 Apple Developer 账号、独立 Bundle ID、独立域名与独立 Cloudflare/阿里云节点；",
        "  - [ ] 100% 原创 UI 设计与色板/字号体系（P6 可直接跑相似门禁核对与竞品视觉距离）；",
        "  - [ ] 首屏宣传图与核心功能具有明确差异化价值，非套壳换皮；若排除特定地区（如 174 地区不含中国大陆），App 本体与全套 SKU 须在 ASC 同步勾选。",
        "- [ ] **Guideline 5.1.1 / 5.1.2(i) (Privacy & ATT)**: 先展示自研价值预热页再弹系统权限；无第三方广告/归因追踪 SDK（`NSPrivacyTracking=false`）时严禁弹出 ATT 弹窗，归因降级使用 SKAdNetwork / `appAccountToken`。",
        "",
    ]
    c_notes = [str(x).strip() for x in (bp.get("complianceNotes") or []) if str(x).strip()]
    if c_notes:
        lines += ["## 4. 项目专属合规与审核防坑说明", ""]
        for cn in c_notes:
            lines.append("- [ ] %s" % cn)
        lines.append("")
    return "\n".join(lines)


def validate_exported_specs_dir(out_dir):
    """验证导出目录内 9 件套是否全部存在且结构合法，返回 (ok, report)。"""
    errors = []
    checks = {}
    if not out_dir or not os.path.isdir(out_dir):
        return False, {"errors": ["导出目录不存在"], "checks": checks}

    for fn in SPECS_FILENAMES:
        fp = os.path.join(out_dir, fn)
        exists = os.path.isfile(fp) and os.path.getsize(fp) > 0
        checks[fn] = {"exists": exists}
        if not exists:
            errors.append("缺少或空文件: %s" % fn)

    sk_path = os.path.join(out_dir, "03_Products.storekit")
    if os.path.isfile(sk_path):
        try:
            with open(sk_path, "r", encoding="utf-8") as f:
                sk_data = json.loads(f.read())
            ok, errs = monetization.validate_storekit_config(sk_data)
            checks["03_Products.storekit"]["valid"] = ok
            if not ok:
                errors.extend("StoreKit: " + e for e in errs)
        except Exception as e:
            checks["03_Products.storekit"]["valid"] = False
            errors.append("StoreKit JSON 解析失败: %s" % e)

    rc_path = os.path.join(out_dir, "03_PaywallRemoteConfig.json")
    if os.path.isfile(rc_path):
        try:
            with open(rc_path, "r", encoding="utf-8") as f:
                rc_data = json.loads(f.read())
            ok, errs = monetization.validate_paywall_remote_config(rc_data)
            checks["03_PaywallRemoteConfig.json"]["valid"] = ok
            if not ok:
                errors.extend("RemoteConfig: " + e for e in errs)
        except Exception as e:
            checks["03_PaywallRemoteConfig.json"]["valid"] = False
            errors.append("RemoteConfig JSON 解析失败: %s" % e)

    mmd_path = os.path.join(out_dir, "02_Flow_StateMachine.mmd")
    if os.path.isfile(mmd_path):
        with open(mmd_path, "r", encoding="utf-8") as f:
            mmd_txt = f.read()
        mmd_lines = mmd_txt.splitlines()
        bad_single_pct = any(
            ln.lstrip().startswith("%") and not ln.lstrip().startswith("%%")
            for ln in mmd_lines
        )
        seen_header = False
        bad_pre_header = False
        for ln in mmd_lines:
            st_ln = ln.strip()
            if not st_ln or st_ln.startswith("%%"):
                continue
            if st_ln == "stateDiagram-v2":
                seen_header = True
                break
            bad_pre_header = True
            break
        ok_mmd = seen_header and ("-->" in mmd_txt) and not bad_single_pct and not bad_pre_header
        checks["02_Flow_StateMachine.mmd"]["valid"] = ok_mmd
        if bad_single_pct:
            errors.append("Mermaid 状态图存在单 % 非法注释行（必须使用 %%）")
        if bad_pre_header or not seen_header:
            errors.append("Mermaid 状态图缺少 stateDiagram-v2 声明或声明前存在非注释内容")
        if "-->" not in mmd_txt:
            errors.append("Mermaid 状态图缺少状态转移边 -->")

    for jfn, req_key in (("04_Copy_Bank.json", "chapters"), ("05_Analytics_Schema.json", "events"), ("07_Design_Tokens.json", "colors")):
        jp = os.path.join(out_dir, jfn)
        if os.path.isfile(jp):
            try:
                with open(jp, "r", encoding="utf-8") as f:
                    jd = json.loads(f.read())
                ok_j = bool(jd.get(req_key))
                checks[jfn]["valid"] = ok_j
                if not ok_j:
                    errors.append("%s 缺少字段 %s" % (jfn, req_key))
            except Exception as e:
                checks[jfn]["valid"] = False
                errors.append("%s JSON 解析失败: %s" % (jfn, e))

    gp = os.path.join(out_dir, "08_Apple_43_Guard_Report.json")
    if os.path.isfile(gp):
        try:
            with open(gp, "r", encoding="utf-8") as f:
                gd = json.loads(f.read())
            ok_g = gd.get("status") in ("PASS", "WARN", "BLOCK")
            checks["08_Apple_43_Guard_Report.json"]["valid"] = ok_g
            if not ok_g:
                errors.append("08_Apple_43_Guard_Report.json status 非法")
        except Exception as e:
            checks["08_Apple_43_Guard_Report.json"]["valid"] = False
            errors.append("08_Apple_43_Guard_Report.json JSON 解析失败: %s" % e)

    return len(errors) == 0, {"errors": errors, "checks": checks}


def resolve_safe_repo_specs_dir(sync_to_repo_slug, repos_root=None):
    """严格沙箱校验目标仓库路径，确保仅落在 ~/repos/<safe_slug>/specs/ 内。"""
    raw = (sync_to_repo_slug or "").strip()
    if not _SLUG_RE.match(raw):
        raise RuntimeError("非法仓库名称 sync_to_repo_slug（仅允许小写字母、数字和连字符，长度 2–49）")
    base = os.path.realpath(os.path.expanduser(repos_root or os.environ.get("APPR_REPOS_ROOT") or _DEFAULT_REPOS_ROOT))
    repo_dir = os.path.realpath(os.path.join(base, raw))
    if os.path.commonpath([base, repo_dir]) != base or repo_dir == base:
        raise RuntimeError("拒绝路径越权写入: %s" % raw)
    specs_dir = os.path.realpath(os.path.join(repo_dir, "specs"))
    if os.path.commonpath([repo_dir, specs_dir]) != repo_dir:
        raise RuntimeError("拒绝路径越权写入 specs")
    return specs_dir


def export_blueprint_specs(slug, sync_to_repo_slug=None, repos_root=None):
    """为立项蓝图生成并校验完整 9 件套 specs/，返回导出记录与校验报告。"""
    s = normalize_slug(slug)
    bp = get_blueprint(s)
    if not bp:
        raise LookupError("找不到立项蓝图: %s" % s)

    comp_apps, sessions_by_bid, reviews_by_bid = _load_competitor_bundle(bp.get("competitorBundleIds") or [])

    storekit_cfg = monetization.generate_storekit_config(bp, comp_apps)
    sk_ok, sk_errs = monetization.validate_storekit_config(storekit_cfg)
    if not sk_ok:
        raise RuntimeError("StoreKit 配置校验失败: %s" % "; ".join(sk_errs))

    remote_cfg = monetization.generate_paywall_remote_config(bp, comp_apps)
    rc_ok, rc_errs = monetization.validate_paywall_remote_config(remote_cfg)
    if not rc_ok:
        raise RuntimeError("PaywallRemoteConfig 校验失败: %s" % "; ".join(rc_errs))

    bp_readiness = post_paywall.evaluate_blueprint_readiness(s)
    prd_md = _build_prd_markdown(bp, comp_apps, sessions_by_bid, reviews_by_bid, remote_cfg, readiness=bp_readiness)
    mmd_txt = _build_flow_state_machine_mmd(bp, comp_apps, sessions_by_bid, remote_cfg)
    copy_bank = _build_copy_bank(bp, comp_apps, sessions_by_bid)
    analytics_schema = _build_analytics_schema(bp, remote_cfg)
    aso_md = _build_aso_and_review_checklist(bp, comp_apps, storekit_cfg)
    design_tokens = design_guard.synthesize_blueprint_design_tokens(bp, comp_apps)
    guard_report = design_guard.audit_43_visual_similarity(blueprint_slug=s)

    contents = {
        "01_PRD_and_Differentiation.md": prd_md,
        "02_Flow_StateMachine.mmd": mmd_txt,
        "03_Products.storekit": json.dumps(storekit_cfg, ensure_ascii=False, indent=2) + "\n",
        "03_PaywallRemoteConfig.json": json.dumps(remote_cfg, ensure_ascii=False, indent=2) + "\n",
        "04_Copy_Bank.json": json.dumps(copy_bank, ensure_ascii=False, indent=2) + "\n",
        "05_Analytics_Schema.json": json.dumps(analytics_schema, ensure_ascii=False, indent=2) + "\n",
        "06_ASO_and_Review_Checklist.md": aso_md,
        "07_Design_Tokens.json": json.dumps(design_tokens, ensure_ascii=False, indent=2) + "\n",
        "08_Apple_43_Guard_Report.json": json.dumps(guard_report, ensure_ascii=False, indent=2) + "\n",
    }

    ts = time.strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(exports_root(s), ts)
    n = 1
    while os.path.exists(out_dir):
        n += 1
        out_dir = os.path.join(exports_root(s), "%s-%d" % (ts, n))
    os.makedirs(out_dir, exist_ok=True)

    file_hashes = {}
    try:
        for fname, body in contents.items():
            fp = os.path.join(out_dir, fname)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(body)
            file_hashes[fname] = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]

        valid_ok, valid_report = validate_exported_specs_dir(out_dir)
        if not valid_ok:
            raise RuntimeError("导出规格包校验失败: %s" % "; ".join(valid_report["errors"]))
    except Exception:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise

    synced_dir = ""
    if sync_to_repo_slug:
        synced_dir = resolve_safe_repo_specs_dir(sync_to_repo_slug, repos_root=repos_root)
        os.makedirs(synced_dir, exist_ok=True)
        for fname, body in contents.items():
            with open(os.path.join(synced_dir, fname), "w", encoding="utf-8") as f:
                f.write(body)

    rec = {
        "exportedAt": store.now_iso(),
        "exportDir": out_dir,
        "syncedSpecsDir": synced_dir,
        "files": list(SPECS_FILENAMES),
        "hashes": file_hashes,
        "valid": True,
        "guard43Status": guard_report["status"],
        "guard43MaxScore": guard_report["maxScore"],
        "readinessStatus": bp_readiness["status"],
        "readinessScore": bp_readiness["score"],
        "readinessWarningsCount": len(bp_readiness["warnings"]),
    }
    bpath = blueprint_path(s)
    with store._file_lock(bpath):
        cur = get_blueprint(s) or bp
        exps = list(cur.get("exports") or [])
        exps.insert(0, rec)
        cur["exports"] = exps[:20]
        cur["lastGuard43"] = {
            "status": guard_report["status"],
            "maxScore": guard_report["maxScore"],
            "checkedAt": rec["exportedAt"],
        }
        cur["tokensSummary"] = {
            "isDark": design_tokens["isDark"],
            "colors": design_tokens["colors"],
            "wcagTextContrast": design_tokens["wcagTextContrast"],
        }
        cur["updatedAt"] = store.now_iso()
        store._write(bpath, cur)

    return {
        "blueprint": cur,
        "export": rec,
        "readiness": bp_readiness,
        "validation": valid_report,
        "previews": {
            "prd": prd_md,
            "stateMachine": mmd_txt,
            "storekit": storekit_cfg,
            "remoteConfig": remote_cfg,
            "copyBank": copy_bank,
            "analyticsSchema": analytics_schema,
            "asoChecklist": aso_md,
            "designTokens": design_tokens,
            "guard43": guard_report,
        },
    }


def build_blueprint_zip(slug):
    """将蓝图最新 9 件套规格包打包为 ZIP 二进制字节流（若无导出则先自动生成）。"""
    s = normalize_slug(slug)
    bp = get_blueprint(s)
    if not bp:
        raise LookupError("找不到立项蓝图: %s" % s)
    exps = bp.get("exports") or []
    latest_dir = exps[0].get("exportDir") if exps else ""
    if not latest_dir or not os.path.isdir(latest_dir):
        res = export_blueprint_specs(s)
        latest_dir = res["export"]["exportDir"]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fn in SPECS_FILENAMES:
            fp = os.path.join(latest_dir, fn)
            if os.path.isfile(fp):
                zf.write(fp, arcname="specs/" + fn)
    return buf.getvalue(), "%s-specs.zip" % s
