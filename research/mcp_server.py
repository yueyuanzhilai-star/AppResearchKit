"""App 拆解库本地 MCP Server v2.2.0（JSON-RPC 2.0 over Stdio，Python 3.9 纯标准库实现）。

提供 23 个本地只读研究工具 + 6 个白名单受控写回工具（仅新增/更新，永久禁用删除与主动外网请求），
所有写回操作（含失败路径）均落盘至 data/mcp_audit.jsonl 审计日志；只读调用零磁盘写入。
"""
import json
import os
import sys
import urllib.parse

from . import appstore, blueprints, capture, chapters, design_guard, monetization, post_paywall, pricing, similarity, store, ux_reverse

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "app-research-workbench", "version": "2.2.0"}


def _write_audit(tool, target, summary, ok=True):
    try:
        path = store.mcp_audit_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rec = {
            "at": store.now_iso(),
            "tool": tool,
            "target": str(target or ""),
            "ok": bool(ok),
            "summary": str(summary or "")[:300],
        }
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _log(msg):
    sys.stderr.write("[app-research-mcp] %s\n" % msg)
    sys.stderr.flush()


def _send(obj):
    line = json.dumps(obj, ensure_ascii=False)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _send_result(req_id, result):
    _send({"jsonrpc": "2.0", "id": req_id, "result": result})


def _send_error(req_id, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    _send({"jsonrpc": "2.0", "id": req_id, "error": err})


def _tool_ok(payload):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
    return {"content": [{"type": "text", "text": text}], "isError": False}


def _tool_err(message):
    return {"content": [{"type": "text", "text": str(message)}], "isError": True}


def _analyze_app_sessions(bid):
    sessions = []
    for raw_s in store.list_sessions(bid):
        s_copy = dict(raw_s)
        s_copy["frames"] = [dict(f) for f in (raw_s.get("frames") or [])]
        capture.compute_stage_ranges(s_copy)
        chapters.analyze_session(s_copy)
        sessions.append(s_copy)
    return sessions


def _app_row(bid):
    app = store.get_app(bid)
    if not app:
        return None
    sessions = _analyze_app_sessions(bid)
    agg = chapters.aggregate_app_funnel(sessions)
    vis_count = sum(1 for s in sessions for f in (s.get("frames") or []) if not f.get("hidden"))
    try:
        rd_full = post_paywall.evaluate_app_readiness(bid, sessions=sessions, app=app)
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
    return {
        "bundleId": app.get("bundleId") or bid,
        "name": app.get("name") or bid,
        "subtitle": app.get("subtitle") or "",
        "developer": app.get("developer") or "",
        "category": app.get("category") or "",
        "platform": app.get("platform") or "ios",
        "rating": app.get("rating"),
        "ratingCount": app.get("ratingCount") or 0,
        "version": app.get("version") or "",
        "storeCountry": app.get("storeCountry") or "",
        "iapMin": app.get("iapMin"),
        "iapMax": app.get("iapMax"),
        "currency": app.get("currency") or "",
        "iapCount": len(app.get("iaps") or []),
        "pricingSummary": pricing.pricing_summary(app),
        "changeCount": len(app.get("changeLog") or []),
        "storeScreenshotCount": len(app.get("storeScreenshots") or []),
        "ipadScreenshotCount": len(app.get("ipadScreenshots") or []),
        "previewVideoCount": len(app.get("previewVideos") or []),
        "ratingHistoryCount": len(app.get("ratingHistory") or []),
        "releaseCadence": app.get("releaseCadence") or None,
        "deviceFamilies": app.get("deviceFamilies") or [],
        "websiteUrl": app.get("websiteUrl") or "",
        "privacyPolicyUrl": app.get("privacyPolicyUrl") or "",
        "supportUrl": app.get("supportUrl") or "",
        "estRevenue": app.get("estRevenue"),
        "estDownloads": app.get("estDownloads"),
        "estSource": app.get("estSource") or "",
        "estPeriod": app.get("estPeriod") or "",
        "rpd": store.compute_rpd(app),
        "sessionCount": len(sessions),
        "screenCount": vis_count,
        "subStates": sub_states,
        "hasTrialSession": has_trial_sess,
        "readiness": rd_brief,
        "funnel": agg.get("funnel") or {},
        "patterns": agg.get("patterns") or [],
        "chapterTypes": agg.get("chapterTypes") or [],
        "addedAt": app.get("addedAt") or "",
    }


def _frame_file_path(bid, sid, rel):
    if not rel:
        return ""
    return os.path.join(store.sessions_dir(bid), sid, rel)


# ---------- 13 个只读 MCP 工具实现 ----------

def _tool_list_apps(args):
    q = (args.get("q") or "").strip().lower()
    cat = (args.get("category") or "").strip().lower()
    pat = (args.get("pattern") or "").strip()
    pw_model = (args.get("paywall_model") or "").strip().lower()
    max_ob_raw = args.get("max_onboarding_steps")
    max_ob = int(max_ob_raw) if max_ob_raw is not None and str(max_ob_raw).strip() != "" else None
    sort_by = (args.get("sort") or "added").strip()
    limit = max(1, min(100, int(args.get("limit") or 50)))

    rows = [r for r in (_app_row(bid) for bid in store.list_app_ids()) if r]
    filtered = []
    for r in rows:
        if q:
            hay = " ".join((r["name"], r["subtitle"], r["developer"], r["bundleId"])).lower()
            if q not in hay:
                continue
        if cat and (r["category"] or "").lower() != cat:
            continue
        if pat and pat not in (r["patterns"] or []):
            continue
        fn = r.get("funnel") or {}
        if pw_model and (fn.get("paywallModel") or "").lower() != pw_model:
            continue
        if max_ob is not None:
            if not fn.get("totalFrames"):
                continue
            if int(fn.get("onboardingSteps") or 0) > max_ob:
                continue
        filtered.append(r)

    def _num_key(k):
        return lambda x: (1 if x.get(k) is not None else 0, float(x.get(k) or 0.0))

    if sort_by == "ratings":
        filtered.sort(key=lambda x: x.get("ratingCount") or 0, reverse=True)
    elif sort_by == "rpd":
        filtered.sort(key=_num_key("rpd"), reverse=True)
    elif sort_by == "estRevenue":
        filtered.sort(key=_num_key("estRevenue"), reverse=True)
    elif sort_by == "screens":
        filtered.sort(key=lambda x: x.get("screenCount") or 0, reverse=True)
    else:
        filtered.sort(key=lambda x: x.get("addedAt") or "", reverse=True)

    return _tool_ok({
        "total": len(filtered),
        "count": len(filtered[:limit]),
        "apps": filtered[:limit],
    })


def _tool_get_app_report(args):
    bid = (args.get("bundle_id") or "").strip()
    if not bid:
        return _tool_err("缺少 bundle_id 参数")
    app = store.get_app(bid)
    if not app:
        return _tool_err("未找到应用: %s" % bid)
    fmt = (args.get("format") or "json").strip().lower()
    if fmt == "markdown":
        return _tool_ok(store.export_app_markdown(bid) or "")

    sessions = _analyze_app_sessions(bid)
    agg = chapters.aggregate_app_funnel(sessions)
    rev_cache = store.get_reviews(bid) or {}
    rd_full = post_paywall.evaluate_app_readiness(bid, sessions=sessions, app=app)
    return _tool_ok({
        "bundleId": app.get("bundleId") or bid,
        "name": app.get("name") or bid,
        "subtitle": app.get("subtitle") or "",
        "developer": app.get("developer") or "",
        "category": app.get("category") or "",
        "platform": app.get("platform") or "ios",
        "storeCountry": app.get("storeCountry") or "",
        "version": app.get("version") or "",
        "rating": app.get("rating"),
        "ratingCount": app.get("ratingCount") or 0,
        "developerId": app.get("developerId") or "",
        "developerAppIds": app.get("developerAppIds") or [],
        "webFunnelUrl": app.get("webFunnelUrl") or "",
        "teardown": app.get("teardown") or {},
        "notes": app.get("notes") or "",
        "iaps": app.get("iaps") or [],
        "pricing": pricing.analyze_app_pricing(app),
        "changeLog": (app.get("changeLog") or [])[:20],
        "releaseCadence": app.get("releaseCadence") or None,
        "deviceFamilies": app.get("deviceFamilies") or [],
        "websiteUrl": app.get("websiteUrl") or "",
        "privacyPolicyUrl": app.get("privacyPolicyUrl") or "",
        "supportUrl": app.get("supportUrl") or "",
        "categoryChart": app.get("categoryChart"),
        "ipadScreenshotCount": len(app.get("ipadScreenshots") or []),
        "previewVideoCount": len(app.get("previewVideos") or []),
        "ratingHistoryCount": len(app.get("ratingHistory") or []),
        "estRevenue": app.get("estRevenue"),
        "estDownloads": app.get("estDownloads"),
        "estSource": app.get("estSource") or "",
        "estPeriod": app.get("estPeriod") or "",
        "rpd": store.compute_rpd(app),
        "subStates": rd_full["subStates"],
        "hasTrialSession": rd_full["hasTrialSession"],
        "readiness": rd_full,
        "funnel": agg.get("funnel") or {},
        "patterns": [chapters.PATTERN_MAP[p] for p in (agg.get("patterns") or []) if p in chapters.PATTERN_MAP],
        "sessions": [{
            "id": s["id"],
            "name": s.get("name") or "",
            "subState": s.get("subState") or "",
            "source": s.get("source") or "",
            "webUrl": s.get("webUrl") or "",
            "language": s.get("language") or "",
            "createdAt": s.get("createdAt") or "",
            "funnel": s.get("funnel") or {},
            "chapters": s.get("chapters") or [],
        } for s in sessions],
        "reviewsSummary": rev_cache.get("summary") or None,
    })


def _tool_get_app_chapters(args):
    bid = (args.get("bundle_id") or "").strip()
    if not bid:
        return _tool_err("缺少 bundle_id 参数")
    app = store.get_app(bid)
    if not app:
        return _tool_err("未找到应用: %s" % bid)
    sid_filter = (args.get("session_id") or "").strip()
    include_ocr = bool(args.get("include_ocr", True))

    sessions = _analyze_app_sessions(bid)
    if sid_filter:
        sessions = [s for s in sessions if s.get("id") == sid_filter]
        if not sessions:
            return _tool_err("未找到指定流程: %s" % sid_filter)

    out_sessions = []
    for s in sessions:
        sid = s["id"]
        vis_frames = []
        for f in (s.get("frames") or []):
            if f.get("hidden"):
                continue
            item = {
                "idx": f["idx"],
                "t": f.get("t", 0),
                "tEnd": f.get("tEnd"),
                "tags": f.get("tags") or [],
                "chapterId": f.get("chapterId") or "",
                "chapterType": f.get("chapterType") or "",
                "chapterTitle": f.get("chapterTitle") or "",
                "patterns": f.get("patterns") or [],
                "placement": f.get("placement") or "",
                "note": f.get("note") or "",
                "nextAction": f.get("nextAction"),
                "pageUrl": f.get("pageUrl") or "",
                "filePath": _frame_file_path(bid, sid, f.get("file")),
            }
            if f.get("paywallAnatomy"):
                item["paywallAnatomy"] = f["paywallAnatomy"]
            if include_ocr:
                item["ocrText"] = f.get("ocrText") or ""
            vis_frames.append(item)
        out_sessions.append({
            "id": sid,
            "name": s.get("name") or "",
            "subState": s.get("subState") or "",
            "source": s.get("source") or "",
            "webUrl": s.get("webUrl") or "",
            "webMeta": s.get("webMeta") or {},
            "language": s.get("language") or "",
            "funnel": s.get("funnel") or {},
            "chapters": s.get("chapters") or [],
            "frames": vis_frames,
        })

    return _tool_ok({
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "sessionCount": len(out_sessions),
        "sessions": out_sessions,
    })


def _tool_search_screens(args):
    kw = (args.get("q") or "").strip().lower()
    tag = (args.get("tag") or "").strip()
    pattern = (args.get("pattern") or "").strip()
    ctype = (args.get("chapter_type") or "").strip()
    pl_filter = (args.get("placement") or "").strip()
    bid_filter = (args.get("bundle_id") or "").strip()
    limit = max(1, min(100, int(args.get("limit") or 30)))

    hits = []
    for bid in store.list_app_ids():
        if bid_filter and bid != bid_filter:
            continue
        app = store.get_app(bid) or {}
        app_name = app.get("name") or bid
        for s in _analyze_app_sessions(bid):
            sid = s["id"]
            for f in (s.get("frames") or []):
                if f.get("hidden"):
                    continue
                if tag and tag not in (f.get("tags") or []):
                    continue
                if pattern and pattern not in (f.get("patterns") or []):
                    continue
                if ctype and (f.get("chapterType") or "") != ctype:
                    continue
                if pl_filter and (f.get("placement") or "") != pl_filter:
                    continue
                ocr = f.get("ocrText") or ""
                note = f.get("note") or ""
                ch_title = f.get("chapterTitle") or ""
                if kw:
                    hay = " ".join((ocr, note, ch_title, app_name, s.get("name") or "")).lower()
                    if kw not in hay:
                        continue
                hits.append({
                    "bundleId": bid,
                    "appName": app_name,
                    "sessionId": sid,
                    "sessionName": s.get("name") or "",
                    "idx": f["idx"],
                    "t": f.get("t", 0),
                    "chapterType": f.get("chapterType") or "",
                    "chapterTitle": ch_title,
                    "placement": f.get("placement") or "",
                    "tags": f.get("tags") or [],
                    "patterns": f.get("patterns") or [],
                    "note": note,
                    "ocrText": ocr[:400],
                    "filePath": _frame_file_path(bid, sid, f.get("file")),
                })
                if len(hits) >= limit:
                    return _tool_ok({"count": len(hits), "screens": hits})

    return _tool_ok({"count": len(hits), "screens": hits})


def _tool_compare_apps(args):
    bids_raw = args.get("bundle_ids")
    if bids_raw is None:
        bids_raw = []
    if not isinstance(bids_raw, list):
        return _tool_err("bundle_ids 必须是数组")
    bids = list(dict.fromkeys(str(x).strip() for x in bids_raw if str(x).strip()))[:6]
    if len(bids) < 2:
        return _tool_err("请提供至少 2 个不同的 bundle_ids（例如 [\"com.a\", \"com.b\"]）")

    compared = []
    for bid in bids:
        app = store.get_app(bid)
        if not app:
            return _tool_err("未找到应用: %s" % bid)
        row = _app_row(bid)
        cycles = {}
        for cy in ("weekly", "monthly", "quarterly", "semiannual", "annual", "lifetime", "consumable"):
            hits = ["%s (%s)" % (i.get("price") or "-", i.get("name") or "")
                    for i in (app.get("iaps") or []) if i.get("cycle") == cy]
            if hits:
                cycles[cy] = hits
        row["cycles"] = cycles
        row["pricingSummary"] = pricing.pricing_summary(app)
        compared.append(row)

    matrix = []
    diff_patterns = []
    for pat in chapters.PATTERNS:
        pid = pat["id"]
        hits = {a["bundleId"]: (pid in (a.get("patterns") or [])) for a in compared}
        cnt = sum(1 for v in hits.values() if v)
        is_diff = 0 < cnt < len(compared)
        if is_diff:
            diff_patterns.append({"id": pid, "name": pat["name"]})
        matrix.append({
            "id": pid,
            "name": pat["name"],
            "group": pat["group"],
            "desc": pat["desc"],
            "hits": hits,
            "hitCount": cnt,
            "isDiff": is_diff,
        })

    return _tool_ok({
        "apps": compared,
        "patternMatrix": matrix,
        "diffPatterns": diff_patterns,
    })


def _tool_get_app_reviews(args):
    bid = (args.get("bundle_id") or "").strip()
    if not bid:
        return _tool_err("缺少 bundle_id 参数")
    if not store.get_app(bid):
        return _tool_err("未找到应用: %s" % bid)
    rev = store.get_reviews(bid)
    if not rev:
        return _tool_ok({
            "bundleId": bid,
            "cached": False,
            "message": "该应用尚未抓取并缓存商店评论，可在详情页点击「拉取最新评论」后查看。",
            "items": [],
        })
    max_rating = int(args.get("max_rating") or 5)
    pain_topic = (args.get("pain_topic") or "").strip()
    limit = max(1, min(100, int(args.get("limit") or 30)))

    items = []
    for it in (rev.get("items") or []):
        if int(it.get("rating") or 0) > max_rating:
            continue
        if pain_topic and pain_topic not in (it.get("pains") or []):
            continue
        items.append(it)

    return _tool_ok({
        "bundleId": bid,
        "cached": True,
        "country": rev.get("country") or "",
        "fetchedAt": rev.get("fetchedAt") or "",
        "summary": rev.get("summary") or {},
        "count": len(items[:limit]),
        "items": items[:limit],
    })


def _tool_list_collections(_args):
    cols = store.list_collections(readonly=True)
    return _tool_ok({
        "count": len(cols),
        "collections": [{
            "id": c.get("id") or "",
            "name": c.get("name") or "",
            "desc": c.get("desc") or "",
            "itemCount": len(c.get("items") or []),
            "updatedAt": c.get("updatedAt") or "",
        } for c in cols],
    })


def _tool_get_collection(args):
    cid = (args.get("collection_id") or "").strip()
    if not cid:
        return _tool_err("缺少 collection_id 参数")
    col = store.get_collection(cid, readonly=True)
    if not col:
        return _tool_err("未找到灵感板: %s" % cid)
    fmt = (args.get("format") or "json").strip().lower()
    if fmt == "markdown":
        return _tool_ok(store.export_collection_markdown(cid, readonly=True) or "")

    sess_cache = {}
    app_cache = {}
    resolved = []
    for raw_it in (col.get("items") or []):
        it = dict(raw_it)
        bid = it.get("bundleId") or ""
        sid = it.get("sessionId") or ""
        if bid not in app_cache:
            app_cache[bid] = store.get_app(bid) or {}
        if (bid, sid) not in sess_cache:
            raw_s = store.get_session(bid, sid)
            if raw_s:
                sc = dict(raw_s, frames=[dict(x) for x in (raw_s.get("frames") or [])])
                capture.compute_stage_ranges(sc)
                chapters.analyze_session(sc)
                sess_cache[(bid, sid)] = sc
            else:
                sess_cache[(bid, sid)] = None
        sess = sess_cache[(bid, sid)]
        it["appName"] = app_cache[bid].get("name") or bid
        if not sess:
            it["missing"] = True
            resolved.append(it)
            continue
        if it.get("kind") == "chapter":
            ch = next((c for c in (sess.get("chapters") or []) if c.get("id") == it.get("chapterId")), None)
            if not ch:
                it["missing"] = True
            else:
                by_idx = {f["idx"]: f for f in (sess.get("frames") or [])}
                it.update({
                    "missing": False,
                    "chapterTitle": ch.get("title") or "",
                    "chapterType": ch.get("type") or "",
                    "tStart": ch.get("tStart", 0),
                    "tEnd": ch.get("tEnd", 0),
                    "patterns": ch.get("patterns") or [],
                    "summary": ch.get("summary") or "",
                    "frames": [{
                        "idx": fid,
                        "ocrText": (by_idx[fid].get("ocrText") or "")[:300],
                        "filePath": _frame_file_path(bid, sid, by_idx[fid].get("file")),
                    } for fid in (ch.get("frameIdxs") or []) if fid in by_idx],
                })
        else:
            fidx = int(it.get("frameIdx") or 0)
            fr = next((f for f in (sess.get("frames") or []) if f.get("idx") == fidx), None)
            if not fr:
                it["missing"] = True
            else:
                it.update({
                    "missing": False,
                    "chapterType": fr.get("chapterType") or "",
                    "chapterTitle": fr.get("chapterTitle") or "",
                    "tags": fr.get("tags") or [],
                    "patterns": fr.get("patterns") or [],
                    "ocrText": fr.get("ocrText") or "",
                    "filePath": _frame_file_path(bid, sid, fr.get("file")),
                })
        resolved.append(it)

    return _tool_ok({
        "id": col.get("id"),
        "name": col.get("name"),
        "desc": col.get("desc") or "",
        "itemCount": len(resolved),
        "items": resolved,
    })


def _tool_get_pricing_analysis(args):
    bid = (args.get("bundle_id") or "").strip()
    bids = args.get("bundle_ids") or []

    if bid:
        app = store.get_app(bid)
        if not app:
            return _tool_err("未找到应用: %s" % bid)
        return _tool_ok({
            "bundleId": app.get("bundleId") or bid,
            "name": app.get("name") or bid,
            "currency": app.get("currency") or "",
            "storeCountry": app.get("storeCountry") or "",
            "estRevenue": app.get("estRevenue"),
            "estDownloads": app.get("estDownloads"),
            "rpd": store.compute_rpd(app),
            "pricing": pricing.analyze_app_pricing(app),
            "changeLog": (app.get("changeLog") or [])[:20],
        })

    if isinstance(bids, list) and bids:
        items = []
        for x in bids[:6]:
            b = str(x).strip()
            app = store.get_app(b)
            if not app:
                return _tool_err("未找到应用: %s" % b)
            items.append({
                "bundleId": app.get("bundleId") or b,
                "name": app.get("name") or b,
                "currency": app.get("currency") or "",
                "storeCountry": app.get("storeCountry") or "",
                "rpd": store.compute_rpd(app),
                "pricing": pricing.analyze_app_pricing(app),
            })
        return _tool_ok({"count": len(items), "apps": items})

    # 未传特定应用时返回全库 Pricing 策略横览排行
    rows = []
    for cur_bid in store.list_app_ids():
        app = store.get_app(cur_bid)
        if not app:
            continue
        rows.append({
            "bundleId": app.get("bundleId") or cur_bid,
            "name": app.get("name") or cur_bid,
            "category": app.get("category") or "",
            "currency": app.get("currency") or "",
            "storeCountry": app.get("storeCountry") or "",
            "iapMin": app.get("iapMin"),
            "iapMax": app.get("iapMax"),
            "rpd": store.compute_rpd(app),
            "pricingSummary": pricing.pricing_summary(app),
            "changeCount": len(app.get("changeLog") or []),
        })
    rows.sort(
        key=lambda r: (
            (r["pricingSummary"].get("weeklyToAnnualRatio") or 0.0),
            r["pricingSummary"].get("iapCount") or 0,
        ),
        reverse=True,
    )
    return _tool_ok({"count": len(rows), "apps": rows})


def _tool_list_store_screenshots(args):
    bid_filter = (args.get("bundle_id") or "").strip()
    cat_filter = (args.get("category") or "").strip().lower()
    c_filter = (args.get("country") or "").strip().lower()
    top_n_raw = args.get("top_n")
    top_n = max(1, int(top_n_raw)) if top_n_raw is not None and str(top_n_raw).strip() != "" else None
    limit = max(1, min(100, int(args.get("limit") or 30)))

    items = []
    for bid in store.list_app_ids():
        if bid_filter and bid != bid_filter:
            continue
        app = store.get_app(bid) or {}
        if not app:
            continue
        cat = app.get("category") or ""
        if cat_filter and cat.lower() != cat_filter:
            continue

        cur_c = (app.get("storeCountry") or "us").lower()
        snaps = dict(app.get("storeSnapshots") or {})
        if cur_c and cur_c not in snaps and app.get("storeScreenshots"):
            snaps[cur_c] = {
                "country": cur_c,
                "name": app.get("name") or bid,
                "subtitle": app.get("subtitle") or "",
                "storeScreenshots": app.get("storeScreenshots") or [],
            }

        if c_filter == "all":
            selected_snaps = [(k, snaps[k]) for k in (([cur_c] if cur_c in snaps else []) + sorted(x for x in snaps if x != cur_c))]
        elif c_filter:
            selected_snaps = [(c_filter, snaps[c_filter])] if c_filter in snaps else []
        else:
            sn = snaps.get(cur_c) or {"country": cur_c, "name": app.get("name") or bid, "subtitle": app.get("subtitle") or "", "storeScreenshots": app.get("storeScreenshots") or []}
            selected_snaps = [(cur_c, sn)]

        for cty, sn in selected_snaps:
            raw_shots = list(sn.get("storeScreenshots") or [])
            if not raw_shots:
                continue
            sliced = raw_shots[:top_n] if top_n else raw_shots
            items.append({
                "bundleId": bid,
                "appName": sn.get("name") or app.get("name") or bid,
                "subtitle": sn.get("subtitle") if sn.get("subtitle") is not None else (app.get("subtitle") or ""),
                "category": cat,
                "country": cty,
                "rating": sn.get("rating") if sn.get("rating") is not None else app.get("rating"),
                "ratingCount": sn.get("ratingCount") if sn.get("ratingCount") is not None else (app.get("ratingCount") or 0),
                "totalShots": len(raw_shots),
                "screenshots": [{"index": i + 1, "url": u} for i, u in enumerate(sliced)],
            })
            if len(items) >= limit:
                return _tool_ok({"count": len(items), "items": items})

    return _tool_ok({"count": len(items), "items": items})


def _tool_list_publishers(args):
    q = (args.get("q") or "").strip().lower()
    limit = max(1, min(100, int(args.get("limit") or 30)))
    groups = {}
    for bid in store.list_app_ids():
        row = _app_row(bid)
        app = store.get_app(bid) or {}
        if not row:
            continue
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
            "developerAppIds": [],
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
        g["totalScreens"] += int(row.get("screenCount") or 0)
        known_ids = list(app.get("developerAppIds") or [])
        if known_ids:
            g["knownPortfolioCount"] = max(g["knownPortfolioCount"], len(known_ids) + 1)
            for kid in known_ids:
                if kid not in g["developerAppIds"] and len(g["developerAppIds"]) < 40:
                    g["developerAppIds"].append(kid)
        g["apps"].append({
            "bundleId": bid,
            "name": row.get("name") or bid,
            "category": cat,
            "platform": row.get("platform") or "ios",
            "rating": row.get("rating"),
            "ratingCount": rc,
            "estRevenue": row.get("estRevenue"),
            "rpd": row.get("rpd"),
            "screenCount": row.get("screenCount") or 0,
        })

    out = []
    for g in groups.values():
        g["apps"].sort(key=lambda x: (x.get("ratingCount") or 0, x.get("screenCount") or 0), reverse=True)
        entry = {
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
            "developerAppIds": g["developerAppIds"],
            "apps": g["apps"],
        }
        if q:
            hay = " ".join([
                entry["developer"], str(entry["developerId"] or ""),
                " ".join(entry["categories"]),
                " ".join("%s %s" % (a["name"], a["bundleId"]) for a in entry["apps"]),
            ]).lower()
            if q not in hay:
                continue
        out.append(entry)

    out.sort(key=lambda x: (x["appCount"], x["knownPortfolioCount"], x["totalRatingCount"]), reverse=True)
    return _tool_ok({"count": len(out[:limit]), "publishers": out[:limit]})


def _tool_find_similar_screens(args):
    kind = (args.get("kind") or "").strip().lower()
    url = (args.get("url") or "").strip()
    bid = (args.get("bundle_id") or "").strip()
    sid = (args.get("session_id") or "").strip()
    idx_raw = args.get("idx")
    lim = max(1, min(40, int(args.get("limit") or 12)))
    same_app = bool(args.get("same_app", True))
    try:
        if kind == "aso" or (url and not bid):
            if not url:
                return _tool_err("缺少目标 ASO 宣传图 url 参数")
            return _tool_ok(similarity.find_similar_aso_screenshots(url, limit=lim, allow_fetch=False))
        if not bid or not sid or idx_raw is None or str(idx_raw).strip() == "":
            return _tool_err("查找实录相似截图需提供 bundle_id、session_id 与 idx（或传 kind='aso' 与 url）")
        return _tool_ok(similarity.find_similar_captured_frames(bid, sid, int(idx_raw), limit=lim, same_app=same_app))
    except RuntimeError as e:
        return _tool_err(str(e))
    except Exception as e:
        return _tool_err("以图找相似失败: %s" % e)


def _tool_diff_app_sessions(args):
    bid = (args.get("bundle_id") or "").strip()
    sid_a = (args.get("session_a") or "").strip()
    sid_b = (args.get("session_b") or "").strip()
    if not bid or not sid_a or not sid_b:
        return _tool_err("缺少必填参数 bundle_id、session_a 或 session_b")
    app = store.get_app(bid)
    if not app:
        return _tool_err("未找到应用: %s" % bid)
    raw_a = store.get_session(bid, sid_a)
    raw_b = store.get_session(bid, sid_b)
    if not raw_a or not raw_b:
        missing = [x for x, v in ((sid_a, raw_a), (sid_b, raw_b)) if not v]
        return _tool_err("未找到指定流程: %s" % ", ".join(missing))
    return _tool_ok({
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "diff": chapters.diff_sessions(raw_a, raw_b),
    })


# ---------- P5 新增 4 个只读工具 ----------

def _tool_list_blueprints(args):
    bps = blueprints.list_blueprints()
    rows = []
    for b in bps:
        exps = b.get("exports") or []
        rows.append({
            "slug": b.get("slug"),
            "name": b.get("name"),
            "bundleIdDraft": b.get("bundleIdDraft"),
            "category": b.get("category"),
            "positioning": b.get("positioning") or "",
            "competitorCount": len(b.get("competitorBundleIds") or []),
            "competitorBundleIds": b.get("competitorBundleIds") or [],
            "skuCount": len(((b.get("monetization") or {}).get("skus")) or []),
            "exportCount": len(exps),
            "lastExportedAt": exps[0].get("exportedAt") if exps else "",
            "updatedAt": b.get("updatedAt") or "",
        })
    return _tool_ok({"count": len(rows), "blueprints": rows})


def _tool_get_blueprint(args):
    slug = (args.get("slug") or "").strip()
    if not slug:
        return _tool_err("缺少 slug 参数")
    try:
        bp = blueprints.get_blueprint(slug)
    except RuntimeError as e:
        return _tool_err(str(e))
    if not bp:
        return _tool_err("未找到立项蓝图: %s" % slug)
    return _tool_ok(bp)


def _tool_get_paywall_anatomy(args):
    bid = (args.get("bundle_id") or "").strip()
    pl_filter = (args.get("placement") or "").strip()
    limit = max(1, min(100, int(args.get("limit") or 30)))
    if pl_filter and pl_filter not in store.PLACEMENT_IDS:
        return _tool_err("不支持的 placement: %s" % pl_filter)
    target_bids = [bid] if bid else store.list_app_ids()
    if bid and not store.get_app(bid):
        return _tool_err("未找到应用: %s" % bid)

    items = []
    for b in target_bids:
        app = store.get_app(b) or {}
        app_name = app.get("name") or b
        for s in _analyze_app_sessions(b):
            sid = s["id"]
            for f in (s.get("frames") or []):
                if f.get("hidden"):
                    continue
                ana = f.get("paywallAnatomy")
                if not ana:
                    continue
                pl = f.get("placement") or ana.get("placement") or ""
                if pl_filter and pl != pl_filter:
                    continue
                items.append({
                    "bundleId": b,
                    "appName": app_name,
                    "sessionId": sid,
                    "sessionName": s.get("name") or "",
                    "idx": f["idx"],
                    "t": f.get("t", 0),
                    "placement": pl,
                    "patterns": f.get("patterns") or [],
                    "filePath": _frame_file_path(b, sid, f.get("file")),
                    "anatomy": ana,
                })
                if len(items) >= limit:
                    return _tool_ok({"count": len(items), "items": items})
    return _tool_ok({"count": len(items), "items": items})


def _tool_get_placement_matrix(args):
    bids = args.get("bundle_ids") or []
    if bids:
        if not isinstance(bids, list):
            return _tool_err("bundle_ids 必须是数组")
        bids = [str(x).strip() for x in bids[:12] if str(x).strip()]
    else:
        bids = None
    matrix = monetization.build_placement_matrix(bundle_ids=bids)
    return _tool_ok({
        "placementCount": len(matrix),
        "matrix": matrix,
    })


# ---------- P6 新增 3 个严格只读工具 ----------

def _tool_get_ux_state_machine(args):
    bid = (args.get("bundle_id") or "").strip()
    if not bid:
        return _tool_err("缺少 bundle_id 参数")
    app = store.get_app(bid)
    if not app:
        return _tool_err("未找到应用: %s" % bid)
    sid = (args.get("session_id") or "").strip()
    deep_video = bool(args.get("deep_video", False))

    sessions = store.list_sessions(bid)
    if not sessions:
        return _tool_ok({
            "bundleId": bid,
            "appName": app.get("name") or bid,
            "appSummary": ux_reverse.aggregate_app_ux(bid),
            "sessions": [],
        })
    if sid:
        target_s = next((s for s in sessions if s.get("id") == sid), None)
        if not target_s:
            return _tool_err("未找到指定流程: %s" % sid)
        res = ux_reverse.analyze_session_ux(bid, target_s, deep_video=deep_video, persist=False)
        return _tool_ok(res)

    analyzed_list = _analyze_app_sessions(bid)
    def _score_s(s):
        fn = s.get("funnel") or {}
        return (
            1 if (s.get("subState") or "") in ("", "free") else 0,
            1 if fn.get("paywallCount", 0) > 0 else 0,
            fn.get("totalFrames", 0),
        )
    primary = max(analyzed_list, key=_score_s)
    primary_ux = ux_reverse.analyze_session_ux(bid, primary, deep_video=deep_video, persist=False)
    return _tool_ok({
        "bundleId": bid,
        "appName": app.get("name") or bid,
        "appSummary": ux_reverse.aggregate_app_ux(bid),
        "primarySession": primary_ux,
        "sessionsCount": len(analyzed_list),
    })


def _tool_extract_design_tokens(args):
    bid = (args.get("bundle_id") or "").strip()
    if not bid:
        return _tool_err("缺少 bundle_id 参数")
    app = store.get_app(bid)
    if not app:
        return _tool_err("未找到应用: %s" % bid)
    sid = (args.get("session_id") or "").strip()
    idx_raw = args.get("idx")
    if sid and idx_raw is not None:
        try:
            idx = int(idx_raw)
        except (TypeError, ValueError):
            return _tool_err("idx 必须是整数")
        sess = store.get_session(bid, sid)
        if not sess:
            return _tool_err("未找到流程: %s" % sid)
        fr = next((x for x in (sess.get("frames") or []) if int(x.get("idx") or 0) == idx), None)
        if not fr:
            return _tool_err("未找到截图 #%d" % idx)
        fp = os.path.join(store.sessions_dir(bid), sid, fr.get("file") or "")
        tk = design_guard.extract_frame_design_tokens(fp, ocr_boxes=fr.get("ocrBoxes") or [])
        return _tool_ok({
            "bundleId": bid,
            "sessionId": sid,
            "idx": idx,
            "tokens": tk,
        })
    return _tool_ok(design_guard.extract_app_design_tokens(bid))


def _tool_check_apple_43_guard(args):
    bp_slug = (args.get("blueprint_slug") or "").strip() or None
    img_path = (args.get("image_path") or "").strip() or None
    bid = (args.get("bundle_id") or "").strip()
    sid = (args.get("session_id") or "").strip()
    idx_raw = args.get("idx")
    frame_ref = (bid, sid, int(idx_raw)) if (bid and sid and idx_raw is not None) else None
    lim = int(args.get("limit") or 5)
    try:
        rep = design_guard.audit_43_visual_similarity(
            image_path=img_path,
            frame_ref=frame_ref,
            blueprint_slug=bp_slug,
            limit=lim,
        )
        return _tool_ok(rep)
    except Exception as e:
        return _tool_err(str(e))


# ---------- P5 新增 5 个受控写回工具（禁止删除与外网请求） ----------

def _tool_save_teardown(args):
    bid = (args.get("bundle_id") or "").strip()
    td_in = args.get("teardown")
    if not bid or not isinstance(td_in, dict):
        _write_audit("save_teardown", bid, "参数错误", ok=False)
        return _tool_err("需要提供 bundle_id 与 teardown 对象")
    app = store.get_app(bid)
    if not app:
        _write_audit("save_teardown", bid, "应用不存在", ok=False)
        return _tool_err("未找到应用: %s" % bid)
    valid_keys = {f["id"] for f in store.TEARDOWN_FIELDS}
    merged = dict(app.get("teardown") or {})
    changed_keys = []
    for k, v in td_in.items():
        if k in valid_keys:
            merged[k] = str(v or "").strip()
            changed_keys.append(k)
    if not changed_keys:
        _write_audit("save_teardown", bid, "未含合法 teardown 字段", ok=False)
        return _tool_err("未包含有效 teardown 字段（支持：%s）" % ", ".join(sorted(valid_keys)))
    try:
        updated = store.update_app(bid, {"teardown": merged})
        _write_audit("save_teardown", bid, "更新字段: %s" % ",".join(changed_keys), ok=True)
        return _tool_ok({
            "ok": True,
            "bundleId": bid,
            "updatedKeys": changed_keys,
            "teardown": (updated or {}).get("teardown") or merged,
        })
    except Exception as e:
        _write_audit("save_teardown", bid, "更新失败: %s" % e, ok=False)
        return _tool_err(str(e))


def _tool_annotate_screen(args):
    bid = (args.get("bundle_id") or "").strip()
    sid = (args.get("session_id") or "").strip()
    idx_raw = args.get("idx")
    if not bid or not sid or idx_raw is None:
        _write_audit("annotate_screen", bid, "缺少定位参数", ok=False)
        return _tool_err("缺少必填参数 bundle_id、session_id 或 idx")
    try:
        if isinstance(idx_raw, bool):
            raise ValueError("idx cannot be bool")
        idx = int(idx_raw)
    except (TypeError, ValueError):
        _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx_raw), "idx 非整数", ok=False)
        return _tool_err("idx 必须是整数")
    sess = store.get_session(bid, sid)
    if not sess or not any(f.get("idx") == idx for f in (sess.get("frames") or [])):
        _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "目标帧不存在", ok=False)
        return _tool_err("未找到目标帧: %s / %s / #%s" % (bid, sid, idx))

    patch = {}
    if "tags" in args and args["tags"] is not None:
        if not isinstance(args["tags"], list):
            _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "tags 非数组", ok=False)
            return _tool_err("tags 必须是字符串数组")
        clean_tags = [str(x).strip() for x in args["tags"] if str(x).strip() in store.TAG_MAP]
        patch["tags"] = list(dict.fromkeys(clean_tags))
        patch["manualTags"] = True
    if "note" in args and args["note"] is not None:
        patch["note"] = str(args["note"]).strip()[:1000]
    if "placement" in args and args["placement"] is not None:
        pl = str(args["placement"]).strip()
        if pl and pl not in store.PLACEMENT_IDS:
            _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "非法 placement=%s" % pl, ok=False)
            return _tool_err("不支持的 placement: %s" % pl)
        patch["placement"] = pl
        patch["manualPlacement"] = bool(pl)

    if not patch:
        _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "未提供更新字段", ok=False)
        return _tool_err("至少提供 tags、note 或 placement 之一进行标注")

    try:
        updated_fr = store.update_frame(bid, sid, idx, patch)
        if not updated_fr:
            _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "写回目标帧失败", ok=False)
            return _tool_err("未找到目标帧: %s / %s / #%s" % (bid, sid, idx))
        refreshed = capture.refresh_session_chapters(bid, sid)
        fr = next((x for x in ((refreshed or {}).get("frames") or []) if x.get("idx") == idx), updated_fr)
        _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "变更键: %s" % ",".join(sorted(patch.keys())), ok=True)
        return _tool_ok({"ok": True, "frame": fr})
    except Exception as e:
        _write_audit("annotate_screen", "%s/%s#%s" % (bid, sid, idx), "写回失败: %s" % e, ok=False)
        return _tool_err(str(e))


def _tool_add_to_collection(args):
    cid = (args.get("collection_id") or "").strip()
    kind = (args.get("kind") or "frame").strip().lower()
    bid = (args.get("bundle_id") or "").strip()
    sid = (args.get("session_id") or "").strip()
    note = (args.get("note") or "").strip()
    create_if_missing = bool(args.get("create_if_missing", False))
    if not cid or not bid or not sid:
        _write_audit("add_to_collection", cid, "参数缺失", ok=False)
        return _tool_err("缺少必填参数 collection_id、bundle_id 或 session_id")

    sess = store.get_session(bid, sid)
    if not sess:
        _write_audit("add_to_collection", cid, "流程不存在", ok=False)
        return _tool_err("未找到流程: %s / %s" % (bid, sid))

    payload = {"kind": kind, "bundleId": bid, "sessionId": sid, "note": note}
    if kind == "frame":
        fidx_raw = args.get("frame_idx")
        try:
            if fidx_raw is None or isinstance(fidx_raw, bool):
                raise ValueError("missing or invalid frame_idx")
            fidx = int(fidx_raw)
        except (TypeError, ValueError):
            _write_audit("add_to_collection", cid, "frame_idx 非整数", ok=False)
            return _tool_err("frame_idx 必须是整数")
        if not any(f.get("idx") == fidx for f in (sess.get("frames") or [])):
            _write_audit("add_to_collection", cid, "目标截图 #%d 不存在" % fidx, ok=False)
            return _tool_err("目标截图 #%d 不存在" % fidx)
        payload["frameIdx"] = fidx
    elif kind == "chapter":
        ch_id = (args.get("chapter_id") or "").strip()
        if not ch_id:
            _write_audit("add_to_collection", cid, "缺少 chapter_id", ok=False)
            return _tool_err("kind=chapter 时缺少 chapter_id")
        tmp_s = dict(sess, frames=[dict(x) for x in (sess.get("frames") or [])])
        capture.compute_stage_ranges(tmp_s)
        chapters.analyze_session(tmp_s)
        if not any(c.get("id") == ch_id for c in (tmp_s.get("chapters") or [])):
            _write_audit("add_to_collection", cid, "章节不存在: %s" % ch_id, ok=False)
            return _tool_err("未找到章节: %s / %s / %s" % (bid, sid, ch_id))
        payload["chapterId"] = ch_id
    else:
        _write_audit("add_to_collection", cid, "非法 kind=%s" % kind, ok=False)
        return _tool_err("kind 仅支持 frame 或 chapter")

    col = store.get_collection(cid, readonly=True)
    if not col:
        if not create_if_missing:
            _write_audit("add_to_collection", cid, "灵感板不存在", ok=False)
            return _tool_err("未找到灵感板: %s（可传 create_if_missing=true 自动创建）" % cid)
        try:
            created = store.create_collection(args.get("collection_name") or cid, desc="由 MCP 自动新建的专题灵感板")
            cid = created["id"]
        except Exception as e:
            _write_audit("add_to_collection", cid, "创建灵感板失败: %s" % e, ok=False)
            return _tool_err(str(e))

    try:
        updated_col, added = store.add_collection_item(cid, payload)
        _write_audit("add_to_collection", cid, "%s %s/%s added=%s" % (kind, bid, sid, added), ok=True)
        return _tool_ok({"ok": True, "added": added, "collection": updated_col})
    except Exception as e:
        _write_audit("add_to_collection", cid, "加入灵感板失败: %s" % e, ok=False)
        return _tool_err(str(e))


def _tool_upsert_blueprint(args):
    if "blueprint" in args and args["blueprint"] is not None and not isinstance(args["blueprint"], dict):
        _write_audit("upsert_blueprint", "", "blueprint 字段必须为对象", ok=False)
        return _tool_err("blueprint 字段必须是 JSON 对象")
    bp_in = args.get("blueprint") if isinstance(args.get("blueprint"), dict) else args
    if not isinstance(bp_in, dict) or not (bp_in.get("slug") or bp_in.get("name")):
        _write_audit("upsert_blueprint", "", "缺少 slug 或 name", ok=False)
        return _tool_err("请提供包含 slug 或 name 的蓝图对象")
    # 将可能的外来绝对路径字段剥离，确保仅保存安全规范化蓝图数据
    clean = dict(bp_in)
    clean.pop("exports", None)
    try:
        saved = blueprints.upsert_blueprint(clean)
        _write_audit("upsert_blueprint", saved["slug"], "competitors=%d" % len(saved.get("competitorBundleIds") or []), ok=True)
        return _tool_ok({"ok": True, "blueprint": saved})
    except Exception as e:
        _write_audit("upsert_blueprint", bp_in.get("slug") or "", str(e), ok=False)
        return _tool_err(str(e))


def _tool_export_blueprint_specs(args):
    slug = (args.get("slug") or "").strip()
    sync_slug = (args.get("sync_to_repo_slug") or "").strip() or None
    if not slug:
        _write_audit("export_blueprint_specs", "", "缺少 slug", ok=False)
        return _tool_err("缺少必填参数 slug")
    try:
        res = blueprints.export_blueprint_specs(slug, sync_to_repo_slug=sync_slug)
        _write_audit(
            "export_blueprint_specs",
            slug,
            "exportDir=%s sync=%s" % (res["export"]["exportDir"], res["export"].get("syncedSpecsDir") or "-"),
            ok=True,
        )
        return _tool_ok({
            "ok": True,
            "slug": res["blueprint"]["slug"],
            "export": res["export"],
            "readiness": res.get("readiness"),
            "validation": res["validation"],
        })
    except Exception as e:
        _write_audit("export_blueprint_specs", slug, "失败: %s" % e, ok=False)
        return _tool_err(str(e))


# ---------- P7 新增 3 个只读工具 + 1 个受控写回工具 ----------

def _tool_get_research_readiness(args):
    slug = (args.get("blueprint_slug") or "").strip()
    bid = (args.get("bundle_id") or "").strip()
    bids = args.get("bundle_ids") or []
    try:
        if slug:
            return _tool_ok(post_paywall.evaluate_blueprint_readiness(slug))
        if bid:
            return _tool_ok(post_paywall.evaluate_app_readiness(bid))
        if bids:
            if not isinstance(bids, list):
                return _tool_err("bundle_ids 必须是数组")
            items = [post_paywall.evaluate_app_readiness(str(x).strip()) for x in bids[:20] if str(x).strip()]
            return _tool_ok({
                "count": len(items),
                "apps": items,
                "missingTrialBundleIds": [x["bundleId"] for x in items if not x["hasTrialSession"]],
                "urgentTrials": [t for t in store.list_trials() if t.get("urgency") in ("overdue", "urgent")],
                "trialsSummary": store.trials_summary(),
            })
        all_bids = store.list_app_ids()
        apps_rd = [post_paywall.evaluate_app_readiness(b) for b in all_bids]
        return _tool_ok({
            "totalApps": len(apps_rd),
            "trialCoveredCount": sum(1 for x in apps_rd if x["hasTrialSession"]),
            "missingTrialBundleIds": [x["bundleId"] for x in apps_rd if not x["hasTrialSession"]],
            "urgentTrials": [t for t in store.list_trials() if t.get("urgency") in ("overdue", "urgent")],
            "trialsSummary": store.trials_summary(),
            "apps": apps_rd,
        })
    except Exception as e:
        return _tool_err(str(e))


def _tool_get_post_paywall_analysis(args):
    bid = (args.get("bundle_id") or "").strip()
    if not bid:
        return _tool_err("缺少 bundle_id 参数")
    free_sid = (args.get("free_session_id") or "").strip() or None
    trial_sid = (args.get("trial_session_id") or "").strip() or None
    if free_sid and trial_sid and free_sid == trial_sid:
        return _tool_err("free_session_id 与 trial_session_id 不能相同: %s" % free_sid)
    try:
        return _tool_ok(post_paywall.compare_free_vs_trial(bid, free_session=free_sid, trial_session=trial_sid))
    except Exception as e:
        return _tool_err(str(e))


def _summarize_trial_rows(rows):
    return {
        "total": len(rows),
        "active": sum(1 for x in rows if x.get("urgency") in ("overdue", "urgent", "active")),
        "urgent": sum(1 for x in rows if x.get("urgency") in ("overdue", "urgent")),
        "overdue": sum(1 for x in rows if x.get("urgency") == "overdue"),
        "expired": sum(1 for x in rows if x.get("urgency") == "expired"),
        "cancelled": sum(1 for x in rows if x.get("urgency") == "cancelled"),
        "converted": sum(1 for x in rows if (x.get("status") or "").lower() == "converted" or x.get("urgency") == "converted"),
    }


def _tool_list_trials(args):
    status = (args.get("status") or "all").strip().lower()
    valid_statuses = ("all", "active", "urgent", "overdue", "expired", "cancelled", "converted")
    if status not in valid_statuses:
        return _tool_err("不支持的 status 过滤值: %s（支持 %s）" % (status, "/".join(valid_statuses)))
    bid = (args.get("bundle_id") or "").strip()
    items = store.list_trials()
    if bid:
        items = [x for x in items if (x.get("bundleId") or "") == bid]
    if status == "active":
        items = [x for x in items if x.get("urgency") in ("overdue", "urgent", "active")]
    elif status == "urgent":
        items = [x for x in items if x.get("urgency") in ("overdue", "urgent")]
    elif status == "overdue":
        items = [x for x in items if x.get("urgency") == "overdue"]
    elif status == "expired":
        items = [x for x in items if x.get("urgency") == "expired"]
    elif status == "cancelled":
        items = [x for x in items if x.get("urgency") == "cancelled"]
    elif status == "converted":
        items = [x for x in items if (x.get("status") or "").lower() == "converted" or x.get("urgency") == "converted"]
    return _tool_ok({
        "count": len(items),
        "status": status,
        "filteredSummary": _summarize_trial_rows(items),
        "summary": store.trials_summary(),
        "trials": items,
    })


def _tool_record_trial(args):
    tid = (args.get("trial_id") or "").strip()
    if tid:
        patch = {}
        key_map = (
            ("bundle_id", "bundleId"),
            ("app_name", "appName"),
            ("plan_name", "planName"),
            ("price", "price"),
            ("country", "country"),
            ("trial_days", "trialDays"),
            ("started_at", "startedAt"),
            ("expires_at", "expiresAt"),
            ("cancel_by", "cancelBy"),
            ("status", "status"),
            ("linked_session_id", "linkedSessionId"),
            ("reminder_added", "reminderAdded"),
            ("note", "note"),
        )
        for arg_k, store_k in key_map:
            if arg_k in args and args[arg_k] is not None:
                patch[store_k] = args[arg_k]
        if not patch:
            _write_audit("record_trial", tid, "缺少更新字段", ok=False)
            return _tool_err("更新试用记录时至少提供 status/note/cancel_by/expires_at 等字段之一")
        try:
            updated = store.update_trial(tid, patch)
        except Exception as e:
            _write_audit("record_trial", tid, "更新参数错误: %s" % e, ok=False)
            return _tool_err(str(e))
        if not updated:
            _write_audit("record_trial", tid, "试用记录不存在", ok=False)
            return _tool_err("未找到试用记录: %s" % tid)
        _write_audit("record_trial", tid, "update status=%s" % (updated.get("status") or ""), ok=True)
        u_bid = (updated.get("bundleId") or "").strip()
        rd = post_paywall.evaluate_app_readiness(u_bid) if (u_bid and store.get_app(u_bid)) else None
        return _tool_ok({
            "ok": True,
            "trial": updated,
            "summary": store.trials_summary(),
            "icsDownloadPath": "/api/trials/%s/reminder.ics" % updated["id"],
            "icsPreview": store.build_trial_ics(updated),
            "readiness": rd,
        })

    bid = (args.get("bundle_id") or "").strip()
    app_name = (args.get("app_name") or "").strip()
    if not bid and not app_name:
        _write_audit("record_trial", "", "缺少 bundle_id 或 app_name", ok=False)
        return _tool_err("新增试用记录需至少提供 bundle_id 或 app_name")
    payload = {
        "bundleId": bid,
        "appName": app_name,
        "planName": (args.get("plan_name") or "").strip(),
        "price": (args.get("price") or "").strip(),
        "country": (args.get("country") or "").strip(),
        "trialDays": args.get("trial_days") if args.get("trial_days") is not None else 3,
        "startedAt": (args.get("started_at") or "").strip() or None,
        "expiresAt": (args.get("expires_at") or "").strip() or None,
        "cancelBy": (args.get("cancel_by") or "").strip() or None,
        "status": (args.get("status") or "active").strip(),
        "linkedSessionId": (args.get("linked_session_id") or "").strip(),
        "reminderAdded": bool(args.get("reminder_added", False)),
        "note": (args.get("note") or "").strip(),
    }
    try:
        created = store.add_trial(payload)
    except Exception as e:
        _write_audit("record_trial", bid or app_name, "新增参数错误: %s" % e, ok=False)
        return _tool_err(str(e))
    _write_audit("record_trial", created["id"], "add %s (%s)" % (created.get("bundleId") or created.get("appName"), created.get("cancelBy")), ok=True)
    c_bid = (created.get("bundleId") or "").strip()
    rd = post_paywall.evaluate_app_readiness(c_bid) if (c_bid and store.get_app(c_bid)) else None
    return _tool_ok({
        "ok": True,
        "trial": created,
        "summary": store.trials_summary(),
        "icsDownloadPath": "/api/trials/%s/reminder.ics" % created["id"],
        "icsPreview": store.build_trial_ics(created),
        "readiness": rd,
    })


_TOOL_DEFS = [
    {
        "name": "list_apps",
        "description": "只读列出本地 App 拆解库中的应用，包含漏斗步数、首墙位置、命中转化/增长/留存套路、Pricing 摘要及营收/RPD 估算。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "按名称/副标题/开发者/Bundle ID 搜索"},
                "category": {"type": "string", "description": "精确按分类过滤"},
                "pattern": {"type": "string", "description": "仅看命中指定套路 ID 的应用，如 trial_timeline、hard_paywall、referral_reward"},
                "paywall_model": {"type": "string", "enum": ["hard", "soft", "freemium", "unknown"], "description": "按主付费墙形态过滤"},
                "max_onboarding_steps": {"type": "integer", "minimum": 0, "description": "仅看引导步数 <= 指定值的已采集应用"},
                "sort": {"type": "string", "enum": ["added", "ratings", "rpd", "estRevenue", "screens"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "get_app_report",
        "description": "读取单款 App 的完整拆解档案（元数据、内购 SKU、Pricing 剖析、商店异动日志、营收/RPD、Chapters 漏斗摘要与缓存差评摘要），支持 JSON 或 Markdown。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "format": {"type": "string", "enum": ["json", "markdown"]},
            },
            "required": ["bundle_id"],
        },
    },
    {
        "name": "get_app_chapters",
        "description": "获取单款 App 的结构化 16 类 Chapters 章节分段、每帧转化/增长/留存套路、OCR 文案、点击坐标与本地 PNG 绝对路径。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "session_id": {"type": "string", "description": "可选：只查看指定流程 ID"},
                "include_ocr": {"type": "boolean", "description": "是否返回 OCR 文本（默认 true）"},
            },
            "required": ["bundle_id"],
        },
    },
    {
        "name": "search_screens",
        "description": "跨全库检索已拆解界面截图，支持按 OCR 文本、页面标签、22 种套路、16 类章节过滤，并返回本地图片文件路径。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "搜索画面内 OCR 文字或笔记关键词"},
                "tag": {"type": "string", "description": "页面标签：paywall/offer/quiz/onboarding/permission/growth/retention/home 等"},
                "pattern": {"type": "string", "description": "套路 ID：trial_timeline/exit_discount/referral_reward/cancel_save_offer 等"},
                "chapter_type": {"type": "string", "description": "章节类型：value_prop/quiz/paywall/exit_offer/growth_loop/retention/cancel_flow 等"},
                "placement": {"type": "string", "description": "变现触发位：cold_launch/exit_offer/feature_gate/usage_quota/winback/settings_upgrade/cancel_save"},
                "bundle_id": {"type": "string", "description": "可选：限定某款 App"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "compare_apps",
        "description": "并排对比 2–6 款竞品的定价周期、Pricing 摘要、营收/RPD、引导首墙节奏及 22 项转化/增长/留存套路打勾矩阵与差异项。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_ids": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 6},
            },
            "required": ["bundle_ids"],
        },
    },
    {
        "name": "get_app_reviews",
        "description": "只读查询已本地缓存的 App Store 公开评价及 7 类差评痛点归纳（billing/price/ads/bug/login/ai_quality/ux）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "max_rating": {"type": "integer", "minimum": 1, "maximum": 5, "description": "只看 <= 该星级评论（默认 5）"},
                "pain_topic": {"type": "string", "description": "按痛点 ID 过滤，如 billing/price/bug"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
            "required": ["bundle_id"],
        },
    },
    {
        "name": "list_collections",
        "description": "只读列出所有专题灵感收藏板（Collections）及其条目数。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_collection",
        "description": "读取指定专题灵感板内收藏的单页截图与整章参考（含 OCR 文案与本地图片路径），支持 JSON 或 Markdown。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string", "description": "灵感板 ID，如 col_paywall"},
                "format": {"type": "string", "enum": ["json", "markdown"]},
            },
            "required": ["collection_id"],
        },
    },
    {
        "name": "get_pricing_analysis",
        "description": "获取单款或多款 App 的 Pricing 深度剖析（等效年/月价、周付溢价倍数、年付省幅、试用天数、折扣 SKU、多地区价格矩阵与商店异动记录）；不传参数时汇总全库排行。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "可选：指定单款应用 Bundle ID"},
                "bundle_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 6, "description": "可选：并排对比 2–6 款应用的 Pricing 细节"},
            },
        },
    },
    {
        "name": "list_store_screenshots",
        "description": "跨全库只读检索本地已缓存的 App Store 官方宣传图（ASO 首图与多地区商店快照对比）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "可选：限定某款 App"},
                "category": {"type": "string", "description": "可选：按应用分类过滤"},
                "country": {"type": "string", "description": "可选：地区代码（如 us/cn/tw/jp），或传 all 展开全部缓存地区快照"},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 15, "description": "可选：每条仅返回前 N 张首图（如 3）"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "list_publishers",
        "description": "按开发者 / 发行商聚合本地资料库的应用矩阵摘要（含已知在线产品线数、累计评分数、总实录页数及单品指标），严格纯本地只读。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "可选：按发行商名称、Dev ID、分类或旗下 App 关键词筛选"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "find_similar_screens",
        "description": "纯离线视觉以图找相似（64-bit dHash + 空间配色 + 章节/套路语义）：支持按本地实录帧查找全库相似参考页，或按已缓存 ASO 宣传图 URL 查找相似构图（只读零外网）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["frame", "aso"], "description": "对比来源类型，默认 frame；仅传 url 时自动按 aso 处理"},
                "bundle_id": {"type": "string", "description": "实录帧所属 App Bundle ID（kind=frame 时必填）"},
                "session_id": {"type": "string", "description": "实录帧所属流程 Session ID（kind=frame 时必填）"},
                "idx": {"type": "integer", "minimum": 1, "description": "实录帧序号 idx（kind=frame 时必填）"},
                "url": {"type": "string", "description": "目标 ASO 宣传图 URL（kind=aso 时必填，仅检索本地缓存指纹）"},
                "same_app": {"type": "boolean", "description": "是否包含同 App 其它流程截图（默认 true）"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 40},
            },
        },
    },
    {
        "name": "diff_app_sessions",
        "description": "纵向对比同一款 App 下两条采集流程（版本迭代、未订阅/已订阅试用态、Web2App vs 原生或地区差异），返回漏斗步数 Delta 与套路/章节增删差异。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "session_a": {"type": "string", "description": "基准流程 Session ID"},
                "session_b": {"type": "string", "description": "对比流程 Session ID"},
            },
            "required": ["bundle_id", "session_a", "session_b"],
        },
    },
    {
        "name": "list_blueprints",
        "description": "只读列出全部新 App 立项蓝图（Blueprints）及其竞品关联、SKU 数与规格包导出记录。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_blueprint",
        "description": "只读读取指定 slug 的新 App 立项蓝图完整配置。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "蓝图标识 slug，如 ai-voice-notes"},
            },
            "required": ["slug"],
        },
    },
    {
        "name": "get_paywall_anatomy",
        "description": "只读查询付费墙/挽留页的版式骨架解构结果（Hero、卖点、社会认同、SKU 卡片、Trial Toggle、CTA、关闭方位与合规页脚）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "可选：限定某款 App"},
                "placement": {"type": "string", "description": "可选：按 7 类变现触发位过滤"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "get_placement_matrix",
        "description": "只读聚合全库或指定竞品的 7 类 Placement 多付费墙触发矩阵（冷启动/关墙挽留/功能拦截/额度耗尽/回访/设置页/取消挽留）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 12, "description": "可选：指定参与对比的应用 Bundle ID 列表"},
            },
        },
    },
    {
        "name": "get_ux_state_machine",
        "description": "只读提取指定 App/流程的去重交互路由状态机、Mermaid stateDiagram-v2、多语 Quiz 决策树及微帧关闭按钮延迟与假加载时长。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "session_id": {"type": "string", "description": "可选：指定流程 Session ID（省略时自动选主代表流程并汇总整应用指标）"},
                "deep_video": {"type": "boolean", "description": "是否对原视频关键窗口抽 5fps 局部精测（默认 false，严格只读零写盘）"},
            },
            "required": ["bundle_id"],
        },
    },
    {
        "name": "extract_design_tokens",
        "description": "只读离线提取指定应用或单帧截图的色彩、WCAG 对比度、主色相与基于 ocrBoxes 的排版 Design Tokens。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "session_id": {"type": "string", "description": "可选：指定流程 Session ID"},
                "idx": {"type": "integer", "minimum": 1, "description": "可选：指定帧序号（与 session_id 配合抽取单帧 Tokens）"},
            },
            "required": ["bundle_id"],
        },
    },
    {
        "name": "check_apple_43_guard",
        "description": "只读执行 Apple Guideline 4.3 视觉防撞脸门禁（支持按 blueprint_slug 预检立项蓝图，或按 bundle_id+session_id+idx / 沙箱内 image_path 查重全库竞品，返回 PASS/WARN/BLOCK）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blueprint_slug": {"type": "string", "description": "可选：立项蓝图 slug"},
                "bundle_id": {"type": "string", "description": "可选：库内帧所属 Bundle ID"},
                "session_id": {"type": "string", "description": "可选：库内帧所属 Session ID"},
                "idx": {"type": "integer", "minimum": 1, "description": "可选：库内帧序号"},
                "image_path": {"type": "string", "description": "可选：DATA_DIR / ~/repos / 临时目录下的本地待检截图路径"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
        },
    },
    {
        "name": "save_teardown",
        "description": "[受控写回] 为指定 App 保存或局部更新 6 维 Teardown 结构化拆解字段（记录审计日志，绝不删除其它数据）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "目标 App Bundle ID"},
                "teardown": {
                    "type": "object",
                    "description": "包含 positioning / differentiation / uxHighlights / monetization / growthRetention / opportunities 的对象",
                },
            },
            "required": ["bundle_id", "teardown"],
        },
    },
    {
        "name": "annotate_screen",
        "description": "[受控写回] 标注单帧截图的页面类型标签、研究笔记或变现触发位 Placement，并自动刷新章节与骨架（绝不删图）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string"},
                "session_id": {"type": "string"},
                "idx": {"type": "integer", "minimum": 1},
                "tags": {"type": "array", "items": {"type": "string"}},
                "note": {"type": "string"},
                "placement": {"type": "string", "description": "7 类触发位之一，传空串表示交回自动推断"},
            },
            "required": ["bundle_id", "session_id", "idx"],
        },
    },
    {
        "name": "add_to_collection",
        "description": "[受控写回] 将单帧或整章参考幂等加入指定专题灵感板（可选自动新建，不提供删除能力）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string", "description": "灵感板 ID，如 col_paywall"},
                "kind": {"type": "string", "enum": ["frame", "chapter"]},
                "bundle_id": {"type": "string"},
                "session_id": {"type": "string"},
                "frame_idx": {"type": "integer", "minimum": 1},
                "chapter_id": {"type": "string"},
                "note": {"type": "string"},
                "create_if_missing": {"type": "boolean"},
                "collection_name": {"type": "string"},
            },
            "required": ["collection_id", "bundle_id", "session_id"],
        },
    },
    {
        "name": "upsert_blueprint",
        "description": "[受控写回] 新建或部分更新新 App 立项蓝图（定位、差异化、参考竞品、SKU 与 Placement 策略）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "蓝图标识 slug"},
                "name": {"type": "string", "description": "新 App 名称"},
                "bundleIdDraft": {"type": "string"},
                "category": {"type": "string"},
                "positioning": {"type": "string"},
                "differentiation": {"type": "string"},
                "mvpScope": {"type": "string"},
                "targetMarkets": {"type": "array", "items": {"type": "string"}},
                "competitorBundleIds": {"type": "array", "items": {"type": "string"}},
                "collectionIds": {"type": "array", "items": {"type": "string"}},
                "pinnedScreens": {"type": "array", "items": {"type": "object"}},
                "monetization": {"type": "object"},
                "analyticsPrefix": {"type": "string"},
                "complianceNotes": {"type": "array", "items": {"type": "string"}},
                "designTokens": {"type": "object", "description": "可选：自定义原创 Design Tokens 与色板"},
            },
        },
    },
    {
        "name": "export_blueprint_specs",
        "description": "[受控写回] 为指定蓝图生成并校验 9 件套研发规格包（PRD/Mermaid/StoreKit/RemoteConfig/CopyBank/Analytics/ReviewChecklist/DesignTokens/Apple43Guard），可选沙箱同步至 ~/repos/<safe_slug>/specs/。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "蓝图 slug"},
                "sync_to_repo_slug": {"type": "string", "description": "可选：安全同步目标仓库文件夹名（仅限小写字母/数字/连字符）"},
            },
            "required": ["slug"],
        },
    },
    {
        "name": "get_research_readiness",
        "description": "只读评估单款 App、多款 App、立项蓝图或全库的调研完备度（Free/Trial 双态覆盖、差评、多区定价、5fps 精测）与临期未取消免费试用预警。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "可选：单款 App Bundle ID"},
                "bundle_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 20, "description": "可选：批量评估多款 App"},
                "blueprint_slug": {"type": "string", "description": "可选：评估指定立项蓝图关联竞品的整体完备度"},
            },
        },
    },
    {
        "name": "get_post_paywall_analysis",
        "description": "只读分析指定 App 在未订阅态 (Free) 与已订阅/试用态 (Trial/Paid) 下的付费后体验、导航结构、设置页收敛度、二次变现及解锁差异。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {"type": "string", "description": "应用 Bundle ID"},
                "free_session_id": {"type": "string", "description": "可选：指定作为对比基准的 Free 流程 ID"},
                "trial_session_id": {"type": "string", "description": "可选：指定作为对比目标的 Trial/Paid 流程 ID"},
            },
            "required": ["bundle_id"],
        },
    },
    {
        "name": "list_trials",
        "description": "只读查询免费试用订阅防忘取消台账及紧迫度汇总（支持按 active/urgent/overdue/expired/cancelled/converted 过滤），帮助调研前中后避免遗漏取消试用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["all", "active", "urgent", "overdue", "expired", "cancelled", "converted"], "description": "过滤状态，默认 all"},
                "bundle_id": {"type": "string", "description": "可选：限定某款 App"},
            },
        },
    },
    {
        "name": "record_trial",
        "description": "[受控写回] 登记新的竞品免费试用防忘取消提醒，或更新已有试用状态（如标记 cancelled 已取消续订；永久禁用删除）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trial_id": {"type": "string", "description": "可选：传入既有试用 ID 时执行局部更新，不传则新建"},
                "bundle_id": {"type": "string"},
                "app_name": {"type": "string"},
                "plan_name": {"type": "string"},
                "price": {"type": "string"},
                "country": {"type": "string"},
                "trial_days": {"type": "integer", "minimum": 1, "maximum": 90},
                "started_at": {"type": "string", "description": "YYYY-MM-DD"},
                "expires_at": {"type": "string", "description": "YYYY-MM-DD（可选，显式覆盖扣费日）"},
                "cancel_by": {"type": "string", "description": "YYYY-MM-DD"},
                "status": {"type": "string", "enum": ["active", "cancelled", "converted", "expired"]},
                "linked_session_id": {"type": "string"},
                "reminder_added": {"type": "boolean", "description": "是否已在系统日历/提醒事项完成标记"},
                "note": {"type": "string"},
            },
        },
    },
]

_TOOL_HANDLERS = {
    "list_apps": _tool_list_apps,
    "get_app_report": _tool_get_app_report,
    "get_app_chapters": _tool_get_app_chapters,
    "search_screens": _tool_search_screens,
    "compare_apps": _tool_compare_apps,
    "get_app_reviews": _tool_get_app_reviews,
    "list_collections": _tool_list_collections,
    "get_collection": _tool_get_collection,
    "get_pricing_analysis": _tool_get_pricing_analysis,
    "list_store_screenshots": _tool_list_store_screenshots,
    "list_publishers": _tool_list_publishers,
    "find_similar_screens": _tool_find_similar_screens,
    "diff_app_sessions": _tool_diff_app_sessions,
    "list_blueprints": _tool_list_blueprints,
    "get_blueprint": _tool_get_blueprint,
    "get_paywall_anatomy": _tool_get_paywall_anatomy,
    "get_placement_matrix": _tool_get_placement_matrix,
    "get_ux_state_machine": _tool_get_ux_state_machine,
    "extract_design_tokens": _tool_extract_design_tokens,
    "check_apple_43_guard": _tool_check_apple_43_guard,
    "save_teardown": _tool_save_teardown,
    "annotate_screen": _tool_annotate_screen,
    "add_to_collection": _tool_add_to_collection,
    "upsert_blueprint": _tool_upsert_blueprint,
    "export_blueprint_specs": _tool_export_blueprint_specs,
    "get_research_readiness": _tool_get_research_readiness,
    "get_post_paywall_analysis": _tool_get_post_paywall_analysis,
    "list_trials": _tool_list_trials,
    "record_trial": _tool_record_trial,
}


# ---------- 只读 MCP Resources ----------

def _list_resources():
    res = [
        {"uri": "appr://library/summary", "name": "应用库总览", "description": "已收录全部应用的漏斗画像、转化套路与 RPD 汇总", "mimeType": "application/json"},
        {"uri": "appr://collections", "name": "专题灵感板清单", "description": "全部专题灵感收藏板元数据", "mimeType": "application/json"},
        {"uri": "appr://blueprints", "name": "立项蓝图清单", "description": "全部 0→1 新 App 立项蓝图摘要", "mimeType": "application/json"},
        {"uri": "appr://trials", "name": "免费试用防忘台账", "description": "全部竞品试用订阅取消倒计时与紧迫度状态", "mimeType": "application/json"},
    ]
    for bid in store.list_app_ids():
        app = store.get_app(bid) or {}
        res.append({
            "uri": "appr://apps/%s/report.md" % urllib.parse.quote(bid, safe=""),
            "name": "%s 拆解报告" % (app.get("name") or bid),
            "description": "应用商店 SKU、漏斗章节与差评痛点 Markdown 报告",
            "mimeType": "text/markdown",
        })
    for bp in blueprints.list_blueprints():
        slug = bp.get("slug") or ""
        if slug:
            res.append({
                "uri": "appr://blueprints/%s/prd.md" % urllib.parse.quote(slug, safe=""),
                "name": "%s 立项 PRD" % (bp.get("name") or slug),
                "description": "立项蓝图 PRD 与差异化规格预览",
                "mimeType": "text/markdown",
            })
    return res


def _read_resource(uri):
    if uri == "appr://library/summary":
        rows = [r for r in (_app_row(bid) for bid in store.list_app_ids()) if r]
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps({"apps": rows}, ensure_ascii=False, indent=2)}]}
    if uri == "appr://collections":
        cols = store.list_collections(readonly=True)
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps({"collections": cols}, ensure_ascii=False, indent=2)}]}
    if uri == "appr://blueprints":
        bps = blueprints.list_blueprints()
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps({"blueprints": bps}, ensure_ascii=False, indent=2)}]}
    if uri == "appr://trials":
        return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps({"summary": store.trials_summary(), "trials": store.list_trials()}, ensure_ascii=False, indent=2)}]}
    bp_prefix = "appr://blueprints/"
    bp_suffix = "/prd.md"
    if uri.startswith(bp_prefix) and uri.endswith(bp_suffix):
        slug = urllib.parse.unquote(uri[len(bp_prefix):-len(bp_suffix)])
        try:
            bp = blueprints.get_blueprint(slug)
        except RuntimeError:
            bp = None
        if bp:
            comp_apps, s_map, r_map = blueprints._load_competitor_bundle(bp.get("competitorBundleIds") or [])
            rc = monetization.generate_paywall_remote_config(bp, comp_apps)
            md = blueprints._build_prd_markdown(bp, comp_apps, s_map, r_map, rc)
            return {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": md}]}
    prefix = "appr://apps/"
    suffix = "/report.md"
    if uri.startswith(prefix) and uri.endswith(suffix):
        raw_bid = uri[len(prefix):-len(suffix)]
        bid = urllib.parse.unquote(raw_bid)
        md = store.export_app_markdown(bid)
        if md is not None:
            return {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": md}]}
    return None


def handle_message(msg):
    """处理单条 JSON-RPC 2.0 消息；仅对包含 id 的请求返回响应（内部也可供测试直接调用）。"""
    if not isinstance(msg, dict):
        return
    req_id = msg.get("id")
    is_req = "id" in msg and req_id is not None
    method = msg.get("method") or ""
    raw_params = msg.get("params")
    if raw_params is not None and not isinstance(raw_params, dict):
        if is_req:
            _send_error(req_id, -32602, "params 必须为对象")
        return
    params = raw_params or {}

    # 通知无需响应
    if not is_req:
        return

    try:
        if method == "initialize":
            client_ver = (params.get("protocolVersion") or "").strip()
            ver = client_ver if client_ver in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
            _send_result(req_id, {
                "protocolVersion": ver,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": SERVER_INFO,
                "instructions": "App 拆解库本地 MCP v2.2.0：支持 23 个只读调研工具（含完备度门禁/付费后体验对比/试用防忘台账/状态机/Quiz 树/微帧延迟/Design Tokens/4.3 防撞脸门禁/蓝图/Placement 矩阵与 Paywall 骨架）及 6 个白名单受控写回工具（Teardown/精标/收藏/蓝图更新/9件套导出/试用台账登记，永久禁用删除与主动外网请求，全写操作落盘审计日志）。",
            })
        elif method == "ping":
            _send_result(req_id, {})
        elif method == "tools/list":
            _send_result(req_id, {"tools": _TOOL_DEFS})
        elif method == "tools/call":
            name = (params.get("name") or "").strip()
            fn = _TOOL_HANDLERS.get(name)
            if not fn:
                _send_error(req_id, -32601, "未知工具: %s" % name)
                return
            raw_args = params.get("arguments")
            if raw_args is None:
                raw_args = {}
            if not isinstance(raw_args, dict):
                _send_result(req_id, _tool_err("tools/call 的 arguments 必须是 JSON 对象"))
                return
            try:
                result = fn(raw_args)
            except (ValueError, LookupError, KeyError, TypeError, RuntimeError) as te:
                result = _tool_err(str(te))
            _send_result(req_id, result)
        elif method == "resources/list":
            _send_result(req_id, {"resources": _list_resources()})
        elif method == "resources/templates/list":
            _send_result(req_id, {
                "resourceTemplates": [
                    {
                        "uriTemplate": "appr://apps/{bundleId}/report.md",
                        "name": "应用拆解 Markdown 报告",
                        "mimeType": "text/markdown",
                    },
                    {
                        "uriTemplate": "appr://blueprints/{slug}/prd.md",
                        "name": "立项蓝图 PRD 规格文档",
                        "mimeType": "text/markdown",
                    },
                ],
            })
        elif method == "resources/read":
            uri = (params.get("uri") or "").strip()
            out = _read_resource(uri)
            if out is None:
                _send_error(req_id, -32002, "未找到资源: %s" % uri)
                return
            _send_result(req_id, out)
        else:
            _send_error(req_id, -32601, "不支持的方法: %s" % method)
    except Exception as e:
        _log("error on %s: %s" % (method, e))
        _send_error(req_id, -32603, "内部执行异常: %s" % e)


def serve_stdio():
    while True:
        raw_line = sys.stdin.buffer.readline()
        if not raw_line:
            break
        text = raw_line.decode("utf-8", errors="replace").strip()
        if not text:
            continue
        try:
            msg = json.loads(text)
        except ValueError as e:
            _send_error(None, -32700, "JSON 解析失败: %s" % e)
            continue
        handle_message(msg)


if __name__ == "__main__":
    serve_stdio()
