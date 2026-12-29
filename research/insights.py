import json
"""P35 竞品差评痛点→章节映射与 DESIGN.md（SwiftUI Token）生成器（100% 离线，Python 3.9 兼容）。

对齐 App Research v2 Sprint 4：
1. 复用 appstore.classify_review_pains 对 1-2 星差评聚类，并将每类痛点精准映射到会话真实章节（Paywall / Onboarding / Core）；
2. 复用 design_guard.extract_app_design_tokens 聚合跨屏色彩、WCAG 对比度、排版比例与明暗占比，
   输出可直接喂给 SwiftUI / AI Coding Agent 的 DESIGN.md 规格文档。
"""
from . import appstore, design_guard

# 差评痛点 ID -> 优先映射的会话章节类型与产品破局建议
PAIN_CHAPTER_TARGETS = {
    "billing": {
        "chapterTypes": ("paywall", "offer", "exit_offer", "pricing", "settings"),
        "action": "在付费墙明确展示试用时长、续费日与取消路径，降低 Day 0 退订与退款投诉",
    },
    "price": {
        "chapterTypes": ("paywall", "offer", "exit_offer", "pricing"),
        "action": "优化定价锚点或增加限时/年付折算说明，前置核心价值演示后再出付费墙",
    },
    "ux": {
        "chapterTypes": ("onboarding", "quiz", "permission", "value_prop"),
        "action": "精简首启引导与权限弹窗链路，提供跳过入口并缩短到达首个 Aha Moment 的步数",
    },
    "login": {
        "chapterTypes": ("signup", "login", "account", "settings"),
        "action": "支持免登录游客体验核心功能，将「恢复购买」置于付费墙与设置页显眼位置",
    },
    "ads": {
        "chapterTypes": ("ad", "splash", "onboarding", "home"),
        "action": "控制开屏/插屏广告频次，确保关闭按钮清晰可见，避免首启即打断核心任务",
    },
    "bug": {
        "chapterTypes": ("home", "feature", "core", "result"),
        "action": "强化核心链路异常兜底与离线容错，在首屏展示明确加载进度与错误恢复引导",
    },
    "ai_quality": {
        "chapterTypes": ("home", "feature", "core", "result"),
        "action": "提供高质量示例与结果二次微调入口，缩小用户心理预期与实际输出之间的落差",
    },
}


def map_reviews_to_chapters(reviews_input, sess, max_rating=2):
    """将 1~max_rating 星差评痛点映射到会话章节，输出可用于立项决策的痛点热点图。"""
    if isinstance(reviews_input, dict):
        items = list(reviews_input.get("items") or reviews_input.get("reviews") or [])
    else:
        items = list(reviews_input or [])

    chapters = list((sess or {}).get("chapters") or [])
    ch_by_type = {}
    for ch in chapters:
        ct = (ch.get("type") or "other").lower()
        ch_by_type.setdefault(ct, []).append(ch)

    low_star = []
    pain_buckets = {}

    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            rating = int(it.get("rating") or 0)
        except (TypeError, ValueError):
            rating = 0
        if rating <= 0 or rating > int(max_rating or 2):
            continue
        title = (it.get("title") or "").strip()
        content = (it.get("content") or it.get("body") or "").strip()
        pains = list(it.get("pains") or []) or appstore.classify_review_pains(title, content, rating=rating)
        low_star.append({"rating": rating, "title": title, "content": content, "pains": pains})
        quote = (title + " — " + content).strip(" —")[:140]
        for pid in pains:
            b = pain_buckets.setdefault(pid, {
                "painId": pid,
                "painLabel": appstore.REVIEW_PAIN_LABELS.get(pid, pid),
                "count": 0,
                "quotes": [],
                "productAction": (PAIN_CHAPTER_TARGETS.get(pid) or {}).get("action", ""),
            })
            b["count"] += 1
            if quote and len(b["quotes"]) < 3 and quote not in b["quotes"]:
                b["quotes"].append(quote)

    pain_clusters = sorted(pain_buckets.values(), key=lambda x: (-x["count"], x["painId"]))

    chapter_hotspots = {}
    unmapped_pains = []

    for cluster in pain_clusters:
        pid = cluster["painId"]
        target_types = (PAIN_CHAPTER_TARGETS.get(pid) or {}).get("chapterTypes") or ()
        matched_chs = []
        for tt in target_types:
            if tt in ch_by_type:
                matched_chs.extend(ch_by_type[tt])
                break
        if not matched_chs:
            unmapped_pains.append({
                "painId": pid,
                "painLabel": cluster["painLabel"],
                "count": cluster["count"],
                "productAction": cluster["productAction"],
            })
            continue
        for ch in matched_chs:
            cid = ch.get("id") or ch.get("type") or "ch"
            hs = chapter_hotspots.setdefault(cid, {
                "chapterId": cid,
                "chapterTitle": ch.get("title") or ch.get("type") or "未命名章节",
                "chapterType": ch.get("type") or "other",
                "painCount": 0,
                "topPains": [],
                "sampleQuotes": [],
                "productActions": [],
            })
            hs["painCount"] += cluster["count"]
            hs["topPains"].append({
                "painId": pid,
                "painLabel": cluster["painLabel"],
                "count": cluster["count"],
            })
            for q in cluster["quotes"]:
                if q not in hs["sampleQuotes"] and len(hs["sampleQuotes"]) < 4:
                    hs["sampleQuotes"].append(q)
            if cluster["productAction"] and cluster["productAction"] not in hs["productActions"]:
                hs["productActions"].append(cluster["productAction"])

    hotspots_list = sorted(chapter_hotspots.values(), key=lambda x: -x["painCount"])
    return {
        "totalReviews": len(items),
        "lowStarCount": len(low_star),
        "maxRating": int(max_rating or 2),
        "painClusters": pain_clusters,
        "chapterHotspots": hotspots_list,
        "unmappedPains": unmapped_pains,
    }



def _resolve_frame_chapter_type(frame, idx_to_ch_type):
    """解析单帧的标准化章节类型（优先 chapterType / chapters 映射，回退 tags）。"""
    ctype = (frame.get("chapterType") or "").strip().lower()
    if ctype:
        return ctype
    fidx = frame.get("idx")
    if fidx in idx_to_ch_type and idx_to_ch_type[fidx]:
        return idx_to_ch_type[fidx]
    tags = [str(t).strip().lower() for t in (frame.get("tags") or [])]
    for cand in (
        "paywall", "exit_offer", "offer", "pricing",
        "permission", "warmup", "signup", "login",
        "quiz", "personalizing", "value_prop", "onboarding",
        "home", "feature", "core", "result", "splash", "ad", "settings",
    ):
        if cand in tags:
            return cand
    return "other"


def analyze_onboarding_friction(frames, chapters=None):
    """P38 首启摩擦度与 Time-to-Value (TTV) 离线启发式评估（100% 本地，Python 3.9 兼容）。"""
    frames = list(frames or [])
    idx_to_ch_type = {}
    for ch in (chapters or []):
        ct = (ch.get("type") or "").strip().lower()
        for fidx in (ch.get("frameIdxs") or []):
            idx_to_ch_type[fidx] = ct

    value_types = {"home", "feature", "core", "result"}
    paywall_types = {"paywall", "offer", "exit_offer", "pricing"}
    login_types = {"signup", "login", "account"}
    quiz_types = {"quiz", "personalizing"}
    warmup_types = {"warmup", "value_prop"}

    taps_to_first_value = None
    taps_to_paywall = None
    quiz_steps = 0
    permission_count = 0
    cold_permission_count = 0
    walls_before_value = []
    seen_warmup = False

    for pos, f in enumerate(frames, 1):
        ctype = _resolve_frame_chapter_type(f, idx_to_ch_type)
        if ctype in warmup_types:
            seen_warmup = True
        if ctype in quiz_types:
            quiz_steps += 1
        if ctype == "permission":
            permission_count += 1
            if not seen_warmup:
                cold_permission_count += 1
        if ctype in paywall_types and taps_to_paywall is None:
            taps_to_paywall = pos
        if ctype in value_types and taps_to_first_value is None:
            taps_to_first_value = pos
        if taps_to_first_value is None:
            if ctype in login_types and "signup_wall" not in walls_before_value:
                walls_before_value.append("signup_wall")
            elif ctype in quiz_types and "quiz_wall" not in walls_before_value:
                walls_before_value.append("quiz_wall")
            elif ctype == "permission" and "permission_wall" not in walls_before_value:
                walls_before_value.append("permission_wall")
            elif ctype in paywall_types and "paywall_wall" not in walls_before_value:
                walls_before_value.append("paywall_wall")
            elif ctype == "ad" and "ad_wall" not in walls_before_value:
                walls_before_value.append("ad_wall")

    forced_login_before_value = "signup_wall" in walls_before_value
    hard_paywall_before_value = "paywall_wall" in walls_before_value
    score = 0
    flags = []

    if forced_login_before_value:
        score += 22
        flags.append({
            "id": "forced_login_before_value",
            "severity": "high",
            "title": "未展示核心价值即强制登录",
            "detail": "用户在进入首页/核心功能前遇到注册登录墙，易触发首启高流失。",
        })
    if cold_permission_count > 0:
        score += min(24, cold_permission_count * 16)
        flags.append({
            "id": "cold_permission_prompt",
            "severity": "high",
            "title": "未经预热直接弹出系统权限",
            "detail": "检测到 %d 次系统权限弹窗前缺少价值说明或软引导（Warmup）屏。" % cold_permission_count,
        })
    if hard_paywall_before_value:
        score += 18
        flags.append({
            "id": "hard_paywall_before_value",
            "severity": "medium",
            "title": "首启前置付费墙（第 %d 帧）" % (taps_to_paywall or 1),
            "detail": "付费墙出现在核心体验之前，需确保前序价值演示足够充分以平衡 Day 0 转化与留存。",
        })
    if quiz_steps >= 4:
        score += min(20, (quiz_steps - 3) * 5 + 10)
        flags.append({
            "id": "long_onboarding_quiz",
            "severity": "medium",
            "title": "长问卷引导链（%d 步）" % quiz_steps,
            "detail": "连续 %d 帧处于问卷/个性化环节，过长表单会显著拉长 Time-to-Value。" % quiz_steps,
        })
    if taps_to_first_value is not None and taps_to_first_value >= 8:
        score += min(16, (taps_to_first_value - 7) * 3)
        flags.append({
            "id": "long_time_to_value",
            "severity": "medium",
            "title": "到达首个核心价值路径偏长（%d 步）" % taps_to_first_value,
            "detail": "用户需经历 %d 帧才首次触达主功能界面。" % taps_to_first_value,
        })
    elif taps_to_first_value is None and len(frames) >= 4:
        score += 16
        flags.append({
            "id": "no_value_reached",
            "severity": "medium",
            "title": "会话内未触达核心主界面",
            "detail": "在已采集的 %d 帧内始终停留在引导、权限或付费墙环节。" % len(frames),
        })

    score = max(0, min(100, int(score)))
    level = "high" if score >= 60 else ("medium" if score >= 30 else "low")
    return {
        "totalFrames": len(frames),
        "tapsToFirstValue": taps_to_first_value,
        "tapsToPaywall": taps_to_paywall,
        "quizSteps": quiz_steps,
        "permissionCount": permission_count,
        "coldPermissionCount": cold_permission_count,
        "wallCountBeforeValue": len(walls_before_value),
        "wallsBeforeValue": walls_before_value,
        "forcedLoginBeforeValue": forced_login_before_value,
        "hardPaywallBeforeValue": hard_paywall_before_value,
        "frictionScore": score,
        "frictionLevel": level,
        "flags": flags,
    }


def _sanitize_mermaid_text(text, max_len=28):
    """清理 Mermaid 节点/边标签中的引号、括号与换行，确保生成的语法 100% 可渲染。"""
    cleaned = " ".join(str(text or "").split())
    for ch in ('"', "'", "[", "]", "(", ")", "{", "}", "|", "`", ";", "<", ">"):
        cleaned = cleaned.replace(ch, " ")
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def render_utg_mermaid(frames, chapters=None, max_nodes=24):
    """将采集帧序列折叠为可直接粘贴至 GitHub / Notion / Cursor 的 Mermaid flowchart LR 图谱。"""
    frames = list(frames or [])
    if not frames:
        return 'flowchart LR\n    S0["Empty Session"]\n'

    idx_to_ch_type = {}
    idx_to_ch_title = {}
    for ch in (chapters or []):
        ct = (ch.get("type") or "").strip().lower()
        title = (ch.get("title") or "").strip()
        for fidx in (ch.get("frameIdxs") or []):
            idx_to_ch_type[fidx] = ct
            if title:
                idx_to_ch_title[fidx] = title

    groups = []
    for f in frames:
        fidx = f.get("idx")
        ctype = _resolve_frame_chapter_type(f, idx_to_ch_type)
        ctitle = idx_to_ch_title.get(fidx) or ctype or "screen"
        na = f.get("nextAction") if isinstance(f.get("nextAction"), dict) else None
        action_label = (na.get("label") or na.get("type") or "") if na else ""
        if groups and groups[-1]["type"] == ctype and groups[-1]["title"] == ctitle:
            groups[-1]["count"] += 1
            groups[-1]["endIdx"] = fidx
            if action_label:
                groups[-1]["edgeLabel"] = action_label
        else:
            groups.append({
                "type": ctype,
                "title": ctitle,
                "startIdx": fidx,
                "endIdx": fidx,
                "count": 1,
                "edgeLabel": action_label,
            })

    truncated = False
    limit = max(2, int(max_nodes or 24))
    if len(groups) > limit:
        groups = groups[:limit]
        truncated = True

    lines = ["flowchart LR"]
    class_assignments = []
    for i, g in enumerate(groups, 1):
        nid = "S%d" % i
        safe_title = _sanitize_mermaid_text(g["title"], max_len=24) or "Screen"
        if g["count"] > 1:
            label = "#%s %s (%d frames)" % (g["startIdx"], safe_title, g["count"])
        else:
            label = "#%s %s" % (g["startIdx"], safe_title)
        lines.append('    %s["%s"]' % (nid, label))
        ct = g["type"]
        if ct in ("paywall", "offer", "exit_offer", "pricing"):
            class_assignments.append((nid, "paywall"))
        elif ct == "permission":
            class_assignments.append((nid, "permission"))
        elif ct in ("home", "feature", "core", "result"):
            class_assignments.append((nid, "value"))
        elif ct in ("signup", "login", "account", "ad"):
            class_assignments.append((nid, "friction"))

    for i in range(1, len(groups)):
        edge = _sanitize_mermaid_text(groups[i - 1].get("edgeLabel") or "", max_len=20)
        if edge:
            lines.append('    S%d -->|" %s "| S%d' % (i, edge, i + 1))
        else:
            lines.append("    S%d --> S%d" % (i, i + 1))

    if truncated:
        lines.append('    S%d --> SMORE["... more screens"]' % len(groups))

    lines.extend([
        "    classDef paywall fill:#FEF3C7,stroke:#D97706,color:#92400E",
        "    classDef permission fill:#FEE2E2,stroke:#DC2626,color:#991B1B",
        "    classDef value fill:#DCFCE7,stroke:#16A34A,color:#166534",
        "    classDef friction fill:#E0E7FF,stroke:#4F46E5,color:#3730A3",
    ])
    for nid, cls_name in class_assignments:
        lines.append("    class %s %s" % (nid, cls_name))

    return "\n".join(lines) + "\n"


def render_design_md(app, sess=None, app_tokens=None, pain_mapping=None):
    """生成可直接交付给 SwiftUI / AI Coding Agent 的 DESIGN.md 设计系统与竞品破局规格书。"""
    app = app or {}
    bid = app.get("bundleId") or "com.example.app"
    app_name = app.get("name") or bid
    if app_tokens is None:
        try:
            app_tokens = design_guard.extract_app_design_tokens(bid)
        except Exception:
            app_tokens = {}

    colors = (app_tokens or {}).get("colors") or {}
    typo = (app_tokens or {}).get("typography") or {}
    bg = colors.get("background") or "#FFFFFF"
    surf = colors.get("surface") or "#F4F6FA"
    acc = colors.get("primaryAccent") or "#2563EB"
    txt = colors.get("textPrimary") or "#0F172A"
    is_dark = bool(colors.get("isDark"))
    dark_ratio = (app_tokens or {}).get("darkRatio")
    contrast = colors.get("contrastRatio") or 12.0
    palette = colors.get("paletteHex") or [bg, surf, acc, txt]

    h1_pt = max(22, min(38, int(round(float(typo.get("h1Ratio") or 0.05) * 600))))
    body_pt = max(13, min(18, int(round(float(typo.get("bodyRatio") or 0.026) * 580))))
    cta_pt = max(15, min(20, int(round(float(typo.get("ctaRatio") or 0.032) * 560))))
    align = typo.get("alignment") or "center"

    lines = [
        "# DESIGN.md — %s 视觉与交互拆解规格" % app_name,
        "",
        "- **Bundle ID**: `%s`" % bid,
        "- **明暗基调**: %s%s" % (
            "深色优先 (Dark)" if is_dark else "浅色优先 (Light)",
            ("（深色屏占比 %.0f%%）" % (float(dark_ratio) * 100.0)) if dark_ratio is not None else "",
        ),
        "- **采样帧数**: %d（来源：`%s`）" % (
            int((app_tokens or {}).get("sampledFrames") or 0),
            (app_tokens or {}).get("tokenSource") or "fallback",
        ),
        "- **WCAG 文字对比度**: `%.2f:1` · 主对齐方式：`%s`" % (float(contrast), align),
        "",
        "## 1. 色彩系统（Observed Competitor Tokens）",
        "",
        "| Token | Hex | 用途说明 |",
        "| --- | --- | --- |",
        "| `background` | `%s` | 主画布背景色 |" % bg,
        "| `surface` | `%s` | 卡片 / 面板容器色 |" % surf,
        "| `primaryAccent` | `%s` | 主 CTA 按钮 / 关键高亮色 |" % acc,
        "| `textPrimary` | `%s` | 主标题与正文色 |" % txt,
        "",
        "- **提取主色板**: %s" % " · ".join("`%s`" % hx for hx in palette[:8]),
        "- **Apple 4.3 差异化提醒**: 自研实现时建议将主色相旋转 `>= 60°` 或反转明暗基调，确保 Lab `ΔE >= 22`。",
        "",
        "## 2. SwiftUI Design Tokens 模板",
        "",
        "```swift",
        "import SwiftUI",
        "",
        "enum AppDesignTokens {",
        '    static let backgroundHex = "%s"' % bg,
        '    static let surfaceHex = "%s"' % surf,
        '    static let primaryAccentHex = "%s"' % acc,
        '    static let textPrimaryHex = "%s"' % txt,
        "    static let h1Size: CGFloat = %d" % h1_pt,
        "    static let bodySize: CGFloat = %d" % body_pt,
        "    static let ctaSize: CGFloat = %d" % cta_pt,
        "    static let screenPadding: CGFloat = 20",
        "    static let cardCornerRadius: CGFloat = 18",
        "    static let ctaCornerRadius: CGFloat = 14",
        "}",
        "```",
        "",
    ]

    if sess and sess.get("chapters"):
        lines += ["## 3. 会话章节结构与交互节奏", ""]
        for ch in sess["chapters"]:
            cnt = len(ch.get("frameIdxs") or [])
            lines.append("- **%s** (`%s`)：%d 帧" % (ch.get("title") or ch.get("type") or "章节", ch.get("type") or "other", cnt))
        lines.append("")

    tel = (sess or {}).get("telemetrySummary") or {}
    if tel.get("detectedSdks"):
        lines += ["## 4. 零解密观测到的商业化、归因与 AI 推理 SDK", ""]
        for sdk in tel["detectedSdks"]:
            chs_txt = "、".join(sdk.get("chapters") or []) or "-"
            lines.append("- **%s**（%s）：首次出现 `%.1fs`，关联章节：%s" % (
                sdk.get("sdk"), sdk.get("categoryLabel") or sdk.get("category"), float(sdk.get("firstT") or 0.0), chs_txt
            ))
        if tel.get("aiBackends"):
            ai_names = "、".join(x.get("sdk") or "" for x in tel["aiBackends"])
            lines.append("- **AI 推理栈**：%s" % ai_names)
        if tel.get("prePermissionTrackers"):
            early_names = "、".join("%s(%.1fs)" % (x.get("sdk"), float(x.get("firstT") or 0.0)) for x in tel["prePermissionTrackers"])
            lines.append("- **权限前触发归因警示**：%s（在权限弹窗前或冷启动首屏即发起外联）" % early_names)
        lines.append("")

    if pain_mapping and (pain_mapping.get("chapterHotspots") or pain_mapping.get("painClusters")):
        lines += ["## 5. 竞品 1–2 星差评痛点映射与破局机会", ""]
        lines.append("- 分析评论总数：%d · 1–%d 星差评：%d 条" % (
            pain_mapping.get("totalReviews") or 0,
            pain_mapping.get("maxRating") or 2,
            pain_mapping.get("lowStarCount") or 0,
        ))
        for hs in (pain_mapping.get("chapterHotspots") or []):
            pains_str = "、".join("%s(%d)" % (p["painLabel"], p["count"]) for p in hs.get("topPains") or [])
            lines.append("- **章节「%s」**（命中 %d 次痛点：%s）" % (hs["chapterTitle"], hs["painCount"], pains_str))
            for act in (hs.get("productActions") or [])[:2]:
                lines.append("  - 建议：%s" % act)
        lines.append("")

    if sess and (sess.get("frames") or sess.get("paywallAudit312")):
        from research import monetization as _mon
        pw_audit = sess.get("paywallAudit312") or _mon.audit_paywall_compliance_312(
            sess.get("frames") or [], sess.get("chapters")
        )
        if pw_audit and pw_audit.get("paywallFrameCount", 0) > 0:
            lines += ["## 6. App Store 3.1.2 付费墙合规与暗模式审计", ""]
            lines.append("- **风险评分**：`%d/100`（级别：`%s`，审计付费墙帧数：%d）" % (
                pw_audit.get("riskScore", 0), pw_audit.get("riskLevel", "low"), pw_audit.get("paywallFrameCount", 0)
            ))
            for fd in (pw_audit.get("findings") or []):
                lines.append("- **[%s · %s] %s**：%s" % (
                    fd.get("guideline"), fd.get("severity"), fd.get("title"), fd.get("detail")
                ))
            if not pw_audit.get("findings"):
                lines.append("- 全部 6 项 3.1.2 常见拒审暗模式检测均已通过。")
            lines.append("")

    if sess and sess.get("frames"):
        friction = sess.get("onboardingFriction") or analyze_onboarding_friction(
            sess.get("frames") or [], sess.get("chapters")
        )
        if friction and friction.get("totalFrames", 0) > 0:
            lines += ["## 7. 首启摩擦度与 Time-to-Value 评估", ""]
            lines.append("- **摩擦评分**：`%d/100`（级别：`%s`） · 价值前阻力墙：`%d` 道 · 问卷步数：`%d` · 未预热权限：`%d` 次" % (
                friction.get("frictionScore", 0),
                friction.get("frictionLevel", "low"),
                friction.get("wallCountBeforeValue", 0),
                friction.get("quizSteps", 0),
                friction.get("coldPermissionCount", 0),
            ))
            lines.append("- **路径指标**：到达首次核心价值 `第 %s 帧` · 到达首个付费墙 `第 %s 帧`" % (
                friction["tapsToFirstValue"] if friction.get("tapsToFirstValue") is not None else "未触达",
                friction["tapsToPaywall"] if friction.get("tapsToPaywall") is not None else "未出现",
            ))
            for fl in (friction.get("flags") or []):
                lines.append("- **[%s] %s**：%s" % (fl.get("severity"), fl.get("title"), fl.get("detail")))
            lines.append("")

        mermaid_src = sess.get("utgMermaid") or render_utg_mermaid(
            sess.get("frames") or [], sess.get("chapters")
        )
        lines += [
            "## 8. 交互路径 Mermaid UTG 流程图",
            "",
            "```mermaid",
            mermaid_src.rstrip(),
            "```",
            "",
        ]

    if sess and (sess.get("frames") or sess.get("accessibilityAudit")):
        a11y = sess.get("accessibilityAudit") or design_guard.audit_accessibility_hig(
            sess.get("frames") or [], design_tokens=app_tokens
        )
        if a11y and (a11y.get("inspectedControls", 0) > 0 or a11y.get("findings")):
            lines += ["## 9. Apple HIG 与 WCAG 无障碍审计", ""]
            lines.append("- **无障碍评分**：`%d/100`（状态：`%s` · 巡检控件：`%d` 个）" % (
                a11y.get("a11yScore", 100),
                a11y.get("status", "pass"),
                a11y.get("inspectedControls", 0),
            ))
            for fd in (a11y.get("findings") or []):
                lines.append("- **[%s · %s] %s**：%s" % (
                    fd.get("standard"), fd.get("severity"), fd.get("title"), fd.get("detail")
                ))
            if not a11y.get("findings"):
                lines.append("- 全部 5 项 Apple HIG / WCAG 2.1 AA 无障碍检查均已通过。")
            lines.append("")

    dtcg_obj = design_guard.export_dtcg_tokens(
        app_tokens=app_tokens,
        app_meta={"name": app_name, "bundleId": bid},
        apply_43_safe_shift=False,
    )
    lines += [
        "## 10. W3C Design Tokens (DTCG 2025.10 JSON)",
        "",
        "```json",
        json.dumps(dtcg_obj, ensure_ascii=False, indent=2),
        "```",
        "",
    ]

    return "\n".join(lines).strip() + "\n"
