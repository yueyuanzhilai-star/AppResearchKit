"""本地 HTTP 服务：提供网页界面、JSON API、HTTP Range 视频流与录屏/截图上传拆解接口。"""
import concurrent.futures
import json
import mimetypes
import os
import re
import signal
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import appstore, blueprints, capture, chapters, design_guard, device, exporter, insights, legacy_import, monetization, post_paywall, pricing, similarity, store, teardown_engine, telemetry, ux_reverse, vlm_grounding, watch_inbox, wda_driver, web2app
from .capture import capturer

WEB_DIR = os.path.join(store.ROOT, "web")
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("video/quicktime", ".mov")
mimetypes.add_type("video/mp4", ".m4v")

_cache = {"devices": (0, None, False), "apps": {}, "related": {}, "portfolio": {}}
_cache_lock = threading.Lock()
_dev_lock = threading.Lock()
_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class BadRequestError(ValueError):
    pass


class NotFoundError(LookupError):
    pass


def _refresh_devices_bg():
    with _dev_lock:
        try:
            val = device.list_devices(timeout=8)
            with _cache_lock:
                _cache["devices"] = (time.time(), val, False)
            return val
        except Exception:
            with _cache_lock:
                t, val, _ = _cache["devices"]
                _cache["devices"] = (t, val, False)
            return val or []


def _devices(refresh=False):
    phys = None
    with _cache_lock:
        t, val, loading = _cache["devices"]
        stale = (val is None) or (time.time() - t > 25)
        if not refresh and val is not None:
            if stale and not loading:
                _cache["devices"] = (t, val, True)
                threading.Thread(target=_refresh_devices_bg, daemon=True).start()
            phys = val
    if phys is None:
        phys = _refresh_devices_bg()
    return device.list_all_devices(physical_devices=phys)


def _device_apps(udid, refresh=False, kind=None):
    k = device.infer_kind(udid, kind)
    if k in ("mac", "simulator"):
        return device.list_apps_for(udid, k)
    with _cache_lock:
        t, val = _cache["apps"].get(udid, (0, None))
        if refresh or val is None or time.time() - t > 120:
            val = device.list_apps(udid)
            _cache["apps"][udid] = (time.time(), val)
        return val


def _related_apps(app):
    bid = app["bundleId"]
    c = app.get("storeCountry") or "us"
    key = (bid, c)
    with _cache_lock:
        t, val = _cache["related"].get(key, (0, None))
        if val is not None and time.time() - t < 600:
            similar, dev_apps = val
        else:
            similar = appstore.lookup_many(app.get("similarIds") or [], country=c)
            dev_apps = appstore.lookup_many(app.get("developerAppIds") or [], country=c)
            _cache["related"][key] = (time.time(), (similar, dev_apps))
    in_lib = set(store.list_app_ids())
    out_sim = [dict(x, inLibrary=store.safe_id(x["bundleId"]) in in_lib) for x in similar if x["bundleId"] != bid]
    out_dev = [dict(x, inLibrary=store.safe_id(x["bundleId"]) in in_lib) for x in dev_apps if x["bundleId"] != bid]
    return {"similar": out_sim, "developerApps": out_dev}


_UDID_LIKE_RE = re.compile(r"^[0-9A-Fa-f-]{20,}$")


def _session_device_label(s):
    raw = (s.get("deviceName") or s.get("device") or "").strip()
    if raw and not _UDID_LIKE_RE.match(raw):
        return raw
    udid = (s.get("device") or raw).strip()
    if udid:
        with _cache_lock:
            _, phys, _ = _cache["devices"]
        for d in device.list_all_devices(physical_devices=phys or []):
            if d.get("udid") == udid:
                return "%s（模拟器）" % d["name"] if d.get("kind") == "simulator" else d["name"]
    src = s.get("source") or ""
    if src == "video":
        return "录屏导入"
    if src == "images":
        return "截图导入"
    return "iPhone 真机"


def _session_view(bid, s):
    if not s:
        return None
    s = dict(s)
    s["deviceName"] = _session_device_label(s)
    vid_url = store.frame_url(bid, s["id"], s["videoFile"]) if s.get("videoFile") else None
    if vid_url:
        s["videoUrl"] = vid_url
    raw_frames = [dict(f) for f in (s.get("frames") or [])]
    tmp_sess = dict(s, frames=raw_frames)
    capture.compute_stage_ranges(tmp_sess)
    chapters.analyze_session(tmp_sess)
    frames = []
    for f in raw_frames:
        f["url"] = store.frame_url(bid, s["id"], f["file"])
        f["thumbUrl"] = store.frame_url(bid, s["id"], f["thumb"])
        if vid_url:
            f["videoUrl"] = vid_url
        frames.append(f)
    s["frames"] = frames
    s["chapters"] = tmp_sess.get("chapters") or []
    s["funnel"] = tmp_sess.get("funnel") or {}
    return s


def _app_summary(bid, trials=None):
    app = store.get_app(bid)
    if not app:
        return None
    sessions = store.list_sessions(bid)
    analyzed_sessions = []
    tag_counts = {}
    preview = []
    paywall_preview = []
    preview_frames = []
    n = 0
    for s in sessions:
        dev_label = _session_device_label(s)
        res_label = s.get("resolution") or ""
        s_lang = s.get("language") or ""
        vid_url = store.frame_url(bid, s["id"], s["videoFile"]) if s.get("videoFile") else None
        s_frames = [dict(x) for x in (s.get("frames") or [])]
        tmp_s = dict(s, frames=s_frames)
        capture.compute_stage_ranges(tmp_s)
        chapters.analyze_session(tmp_s)
        analyzed_sessions.append(tmp_s)
        for f in s_frames:
            if f.get("hidden"):
                continue
            n += 1
            tags = f.get("tags", [])
            for t in tags:
                tag_counts[t] = tag_counts.get(t, 0) + 1
            thumb_url = store.frame_url(bid, s["id"], f["thumb"])
            if len(preview) < 10:
                preview.append(thumb_url)
                preview_frames.append({
                    "bundleId": bid,
                    "appName": app.get("name") or bid,
                    "sessionId": s["id"],
                    "sessionName": s.get("name") or "",
                    "deviceName": dev_label,
                    "language": s_lang,
                    "resolution": res_label or (("%d×%d" % (f["w"], f["h"])) if f.get("w") and f.get("h") else ""),
                    "idx": f["idx"],
                    "tags": tags,
                    "chapterType": f.get("chapterType") or "",
                    "chapterTitle": f.get("chapterTitle") or "",
                    "patterns": f.get("patterns") or [],
                    "placement": f.get("placement") or "",
                    "manualPlacement": bool(f.get("manualPlacement")),
                    "paywallAnatomy": f.get("paywallAnatomy"),
                    "note": f.get("note") or "",
                    "ocrText": f.get("ocrText") or "",
                    "t": f.get("t", 0),
                    "tEnd": f.get("tEnd"),
                    "clipDuration": f.get("clipDuration"),
                    "trigger": f.get("trigger") or "",
                    "nextAction": f.get("nextAction"),
                    "videoUrl": vid_url,
                    "url": store.frame_url(bid, s["id"], f["file"]),
                    "thumbUrl": thumb_url,
                })
            if ("paywall" in tags or "offer" in tags) and len(paywall_preview) < 10:
                paywall_preview.append(thumb_url)
    keys = ("bundleId", "trackId", "name", "subtitle", "promotionalText", "developer", "category", "platform",
            "rating", "ratingCount", "releaseDate", "updatedDate", "version", "formattedPrice",
            "iapMin", "iapMax", "currency", "addedAt", "updatedAt", "inStore", "storeCountry",
            "targetLanguage", "supportedLanguages", "estRevenue", "estDownloads", "estSource", "estPeriod",
            "websiteUrl", "supportUrl", "privacyPolicyUrl", "deviceFamilies", "familySharing", "categoryChart", "releaseCadence")
    devices = []
    languages = []
    for s in sessions:
        dn = _session_device_label(s)
        if dn and dn not in devices:
            devices.append(dn)
        sl = s.get("language") or ""
        if sl and sl not in languages:
            languages.append(sl)
    out = {k: app.get(k) for k in keys}
    agg = chapters.aggregate_app_funnel(analyzed_sessions)
    clog = app.get("changeLog") or []
    has_web_flow = any(s.get("source") == "web2app" or s.get("webUrl") for s in sessions)
    try:
        rd_full = post_paywall.evaluate_app_readiness(
            bid, sessions=analyzed_sessions, app=app, already_analyzed=True, trials=trials,
        )
        rd_brief = {
            "level": rd_full["level"],
            "score": rd_full["score"],
            "warningCount": len(rd_full["warnings"]),
            "highWarningCount": sum(1 for w in rd_full["warnings"] if w.get("severity") == "high"),
            "warnings": rd_full["warnings"],
        }
        sub_states = rd_full["subStates"]
        has_trial_sess = rd_full["hasTrialSession"]
    except Exception:
        rd_brief = None
        sub_states = []
        has_trial_sess = False
    out.update({
        "platform": app.get("platform") or "ios",
        "rpd": store.compute_rpd(app),
        "pricingSummary": pricing.pricing_summary(app),
        "changeCount": len(clog),
        "lastChangeAt": (clog[0].get("at") if clog else None),
        "storeScreenshotCount": len(app.get("storeScreenshots") or []),
        "ipadScreenshotCount": len(app.get("ipadScreenshots") or []),
        "previewVideoCount": len(app.get("previewVideos") or []),
        "ratingHistoryCount": len(app.get("ratingHistory") or []),
        "webFunnelUrl": app.get("webFunnelUrl") or "",
        "hasWebFlow": has_web_flow,
        "hasTeardown": bool(any((v or "").strip() for v in (app.get("teardown") or {}).values())),
        "subStates": sub_states,
        "hasTrialSession": has_trial_sess,
        "readiness": rd_brief,
        "developerId": app.get("developerId"),
        "developerAppCount": len(app.get("developerAppIds") or []),
        "devices": devices,
        "languages": languages,
        "snapshotCountries": sorted((app.get("storeSnapshots") or {}).keys()),
        "iconUrl": "/data/apps/%s/icon.jpg" % store.safe_id(bid) if os.path.exists(
            os.path.join(store.app_dir(bid), "icon.jpg")) else app.get("iconUrl"),
        "iapCount": len(app.get("iaps") or []),
        "versionCount": len(app.get("versionHistory") or []),
        "sessionCount": len(sessions),
        "screenCount": n,
        "tagCounts": tag_counts,
        "funnel": agg.get("funnel") or {},
        "patterns": agg.get("patterns") or [],
        "chapterTypes": agg.get("chapterTypes") or [],
        "preview": preview,
        "previewFrames": preview_frames,
        "paywallPreview": paywall_preview,
        "storeScreenshots": (app.get("storeScreenshots") or [])[:6],
        "lastCapturedAt": sessions[-1]["createdAt"] if sessions else None,
    })
    return out


def _enrich_collection(col):
    """动态解析灵感板中每条帧/章节引用的最新缩略图、章节信息与上下文，方便前端直接渲染。"""
    if not col:
        return None
    out = dict(col)
    app_cache = {}
    sess_cache = {}

    def _get_app(bid):
        if bid not in app_cache:
            app_cache[bid] = store.get_app(bid)
        return app_cache[bid]

    def _get_sess(bid, sid):
        key = (bid, sid)
        if key not in sess_cache:
            raw = store.get_session(bid, sid)
            sess_cache[key] = _session_view(bid, raw) if raw else None
        return sess_cache[key]

    enriched = []
    for raw_it in (col.get("items") or []):
        it = dict(raw_it)
        bid = it.get("bundleId") or ""
        sid = it.get("sessionId") or ""
        app = _get_app(bid)
        sess = _get_sess(bid, sid)
        it["appName"] = (app or {}).get("name") or bid
        it["iconUrl"] = ("/data/apps/%s/icon.jpg" % store.safe_id(bid)) if (
            bid and os.path.exists(os.path.join(store.app_dir(bid), "icon.jpg"))
        ) else ((app or {}).get("iconUrl") or "")

        if not app or not sess:
            it["missing"] = True
            enriched.append(it)
            continue

        s_frames = sess.get("frames") or []
        if it.get("kind") == "chapter":
            ch = next((c for c in (sess.get("chapters") or []) if c.get("id") == it.get("chapterId")), None)
            if not ch:
                it["missing"] = True
                enriched.append(it)
                continue
            by_idx = {f["idx"]: f for f in s_frames}
            ch_frames = []
            for fid in (ch.get("frameIdxs") or []):
                f = by_idx.get(fid)
                if not f:
                    continue
                ch_frames.append({
                    **f,
                    "bundleId": bid,
                    "sessionId": sid,
                    "appName": it["appName"],
                    "sessionName": sess.get("name") or "",
                    "deviceName": sess.get("deviceName") or "",
                    "language": sess.get("language") or "",
                })
            it.update({
                "missing": False,
                "sessionName": sess.get("name") or "",
                "chapterTitle": ch.get("title") or "",
                "chapterType": ch.get("type") or "",
                "tStart": ch.get("tStart", 0),
                "tEnd": ch.get("tEnd", 0),
                "count": len(ch_frames),
                "patterns": ch.get("patterns") or [],
                "summary": ch.get("summary") or "",
                "frames": ch_frames[:8],
            })
        else:
            fidx = int(it.get("frameIdx") or 0)
            fr = next((f for f in s_frames if f.get("idx") == fidx), None)
            if not fr:
                it["missing"] = True
                enriched.append(it)
                continue
            it.update({
                "missing": False,
                "sessionName": sess.get("name") or "",
                "deviceName": sess.get("deviceName") or "",
                "language": sess.get("language") or "",
                "idx": fr["idx"],
                "t": fr.get("t", 0),
                "tEnd": fr.get("tEnd"),
                "url": fr.get("url") or "",
                "thumbUrl": fr.get("thumbUrl") or "",
                "videoUrl": fr.get("videoUrl") or sess.get("videoUrl") or "",
                "tags": fr.get("tags") or [],
                "chapterType": fr.get("chapterType") or "",
                "chapterTitle": fr.get("chapterTitle") or "",
                "patterns": fr.get("patterns") or [],
                "placement": fr.get("placement") or "",
                "manualPlacement": bool(fr.get("manualPlacement")),
                "paywallAnatomy": fr.get("paywallAnatomy"),
                "ocrText": fr.get("ocrText") or "",
                "frameNote": fr.get("note") or "",
            })
        enriched.append(it)
    out["items"] = enriched
    out["itemCount"] = len(enriched)
    return out


def _all_screens(tag=None, bid_filter=None, q_text=None, device_filter=None, lang_filter=None, pattern_filter=None):
    out = []
    kw = (q_text or "").strip().lower()
    for bid in store.list_app_ids():
        if bid_filter and bid != bid_filter:
            continue
        app = store.get_app(bid) or {}
        app_name = app.get("name") or ""
        for s in store.list_sessions(bid):
            sname = s.get("name") or ""
            dev_label = _session_device_label(s)
            s_lang = s.get("language") or ""
            if device_filter and dev_label != device_filter:
                continue
            if lang_filter and s_lang != lang_filter:
                continue
            res_label = s.get("resolution") or ""
            vid_url = store.frame_url(bid, s["id"], s["videoFile"]) if s.get("videoFile") else None
            s_frames = [dict(x) for x in (s.get("frames") or [])]
            tmp_s = dict(s, frames=s_frames)
            capture.compute_stage_ranges(tmp_s)
            chapters.analyze_session(tmp_s)
            sess_pats = set((tmp_s.get("funnel") or {}).get("patterns") or [])
            for f in s_frames:
                if f.get("hidden"):
                    continue
                tags = f.get("tags", [])
                if tag == "__none":
                    if tags:
                        continue
                elif tag and tag not in tags:
                    continue
                f_pats = f.get("patterns") or []
                if pattern_filter and pattern_filter not in f_pats:
                    # 对于整会话型模式（如 hard_paywall / soft_paywall / quiz_funnel），关联到对应章节帧
                    ct = f.get("chapterType") or ""
                    match_session_pat = (
                        (pattern_filter in ("hard_paywall", "soft_paywall") and ct in ("paywall", "exit_offer") and pattern_filter in sess_pats)
                        or (pattern_filter == "quiz_funnel" and ct == "quiz" and pattern_filter in sess_pats)
                    )
                    if not match_session_pat:
                        continue
                ocr = f.get("ocrText") or ""
                note = f.get("note") or ""
                ch_title = f.get("chapterTitle") or ""
                if (kw and kw not in ocr.lower() and kw not in note.lower() and kw not in app_name.lower()
                        and kw not in sname.lower() and kw not in dev_label.lower() and kw not in s_lang.lower()
                        and kw not in ch_title.lower()):
                    continue
                out.append({
                    "bundleId": bid, "appName": app_name, "category": app.get("category"),
                    "sessionId": s["id"], "sessionName": sname, "idx": f["idx"],
                    "deviceName": dev_label,
                    "deviceKind": s.get("deviceKind") or s.get("source") or "",
                    "language": s_lang,
                    "resolution": res_label or (("%d×%d" % (f["w"], f["h"])) if f.get("w") and f.get("h") else ""),
                    "tags": tags, "chapterType": f.get("chapterType") or "", "chapterTitle": ch_title,
                    "patterns": f_pats, "placement": f.get("placement") or "",
                    "manualPlacement": bool(f.get("manualPlacement")),
                    "paywallAnatomy": f.get("paywallAnatomy"),
                    "note": note, "ocrText": ocr, "t": f.get("t", 0),
                    "tEnd": f.get("tEnd"), "clipDuration": f.get("clipDuration"),
                    "trigger": f.get("trigger") or "", "nextAction": f.get("nextAction"),
                    "videoUrl": vid_url,
                    "url": store.frame_url(bid, s["id"], f["file"]),
                    "thumbUrl": store.frame_url(bid, s["id"], f["thumb"]),
                    "w": f.get("w"), "h": f.get("h"), "createdAt": s.get("createdAt"),
                })
    out.sort(key=lambda x: (x["createdAt"] or "", x["idx"]), reverse=True)
    return out


def _store_screenshots(category=None, bid_filter=None, country_filter=None, q_text=None, top_n=None):
    """汇总全库 App Store 官方宣传图（支持按品类、关键词、地区快照与首图裁剪）。"""
    kw = (q_text or "").strip().lower()
    cat_f = (category or "").strip().lower()
    c_filter = (country_filter or "").strip().lower()
    items = []

    for bid in store.list_app_ids():
        if bid_filter and bid != bid_filter:
            continue
        app = store.get_app(bid) or {}
        if not app:
            continue
        app_name = app.get("name") or bid
        cat = app.get("category") or ""
        if cat_f and cat.lower() != cat_f:
            continue

        cur_c = (app.get("storeCountry") or "us").lower()
        snaps = dict(app.get("storeSnapshots") or {})
        if cur_c and cur_c not in snaps and app.get("storeScreenshots"):
            snaps[cur_c] = {
                "country": cur_c,
                "name": app_name,
                "subtitle": app.get("subtitle") or "",
                "currency": app.get("currency") or "",
                "rating": app.get("rating"),
                "ratingCount": app.get("ratingCount") or 0,
                "iapMin": app.get("iapMin"),
                "iapMax": app.get("iapMax"),
                "storeScreenshots": app.get("storeScreenshots") or [],
            }

        icon_url = "/data/apps/%s/icon.jpg" % store.safe_id(bid) if os.path.exists(
            os.path.join(store.app_dir(bid), "icon.jpg")) else (app.get("iconUrl") or "")
        pr_sum = pricing.pricing_summary(app)
        rpd = store.compute_rpd(app)

        entries = []
        if c_filter == "all":
            order = ([cur_c] if cur_c in snaps else []) + sorted(k for k in snaps if k != cur_c)
            for k in order:
                entries.append((k, snaps[k]))
        elif c_filter:
            if c_filter in snaps:
                entries.append((c_filter, snaps[c_filter]))
        else:
            primary_snap = snaps.get(cur_c) or {
                "country": cur_c,
                "name": app_name,
                "subtitle": app.get("subtitle") or "",
                "currency": app.get("currency") or "",
                "rating": app.get("rating"),
                "ratingCount": app.get("ratingCount") or 0,
                "iapMin": app.get("iapMin"),
                "iapMax": app.get("iapMax"),
                "storeScreenshots": app.get("storeScreenshots") or [],
            }
            entries.append((cur_c, primary_snap))

        for cty, sn in entries:
            raw_shots = list(sn.get("storeScreenshots") or [])
            if not raw_shots:
                continue
            disp_name = sn.get("name") or app_name
            disp_sub = sn.get("subtitle") if sn.get("subtitle") is not None else (app.get("subtitle") or "")
            if kw:
                hay = " ".join((disp_name, disp_sub, app.get("developer") or "", bid, cat, cty)).lower()
                if kw not in hay:
                    continue
            sliced = raw_shots[:top_n] if (top_n and top_n > 0) else raw_shots
            items.append({
                "bundleId": bid,
                "appName": disp_name,
                "subtitle": disp_sub,
                "developer": app.get("developer") or "",
                "category": cat,
                "iconUrl": icon_url,
                "country": cty,
                "rating": sn.get("rating") if sn.get("rating") is not None else app.get("rating"),
                "ratingCount": sn.get("ratingCount") if sn.get("ratingCount") is not None else (app.get("ratingCount") or 0),
                "rpd": rpd,
                "estRevenue": app.get("estRevenue"),
                "iapMin": sn.get("iapMin") if sn.get("iapMin") is not None else app.get("iapMin"),
                "iapMax": sn.get("iapMax") if sn.get("iapMax") is not None else app.get("iapMax"),
                "currency": sn.get("currency") or app.get("currency") or "",
                "pricingSummary": pr_sum,
                "totalShots": len(raw_shots),
                "screenshots": [{"index": i + 1, "url": u} for i, u in enumerate(sliced)],
                "addedAt": app.get("addedAt") or "",
            })

    items.sort(key=lambda x: (x.get("ratingCount") or 0, x.get("addedAt") or ""), reverse=True)
    return items


def _publishers():
    """按 App Store developerId（或开发者名）聚合本地资料库的发行商与产品矩阵摘要。"""
    groups = {}
    for bid in store.list_app_ids():
        app = store.get_app(bid)
        if not app:
            continue
        sessions = store.list_sessions(bid)
        screen_count = sum(
            1 for s in sessions for f in (s.get("frames") or []) if not f.get("hidden")
        )
        icon_url = (
            "/data/apps/%s/icon.jpg" % store.safe_id(bid)
            if os.path.exists(os.path.join(store.app_dir(bid), "icon.jpg"))
            else app.get("iconUrl")
        )
        rpd = store.compute_rpd(app)
        dev_id = str(app.get("developerId") or "").strip()
        dev_name = (app.get("developer") or "").strip() or "未知发行商"
        key = ("id:" + dev_id) if dev_id else ("name:" + dev_name.lower())
        g = groups.setdefault(key, {
            "developerKey": key,
            "developerId": dev_id or None,
            "developer": dev_name,
            "storeCountry": app.get("storeCountry") or "us",
            "categories": [],
            "totalRatingCount": 0,
            "ratingSum": 0.0,
            "ratedCount": 0,
            "totalScreens": 0,
            "knownPortfolioCount": 0,
            "apps": [],
        })
        cat = app.get("category") or ""
        if cat and cat not in g["categories"]:
            g["categories"].append(cat)
        rc = int(app.get("ratingCount") or 0)
        g["totalRatingCount"] += rc
        if app.get("rating"):
            g["ratingSum"] += float(app["rating"])
            g["ratedCount"] += 1
        g["totalScreens"] += int(screen_count)
        known_cnt = len(app.get("developerAppIds") or [])
        if known_cnt:
            g["knownPortfolioCount"] = max(g["knownPortfolioCount"], known_cnt + 1)
        g["apps"].append({
            "bundleId": bid,
            "name": app.get("name") or bid,
            "iconUrl": icon_url or "",
            "category": cat,
            "platform": app.get("platform") or "ios",
            "storeCountry": app.get("storeCountry") or "",
            "rating": app.get("rating"),
            "ratingCount": rc,
            "iapMin": app.get("iapMin"),
            "iapMax": app.get("iapMax"),
            "currency": app.get("currency") or "",
            "screenCount": screen_count,
            "estRevenue": app.get("estRevenue"),
            "rpd": rpd,
        })

    out = []
    for g in groups.values():
        g["apps"].sort(key=lambda x: (x.get("ratingCount") or 0, x.get("screenCount") or 0), reverse=True)
        out.append({
            "developerKey": g["developerKey"],
            "developerId": g["developerId"],
            "developer": g["developer"],
            "storeCountry": g["storeCountry"],
            "categories": g["categories"],
            "appCount": len(g["apps"]),
            "knownPortfolioCount": max(len(g["apps"]), g["knownPortfolioCount"]),
            "totalRatingCount": g["totalRatingCount"],
            "avgRating": round(g["ratingSum"] / g["ratedCount"], 2) if g["ratedCount"] else None,
            "totalScreens": g["totalScreens"],
            "apps": g["apps"],
        })
    out.sort(key=lambda x: (x["appCount"], x["knownPortfolioCount"], x["totalRatingCount"]), reverse=True)
    return out


def _developer_portfolio(dev_id, country="us"):
    c = (country or "us").strip().lower()
    key = (str(dev_id), c)
    with _cache_lock:
        t, val = _cache["portfolio"].get(key, (0, None))
        if val is not None and time.time() - t < 600:
            data = val
        else:
            data = appstore.fetch_developer_portfolio(dev_id, country=c)
            _cache["portfolio"][key] = (time.time(), data)
    in_lib = set(store.list_app_ids())
    apps = [dict(x, inLibrary=store.safe_id(x["bundleId"]) in in_lib) for x in (data.get("apps") or [])]
    return dict(data, apps=apps)


class Handler(BaseHTTPRequestHandler):
    server_version = "AppResearch/1.2"

    def log_message(self, fmt, *args):
        if args and str(args[1])[:1] in "45":
            try:
                BaseHTTPRequestHandler.log_message(self, fmt, *args)
            except (BrokenPipeError, OSError):
                pass

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _markdown(self, md, filename, download=False):
        data = (md or "").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/markdown; charset=utf-8")
        if download:
            safe_name = store.safe_id(filename) or "download"
            if not safe_name.endswith(".md"):
                safe_name += ".md"
            raw_utf8 = (filename or "download").replace("\r", "").replace("\n", "").replace('"', "_") or "download"
            if not raw_utf8.endswith(".md"):
                raw_utf8 += ".md"
            self.send_header(
                "Content-Disposition",
                'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (safe_name, urllib.parse.quote(raw_utf8)),
            )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _binary(self, data, content_type, filename=None, download=False):
        payload = data or b""
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        if filename:
            safe_name = store.safe_id(filename) or "download"
            raw_utf8 = str(filename).replace("\r", "").replace("\n", "").replace('"', "_") or "download"
            disp = "attachment" if download else "inline"
            self.send_header(
                "Content-Disposition",
                '%s; filename="%s"; filename*=UTF-8\'\'%s' % (disp, safe_name, urllib.parse.quote(raw_utf8)),
            )
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _body(self):
        raw_len = self.headers.get("Content-Length")
        if raw_len is None or str(raw_len).strip() == "":
            return {}
        try:
            n = int(raw_len)
        except (TypeError, ValueError):
            raise BadRequestError("非法的 Content-Length")
        if n < 0 or n > 10 * 1024 * 1024:
            raise BadRequestError("请求体大小超出限制（最大 10MB）")
        if not n:
            return {}
        raw = self.rfile.read(n)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise BadRequestError("无效的 JSON 请求体")
        if not isinstance(data, dict):
            raise BadRequestError("JSON 请求体必须为对象")
        return data

    def _save_upload_tmp(self, suffix):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            raise RuntimeError("上传内容为空")
        fd, tmp_path = tempfile.mkstemp(prefix="appr_up_", suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as out:
                left = n
                while left > 0:
                    chunk = self.rfile.read(min(65536, left))
                    if not chunk:
                        break
                    out.write(chunk)
                    left -= len(chunk)
            return tmp_path
        except Exception:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def _file(self, path, no_cache=False):
        if not os.path.isfile(path):
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        partial = False
        if rng and size > 0:
            m = _RANGE_RE.match(rng.strip())
            if m:
                s_str, e_str = m.group(1), m.group(2)
                if s_str:
                    start = int(s_str)
                    end = min(size - 1, int(e_str)) if e_str else size - 1
                elif e_str:
                    start = max(0, size - int(e_str))
                    end = size - 1
                if start >= size or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.end_headers()
                    return
                partial = True

        length = max(0, end - start + 1)
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        if partial:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store" if no_cache else "max-age=3600")
        self.end_headers()

        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    buf = f.read(min(131072, left))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    left -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _route(self, method):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        try:
            if path.startswith("/api/"):
                return self._api(method, path[5:].strip("/").split("/"), q)
            if method != "GET":
                return self._json({"error": "method"}, 405)
            if path.startswith("/data/"):
                rel_data = path[6:].lstrip("/")
                if not rel_data:
                    return self._json({"error": "forbidden"}, 403)
                base = os.path.realpath(store.DATA_DIR)
                full = os.path.realpath(os.path.join(base, rel_data))
                if os.path.commonpath([base, full]) != base:
                    return self._json({"error": "forbidden"}, 403)
                rel_resolved = os.path.relpath(full, base).replace(os.sep, "/")
                top = rel_resolved.split("/", 1)[0]
                if top not in ("apps", "inbox_pending") and rel_resolved != "live.jpg":
                    return self._json({"error": "forbidden"}, 403)
                return self._file(full, no_cache=path.endswith("live.jpg"))
            rel = path.lstrip("/") or "index.html"
            wbase = os.path.realpath(WEB_DIR)
            full = os.path.realpath(os.path.join(wbase, rel))
            if os.path.commonpath([wbase, full]) != wbase:
                return self._json({"error": "forbidden"}, 403)
            if not os.path.isfile(full):
                full = os.path.join(wbase, "index.html")
            return self._file(full, no_cache=True)
        except (NotFoundError, LookupError) as e:
            return self._json({"error": str(e)}, 404)
        except (BadRequestError, device.DeviceError, RuntimeError, ValueError, KeyError, TypeError) as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            return self._json({"error": "服务器错误：%s" % e}, 500)

    do_GET = lambda self: self._route("GET")
    do_POST = lambda self: self._route("POST")
    do_PATCH = lambda self: self._route("PATCH")
    do_DELETE = lambda self: self._route("DELETE")

    def _api(self, m, p, q):
        # 二进制文件流式上传接口（在解析 JSON body 前优先拦截）
        if m == "POST" and len(p) == 3 and p[0] == "apps" and p[2] == "import-video":
            bid = p[1]
            try:
                fps = float(q.get("fps") or 2.0)
                sens = float(q.get("sensitivity") or 0.02)
            except (TypeError, ValueError):
                raise BadRequestError("无效的视频采样参数 fps/sensitivity")
            ext = os.path.splitext(q.get("filename") or ".mp4")[1] or ".mp4"
            tmp = self._save_upload_tmp(ext)
            try:
                sess = capture.import_video_session(
                    bid, tmp, ext=ext, name=q.get("name", ""),
                    fps=fps,
                    sensitivity=sens,
                    crop_bezel=q.get("crop", "1") != "0",
                    auto_tag=q.get("autoTag", "1") != "0",
                    sub_state=q.get("subState", ""),
                    paired_session_id=q.get("pairedSessionId", ""),
                )
                return self._json({"session": _session_view(bid, sess)})
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

        if m == "POST" and len(p) == 5 and p[0] == "apps" and p[2] == "sessions" and p[4] == "upload-frame":
            bid, sid = p[1], p[3]
            if not store.get_session(bid, sid):
                return self._json({"error": "not found"}, 404)
            try:
                ts = float(q.get("t") or 0.0)
            except (TypeError, ValueError):
                raise BadRequestError("无效的时间戳参数 t")
            ext = os.path.splitext(q.get("filename") or ".png")[1] or ".png"
            tmp = self._save_upload_tmp(ext)
            try:
                frame = capture.import_image_file(
                    bid, sid, tmp,
                    timestamp_sec=ts,
                    crop_bezel=q.get("crop", "1") != "0",
                    auto_tag=q.get("autoTag", "1") != "0",
                )
                if q.get("skipRebuild") != "1":
                    capture.refresh_session_chapters(bid, sid)
                fv = dict(frame)
                fv["url"] = store.frame_url(bid, sid, frame["file"])
                fv["thumbUrl"] = store.frame_url(bid, sid, frame["thumb"])
                return self._json({"frame": fv})
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

        b = self._body() if m in ("POST", "PATCH") else {}

        if p == ["meta"]:
            return self._json({
                "tags": store.TAGS,
                "chapterTypes": chapters.CHAPTER_TYPES,
                "patterns": chapters.PATTERNS,
                "placements": store.PLACEMENTS,
                "journeyNodes": post_paywall.JOURNEY_NODE_SPECS,
                "reviewPainTopics": appstore.REVIEW_PAIN_TOPICS,
                "teardownFields": store.TEARDOWN_FIELDS,
                "cycles": store.CYCLE_CN,
                "languages": store.LANGUAGES,
                "countryDefaultLang": store.COUNTRY_DEFAULT_LANG,
                "storeCountries": appstore.COUNTRY_OPTIONS,
                "chromeAvailable": bool(web2app.find_chrome_binary()),
                "watchConfig": watch_inbox.get_config(),
            })

        # 设备控制（真机 / 本机 Mac / 模拟器）
        if p == ["devices"]:
            return self._json({"devices": _devices(q.get("refresh") == "1")})
        if p == ["device", "apps"]:
            udid = q.get("udid") or (device.default_device() or {}).get("udid") or "local-mac"
            kind = q.get("kind")
            apps = _device_apps(udid, q.get("refresh") == "1", kind=kind)
            lib_apps = {}
            for cur_bid in store.list_app_ids():
                cur_app = store.get_app(cur_bid)
                if cur_app:
                    lib_apps[store.safe_id(cur_bid)] = cur_app
            for a in apps:
                la = lib_apps.get(store.safe_id(a["bundleId"]))
                a["inLibrary"] = la is not None
                if la:
                    a["storeCountry"] = la.get("storeCountry") or ""
                    a["targetLanguage"] = la.get("targetLanguage") or ""
            return self._json({"udid": udid, "kind": device.infer_kind(udid, kind), "apps": apps})
        if p == ["device", "boot"] and m == "POST":
            sim = device.boot_simulator(b["udid"])
            return self._json({"ok": True, "simulator": sim})
        if p == ["device", "open-url"] and m == "POST":
            device.sim_open_url(b["udid"], b["url"])
            return self._json({"ok": True})
        if p == ["device", "mac-appstore"] and m == "POST":
            device.open_mac_app_store(b["trackId"])
            return self._json({"ok": True})
        if p == ["device", "mac-permission"]:
            return self._json({
                "granted": device.mac_screen_permission(request=(m == "POST")),
                "axGranted": device.mac_ax_permission(request=False),
                "hostApp": device.detect_host_app(),
            })
        if p == ["device", "mac-ax-permission"] and m == "POST":
            return self._json({
                "axGranted": device.mac_ax_permission(request=True),
                "hostApp": device.detect_host_app(),
            })
        if p == ["device", "open-screen-capture-settings"] and m == "POST":
            return self._json(device.open_screen_capture_settings())
        if p == ["device", "relaunch-in-terminal"] and m == "POST":
            return self._json(device.relaunch_in_terminal())
        if p == ["device", "open-accessibility-settings"] and m == "POST":
            return self._json(device.open_accessibility_settings())
        if p == ["device", "open-subscriptions"] and m == "POST":
            return self._json(device.open_apple_subscriptions())
        if p == ["device", "wda-status"] and m == "GET":
            return self._json(wda_driver.wda_status(base_url=q.get("url") or None))
        if p == ["device", "wda-forward"] and m == "POST":
            return self._json(wda_driver.start_wda_forward(udid=b.get("udid") or None, local_port=b.get("port") or None))
        if p == ["device", "launch"] and m == "POST":
            device.launch_for(b["udid"], b.get("kind"), b["bundleId"],
                              terminate_existing=b.get("terminate", True), url=b.get("url"),
                              language=b.get("language"))
            return self._json({"ok": True})
        if p == ["device", "appstore"] and m == "POST":
            if b.get("kind") == "mac" or b.get("udid") == "local-mac":
                device.open_mac_app_store(b["trackId"])
            else:
                device.open_app_store(b["udid"], b["trackId"])
            return self._json({"ok": True})
        if p == ["device", "screenshot"] and m == "POST":
            if not b.get("udid"):
                raise BadRequestError("缺少设备 udid")
            path = os.path.join(store.DATA_DIR, "live.jpg")
            os.makedirs(store.DATA_DIR, exist_ok=True)
            tmp = path + ".png"
            kind = device.infer_kind(b["udid"], b.get("kind"))
            try:
                device.screenshot_for(b["udid"], kind, tmp, bundle_id=b.get("bundleId"))
                from PIL import Image
                with Image.open(tmp) as raw_img:
                    cropped = capture.crop_device_bezel(raw_img) if kind == "physical" else raw_img
                    img = cropped.convert("RGB")
                img.thumbnail((640, 1200))
                img.save(path, quality=76)
            finally:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass
            return self._json({"url": "/data/live.jpg?t=%d" % (time.time() * 1000)})

        # App Store 搜索
        if p == ["search"]:
            res = appstore.search(q.get("q", ""), q.get("country", "cn"),
                                  platform=q.get("platform", "ios"))
            in_lib = set(store.list_app_ids())
            for it in res:
                bid_it = it.get("bundleId") or ""
                it["inLibrary"] = bool(bid_it and store.safe_id(bid_it) in in_lib)
            return self._json({"results": res})

        # 资料库
        if p == ["apps"] and m == "GET":
            all_trials = store.list_trials()
            apps = [a for a in (_app_summary(bid, trials=all_trials) for bid in store.list_app_ids()) if a]
            return self._json({"apps": apps})
        if p == ["apps"] and m == "POST":
            raw_input = (b.get("input") or b.get("url") or "").strip()
            bid_arg = b.get("bundleId")
            tid_arg = b.get("trackId")
            c_arg = b.get("country")
            plat_arg = b.get("platform")
            if raw_input and not bid_arg and not tid_arg:
                parsed_in = appstore.parse_store_input(raw_input)
                if parsed_in["kind"] == "track":
                    tid_arg = parsed_in["trackId"]
                    c_arg = c_arg or parsed_in.get("country")
                    plat_arg = plat_arg or parsed_in.get("platform")
                elif parsed_in["kind"] == "bundle":
                    bid_arg = parsed_in["bundleId"]
                elif parsed_in["kind"] == "developer":
                    raise BadRequestError("请输入具体应用链接或 Bundle ID（开发者主页链接请在搜索栏或发行商矩阵展开入库）")
                else:
                    hits = appstore.search(raw_input, c_arg or "us", limit=1, platform=plat_arg or "ios")
                    if not hits:
                        raise NotFoundError("App Store 中找不到该应用")
                    tid_arg = hits[0].get("trackId")
                    c_arg = c_arg or hits[0].get("country")
            countries = [c_arg] + appstore.DEFAULT_COUNTRIES if c_arg else None
            app = appstore.build_app(bundle_id=bid_arg, track_id=tid_arg,
                                     fallback_name=b.get("name"), countries=countries,
                                     platform=plat_arg,
                                     target_language=b.get("targetLanguage"))
            return self._json({"app": app})
        if p == ["apps", "batch-import"] and m == "POST":
            raw_items = b.get("items") if isinstance(b.get("items"), list) else (b.get("text") or "")
            if not raw_items or (isinstance(raw_items, str) and not raw_items.strip()):
                raise BadRequestError("请提供要批量导入的 App Store 链接、App ID 或 Bundle ID")
            rep = appstore.batch_import_apps(
                raw_items,
                default_country=b.get("country") or "us",
                platform=b.get("platform") or "ios",
                refresh_existing=bool(b.get("refreshExisting", False)),
            )
            all_trials = store.list_trials()
            apps = [a for a in (_app_summary(x, trials=all_trials) for x in store.list_app_ids()) if a]
            rep["apps"] = apps
            return self._json(rep)
        if p == ["apps", "batch-revenue"] and m == "POST":
            res = store.batch_update_revenue(b.get("items") or [])
            all_trials = store.list_trials()
            apps = [a for a in (_app_summary(x, trials=all_trials) for x in store.list_app_ids()) if a]
            return self._json({"updated": res["updated"], "results": res["results"], "apps": apps})
        if p == ["apps", "refresh-all"] and m == "POST":
            targets = []
            for cur_bid in store.list_app_ids():
                cur = store.get_app(cur_bid) or {}
                if cur.get("platform") == "web" or (cur.get("inStore") is False and not cur.get("trackId")):
                    continue
                targets.append(cur)

            updated = 0
            unchanged = 0
            failed = []
            changed_apps = []

            def _refresh_one(cur):
                prev_clog = list(cur.get("changeLog") or [])
                prev_top_at = prev_clog[0].get("at") if prev_clog else None
                c = b.get("country") or cur.get("storeCountry") or "us"
                countries = [c] + appstore.DEFAULT_COUNTRIES
                new_app = appstore.build_app(
                    bundle_id=cur["bundleId"], track_id=cur.get("trackId"),
                    fallback_name=cur.get("name"), countries=countries,
                    platform=cur.get("platform"),
                )
                return cur, prev_clog, prev_top_at, new_app

            if targets:
                with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(targets))) as pool:
                    futs = {pool.submit(_refresh_one, cur): cur for cur in targets}
                    for fut in concurrent.futures.as_completed(futs):
                        cur = futs[fut]
                        try:
                            _, prev_clog, prev_top_at, new_app = fut.result()
                            updated += 1
                            new_clog = list((new_app or {}).get("changeLog") or [])
                            if new_clog and (len(new_clog) > len(prev_clog) or new_clog[0].get("at") != prev_top_at):
                                changed_apps.append({
                                    "bundleId": cur["bundleId"],
                                    "name": (new_app or cur).get("name") or cur["bundleId"],
                                    "changes": new_clog[0].get("changes") or [],
                                })
                            else:
                                unchanged += 1
                        except Exception as exc:
                            failed.append({
                                "bundleId": cur.get("bundleId") or "",
                                "name": cur.get("name") or cur.get("bundleId") or "",
                                "error": str(exc),
                            })
            all_trials = store.list_trials()
            apps = [a for a in (_app_summary(x, trials=all_trials) for x in store.list_app_ids()) if a]
            return self._json({
                "updated": updated,
                "unchanged": unchanged,
                "failed": failed,
                "changedApps": changed_apps,
                "apps": apps,
            })
        if len(p) >= 2 and p[0] == "apps":
            bid = p[1]
            if len(p) == 2:
                if m == "GET":
                    app = store.get_app(bid)
                    if not app:
                        return self._json({"error": "not found"}, 404)
                    app = dict(app)
                    app["summary"] = _app_summary(bid)
                    app["pricing"] = pricing.analyze_app_pricing(app)
                    app["sessions"] = [_session_view(bid, s) for s in store.list_sessions(bid)]
                    return self._json({"app": app})
                if m == "PATCH":
                    updated_app = store.update_app(bid, b)
                    if not updated_app:
                        return self._json({"error": "not found"}, 404)
                    return self._json({"app": updated_app, "summary": _app_summary(bid)})
                if m == "DELETE":
                    if (capturer.state.get("running") and capturer.state.get("bundleId") == bid) or (
                        web2app.web_capturer.state.get("running") and web2app.web_capturer.state.get("bundleId") == bid
                    ):
                        raise BadRequestError("该 App 正在采集中，请先停止采集后再删除")
                    if not store.delete_app(bid):
                        return self._json({"error": "not found"}, 404)
                    if not capturer.state.get("running") and (
                        capturer.state.get("bundleId") == bid
                        or (capturer.state.get("handoff") or {}).get("bundleId") == bid
                    ):
                        capturer.state = capturer._idle_state()
                    if not web2app.web_capturer.state.get("running") and web2app.web_capturer.state.get("bundleId") == bid:
                        web2app.web_capturer.state = web2app.web_capturer._idle_state()
                    return self._json({"ok": True})
            if p[2:] == ["refresh"] and m == "POST":
                c = b.get("country")
                if b.get("useCache") and c:
                    return self._json({"app": appstore.switch_app_snapshot(bid, c)})
                cur = store.get_app(bid) or {}
                countries = [c] + appstore.DEFAULT_COUNTRIES if c else None
                return self._json({"app": appstore.build_app(
                    bundle_id=bid, track_id=cur.get("trackId"), fallback_name=cur.get("name"),
                    countries=countries, platform=cur.get("platform"),
                    target_language=b.get("targetLanguage"),
                )})
            if p[2:] == ["snapshots", "fetch"] and m == "POST":
                updated_app, rep = appstore.fetch_multi_country_snapshots(
                    bid, countries=b.get("countries"), refresh=bool(b.get("refresh", False)),
                )
                return self._json({
                    "app": updated_app,
                    "pricing": pricing.analyze_app_pricing(updated_app),
                    "report": rep,
                })
            if p[2:] == ["related"] and m == "GET":
                app = store.get_app(bid)
                if not app:
                    return self._json({"error": "not found"}, 404)
                return self._json(_related_apps(app))
            if p[2:] == ["reviews"] and m == "GET":
                if not store.get_app(bid):
                    return self._json({"error": "not found"}, 404)
                c_q = (q.get("country") or "").strip().lower() or None
                rev = store.get_reviews(bid, country=c_q)
                return self._json({"reviews": rev, "cachedCountries": store.list_review_countries(bid)})
            if p[2:] == ["reviews", "fetch"] and m == "POST":
                app = store.get_app(bid)
                if not app:
                    return self._json({"error": "not found"}, 404)
                tid = app.get("trackId")
                if not tid:
                    return self._json({"error": "该应用缺少 App Store ID (trackId)，无法抓取评论"}, 400)
                c = (b.get("country") or app.get("storeCountry") or "us").lower()
                pages = max(1, min(5, int(b.get("pages") or 3)))
                sort_by = (b.get("sortBy") or "mostrecent").strip().lower()
                rev_data = appstore.fetch_reviews(tid, country=c, max_pages=pages, sort_by=sort_by)
                saved_rev = store.save_reviews(bid, rev_data)
                return self._json({"reviews": saved_rev, "cachedCountries": store.list_review_countries(bid)})
            if p[2:] == ["reocr"] and m == "POST":
                return self._json({"updated": capture.reocr_app(bid)})
            if p[2:] == ["export.md"] and m == "GET":
                md = store.export_app_markdown(bid)
                if md is None:
                    return self._json({"error": "not found"}, 404)
                return self._markdown(md, bid, download=(q.get("download") == "1"))
            if p[2:] == ["sessions", "diff"] and m == "GET":
                app = store.get_app(bid)
                if not app:
                    return self._json({"error": "not found"}, 404)
                sid_a = (q.get("a") or "").strip()
                sid_b = (q.get("b") or "").strip()
                if not sid_a or not sid_b:
                    return self._json({"error": "缺少对比流程 ID 参数 a 与 b"}, 400)
                raw_a = store.get_session(bid, sid_a)
                raw_b = store.get_session(bid, sid_b)
                if not raw_a or not raw_b:
                    return self._json({"error": "指定流程不存在"}, 404)
                diff_res = chapters.diff_sessions(raw_a, raw_b)
                return self._json({
                    "bundleId": bid,
                    "appName": app.get("name") or bid,
                    "diff": diff_res,
                    "sessionAView": _session_view(bid, raw_a),
                    "sessionBView": _session_view(bid, raw_b),
                })
            if p[2:] == ["design-tokens"] and m == "GET":
                if not store.get_app(bid):
                    return self._json({"error": "not found"}, 404)
                return self._json(design_guard.extract_app_design_tokens(bid))
            if p[2:] == ["readiness"] and m == "GET":
                if not store.get_app(bid):
                    return self._json({"error": "not found"}, 404)
                return self._json(post_paywall.evaluate_app_readiness(bid))
            if p[2:] == ["journey"] and m == "GET":
                if not store.get_app(bid):
                    return self._json({"error": "not found"}, 404)
                return self._json(post_paywall.build_app_journey(bid))
            if p[2:] == ["teardown-brief"] and m == "GET":
                if not store.get_app(bid):
                    return self._json({"error": "not found"}, 404)
                return self._json(teardown_engine.build_app_teardown_brief(bid))
            if p[2:] == ["free-vs-trial"] and m == "GET":
                if not store.get_app(bid):
                    return self._json({"error": "not found"}, 404)
                return self._json(post_paywall.compare_free_vs_trial(
                    bid,
                    free_session=(q.get("free") or None),
                    trial_session=(q.get("trial") or None),
                ))
            if p[2:] == ["sessions"] and m == "POST":
                if not store.get_app(bid):
                    raise NotFoundError("请先把该 App 加入资料库")
                sess = store.create_session(bid, b.get("name") or "截图导入",
                                            device="images", device_name="截图导入",
                                            device_kind="images", source="images",
                                            language=b.get("language", ""),
                                            sub_state=b.get("subState", ""),
                                            paired_session_id=b.get("pairedSessionId", ""))
                return self._json({"session": _session_view(bid, sess)})
            if len(p) >= 4 and p[2] == "sessions":
                sid = p[3]
                if len(p) == 4:
                    if m == "PATCH":
                        updated_sess = store.update_session(bid, sid, b)
                        if not updated_sess:
                            return self._json({"error": "not found"}, 404)
                        return self._json({"session": _session_view(bid, updated_sess)})
                    if m == "DELETE":
                        if (capturer.state.get("running") and capturer.state.get("bundleId") == bid and capturer.state.get("sessionId") == sid) or (
                            web2app.web_capturer.state.get("running") and web2app.web_capturer.state.get("bundleId") == bid and web2app.web_capturer.state.get("sessionId") == sid
                        ):
                            raise BadRequestError("该会话正在采集中，请先停止采集后再删除")
                        if not store.delete_session(bid, sid):
                            return self._json({"error": "not found"}, 404)
                        if not capturer.state.get("running") and capturer.state.get("bundleId") == bid and (
                            capturer.state.get("sessionId") == sid
                            or (capturer.state.get("handoff") or {}).get("sessionId") == sid
                        ):
                            capturer.state = capturer._idle_state()
                        if not web2app.web_capturer.state.get("running") and web2app.web_capturer.state.get("bundleId") == bid and (
                            web2app.web_capturer.state.get("sessionId") == sid
                            or (web2app.web_capturer.state.get("handoff") or {}).get("sessionId") == sid
                        ):
                            web2app.web_capturer.state = web2app.web_capturer._idle_state()
                        return self._json({"ok": True})
                if p[4:] == ["ux-analysis"] and m == "GET":
                    cur = store.get_session(bid, sid)
                    if not cur:
                        return self._json({"error": "not found"}, 404)
                    deep = (q.get("deep") == "1")
                    return self._json(ux_reverse.analyze_session_ux(bid, cur, deep_video=deep, persist=deep))
                if p[4:] == ["post-paywall"] and m == "GET":
                    cur = store.get_session(bid, sid)
                    if not cur:
                        return self._json({"error": "not found"}, 404)
                    return self._json(post_paywall.analyze_post_paywall_session(cur, app=store.get_app(bid)))
                if p[4:] == ["dedupe"] and m == "POST":
                    if not store.get_session(bid, sid):
                        return self._json({"error": "not found"}, 404)
                    res = capture.dedupe_session(bid, sid, synthesize_video=bool(b.get("synthesizeVideo", True)))
                    res["session"] = _session_view(bid, res["session"])
                    return self._json(res)
                if p[4:] == ["export.zip"] and m == "GET":
                    if not store.get_session(bid, sid):
                        return self._json({"error": "not found"}, 404)
                    z_bytes, fname = exporter.build_session_zip(bid, sid, chapter_id=(q.get("chapter_id") or None))
                    return self._binary(z_bytes, "application/zip", filename=fname, download=True)
                if p[4:] == ["flowboard.png"] and m == "GET":
                    if not store.get_session(bid, sid):
                        return self._json({"error": "not found"}, 404)
                    png_bytes, fname = exporter.render_session_flowboard_png(bid, sid, chapter_id=(q.get("chapter_id") or None))
                    return self._binary(png_bytes, "image/png", filename=fname, download=(q.get("download") == "1"))
                if p[4:] == ["report.html"] and m == "GET":
                    if not store.get_session(bid, sid):
                        return self._json({"error": "not found"}, 404)
                    html_bytes, fname = exporter.render_session_html_report(bid, sid, chapter_id=(q.get("chapter_id") or None))
                    return self._binary(html_bytes, "text/html; charset=utf-8", filename=fname, download=(q.get("download") == "1"))
                if p[4:] == ["telemetry"] and m == "GET":
                    cur = store.get_session(bid, sid)
                    if not cur:
                        return self._json({"error": "not found"}, 404)
                    tpath = os.path.join(store.sessions_dir(bid), sid, "telemetry.json")
                    if os.path.isfile(tpath):
                        with open(tpath, "r", encoding="utf-8") as tf:
                            return self._json(json.load(tf))
                    if cur.get("telemetrySummary"):
                        return self._json(cur["telemetrySummary"])
                    return self._json(telemetry.align_telemetry_to_chapters([], cur))
                if p[4:] == ["design.md"] and m == "GET":
                    if not store.get_session(bid, sid):
                        return self._json({"error": "not found"}, 404)
                    md, fname = exporter.render_session_design_md(bid, sid)
                    return self._markdown(md, fname, download=(q.get("download") == "1"))
                if p[4:] == ["insights"] and m == "GET":
                    cur = store.get_session(bid, sid)
                    if not cur:
                        return self._json({"error": "not found"}, 404)
                    rev_data = store.get_reviews(bid) or []
                    pain_map = insights.map_reviews_to_chapters(rev_data, cur)
                    try:
                        tk = design_guard.extract_app_design_tokens(bid)
                    except Exception:
                        tk = None
                    return self._json({
                        "reviewInsights": pain_map,
                        "designTokens": tk,
                        "telemetry": cur.get("telemetrySummary") or None,
                        "vlmSlowPath": vlm_grounding.vlm_status(),
                    })
                if p[4:] == ["chapters", "rebuild"] and m == "POST":
                    sess = capture.refresh_session_chapters(bid, sid, force_auto=True, retag=bool(b.get("retag", False)))
                    if not sess:
                        return self._json({"error": "not found"}, 404)
                    return self._json({"session": _session_view(bid, sess)})
                if p[4:] == ["chapters", "split"] and m == "POST":
                    if b.get("frameIdx") is None:
                        raise BadRequestError("缺少 frameIdx")
                    fidx = int(b["frameIdx"])
                    with store._lock:
                        cur = store.get_session(bid, sid)
                        if not cur:
                            return self._json({"error": "not found"}, 404)
                        chapters.split_chapter(cur, fidx)
                        store.save_session(bid, cur)
                    return self._json({"session": _session_view(bid, cur)})
                if len(p) == 6 and p[4] == "chapters" and m == "PATCH":
                    cid = p[5]
                    with store._lock:
                        cur = store.get_session(bid, sid)
                        if not cur:
                            return self._json({"error": "not found"}, 404)
                        if not chapters.update_chapter(cur, cid, b):
                            return self._json({"error": "chapter not found"}, 404)
                        store.save_session(bid, cur)
                    return self._json({"session": _session_view(bid, cur)})
                if len(p) == 7 and p[4] == "chapters" and p[6] == "merge-prev" and m == "POST":
                    cid = p[5]
                    with store._lock:
                        cur = store.get_session(bid, sid)
                        if not cur:
                            return self._json({"error": "not found"}, 404)
                        chapters.merge_chapter_with_prev(cur, cid)
                        store.save_session(bid, cur)
                    return self._json({"session": _session_view(bid, cur)})
                if len(p) == 6 and p[4] == "frames":
                    idx = int(p[5])
                    if m == "PATCH":
                        fr = store.update_frame(bid, sid, idx, b)
                        if not fr:
                            return self._json({"error": "not found"}, 404)
                        refreshed = capture.refresh_session_chapters(bid, sid)
                        if refreshed:
                            fr = next((x for x in (refreshed.get("frames") or []) if x.get("idx") == idx), fr)
                        return self._json({"frame": fr})
                    if m == "DELETE":
                        ok = store.delete_frame(bid, sid, idx)
                        if not ok:
                            return self._json({"error": "not found"}, 404)
                        capture.refresh_session_chapters(bid, sid)
                        return self._json({"ok": True})

        if p == ["screens"]:
            return self._json({"screens": _all_screens(
                q.get("tag") or None, q.get("app") or None, q.get("q") or None,
                q.get("device") or None, q.get("lang") or None, q.get("pattern") or None,
            )})
        if p == ["screens", "similar"] and m == "GET":
            lim = int(q.get("limit") or 12)
            kind = (q.get("kind") or "").strip().lower()
            if kind == "aso" or (q.get("url") and not q.get("bundle_id")):
                return self._json(similarity.find_similar_aso_screenshots(
                    q.get("url") or "", limit=lim, allow_fetch=True,
                ))
            return self._json(similarity.find_similar_captured_frames(
                q.get("bundle_id") or "",
                q.get("session_id") or "",
                int(q.get("idx") or 0),
                limit=lim,
                same_app=(q.get("same_app", "1") != "0"),
            ))
        if p == ["publishers"] and m == "GET":
            return self._json({"publishers": _publishers()})
        if len(p) == 3 and p[0] == "publishers" and p[2] == "portfolio" and m == "GET":
            return self._json(_developer_portfolio(p[1], country=q.get("country") or "us"))
        if p == ["store-screenshots"] and m == "GET":
            top_n = int(q["top_n"]) if (q.get("top_n") or "").isdigit() else None
            return self._json({"items": _store_screenshots(
                category=q.get("category") or None,
                bid_filter=q.get("app") or None,
                country_filter=q.get("country") or None,
                q_text=q.get("q") or None,
                top_n=top_n,
            )})

        # 专题灵感收藏板 (Collections)
        if p == ["collections"] and m == "GET":
            return self._json({"collections": [_enrich_collection(c) for c in store.list_collections()]})
        if p == ["collections"] and m == "POST":
            col = store.create_collection(b.get("name"), b.get("desc", ""))
            return self._json({"collection": _enrich_collection(col)})
        if len(p) >= 2 and p[0] == "collections":
            cid = p[1]
            if len(p) == 2:
                if m == "PATCH":
                    col = store.update_collection(cid, b)
                    if not col:
                        return self._json({"error": "not found"}, 404)
                    return self._json({"collection": _enrich_collection(col)})
                if m == "DELETE":
                    if not store.delete_collection(cid):
                        return self._json({"error": "not found"}, 404)
                    return self._json({"ok": True})
            if p[2:] == ["export.md"] and m == "GET":
                md = store.export_collection_markdown(cid)
                if md is None:
                    return self._json({"error": "not found"}, 404)
                return self._markdown(md, cid, download=(q.get("download") == "1"))
            if p[2:] == ["export.zip"] and m == "GET":
                z_bytes, fname = exporter.build_collection_zip(cid)
                return self._binary(z_bytes, "application/zip", filename=fname, download=True)
            if p[2:] == ["items"] and m == "POST":
                col, added = store.add_collection_item(cid, b)
                if col is None:
                    return self._json({"error": "not found"}, 404)
                return self._json({"collection": _enrich_collection(col), "added": added})
            if len(p) == 4 and p[2] == "items" and m == "DELETE":
                col = store.remove_collection_item(cid, p[3])
                if col is None:
                    return self._json({"error": "not found"}, 404)
                return self._json({"collection": _enrich_collection(col)})

        # IAP 免费试用防忘取消台账
        if p == ["trials"] and m == "GET":
            items = store.list_trials()
            for x in items:
                bid = x.get("bundleId")
                if bid and os.path.exists(os.path.join(store.app_dir(bid), "icon.jpg")):
                    x["iconUrl"] = "/data/apps/%s/icon.jpg" % store.safe_id(bid)
                elif bid:
                    app = store.get_app(bid) or {}
                    x["iconUrl"] = app.get("iconUrl") or ""
            return self._json({"trials": items, "summary": store.trials_summary()})
        if p == ["trials"] and m == "POST":
            item = store.add_trial(b)
            return self._json({"trial": item, "summary": store.trials_summary()})
        if len(p) >= 2 and p[0] == "trials":
            tid = p[1]
            if len(p) == 3 and p[2] == "reminder.ics" and m == "GET":
                tr = store.get_trial(tid)
                if not tr:
                    return self._json({"error": "not found"}, 404)
                ics_txt = store.build_trial_ics(tr)
                return self._binary(
                    ics_txt.encode("utf-8"),
                    "text/calendar; charset=utf-8",
                    filename="trial-cancel-%s.ics" % store.safe_id(tr.get("bundleId") or tid),
                    download=True,
                )
            if len(p) == 3 and p[2] == "mac-reminder" and m == "POST":
                tr = store.get_trial(tid)
                if not tr:
                    return self._json({"error": "not found"}, 404)
                res = device.create_mac_trial_reminder(tr)
                if res.get("method") == "reminders":
                    updated_tr = store.update_trial(tid, {"reminderAdded": True}) or tr
                else:
                    updated_tr = tr
                return self._json({"ok": True, "result": res, "trial": updated_tr, "summary": store.trials_summary()})
            if len(p) == 2 and m == "PATCH":
                item = store.update_trial(tid, b)
                if not item:
                    return self._json({"error": "not found"}, 404)
                return self._json({"trial": item, "summary": store.trials_summary()})
            if len(p) == 2 and m == "DELETE":
                if not store.delete_trial(tid):
                    return self._json({"error": "not found"}, 404)
                return self._json({"ok": True, "summary": store.trials_summary()})

        # 采集控制
        if p == ["capture", "status"]:
            return self._json(capturer.state)
        if p == ["capture", "start"] and m == "POST":
            bid = (b.get("bundleId") or "").strip()
            udid = (b.get("udid") or "").strip()
            if not bid or not udid:
                raise BadRequestError("缺少 bundleId 或 udid")
            paired_sid = (b.get("pairedSessionId") or "").strip()
            if paired_sid and not store.get_session(bid, paired_sid):
                raise NotFoundError("配对会话不存在: %s" % paired_sid)
            if not store.get_app(bid):
                if bid.startswith("web2app."):
                    store.save_app({
                        "bundleId": bid, "name": b.get("name") or bid.replace("web2app.", "Web2App · "),
                        "category": "Web2App Funnel", "platform": "web", "inStore": False,
                        "subtitle": b.get("url") or "", "notes": "",
                    })
                else:
                    countries = [b["country"]] + appstore.DEFAULT_COUNTRIES if b.get("country") else None
                    appstore.build_app(bundle_id=bid, fallback_name=b.get("name"),
                                       countries=countries, platform=b.get("platform"),
                                       target_language=b.get("language") or None)
            sess = capturer.start(
                bid, udid, name=b.get("sessionName", ""),
                launch=b.get("launch", False), sensitivity=float(b.get("sensitivity", 0.02)),
                crop_bezel=b.get("cropBezel", True), auto_tag=b.get("autoTag", True),
                device_kind=b.get("deviceKind"), device_name=b.get("deviceName", ""),
                url=b.get("url") or None, language=b.get("language", ""),
                action_triggered=b.get("actionTriggered", True),
                record_video=b.get("recordVideo", True),
                auto_explore=bool(b.get("autoExplore", (b.get("deviceKind") == "mac" or udid == "local-mac"))),
                max_steps=max(3, min(40, int(b.get("maxSteps") or 20))),
                sub_state=b.get("subState", ""),
                allow_permissions=bool(b.get("allowPermissions", True)),
                paired_session_id=paired_sid,
            )
            return self._json({"session": sess, "state": capturer.state})
        if p == ["capture", "stop"] and m == "POST":
            return self._json(capturer.stop(discard=bool(b.get("discard", False))))
        if p == ["capture", "snap"] and m == "POST":
            cp_payload = b.get("checkpoint") if isinstance(b.get("checkpoint"), dict) else (
                b if any(k in b for k in ("node", "id", "label", "chapterType", "tags", "note")) else None
            )
            cp = capturer.snap(checkpoint=cp_payload)
            return self._json({"ok": True, "pendingCheckpoint": cp})

        # Web2App 落地页直采（Chrome CDP 移动视口）
        if p == ["web2app", "status"] and m == "GET":
            st = dict(web2app.web_capturer.state)
            st["chromeAvailable"] = bool(web2app.find_chrome_binary())
            return self._json(st)
        if p == ["web2app", "start"] and m == "POST":
            sess = web2app.web_capturer.start(
                b.get("url") or "",
                bundle_id=b.get("bundleId") or "",
                session_name=b.get("sessionName") or "",
                sub_state=b.get("subState") or "free",
                sens=float(b.get("sensitivity") or 0.025),
            )
            return self._json({"session": sess, "state": web2app.web_capturer.state})
        if p == ["web2app", "snap"] and m == "POST":
            web2app.web_capturer.snap()
            return self._json({"ok": True})
        if p == ["web2app", "stop"] and m == "POST":
            return self._json(web2app.web_capturer.stop(discard=bool(b.get("discard", False))))
        if p == ["web2app", "probe"] and m == "POST":
            res = web2app.probe_web2app(
                b.get("url") or "",
                bundle_id=b.get("bundleId") or "",
                session_name=b.get("sessionName") or "",
                sub_state=b.get("subState") or "free",
                wait_sec=float(b.get("waitSec") or 1.5),
            )
            bid_res = res["app"]["bundleId"]
            return self._json({
                "app": res["app"],
                "session": _session_view(bid_res, res["session"]),
                "webMeta": res["webMeta"],
            })

        # 变现 Placement 多付费墙矩阵
        if p == ["placements", "matrix"] and m == "GET":
            raw_apps = (q.get("apps") or "").strip()
            bids = [x.strip() for x in raw_apps.split(",") if x.strip()] if raw_apps else None
            return self._json({"matrix": monetization.build_placement_matrix(bundle_ids=bids)})

        # 旧拆解库只读迁移
        if p == ["legacy", "import"] and m == "POST":
            rep = legacy_import.import_legacy_studies(
                legacy_dir=b.get("dir") or None,
                offline=bool(b.get("offline", False)),
                run_ocr_boxes_backfill=bool(b.get("ocrBoxes", True)),
                limit=b.get("limit"),
            )
            return self._json(rep)

        # AirDrop 录屏收件箱 (Watch Folder)
        if p == ["inbox"] and m == "GET":
            return self._json(watch_inbox.get_status())
        if p == ["inbox", "config"] and m == "PATCH":
            cfg = watch_inbox.update_config(b)
            return self._json({"config": cfg, "status": watch_inbox.get_status()})
        if p == ["inbox", "scan"] and m == "POST":
            rep = watch_inbox.scan_once(
                inbox_path=b.get("dir") or None,
                force_bundle_id=b.get("bundleId") or None,
                check_stability=False,
                sub_state=b.get("subState") or "",
                paired_session_id=b.get("pairedSessionId") or "",
            )
            return self._json({"scan": rep, "status": watch_inbox.get_status()})
        if len(p) == 3 and p[0] == "inbox" and p[2] == "assign" and m == "POST":
            res = watch_inbox.assign_pending(
                p[1],
                b.get("bundleId") or "",
                sub_state=b.get("subState") or "",
                paired_session_id=b.get("pairedSessionId") or "",
            )
            return self._json({"ok": True, "bundleId": res["bundleId"], "session": _session_view(res["bundleId"], res["session"]), "status": watch_inbox.get_status()})

        # 立项蓝图 (Blueprints) 与 6 件套规格包导出
        if p == ["blueprints"] and m == "GET":
            return self._json({"blueprints": blueprints.list_blueprints()})
        if p == ["blueprints"] and m == "POST":
            bp = blueprints.upsert_blueprint(b)
            return self._json({"blueprint": bp})
        if len(p) >= 2 and p[0] == "blueprints":
            slug = p[1]
            if len(p) == 2:
                if m == "GET":
                    bp = blueprints.get_blueprint(slug)
                    if not bp:
                        return self._json({"error": "not found"}, 404)
                    return self._json({"blueprint": bp})
                if m == "PATCH":
                    payload = dict(b)
                    payload["slug"] = slug
                    bp = blueprints.upsert_blueprint(payload)
                    return self._json({"blueprint": bp})
                if m == "DELETE":
                    if not blueprints.delete_blueprint(slug):
                        return self._json({"error": "not found"}, 404)
                    return self._json({"ok": True})
            if p[2:] == ["readiness"] and m == "GET":
                if not blueprints.get_blueprint(slug):
                    return self._json({"error": "not found"}, 404)
                return self._json(post_paywall.evaluate_blueprint_readiness(slug))
            if p[2:] == ["export"] and m == "POST":
                if not blueprints.get_blueprint(slug):
                    return self._json({"error": "not found"}, 404)
                sync_slug = (b.get("syncToRepoSlug") or "").strip() or None
                res = blueprints.export_blueprint_specs(slug, sync_to_repo_slug=sync_slug)
                return self._json(res)
            if p[2:] == ["export.zip"] and m == "GET":
                if not blueprints.get_blueprint(slug):
                    return self._json({"error": "not found"}, 404)
                z_bytes, fname = blueprints.build_blueprint_zip(slug)
                return self._binary(z_bytes, "application/zip", filename=fname, download=True)

        # Apple 4.3 视觉防撞脸门禁查重
        if p == ["guard", "43-check"] and m == "POST":
            bp_slug = (b.get("blueprintSlug") or b.get("blueprint_slug") or "").strip() or None
            img_path = (b.get("imagePath") or b.get("image_path") or "").strip() or None
            bid_ref = (b.get("bundleId") or b.get("bundle_id") or "").strip()
            sid_ref = (b.get("sessionId") or b.get("session_id") or "").strip()
            idx_ref = b.get("idx")
            frame_ref = (bid_ref, sid_ref, int(idx_ref)) if (bid_ref and sid_ref and idx_ref is not None) else None
            lim = int(b.get("limit") or 5)
            return self._json(design_guard.audit_43_visual_similarity(
                image_path=img_path,
                frame_ref=frame_ref,
                blueprint_slug=bp_slug,
                limit=lim,
            ))

        return self._json({"error": "unknown api"}, 404)


def _reload_trigger_path():
    return os.path.join(store.DATA_DIR, ".reload_trigger")


def _should_trigger_reload(trigger_path, initial_mtime):
    """检测 data/.reload_trigger 是否在服务启动后被更新，且当前无进行中的录制。"""
    try:
        mtime = os.path.getmtime(trigger_path)
    except OSError:
        return False
    if mtime <= initial_mtime:
        return False
    if capturer.state.get("running") or web2app.web_capturer.state.get("running"):
        return False
    return True


def _safe_print(msg):
    try:
        print(msg, flush=True)
    except (BrokenPipeError, OSError):
        pass


def serve(host="127.0.0.1", port=8765):
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    os.makedirs(store.APPS_DIR, exist_ok=True)
    threading.Thread(target=_refresh_devices_bg, daemon=True).start()
    watch_inbox.watcher.start_if_enabled()
    httpd = ReusableHTTPServer((host, port), Handler)
    trigger_path = _reload_trigger_path()
    try:
        init_mtime = os.path.getmtime(trigger_path)
    except OSError:
        init_mtime = 0.0
    restart_flag = [False]
    stop_watch = threading.Event()

    def _reload_watcher():
        while not stop_watch.wait(1.0):
            if _should_trigger_reload(trigger_path, init_mtime):
                restart_flag[0] = True
                _safe_print("检测到热重启信号（.reload_trigger），正在平滑重启服务…")
                httpd.shutdown()
                break

    threading.Thread(target=_reload_watcher, daemon=True).start()
    _safe_print("App 拆解库已启动： http://%s:%d" % (host, port))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_watch.set()
        watch_inbox.watcher.stop()
        capturer.stop()
        web2app.web_capturer.stop()
        wda_driver.stop_wda_forward()
        httpd.server_close()
    if restart_flag[0]:
        os.execv(sys.executable, [sys.executable] + sys.argv)
