"""旧拆解库 (AppFlowResearch) 只读幂等迁移器（Python 3.9 兼容）。

从 ~/Library/Application Support/AppFlowResearch/library.sqlite3 与 media/ 只读读取历史 study/step/视频，
自动匹配或建档目标 App，按时间顺序迁移帧图与视频，并运行章节、Placement 与 Paywall 版式分析。
绝不修改或删除原库任何文件；依赖 legacyStudyId 保证重复执行 100% 幂等。
"""
import os
import re
import shutil
import sqlite3
import sys
import urllib.parse

from PIL import Image

from . import appstore, capture, chapters, store, watch_inbox

DEFAULT_LEGACY_DIR = os.path.expanduser("~/Library/Application Support/AppFlowResearch")

_APP_ID_IN_URL_RE = re.compile(r"/id(\d{6,14})")
_DIGITS_RE = re.compile(r"^(\d{6,14})$")
_LANG_NORMALIZE = {
    "es": "es-ES",
    "zh-hant": "zh-Hant-TW",
    "zh-tw": "zh-Hant-TW",
    "zh-hk": "zh-Hant-HK",
    "zh-hans": "zh-Hans-CN",
    "zh-cn": "zh-Hans-CN",
    "en": "en-US",
    "ja": "ja-JP",
    "ko": "ko-KR",
}


def _extract_track_id(app_ref):
    raw = (app_ref or "").strip()
    if not raw:
        return ""
    m = _DIGITS_RE.match(raw)
    if m:
        return m.group(1)
    m2 = _APP_ID_IN_URL_RE.search(raw)
    return m2.group(1) if m2 else ""


def _extract_country_from_ref(app_ref, lang):
    raw = (app_ref or "").strip()
    if raw.startswith("http"):
        m = re.search(r"apps\.apple\.com/([a-z]{2})/app/", raw, re.I)
        if m:
            return m.group(1).lower()
    ll = (lang or "").lower()
    if "jp" in ll or ll.startswith("ja"):
        return "jp"
    if "tw" in ll or "hant" in ll:
        return "tw"
    if "hk" in ll:
        return "hk"
    if "cn" in ll or "hans" in ll:
        return "cn"
    if "kr" in ll or ll.startswith("ko"):
        return "kr"
    if "es" in ll:
        return "es"
    return "us"


def _normalize_lang(lang):
    raw = (lang or "").strip()
    if not raw:
        return ""
    if raw in store.LANG_MAP:
        return raw
    return _LANG_NORMALIZE.get(raw.lower(), raw)


def _guess_app_name_from_title(title, track_id):
    raw = (title or "").strip()
    for sep in ("·", "-", "—", "|", "："):
        if sep in raw:
            part = raw.split(sep, 1)[0].strip()
            part = re.sub(r"\s*(日文|英文|繁中|简中|西班牙语).*$", "", part).strip()
            if part:
                return part
    return raw or ("App %s" % track_id)


def _build_track_id_index():
    idx = {}
    for bid in store.list_app_ids():
        app = store.get_app(bid) or {}
        tid = str(app.get("trackId") or "").strip()
        if tid:
            idx[tid] = app.get("bundleId") or bid
    return idx


def _ensure_target_app(track_id, title, app_ref, lang, track_index, offline=False):
    tid = str(track_id or "").strip()
    if tid and tid in track_index:
        return track_index[tid], False

    country = _extract_country_from_ref(app_ref, lang)
    if tid and not offline:
        try:
            countries = [country] + [c for c in appstore.DEFAULT_COUNTRIES if c != country]
            built = appstore.build_app(track_id=tid, countries=countries)
            bid = built.get("bundleId")
            if bid:
                track_index[tid] = bid
                return bid, True
        except Exception:
            pass

    fallback_bid = ("legacy.app.%s" % tid) if tid else ("legacy.app.%s" % store.safe_id(title or "unknown").lower())
    existing = store.get_app(fallback_bid)
    if existing:
        if tid:
            track_index[tid] = fallback_bid
        return fallback_bid, False

    app_data = {
        "bundleId": fallback_bid,
        "trackId": int(tid) if tid.isdigit() else None,
        "name": _guess_app_name_from_title(title, tid),
        "category": "Utilities",
        "platform": "ios",
        "inStore": False,
        "storeCountry": country,
        "targetLanguage": _normalize_lang(lang),
        "storeUrl": app_ref if (app_ref or "").startswith("http") else (("https://apps.apple.com/%s/app/id%s" % (country, tid)) if tid else ""),
        "notes": "由旧拆解库 (AppFlowResearch) 自动建档迁入",
    }
    store.save_app(app_data)
    if tid:
        track_index[tid] = fallback_bid
    return fallback_bid, True


def _find_step_image(legacy_dir, study_id, img_name):
    if not img_name:
        return ""
    candidates = [
        os.path.join(legacy_dir, "media", study_id, "frames", img_name),
        os.path.join(legacy_dir, "media", study_id, img_name),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return ""


def import_legacy_studies(legacy_dir=None, offline=False, run_ocr_boxes_backfill=False, limit=None):
    """只读迁入旧库 AppFlowResearch 的全部 study/step/原视频，按 legacyStudyId 保证幂等。"""
    src_dir = os.path.abspath(os.path.expanduser(legacy_dir or DEFAULT_LEGACY_DIR))
    db_path = os.path.join(src_dir, "library.sqlite3")
    if not os.path.isfile(db_path):
        raise RuntimeError("找不到旧拆解库数据库: %s" % db_path)

    existing_legacy_ids = set()
    for bid in store.list_app_ids():
        for s in store.list_sessions(bid):
            lid = (s.get("legacyStudyId") or "").strip()
            if lid:
                existing_legacy_ids.add(lid)

    track_index = _build_track_id_index()
    uri = "file:%s?mode=ro" % urllib.parse.quote(db_path)
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        studies = con.execute(
            "SELECT id, title, language, store, version, app_ref, filename, created, state, duration "
            "FROM study ORDER BY created ASC, id ASC"
        ).fetchall()
        if limit is not None and int(limit) > 0:
            studies = studies[:int(limit)]

        imported = 0
        skipped = 0
        imported_frames = 0
        apps_created = 0
        details = []

        for st in studies:
            study_id = str(st["id"])
            title = (st["title"] or "").strip() or ("旧拆解 %s" % study_id[:8])
            if study_id in existing_legacy_ids:
                skipped += 1
                details.append({"studyId": study_id, "title": title, "status": "skipped", "reason": "already_imported"})
                continue

            lang = _normalize_lang(st["language"])
            app_ref = st["app_ref"] or ""
            tid = _extract_track_id(app_ref)
            bid, created_app = _ensure_target_app(tid, title, app_ref, lang, track_index, offline=offline)
            if created_app:
                apps_created += 1

            vid_src = os.path.join(src_dir, "media", study_id, "recording.mp4")
            has_vid = os.path.isfile(vid_src)
            inferred_sub = watch_inbox._infer_sub_state_from_filename(title)
            sess = store.create_session(
                bid,
                title,
                device="legacy",
                device_name="旧拆解库迁入",
                device_kind="legacy",
                video_file="video.mp4" if has_vid else None,
                source="legacy_import",
                language=lang,
                mode="legacy-import",
                sub_state=inferred_sub,
                legacy_study_id=study_id,
                ingest_source="legacy_import",
            )
            sid = sess["id"]
            sess_dir = os.path.join(store.sessions_dir(bid), sid)
            if has_vid:
                shutil.copyfile(vid_src, os.path.join(sess_dir, "video.mp4"))

            steps = con.execute(
                "SELECT id, time, image, text, kind, note FROM step WHERE study_id=? ORDER BY time ASC, id ASC",
                (study_id,),
            ).fetchall()

            prev_has_home = False
            sess_frames_count = 0
            warnings = []
            for sp in steps:
                img_path = _find_step_image(src_dir, study_id, sp["image"])
                if not img_path:
                    continue
                try:
                    with Image.open(img_path) as img:
                        img.load()
                        t_sec = float(sp["time"] or 0.0)
                        frame, png_path, _ = capture._save_processed_frame(
                            bid, sid, img, t_sec, manual=False, crop_bezel=False, trigger="legacy_import"
                        )
                except Exception as e:
                    msg = "[legacy_import] 跳过损坏帧 (%s / %s): %s" % (study_id, sp["image"], e)
                    print(msg, file=sys.stderr)
                    warnings.append(msg)
                    continue
                sess_frames_count += 1
                ocr_text = (sp["text"] or "").strip()
                boxes = []
                if run_ocr_boxes_backfill or not ocr_text:
                    res = capture.run_ocr_boxes(png_path)
                    if not ocr_text and (res.get("text") or "").strip():
                        ocr_text = (res.get("text") or "").strip()
                    boxes = capture.compact_ocr_boxes(res.get("boxes"))

                patch = {}
                if ocr_text:
                    patch["ocrText"] = ocr_text
                if boxes:
                    patch["ocrBoxes"] = boxes
                if (sp["note"] or "").strip():
                    patch["note"] = (sp["note"] or "").strip()
                if ocr_text:
                    tags = capture.infer_tags_from_text(ocr_text, idx=sess_frames_count, prev_has_home=prev_has_home)
                    if tags:
                        patch["tags"] = tags
                        patch["manualTags"] = False
                        if "home" in tags:
                            prev_has_home = True
                if patch:
                    store.update_frame(bid, sid, frame["idx"], patch)

            if sess_frames_count == 0 and not has_vid:
                store.delete_session(bid, sid)
                skipped += 1
                details.append({"studyId": study_id, "title": title, "status": "skipped", "reason": "no_valid_media", "warnings": warnings})
                continue

            sess_patch = {"endedAt": store.now_iso()}
            if st["duration"]:
                try:
                    sess_patch["videoDuration"] = round(float(st["duration"]), 2)
                except (TypeError, ValueError):
                    pass
            ver_str = (st["version"] or "").strip()
            if ver_str:
                sess_patch["notes"] = "原版本记录: %s" % ver_str
            store.update_session(bid, sid, sess_patch)

            with store._lock:
                cur_sess = store.get_session(bid, sid)
                if cur_sess:
                    capture.compute_stage_ranges(cur_sess)
                    chapters.analyze_session(cur_sess)
                    store.save_session(bid, cur_sess)

            existing_legacy_ids.add(study_id)
            imported += 1
            imported_frames += sess_frames_count
            details.append({
                "studyId": study_id,
                "title": title,
                "bundleId": bid,
                "sessionId": sid,
                "frames": sess_frames_count,
                "hasVideo": has_vid,
                "status": "imported",
            })

        return {
            "sourceDir": src_dir,
            "totalStudies": len(studies),
            "imported": imported,
            "skipped": skipped,
            "importedFrames": imported_frames,
            "appsCreated": apps_created,
            "details": details,
        }
    finally:
        con.close()
