"""100% 本地离线视觉相似找图引擎（基于 Pillow 64-bit dHash + 3×3 空间色彩特征，Python 3.9 兼容）。

设计原则：
1. 零外部 ML 模型 / 零第三方视觉 API，仅靠 Pillow 在毫秒级计算感知哈希与主色空间网格；
2. 实录截图全部从本地磁盘读取；ASO 商店宣传图在 Web 端按需缓存指纹到 `data/cache/aso_fingerprints.json`，
   在只读 MCP 模式下严格设置 `allow_fetch=False`，绝不主动发外网请求也不写盘；
3. 融合版式结构（dHash）、色彩分布（3×3 RGB）、明暗模式与章节/转化套路语义加权打分。
"""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import threading
import time
import urllib.request

from PIL import Image, ImageStat

from . import capture, chapters, store

_FRAME_FP_CACHE = {}
_ASO_FAIL_CACHE = {}  # {url: failed_ts}
_ASO_FAIL_TTL = 600.0
_CACHE_LOCK = threading.RLock()
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15"
)


def _resample_bilinear():
    return Image.Resampling.BILINEAR if hasattr(Image, "Resampling") else Image.BILINEAR


def compute_image_fingerprint(img):
    """为任意 PIL Image 计算轻量化视觉指纹：64-bit dHash + 3×3 RGB 网格 + 全局亮度。"""
    if img is None:
        return None
    rgb = img.convert("RGB")
    gray = rgb.convert("L")
    luma = round(float(ImageStat.Stat(gray).mean[0]), 1)

    sm_hash = gray.resize((9, 8), _resample_bilinear())
    pixels = list(sm_hash.getdata())
    bits = 0
    for row in range(8):
        base = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if pixels[base + col] > pixels[base + col + 1] else 0)

    sm_grid = rgb.resize((3, 3), _resample_bilinear())
    grid_rgb = [int(c) for px in sm_grid.getdata() for c in px]

    return {
        "dhash": "%016x" % bits,
        "gridRgb": grid_rgb,
        "luma": luma,
        "isDark": luma < 115.0,
    }


def fingerprint_file(abs_path):
    """带 (path, mtime) 内存缓存地计算本地图片文件的视觉指纹。"""
    if not abs_path or not os.path.isfile(abs_path):
        return None
    try:
        mtime = os.path.getmtime(abs_path)
    except OSError:
        return None

    with _CACHE_LOCK:
        cached = _FRAME_FP_CACHE.get(abs_path)
        if cached and cached[0] == mtime:
            return cached[1]

    try:
        with Image.open(abs_path) as im:
            fp = compute_image_fingerprint(im)
    except Exception:
        return None

    if fp:
        with _CACHE_LOCK:
            if len(_FRAME_FP_CACHE) >= 2048:
                try:
                    _FRAME_FP_CACHE.pop(next(iter(_FRAME_FP_CACHE)))
                except StopIteration:
                    pass
            _FRAME_FP_CACHE[abs_path] = (mtime, fp)
    return fp


def _aso_cache_path():
    return os.path.join(store.DATA_DIR, "cache", "aso_fingerprints.json")


def _load_aso_cache():
    path = _aso_cache_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        by_url = data.get("byUrl")
        return dict(by_url) if isinstance(by_url, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_aso_cache(by_url):
    path = _aso_cache_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"byUrl": by_url}, f, ensure_ascii=False)
    os.replace(tmp, path)


def _fetch_url_fingerprint(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=6) as r:
            raw = r.read(4 * 1024 * 1024)
        with Image.open(io.BytesIO(raw)) as im:
            return url, compute_image_fingerprint(im)
    except Exception:
        return url, None


def ensure_aso_fingerprints(urls, allow_fetch=False, max_fetch=64):
    """读取 ASO 宣传图视觉指纹缓存；仅当 allow_fetch=True 时拉取缺失 URL 补全缓存。"""
    unique = []
    seen = set()
    for u in (urls or []):
        s = (u or "").strip()
        if s and s not in seen:
            seen.add(s)
            unique.append(s)

    with _CACHE_LOCK:
        cache = _load_aso_cache()

    if not allow_fetch:
        return {u: cache[u] for u in unique if u in cache}

    now = time.time()
    with _CACHE_LOCK:
        stale_fails = [k for k, ts in _ASO_FAIL_CACHE.items() if (now - ts) >= _ASO_FAIL_TTL]
        for k in stale_fails:
            _ASO_FAIL_CACHE.pop(k, None)
        missing = [u for u in unique if u not in cache and u not in _ASO_FAIL_CACHE][:max_fetch]
    if missing:
        fetched = {}
        failed_urls = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for u, fp in pool.map(_fetch_url_fingerprint, missing):
                if fp:
                    fetched[u] = fp
                else:
                    failed_urls.append(u)
        with _CACHE_LOCK:
            fail_ts = time.time()
            for fu in failed_urls:
                _ASO_FAIL_CACHE[fu] = fail_ts
            if fetched:
                cache = _load_aso_cache()
                cache.update(fetched)
                _save_aso_cache(cache)

    return {u: cache[u] for u in unique if u in cache}


def _hamming_hex64(a_hex, b_hex):
    try:
        xor_val = int(a_hex, 16) ^ int(b_hex, 16)
        return bin(xor_val).count("1")
    except Exception:
        return 64


def score_pair(fp_a, fp_b, meta_a=None, meta_b=None):
    """综合版式 dHash、空间配色、明暗及章节/套路语义返回 (相似度 0-100, 原因列表)。"""
    if not fp_a or not fp_b:
        return 0, []

    dist = _hamming_hex64(fp_a.get("dhash") or "0", fp_b.get("dhash") or "0")
    dhash_sim = max(0.0, 1.0 - dist / 64.0)

    ga = fp_a.get("gridRgb") or []
    gb = fp_b.get("gridRgb") or []
    if len(ga) == 27 and len(gb) == 27:
        color_diff = sum(abs(int(x) - int(y)) for x, y in zip(ga, gb)) / (27.0 * 255.0)
        color_sim = max(0.0, 1.0 - color_diff)
    else:
        color_sim = 0.0

    same_dark = bool(fp_a.get("isDark")) == bool(fp_b.get("isDark"))
    ma = meta_a or {}
    mb = meta_b or {}
    ch_a = (ma.get("chapterType") or "").strip()
    ch_b = (mb.get("chapterType") or "").strip()
    pats_a = set(ma.get("patterns") or [])
    pats_b = set(mb.get("patterns") or [])
    tags_a = set(ma.get("tags") or [])
    tags_b = set(mb.get("tags") or [])
    has_sem = bool(ch_a or ch_b or pats_a or pats_b or tags_a or tags_b)

    same_ch = bool(ch_a and ch_b and ch_a == ch_b)
    shared_sem = bool((pats_a & pats_b) or (tags_a & tags_b))

    if has_sem:
        sem_score = (0.40 if same_dark else 0.0) + (0.35 if same_ch else 0.0) + (0.25 if shared_sem else 0.0)
        raw = 0.48 * dhash_sim + 0.34 * color_sim + 0.18 * sem_score
    else:
        raw = 0.50 * dhash_sim + 0.38 * color_sim + 0.12 * (1.0 if same_dark else 0.0)

    score = max(0, min(100, int(round(raw * 100))))

    reasons = []
    if dhash_sim >= 0.72:
        reasons.append("版式相近")
    if color_sim >= 0.80:
        reasons.append("配色一致")
    if same_ch:
        ch_name = (chapters.CHAPTER_TYPE_MAP.get(ch_a) or {}).get("name") or ch_a
        reasons.append("同属「%s」" % ch_name)
    elif shared_sem:
        reasons.append("套路/标签重合")
    if same_dark and len(reasons) < 3:
        reasons.append("同为%s" % ("暗色界面" if fp_a.get("isDark") else "浅色界面"))
    if not reasons:
        reasons.append("视觉结构接近")

    return score, reasons[:3]


def _analyzed_sessions_for(bid):
    sessions = []
    for raw_s in store.list_sessions(bid):
        s_copy = dict(raw_s, frames=[dict(f) for f in (raw_s.get("frames") or [])])
        capture.compute_stage_ranges(s_copy)
        chapters.analyze_session(s_copy)
        sessions.append(s_copy)
    return sessions


def find_similar_captured_frames(target_bid, target_sid, target_idx, limit=12, same_app=True):
    """在全库实录流程截图中查找视觉与版式最相似的参考画面。"""
    target_app = store.get_app(target_bid)
    if not target_app:
        raise RuntimeError("未找到目标应用: %s" % target_bid)
    target_sessions = _analyzed_sessions_for(target_bid)
    target_sess = next((s for s in target_sessions if s.get("id") == target_sid), None)
    if not target_sess:
        raise RuntimeError("未找到目标流程: %s" % target_sid)
    target_fr = next((f for f in (target_sess.get("frames") or []) if int(f.get("idx") or 0) == int(target_idx)), None)
    if not target_fr:
        raise RuntimeError("未找到目标截图: #%s" % target_idx)

    target_abs = os.path.join(store.sessions_dir(target_bid), target_sid, target_fr.get("file") or "")
    target_fp = fingerprint_file(target_abs)
    if not target_fp:
        raise RuntimeError("无法读取目标截图文件以提取视觉指纹")

    target_meta = {
        "chapterType": target_fr.get("chapterType") or "",
        "patterns": target_fr.get("patterns") or [],
        "tags": target_fr.get("tags") or [],
    }
    lim = max(1, min(40, int(limit or 12)))
    candidates = []

    for bid in store.list_app_ids():
        if not same_app and bid == target_bid:
            continue
        app = target_app if bid == target_bid else (store.get_app(bid) or {})
        app_name = app.get("name") or bid
        s_list = target_sessions if bid == target_bid else _analyzed_sessions_for(bid)
        for s in s_list:
            sid = s["id"]
            vid_url = store.frame_url(bid, sid, s["videoFile"]) if s.get("videoFile") else None
            for f in (s.get("frames") or []):
                if f.get("hidden"):
                    continue
                if bid == target_bid and sid == target_sid and int(f.get("idx") or 0) == int(target_idx):
                    continue
                rel_file = f.get("file") or ""
                if not rel_file:
                    continue
                abs_path = os.path.join(store.sessions_dir(bid), sid, rel_file)
                fp = fingerprint_file(abs_path)
                if not fp:
                    continue
                meta = {
                    "chapterType": f.get("chapterType") or "",
                    "patterns": f.get("patterns") or [],
                    "tags": f.get("tags") or [],
                }
                sc, reasons = score_pair(target_fp, fp, target_meta, meta)
                candidates.append({
                    "kind": "frame",
                    "score": sc,
                    "reasons": reasons,
                    "isDark": fp["isDark"],
                    "bundleId": bid,
                    "appName": app_name,
                    "sessionId": sid,
                    "sessionName": s.get("name") or "",
                    "subState": store.normalize_sub_state(s.get("subState"), ""),
                    "deviceName": s.get("deviceName") or "",
                    "language": s.get("language") or "",
                    "idx": f["idx"],
                    "t": f.get("t", 0),
                    "tEnd": f.get("tEnd"),
                    "tags": f.get("tags") or [],
                    "chapterType": f.get("chapterType") or "",
                    "chapterTitle": f.get("chapterTitle") or "",
                    "patterns": f.get("patterns") or [],
                    "placement": f.get("placement") or "",
                    "note": f.get("note") or "",
                    "ocrText": (f.get("ocrText") or "")[:300],
                    "url": store.frame_url(bid, sid, rel_file),
                    "thumbUrl": store.frame_url(bid, sid, f.get("thumb") or rel_file),
                    "videoUrl": vid_url,
                    "filePath": abs_path,
                })

    candidates.sort(key=lambda x: (x["score"], 1 if x["bundleId"] != target_bid else 0), reverse=True)
    return {
        "kind": "frame",
        "target": {
            "bundleId": target_bid,
            "appName": target_app.get("name") or target_bid,
            "sessionId": target_sid,
            "idx": int(target_idx),
            "isDark": target_fp["isDark"],
            "chapterType": target_meta["chapterType"],
        },
        "count": len(candidates[:lim]),
        "items": candidates[:lim],
    }


def find_similar_aso_screenshots(target_url, limit=12, allow_fetch=False):
    """在全库 App Store 宣传图中查找视觉与构图最相似的参考图。"""
    t_url = (target_url or "").strip()
    if not t_url:
        raise RuntimeError("缺少目标宣传图 URL")

    entries = []
    all_urls = [t_url]
    for bid in store.list_app_ids():
        app = store.get_app(bid) or {}
        if not app:
            continue
        shots = list(app.get("storeScreenshots") or [])
        icon_url = "/data/apps/%s/icon.jpg" % store.safe_id(bid) if os.path.exists(
            os.path.join(store.app_dir(bid), "icon.jpg")) else (app.get("iconUrl") or "")
        for idx, u in enumerate(shots, 1):
            all_urls.append(u)
            entries.append({
                "bundleId": bid,
                "appName": app.get("name") or bid,
                "subtitle": app.get("subtitle") or "",
                "category": app.get("category") or "",
                "country": app.get("storeCountry") or "us",
                "iconUrl": icon_url,
                "idx": idx,
                "url": u,
            })

    fps = ensure_aso_fingerprints(all_urls, allow_fetch=allow_fetch)
    target_fp = fps.get(t_url)
    if not target_fp:
        return {
            "kind": "aso",
            "target": {"url": t_url},
            "count": 0,
            "cachedTotal": len(fps),
            "items": [],
        }

    lim = max(1, min(40, int(limit or 12)))
    candidates = []
    seen_urls = set()
    for ent in entries:
        u = ent["url"]
        if u == t_url or u in seen_urls:
            continue
        fp = fps.get(u)
        if not fp:
            continue
        seen_urls.add(u)
        sc, reasons = score_pair(target_fp, fp)
        candidates.append(dict(ent, kind="aso", score=sc, reasons=reasons, isDark=fp["isDark"]))

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return {
        "kind": "aso",
        "target": {"url": t_url, "isDark": target_fp["isDark"]},
        "count": len(candidates[:lim]),
        "cachedTotal": len(fps),
        "items": candidates[:lim],
    }
