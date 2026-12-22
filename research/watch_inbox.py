"""AirDrop / 录屏监听收件箱 (Watch Folder) 轻量引擎（Python 3.9 兼容）。

只随 ./appr serve 进程内后台线程或 ./appr ingest-inbox 手动运行，绝不注册系统 LaunchAgent。
支持：
1. 自动监测收件箱目录中完成写入的 .mov / .mp4 / .m4v 视频，基于 SHA-256 防重复入库；
2. 结合文件名与首帧 Vision OCR 自动匹配库中目标 App 并触发抽帧拆解；
3. 无法自动识别的视频安全移入待指派收件箱 (pending)，等待在网页或 CLI 一键归属。
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

from PIL import Image

from . import capture, store

_VIDEO_EXTS = (".mp4", ".mov", ".m4v")
_DEFAULT_CFG = {
    "enabled": False,
    "dir": "",
    "fps": 2.0,
    "sensitivity": 0.02,
    "pollIntervalSec": 5,
}
_size_probe_cache = {}
_scan_lock = threading.Lock()


def get_config():
    raw = store._read(store.watch_config_path()) or {}
    cfg = dict(_DEFAULT_CFG)
    for k in ("enabled", "dir", "fps", "sensitivity", "pollIntervalSec"):
        if k in raw and raw[k] is not None:
            cfg[k] = raw[k]
    cfg["enabled"] = bool(cfg.get("enabled"))
    cfg["fps"] = max(0.5, min(5.0, float(cfg.get("fps") or 2.0)))
    cfg["sensitivity"] = max(0.005, min(0.2, float(cfg.get("sensitivity") or 0.02)))
    cfg["pollIntervalSec"] = max(2, min(120, int(cfg.get("pollIntervalSec") or 5)))
    raw_dir = (cfg.get("dir") or "").strip()
    cfg["dir"] = os.path.abspath(os.path.expanduser(raw_dir)) if raw_dir else store.inbox_dir()
    return cfg


def update_config(patch):
    with store._lock:
        cur = get_config()
        if "enabled" in patch:
            cur["enabled"] = bool(patch["enabled"])
        if "dir" in patch:
            d = (patch.get("dir") or "").strip()
            cur["dir"] = os.path.abspath(os.path.expanduser(d)) if d else store.inbox_dir()
        if "fps" in patch and patch["fps"] not in (None, ""):
            cur["fps"] = max(0.5, min(5.0, float(patch["fps"])))
        if "sensitivity" in patch and patch["sensitivity"] not in (None, ""):
            cur["sensitivity"] = max(0.005, min(0.2, float(patch["sensitivity"])))
        if "pollIntervalSec" in patch and patch["pollIntervalSec"] not in (None, ""):
            cur["pollIntervalSec"] = max(2, min(120, int(patch["pollIntervalSec"])))
        store._write(store.watch_config_path(), cur)
    if cur["enabled"]:
        watcher.start_if_enabled()
    else:
        watcher.stop()
    return cur


def _load_state():
    st = store._read(store.watch_state_path()) or {}
    return {
        "processed": dict(st.get("processed") or {}),
        "pending": list(st.get("pending") or []),
        "lastScanAt": st.get("lastScanAt") or "",
        "lastError": st.get("lastError") or "",
    }


def _save_state(st):
    store._write(store.watch_state_path(), st)


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _is_file_stable(path):
    try:
        st = os.stat(path)
    except OSError:
        _size_probe_cache.pop(path, None)
        return False
    size = st.st_size
    if size <= 0:
        return False
    now = time.time()
    if len(_size_probe_cache) > 512:
        stale = [k for k, v in _size_probe_cache.items() if (now - v[1]) > 3600 or not os.path.exists(k)]
        for k in stale:
            _size_probe_cache.pop(k, None)
    prev = _size_probe_cache.get(path)
    _size_probe_cache[path] = (size, now)
    if prev and prev[0] == size and (now - prev[1]) >= 1.0:
        return True
    if (now - st.st_mtime) >= 2.0:
        return True
    return False


def _token_in_text(tk, text_low):
    if not tk or not text_low:
        return False
    if len(tk) <= 3:
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(tk) + r"(?![a-z0-9])", text_low))
    return tk in text_low


def _match_bundle_id(filename, ocr_text=""):
    """结合文件名与首帧 OCR 文本匹配现有库内应用，返回 (best_bid, suggested_bids)。"""
    fn_low = os.path.splitext(filename or "")[0].lower()
    ocr_low = (ocr_text or "").lower()
    scores = []
    for bid in store.list_app_ids():
        app = store.get_app(bid) or {}
        real_bid = app.get("bundleId") or bid
        name = (app.get("name") or "").strip()
        sc = 0
        if real_bid.lower() in fn_low or store.safe_id(real_bid).lower() in fn_low:
            sc += 100
        # 提取应用主名（冒号/破折号前核心品牌词）
        tokens = [real_bid.split(".")[-1].lower()]
        if name:
            head = re.split(r"[:：\-—·|]", name, maxsplit=1)[0].strip().lower()
            if len(head) >= 2:
                tokens.append(head)
            for w in re.split(r"[\s:：\-—·|]+", name.lower()):
                if len(w) >= 3 and w not in ("app", "pro", "free", "the", "for", "and", "clean", "now"):
                    tokens.append(w)
        for tk in set(tokens):
            if len(tk) < 2:
                continue
            if _token_in_text(tk, fn_low):
                sc += 40 + min(20, len(tk))
            if ocr_low and _token_in_text(tk, ocr_low):
                sc += 25 + min(15, len(tk))
        if sc > 0:
            scores.append((sc, real_bid))
    scores.sort(key=lambda x: (-x[0], x[1]))
    suggested = [x[1] for x in scores[:5]]
    if scores and scores[0][0] >= 35:
        if len(scores) == 1 or scores[0][0] - scores[1][0] >= 15:
            return scores[0][1], suggested
    return "", suggested


def _extract_probe_preview(video_path, thumb_dst=None):
    """从未知视频提取首帧缩略图与 OCR 样本文本，用于辅助识别 App。"""
    if not os.path.isfile(capture.HELPER_BIN):
        return "", False
    tmpdir = tempfile.mkdtemp(prefix="appr_probe_")
    try:
        proc = subprocess.run(
            [capture.HELPER_BIN, "frames", video_path, tmpdir, "0.5"],
            capture_output=True, text=True, timeout=45,
        )
        if proc.returncode != 0:
            return "", False
        frames = sorted(f for f in os.listdir(tmpdir) if f.endswith(".jpg"))
        if not frames:
            return "", False
        texts = []
        thumb_saved = False
        for idx, fn in enumerate(frames[:2]):
            fp = os.path.join(tmpdir, fn)
            if idx == 0 and thumb_dst:
                os.makedirs(os.path.dirname(thumb_dst), exist_ok=True)
                with Image.open(fp) as raw_im:
                    img = raw_im.convert("RGB")
                img.thumbnail((360, 1000), Image.LANCZOS)
                img.save(thumb_dst, quality=82)
                thumb_saved = True
            res = capture.run_ocr_boxes(fp)
            if (res.get("text") or "").strip():
                texts.append(res["text"].strip())
        return "\n".join(texts)[:800], thumb_saved
    except Exception:
        return "", False
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _move_to_processed(inbox_root, src_path):
    proc_dir = os.path.join(inbox_root, "processed")
    os.makedirs(proc_dir, exist_ok=True)
    base = os.path.basename(src_path)
    dst = os.path.join(proc_dir, base)
    if os.path.exists(dst):
        stem, ext = os.path.splitext(base)
        dst = os.path.join(proc_dir, "%s_%s%s" % (stem, time.strftime("%Y%m%d%H%M%S"), ext))
    shutil.move(src_path, dst)
    return dst


_DEVICE_MODEL_RE = re.compile(
    r"(?<![a-z0-9])(?:iphone|ipad|macbook|watch|apple)(?:[\s_-]*(?:\d+|pro|max|plus|air|mini|ultra))*(?![a-z0-9])",
    re.I,
)
_SUB_FREE_EXCLUSION_RE = re.compile(
    r"(?<![a-z0-9])(?:free|unsub(?:scribed)?|onboarding|paywall)(?![a-z0-9])|未订阅|未訂閱|引导|引導|付费墙|付費牆|免费墙|免費牆|免费试用付费墙",
    re.I,
)
_SUB_PAID_RE = re.compile(
    r"(?<![a-z0-9])(?:paid|purchased|subscribed)(?![a-z0-9])|已付费|已付費|已购买|已購買",
    re.I,
)
_SUB_TRIAL_RE = re.compile(
    r"(?<![a-z0-9])(?:trial|unlocked|pro[\s_-]*(?:flow|mode|state|unlocked|trial)|trial[\s_-]*flow)(?![a-z0-9])|试用|試用|已订阅|已訂閱|会员态|會員態",
    re.I,
)


def _infer_sub_state_from_filename(filename, app_name=""):
    """根据录屏文件名自动识别订阅阶段（free / trial / paid），避免被机型或应用名中的 Pro 误判。"""
    stem = os.path.splitext(filename or "")[0]
    cleaned = stem
    if app_name:
        app_norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", app_name.lower()).strip()
        if app_norm:
            cleaned_space = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", cleaned.lower())
            cleaned = cleaned_space.replace(app_norm, " ")
    cleaned = _DEVICE_MODEL_RE.sub(" ", cleaned)
    if _SUB_PAID_RE.search(cleaned):
        return "paid"
    if _SUB_FREE_EXCLUSION_RE.search(cleaned):
        return "free"
    if _SUB_TRIAL_RE.search(cleaned):
        return "trial"
    return "free"


def scan_once(inbox_path=None, force_bundle_id=None, check_stability=True, sub_state=None, paired_session_id=""):
    """扫描收件箱并处理新录屏；返回本次扫描统计。"""
    force_bid = (force_bundle_id or "").strip()
    if force_bid and not store.get_app(force_bid):
        raise LookupError("目标应用不存在: %s" % force_bid)
    if sub_state not in (None, "") and not store.normalize_sub_state(sub_state, ""):
        raise ValueError("无效的订阅状态: %s（仅支持 free / trial / paid）" % sub_state)

    with _scan_lock:
        cfg = get_config()
        root = os.path.abspath(os.path.expanduser(inbox_path or cfg["dir"]))
        os.makedirs(root, exist_ok=True)
        st = _load_state()
        imported = []
        pending_added = []
        skipped = []
        errors = []

        for entry in sorted(os.listdir(root)):
            if entry.startswith(".") or entry.endswith(".tmp"):
                continue
            fpath = os.path.join(root, entry)
            if not os.path.isfile(fpath):
                continue
            ext = os.path.splitext(entry)[1].lower()
            if ext not in _VIDEO_EXTS:
                continue
            if check_stability and not _is_file_stable(fpath):
                skipped.append({"file": entry, "reason": "writing"})
                continue

            probe_tmp_dir = None
            try:
                sha = _file_sha256(fpath)
                if sha in st["processed"]:
                    _move_to_processed(root, fpath)
                    skipped.append({"file": entry, "reason": "duplicate_sha256", "bundleId": st["processed"][sha].get("bundleId")})
                    continue

                bid = force_bid
                suggested = []
                ocr_sample = ""
                probe_thumb = ""
                if not bid:
                    bid, suggested = _match_bundle_id(entry, "")
                if not bid:
                    probe_tmp_dir = tempfile.mkdtemp(prefix="appr_pth_")
                    probe_thumb = os.path.join(probe_tmp_dir, "thumb.jpg")
                    ocr_sample, has_pthumb = _extract_probe_preview(fpath, thumb_dst=probe_thumb)
                    if not has_pthumb:
                        probe_thumb = ""
                    bid, suggested = _match_bundle_id(entry, ocr_sample)

                target_app = store.get_app(bid) if bid else None
                if bid and target_app:
                    inferred_sub = store.normalize_sub_state(sub_state, "") or _infer_sub_state_from_filename(
                        entry, app_name=(target_app.get("name") or "")
                    )
                    pair_sid = (paired_session_id or "").strip()
                    sess_name = "收件箱自动拆解 · %s" % os.path.splitext(entry)[0][:40]
                    sess = capture.import_video_session(
                        bid, fpath, ext=ext, name=sess_name,
                        fps=cfg["fps"], sensitivity=cfg["sensitivity"],
                        crop_bezel=True, auto_tag=True, ingest_source="watch_folder",
                        sub_state=inferred_sub, paired_session_id=pair_sid,
                    )
                    archived = _move_to_processed(root, fpath)
                    st["processed"][sha] = {
                        "bundleId": bid,
                        "sessionId": sess["id"],
                        "subState": inferred_sub,
                        "pairedSessionId": pair_sid,
                        "file": entry,
                        "archivedPath": archived,
                        "at": store.now_iso(),
                    }
                    _save_state(st)
                    imported.append({
                        "file": entry, "bundleId": bid, "sessionId": sess["id"],
                        "subState": inferred_sub, "pairedSessionId": pair_sid,
                        "frames": len(sess.get("frames") or []),
                    })
                else:
                    # 放入待指派收件箱
                    existing_pend = next((p for p in st["pending"] if p.get("sha256") == sha), None)
                    if existing_pend:
                        if os.path.isfile(existing_pend.get("storedPath") or ""):
                            _move_to_processed(root, fpath)
                        else:
                            os.makedirs(os.path.dirname(existing_pend["storedPath"]), exist_ok=True)
                            shutil.move(fpath, existing_pend["storedPath"])
                        skipped.append({"file": entry, "reason": "already_pending"})
                        continue
                    item_id = "pend_%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), sha[:8])
                    pdir = os.path.join(store.DATA_DIR, "inbox_pending", item_id)
                    os.makedirs(pdir, exist_ok=True)
                    stored_vid = os.path.join(pdir, "video" + ext)
                    shutil.move(fpath, stored_vid)
                    thumb_path = os.path.join(pdir, "thumb.jpg")
                    if probe_thumb and os.path.isfile(probe_thumb):
                        shutil.move(probe_thumb, thumb_path)
                        has_thumb = True
                    else:
                        probe_txt, has_thumb = _extract_probe_preview(stored_vid, thumb_dst=thumb_path)
                        if probe_txt and not ocr_sample:
                            ocr_sample = probe_txt
                        _, suggested = _match_bundle_id(entry, ocr_sample)
                    sug_sub = store.normalize_sub_state(sub_state, "") or _infer_sub_state_from_filename(entry)
                    pend = {
                        "id": item_id,
                        "filename": entry,
                        "ext": ext,
                        "sha256": sha,
                        "storedPath": stored_vid,
                        "thumbUrl": ("/data/inbox_pending/%s/thumb.jpg" % item_id) if has_thumb else "",
                        "ocrSample": ocr_sample[:320],
                        "suggestedBundleIds": suggested,
                        "suggestedSubState": sug_sub,
                        "addedAt": store.now_iso(),
                    }
                    st["pending"].insert(0, pend)
                    _save_state(st)
                    pending_added.append(pend)
            except Exception as e:
                errors.append({"file": entry, "error": str(e)})
            finally:
                if probe_tmp_dir:
                    shutil.rmtree(probe_tmp_dir, ignore_errors=True)

        st["lastScanAt"] = store.now_iso()
        st["lastError"] = errors[0]["error"] if errors else ""
        _save_state(st)
        return {
            "dir": root,
            "imported": imported,
            "pendingAdded": pending_added,
            "skipped": skipped,
            "errors": errors,
        }


def assign_pending(item_id, bundle_id, sub_state="", paired_session_id=""):
    """将待指派录屏分配给指定 App 并完成抽帧、OCR 与章节分析。"""
    bid = (bundle_id or "").strip()
    target_app = store.get_app(bid) if bid else None
    if not bid or not target_app:
        raise LookupError("请先选择资料库中存在的目标 App")
    if sub_state not in (None, "") and not store.normalize_sub_state(sub_state, ""):
        raise ValueError("无效的订阅状态: %s（仅支持 free / trial / paid）" % sub_state)
    with _scan_lock:
        cfg = get_config()
        st = _load_state()
        target = next((x for x in st["pending"] if x.get("id") == item_id), None)
        if not target:
            raise LookupError("找不到待指派录屏记录: %s" % item_id)
        vid_path = target.get("storedPath") or ""
        if not os.path.isfile(vid_path):
            raise RuntimeError("待指派录屏文件不存在: %s" % vid_path)

        eff_sub = store.normalize_sub_state(sub_state or target.get("suggestedSubState"), "free")
        pair_sid = (paired_session_id or "").strip()
        sess_name = "收件箱指派 · %s" % os.path.splitext(target.get("filename") or "录屏")[0][:40]
        sess = capture.import_video_session(
            bid, vid_path, ext=target.get("ext") or ".mp4", name=sess_name,
            fps=cfg["fps"], sensitivity=cfg["sensitivity"],
            crop_bezel=True, auto_tag=True, ingest_source="watch_folder",
            sub_state=eff_sub, paired_session_id=pair_sid,
        )
        sha = target.get("sha256") or _file_sha256(vid_path)
        st["processed"][sha] = {
            "bundleId": bid,
            "sessionId": sess["id"],
            "subState": eff_sub,
            "pairedSessionId": pair_sid,
            "file": target.get("filename") or "",
            "at": store.now_iso(),
        }
        st["pending"] = [x for x in st["pending"] if x.get("id") != item_id]
        _save_state(st)
        shutil.rmtree(os.path.dirname(vid_path), ignore_errors=True)
        return {"session": sess, "bundleId": bid}


def get_status():
    cfg = get_config()
    st = _load_state()
    recent = sorted(st["processed"].values(), key=lambda x: x.get("at", ""), reverse=True)[:20]
    return {
        "config": cfg,
        "running": watcher.is_running(),
        "pending": st["pending"],
        "recentProcessed": recent,
        "lastScanAt": st["lastScanAt"],
        "lastError": st["lastError"],
    }


class InboxWatcher(object):
    """随 ./appr serve 运行的轻量进程内收件箱轮询线程。"""

    def __init__(self):
        self._stop_ev = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def is_running(self):
        return bool(self._thread and self._thread.is_alive() and not self._stop_ev.is_set())

    def start_if_enabled(self):
        cfg = get_config()
        if not cfg.get("enabled"):
            return False
        with self._lock:
            if self._thread and self._thread.is_alive() and not self._stop_ev.is_set():
                return True
            ev = threading.Event()
            self._stop_ev = ev
            t = threading.Thread(target=self._loop, args=(ev,), daemon=True, name="appr-watch-inbox")
            self._thread = t
            t.start()
            return True

    def stop(self):
        with self._lock:
            self._stop_ev.set()

    def _loop(self, stop_ev):
        while not stop_ev.is_set():
            cfg = get_config()
            if not cfg.get("enabled"):
                break
            try:
                scan_once(inbox_path=cfg["dir"], check_stability=True)
            except Exception:
                pass
            stop_ev.wait(timeout=cfg.get("pollIntervalSec") or 5)


watcher = InboxWatcher()
