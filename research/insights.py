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
            lines += ["## 5. App Store 3.1.2 付费墙合规与暗模式审计", ""]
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

    return "\n".join(lines).strip() + "\n"
