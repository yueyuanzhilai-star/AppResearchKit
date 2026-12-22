"""本地资产打包导出器：ZIP 原图包与 Pillow 横向流程图长图 PNG（100% 本地离线，Python 3.9 兼容）。"""
import io
import math
import os
import re
import zipfile

from PIL import Image, ImageDraw, ImageFont

from . import capture, chapters, design_guard, html_report, insights, post_paywall, store

_CHAPTER_RGB = {
    "neutral": (107, 114, 128),
    "indigo": (79, 70, 229),
    "violet": (124, 58, 237),
    "cyan": (8, 145, 178),
    "amber": (217, 119, 6),
    "sky": (2, 132, 199),
    "slate": (71, 85, 105),
    "rose": (225, 29, 72),
    "orange": (234, 88, 12),
    "emerald": (5, 150, 105),
    "teal": (13, 148, 136),
    "blue": (37, 99, 235),
    "fuchsia": (192, 38, 211),
    "lime": (101, 163, 13),
    "red": (220, 38, 38),
    "zinc": (113, 113, 122),
}

_FONT_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/System/Library/Fonts/SFNS.ttf",
)
_FONT_CACHE = {}


def _load_font(size):
    sz = max(9, int(size))
    if sz in _FONT_CACHE:
        return _FONT_CACHE[sz]
    font = None
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, sz)
                break
            except Exception:
                font = None
    if font is None:
        font = ImageFont.load_default()
    _FONT_CACHE[sz] = font
    return font


def _text_width(draw, text, font):
    s = text or ""
    if not s:
        return 0.0
    try:
        return float(draw.textlength(s, font=font))
    except Exception:
        pass
    try:
        box = draw.textbbox((0, 0), s, font=font)
        return float(box[2] - box[0])
    except Exception:
        return float(len(s) * 8)


def _truncate_text(draw, text, font, max_width):
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return ""
    if _text_width(draw, clean, font) <= max_width:
        return clean
    lo, hi = 0, len(clean)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _text_width(draw, clean[:mid] + "…", font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (clean[:lo] + "…") if lo > 0 else "…"


def _load_analyzed_session(bid, sid, chapter_id=None):
    app = store.get_app(bid)
    if not app:
        raise RuntimeError("应用不存在")
    raw_s = store.get_session(bid, sid)
    if not raw_s:
        raise RuntimeError("流程不存在")
    sess = dict(raw_s, frames=[dict(f) for f in (raw_s.get("frames") or [])])
    capture.compute_stage_ranges(sess)
    chapters.analyze_session(sess)

    vis = [f for f in (sess.get("frames") or []) if not f.get("hidden")]
    target_ch = None
    if chapter_id:
        target_ch = next((c for c in (sess.get("chapters") or []) if c.get("id") == chapter_id), None)
        if not target_ch:
            raise RuntimeError("找不到指定章节")
        allowed = set(target_ch.get("frameIdxs") or [])
        vis = [f for f in vis if f.get("idx") in allowed]

    if not vis:
        raise RuntimeError("当前范围没有可导出的截图")
    return app, sess, target_ch, vis


def _frame_disk_path(bid, sid, rel):
    if not rel:
        return ""
    return os.path.join(store.sessions_dir(bid), sid, rel)


def build_session_zip(bid, sid, chapter_id=None):
    """打包单条流程（或指定章节）的所有原图 PNG 与 README.md 为内存 ZIP。"""
    app, sess, target_ch, vis = _load_analyzed_session(bid, sid, chapter_id=chapter_id)
    app_name = app.get("name") or bid
    sess_name = sess.get("name") or sid
    scope_title = ("%s · %s" % (sess_name, target_ch.get("title") or target_ch.get("id"))) if target_ch else sess_name
    sub_cn = {"free": "未订阅态", "trial": "已订阅·试用态", "paid": "已付费态"}
    sub_st = post_paywall._norm_sub_state(sess.get("subState"))

    readme_lines = [
        "# %s — %s" % (app_name, scope_title),
        "",
        "- **Bundle ID**: `%s`" % bid,
        "- **流程 ID**: `%s`" % sid,
        "- **订阅状态**: %s (`%s`)" % (sub_cn.get(sub_st, sub_st), sub_st),
        "- **页面数量**: %d 张" % len(vis),
    ]
    if sess.get("pairedSessionId"):
        readme_lines.append("- **配对源流程**: `%s`" % sess["pairedSessionId"])
    if sess.get("stopReason"):
        readme_lines.append("- **采集停止原因**: `%s`" % sess["stopReason"])
    if sess.get("webUrl"):
        readme_lines.append("- **Web2App URL**: %s" % sess["webUrl"])
    try:
        rd = post_paywall.evaluate_app_readiness(bid, app=app)
        readme_lines.append("- **调研完备度**: %s (%d/100)" % (rd.get("level") or "-", rd.get("score") or 0))
    except Exception:
        pass
    readme_lines.append("")

    fn = sess.get("funnel") or {}
    if not target_ch and fn.get("totalFrames"):
        readme_lines += [
            "## 漏斗与章节概览",
            "",
            "- **主付费墙形态**: %s" % (fn.get("paywallModelLabel") or "-"),
            "- **引导步数 / 问卷**: %d 步 / %d 题" % (fn.get("onboardingSteps") or 0, fn.get("quizSteps") or 0),
            "- **首墙出现**: %s" % (("第 %d 步 (%ss)" % (fn["firstPaywallStep"], fn.get("firstPaywallTime", 0))) if fn.get("firstPaywallStep") else "未触发"),
            "",
        ]
    if not target_ch and sub_st in ("trial", "paid"):
        try:
            pa = post_paywall.analyze_post_paywall_session(sess, app=app)
            sa = pa.get("settingsAudit") or {}
            readme_lines += [
                "## 付费后核心体验摘要",
                "",
                "- **购后欢迎页**: %s" % ("是" if pa.get("hasPostPurchaseWelcome") else "直入工作台"),
                "- **首值耗时 (TTFV)**: %s" % (("%ss" % pa["timeToFirstValueSec"]) if pa.get("timeToFirstValueSec") is not None else "-"),
                "- **导航 Tab**: %s" % ("、".join(pa.get("navigationTabs") or []) or "-"),
                "- **已订阅设置页收敛**: `%s`" % sa.get("cleanSubscribedSettings"),
                "- **二次点数加购触发**: %d 处" % len(pa.get("secondaryMonetization") or []),
                "",
            ]
        except Exception:
            pass
    readme_lines += ["## 截图清单", ""]

    buf = io.BytesIO()
    written = 0
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for seq, f in enumerate(vis, 1):
            src = _frame_disk_path(bid, sess["id"], f.get("file"))
            if not src or not os.path.isfile(src):
                continue
            ct = store.safe_id(f.get("chapterType") or "frame") or "frame"
            t_sec = int(round(float(f.get("t") or 0)))
            arc_name = "%02d_%s_t%ds_f%d.png" % (seq, ct, t_sec, f["idx"])
            zf.write(src, arc_name)
            written += 1

            tgs = "、".join(store.TAG_MAP.get(t, t) for t in (f.get("tags") or []))
            pats = "、".join(chapters.PATTERN_MAP[p]["name"] for p in (f.get("patterns") or []) if p in chapters.PATTERN_MAP)
            line = "- `%s` · **%s** (%ss)" % (arc_name, f.get("chapterTitle") or ct, f.get("t", 0))
            if f.get("placement"):
                line += " · Placement `%s`" % f["placement"]
            if tgs:
                line += " `[%s]`" % tgs
            if pats:
                line += " · 套路：%s" % pats
            if f.get("note"):
                line += " — %s" % f["note"]
            readme_lines.append(line)
            if f.get("pageUrl"):
                readme_lines.append("  - URL：%s" % f["pageUrl"])
            if f.get("ocrText"):
                snip = " / ".join(x.strip() for x in f["ocrText"].splitlines() if x.strip())[:180]
                if snip:
                    readme_lines.append("  - OCR：%s" % snip)

        if written == 0:
            raise RuntimeError("当前范围没有可导出的截图")
        zf.writestr("README.md", ("\n".join(readme_lines) + "\n").encode("utf-8"))

    suffix = "_%s" % store.safe_id(chapter_id) if chapter_id else ""
    fname = "%s_%s%s.zip" % (store.safe_id(bid), store.safe_id(sid), suffix)
    return buf.getvalue(), fname


def build_collection_zip(cid):
    """打包指定灵感板收藏的所有原图（含整章展开）与 README.md 为内存 ZIP。"""
    col = store.get_collection(cid)
    if not col:
        raise RuntimeError("找不到指定灵感板")

    items = col.get("items") or []
    sess_cache = {}
    entries = []
    seen = set()

    for it in items:
        bid = it.get("bundleId") or ""
        sid = it.get("sessionId") or ""
        if not bid or not sid:
            continue
        key = (bid, sid)
        if key not in sess_cache:
            raw_s = store.get_session(bid, sid)
            if raw_s:
                sc = dict(raw_s, frames=[dict(x) for x in (raw_s.get("frames") or [])])
                capture.compute_stage_ranges(sc)
                chapters.analyze_session(sc)
                sess_cache[key] = sc
            else:
                sess_cache[key] = None
        sess = sess_cache[key]
        if not sess:
            continue

        vis_by_idx = {f["idx"]: f for f in (sess.get("frames") or []) if not f.get("hidden")}
        if it.get("kind") == "chapter":
            ch = next((c for c in (sess.get("chapters") or []) if c.get("id") == it.get("chapterId")), None)
            target_idxs = (ch.get("frameIdxs") or []) if ch else []
        else:
            target_idxs = [int(it.get("frameIdx") or 0)]

        for fidx in target_idxs:
            fr = vis_by_idx.get(fidx)
            if not fr:
                continue
            uk = (bid, sid, fidx)
            if uk in seen:
                continue
            src = _frame_disk_path(bid, sid, fr.get("file"))
            if not src or not os.path.isfile(src):
                continue
            seen.add(uk)
            entries.append((bid, sid, fr, src))

    if not entries:
        raise RuntimeError("当前灵感板中没有可导出的有效截图")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for seq, (bid, sid, fr, src) in enumerate(entries, 1):
            ct = store.safe_id(fr.get("chapterType") or "frame") or "frame"
            arc = "%02d_%s_%s_%s_f%d.png" % (seq, store.safe_id(bid), store.safe_id(sid), ct, fr["idx"])
            zf.write(src, arc)
        md = store.export_collection_markdown(cid) or ("# %s\n" % (col.get("name") or cid))
        zf.writestr("README.md", md.encode("utf-8"))

    fname = "%s.zip" % (store.safe_id(cid) or "collection")
    return buf.getvalue(), fname


def _draw_rounded_rect(draw, xy, radius, fill=None, outline=None, width=1):
    if hasattr(draw, "rounded_rectangle"):
        draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)
    else:
        draw.rectangle(xy, fill=fill, outline=outline, width=width)


def render_session_flowboard_png(bid, sid, chapter_id=None):
    """将流程或单章渲染为带章节色条、步序与套路标注的横向流程图 PNG。"""
    app, sess, target_ch, all_vis = _load_analyzed_session(bid, sid, chapter_id=chapter_id)
    max_frames = 48
    vis = all_vis[:max_frames]
    truncated = max(0, len(all_vis) - len(vis))

    loaded_cards = []
    for seq, f in enumerate(vis, 1):
        src = _frame_disk_path(bid, sess["id"], f.get("file"))
        if not src or not os.path.isfile(src):
            continue
        try:
            with Image.open(src) as raw_im:
                im = raw_im.convert("RGB")
                loaded_cards.append((seq, f, im))
        except Exception:
            continue

    if not loaded_cards:
        raise RuntimeError("没有可绘制的截图文件")

    cols = min(6, len(loaded_cards))
    rows_cnt = int(math.ceil(len(loaded_cards) / float(cols)))
    card_w = 280
    img_w = 256
    max_img_h = 520
    pad_x = 12
    top_meta_h = 44
    bot_meta_h = 66
    gap = 16
    margin = 24
    header_h = 112
    footer_h = 34 if truncated > 0 else 12

    # 预缩放全部图片并按行对齐卡片高度
    scaled_rows = []
    for r in range(rows_cnt):
        chunk = loaded_cards[r * cols:(r + 1) * cols]
        row_items = []
        row_img_h = 0
        for seq, f, im in chunk:
            w0, h0 = im.size
            scale = img_w / float(max(1, w0))
            nh = int(round(h0 * scale))
            if nh > max_img_h:
                scale = max_img_h / float(max(1, h0))
                nw = max(1, int(round(w0 * scale)))
                nh = max_img_h
            else:
                nw = img_w
            resized = im.resize((nw, nh), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
            row_img_h = max(row_img_h, nh)
            row_items.append((seq, f, resized))
        scaled_rows.append((row_img_h, row_items))

    canvas_w = margin * 2 + cols * card_w + (cols - 1) * gap
    canvas_h = margin * 2 + header_h + sum(rh + top_meta_h + bot_meta_h for rh, _ in scaled_rows) + max(0, rows_cnt - 1) * gap + footer_h

    canvas = Image.new("RGB", (canvas_w, canvas_h), (244, 246, 250))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(22)
    f_sub = _load_font(13)
    f_card_head = _load_font(12)
    f_pill = _load_font(11)

    app_name = app.get("name") or bid
    sess_name = sess.get("name") or sid
    scope_name = (target_ch.get("title") or target_ch.get("id")) if target_ch else sess_name
    fn = sess.get("funnel") or {}

    sub_st = post_paywall._norm_sub_state(sess.get("subState"))
    sub_lbl = {"free": "未订阅态", "trial": "试用态", "paid": "已付费态"}.get(sub_st, "未订阅态")
    title_txt = _truncate_text(draw, "%s · %s" % (app_name, scope_name), f_title, canvas_w - margin * 2)
    draw.text((margin, margin), title_txt, font=f_title, fill=(17, 19, 34))

    sub_parts = [sub_lbl, "共 %d 页" % len(all_vis)]
    if sess.get("pairedSessionId"):
        sub_parts.append("配对 %s" % sess["pairedSessionId"])
    if target_ch:
        sub_parts.append("%ss–%ss (%ss)" % (target_ch.get("tStart", 0), target_ch.get("tEnd", 0), target_ch.get("duration", 0)))
        if target_ch.get("patterns"):
            sub_parts.append("命中 %d 套路" % len(target_ch["patterns"]))
    else:
        if fn.get("onboardingSteps"):
            sub_parts.append("引导 %d 步" % fn["onboardingSteps"])
        if fn.get("quizSteps"):
            sub_parts.append("问卷 %d 题" % fn["quizSteps"])
        if fn.get("firstPaywallStep"):
            pw_lbl = fn.get("paywallModelLabel") or fn.get("paywallModel") or "-"
            sub_parts.append("首墙 #%d (%s)" % (fn["firstPaywallStep"], pw_lbl))
        if fn.get("patterns"):
            sub_parts.append("命中 %d 套路" % len(fn["patterns"]))
    sub_txt = _truncate_text(draw, " · ".join(sub_parts), f_sub, canvas_w - margin * 2)
    draw.text((margin, margin + 34), sub_txt, font=f_sub, fill=(93, 99, 123))

    # 绘制顶部彩色章节比例条
    bar_chs = [target_ch] if target_ch else (sess.get("chapters") or [])
    bar_y = margin + 66
    bar_w = canvas_w - margin * 2
    bar_h = 12
    _draw_rounded_rect(draw, (margin, bar_y, margin + bar_w, bar_y + bar_h), radius=6, fill=(226, 230, 240))
    if bar_chs:
        total_w = sum(max(1.0, float(c.get("duration") or c.get("count") or 1.0)) for c in bar_chs)
        cx = float(margin)
        seg_gap = 2.0
        usable = max(10.0, bar_w - seg_gap * max(0, len(bar_chs) - 1))
        for idx_c, ch in enumerate(bar_chs):
            w_val = max(1.0, float(ch.get("duration") or ch.get("count") or 1.0))
            sw = usable * (w_val / total_w)
            x1 = int(round(cx))
            x2 = int(round(cx + sw)) if idx_c < len(bar_chs) - 1 else (margin + bar_w)
            c_meta = chapters.CHAPTER_TYPE_MAP.get(ch.get("type") or "") or {}
            rgb = _CHAPTER_RGB.get(c_meta.get("color") or "neutral", (107, 114, 128))
            if x2 > x1:
                _draw_rounded_rect(draw, (x1, bar_y, x2, bar_y + bar_h), radius=4, fill=rgb)
            cx += sw + seg_gap

    cur_y = margin + header_h
    for row_img_h, row_items in scaled_rows:
        card_h = top_meta_h + row_img_h + bot_meta_h
        for col_i, (seq, f, resized) in enumerate(row_items):
            cx = margin + col_i * (card_w + gap)
            cy = cur_y
            _draw_rounded_rect(draw, (cx, cy, cx + card_w, cy + card_h), radius=14, fill=(252, 252, 253), outline=(218, 223, 234), width=1)

            c_meta = chapters.CHAPTER_TYPE_MAP.get(f.get("chapterType") or "") or {}
            rgb = _CHAPTER_RGB.get(c_meta.get("color") or "neutral", (107, 114, 128))
            draw.rectangle((cx + 10, cy + 1, cx + card_w - 10, cy + 6), fill=rgb)

            step_lbl = "#%d · %ss" % (seq, f.get("t", 0))
            ch_lbl = f.get("chapterTitle") or c_meta.get("name") or ""
            draw.text((cx + pad_x, cy + 15), step_lbl, font=f_card_head, fill=(17, 19, 34))
            step_w = _text_width(draw, step_lbl, f_card_head) + 8
            ch_fit = _truncate_text(draw, ch_lbl, f_pill, max(40, card_w - pad_x * 2 - step_w))
            if ch_fit:
                ch_w = _text_width(draw, ch_fit, f_pill)
                draw.text((cx + card_w - pad_x - ch_w, cy + 16), ch_fit, font=f_pill, fill=rgb)

            ix = cx + (card_w - resized.width) // 2
            iy = cy + top_meta_h
            canvas.paste(resized, (ix, iy))
            draw.rectangle((ix, iy, ix + resized.width - 1, iy + resized.height - 1), outline=(228, 232, 240), width=1)

            # 底部套路/标签与一行文案
            py = cy + top_meta_h + row_img_h + 10
            px = cx + pad_x
            badges = []
            for pid in (f.get("patterns") or [])[:2]:
                pm = chapters.PATTERN_MAP.get(pid)
                if pm:
                    badges.append((pm["name"], (236, 234, 254), (76, 61, 232)))
            if not badges:
                for tid in (f.get("tags") or [])[:2]:
                    badges.append((store.TAG_MAP.get(tid, tid), (238, 241, 248), (52, 57, 79)))

            for b_txt, b_bg, b_fg in badges:
                bt = _truncate_text(draw, b_txt, f_pill, 116)
                bw = int(_text_width(draw, bt, f_pill)) + 14
                if px + bw > cx + card_w - pad_x:
                    break
                _draw_rounded_rect(draw, (px, py, px + bw, py + 20), radius=6, fill=b_bg)
                draw.text((px + 7, py + 3), bt, font=f_pill, fill=b_fg)
                px += bw + 6

            desc = (f.get("note") or "").strip() or (f.get("ocrText") or "")
            desc_fit = _truncate_text(draw, desc, f_pill, card_w - pad_x * 2)
            if desc_fit:
                draw.text((cx + pad_x, py + 28), desc_fit, font=f_pill, fill=(93, 99, 123))

        cur_y += card_h + gap

    if truncated > 0:
        foot_txt = "仅绘制前 %d 页（完整流程共 %d 页，可点击「导出 ZIP」获取全部原图）" % (len(vis), len(all_vis))
        draw.text((margin, canvas_h - margin - 18), foot_txt, font=f_sub, fill=(93, 99, 123))

    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    suffix = "_%s" % store.safe_id(chapter_id) if chapter_id else ""
    fname = "%s_%s%s_flowboard.png" % (store.safe_id(bid), store.safe_id(sid), suffix)
    return out.getvalue(), fname


def render_session_html_report(bid, sid, chapter_id=None, max_height=900, quality=84):
    """导出 100% 离线单文件交互式 HTML 拆解报告（Dump 压实 + 内容哈希 WebP 去重 + 点击热区 + SOSA 2026 + 差评映射）。"""
    app, sess, target_ch, vis = _load_analyzed_session(bid, sid, chapter_id=chapter_id)
    enriched_sess = dict(sess)
    try:
        rev_data = store.get_reviews(bid)
        if rev_data:
            enriched_sess["reviewInsights"] = insights.map_reviews_to_chapters(rev_data, sess)
    except Exception:
        pass
    try:
        tk = design_guard.extract_app_design_tokens(bid)
        if tk and tk.get("colors"):
            enriched_sess["designTokensSummary"] = {
                "background": tk["colors"].get("background"),
                "surface": tk["colors"].get("surface"),
                "primaryAccent": tk["colors"].get("primaryAccent"),
                "textPrimary": tk["colors"].get("textPrimary"),
                "isDark": tk["colors"].get("isDark"),
                "contrastRatio": tk["colors"].get("contrastRatio"),
            }
    except Exception:
        pass
    html_bytes, _stats = html_report.build_session_html_report(
        app=app,
        sess=enriched_sess,
        frames=vis,
        image_path_resolver=lambda f: _frame_disk_path(bid, sid, f.get("file")),
        chapter_title=(target_ch.get("title") if target_ch else ""),
        max_height=max_height,
        quality=quality,
    )
    suffix = "_%s" % store.safe_id(chapter_id) if chapter_id else ""
    fname = "%s_%s%s_report.html" % (store.safe_id(bid), store.safe_id(sid), suffix)
    return html_bytes, fname


def render_session_design_md(bid, sid):
    """生成面向 SwiftUI / AI Coding Agent 的会话级 DESIGN.md 规格文档。"""
    app, sess, _target_ch, _vis = _load_analyzed_session(bid, sid)
    pain_map = None
    try:
        rev_data = store.get_reviews(bid)
        if rev_data:
            pain_map = insights.map_reviews_to_chapters(rev_data, sess)
    except Exception:
        pain_map = None
    md = insights.render_design_md(app, sess=sess, pain_mapping=pain_map)
    fname = "%s_%s_DESIGN.md" % (store.safe_id(bid), store.safe_id(sid))
    return md, fname
