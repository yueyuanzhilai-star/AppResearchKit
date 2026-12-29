"""本地数据存储：全部是 JSON + 图片/视频文件，便于备份、同步和二次处理。

目录结构：
data/apps/<bundleId>/app.json          App 元数据（App Store 信息、内购 SKU、研究笔记）
data/apps/<bundleId>/icon.jpg
data/apps/<bundleId>/sessions/<sid>/session.json   一次采集（一个流程）
data/apps/<bundleId>/sessions/<sid>/video.mp4      可选：导入的录屏原视频
data/apps/<bundleId>/sessions/<sid>/frames/0001.png 原图
data/apps/<bundleId>/sessions/<sid>/thumbs/0001.jpg 缩略图
"""
import contextlib
import datetime
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time

from . import chapters

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEF_DATA_DIR = os.environ.get("APPR_DATA_DIR") or os.path.join(ROOT, "data")
DATA_DIR = _DEF_DATA_DIR
APPS_DIR = os.path.join(DATA_DIR, "apps")
TRIALS_FILE = os.path.join(DATA_DIR, "trials.json")
COLLECTIONS_FILE = os.path.join(DATA_DIR, "collections.json")

DEFAULT_COLLECTIONS = [
    {"id": "col_paywall", "name": "高转化付费墙参考", "desc": "强定价锚点、试用时间轴与付费触发设计"},
    {"id": "col_exit", "name": "退出挽留与折扣弹窗", "desc": "关闭首墙后的二次转化与限时立减策略"},
    {"id": "col_onboard", "name": "引导问卷与预热转化", "desc": "高完成率多步问答、定制加载与权限预热"},
    {"id": "col_growth", "name": "裂变增长与留存挽回", "desc": "邀请裂变、打卡组件与取消挽留/回流优惠参考"},
]

TEARDOWN_FIELDS = [
    {"id": "positioning", "name": "核心定位与卖点", "placeholder": "一句话总结该 App 解决什么核心痛点、目标人群是谁…"},
    {"id": "differentiation", "name": "差异化切入点", "placeholder": "相比同类竞品，它在定位、功能或包装上有何明显区分…"},
    {"id": "permissionFriction", "name": "权限弹出时机与流失摩擦", "placeholder": "ATT/通知/相机等权限在什么节点弹出、登录墙/问卷步数与首墙延迟对转化的影响…"},
    {"id": "uxHighlights", "name": "Onboarding & UX 亮点", "placeholder": "首屏、问卷、定制加载或核心操作路径上值得抄的交互细节…"},
    {"id": "entitlementGates", "name": "免费权限边界与二次弹墙", "placeholder": "关掉首堵墙后免费用户能用哪些模块、额度/水印限制在哪、哪些动作触发二次付费墙…"},
    {"id": "monetization", "name": "变现与 Pricing 杠杆", "placeholder": "首墙时机、Hard/Soft 策略、周付锚点、试用/折扣触发点…"},
    {"id": "growthRetention", "name": "增长与留存钩子", "placeholder": "裂变邀请、分享传播、打卡、组件或取消订阅挽留设计…"},
    {"id": "opportunities", "name": "差评痛点与可抄作业", "placeholder": "从 1-2★ 差评与流程卡点中提炼出的改进机会与可直接复用点…"},
]
_TEARDOWN_KEYS = {f["id"] for f in TEARDOWN_FIELDS}

# 7 类变现付费墙触发位（Placement）
PLACEMENTS = [
    {"id": "cold_launch", "name": "冷启动首墙", "desc": "首次打开或完成引导/问卷后触发的主付费墙"},
    {"id": "exit_offer", "name": "关墙挽留弹窗", "desc": "关闭或跳过付费墙后立即弹出的限时折扣/二次挽留"},
    {"id": "feature_gate", "name": "功能点击拦截", "desc": "进入首页或核心功能后点击付费能力触发的拦截墙"},
    {"id": "usage_quota", "name": "免费额度耗尽", "desc": "免费次数/容量/时长消耗完时触发的扩容转化墙"},
    {"id": "winback", "name": "回访/流失特惠", "desc": "老用户或未转化用户再次打开时弹出的回归特惠墙"},
    {"id": "settings_upgrade", "name": "设置页升级入口", "desc": "从设置/个人中心主动点击升级 Pro 进入的付费页"},
    {"id": "cancel_save", "name": "取消订阅挽留", "desc": "用户尝试取消试用/订阅时触发的挽留折扣或暂停方案"},
]
PLACEMENT_MAP = {p["id"]: p for p in PLACEMENTS}
PLACEMENT_IDS = {p["id"] for p in PLACEMENTS}

# 预置的页面类型标签（前 10 项顺序固定，对应灯箱快捷键 1~9、0）
TAGS = [
    {"id": "splash", "name": "启动页"},
    {"id": "onboarding", "name": "引导页"},
    {"id": "quiz", "name": "问卷/个性化"},
    {"id": "permission", "name": "权限请求"},
    {"id": "signup", "name": "注册登录"},
    {"id": "paywall", "name": "付费墙"},
    {"id": "offer", "name": "优惠/挽留"},
    {"id": "home", "name": "首页"},
    {"id": "feature", "name": "核心功能"},
    {"id": "settings", "name": "设置/账户"},
    {"id": "other", "name": "其他"},
    {"id": "growth", "name": "裂变/分享"},
    {"id": "retention", "name": "留存/取消挽留"},
]
TAG_MAP = {t["id"]: t["name"] for t in TAGS}

CYCLE_CN = {
    "weekly": "周付",
    "monthly": "月付",
    "quarterly": "季付",
    "semiannual": "半年",
    "annual": "年付",
    "lifetime": "买断",
    "consumable": "消耗点数包",
    "other": "",
}

LANGUAGES = [
    {"id": "", "name": "跟随系统默认", "short": "默认", "appleLang": "", "appleLocale": "", "country": ""},
    {"id": "en-US", "name": "US · English", "short": "EN", "appleLang": "en-US", "appleLocale": "en_US", "country": "us"},
    {"id": "zh-Hant-TW", "name": "TW · 繁體中文", "short": "繁體", "appleLang": "zh-Hant-TW", "appleLocale": "zh_TW", "country": "tw"},
    {"id": "zh-Hans-CN", "name": "CN · 简体中文", "short": "简体", "appleLang": "zh-Hans-CN", "appleLocale": "zh_CN", "country": "cn"},
    {"id": "zh-Hant-HK", "name": "HK · 繁體中文", "short": "港繁", "appleLang": "zh-Hant-HK", "appleLocale": "zh_HK", "country": "hk"},
    {"id": "ja-JP", "name": "JP · 日本語", "short": "日本語", "appleLang": "ja-JP", "appleLocale": "ja_JP", "country": "jp"},
    {"id": "en-GB", "name": "GB · English (UK)", "short": "UK", "appleLang": "en-GB", "appleLocale": "en_GB", "country": "gb"},
    {"id": "ko-KR", "name": "KR · 한국어", "short": "한국어", "appleLang": "ko-KR", "appleLocale": "ko_KR", "country": "kr"},
    {"id": "es-ES", "name": "ES · Español", "short": "ES", "appleLang": "es", "appleLocale": "es_ES", "country": "es"},
    {"id": "de-DE", "name": "DE · Deutsch", "short": "DE", "appleLang": "de-DE", "appleLocale": "de_DE", "country": "de"},
    {"id": "fr-FR", "name": "FR · Français", "short": "FR", "appleLang": "fr-FR", "appleLocale": "fr_FR", "country": "fr"},
    {"id": "en-CA", "name": "CA · English (CA)", "short": "CA", "appleLang": "en-CA", "appleLocale": "en_CA", "country": "ca"},
    {"id": "en-AU", "name": "AU · English (AU)", "short": "AU", "appleLang": "en-AU", "appleLocale": "en_AU", "country": "au"},
    {"id": "en-SG", "name": "SG · English (SG)", "short": "SG", "appleLang": "en-SG", "appleLocale": "en_SG", "country": "sg"},
    {"id": "it-IT", "name": "IT · Italiano", "short": "IT", "appleLang": "it-IT", "appleLocale": "it_IT", "country": "it"},
    {"id": "pt-BR", "name": "BR · Português", "short": "BR", "appleLang": "pt-BR", "appleLocale": "pt_BR", "country": "br"},
    {"id": "en-IN", "name": "IN · English (IN)", "short": "IN", "appleLang": "en-IN", "appleLocale": "en_IN", "country": "in"},
    {"id": "es-MX", "name": "MX · Español (MX)", "short": "MX", "appleLang": "es-MX", "appleLocale": "es_MX", "country": "mx"},
    {"id": "nl-NL", "name": "NL · Nederlands", "short": "NL", "appleLang": "nl-NL", "appleLocale": "nl_NL", "country": "nl"},
]
LANG_MAP = {x["id"]: x for x in LANGUAGES if x["id"]}
COUNTRY_DEFAULT_LANG = {x["country"]: x["id"] for x in LANGUAGES if x["country"]}

_lock = threading.RLock()
_tls = threading.local()
_SAFE = re.compile(r"[^A-Za-z0-9._-]")
_VALID_SUB_STATES = ("free", "trial", "paid")
_TRIAL_STATUSES = ("active", "cancelled", "expired")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def safe_id(s):
    raw = str(s or "").strip()
    if raw in ("", ".", ".."):
        return ""
    val = _SAFE.sub("_", raw)[:120]
    val = re.sub(r"\.{2,}", "_", val).strip(".")
    if val in ("", ".", ".."):
        return ""
    return val


def normalize_sub_state(val, default=""):
    st = str(val or "").strip().lower()
    if st in _VALID_SUB_STATES:
        return st
    return default


def _ensure_child_path(parent, child, err_msg="非法路径越界"):
    p = os.path.realpath(parent)
    c = os.path.realpath(child)
    if os.path.commonpath([p, c]) != p or c == p:
        raise ValueError(err_msg)
    return c


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


@contextlib.contextmanager
def _file_lock(path):
    """跨进程 + 同进程可重入文件锁（按 DATA_DIR/.locks/ 分片，避免 POLLUTE data/apps）。"""
    abspath = os.path.abspath(path)
    locks_dir = os.path.join(DATA_DIR, ".locks")
    os.makedirs(locks_dir, exist_ok=True)
    lock_file = os.path.join(locks_dir, hashlib.sha1(abspath.encode("utf-8")).hexdigest() + ".lock")
    with _lock:
        held = getattr(_tls, "held_locks", None)
        if held is None:
            held = {}
            _tls.held_locks = held
        if held.get(lock_file, 0) > 0:
            held[lock_file] += 1
            try:
                yield
            finally:
                held[lock_file] -= 1
                if held[lock_file] <= 0:
                    held.pop(lock_file, None)
            return
        fd = os.open(lock_file, os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            held[lock_file] = 1
            yield
        finally:
            if held.get(lock_file):
                held[lock_file] -= 1
                if held[lock_file] <= 0:
                    held.pop(lock_file, None)
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)


def _read(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return default
    except ValueError as e:
        try:
            corrupt = "%s.corrupt.%s" % (path, time.strftime("%Y%m%d_%H%M%S"))
            if os.path.isfile(path) and not os.path.exists(corrupt):
                shutil.copy2(path, corrupt)
        except OSError:
            pass
        print("[store] 警告：JSON 损坏已备份 (%s): %s" % (path, e), file=sys.stderr)
        return default


def _write(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            fd = None
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def blueprints_dir():
    return os.path.join(DATA_DIR, "blueprints")


def watch_config_path():
    return os.path.join(DATA_DIR, "watch_config.json")


def watch_state_path():
    return os.path.join(DATA_DIR, "watch_inbox_state.json")


def inbox_dir():
    return os.path.join(DATA_DIR, "inbox")


def mcp_audit_path():
    return os.path.join(DATA_DIR, "mcp_audit.jsonl")


def set_data_dir(new_dir):
    """动态切换数据目录（供测试隔离或自定义工作目录使用）。"""
    global DATA_DIR, APPS_DIR, TRIALS_FILE, COLLECTIONS_FILE
    DATA_DIR = os.path.abspath(new_dir)
    APPS_DIR = os.path.join(DATA_DIR, "apps")
    TRIALS_FILE = os.path.join(DATA_DIR, "trials.json")
    COLLECTIONS_FILE = os.path.join(DATA_DIR, "collections.json")
    return DATA_DIR


# ---------- App ----------

def app_dir(bid):
    sid = safe_id(bid)
    if not sid:
        raise ValueError("非法应用 ID")
    return _ensure_child_path(APPS_DIR, os.path.join(APPS_DIR, sid), "非法应用路径")


def get_app(bid):
    if not safe_id(bid):
        return None
    return _read(os.path.join(app_dir(bid), "app.json"))


def save_app(app):
    bid = (app or {}).get("bundleId")
    adir = app_dir(bid)
    app_file = os.path.join(adir, "app.json")
    with _file_lock(app_file):
        app.setdefault("addedAt", now_iso())
        app["updatedAt"] = now_iso()
        _write(app_file, app)
    return app


def _to_nonneg_float(v):
    if v in (None, ""):
        return None
    try:
        num = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0:
        return None
    return num


def compute_rpd(app):
    """计算单次下载估算营收 (RPD = 月营收 / 月下载)。"""
    if not app:
        return None
    rev = _to_nonneg_float(app.get("estRevenue"))
    dl = _to_nonneg_float(app.get("estDownloads"))
    if rev is not None and dl and dl > 0:
        return round(rev / dl, 2)
    return None


def update_app(bid, patch):
    adir = app_dir(bid)
    app_file = os.path.join(adir, "app.json")
    with _file_lock(app_file):
        app = get_app(bid)
        if not app:
            return None
        for k in ("notes", "researchTags", "estRevenue", "estDownloads", "estSource", "estPeriod", "targetLanguage", "webFunnelUrl"):
            if k in patch:
                if k in ("estRevenue", "estDownloads"):
                    app[k] = _to_nonneg_float(patch[k])
                elif k in ("estSource", "estPeriod"):
                    app[k] = (patch[k] or "").strip()[:60]
                elif k == "webFunnelUrl":
                    app[k] = (patch[k] or "").strip()[:500]
                else:
                    app[k] = patch[k]
        if "teardown" in patch and isinstance(patch["teardown"], dict):
            cur_td = dict(app.get("teardown") or {})
            for tk, tv in patch["teardown"].items():
                if tk in _TEARDOWN_KEYS:
                    cur_td[tk] = str(tv or "").strip()[:2000]
            app["teardown"] = cur_td
        return save_app(app)


def batch_update_revenue(entries):
    """批量更新多款 App 的月营收、月下载与统计口径（自动跳过无效条目）。"""
    results = []
    updated = 0
    with _lock:
        for item in (entries or []):
            if not isinstance(item, dict):
                continue
            bid = (item.get("bundleId") or "").strip()
            if not bid:
                continue
            app = get_app(bid)
            if not app:
                results.append({"bundleId": bid, "ok": False, "error": "应用不存在"})
                continue
            patch = {}
            for k in ("estRevenue", "estDownloads", "estPeriod", "estSource"):
                if k in item:
                    patch[k] = item[k]
            if not patch:
                results.append({"bundleId": bid, "ok": False, "error": "无可更新字段"})
                continue
            saved = update_app(bid, patch)
            updated += 1
            results.append({
                "bundleId": bid,
                "name": (saved or {}).get("name") or bid,
                "ok": True,
                "estRevenue": (saved or {}).get("estRevenue"),
                "estDownloads": (saved or {}).get("estDownloads"),
                "rpd": compute_rpd(saved),
            })
    return {"updated": updated, "results": results}


def reviews_path(bid):
    return os.path.join(app_dir(bid), "reviews.json")


def _extract_reviews_by_country(raw):
    if not isinstance(raw, dict):
        return {}
    by_c = {}
    raw_by_c = raw.get("byCountry")
    if isinstance(raw_by_c, dict):
        for k, v in raw_by_c.items():
            cc = str(k or "").strip().lower()
            if cc and isinstance(v, dict):
                by_c[cc] = v
    top_c = str(raw.get("country") or "").strip().lower()
    if top_c and isinstance(raw.get("items"), list) and top_c not in by_c:
        by_c[top_c] = {k: v for k, v in raw.items() if k != "byCountry"}
    return by_c


def list_review_countries(bid):
    if not safe_id(bid):
        return []
    raw = _read(reviews_path(bid))
    return sorted(_extract_reviews_by_country(raw).keys())


def get_reviews(bid, country=None):
    if not safe_id(bid):
        return None
    raw = _read(reviews_path(bid))
    if not isinstance(raw, dict):
        return None
    if country:
        cc = str(country or "").strip().lower()
        by_c = _extract_reviews_by_country(raw)
        if cc in by_c:
            return dict(by_c[cc], cachedCountries=sorted(by_c.keys()))
        return None
    return raw


def save_reviews(bid, data):
    rp = reviews_path(bid)
    with _file_lock(rp):
        existing = _read(rp)
        by_c = _extract_reviews_by_country(existing)
        entry = {k: v for k, v in (data or {}).items() if k != "byCountry"}
        cc = str(entry.get("country") or "us").strip().lower() or "us"
        entry["country"] = cc
        by_c[cc] = entry
        payload = dict(entry)
        payload["byCountry"] = by_c
        _write(rp, payload)
    return payload


def _cleanup_inbox_processed_refs(bid, sid=None):
    st_path = watch_state_path()
    if not os.path.isfile(st_path):
        return
    sb = safe_id(bid)
    with _file_lock(st_path):
        st = _read(st_path)
        if not isinstance(st, dict):
            return
        changed = False
        proc = st.get("processed")
        if isinstance(proc, dict):
            keep = {}
            for k, rec in proc.items():
                r_bid = (rec or {}).get("bundleId") or ""
                r_sid = (rec or {}).get("sessionId") or ""
                match_bid = (r_bid == bid) or (sb and safe_id(r_bid) == sb)
                if match_bid and (sid is None or r_sid == sid):
                    changed = True
                    continue
                keep[k] = rec
            if changed:
                st["processed"] = keep
        rec_list = st.get("recentProcessed")
        if isinstance(rec_list, list):
            new_rec = []
            for rec in rec_list:
                r_bid = (rec or {}).get("bundleId") or ""
                r_sid = (rec or {}).get("sessionId") or ""
                match_bid = (r_bid == bid) or (sb and safe_id(r_bid) == sb)
                if match_bid and (sid is None or r_sid == sid):
                    changed = True
                    continue
                new_rec.append(rec)
            st["recentProcessed"] = new_rec
        if changed:
            _write(st_path, st)


def _clear_trials_session_refs(bid, sid=None):
    tf = _trials_file_path()
    if not os.path.isfile(tf):
        return
    sb = safe_id(bid)
    with _file_lock(tf):
        data = _read(tf)
        if not isinstance(data, dict) or not isinstance(data.get("trials"), list):
            return
        changed = False
        for item in data["trials"]:
            t_bid = (item.get("bundleId") or "").strip()
            t_sid = (item.get("linkedSessionId") or "").strip()
            match_bid = (t_bid == bid) or (sb and safe_id(t_bid) == sb)
            if match_bid and t_sid and (sid is None or t_sid == sid):
                item["linkedSessionId"] = ""
                changed = True
        if changed:
            _write(tf, data)


def delete_app(bid):
    target = app_dir(bid)
    with _file_lock(target):
        existed = os.path.isdir(target)
        if existed:
            shutil.rmtree(target, ignore_errors=True)
    _clear_trials_session_refs(bid, sid=None)
    _cleanup_inbox_processed_refs(bid, sid=None)
    return existed


def list_app_ids():
    if not os.path.isdir(APPS_DIR):
        return []
    return [d for d in os.listdir(APPS_DIR) if os.path.exists(os.path.join(APPS_DIR, d, "app.json"))]


# ---------- Session ----------

def sessions_dir(bid):
    return _ensure_child_path(app_dir(bid), os.path.join(app_dir(bid), "sessions"), "非法流程目录")


def session_path(bid, sid):
    clean_sid = safe_id(sid)
    if not clean_sid:
        raise ValueError("非法流程 ID")
    sdir = _ensure_child_path(sessions_dir(bid), os.path.join(sessions_dir(bid), clean_sid), "非法流程路径")
    return os.path.join(sdir, "session.json")


def get_session(bid, sid):
    if not safe_id(bid) or not safe_id(sid):
        return None
    return _read(session_path(bid, sid))


def save_session(bid, sess):
    sp = session_path(bid, (sess or {}).get("id"))
    with _file_lock(sp):
        _write(sp, sess)
    return sess


def list_sessions(bid):
    if not safe_id(bid):
        return []
    d = sessions_dir(bid)
    if not os.path.isdir(d):
        return []
    out = []
    for sid in os.listdir(d):
        s = get_session(bid, sid)
        if s:
            out.append(s)
    out.sort(key=lambda s: (s.get("createdAt", ""), s.get("id", "")))
    return out


def create_session(bid, name, device=None, device_name=None, device_kind="physical", video_file=None, source="device", language="", mode="", sub_state="", web_url="", web_meta=None, legacy_study_id="", ingest_source="", paired_session_id=""):
    sdir = sessions_dir(bid)
    with _file_lock(sdir):
        base_sid = time.strftime("%Y%m%d-%H%M%S")
        sid = base_sid
        n = 2
        while os.path.exists(os.path.join(sdir, sid)):
            sid = "%s-%d" % (base_sid, n)
            n += 1
        norm_sub = normalize_sub_state(sub_state, "")
        sess = {
            "id": sid, "bundleId": bid, "name": name or "未命名流程",
            "createdAt": now_iso(), "endedAt": None,
            "device": device, "deviceName": device_name or device or "", "deviceKind": device_kind or source,
            "language": language or "", "mode": mode or "", "subState": norm_sub,
            "resolution": None, "source": source,
            "ingestSource": ingest_source or source or "",
            "videoFile": video_file, "videoDuration": None, "notes": "", "frames": [],
        }
        if paired_session_id:
            sess["pairedSessionId"] = str(paired_session_id).strip()
        if legacy_study_id:
            sess["legacyStudyId"] = str(legacy_study_id)
        if web_url:
            sess["webUrl"] = web_url
        if web_meta:
            sess["webMeta"] = web_meta
        os.makedirs(os.path.join(sdir, sid, "frames"), exist_ok=True)
        os.makedirs(os.path.join(sdir, sid, "thumbs"), exist_ok=True)
        return save_session(bid, sess)


def update_session(bid, sid, patch):
    sp = session_path(bid, sid)
    with _file_lock(sp):
        s = get_session(bid, sid)
        if not s:
            return None
        for k in ("name", "notes", "videoFile", "videoDuration", "mode", "subState", "pairedSessionId", "stopReason", "stopDetail", "endedAt", "resolution", "deviceName", "deviceKind", "deviceSpec", "language", "chapters", "manualChapters", "funnel", "uxMetrics", "webUrl", "webMeta", "legacyStudyId", "ingestSource", "autoActions", "utgSummary"):
            if k in patch:
                if k == "subState":
                    s[k] = normalize_sub_state(patch[k], "")
                else:
                    s[k] = patch[k]
        if "order" in patch:  # 重新排序：传入 idx 列表
            if not isinstance(patch["order"], list):
                raise ValueError("order 必须是帧序号列表")
            by_idx = {f["idx"]: f for f in s["frames"]}
            s["frames"] = [by_idx[i] for i in patch["order"] if i in by_idx] + \
                [f for f in s["frames"] if f["idx"] not in set(patch["order"])]
        return save_session(bid, s)


def delete_session(bid, sid):
    clean_sid = safe_id(sid)
    if not clean_sid:
        raise ValueError("非法流程 ID")
    sdir = sessions_dir(bid)
    target = _ensure_child_path(sdir, os.path.join(sdir, clean_sid), "非法流程路径")
    with _file_lock(sdir):
        existed = os.path.isdir(target)
        if existed:
            shutil.rmtree(target, ignore_errors=True)
        for other in list_sessions(bid):
            if (other.get("pairedSessionId") or "").strip() == clean_sid:
                other["pairedSessionId"] = ""
                save_session(bid, other)
    _clear_trials_session_refs(bid, sid=clean_sid)
    _cleanup_inbox_processed_refs(bid, sid=clean_sid)
    return existed


def add_frame(bid, sid, frame):
    sp = session_path(bid, sid)
    with _file_lock(sp):
        s = get_session(bid, sid)
        if not s:
            return None
        s["frames"].append(frame)
        save_session(bid, s)
        return len(s["frames"])


def update_frame(bid, sid, idx, patch):
    sp = session_path(bid, sid)
    with _file_lock(sp):
        s = get_session(bid, sid)
        if not s:
            return None
        for f in s["frames"]:
            if f["idx"] == idx:
                for k in ("tags", "note", "hidden", "ocrText", "ocrBoxes", "manualTags", "nextAction", "trigger", "tEnd", "clipDuration", "chapterType", "patterns", "pageUrl", "placement", "manualPlacement", "paywallAnatomy", "checkpoint"):
                    if k in patch:
                        f[k] = patch[k]
                if "tags" in patch and "manualTags" not in patch:
                    f["manualTags"] = True
                if "placement" in patch and "manualPlacement" not in patch:
                    val = (patch.get("placement") or "").strip()
                    if val:
                        f["placement"] = val
                        f["manualPlacement"] = True
                    else:
                        f["placement"] = ""
                        f["manualPlacement"] = False
                save_session(bid, s)
                return f
    return None


def delete_frame(bid, sid, idx):
    sp = session_path(bid, sid)
    with _file_lock(sp):
        s = get_session(bid, sid)
        if not s:
            return False
        keep = []
        removed = False
        sess_root = os.path.dirname(sp)
        for f in s["frames"]:
            if f.get("idx") == idx:
                removed = True
                for key in ("file", "thumb"):
                    rel = f.get(key)
                    if rel:
                        p = os.path.join(sess_root, rel)
                        if os.path.exists(p):
                            os.remove(p)
            else:
                keep.append(f)
        if not removed:
            return False
        s["frames"] = keep
        save_session(bid, s)
        return True


def frame_url(bid, sid, rel):
    return "/data/apps/%s/sessions/%s/%s" % (safe_id(bid), safe_id(sid), rel)


def export_app_markdown(bid):
    """生成可直接复制到 Notion/飞书/GitHub 的中文 App 拆解报告。"""
    app = get_app(bid)
    if not app:
        return None
    lines = ["# %s 拆解与变现分析" % (app.get("name") or bid), ""]
    if app.get("subtitle"):
        lines += ["> %s" % app["subtitle"], ""]
    lang_id = app.get("targetLanguage") or COUNTRY_DEFAULT_LANG.get((app.get("storeCountry") or "").lower()) or ""
    lang_label = LANG_MAP[lang_id]["name"] if lang_id in LANG_MAP else (lang_id or "跟随系统默认")
    lines += [
        "- **Bundle ID**: `%s`" % bid,
        "- **开发者**: %s" % (app.get("developer") or "-"),
        "- **分类**: %s" % (app.get("category") or "-"),
        "- **评分**: ★ %s（%s 条评分）" % (app.get("rating") or "-", app.get("ratingCount") or 0),
        "- **商店地区 / 版本**: %s / v%s（最近更新 %s，首发 %s）" % (
            (app.get("storeCountry") or "-").upper(), app.get("version") or "-",
            app.get("updatedDate") or "-", app.get("releaseDate") or "-"),
        "- **目标语言版本**: %s" % lang_label,
        "- **下载价格**: %s" % (app.get("formattedPrice") or "-"),
    ]
    if app.get("storeUrl"):
        lines.append("- **App Store**: %s" % app["storeUrl"])
    if app.get("deviceFamilies"):
        lines.append("- **支持设备**: %s" % ", ".join(app["deviceFamilies"]))
    cadence = app.get("releaseCadence") or {}
    if cadence.get("cadenceLabel"):
        lines.append("- **版本迭代节奏**: %s（近 90 天更新 %d 次）" % (
            cadence["cadenceLabel"], cadence.get("updatesLast90d") or 0))
    if app.get("websiteUrl") or app.get("privacyPolicyUrl"):
        ext_links = [x for x in (app.get("websiteUrl"), app.get("privacyPolicyUrl")) if x]
        lines.append("- **官网 / 隐私政策**: %s" % " · ".join(ext_links))
    est_rev = _to_nonneg_float(app.get("estRevenue"))
    est_dl = _to_nonneg_float(app.get("estDownloads"))
    rpd = compute_rpd(app)
    if est_rev is not None or est_dl is not None:
        rev_parts = []
        if est_rev is not None:
            rev_parts.append("月营收 ≈ $%s" % ("{:,.0f}".format(est_rev) if est_rev >= 10 else est_rev))
        if est_dl is not None:
            rev_parts.append("月下载 ≈ %s" % ("{:,.0f}".format(est_dl) if est_dl >= 10 else est_dl))
        if rpd is not None:
            rev_parts.append("RPD ≈ $%.2f/下载" % rpd)
        meta_src = " · ".join(x for x in (app.get("estPeriod"), app.get("estSource")) if x)
        lines.append("- **营收与下载估算**: %s%s" % (" / ".join(rev_parts), ("（%s）" % meta_src) if meta_src else ""))
    try:
        from . import post_paywall
        rd = post_paywall.evaluate_app_readiness(bid, app=app)
        lines.append("- **调研完备度**: %s (%d/100) · 已录订阅态：%s" % (
            rd.get("level") or "-",
            rd.get("score") or 0,
            ", ".join(rd.get("subStates") or []) or "无实录",
        ))
        for w in (rd.get("warnings") or []):
            if w.get("severity") in ("high", "medium"):
                lines.append("- **⚠️ 调研提醒 [%s]**: %s" % (w.get("code") or "", w.get("message") or ""))
    except Exception:
        pass
    lines.append("")

    if app.get("notes"):
        lines += ["## 研究结论与笔记", "", app["notes"], ""]

    td = app.get("teardown") or {}
    td_lines = []
    for fld in TEARDOWN_FIELDS:
        val = (td.get(fld["id"]) or "").strip()
        if val:
            td_lines.append("- **%s**: %s" % (fld["name"], val.replace("\n", " ")))
    if td_lines:
        lines += ["## 结构化深度拆解（Teardown）", ""] + td_lines + [""]

    from . import pricing
    pr = pricing.analyze_app_pricing(app)
    enr_iaps = pr.get("items") or []
    lines += ["## 内购定价与 SKU 结构（%d 项）" % len(enr_iaps), ""]
    if enr_iaps:
        lines += ["| 商品名称 | 价格 | 周期 | 等效年价 / 标注 | SKU (`offerName`) |", "|---|---|---|---|---|"]
        for iap in enr_iaps:
            cy = CYCLE_CN.get(iap.get("cycle") or "", "")
            meta_parts = []
            if iap.get("equivAnnual") is not None:
                meta_parts.append("年≈%s" % iap["equivAnnual"])
            if iap.get("trialDays"):
                meta_parts.append("%d天试用" % iap["trialDays"])
            if iap.get("isDiscount"):
                meta_parts.append(iap.get("discountHint") or "折扣")
            lines.append("| %s | %s | %s | %s | `%s` |" % (
                (iap.get("name") or "").replace("|", "/"),
                iap.get("price") or "-",
                cy or "-",
                " · ".join(meta_parts) if meta_parts else "-",
                iap.get("offerName") or "-",
            ))
        lines.append("")
        if pr.get("strategyTags"):
            lines.append("- **Pricing 策略特征**: %s" % " · ".join(pr["strategyTags"]))
        rm = pr.get("regionMatrix") or {}
        if len(rm.get("countries") or []) > 1:
            r_parts = []
            for c in rm["countries"]:
                rs = (rm.get("regionSummary") or {}).get(c) or {}
                r_parts.append("%s (%s %d项)" % (c.upper(), rs.get("currency") or "", rs.get("iapCount") or 0))
            lines.append("- **多地区缓存快照**: %s" % " · ".join(r_parts))
        if pr.get("strategyTags") or len(rm.get("countries") or []) > 1:
            lines.append("")
    else:
        lines += ["暂无公开内购列表。", ""]

    change_log = app.get("changeLog") or []
    if change_log:
        lines += ["## 最近商店异动记录（最近 %d 条）" % min(5, len(change_log)), ""]
        for entry in change_log[:5]:
            at = (entry.get("at") or "")[:16].replace("T", " ")
            cty = (entry.get("country") or "").upper()
            ch_txt = "；".join("%s: %s" % (c.get("label") or "", c.get("detail") or "") for c in (entry.get("changes") or []))
            lines.append("- **%s [%s]**: %s" % (at, cty, ch_txt))
        lines.append("")

    sessions = list_sessions(bid)
    agg = chapters.aggregate_app_funnel(sessions)
    agg_fn = agg.get("funnel") or {}
    if agg_fn.get("totalFrames"):
        pat_names = "、".join(chapters.PATTERN_MAP[p]["name"] for p in (agg.get("patterns") or []) if p in chapters.PATTERN_MAP)
        lines += [
            "## 漏斗画像与转化策略摘要",
            "",
            "- **主付费墙形态**: %s" % (agg_fn.get("paywallModelLabel") or "-"),
            "- **冷启动引导步数**: %d 步%s" % (agg_fn.get("onboardingSteps") or 0, ("（含 %d 步问卷）" % agg_fn["quizSteps"]) if agg_fn.get("quizSteps") else ""),
            "- **首墙出现位置**: %s" % (("第 %d 步 (%ss)" % (agg_fn["firstPaywallStep"], agg_fn.get("firstPaywallTime", 0))) if agg_fn.get("firstPaywallStep") else "未触发"),
        ]
        if pat_names:
            lines.append("- **识别到的心理套路**: %s" % pat_names)
        try:
            from . import teardown_engine
            tb = teardown_engine.build_app_teardown_brief(bid, app=app, sessions=sessions)
            pt = (tb.get("frictionAudit") or {}).get("permissionTimeline") or {}
            if pt.get("events"):
                lines.append("- **权限弹出时机**: %s" % "；".join(
                    "%s(第%d步·%ss·%s)" % (e["permType"], e["step"], e.get("t", 0), e["stageLabel"])
                    for e in pt["events"][:6]
                ))
            pwc = tb.get("paywallComparison") or {}
            if pwc.get("count"):
                lines.append("- **多堵付费墙分布**: %s" % pwc.get("strategySummary", ""))
        except Exception:
            pass
        lines.append("")

    rev_data = get_reviews(bid) or {}
    rev_items = rev_data.get("items") or []
    if rev_items:
        rs = rev_data.get("summary") or {}
        lines += [
            "## App Store 公开评论与差评痛点（样本 %d 条 · 均分 ★ %s）" % (
                rs.get("total", len(rev_items)), rs.get("avgRating", "-")
            ),
            "",
        ]
        pains = rs.get("painCounts") or {}
        pain_labels = rs.get("painLabels") or {}
        if pains:
            lines.append("- **高频差评归因**: %s" % "、".join("%s (%d)" % (pain_labels.get(k, k), v) for k, v in pains.items()))
        low_revs = [x for x in rev_items if (x.get("rating") or 0) <= 2][:5]
        for rv in low_revs:
            body = re.sub(r"\s+", " ", rv.get("content") or "").strip()[:160]
            lines.append("- **%d★ v%s (%s) %s**: %s" % (
                rv.get("rating") or 1, rv.get("version") or "-", rv.get("updated") or "-",
                rv.get("title") or "", body,
            ))
        lines.append("")

    lines += ["## 采集流程拆解（%d 个流程）" % len(sessions), ""]
    _sub_cn = {"free": "未订阅态", "trial": "已订阅·试用态", "paid": "已付费态"}
    for raw_s in sessions:
        s = dict(raw_s)
        s["frames"] = [dict(x) for x in (raw_s.get("frames") or [])]
        chapters.analyze_session(s)
        vis = [f for f in s.get("frames", []) if not f.get("hidden")]
        vis_by_idx = {f["idx"]: f for f in vis}
        sl = s.get("language") or ""
        sl_label = LANG_MAP[sl]["name"] if sl in LANG_MAP else sl
        ss_label = _sub_cn.get(s.get("subState") or "", "")
        pair_txt = ("配对源 %s" % s["pairedSessionId"]) if s.get("pairedSessionId") else ""
        stop_txt = ("停止原因 %s" % s["stopReason"]) if s.get("stopReason") else ""
        meta = [x for x in (ss_label, pair_txt, stop_txt, s.get("deviceName"), s.get("resolution"), sl_label, s.get("webUrl") or "", (s.get("createdAt") or "")[:16]) if x]
        lines += ["### %s（%d 页 · %d 章节 · %s）" % (s.get("name"), len(vis), len(s.get("chapters") or []), " · ".join(meta)), ""]
        if s.get("notes"):
            lines += [s["notes"], ""]
        _trig_cn = {
            "launch": "启动", "click": "点击触发", "auto_click": "AI点击", "right_click": "右键触发",
            "key": "键盘触发", "scroll": "滚动触发", "manual": "手动拍帧", "auto": "页面跳转",
            "web_auto": "Web自动抓拍",
        }
        step_num = 0
        for c_i, ch in enumerate(s.get("chapters") or [], 1):
            c_pats = "、".join(chapters.PATTERN_MAP[p]["name"] for p in (ch.get("patterns") or []) if p in chapters.PATTERN_MAP)
            c_head = "#### %d. %s（%ss–%ss · %d 步）" % (c_i, ch.get("title") or ch.get("type"), ch.get("tStart", 0), ch.get("tEnd", 0), ch.get("count", 0))
            if c_pats:
                c_head += " · 套路：%s" % c_pats
            lines += [c_head, ""]
            for fid in (ch.get("frameIdxs") or []):
                f = vis_by_idx.get(fid)
                if not f:
                    continue
                step_num += 1
                tgs = "、".join(TAG_MAP.get(t, t) for t in (f.get("tags") or []))
                t0 = f.get("t", 0)
                t1 = f.get("tEnd")
                if t1 is None and step_num < len(vis):
                    t1 = vis[step_num].get("t")
                span = "%ss–%ss" % (t0, t1) if (t1 is not None and t1 > t0) else "%ss" % t0
                tr_txt = _trig_cn.get(f.get("trigger") or "", "")
                head = "- **#%d (%s%s)**" % (step_num, span, (" · " + tr_txt) if tr_txt else "")
                if tgs:
                    head += " `[%s]`" % tgs
                na_lbl = ((f.get("nextAction") or {}).get("label") or "").strip()
                if na_lbl:
                    head += " → 点击「%s」" % na_lbl
                if f.get("note"):
                    head += " — %s" % f["note"]
                lines.append(head)
                if f.get("ocrText"):
                    snippet = " / ".join(x.strip() for x in f["ocrText"].splitlines() if x.strip())[:160]
                    if snippet:
                        lines.append("  - 画面文案：%s" % snippet)
            lines.append("")
        if not (s.get("chapters") or []) and not vis:
            lines += ["- 暂无页面记录", ""]
    return "\n".join(lines)


# ---------- 专题灵感收藏板 (Collections) ----------

def _collections_file():
    if COLLECTIONS_FILE != os.path.join(_DEF_DATA_DIR, "collections.json"):
        return COLLECTIONS_FILE
    return os.path.join(DATA_DIR, "collections.json")


def _load_collections_unlocked(readonly=False):
    path = _collections_file()
    raw = _read(path)
    if raw and isinstance(raw.get("collections"), list):
        return raw["collections"]
    now = now_iso()
    seeded = [{
        "id": d["id"],
        "name": d["name"],
        "desc": d["desc"],
        "createdAt": now,
        "updatedAt": now,
        "items": [],
    } for d in DEFAULT_COLLECTIONS]
    if not readonly:
        _write(path, {"collections": seeded})
    return seeded


def list_collections(readonly=False):
    path = _collections_file()
    if readonly:
        with _lock:
            cols = _load_collections_unlocked(readonly=True)
        return [dict(c, items=list(c.get("items") or [])) for c in cols]
    with _file_lock(path):
        cols = _load_collections_unlocked(readonly=False)
    return [dict(c, items=list(c.get("items") or [])) for c in cols]


def get_collection(cid, readonly=False):
    path = _collections_file()
    if readonly:
        with _lock:
            cols = _load_collections_unlocked(readonly=True)
            for c in cols:
                if c.get("id") == cid:
                    return dict(c, items=list(c.get("items") or []))
        return None
    with _file_lock(path):
        cols = _load_collections_unlocked(readonly=False)
        for c in cols:
            if c.get("id") == cid:
                return dict(c, items=list(c.get("items") or []))
    return None


def create_collection(name, desc=""):
    clean_name = (name or "").strip()
    if not clean_name:
        raise RuntimeError("请填写灵感板名称")
    path = _collections_file()
    with _file_lock(path):
        cols = _load_collections_unlocked()
        existing = {c.get("id") for c in cols}
        base = "col_%s" % time.strftime("%Y%m%d_%H%M%S")
        cid = base
        n = 1
        while cid in existing:
            n += 1
            cid = "%s_%d" % (base, n)
        now = now_iso()
        entry = {
            "id": cid,
            "name": clean_name[:80],
            "desc": (desc or "").strip()[:240],
            "createdAt": now,
            "updatedAt": now,
            "items": [],
        }
        cols.append(entry)
        _write(path, {"collections": cols})
        return entry


def update_collection(cid, patch):
    path = _collections_file()
    with _file_lock(path):
        cols = _load_collections_unlocked()
        target = next((c for c in cols if c.get("id") == cid), None)
        if not target:
            return None
        if "name" in patch:
            nm = (patch.get("name") or "").strip()
            if nm:
                target["name"] = nm[:80]
        if "desc" in patch:
            target["desc"] = (patch.get("desc") or "").strip()[:240]
        target["updatedAt"] = now_iso()
        _write(path, {"collections": cols})
        return dict(target, items=list(target.get("items") or []))


def delete_collection(cid):
    path = _collections_file()
    with _file_lock(path):
        cols = _load_collections_unlocked()
        keep = [c for c in cols if c.get("id") != cid]
        if len(keep) == len(cols):
            return False
        _write(path, {"collections": keep})
        return True


def add_collection_item(cid, item):
    kind = (item.get("kind") or "frame").strip().lower()
    if kind not in ("frame", "chapter"):
        raise RuntimeError("不支持的收藏类型")
    bid = (item.get("bundleId") or "").strip()
    sid = (item.get("sessionId") or "").strip()
    if not bid or not sid:
        raise RuntimeError("缺少应用或流程标识")

    path = _collections_file()
    with _file_lock(path):
        cols = _load_collections_unlocked()
        target = next((c for c in cols if c.get("id") == cid), None)
        if not target:
            return None, False
        items = list(target.get("items") or [])
        if kind == "frame":
            fidx = int(item.get("frameIdx") or 0)
            if fidx <= 0:
                raise RuntimeError("缺少截图编号")
            for x in items:
                if x.get("kind") == "frame" and x.get("bundleId") == bid and x.get("sessionId") == sid and int(x.get("frameIdx") or 0) == fidx:
                    return dict(target, items=items), False
            payload = {"kind": "frame", "frameIdx": fidx}
        else:
            ch_id = (item.get("chapterId") or "").strip()
            if not ch_id:
                raise RuntimeError("缺少章节编号")
            for x in items:
                if x.get("kind") == "chapter" and x.get("bundleId") == bid and x.get("sessionId") == sid and x.get("chapterId") == ch_id:
                    return dict(target, items=items), False
            payload = {"kind": "chapter", "chapterId": ch_id}

        existing_ids = {x.get("id") for x in items}
        base_id = "ci_%s" % time.strftime("%Y%m%d_%H%M%S")
        iid = "%s_%d" % (base_id, len(items) + 1)
        k = len(items) + 1
        while iid in existing_ids:
            k += 1
            iid = "%s_%d" % (base_id, k)
        entry = {
            "id": iid,
            "bundleId": bid,
            "sessionId": sid,
            "note": (item.get("note") or "").strip()[:300],
            "addedAt": now_iso(),
        }
        entry.update(payload)
        items.append(entry)
        target["items"] = items
        target["updatedAt"] = now_iso()
        _write(path, {"collections": cols})
        return dict(target, items=items), True


def remove_collection_item(cid, item_id):
    path = _collections_file()
    with _file_lock(path):
        cols = _load_collections_unlocked()
        target = next((c for c in cols if c.get("id") == cid), None)
        if not target:
            return None
        items = list(target.get("items") or [])
        keep = [x for x in items if x.get("id") != item_id]
        target["items"] = keep
        target["updatedAt"] = now_iso()
        _write(path, {"collections": cols})
        return dict(target, items=keep)


def export_collection_markdown(cid, readonly=False):
    col = get_collection(cid, readonly=readonly)
    if not col:
        return None
    lines = ["# 灵感板：%s" % (col.get("name") or cid), ""]
    if col.get("desc"):
        lines += ["> %s" % col["desc"], ""]
    items = col.get("items") or []
    lines += ["- **收藏总数**: %d 条" % len(items), "- **更新时间**: %s" % (col.get("updatedAt") or "-")[:16], ""]
    for i, it in enumerate(items, 1):
        bid = it.get("bundleId") or ""
        sid = it.get("sessionId") or ""
        app = get_app(bid) or {}
        app_name = app.get("name") or bid
        sess = get_session(bid, sid)
        if not sess:
            lines += ["### %d. %s（原流程已删除）" % (i, app_name), ""]
            continue
        s_copy = dict(sess, frames=[dict(x) for x in (sess.get("frames") or [])])
        chapters.analyze_session(s_copy)
        if it.get("kind") == "chapter":
            ch = next((c for c in (s_copy.get("chapters") or []) if c.get("id") == it.get("chapterId")), None)
            if not ch:
                lines += ["### %d. %s · %s（章节已变更或移除）" % (i, app_name, it.get("chapterId")), ""]
                continue
            pats = "、".join(chapters.PATTERN_MAP[p]["name"] for p in (ch.get("patterns") or []) if p in chapters.PATTERN_MAP)
            lines += ["### %d. [整章] %s · %s（%ss–%ss · %d 页）" % (
                i, app_name, ch.get("title") or ch.get("type"), ch.get("tStart", 0), ch.get("tEnd", 0), ch.get("count", 0)
            )]
            if pats:
                lines.append("- **命中转化套路**: %s" % pats)
            if ch.get("summary"):
                lines.append("- **章内代表文案**: %s" % ch["summary"])
            if it.get("note"):
                lines.append("- **收藏备注**: %s" % it["note"])
            lines.append("")
        else:
            fidx = int(it.get("frameIdx") or 0)
            fr = next((f for f in s_copy.get("frames", []) if f.get("idx") == fidx), None)
            if not fr:
                lines += ["### %d. %s · #%d（画面已删除）" % (i, app_name, fidx), ""]
                continue
            tgs = "、".join(TAG_MAP.get(t, t) for t in (fr.get("tags") or []))
            pats = "、".join(chapters.PATTERN_MAP[p]["name"] for p in (fr.get("patterns") or []) if p in chapters.PATTERN_MAP)
            lines += ["### %d. %s · %s · #%d (%ss)" % (
                i, app_name, fr.get("chapterTitle") or sess.get("name") or "", fidx, fr.get("t", 0)
            )]
            if tgs:
                lines.append("- **页面标签**: %s" % tgs)
            if pats:
                lines.append("- **转化套路**: %s" % pats)
            if it.get("note") or fr.get("note"):
                lines.append("- **笔记**: %s" % (it.get("note") or fr.get("note")))
            if fr.get("ocrText"):
                snippet = " / ".join(x.strip() for x in fr["ocrText"].splitlines() if x.strip())[:240]
                if snippet:
                    lines.append("- **画面文案**: %s" % snippet)
            lines.append("")
    return "\n".join(lines)


# ---------- IAP 免费试用防忘取消台账 ----------

def _trials_file_path():
    if TRIALS_FILE != os.path.join(_DEF_DATA_DIR, "trials.json"):
        return TRIALS_FILE
    return os.path.join(DATA_DIR, "trials.json")


def _parse_date(s):
    if s is None:
        return None
    val = str(s).strip()
    if not _DATE_RE.match(val):
        return None
    try:
        return datetime.date.fromisoformat(val)
    except ValueError:
        return None


def _parse_trial_days_strict(val):
    if isinstance(val, bool):
        raise ValueError("trialDays 必须是 1~90 的整数")
    try:
        if isinstance(val, float) and val != int(val):
            raise ValueError("trialDays 必须是整数")
        days = int(val)
    except (TypeError, ValueError):
        raise ValueError("trialDays 必须是 1~90 的整数")
    if days < 1 or days > 90:
        raise ValueError("trialDays 必须在 1~90 之间")
    return days


def _validate_trial_payload(data, current=None):
    if not isinstance(data, dict):
        raise ValueError("试用参数必须是对象")
    if "status" in data and data["status"] not in (None, "") and data["status"] not in _TRIAL_STATUSES:
        raise ValueError("status 仅支持 active / cancelled / expired")
    if "trialDays" in data and data["trialDays"] not in (None, ""):
        _parse_trial_days_strict(data["trialDays"])
    for k in ("startedAt", "expiresAt", "cancelBy"):
        if k in data and data[k] not in (None, ""):
            if _parse_date(data[k]) is None:
                raise ValueError("%s 必须为合法 YYYY-MM-DD 日期" % k)

    merged = dict(current or {})
    merged.update({k: v for k, v in data.items() if v is not None})
    explicit_start = _parse_date(merged.get("startedAt")) if merged.get("startedAt") not in (None, "") else None
    explicit_exp = _parse_date(merged.get("expiresAt")) if merged.get("expiresAt") not in (None, "") else None
    explicit_cancel = _parse_date(merged.get("cancelBy")) if merged.get("cancelBy") not in (None, "") else None
    _, _, exp_d, cancel_d = _compute_trial_dates(
        merged.get("startedAt"), merged.get("trialDays", 3), merged.get("expiresAt"), merged.get("cancelBy")
    )
    if explicit_start and explicit_exp and explicit_exp < explicit_start:
        raise ValueError("expiresAt 不能早于 startedAt")
    if explicit_start and explicit_cancel and explicit_cancel < explicit_start:
        raise ValueError("cancelBy 不能早于 startedAt")
    if explicit_cancel and explicit_cancel > (explicit_exp or exp_d):
        raise ValueError("cancelBy 不能晚于 expiresAt")
    if explicit_exp and cancel_d > explicit_exp and ("cancelBy" in data or "expiresAt" in data):
        raise ValueError("cancelBy 不能晚于 expiresAt")


def _compute_trial_dates(started_str, trial_days, expires_str=None, cancel_str=None):
    today = datetime.date.today()
    start_d = _parse_date(started_str) or today
    try:
        days = _parse_trial_days_strict(3 if trial_days in (None, "") else trial_days)
    except ValueError:
        days = 3
    parsed_exp = _parse_date(expires_str)
    parsed_cancel = _parse_date(cancel_str)
    exp_d = parsed_exp or (start_d + datetime.timedelta(days=days))
    if parsed_cancel is not None:
        cancel_d = parsed_cancel
    elif parsed_exp is not None:
        cancel_d = max(start_d, exp_d - datetime.timedelta(days=1))
    elif days == 1:
        cancel_d = start_d
    else:
        cancel_d = start_d + datetime.timedelta(days=max(1, days - 1))
    if cancel_d > exp_d:
        cancel_d = exp_d
    return start_d, days, exp_d, cancel_d


def _enrich_trial(item):
    t = dict(item)
    today = datetime.date.today()
    start_d, days, exp_d, cancel_d = _compute_trial_dates(
        t.get("startedAt"), t.get("trialDays", 3), t.get("expiresAt"), t.get("cancelBy")
    )
    t["startedAt"] = start_d.isoformat()
    t["trialDays"] = days
    t["expiresAt"] = exp_d.isoformat()
    t["cancelBy"] = cancel_d.isoformat()
    st = t.get("status") if t.get("status") in _TRIAL_STATUSES else "active"
    t["status"] = st
    days_left = (cancel_d - today).days
    t["daysLeft"] = days_left

    if st == "cancelled":
        t["urgency"] = "cancelled"
        t["statusText"] = "已取消续订" + ((" · " + str(t["cancelledAt"])[:10]) if t.get("cancelledAt") else "")
    elif st == "expired":
        t["urgency"] = "expired"
        t["statusText"] = "试用期已结束 (%s)" % t["expiresAt"]
    elif today > exp_d:
        t["urgency"] = "overdue"
        t["statusText"] = "试用期已过 (%s) 但未标记取消！请立即核查是否已自动续费" % t["expiresAt"]
    elif days_left < 0:
        t["urgency"] = "overdue"
        t["statusText"] = "已超建议取消日 %d 天！立即取消" % abs(days_left)
    elif days_left == 0:
        t["urgency"] = "urgent"
        t["statusText"] = "今天必须取消续订！"
    elif days_left == 1:
        t["urgency"] = "urgent"
        t["statusText"] = "明天建议取消（剩 1 天）"
    else:
        t["urgency"] = "active"
        t["statusText"] = "距建议取消还有 %d 天" % days_left
    return t


_TRIAL_ORDER = {"overdue": 0, "urgent": 1, "active": 2, "cancelled": 3, "expired": 4}


def list_trials():
    tf = _trials_file_path()
    with _lock:
        raw = (_read(tf) or {}).get("trials") or []
    out = [_enrich_trial(x) for x in raw]
    out.sort(key=lambda x: (_TRIAL_ORDER.get(x["urgency"], 9), x.get("cancelBy") or "9999-99-99", x.get("id") or ""))
    return out


def trials_summary(items=None):
    items = list_trials() if items is None else items
    active = [x for x in items if x["urgency"] in ("overdue", "urgent", "active")]
    urgent = [x for x in items if x["urgency"] in ("overdue", "urgent")]
    overdue = [x for x in items if x["urgency"] == "overdue"]
    cancelled = [x for x in items if x["urgency"] == "cancelled"]
    return {
        "total": len(items),
        "activeCount": len(active),
        "urgentCount": len(urgent),
        "overdueCount": len(overdue),
        "cancelledCount": len(cancelled),
    }


def add_trial(data):
    _validate_trial_payload(data)
    bid = (data.get("bundleId") or "").strip()
    app = get_app(bid) if (bid and safe_id(bid)) else None
    app_name_in = (data.get("appName") or "").strip()
    if not bid and not app_name_in:
        raise ValueError("请提供 bundleId 或 appName")
    tf = _trials_file_path()
    with _file_lock(tf):
        os.makedirs(DATA_DIR, exist_ok=True)
        store_data = _read(tf) or {"trials": []}
        items = list(store_data.get("trials") or [])
        days_in = 3 if data.get("trialDays") in (None, "") else _parse_trial_days_strict(data.get("trialDays"))
        start_d, days, exp_d, cancel_d = _compute_trial_dates(
            data.get("startedAt"), days_in, data.get("expiresAt"), data.get("cancelBy")
        )
        base_id = "tr_%s" % time.strftime("%Y%m%d_%H%M%S")
        existing_ids = {x.get("id") for x in items}
        n = 1
        tid = "%s_%d" % (base_id, n)
        while tid in existing_ids:
            n += 1
            tid = "%s_%d" % (base_id, n)
        status = data.get("status") if data.get("status") in _TRIAL_STATUSES else "active"
        entry = {
            "id": tid,
            "bundleId": bid,
            "appName": app_name_in or (app or {}).get("name") or bid or "未命名应用",
            "planName": (data.get("planName") or "").strip(),
            "price": (data.get("price") or "").strip(),
            "country": ((data.get("country") or (app or {}).get("storeCountry") or "us")).lower(),
            "appleId": (data.get("appleId") or "").strip(),
            "trialDays": days,
            "startedAt": start_d.isoformat(),
            "expiresAt": exp_d.isoformat(),
            "cancelBy": cancel_d.isoformat(),
            "status": status,
            "cancelledAt": time.strftime("%Y-%m-%d %H:%M") if status == "cancelled" else None,
            "linkedSessionId": (data.get("linkedSessionId") or "").strip(),
            "reminderAdded": bool(data.get("reminderAdded", False)),
            "note": (data.get("note") or "").strip(),
            "createdAt": now_iso(),
        }
        items.append(entry)
        _write(tf, {"trials": items})
        return _enrich_trial(entry)


def update_trial(tid, patch):
    if not isinstance(patch, dict):
        raise ValueError("更新参数必须是对象")
    tf = _trials_file_path()
    with _file_lock(tf):
        store_data = _read(tf) or {"trials": []}
        items = list(store_data.get("trials") or [])
        target = None
        for x in items:
            if x.get("id") == tid:
                target = x
                break
        if not target:
            return None
        _validate_trial_payload(patch, current=target)
        for k in ("bundleId", "appName", "planName", "price", "country", "appleId", "trialDays", "startedAt", "expiresAt", "cancelBy", "status", "linkedSessionId", "reminderAdded", "note"):
            if k in patch:
                if k == "trialDays" and patch[k] not in (None, ""):
                    target[k] = _parse_trial_days_strict(patch[k])
                elif k == "reminderAdded":
                    target[k] = bool(patch[k])
                elif isinstance(patch[k], str):
                    target[k] = patch[k].strip()
                else:
                    target[k] = patch[k]
        if patch.get("status") == "cancelled":
            target["cancelledAt"] = time.strftime("%Y-%m-%d %H:%M")
        elif patch.get("status") == "active":
            target["cancelledAt"] = None
        if any(k in patch for k in ("startedAt", "trialDays", "expiresAt", "cancelBy")):
            start_d, days, exp_d, cancel_d = _compute_trial_dates(
                target.get("startedAt"), target.get("trialDays", 3),
                patch.get("expiresAt") if "expiresAt" in patch else target.get("expiresAt"),
                patch.get("cancelBy") if "cancelBy" in patch else (None if ("startedAt" in patch or "trialDays" in patch) else target.get("cancelBy")),
            )
            target["startedAt"] = start_d.isoformat()
            target["trialDays"] = days
            target["expiresAt"] = exp_d.isoformat()
            target["cancelBy"] = cancel_d.isoformat()
        _write(tf, {"trials": items})
        return _enrich_trial(target)


def get_trial(tid):
    for item in list_trials():
        if item.get("id") == tid:
            return item
    return None


def _ics_escape(val):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(val or ""))
    return (
        s.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def _ics_fold_line(line, max_octets=75):
    """按 RFC 5545 §3.1 75-octet 字节上限与 UTF-8 字符边界折叠长行。"""
    raw = str(line or "").replace("\r", "").replace("\n", "")
    out = []
    cur = ""
    cur_bytes = 0
    for ch in raw:
        b = len(ch.encode("utf-8"))
        if cur and (cur_bytes + b > max_octets):
            out.append(cur)
            cur = " " + ch
            cur_bytes = 1 + b
        else:
            cur += ch
            cur_bytes += b
    if cur or not out:
        out.append(cur)
    return "\r\n".join(out)


def build_trial_ics(trial):
    """为指定免费试用记录生成 RFC 5545 标准 .ics 日历提醒文本（双 VALARM + 75 字节折行）。"""
    t = _enrich_trial(trial or {})
    today = datetime.date.today()
    cancel_d = _parse_date(t.get("cancelBy")) or today
    next_d = cancel_d + datetime.timedelta(days=1)
    dt_start = cancel_d.strftime("%Y%m%d")
    dt_end = next_d.strftime("%Y%m%d")
    dtstamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    uid = "%s@app-research.local" % (safe_id(t.get("id") or "trial") or "trial")
    app_name = (t.get("appName") or t.get("bundleId") or "App").strip()
    plan_txt = " ".join(x for x in (t.get("planName") or "", t.get("price") or "") if x).strip()
    summary = "⏰ 取消免费试用：%s%s" % (app_name, (" (%s)" % plan_txt) if plan_txt else "")
    desc = (
        "请尽快打开 https://apps.apple.com/account/subscriptions 取消自动续订"
        "（取消后试用期内仍保留 Pro 权益）。"
        "Bundle: %s | 试用截止: %s"
    ) % (t.get("bundleId") or "-", t.get("expiresAt") or "-")
    if t.get("note"):
        desc += " | 备注: %s" % t["note"]

    if cancel_d > today:
        alarms = [
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "TRIGGER:PT10H",
            "DESCRIPTION:%s" % _ics_escape(summary),
            "END:VALARM",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "TRIGGER:-PT14H",
            "DESCRIPTION:%s" % _ics_escape("明天到期提醒：" + summary),
            "END:VALARM",
        ]
    else:
        soon_utc = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() + 900))
        alarms = [
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "TRIGGER;VALUE=DATE-TIME:%s" % soon_utc,
            "DESCRIPTION:%s" % _ics_escape("紧急防扣费提醒：" + summary),
            "END:VALARM",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "TRIGGER:-PT0M",
            "DESCRIPTION:%s" % _ics_escape(summary),
            "END:VALARM",
        ]

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AppResearchWorkbench//TrialGuard//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        "UID:%s" % uid,
        "DTSTAMP:%s" % dtstamp,
        "DTSTART;VALUE=DATE:%s" % dt_start,
        "DTEND;VALUE=DATE:%s" % dt_end,
        "SUMMARY:%s" % _ics_escape(summary),
        "DESCRIPTION:%s" % _ics_escape(desc),
        "URL:https://apps.apple.com/account/subscriptions",
    ] + alarms + [
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    folded = [_ics_fold_line(ln) for ln in lines]
    return "\r\n".join(folded) + "\r\n"


def delete_trial(tid):
    tf = _trials_file_path()
    with _file_lock(tf):
        store_data = _read(tf) or {"trials": []}
        items = list(store_data.get("trials") or [])
        keep = [x for x in items if x.get("id") != tid]
        if len(keep) == len(items):
            return False
        _write(tf, {"trials": keep})
        return True
