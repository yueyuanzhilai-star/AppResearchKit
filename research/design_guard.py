"""Design Tokens 离线抽取与 Apple Guideline 4.3 视觉防撞脸门禁（Python 3.9 兼容）。

完全离线零第三方付费 API，基于 Pillow 色彩量化、CIELAB 色差 ΔE、ocrBoxes 空间版式热图
与 similarity.py 感知哈希，提供：
1. extract_frame_design_tokens / extract_app_design_tokens：抽取竞品画面色板、对比度与排版 Token；
2. synthesize_blueprint_design_tokens：为立项蓝图生成原创避让竞品色相的 SwiftUI Design Tokens；
3. audit_43_visual_similarity：对单帧截图或立项蓝图执行 4.3 视觉查重门禁（PASS / WARN / BLOCK）。
"""
import colorsys
import copy
import math
import os
import re
import tempfile
import threading

from PIL import Image, ImageStat

from . import capture, chapters, monetization, similarity, store

_DEFAULT_REPOS_ROOT = os.environ.get("APPR_REPOS_ROOT", os.path.expanduser("~/repos"))
_TOKEN_CACHE = {}
_TOKEN_LOCK = threading.RLock()


def _rgb_to_hex(rgb):
    r, g, b = [max(0, min(255, int(round(c)))) for c in rgb[:3]]
    return "#%02X%02X%02X" % (r, g, b)


def _hex_to_rgb(hex_str):
    s = (hex_str or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (245, 247, 250)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return (245, 247, 250)


def _rgb_to_lab(rgb):
    """将 sRGB (0..255) 转换到 CIELAB 色彩空间 (D65)。"""
    vals = []
    for c in rgb[:3]:
        v = max(0.0, min(1.0, float(c) / 255.0))
        v = ((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92
        vals.append(v)
    r, g, b = vals
    x = (r * 0.4124564 + g * 0.3575761 + b * 0.1804375) / 0.95047
    y = (r * 0.2126729 + g * 0.7151522 + b * 0.0721750) / 1.00000
    z = (r * 0.0193339 + g * 0.1191920 + b * 0.9503041) / 1.08883

    def _f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t + 16.0 / 116.0)

    fx, fy, fz = _f(x), _f(y), _f(z)
    l_val = 116.0 * fy - 16.0
    a_val = 500.0 * (fx - fy)
    b_val = 200.0 * (fy - fz)
    return (l_val, a_val, b_val)


def delta_e_lab(rgb_or_hex_a, rgb_or_hex_b):
    """计算两颜色在 CIELAB 空间的感知色差 ΔE。"""
    ra = _hex_to_rgb(rgb_or_hex_a) if isinstance(rgb_or_hex_a, str) else rgb_or_hex_a
    rb = _hex_to_rgb(rgb_or_hex_b) if isinstance(rgb_or_hex_b, str) else rgb_or_hex_b
    la, aa, ba = _rgb_to_lab(ra)
    lb, ab, bb = _rgb_to_lab(rb)
    return round(math.sqrt((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2), 2)


def _rel_luminance(rgb):
    vals = []
    for c in rgb[:3]:
        v = max(0.0, min(1.0, float(c) / 255.0))
        vals.append(((v + 0.055) / 1.055) ** 2.4 if v > 0.03928 else v / 12.92)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def wcag_contrast_ratio(rgb_a, rgb_b):
    ra = _hex_to_rgb(rgb_a) if isinstance(rgb_a, str) else rgb_a
    rb = _hex_to_rgb(rgb_b) if isinstance(rgb_b, str) else rgb_b
    la = _rel_luminance(ra)
    lb = _rel_luminance(rb)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _quantize_colors(pil_img, num_colors=8):
    """基于 Pillow MEDIANCUT 提取主调色板，返回按像素占比降序的 [(rgb, ratio), ...]。"""
    sm = pil_img.convert("RGB")
    sm.thumbnail((160, 320))
    method = Image.Quantize.MEDIANCUT if hasattr(Image, "Quantize") else Image.MEDIANCUT
    q = sm.quantize(colors=num_colors, method=method)
    pal = q.getpalette() or []
    counts = q.getcolors(maxcolors=256) or []
    total = float(sum(cnt for cnt, _ in counts)) or 1.0
    out = []
    for cnt, cidx in sorted(counts, reverse=True):
        base = cidx * 3
        if base + 2 < len(pal):
            rgb = (int(pal[base]), int(pal[base + 1]), int(pal[base + 2]))
            out.append((rgb, cnt / total))
    return out


def _hsv_sat_hue(rgb):
    r, g, b = [c / 255.0 for c in rgb[:3]]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return round(h * 360.0, 1), round(s, 3), round(v, 3)


def _layout_heatmap_from_boxes(boxes, cols=4, rows=6):
    """将 ocrBoxes 归一化为 4×6 空间分布向量用于版式拓扑比对。"""
    vec = [0.0] * (cols * rows)
    if not boxes:
        return vec
    for b in boxes:
        try:
            x = max(0.0, min(0.999, float(b.get("x") or 0.0)))
            y = max(0.0, min(0.999, float(b.get("y") or 0.0)))
            w = max(0.02, min(1.0, float(b.get("w") or 0.1)))
            h = max(0.01, min(1.0, float(b.get("h") or 0.03)))
        except (TypeError, ValueError):
            continue
        cx = min(cols - 1, int(x * cols))
        cy = min(rows - 1, int(y * rows))
        vec[cy * cols + cx] += max(0.1, w * h * 20.0)
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-9:
        vec = [round(v / norm, 4) for v in vec]
    return vec


def _cosine_sim(va, vb):
    if not va or not vb or len(va) != len(vb):
        return 0.0
    dot = sum(a * b for a, b in zip(va, vb))
    na = math.sqrt(sum(a * a for a in va))
    nb = math.sqrt(sum(b * b for b in vb))
    if na <= 1e-9 or nb <= 1e-9:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def extract_frame_design_tokens(img_path, ocr_boxes=None):
    """从单张截图离线提取色彩、对比度与 ocrBoxes 排版 Design Tokens。"""
    if not img_path or not os.path.isfile(img_path):
        raise RuntimeError("截图文件不存在: %s" % img_path)
    try:
        mtime = os.path.getmtime(img_path)
    except OSError:
        mtime = 0.0

    boxes_sig = tuple(
        (round(float(b.get("x") or 0), 3), round(float(b.get("y") or 0), 3), str(b.get("t") if b.get("t") is not None else (b.get("text") or ""))[:16])
        for b in (ocr_boxes or [])[:24] if isinstance(b, dict)
    )
    cache_key = (img_path, mtime, len(ocr_boxes or []), boxes_sig)
    with _TOKEN_LOCK:
        cached = _TOKEN_CACHE.get(cache_key)
        if cached:
            return copy.deepcopy(cached)

    with Image.open(img_path) as im:
        rgb_img = im.convert("RGB")
        w, h = max(1, rgb_img.size[0]), max(1, rgb_img.size[1])
        if rgb_img.size != (w, h):
            rgb_img = rgb_img.resize((w, h))
        luma = round(float(ImageStat.Stat(rgb_img.convert("L")).mean[0]), 1)
        is_dark = luma < 115.0

        # 四边边缘采样推断主背景色（兼容 1x1 极小图不越界）
        margin_px = max(1, min(w, int(min(w, h) * 0.06)))
        ey0 = min(h - 1, int(h * 0.08))
        ey1 = max(ey0 + 1, int(h * 0.85))
        edge_crops = [
            rgb_img.crop((0, ey0, min(w, margin_px), ey1)),
            rgb_img.crop((max(0, w - margin_px), ey0, w, ey1)),
        ]
        edge_canvas = Image.new("RGB", (max(2, margin_px * 2), max(2, ey1 - ey0)))
        edge_canvas.paste(edge_crops[0], (0, 0))
        edge_canvas.paste(edge_crops[1], (max(1, margin_px), 0))
        edge_pal = _quantize_colors(edge_canvas, 4)
        bg_rgb = edge_pal[0][0] if edge_pal else ((18, 22, 34) if is_dark else (248, 250, 252))

        # 中区表面色
        mx0, mx1 = min(w - 1, int(w * 0.10)), max(min(w - 1, int(w * 0.10)) + 1, int(w * 0.90))
        my0, my1 = min(h - 1, int(h * 0.25)), max(min(h - 1, int(h * 0.25)) + 1, int(h * 0.72))
        mid_crop = rgb_img.crop((mx0, my0, min(w, mx1), min(h, my1)))
        mid_pal = _quantize_colors(mid_crop, 5)
        surface_rgb = mid_pal[0][0] if mid_pal else bg_rgb
        for cand_rgb, _ in mid_pal:
            if delta_e_lab(cand_rgb, bg_rgb) >= 6.0:
                surface_rgb = cand_rgb
                break

        # 底部 CTA 主按钮高亮色（y in 0.68..0.94）
        cx0, cx1 = min(w - 1, int(w * 0.08)), max(min(w - 1, int(w * 0.08)) + 1, int(w * 0.92))
        cy0, cy1 = min(h - 1, int(h * 0.68)), max(min(h - 1, int(h * 0.68)) + 1, int(h * 0.94))
        cta_crop = rgb_img.crop((cx0, cy0, min(w, cx1), min(h, cy1)))
        cta_pal = _quantize_colors(cta_crop, 6)
        full_pal = _quantize_colors(rgb_img, 8)

        accent_rgb = None
        best_acc_score = -1.0
        for cand_rgb, ratio in cta_pal + full_pal:
            _, sat, val = _hsv_sat_hue(cand_rgb)
            de_bg = delta_e_lab(cand_rgb, bg_rgb)
            if de_bg < 14.0:
                continue
            sc = sat * 2.4 + (de_bg / 100.0) + min(0.25, ratio)
            if sat >= 0.22 and val >= 0.20 and sc > best_acc_score:
                best_acc_score = sc
                accent_rgb = cand_rgb
        if accent_rgb is None:
            accent_rgb = (56, 189, 248) if is_dark else (37, 99, 235)

        text_rgb = (248, 250, 252) if is_dark else (15, 23, 42)
        if full_pal:
            # 找最远离背景亮度且占一定比例的文字色候选
            far_cands = sorted(
                full_pal,
                key=lambda item: (delta_e_lab(item[0], bg_rgb), item[1]),
                reverse=True,
            )
            if far_cands and delta_e_lab(far_cands[0][0], bg_rgb) >= 35.0:
                text_rgb = far_cands[0][0]

        hue_deg, _, _ = _hsv_sat_hue(accent_rgb)
        palette_hex = []
        for cand_rgb, _ in full_pal[:6]:
            hx = _rgb_to_hex(cand_rgb)
            if hx not in palette_hex:
                palette_hex.append(hx)

    # 排版统计
    boxes = [b for b in (ocr_boxes or []) if isinstance(b, dict)]
    heights = sorted([float(b.get("h") or 0.0) for b in boxes if float(b.get("h") or 0.0) > 0.005])
    if heights:
        h1_ratio = round(heights[-1], 4)
        body_ratio = round(heights[len(heights) // 2], 4)
        cta_boxes = [b for b in boxes if 0.68 <= float(b.get("y") or 0.0) <= 0.95]
        cta_ratio = round(max((float(b.get("h") or 0.0) for b in cta_boxes), default=body_ratio), 4)
        cta_y = round(sum(float(b.get("y") or 0.8) for b in cta_boxes) / float(len(cta_boxes)), 3) if cta_boxes else 0.84
        xs = [float(b.get("x") or 0.5) for b in boxes]
        avg_x = sum(xs) / float(len(xs))
        alignment = "center" if 0.42 <= avg_x <= 0.58 else ("left" if avg_x < 0.42 else "right")
        text_density = round(sum(float(b.get("w") or 0.0) * float(b.get("h") or 0.0) for b in boxes), 4)
        top_safe = round(min((float(b.get("y") or 0.1) for b in boxes), default=0.05), 3)
    else:
        h1_ratio, body_ratio, cta_ratio = 0.052, 0.028, 0.036
        cta_y, alignment, text_density, top_safe = 0.84, "center", 0.0, 0.06

    result = {
        "colors": {
            "background": _rgb_to_hex(bg_rgb),
            "surface": _rgb_to_hex(surface_rgb),
            "primaryAccent": _rgb_to_hex(accent_rgb),
            "textPrimary": _rgb_to_hex(text_rgb),
            "isDark": is_dark,
            "luma": luma,
            "contrastRatio": wcag_contrast_ratio(text_rgb, bg_rgb),
            "primaryHueDeg": hue_deg,
            "paletteHex": palette_hex,
        },
        "typography": {
            "h1Ratio": h1_ratio,
            "bodyRatio": body_ratio,
            "ctaRatio": cta_ratio,
            "textDensity": text_density,
            "alignment": alignment,
        },
        "layout": {
            "topSafeRatio": top_safe,
            "ctaCenterY": cta_y,
            "boxCount": len(boxes),
            "heatmap4x6": _layout_heatmap_from_boxes(boxes),
        },
    }
    with _TOKEN_LOCK:
        if len(_TOKEN_CACHE) >= 256:
            try:
                _TOKEN_CACHE.pop(next(iter(_TOKEN_CACHE)))
            except StopIteration:
                pass
        _TOKEN_CACHE[cache_key] = result
        return copy.deepcopy(result)


def _local_store_screenshots(bid, limit=6):
    """返回本地已缓存商店宣传图路径列表（纯离线读盘，按文件名排序）。"""
    ss_dir = os.path.join(store.app_dir(bid), "store_screenshots")
    if not os.path.isdir(ss_dir):
        return []
    exts = (".jpg", ".jpeg", ".png", ".webp")
    files = [
        os.path.join(ss_dir, fn)
        for fn in sorted(os.listdir(ss_dir))
        if fn.lower().endswith(exts) and os.path.isfile(os.path.join(ss_dir, fn))
    ]
    return files[:limit]


def extract_app_design_tokens(bid):
    """对应用最多 8 张代表性关键帧（或本地商店宣传图兜底）聚合 Design Tokens。"""
    app = store.get_app(bid)
    if not app:
        raise RuntimeError("未找到应用: %s" % bid)

    priority = {"paywall": 0, "exit_offer": 1, "value_prop": 2, "quiz": 3, "home": 4}
    candidates = []
    for raw_s in store.list_sessions(bid):
        s = dict(raw_s, frames=[dict(f) for f in (raw_s.get("frames") or [])])
        chapters.analyze_session(s)
        sid = s["id"]
        for f in (s.get("frames") or []):
            if f.get("hidden"):
                continue
            fp = os.path.join(store.sessions_dir(bid), sid, f.get("file") or "")
            if not os.path.isfile(fp):
                continue
            ct = f.get("chapterType") or ""
            candidates.append((priority.get(ct, 9), f.get("idx") or 0, sid, f, fp))

    candidates.sort(key=lambda x: (x[0], x[1]))
    sampled = candidates[:8]

    frame_tokens = []
    token_source = "sessions"
    if sampled:
        for _, _, sid, f, fp in sampled:
            tk = extract_frame_design_tokens(fp, ocr_boxes=f.get("ocrBoxes") or [])
            frame_tokens.append({
                "sessionId": sid,
                "frameIdx": f["idx"],
                "chapterType": f.get("chapterType") or "",
                "tokens": tk,
            })
    else:
        local_shots = _local_store_screenshots(bid, limit=6)
        if local_shots:
            token_source = "store_screenshots"
            for idx_s, fp in enumerate(local_shots, 1):
                try:
                    tk = extract_frame_design_tokens(fp, ocr_boxes=[])
                except Exception:
                    continue
                frame_tokens.append({
                    "sessionId": "store_screenshots",
                    "frameIdx": idx_s,
                    "chapterType": "store_screenshot",
                    "tokens": tk,
                })

    if not frame_tokens:
        return {
            "bundleId": bid,
            "appName": app.get("name") or bid,
            "sampledFrames": 0,
            "tokenSource": "fallback",
            "colors": {
                "background": "#FFFFFF",
                "surface": "#F4F6FA",
                "primaryAccent": "#2563EB",
                "textPrimary": "#0F172A",
                "isDark": False,
                "luma": 240.0,
                "contrastRatio": 16.0,
                "primaryHueDeg": 221.0,
                "paletteHex": ["#FFFFFF", "#2563EB", "#0F172A"],
            },
            "typography": {"h1Ratio": 0.05, "bodyRatio": 0.025, "ctaRatio": 0.035, "alignment": "center"},
        }

    # 汇总中位/代表色（优先选第一张付费墙或首帧的色板为主，统计暗色占比）
    dark_cnt = sum(1 for item in frame_tokens if item["tokens"]["colors"]["isDark"])
    rep = frame_tokens[0]["tokens"]
    hues = [float(item["tokens"]["colors"].get("primaryHueDeg") or 0.0) for item in frame_tokens]
    pal_all = []
    for item in frame_tokens:
        for hx in (item["tokens"]["colors"].get("paletteHex") or []):
            if hx not in pal_all:
                pal_all.append(hx)

    return {
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "sampledFrames": len(frame_tokens),
        "tokenSource": token_source,
        "darkRatio": round(dark_cnt / float(len(frame_tokens)), 2),
        "colors": dict(rep["colors"], paletteHex=pal_all[:8]),
        "typography": rep["typography"],
        "hueSamples": hues,
        "frames": [
            {
                "sessionId": it["sessionId"],
                "frameIdx": it["frameIdx"],
                "chapterType": it["chapterType"],
                "background": it["tokens"]["colors"]["background"],
                "primaryAccent": it["tokens"]["colors"]["primaryAccent"],
                "isDark": it["tokens"]["colors"]["isDark"],
            }
            for it in frame_tokens
        ],
    }


def _circular_hue_dist(h1, h2):
    d = abs(float(h1) - float(h2)) % 360.0
    return min(d, 360.0 - d)


def synthesize_blueprint_design_tokens(bp, comp_apps=None):
    """为立项蓝图生成或规范化原创 SwiftUI Design Tokens，自动规避关联竞品色相。"""
    bp = bp or {}
    slug = (bp.get("slug") or "new-iap-app").strip()
    custom = bp.get("designTokens") if isinstance(bp.get("designTokens"), dict) else {}
    custom_colors = custom.get("colors") if isinstance(custom.get("colors"), dict) else {}

    comp_summaries = []
    comp_hues = []
    comp_dark_votes = 0
    for app in (comp_apps or []):
        bid = app.get("bundleId")
        if not bid:
            continue
        tk = extract_app_design_tokens(bid)
        if tk.get("sampledFrames", 0) > 0:
            comp_summaries.append({
                "bundleId": bid,
                "appName": app.get("name") or bid,
                "background": tk["colors"]["background"],
                "primaryAccent": tk["colors"]["primaryAccent"],
                "isDark": tk["colors"]["isDark"],
                "primaryHueDeg": tk["colors"]["primaryHueDeg"],
            })
            comp_hues.append(float(tk["colors"]["primaryHueDeg"] or 0.0))
            if tk["colors"]["isDark"]:
                comp_dark_votes += 1

    # 若未显式指定色板，选择与竞品主色相角度距离最大的原创深色/浅色方案
    if custom_colors.get("background") and custom_colors.get("primaryAccent"):
        is_dark = bool(custom.get("isDark", _rel_luminance(_hex_to_rgb(custom_colors["background"])) < 0.25))
        colors = {
            "background": custom_colors["background"],
            "surface": custom_colors.get("surface") or ("#151E2E" if is_dark else "#F1F5F9"),
            "primaryAccent": custom_colors["primaryAccent"],
            "secondaryAccent": custom_colors.get("secondaryAccent") or ("#38BDF8" if is_dark else "#0EA5E9"),
            "textPrimary": custom_colors.get("textPrimary") or ("#F8FAFC" if is_dark else "#0F172A"),
            "textSecondary": custom_colors.get("textSecondary") or ("#94A3B8" if is_dark else "#475569"),
        }
    else:
        mostly_dark = comp_dark_votes > (len(comp_summaries) / 2.0) if comp_summaries else False
        is_dark = bool(custom.get("isDark", not mostly_dark))
        # 搜索最远离竞品色相的安全色相（步进 15°）
        best_hue = 38.0
        best_min_dist = -1.0
        for cand_h in range(15, 360, 15):
            md = min((_circular_hue_dist(cand_h, ch) for ch in comp_hues), default=120.0)
            if md > best_min_dist:
                best_min_dist = md
                best_hue = float(cand_h)
        r_acc, g_acc, b_acc = [int(round(c * 255.0)) for c in colorsys.hsv_to_rgb(best_hue / 360.0, 0.82, 0.96)]
        sec_hue = (best_hue + 150.0) % 360.0
        r_sec, g_sec, b_sec = [int(round(c * 255.0)) for c in colorsys.hsv_to_rgb(sec_hue / 360.0, 0.68, 0.92)]
        colors = {
            "background": "#0B101B" if is_dark else "#FAF9F6",
            "surface": "#151E2E" if is_dark else "#FFFFFF",
            "primaryAccent": _rgb_to_hex((r_acc, g_acc, b_acc)),
            "secondaryAccent": _rgb_to_hex((r_sec, g_sec, b_sec)),
            "textPrimary": "#F8FAFC" if is_dark else "#111827",
            "textSecondary": "#94A3B8" if is_dark else "#4B5563",
        }

    # 计算相对于各关联竞品的 Lab ΔE 与对比度
    contrast_table = []
    for cs in comp_summaries:
        de_bg = delta_e_lab(colors["background"], cs["background"])
        de_acc = delta_e_lab(colors["primaryAccent"], cs["primaryAccent"])
        contrast_table.append({
            "competitorBundleId": cs["bundleId"],
            "competitorName": cs["appName"],
            "deltaEBackground": de_bg,
            "deltaEAccent": de_acc,
            "minDeltaE": min(de_bg, de_acc),
            "toneInverted": (bool(is_dark) != bool(cs["isDark"])),
        })

    contrast_ratio = wcag_contrast_ratio(colors["textPrimary"], colors["background"])
    swift_snippet = (
        "enum AppTokens {\n"
        '    static let backgroundHex = "%s"\n'
        '    static let surfaceHex = "%s"\n'
        '    static let primaryAccentHex = "%s"\n'
        '    static let textPrimaryHex = "%s"\n'
        "    static let cardRadius: CGFloat = 18\n"
        "    static let ctaRadius: CGFloat = 14\n"
        "}\n" % (colors["background"], colors["surface"], colors["primaryAccent"], colors["textPrimary"])
    )

    return {
        "schemaVersion": "1.0",
        "appSlug": slug,
        "appName": bp.get("name") or slug,
        "isDark": is_dark,
        "colors": colors,
        "wcagTextContrast": contrast_ratio,
        "typography": custom.get("typography") or {
            "displayFont": "SF Pro Rounded",
            "bodyFont": "SF Pro Text",
            "numericFont": "SF Pro Rounded Tabular",
            "h1SizePt": 28,
            "bodySizePt": 15,
            "ctaSizePt": 17,
        },
        "spacing": custom.get("spacing") or {"screenPaddingPt": 20, "sectionGapPt": 16, "cardPaddingPt": 14},
        "radius": custom.get("radius") or {"cardPt": 18, "ctaPt": 14, "pillPt": 999},
        "motion": custom.get("motion") or {"springResponse": 0.32, "springDamping": 0.82, "ctaPulseEnabled": False},
        "competitorPaletteContrast": contrast_table,
        "swiftUISnippet": swift_snippet,
    }


def _resolve_safe_image_path(raw_path):
    """沙箱校验输入本地图片路径，仅允许位于 DATA_DIR、APPR_REPOS_ROOT (默认 ~/repos) 或系统临时目录内。"""
    p = os.path.realpath(os.path.expanduser(str(raw_path or "").strip()))
    if not p or not os.path.isfile(p):
        raise RuntimeError("待检测截图文件不存在")
    allowed_roots = [
        os.path.realpath(store.DATA_DIR),
        os.path.realpath(os.path.dirname(_DEFAULT_REPOS_ROOT)),
        os.path.realpath(tempfile.gettempdir()),
    ]
    if not any(os.path.commonpath([root, p]) == root for root in allowed_roots):
        raise RuntimeError("拒绝访问沙箱外路径: %s" % raw_path)
    return p


def _text_3grams(txt):
    s = re.sub(r"\s+", " ", (txt or "").lower()).strip()
    if len(s) < 3:
        return set([s]) if s else set()
    return {s[i:i + 3] for i in range(len(s) - 2)}


def _dhash_and_grid_risks(target_fp, cand_fp):
    """对 dHash 与 3x3 RGB 做去随机底噪归一化，避免跨图期望底噪造成 4.3 误报。"""
    dist = similarity._hamming_hex64(target_fp.get("dhash") or "0", cand_fp.get("dhash") or "0")
    dhash_sim = max(0.0, 1.0 - dist / 64.0)
    dhash_risk = max(0.0, (dhash_sim - 0.56) / 0.44)

    ga, gb = target_fp.get("gridRgb") or [], cand_fp.get("gridRgb") or []
    if len(ga) == 27 and len(gb) == 27:
        color_sim = max(0.0, 1.0 - sum(abs(int(x) - int(y)) for x, y in zip(ga, gb)) / (27.0 * 255.0))
    else:
        color_sim = 0.0
    grid_risk = max(0.0, (color_sim - 0.72) / 0.28)
    return dhash_sim, color_sim, dhash_risk, grid_risk


def _score_candidate_image(target_fp, target_tk, target_heat, has_target_layout, cand_path, cand_boxes=None):
    """对单张候选图片计算去底噪后的 4 维 4.3 撞脸风险分（dHash + 3x3 RGB + Lab ΔE + 可选 4x6 版式热图）。"""
    cand_fp = similarity.fingerprint_file(cand_path)
    if not cand_fp:
        return None
    cand_tk = extract_frame_design_tokens(cand_path, ocr_boxes=cand_boxes or [])

    dhash_sim, color_sim, dhash_risk, grid_risk = _dhash_and_grid_risks(target_fp, cand_fp)

    de_bg = delta_e_lab(target_tk["colors"]["background"], cand_tk["colors"]["background"])
    de_acc = delta_e_lab(target_tk["colors"]["primaryAccent"], cand_tk["colors"]["primaryAccent"])
    lab_risk = max(0.0, 1.0 - ((0.55 * de_bg + 0.45 * de_acc) / 55.0))

    cand_heat = cand_tk["layout"]["heatmap4x6"]
    has_cand_layout = bool(cand_boxes and any(v > 0 for v in cand_heat))
    if has_target_layout and has_cand_layout:
        layout_sim = _cosine_sim(target_heat, cand_heat)
        layout_risk = max(0.0, (layout_sim - 0.55) / 0.45)
        raw_score = 0.35 * dhash_risk + 0.25 * grid_risk + 0.22 * lab_risk + 0.18 * layout_risk
    else:
        layout_sim = None
        raw_score = 0.42 * dhash_risk + 0.30 * grid_risk + 0.28 * lab_risk

    score = max(0, min(100, int(round(raw_score * 100.0))))
    dims = {
        "dhash": round(dhash_sim * 100.0, 1),
        "gridColor": round(color_sim * 100.0, 1),
        "labPalette": round(lab_risk * 100.0, 1),
        "layoutGrid": round(layout_sim * 100.0, 1) if layout_sim is not None else None,
    }
    return score, dims, de_bg, de_acc


def _status_from_score(score):
    if score >= 72:
        return "BLOCK"
    if score >= 55:
        return "WARN"
    return "PASS"


def audit_43_visual_similarity(image_path=None, frame_ref=None, blueprint_slug=None, exclude_bundle_ids=None, limit=5):
    """Apple 4.3 视觉防撞脸门禁（支持本地截图/库内帧查重 与 立项蓝图多维预检）。"""
    lim = max(1, min(20, int(limit or 5)))
    excl = set(exclude_bundle_ids or [])

    # 模式 A：立项蓝图预检
    if blueprint_slug:
        from . import blueprints
        bp = blueprints.get_blueprint(blueprint_slug)
        if not bp:
            raise RuntimeError("未找到立项蓝图: %s" % blueprint_slug)
        comp_apps, sessions_by_bid, _ = blueprints._load_competitor_bundle(bp.get("competitorBundleIds") or [])
        tokens = synthesize_blueprint_design_tokens(bp, comp_apps)
        bp_colors = tokens["colors"]
        bp_text = " ".join((bp.get("name") or "", bp.get("positioning") or "", bp.get("differentiation") or ""))
        bp_grams = _text_3grams(bp_text)
        bp_placements = {p.get("placement"): p.get("templateStyle") for p in ((bp.get("monetization") or {}).get("placements") or [])}

        comp_reports = []
        skipped_no_visual = []
        max_risk = 0
        for app in comp_apps:
            bid = app["bundleId"]
            app_tk = extract_app_design_tokens(bid)
            if int(app_tk.get("sampledFrames") or 0) == 0 or app_tk.get("tokenSource") == "fallback":
                skipped_no_visual.append({"bundleId": bid, "appName": app.get("name") or bid})
                continue
            de_bg = delta_e_lab(bp_colors["background"], app_tk["colors"]["background"])
            de_acc = delta_e_lab(bp_colors["primaryAccent"], app_tk["colors"]["primaryAccent"])
            min_de = min(de_bg, de_acc)

            # 颜色风险：min_de=0 -> 1.0, min_de>=35 -> 0.0
            color_risk = max(0.0, min(1.0, (42.0 - min_de) / 42.0))
            if de_bg <= 12.0 and de_acc <= 18.0:
                color_risk = max(color_risk, 0.90)

            # 文案 3-gram 碰撞
            comp_txt = " ".join((app.get("name") or "", app.get("subtitle") or ""))
            for s in (sessions_by_bid.get(bid) or [])[:1]:
                for f in (s.get("frames") or [])[:6]:
                    comp_txt += " " + (f.get("ocrText") or "")[:120]
            comp_grams = _text_3grams(comp_txt)
            copy_overlap = len(bp_grams & comp_grams) / float(len(bp_grams) or 1) if bp_grams else 0.0

            # 骨架/形态接近度（不直接判撞脸，作辅权）
            same_tone = bool(tokens["isDark"]) == bool(app_tk["colors"]["isDark"])
            risk_score = int(round(min(100.0, (0.58 * color_risk + 0.30 * min(1.0, copy_overlap * 2.2) + 0.12 * (1.0 if same_tone else 0.0)) * 100.0)))
            max_risk = max(max_risk, risk_score)
            comp_reports.append({
                "bundleId": bid,
                "appName": app.get("name") or bid,
                "riskScore": risk_score,
                "deltaEBackground": de_bg,
                "deltaEAccent": de_acc,
                "toneCollision": same_tone,
                "copyOverlapRatio": round(copy_overlap, 3),
            })

        comp_reports.sort(key=lambda x: x["riskScore"], reverse=True)
        status = _status_from_score(max_risk)
        recs = []
        if status == "PASS":
            recs.append("色板、明暗基调与产品定位均与参考竞品拉开充足视觉距离，符合 Apple 4.3 独立视觉门禁。")
        else:
            if any(c["deltaEBackground"] < 20 for c in comp_reports):
                recs.append("主背景色与部分竞品 ΔE < 20，建议调整背景色相/亮度或翻转明暗模式。")
            if any(c["deltaEAccent"] < 22 for c in comp_reports):
                recs.append("主 CTA 高亮色与竞品接近，建议旋转主色相 >= 60°。")
            if any(c["copyOverlapRatio"] >= 0.25 for c in comp_reports):
                recs.append("定位/命名文案与竞品重合偏高，请使用原创品牌词重写全部对外文本。")
        if bp_placements:
            recs.append("保持 SwiftUI 组件树与付费墙结构自研重写，确保冷启动与功能锁屏交互完全原创。")

        return {
            "mode": "blueprint",
            "blueprintSlug": bp["slug"],
            "status": status,
            "maxScore": max_risk,
            "thresholds": {"warn": 55, "block": 72},
            "tokensSummary": {
                "isDark": tokens["isDark"],
                "background": bp_colors["background"],
                "primaryAccent": bp_colors["primaryAccent"],
                "wcagTextContrast": tokens["wcagTextContrast"],
            },
            "competitorComparisons": comp_reports,
            "skippedNoVisualCompetitors": skipped_no_visual,
            "recommendations": recs,
        }

    # 模式 B：本地图片或库内实录帧视觉查重
    target_boxes = []
    target_label = ""
    if frame_ref:
        bid, sid, idx = frame_ref
        sess = store.get_session(bid, sid)
        if not sess:
            raise RuntimeError("未找到流程: %s/%s" % (bid, sid))
        fr = next((x for x in (sess.get("frames") or []) if int(x.get("idx") or 0) == int(idx)), None)
        if not fr:
            raise RuntimeError("未找到截图 #%s" % idx)
        abs_p = os.path.join(store.sessions_dir(bid), sid, fr.get("file") or "")
        safe_p = _resolve_safe_image_path(abs_p)
        target_boxes = fr.get("ocrBoxes") or []
        target_label = "%s / %s #%s" % (bid, sid, idx)
        excl.add(bid)
    elif image_path:
        safe_p = _resolve_safe_image_path(image_path)
        target_label = os.path.basename(safe_p)
        ocr_res = capture.run_ocr_boxes(safe_p)
        target_boxes = capture.compact_ocr_boxes(ocr_res.get("boxes"))
    else:
        raise RuntimeError("请提供 image_path、frame_ref 或 blueprint_slug 参数")

    target_fp = similarity.fingerprint_file(safe_p)
    if not target_fp:
        raise RuntimeError("无法读取目标图片视觉指纹")
    target_tk = extract_frame_design_tokens(safe_p, ocr_boxes=target_boxes)
    target_heat = target_tk["layout"]["heatmap4x6"]
    has_target_layout = bool(target_boxes and any(v > 0 for v in target_heat))

    matches = []
    for bid in store.list_app_ids():
        if bid in excl:
            continue
        app = store.get_app(bid) or {}
        app_name = app.get("name") or bid
        for raw_s in store.list_sessions(bid):
            sid = raw_s["id"]
            for fr in (raw_s.get("frames") or []):
                if fr.get("hidden"):
                    continue
                fp_abs = os.path.join(store.sessions_dir(bid), sid, fr.get("file") or "")
                scored = _score_candidate_image(
                    target_fp, target_tk, target_heat, has_target_layout,
                    fp_abs, cand_boxes=fr.get("ocrBoxes") or [],
                )
                if not scored:
                    continue
                score, dims, de_bg, de_acc = scored
                matches.append({
                    "kind": "frame",
                    "score": score,
                    "bundleId": bid,
                    "appName": app_name,
                    "sessionId": sid,
                    "idx": fr["idx"],
                    "thumbUrl": store.frame_url(bid, sid, fr.get("thumb") or fr.get("file") or ""),
                    "url": store.frame_url(bid, sid, fr.get("file") or ""),
                    "dimensions": dims,
                    "deltaEBackground": de_bg,
                    "deltaEAccent": de_acc,
                })

        # 同步扫描本地已缓存商店宣传图（store_screenshots/，纯离线）
        for idx_s, ss_abs in enumerate(_local_store_screenshots(bid, limit=8), 1):
            scored = _score_candidate_image(
                target_fp, target_tk, target_heat, has_target_layout,
                ss_abs, cand_boxes=None,
            )
            if not scored:
                continue
            score, dims, de_bg, de_acc = scored
            ss_url = "/data/apps/%s/store_screenshots/%s" % (store.safe_id(bid), os.path.basename(ss_abs))
            matches.append({
                "kind": "store_screenshot",
                "score": score,
                "bundleId": bid,
                "appName": app_name,
                "idx": idx_s,
                "thumbUrl": ss_url,
                "url": ss_url,
                "dimensions": dims,
                "deltaEBackground": de_bg,
                "deltaEAccent": de_acc,
            })

    # 补充对比纯离线已缓存的 ASO 宣传图指纹（跳过已有本地 store_screenshots/ 的竞品以避免重复弱计分）
    aso_urls = []
    aso_meta = {}
    for bid in store.list_app_ids():
        if bid in excl or _local_store_screenshots(bid, limit=1):
            continue
        app = store.get_app(bid) or {}
        for idx_s, u in enumerate(app.get("storeScreenshots") or [], 1):
            aso_urls.append(u)
            aso_meta[u] = {"bundleId": bid, "appName": app.get("name") or bid, "idx": idx_s}
    aso_fps = similarity.ensure_aso_fingerprints(aso_urls, allow_fetch=False)
    for u, cand_fp in aso_fps.items():
        dhash_sim, color_sim, dhash_risk, grid_risk = _dhash_and_grid_risks(target_fp, cand_fp)
        sc = max(0, min(100, int(round((0.58 * dhash_risk + 0.42 * grid_risk) * 100.0))))
        meta = aso_meta.get(u) or {}
        matches.append({
            "kind": "aso",
            "score": sc,
            "bundleId": meta.get("bundleId") or "",
            "appName": meta.get("appName") or "",
            "idx": meta.get("idx"),
            "url": u,
            "thumbUrl": u,
            "dimensions": {"dhash": round(dhash_sim * 100.0, 1), "gridColor": round(color_sim * 100.0, 1)},
        })

    matches.sort(key=lambda x: x["score"], reverse=True)
    top_matches = matches[:lim]
    max_score = top_matches[0]["score"] if top_matches else 0
    status = _status_from_score(max_score)

    recs = []
    if status == "PASS":
        recs.append("与全库竞品视觉结构与色彩区分度充足（最高相似度 %d < 55），通过 Apple 4.3 视觉门禁。" % max_score)
    elif status == "WARN":
        recs.append("存在中等视觉相似项（%d 分，处于 55–71 警告区间），建议微调卡片结构、CTA 位置或替换主背景色以拉开 ΔE。" % max_score)
    else:
        recs.append("高危视觉撞脸（%d 分 >= 72 阻断线）！请重设主背景/CTA 色板、调整付费墙版式重心并重写排版层次。" % max_score)

    return {
        "mode": "image",
        "target": target_label,
        "status": status,
        "maxScore": max_score,
        "thresholds": {"warn": 55, "block": 72},
        "targetTokens": target_tk,
        "comparedCount": len(matches),
        "topMatches": top_matches,
        "recommendations": recs,
    }


_A11Y_INTERACTIVE_ROLES = {
    "button", "link", "switch", "toggle", "checkbox", "radio",
    "textfield", "securefield", "texteditor", "searchfield",
    "slider", "stepper", "tab", "menuitem", "imagebutton",
}
_A11Y_GENERIC_LABELS = {
    "", "button", "btn", "image", "img", "icon", "view", "cell",
    "close_icon", "untitled", "none", "null",
}


def _extract_rect_pt(el, screen_w, screen_h):
    """从元素字典提取逻辑点尺寸与归一化坐标 (x_norm, y_norm, w_pt, h_pt, w_norm, h_norm)。"""
    if not isinstance(el, dict):
        return None
    box = el.get("rect") or el.get("frame") or el.get("bbox") or el
    if not isinstance(box, dict):
        return None
    try:
        x = float(box.get("x", 0.0))
        y = float(box.get("y", 0.0))
        w = float(box.get("w", box.get("width", 0.0)))
        h = float(box.get("h", box.get("height", 0.0)))
    except (TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    # 兼容归一化 0..1 坐标与逻辑点坐标
    if w <= 1.0 and h <= 1.0 and x <= 1.0 and y <= 1.0:
        return x, y, w * screen_w, h * screen_h, w, h
    return x / screen_w, y / screen_h, w, h, w / screen_w, h / screen_h


def audit_accessibility_hig(frames, design_tokens=None, screen_pt=(393.0, 852.0)):
    """P39 Apple HIG & WCAG 2.1 AA 无障碍离线审计（100% 本地，Python 3.9 兼容）。

    覆盖 5 项核心规则：
    1. Apple HIG 44x44pt 最小触控热区（hig_touch_target_44pt）
    2. VoiceOver 交互控件缺失或泛化标签（voiceover_missing_label）
    3. WCAG 2.1 AA 文字对比度 < 4.5:1 / < 3.0:1（wcag_text_contrast）
    4. Apple HIG 11pt 最小字号可读性下限（hig_min_text_size）
    5. 顶部状态栏/灵动岛与底部 Home Indicator 安全区遮挡（hig_safe_area_clip）
    """
    frames = list(frames or [])
    sw = float((screen_pt or (393.0, 852.0))[0] or 393.0)
    sh = float((screen_pt or (393.0, 852.0))[1] or 852.0)

    small_targets = []
    unlabeled_controls = []
    safe_area_clips = []
    micro_texts = []
    inspected_controls = 0

    for f in frames:
        if not isinstance(f, dict):
            continue
        fidx = f.get("idx")
        nodes = (
            list(f.get("a11yElements") or [])
            + list(f.get("interactiveNodes") or [])
            + list(f.get("elements") or [])
        )
        for el in nodes:
            if not isinstance(el, dict):
                continue
            role = str(el.get("role") or el.get("type") or "").strip().lower()
            is_interactive = bool(el.get("interactive")) or (role in _A11Y_INTERACTIVE_ROLES) or (not role and ("label" in el or "accessibilityLabel" in el))
            if not is_interactive:
                continue
            inspected_controls += 1
            raw_label = el.get("accessibilityLabel")
            if raw_label is None:
                raw_label = el.get("label") if el.get("label") is not None else el.get("name")
            label_clean = str(raw_label or "").strip()
            if label_clean.lower() in _A11Y_GENERIC_LABELS:
                unlabeled_controls.append({"frameIdx": fidx, "role": role or "control", "label": label_clean})

            rect = _extract_rect_pt(el, sw, sh)
            if rect is not None:
                xn, yn, wpt, hpt, _wn, hn = rect
                if wpt < 44.0 or hpt < 44.0:
                    small_targets.append({
                        "frameIdx": fidx,
                        "label": label_clean or role or "control",
                        "widthPt": round(wpt, 1),
                        "heightPt": round(hpt, 1),
                    })
                if yn < 0.055 or (yn + hn) > 0.96:
                    safe_area_clips.append({
                        "frameIdx": fidx,
                        "label": label_clean or role or "control",
                        "yNorm": round(yn, 3),
                    })

        for box in (f.get("ocrBoxes") or []):
            if not isinstance(box, dict):
                continue
            rect = _extract_rect_pt(box, sw, sh)
            if rect is not None:
                _xn, _yn, _wpt, hpt, _wn, _hn = rect
                if 0.0 < hpt < 11.0:
                    micro_texts.append({
                        "frameIdx": fidx,
                        "text": str(box.get("text") or "")[:40],
                        "heightPt": round(hpt, 1),
                    })

    contrast_ratio = None
    if isinstance(design_tokens, dict):
        c_dict = design_tokens.get("colors") if isinstance(design_tokens.get("colors"), dict) else design_tokens
        if c_dict.get("contrastRatio") is not None:
            try:
                contrast_ratio = float(c_dict.get("contrastRatio"))
            except (TypeError, ValueError):
                contrast_ratio = None

    findings = []
    deduction = 0

    if small_targets:
        pts = min(30, 14 + len(small_targets) * 6)
        deduction += pts
        sample = small_targets[0]
        findings.append({
            "ruleId": "hig_touch_target_44pt",
            "standard": "Apple HIG",
            "severity": "high",
            "count": len(small_targets),
            "title": "触控热区小于 44×44pt（%d 处）" % len(small_targets),
            "detail": "例如帧 #%s 控件「%s」仅 %.1f×%.1fpt，低于 Apple HIG 44×44pt 最小点击区域要求。" % (
                sample["frameIdx"], sample["label"], sample["widthPt"], sample["heightPt"]
            ),
        })

    if unlabeled_controls:
        pts = min(25, 12 + len(unlabeled_controls) * 5)
        deduction += pts
        sample = unlabeled_controls[0]
        findings.append({
            "ruleId": "voiceover_missing_label",
            "standard": "WCAG 4.1.2 / VoiceOver",
            "severity": "high",
            "count": len(unlabeled_controls),
            "title": "交互控件缺失 VoiceOver 标签（%d 处）" % len(unlabeled_controls),
            "detail": "例如帧 #%s 的 %s 控件缺少有效 accessibilityLabel，读屏仅播报泛化类型。" % (
                sample["frameIdx"], sample["role"]
            ),
        })

    if contrast_ratio is not None and contrast_ratio < 4.5:
        sev = "high" if contrast_ratio < 3.0 else "medium"
        deduction += 22 if sev == "high" else 14
        findings.append({
            "ruleId": "wcag_text_contrast",
            "standard": "WCAG 2.1 AA",
            "severity": sev,
            "count": 1,
            "title": "文字对比度不足（%.2f:1）" % contrast_ratio,
            "detail": "观测对比度 %.2f:1 低于 WCAG AA 正文 4.5:1 最低要求，弱光或长辈模式下易不可读。" % contrast_ratio,
        })

    if micro_texts:
        pts = min(15, 8 + len(micro_texts) * 3)
        deduction += pts
        sample = micro_texts[0]
        findings.append({
            "ruleId": "hig_min_text_size",
            "standard": "Apple HIG Dynamic Type",
            "severity": "medium",
            "count": len(micro_texts),
            "title": "存在小于 11pt 的极小字号文案（%d 处）" % len(micro_texts),
            "detail": "例如帧 #%s 文本高度仅 %.1fpt，低于 Apple HIG 11pt 最小可读字号下限。" % (
                sample["frameIdx"], sample["heightPt"]
            ),
        })

    if safe_area_clips:
        pts = min(15, 8 + len(safe_area_clips) * 4)
        deduction += pts
        sample = safe_area_clips[0]
        findings.append({
            "ruleId": "hig_safe_area_clip",
            "standard": "Apple HIG Safe Area",
            "severity": "medium",
            "count": len(safe_area_clips),
            "title": "交互控件落入安全区边缘（%d 处）" % len(safe_area_clips),
            "detail": "例如帧 #%s 控件「%s」位于顶部状态栏/灵动岛或底部 Home Indicator 区域（y=%.3f）。" % (
                sample["frameIdx"], sample["label"], sample["yNorm"]
            ),
        })

    score = max(0, min(100, 100 - deduction))
    status = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    all_rules = [
        "hig_touch_target_44pt",
        "voiceover_missing_label",
        "wcag_text_contrast",
        "hig_min_text_size",
        "hig_safe_area_clip",
    ]
    failed_ids = {f["ruleId"] for f in findings}
    passed_rules = [r for r in all_rules if r not in failed_ids]

    return {
        "totalFrames": len(frames),
        "inspectedControls": inspected_controls,
        "contrastRatio": round(contrast_ratio, 2) if contrast_ratio is not None else None,
        "a11yScore": score,
        "status": status,
        "findings": findings,
        "passedChecks": passed_rules,
    }


def _rotate_hex_hue(hex_str, degrees=72.0):
    """将 Hex 颜色在 HLS 空间旋转指定色相角度（默认 72°），用于 Apple 4.3 差异化避让。"""
    r, g, b = _hex_to_rgb(hex_str)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    nh = (h + (float(degrees) / 360.0)) % 1.0
    ns = max(0.35, s) if s < 0.15 else s
    nr, ng, nb = colorsys.hls_to_rgb(nh, l, ns)
    return _rgb_to_hex((nr * 255.0, ng * 255.0, nb * 255.0))


def export_dtcg_tokens(app_tokens=None, app_meta=None, apply_43_safe_shift=False):
    """P40 导出标准 W3C Design Tokens (DTCG 2025.10) JSON，兼容 Figma Tokens Studio / Style Dictionary / Tailwind v4。"""
    app_tokens = app_tokens or {}
    app_meta = app_meta or {}
    colors = app_tokens.get("colors") if isinstance(app_tokens.get("colors"), dict) else app_tokens
    typo = app_tokens.get("typography") if isinstance(app_tokens.get("typography"), dict) else {}

    bg = colors.get("background") or "#FFFFFF"
    surf = colors.get("surface") or "#F4F6FA"
    acc = colors.get("primaryAccent") or "#2563EB"
    txt = colors.get("textPrimary") or "#0F172A"
    is_dark = bool(colors.get("isDark"))
    contrast = round(float(colors.get("contrastRatio") or 12.0), 2)
    palette = list(colors.get("paletteHex") or [bg, surf, acc, txt])

    shifted = False
    if apply_43_safe_shift:
        acc = _rotate_hex_hue(acc, degrees=72.0)
        shifted = True

    h1_pt = max(22, min(38, int(round(float(typo.get("h1Ratio") or 0.05) * 600))))
    body_pt = max(13, min(18, int(round(float(typo.get("bodyRatio") or 0.026) * 580))))
    cta_pt = max(15, min(20, int(round(float(typo.get("ctaRatio") or 0.032) * 560))))

    palette_group = {}
    for i, hx in enumerate(palette[:8]):
        palette_group[str(i)] = {
            "$type": "color",
            "$value": str(hx),
            "$description": "Observed screen palette swatch #%d" % (i + 1),
        }

    return {
        "$schema": "https://tr.designtokens.org/format/",
        "$extensions": {
            "com.appresearchkit": {
                "formatVersion": "DTCG-2025.10",
                "bundleId": app_meta.get("bundleId") or "com.example.app",
                "appName": app_meta.get("name") or app_meta.get("bundleId") or "App",
                "isDark": is_dark,
                "contrastRatio": contrast,
                "wcagAA": contrast >= 4.5,
                "apple43SafeShifted": shifted,
                "tokenSource": app_tokens.get("tokenSource") or "observed",
            }
        },
        "color": {
            "background": {
                "$type": "color",
                "$value": bg,
                "$description": "Primary screen canvas background",
            },
            "surface": {
                "$type": "color",
                "$value": surf,
                "$description": "Elevated card and container surface",
            },
            "primaryAccent": {
                "$type": "color",
                "$value": acc,
                "$description": "Primary CTA and interactive highlight" + (" (Apple 4.3 hue-shifted >= 60 deg)" if shifted else ""),
            },
            "textPrimary": {
                "$type": "color",
                "$value": txt,
                "$description": "Primary headline and body copy color",
            },
            "palette": palette_group,
        },
        "dimension": {
            "fontSize": {
                "h1": {"$type": "dimension", "$value": "%dpx" % h1_pt},
                "body": {"$type": "dimension", "$value": "%dpx" % body_pt},
                "cta": {"$type": "dimension", "$value": "%dpx" % cta_pt},
            },
            "spacing": {
                "screenPadding": {"$type": "dimension", "$value": "20px"},
            },
            "radius": {
                "card": {"$type": "dimension", "$value": "18px"},
                "cta": {"$type": "dimension", "$value": "14px"},
            },
        },
        "typography": {
            "h1": {
                "$type": "typography",
                "$value": {
                    "fontFamily": "-apple-system, BlinkMacSystemFont, sans-serif",
                    "fontSize": "%dpx" % h1_pt,
                    "fontWeight": 700,
                    "lineHeight": 1.2,
                },
            },
            "body": {
                "$type": "typography",
                "$value": {
                    "fontFamily": "-apple-system, BlinkMacSystemFont, sans-serif",
                    "fontSize": "%dpx" % body_pt,
                    "fontWeight": 400,
                    "lineHeight": 1.5,
                },
            },
            "cta": {
                "$type": "typography",
                "$value": {
                    "fontFamily": "-apple-system, BlinkMacSystemFont, sans-serif",
                    "fontSize": "%dpx" % cta_pt,
                    "fontWeight": 600,
                    "lineHeight": 1.25,
                },
            },
        },
    }


def render_css_theme_vars(dtcg_tokens):
    """将 W3C DTCG Token 树渲染为可直接粘贴到 CSS :root 或 Tailwind v4 @theme 的自定义变量。"""
    t = dtcg_tokens or {}
    c = t.get("color") or {}
    d = t.get("dimension") or {}
    fs = d.get("fontSize") or {}
    sp = d.get("spacing") or {}
    rad = d.get("radius") or {}
    lines = [
        ":root {",
        "  --color-background: %s;" % ((c.get("background") or {}).get("$value") or "#FFFFFF"),
        "  --color-surface: %s;" % ((c.get("surface") or {}).get("$value") or "#F4F6FA"),
        "  --color-primary-accent: %s;" % ((c.get("primaryAccent") or {}).get("$value") or "#2563EB"),
        "  --color-text-primary: %s;" % ((c.get("textPrimary") or {}).get("$value") or "#0F172A"),
        "  --font-size-h1: %s;" % ((fs.get("h1") or {}).get("$value") or "30px"),
        "  --font-size-body: %s;" % ((fs.get("body") or {}).get("$value") or "15px"),
        "  --font-size-cta: %s;" % ((fs.get("cta") or {}).get("$value") or "18px"),
        "  --spacing-screen-padding: %s;" % ((sp.get("screenPadding") or {}).get("$value") or "20px"),
        "  --radius-card: %s;" % ((rad.get("card") or {}).get("$value") or "18px"),
        "  --radius-cta: %s;" % ((rad.get("cta") or {}).get("$value") or "14px"),
        "}",
    ]
    return "\n".join(lines) + "\n"
