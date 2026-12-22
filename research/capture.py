"""采集与媒体拆解器：
1. iPhone 真机循环截图去重，自动裁去异形屏/双面屏右侧硬件黑边，只保留“画面稳定且发生变化”的页面；
2. 本地离线 Vision OCR + 确定性关键词规则自动打基础标签（绝不阻塞实时截图循环）；
3. 支持直接导入手机录屏 (.mov/.mp4) 或批量截图，通过 AVFoundation 高速抽帧并按同样逻辑去重生成流程。
"""
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import traceback

from PIL import Image, ImageChops, ImageStat

from . import chapters, device, explorer, post_paywall, store, telemetry, vlm_grounding, wda_driver

SMALL_W = 64
SMALL_H = 112
STATUS_BAR_RATIO = 0.08  # 裁掉顶部 8%（状态栏与 Mac 兼容窗标题栏）
BOTTOM_BAR_RATIO = 0.04  # 裁掉底部 4%（Home Indicator 横条）
HELPER_BIN = os.path.join(store.ROOT, "bin", "media_helper")


def crop_device_bezel(img):
    """若右侧存在硬件状态黑边（如双屏 iPhone19,4 的 1398x2034 右侧 254px 状态区），自动裁为标准内容区。"""
    w, h = img.size
    if h <= 0 or w <= h * 0.62:
        return img
    x_cut = int(round(h * 9.0 / 16.0))
    if x_cut >= w - 16:
        return img
    strip = img.crop((min(w - 1, x_cut + 4), 0, w, h)).convert("L")
    hist = strip.histogram()
    total = sum(hist)
    if not total:
        return img
    dark_ratio = sum(hist[:10]) / float(total)
    mean = sum(i * c for i, c in enumerate(hist)) / float(total)
    if dark_ratio > 0.96 and mean < 6.0:
        return img.crop((0, 0, x_cut, h))
    return img


def _small(img, allow_crop=True):
    clean = crop_device_bezel(img) if allow_crop else img
    w, h = clean.size
    top = int(h * STATUS_BAR_RATIO)
    bot = max(top + 10, int(h * (1.0 - BOTTOM_BAR_RATIO)))
    crop = clean.crop((0, top, w, bot))
    return crop.convert("L").resize((SMALL_W, SMALL_H), Image.BILINEAR)


def _bottom_strip(small):
    """提取下半屏静态方案/操作区（y = 55%~96%），避开付费墙上半屏视频/轮播图干扰。"""
    w, h = small.size
    y0 = int(h * 0.55)
    y1 = max(y0 + 8, int(h * 0.96))
    return small.crop((0, y0, w, y1))


def change_ratio(a, b, pixel_thr=18):
    """两张小图之间“明显变化”的像素占比（0~1）。"""
    if a is None or b is None or a.size != b.size:
        return 1.0
    diff = ImageChops.difference(a, b).point(lambda v: 255 if v > pixel_thr else 0)
    return ImageStat.Stat(diff).mean[0] / 255.0


def _ocr_similarity(a, b):
    """计算两段 OCR 文案的字符 2-gram 重叠率（0~1），用于容错识别小幅杂讯并判定同页文本。"""
    sa = re.sub(r"\s+", "", (a or "").lower())
    sb = re.sub(r"\s+", "", (b or "").lower())
    if not sa or not sb:
        return 0.0
    ta = set(sa) if len(sa) < 2 else {sa[i:i + 2] for i in range(len(sa) - 1)}
    tb = set(sb) if len(sb) < 2 else {sb[i:i + 2] for i in range(len(sb) - 1)}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(min(len(ta), len(tb)))


def _is_visual_dup(small, history, sens, require_bottom_change=True, bot_thr=0.025):
    """结合固定网格全图对比、最近 24 帧历史库及下半屏静态控件区，判断是否实质为同一界面。"""
    if not history:
        return False
    full_thr = max(float(sens or 0.02), 0.045)
    for h_sm, _ in history[-24:]:
        if change_ratio(small, h_sm, pixel_thr=22) <= full_thr:
            return True
    if require_bottom_change:
        bh = _bottom_strip(small)
        if change_ratio(bh, history[-1][1], pixel_thr=22) <= bot_thr:
            return True
        bot_hist_thr = min(0.020, bot_thr)
        for _, h_bh in history[-12:]:
            if change_ratio(bh, h_bh, pixel_thr=22) <= bot_hist_thr:
                return True
    return False


def is_blank(small):
    st = ImageStat.Stat(small)
    return st.mean[0] < 4 and st.stddev[0] < 3  # 黑屏（锁屏/熄屏）


def run_ocr_boxes(img_path):
    """调用 macOS 原生 Vision 识别文字及归一化坐标框，供 AI 体验官决策使用。"""
    if not os.path.isfile(HELPER_BIN) or not os.path.isfile(img_path):
        return {"text": "", "lines": [], "boxes": []}
    try:
        proc = subprocess.run(
            [HELPER_BIN, "ocr-boxes", img_path],
            capture_output=True, text=True, timeout=15,
        )
        if proc.returncode != 0:
            return {"text": "", "lines": [], "boxes": []}
        data = json.loads(proc.stdout.strip() or "{}")
        return {
            "text": (data.get("text") or "").strip(),
            "lines": data.get("lines") or [],
            "boxes": data.get("boxes") or [],
        }
    except Exception:
        return {"text": "", "lines": [], "boxes": []}


def compact_ocr_boxes(boxes, limit=160):
    """压缩规范化 OCR 坐标框，保留 text/x/y/w/h 三位小数并控制体积。"""
    out = []
    for b in (boxes or []):
        if not isinstance(b, dict):
            continue
        txt = (b.get("text") if b.get("text") is not None else b.get("t")) or ""
        txt = str(txt).strip()
        if not txt:
            continue
        try:
            x = round(float(b.get("x") or 0.0), 3)
            y = round(float(b.get("y") or 0.0), 3)
            w = round(float(b.get("w") or 0.0), 3)
            h = round(float(b.get("h") or 0.0), 3)
        except (TypeError, ValueError):
            continue
        out.append({"t": txt[:160], "x": x, "y": y, "w": w, "h": h})
        if len(out) >= limit:
            break
    return out


def run_ocr(img_path):
    """调用 macOS 原生 Vision 框架离线识别中英文文字。失败时降级返回空字符串。"""
    if not os.path.isfile(HELPER_BIN) or not os.path.isfile(img_path):
        return ""
    try:
        proc = subprocess.run(
            [HELPER_BIN, "ocr", img_path],
            capture_output=True, text=True, timeout=15,
        )
        if proc.returncode != 0:
            return ""
        data = json.loads(proc.stdout.strip() or "{}")
        return (data.get("text") or "").strip()
    except Exception:
        return ""


_PRICE_RE = re.compile(
    r"((?:[$＄¥￥€£]|us\$|rmb|usd|hk\$|nt\$)\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:元|円|rmb|usd))",
    re.I,
)


def infer_tags_from_text(text, idx=1, prev_has_home=False):
    """全 10 类离线确定性规则引擎：覆盖冷启动/引导/问卷/权限/登录/付费墙/优惠/首页/核心功能/设置。"""
    raw = (text or "").strip()
    t = raw.lower()
    tags = []

    has_price = bool(_PRICE_RE.search(t))
    has_billing_word = any(k in t for k in (
        "auto-renew", "autorenew", "自动续费", "自動續費", "订阅条款", "訂閱條款",
        "cancel anytime", "随时取消", "随时可取消", "隨時取消", "隨時可取消",
        "free trial", "免费试用", "免费试听", "免費試用", "免費試聽",
        "免費體驗", "免费体验", "新用戶免費試用", "新用户免费试用", "試用", "方案",
        "start free", "start trial", "subscribe", "membership", "unlimited",
        "unlock everything", "unlock pro", "unlock vip", "unlock all",
        "weekly", "monthly", "yearly", "annual", "/week", "/month", "/year", "/wk", "/mo", "/yr",
        "/周", "/週", "/月", "/年", "per week", "per month", "per year",
        "包周", "包月", "包年", "包週", "连续包", "連續包", "开通会员", "開通會員",
        "选择适合你的方案", "選擇適合你的方案", "vip", "pro plan",
    ))
    has_action = any(k in t for k in (
        "continue", "subscribe", "start", "try ", "unlock",
        "继续", "繼續", "立即开通", "立即開通", "订阅", "訂閱", "解锁", "解鎖",
    ))
    has_restore = ("restore" in t) or ("恢复购买" in t) or ("恢復購買" in t)

    if (has_price and (has_billing_word or has_restore)) or (has_restore and has_billing_word and has_action):
        tags.append("paywall")

    if any(k in t for k in (
        "special offer", "limited time", "limited-time", "% off", "one-time offer",
        "one time offer", "限时优惠", "限時優惠", "专属优惠", "專屬優惠", "立减", "立減", "特惠", "折扣", "挽留",
    )) or ("save " in t and "%" in t):
        tags.append("offer")

    if (("allow" in t and "don't allow" in t)
            or ("允许" in t and "不允许" in t)
            or ("允許" in t and "不允許" in t)
            or "ask app not to track" in t
            or "要求app不跟踪" in t
            or "要求 app 不跟踪" in t
            or "要求app不追踪" in t
            or "要求 app 不追踪" in t
            or "要求app不要追蹤" in t
            or "要求 app 不要追蹤" in t
            or (("追踪" in t or "追蹤" in t) and ("活动吗" in t or "活動嗎" in t))
            or "使用无线数据" in t
            or "使用無線數據" in t
            or "track your activity" in t
            or "would like to send you notifications" in t
            or "would like to access" in t
            or "想给您发送通知" in t
            or "想給您傳送通知" in t
            or "想访问您的" in t
            or "想取用您的" in t
            or "enable notifications" in t):
        tags.append("permission")

    if any(k in t for k in (
        "sign in with apple", "continue with apple", "通过 apple 登录", "使用 apple 登录",
        "透過 apple 登入", "使用 apple 登入", "通過 apple 登錄",
        "continue with google", "sign in with google", "continue with email",
        "already have an account", "create account", "获取验证码", "獲取驗證碼",
        "手机号登录", "手機號登錄", "註冊", "登录", "登錄",
    )):
        tags.append("signup")

    if "permission" not in tags and "paywall" not in tags and ((("?" in t or "？" in t) and any(k in t for k in (
        "goal", "how often", "what brings", "choose your", "select your", "how old",
        "your age", "gender", "which model", "which car", "what's your", "what is your", "car brand",
        "目标", "目標", "选择你的", "選擇你的", "多久", "了解你", "定制", "個人化",
    ))) or any(k in t for k in ("customizing your plan", "personalizing your", "正在为您定制", "正在為您定制"))):
        tags.append("quiz")

    if not tags and idx == 1 and 0 < len(raw) <= 28:
        tags.append("splash")

    if not any(x in tags for x in ("paywall", "permission", "signup")):
        first_line = next((ln.strip().lower() for ln in raw.splitlines() if ln.strip()), "")
        settings_hits = sum(1 for k in (
            "settings", "设置", "設定", "account", "账户", "帳戶", "管理订阅", "管理訂閱",
            "language", "语言", "語言", "版本", "version", "about", "关于", "關於",
            "清除缓存", "隐私设置", "隱私設定", "帮助", "幫助", "通知设置", "通知設定",
            "general", "通用", "appearance", "外观",
        ) if k in t)
        if settings_hits >= 2 or (len(first_line) <= 16 and first_line in (
            "设置", "設定", "settings", "我的", "profile", "account", "账户", "帳戶",
        )):
            tags.append("settings")

    if not tags and raw:
        if len(raw) <= 220 and any(k in t for k in (
            "welcome", "欢迎", "歡迎", "get started", "开始使用", "開始使用",
            "立即体验", "立即體驗", "下一步", "next", "continue", "继续", "繼續",
            "skip", "跳过", "跳過", "正在为您开启", "正在為您開啟", "开启进阶", "開啟進階",
            "100+ languages",
        )):
            tags.append("onboarding")
        else:
            home_hits = sum(1 for k in (
                "首页", "首頁", "主页", "主頁", "发现", "發現",
                "語音翻譯", "语音翻译", "同聲傳譯", "同声传译", "拍照翻譯", "拍照翻译",
                "輸入文字", "输入文字", "enter text", "示例",
                "history", "历史", "歷史", "translate", "voice", "camera",
                "home", "explore", "library", "chat", "today", "我的", "profile",
            ) if k in t)
            if not prev_has_home and home_hits >= 2:
                tags.append("home")
            elif len(raw) >= 18 or prev_has_home:
                tags.append("feature")

    return tags


# ---------- 后台 OCR 队列（真机实时采集时不阻塞主循环） ----------
_ocr_queue = queue.Queue()
_ocr_worker_started = False
_ocr_worker_lock = threading.Lock()
_ocr_cond = threading.Condition()
_ocr_inflight = {}


def _ocr_worker():
    while True:
        bid, sid, idx, img_path, auto_tag = _ocr_queue.get()
        try:
            res = run_ocr_boxes(img_path)
            text = (res.get("text") or "").strip()
            boxes = compact_ocr_boxes(res.get("boxes"))
            patch = {}
            if text:
                patch["ocrText"] = text
            if boxes:
                patch["ocrBoxes"] = boxes
            if auto_tag and text:
                sess = store.get_session(bid, sid)
                frames = (sess or {}).get("frames", [])
                frame = next((f for f in frames if f["idx"] == idx), None)
                if frame and not frame.get("manualTags") and not frame.get("tags"):
                    pos = next((i + 1 for i, f in enumerate(frames) if f["idx"] == idx), idx)
                    prev_has_home = any(
                        "home" in (f.get("tags") or [])
                        for f in frames if f["idx"] < idx
                    )
                    inferred = infer_tags_from_text(text, idx=pos, prev_has_home=prev_has_home)
                    if inferred:
                        patch["tags"] = inferred
                        patch["manualTags"] = False
            if patch:
                store.update_frame(bid, sid, idx, patch)
            refresh_session_chapters(bid, sid)
        except Exception:
            pass
        finally:
            _ocr_queue.task_done()
            key = (bid, sid)
            with _ocr_cond:
                rem = int(_ocr_inflight.get(key, 0)) - 1
                if rem <= 0:
                    _ocr_inflight.pop(key, None)
                else:
                    _ocr_inflight[key] = rem
                _ocr_cond.notify_all()


def enqueue_ocr(bid, sid, idx, img_path, auto_tag=True):
    global _ocr_worker_started
    with _ocr_worker_lock:
        if not _ocr_worker_started:
            t = threading.Thread(target=_ocr_worker, daemon=True)
            t.start()
            _ocr_worker_started = True
    key = (bid, sid)
    with _ocr_cond:
        _ocr_inflight[key] = int(_ocr_inflight.get(key, 0)) + 1
    _ocr_queue.put((bid, sid, idx, img_path, auto_tag))


def flush_session(bid, sid, timeout=12.0):
    """等待指定会话在后台 OCR 队列中的待识别帧排空（避免刚进付费墙即停止导致 handoff 漏判）。"""
    key = (bid, sid)
    deadline = time.time() + float(timeout or 0.0)
    with _ocr_cond:
        while _ocr_inflight.get(key, 0) > 0:
            rem = deadline - time.time()
            if rem <= 0:
                return False
            _ocr_cond.wait(timeout=rem)
    return True


def _save_processed_frame(bid, sid, img, timestamp_sec, manual=False, crop_bezel=True, trigger="", checkpoint=None):
    """统一将图像裁边、写入原图与缩略图，并登记到 session.json。返回 (frame, full_png_path, count)。"""
    clean_sid = store.safe_id(sid)
    if not clean_sid:
        raise LookupError("非法流程 ID")
    clean = crop_device_bezel(img) if crop_bezel else img
    rgb = clean.convert("RGB")
    base = os.path.join(store.sessions_dir(bid), clean_sid)
    with store._lock:
        sess = store.get_session(bid, clean_sid)
        if not sess:
            raise LookupError("找不到该流程: %s" % sid)
        os.makedirs(os.path.join(base, "frames"), exist_ok=True)
        os.makedirs(os.path.join(base, "thumbs"), exist_ok=True)
        idx = (max([f["idx"] for f in sess["frames"]]) + 1) if sess["frames"] else 1
        name = "%04d" % idx
        png_path = os.path.join(base, "frames", name + ".png")
        thumb_path = os.path.join(base, "thumbs", name + ".jpg")
        rgb.save(png_path, optimize=False)
        th = rgb.copy()
        th.thumbnail((360, 1000), Image.LANCZOS)
        th.save(thumb_path, quality=82)
        cp = post_paywall.normalize_checkpoint(checkpoint, sub_state=sess.get("subState") or "") if checkpoint else None
        cp_tags = list(cp.get("tags") or []) if cp else []
        cp_note = (cp.get("note") or "") if cp else ""
        frame = {
            "idx": idx,
            "file": "frames/%s.png" % name,
            "thumb": "thumbs/%s.jpg" % name,
            "t": round(float(timestamp_sec), 1),
            "w": rgb.size[0],
            "h": rgb.size[1],
            "tags": cp_tags,
            "note": cp_note,
            "ocrText": "",
            "hidden": False,
            "manual": bool(manual),
        }
        if cp:
            frame["checkpoint"] = {
                "node": cp["node"],
                "label": cp["label"],
                "phase": cp["phase"],
                "chapterType": cp["chapterType"],
            }
            if cp_tags:
                frame["manualTags"] = True
            if cp.get("chapterType"):
                frame["chapterType"] = cp["chapterType"]
        if trigger:
            frame["trigger"] = trigger
        sess["frames"].append(frame)
        if not sess.get("resolution"):
            sess["resolution"] = "%d×%d" % (rgb.size[0], rgb.size[1])
        store.save_session(bid, sess)
        return frame, png_path, len(sess["frames"])


def compute_stage_ranges(sess):
    """为流程中每张关键帧补全阶段区间 tEnd 与 clipDuration（秒），便于逐段回放视频。"""
    frames = sess.get("frames") or []
    if not frames:
        return frames
    vd = float(sess.get("videoDuration") or 0.0)
    last_t = float(frames[-1].get("t") or 0.0)
    end_total = max(vd, last_t + 1.2)
    for i, f in enumerate(frames):
        t0 = float(f.get("t") or 0.0)
        if i + 1 < len(frames):
            t1 = float(frames[i + 1].get("t") or t0)
        else:
            t1 = max(t0 + 1.2, end_total)
        t1 = round(max(t0 + 0.3, t1), 1)
        f["tEnd"] = t1
        f["clipDuration"] = round(max(0.0, t1 - t0), 1)
    return frames


def refresh_session_chapters(bid, sid, force_auto=False, retag=False):
    """重新计算并持久化指定流程的时间范围、Chapters 章节与漏斗画像。"""
    with store._lock:
        cur = store.get_session(bid, sid)
        if not cur:
            return None
        if retag:
            prev_has_home = False
            for pos, f in enumerate(cur.get("frames") or [], 1):
                if not f.get("manualTags"):
                    text = f.get("ocrText") or ""
                    if text:
                        f["tags"] = infer_tags_from_text(text, idx=pos, prev_has_home=prev_has_home)
                        f["manualTags"] = False
                if "home" in (f.get("tags") or []):
                    prev_has_home = True
        compute_stage_ranges(cur)
        chapters.analyze_session(cur, force_auto=force_auto)
        store.save_session(bid, cur)
        return cur


def assemble_video_from_frames(timeline, end_t, out_mp4, max_width=720, max_height=1440):
    """调用原生 media_helper 将带时间戳序列帧合成为等比 H.264 MP4 视频。"""
    if not timeline or not os.path.isfile(HELPER_BIN):
        return None
    fd, manifest_path = tempfile.mkstemp(prefix="appr_m_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as mf:
            json.dump({
                "frames": timeline,
                "endTime": round(float(end_t or 0.0), 2),
                "maxWidth": int(max_width),
                "maxHeight": int(max_height),
            }, mf, ensure_ascii=False)
        proc = subprocess.run(
            [HELPER_BIN, "assemble-video", manifest_path, out_mp4],
            capture_output=True, text=True, timeout=180,
        )
        if proc.returncode != 0 or not os.path.isfile(out_mp4):
            raise RuntimeError(proc.stderr.strip() or "合成同步视频失败")
        return json.loads((proc.stdout or "").strip() or "{}")
    finally:
        try:
            os.remove(manifest_path)
        except OSError:
            pass


# ---------- 真机 / Mac / 模拟器 双轨体验官实时采集 ----------
class Capturer(object):
    """单例采集器：同一时间只采集一个 App 的一个流程。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._thread = None
        self._active_sid = None
        self._stop = threading.Event()
        self._discard = threading.Event()
        self._force = threading.Event()
        self._pending_checkpoint = None
        self.state = self._idle_state()

    @staticmethod
    def _idle_state():
        return {
            "running": False, "bundleId": None, "sessionId": None, "udid": None,
            "deviceKind": None, "deviceName": None, "language": None,
            "subState": "", "pairedSessionId": "", "stopReason": "", "handoff": None,
            "autoExplore": False, "step": 0, "maxSteps": 20, "lastAction": "",
            "sameFrameActions": 0, "autoActions": [], "utgSummary": {"nodes": 0, "edges": 0, "ineffectiveCount": 0},
            "frames": 0, "shots": 0, "lastFrameUrl": None, "lastShotAt": None,
            "lastCheckpoint": None, "coveredNodes": [],
            "startedAt": None, "error": None, "message": "空闲",
        }

    def start(self, bundle_id, udid, name="", launch=False, sensitivity=0.02, interval=0.0,
              crop_bezel=True, auto_tag=True, device_kind=None, device_name="", url=None,
              language="", action_triggered=True, record_video=True,
              auto_explore=True, max_steps=20, sub_state="", allow_permissions=True,
              paired_session_id=""):
        with self._lock:
            if self.state["running"] or (self._thread and self._thread.is_alive()):
                raise RuntimeError("已有采集在进行中，请先停止")
            if not store.get_app(bundle_id):
                raise RuntimeError("请先把该 App 加入资料库")
            kind = device.infer_kind(udid, device_kind)
            if kind == "mac" and not device.mac_screen_permission(request=False):
                host_app = device.detect_host_app()
                raise RuntimeError(
                    "尚未开启「%s」的 macOS 窗口录屏权限：请先点击「弹窗申请」或在「录屏与系统录音」中开启后重试（也可双击 启动拆解库.command）"
                    % host_app
                )
            is_auto_exp = bool(auto_explore and kind in ("mac", "physical"))
            if is_auto_exp and kind == "mac" and not device.mac_ax_permission(request=False):
                host_app = device.detect_host_app()
                raise RuntimeError(
                    "尚未开启「%s」的 macOS 辅助功能权限（AI 自动点击巡航所需）：请点击「打开辅助功能设置」或「弹窗申请」勾选后重试"
                    % host_app
                )
            if is_auto_exp and kind == "physical":
                wst = wda_driver.wda_status()
                if not wst.get("connected"):
                    raise RuntimeError(
                        "真机 AI 自动巡航尚未连接到 WebDriverAgent（%s）：请先在 Xcode 启动手机上的 WebDriverAgentRunner，并点击采集台上方的「一键转发 8100 端口」（或切换为手动模式）"
                        % wst.get("url", "127.0.0.1:8100")
                    )
            if not device_name:
                if kind == "mac":
                    device_name = "本机 Mac"
                else:
                    for d in device.list_all_devices([]):
                        if d.get("udid") == udid:
                            device_name = "%s（模拟器）" % d["name"] if kind == "simulator" else d["name"]
                            break
            lang = (language or "").strip()
            norm_sub = store.normalize_sub_state(sub_state, "")
            pair_sid = (paired_session_id or "").strip()
            act_trig = bool(action_triggered)
            rec_vid = bool(record_video)
            max_st = max(3, min(40, int(max_steps or 20)))
            mode = "auto-explore" if is_auto_exp else ("experience" if act_trig else "auto")
            sess = store.create_session(
                bundle_id, name or "流程 %s" % time.strftime("%m-%d %H:%M"),
                device=udid, device_name=device_name or udid, device_kind=kind,
                source="device", language=lang, mode=mode, sub_state=norm_sub,
                paired_session_id=pair_sid,
            )
            self._stop.clear()
            self._discard.clear()
            self._force.clear()
            self._pending_checkpoint = None
            self._active_sid = sess["id"]
            self.state = self._idle_state()
            self.state.update({
                "running": True, "bundleId": bundle_id, "sessionId": sess["id"], "udid": udid,
                "deviceKind": kind, "deviceName": device_name or udid, "language": lang,
                "subState": norm_sub, "pairedSessionId": pair_sid,
                "autoExplore": is_auto_exp, "step": 0, "maxSteps": max_st, "lastAction": "",
                "startedAt": store.now_iso(), "message": "准备中…",
            })
            th = threading.Thread(
                target=self._loop,
                args=(bundle_id, sess["id"], udid, kind, launch, float(sensitivity), float(interval),
                      bool(crop_bezel), bool(auto_tag), url, lang, act_trig, rec_vid, is_auto_exp, max_st,
                      bool(allow_permissions)),
                daemon=True,
            )
            self._thread = th
            th.start()
            return sess

    def stop(self, discard=False):
        if discard:
            self._discard.set()
        self._stop.set()
        with self._lock:
            t = self._thread
            bid = self.state.get("bundleId")
            sid = self.state.get("sessionId")
        if t and t.is_alive() and threading.current_thread() != t:
            t.join(timeout=30)
        deleted = False
        if discard and bid and sid:
            try:
                deleted = bool(store.delete_session(bid, sid))
            except Exception:
                deleted = False
        with self._lock:
            if not (self._thread and self._thread.is_alive()):
                self._thread = None
            self._pending_checkpoint = None
            if discard:
                self._active_sid = None
                self._discard.clear()
                self.state = self._idle_state()
                self.state["message"] = "已停止并丢弃本次未完成录制" if deleted else "已停止"
                res = dict(self.state)
                res["discarded"] = deleted
                res["deletedSessionId"] = sid if deleted else None
                return res
            return dict(self.state)

    def snap(self, checkpoint=None):
        """手动强制保存当前画面，可选附带节点打点元数据（checkpoint）。"""
        with self._lock:
            sub_st = self.state.get("subState") or ""
            cp = post_paywall.normalize_checkpoint(checkpoint, sub_state=sub_st) if checkpoint else None
            self._pending_checkpoint = cp
            self._force.set()
            return cp

    def _poll_mac_action(self, bid, start_ts, last_seen_wall, last_saved_idx, sid):
        """检查体验官在 Mac 目标窗口中的最新点击/键盘/滚轮动作，并记录到上一阶段帧。"""
        inp = device.mac_input_state(bid)
        act_sec = inp.get("lastActionSec", 99999.0)
        if not inp.get("targetActive") or act_sec >= 0.75:
            return None, last_seen_wall
        act_wall = time.time() - float(act_sec)
        if act_wall - last_seen_wall <= 0.45:
            return None, last_seen_wall
        rel_t = round(max(0.0, act_wall - start_ts), 1)
        act_obj = {"type": inp.get("lastActionType") or "click", "t": rel_t}
        if inp.get("inWindow") and "relX" in inp and "relY" in inp:
            act_obj["x"] = inp["relX"]
            act_obj["y"] = inp["relY"]
        if last_saved_idx is not None:
            store.update_frame(bid, sid, last_saved_idx, {"nextAction": act_obj})
        return dict(act_obj, until=time.time() + 4.5), act_wall

    def _loop(self, bid, sid, udid, kind, launch, sens, interval, crop_bezel, auto_tag,
              url=None, language="", action_triggered=True, record_video=True,
              auto_explore=False, max_steps=12, allow_permissions=True):
        tmpdir = tempfile.mkdtemp(prefix="appr_")
        tmp = os.path.join(tmpdir, "shot.jpg" if kind == "mac" else "shot.png")
        vid_dir = os.path.join(tmpdir, "vid") if record_video else None
        if vid_dir:
            os.makedirs(vid_dir, exist_ok=True)
        video_timeline = []
        last_vid_ts = -1.0

        prev_small = None
        saved_small = None
        history = []  # 最近 24 个已保存/已稳定特征 [(small, bottom_strip)]
        unstable = 0
        stable_thr = max(0.004, sens / 2.0)
        start_ts = time.time()
        launch_ts = start_ts
        last_saved_ts = -999.0
        last_saved_idx = None
        last_seen_action_wall = 0.0
        pending_action = None
        allow_crop = bool(crop_bezel and kind == "physical" and not auto_explore)
        sess_dir = os.path.join(store.sessions_dir(bid), sid)

        # AI 体验官自动巡航状态（支持 Mac 窗口与真机 WDA）
        use_wda = bool(auto_explore and kind == "physical")
        vg_fn = vlm_grounding.build_vlm_grounding_fn() if (auto_explore and kind in ("mac", "physical")) else None
        exp = explorer.AutoExplorer(allow_permissions=allow_permissions, allow_scroll=use_wda, allow_hid_fallback=use_wda, visual_grounding_fn=vg_fn) if (auto_explore and kind in ("mac", "physical")) else None
        tel_enabled = (kind == "physical") and (os.environ.get("APP_RESEARCH_TELEMETRY", "1") != "0")
        tel_collector = telemetry.TelemetryCollector(udid=udid, out_dir=sess_dir, enabled=tel_enabled)
        if tel_enabled:
            tel_collector.start()
        auto_step = 0
        same_frame_actions = 0
        MAX_SAME_FRAME_ACTIONS = 5
        auto_actions_log = []
        last_auto_act_ts = start_ts
        after_click_until = 0.0
        pending_auto_save_until = 0.0
        settled_since = None
        exp_ocr_tmp = os.path.join(tmpdir, "exp_ocr.jpg")
        finish_reason = None
        stop_reason = ""
        loop_prev_has_home = False
        window_normalized = False

        try:
            if kind == "simulator":
                self.state["message"] = "准备模拟器…"
                device.boot_simulator(udid)
            if launch or (kind == "simulator" and url):
                self.state["message"] = "正在启动目标…"
                launch_ts = time.time()
                try:
                    if use_wda:
                        try:
                            wda_driver.wda_launch_app(bid)
                        except Exception:
                            device.launch_for(udid, kind, bid, terminate_existing=True, url=url, language=language)
                    else:
                        device.launch_for(
                            udid, kind, bid, terminate_existing=True, url=url,
                            language=language, background=bool(auto_explore and kind == "mac"),
                        )
                except Exception as e:
                    self.state["error"] = "启动失败：%s" % e
                launch_ts = time.time()
                time.sleep(0.9)

            self.state["message"] = "采集中（真机 WDA）" if use_wda else "采集中"
            device_spec_saved = False
            while not self._stop.is_set():
                t0 = time.time()
                try:
                    if use_wda:
                        try:
                            wda_driver.wda_screenshot(tmp)
                        except Exception:
                            device.screenshot_for(udid, kind, tmp, bundle_id=bid)
                    else:
                        device.screenshot_for(udid, kind, tmp, bundle_id=bid)
                    with Image.open(tmp) as raw_im:
                        raw_im.load()
                        img = raw_im.copy()
                except Exception as e:
                    msg = str(e)
                    if kind == "mac" and "录屏权限" in msg:
                        self.state["error"] = "截图失败：%s" % msg
                        break
                    if kind == "mac" and (time.time() - launch_ts) < 6.0 and ("未找到" in msg or "应用未运行" in msg):
                        self.state["message"] = "等待目标应用窗口出现…"
                        time.sleep(0.6)
                        continue
                    self.state["error"] = "截图失败：%s" % msg
                    time.sleep(1.0)
                    continue

                if kind == "mac" and not window_normalized:
                    window_normalized = True
                    iw, ih = img.size
                    if ih > 0 and ((iw / float(ih)) > 0.58 or ih < 680):
                        try:
                            rs = device.mac_resize_window(bid, 393, 852)
                            if rs.get("resized"):
                                time.sleep(0.35)
                                continue
                        except Exception:
                            pass

                now = time.time()
                self.state["shots"] += 1
                self.state["lastShotAt"] = store.now_iso()
                clean = crop_device_bezel(img) if allow_crop else img
                if use_wda and not device_spec_saved:
                    device_spec_saved = True
                    try:
                        ws_w, ws_h = wda_driver.window_size(img_size=clean.size)
                        spec = {"rawW": clean.size[0], "rawH": clean.size[1], "logicalW": ws_w, "logicalH": ws_h, "cropped": allow_crop}
                        self.state["deviceSpec"] = spec
                        store.update_session(bid, sid, {"deviceSpec": spec})
                    except Exception:
                        pass
                self._write_live(clean)
                small = _small(clean, allow_crop=False)
                if is_blank(small):
                    if kind == "physical":
                        device.invalidate_display_cache(udid)
                    self.state["message"] = "屏幕熄灭/黑屏，请点亮屏幕"
                    prev_small = small
                    continue
                self.state["error"] = None

                # 轨道 A：同步记录连续录屏帧（仅在开启录屏且间隔 >= 0.22s，上限 1800 帧）
                if vid_dir and len(video_timeline) < 1800 and (now - last_vid_ts >= 0.22):
                    vname = "%05d.jpg" % (len(video_timeline) + 1)
                    vpath = os.path.join(vid_dir, vname)
                    vimg = clean.convert("RGB")
                    if vimg.size[0] > 720 or vimg.size[1] > 1440:
                        vimg.thumbnail((720, 1440), Image.BILINEAR)
                    vimg.save(vpath, quality=78)
                    video_timeline.append({"path": vpath, "t": round(max(0.0, now - start_ts), 2)})
                    last_vid_ts = now

                # 轨道 B：体验官操作感知（仅手动体验官模式启用）
                if kind == "mac" and action_triggered and exp is None:
                    new_act, last_seen_action_wall = self._poll_mac_action(
                        bid, start_ts, last_seen_action_wall, last_saved_idx, sid
                    )
                    if new_act:
                        pending_action = new_act

                bh = _bottom_strip(small)
                forced = self._force.is_set()
                stable = change_ratio(small, prev_small, pixel_thr=22) <= stable_thr
                unstable = 0 if stable else unstable + 1
                changed = True if saved_small is None else (change_ratio(small, saved_small, pixel_thr=22) > sens)
                r_saved = 1.0 if saved_small is None else change_ratio(small, saved_small, pixel_thr=22)
                r_bot = 1.0 if saved_small is None else change_ratio(bh, _bottom_strip(saved_small), pixel_thr=22)
                prev_small = small

                should_save = False
                trig = ""
                elapsed = now - start_ts
                since_save = now - last_saved_ts
                in_launch = (last_saved_idx is None) or (elapsed < 8.0)
                in_action_win = bool(pending_action and now <= pending_action["until"])

                if forced:
                    should_save, trig = True, "manual"
                elif in_launch:
                    if exp is None:
                        self.state["message"] = "捕获启动与首屏…"
                    if (last_saved_idx is None) or (
                        since_save >= 0.8 and changed and (stable or unstable >= 4)
                        and not _is_visual_dup(small, history, sens, require_bottom_change=True, bot_thr=0.025)
                    ):
                        should_save, trig = True, "launch"
                elif exp is not None:
                    if now <= pending_auto_save_until:
                        if since_save >= 0.8 and changed and (stable or (unstable >= 6 and since_save >= 1.8)):
                            # 背景轮播动画页若下半屏静态卡片毫无变化（r_bot <= 0.024），不重复刷屏存帧
                            if r_bot > 0.024 or r_saved > 0.28:
                                if not _is_visual_dup(small, history, sens, require_bottom_change=(r_bot <= 0.024), bot_thr=0.024):
                                    should_save, trig = True, "auto_click"
                                    pending_auto_save_until = 0.0
                    elif stable and since_save >= 1.5 and r_saved > 0.35 and r_bot > 0.25:
                        if not _is_visual_dup(small, history, sens, require_bottom_change=True, bot_thr=0.04):
                            should_save, trig = True, "auto"
                elif kind == "mac" and action_triggered:
                    if in_action_win:
                        self.state["message"] = "捕捉体验官点击响应…"
                        if since_save >= 0.8 and changed and (stable or (unstable >= 6 and since_save >= 2.0)):
                            req_bot = (r_bot <= 0.022)
                            full_sens = sens if not req_bot else max(sens, 0.045)
                            if not _is_visual_dup(small, history, full_sens, require_bottom_change=req_bot, bot_thr=0.022):
                                should_save = True
                                trig = pending_action.get("type") or "click"
                                pending_action = None
                    else:
                        self.state["message"] = "体验官待命 · 后台录屏中（操作应用进入下一阶段）" if record_video else "体验官待命 · 点击目标应用进入下一阶段"
                        if stable and since_save >= 1.5 and r_saved > 0.35 and r_bot > 0.25:
                            if not _is_visual_dup(small, history, sens, require_bottom_change=True, bot_thr=0.04):
                                should_save, trig = True, "auto"
                else:
                    self.state["message"] = "采集中（自动防动画去重）"
                    if (last_saved_idx is None or since_save >= 1.0) and changed and (stable or (unstable >= 8 and since_save >= 2.5)):
                        if not _is_visual_dup(small, history, sens, require_bottom_change=True, bot_thr=0.025):
                            should_save, trig = True, "auto"

                if should_save:
                    cp_to_save = None
                    if forced:
                        with self._lock:
                            cp_to_save = self._pending_checkpoint
                            self._pending_checkpoint = None
                    frame, png_path, count = _save_processed_frame(
                        bid, sid, clean, now - start_ts, manual=forced, crop_bezel=False,
                        trigger=("checkpoint" if cp_to_save else trig), checkpoint=cp_to_save,
                    )
                    self.state["frames"] = count
                    self.state["lastFrameUrl"] = store.frame_url(bid, sid, frame["thumb"])
                    if cp_to_save:
                        self.state["lastCheckpoint"] = cp_to_save
                        covered = list(self.state.get("coveredNodes") or [])
                        if cp_to_save.get("node") and cp_to_save["node"] not in covered:
                            covered.append(cp_to_save["node"])
                            self.state["coveredNodes"] = covered
                        refresh_session_chapters(bid, sid)
                    saved_small = small
                    history.append((small, bh))
                    if len(history) > 24:
                        history.pop(0)
                    last_saved_ts = now
                    last_saved_idx = frame["idx"]
                    same_frame_actions = 0
                    self.state["sameFrameActions"] = 0
                    settled_since = None
                    unstable = 0
                    self._force.clear()
                    enqueue_ocr(bid, sid, frame["idx"], png_path, auto_tag=auto_tag)

                # 轨道 C：AI 体验官自动巡航决策与安全点击
                if exp is not None and last_saved_idx is not None and now >= after_click_until and not self._stop.is_set():
                    anim_ready = (now - last_auto_act_ts) >= (2.2 if auto_step == 0 else 2.6)
                    if stable or anim_ready:
                        if settled_since is None:
                            settled_since = now
                        dwell = 1.6 if auto_step == 0 else 1.4
                        if anim_ready or (now - settled_since) >= dwell:
                            clean.convert("RGB").save(exp_ocr_tmp, quality=88)
                            ob = run_ocr_boxes(exp_ocr_tmp)
                            ui_tree = wda_driver.wda_ui_tree(img_size=clean.size) if use_wda else device.mac_ui_tree(bid)
                            tags = infer_tags_from_text(ob["text"], idx=self.state["frames"] or 1, prev_has_home=loop_prev_has_home)
                            if "home" in tags:
                                loop_prev_has_home = True
                            struct_hash = explorer.compute_structure_hash(ui_tree=ui_tree, ocr_boxes=ob["boxes"])
                            page_key = "%s|%s" % ("-".join(sorted(tags)), struct_hash)

                            # Stoat restore_app 守护 + LLM-Explorer 瞬时 INEFFECTIVE 转移回写
                            if exp.last_transition is not None:
                                active_bid = None
                                if use_wda:
                                    ai = wda_driver.wda_active_app()
                                    if ai and ai.get("bundleId"):
                                        active_bid = ai["bundleId"]
                                tr = exp.record_transition(
                                    new_page_key=page_key,
                                    visual_changed=(same_frame_actions == 0),
                                    dst_bundle_id=active_bid,
                                    target_bundle_id=bid if use_wda else None,
                                )
                                self.state["utgSummary"] = exp.utg_summary()
                                if tr == "restore_app" and use_wda:
                                    try:
                                        wda_driver.wda_activate_app(bid)
                                    except Exception:
                                        pass
                                    last_auto_act_ts = time.time()
                                    after_click_until = last_auto_act_ts + 1.4
                                    settled_since = None
                                    continue

                            dec = exp.decide_next_action(
                                img=clean, ocr_text=ob["text"], ocr_boxes=ob["boxes"],
                                ui_tree=ui_tree, tags=tags, page_key=page_key,
                            )
                            act = dec.get("action")
                            if act == "stop":
                                stop_reason = dec.get("stopReason") or "explore_completed"
                                finish_reason = "自动巡航完成：" + (dec.get("reason") or "探索结束")
                                self.state["message"] = finish_reason
                                break
                            elif act == "wait":
                                self.state["message"] = "AI 体验官：%s" % (dec.get("label") or "等待加载…")
                                settled_since = (now - 0.8) if dec.get("waitFast") else now
                            elif act in ("click", "click_abs", "key", "wda_alert_accept", "wda_alert_dismiss", "scroll"):
                                if same_frame_actions >= MAX_SAME_FRAME_ACTIONS:
                                    stop_reason = "stagnation_detected"
                                    finish_reason = "同一画面连续 %d 步无变化（已自动停止，避免浪费步数）" % same_frame_actions
                                    self.state["message"] = finish_reason
                                    break
                                if auto_step >= max_steps:
                                    stop_reason = "max_steps_reached"
                                    finish_reason = "已达到预设最大步数 (%d 步)，自动收尾" % max_steps
                                    self.state["message"] = finish_reason
                                    break
                                auto_step += 1
                                same_frame_actions += 1
                                act_rel_t = round(max(0.0, time.time() - start_ts), 1)
                                na = {
                                    "type": "scroll" if act == "scroll" else "auto_click",
                                    "label": dec.get("label") or "",
                                    "t": act_rel_t,
                                }
                                if dec.get("x") is not None and dec.get("y") is not None:
                                    na["x"] = dec["x"]
                                    na["y"] = dec["y"]
                                auto_actions_log.append({
                                    "step": auto_step,
                                    "frameIdx": last_saved_idx,
                                    "action": na["type"],
                                    "label": na["label"],
                                    "x": na.get("x"),
                                    "y": na.get("y"),
                                    "t": act_rel_t,
                                })
                                if len(auto_actions_log) > 40:
                                    auto_actions_log = auto_actions_log[-40:]
                                store.update_frame(bid, sid, last_saved_idx, {"nextAction": na})
                                self.state["step"] = auto_step
                                self.state["sameFrameActions"] = same_frame_actions
                                self.state["autoActions"] = auto_actions_log[-10:]
                                self.state["lastAction"] = dec.get("label") or ""
                                self.state["message"] = "AI 体验官 (%d/%d)：%s" % (auto_step, max_steps, dec.get("label") or "")
                                def _exec_action():
                                    if use_wda:
                                        if act == "click":
                                            if dec.get("modality") == "hid":
                                                try:
                                                    wda_driver.wda_hid_tap(dec["x"], dec["y"], udid=udid)
                                                except Exception:
                                                    wda_driver.wda_tap(
                                                        dec["x"], dec["y"],
                                                        target_label=dec.get("targetLabel"),
                                                        img_size=clean.size,
                                                    )
                                            else:
                                                wda_driver.wda_tap(
                                                    dec["x"], dec["y"],
                                                    target_label=dec.get("targetLabel"),
                                                    img_size=clean.size,
                                                )
                                        elif act == "wda_alert_accept":
                                            wda_driver.wda_accept_alert(
                                                button_name=dec.get("button"),
                                                fallback_xy=(dec.get("x"), dec.get("y")),
                                                img_size=clean.size,
                                            )
                                        elif act == "wda_alert_dismiss":
                                            wda_driver.wda_dismiss_alert(
                                                button_name=dec.get("button"),
                                                fallback_xy=(dec.get("x"), dec.get("y")),
                                                img_size=clean.size,
                                            )
                                        elif act == "scroll":
                                            wda_driver.wda_swipe(
                                                dec.get("fromX", 0.50),
                                                dec.get("fromY", 0.74),
                                                dec.get("toX", 0.50),
                                                dec.get("toY", 0.28),
                                                img_size=clean.size,
                                            )
                                        elif act == "key":
                                            wda_driver.wda_dismiss_alert(img_size=clean.size)
                                    else:
                                        if act == "click":
                                            device.mac_click(bid, dec["x"], dec["y"])
                                        elif act == "click_abs":
                                            device.mac_click_abs(dec["absX"], dec["absY"])
                                        else:
                                            device.mac_press_key(bid, dec.get("keycode") or 53)
                                try:
                                    _exec_action()
                                except Exception as ae:
                                    if use_wda:
                                        try:
                                            wda_driver.reset_session()
                                            time.sleep(0.35)
                                            _exec_action()
                                        except Exception as ae2:
                                            self.state["error"] = "自动点击失败：%s" % ae2
                                            break
                                    else:
                                        self.state["error"] = "自动点击失败：%s" % ae
                                        break
                                last_auto_act_ts = time.time()
                                if dec.get("probePurchase"):
                                    after_click_until = last_auto_act_ts + 2.2
                                    pending_auto_save_until = last_auto_act_ts + 5.5
                                else:
                                    after_click_until = last_auto_act_ts + 1.5
                                    pending_auto_save_until = last_auto_act_ts + 4.5
                                settled_since = None

                loop_cap = max(interval, 0.22) if (vid_dir and kind == "mac") else interval
                wait = loop_cap - (time.time() - t0)
                if wait > 0:
                    self._stop.wait(wait)
        except Exception as e:
            traceback.print_exc()
            self.state["error"] = str(e)
        finally:
            discarded = self._discard.is_set()
            if discarded:
                try:
                    tel_collector.stop_and_summarize({}, session_start_ts=start_ts, keep_pcap=False)
                except Exception:
                    pass
                stop_reason = "discarded"
                handoff = None
            else:
                end_elapsed = max(0.5, time.time() - start_ts)
                if not stop_reason:
                    stop_reason = "error" if self.state.get("error") else "manual_stop"
                patch = {
                    "endedAt": store.now_iso(),
                    "stopReason": stop_reason,
                    "stopDetail": finish_reason or "",
                }
                if auto_actions_log:
                    patch["autoActions"] = auto_actions_log
                if exp is not None:
                    patch["utgSummary"] = exp.utg_summary()
                if vid_dir and len(video_timeline) >= 2 and store.get_session(bid, sid):
                    self.state["message"] = "正在合成阶段同步视频…"
                    try:
                        vinfo = assemble_video_from_frames(
                            video_timeline, end_elapsed, os.path.join(sess_dir, "video.mp4")
                        )
                        if vinfo:
                            patch["videoFile"] = "video.mp4"
                            patch["videoDuration"] = vinfo.get("duration") or round(end_elapsed, 2)
                    except Exception as e:
                        if not self.state.get("error"):
                            self.state["error"] = "视频合成警告：%s" % e
                # 排空异步 OCR 队列后再分析章节与构造 handoff，避免刚停在付费墙时因 OCR 未落盘而失效
                flush_session(bid, sid, timeout=12.0)
                if store.get_session(bid, sid):
                    store.update_session(bid, sid, patch)
                    with store._lock:
                        cur_sess = store.get_session(bid, sid)
                        if cur_sess and cur_sess.get("frames"):
                            compute_stage_ranges(cur_sess)
                            chapters.analyze_session(cur_sess)
                            try:
                                tel_sum = tel_collector.stop_and_summarize(cur_sess, session_start_ts=start_ts)
                                if tel_sum and tel_sum.get("totalEvents"):
                                    cur_sess["telemetrySummary"] = {
                                        "zeroDecryption": True,
                                        "totalEvents": tel_sum["totalEvents"],
                                        "uniqueDomains": tel_sum["uniqueDomains"],
                                        "sdkCount": tel_sum["sdkCount"],
                                        "detectedSdks": tel_sum["detectedSdks"],
                                        "byCategory": tel_sum["byCategory"],
                                        "byChapter": tel_sum["byChapter"],
                                    }
                            except Exception:
                                pass
                            store.save_session(bid, cur_sess)
                        else:
                            try:
                                tel_collector.stop_and_summarize(cur_sess or {}, session_start_ts=start_ts)
                            except Exception:
                                pass
                    try:
                        handoff = post_paywall.build_handoff_payload(
                            bid, sid, stop_reason=stop_reason, stop_detail=finish_reason or ""
                        )
                    except Exception:
                        handoff = None
                else:
                    handoff = None
            with self._lock:
                if self._active_sid == sid:
                    self.state["stopReason"] = stop_reason
                    self.state["handoff"] = handoff
                    self.state["running"] = False
                    self.state["message"] = "已停止并丢弃本次未完成录制" if discarded else (finish_reason or "已停止")
                    self._active_sid = None
                    if self._thread is threading.current_thread():
                        self._thread = None
            shutil.rmtree(tmpdir, ignore_errors=True)

    def _write_live(self, img):
        """实时预览图（网页上的“手机画面”）。"""
        try:
            th = img.convert("RGB")
            th.thumbnail((420, 1000), Image.BILINEAR)
            path = os.path.join(store.DATA_DIR, "live.jpg")
            th.save(path + ".tmp.jpg", quality=70)
            os.replace(path + ".tmp.jpg", path)
        except Exception:
            pass


capturer = Capturer()


# ---------- 导入手机录屏视频 (.mov / .mp4)、批量截图与会话智能去重 ----------
_FRAME_NAME_RE = re.compile(r"frame_(\d+)_([\d.]+)\.jpg$")


def import_video_session(bid, video_src_path, ext=".mp4", name="", fps=2.0,
                         sensitivity=0.02, crop_bezel=True, auto_tag=True, ingest_source="video",
                         sub_state="", paired_session_id=""):
    """对导入的录屏抽帧去重，保存原视频 + 关键页面 + OCR 索引，返回完整 session。"""
    if not store.get_app(bid):
        raise RuntimeError("请先把该 App 加入资料库")
    if not os.path.isfile(HELPER_BIN):
        raise RuntimeError("缺少原生媒体工具 bin/media_helper")

    ext = ext.lower() if ext else ".mp4"
    if ext not in (".mp4", ".mov", ".m4v"):
        ext = ".mp4"
    video_rel = "video" + ext
    norm_sub = store.normalize_sub_state(sub_state, "")
    sess = store.create_session(bid, name or ("录屏拆解 %s" % time.strftime("%m-%d %H:%M")),
                                device="video", device_name="录屏导入", device_kind="video",
                                video_file=video_rel, source="video", mode="video-import",
                                sub_state=norm_sub, ingest_source=ingest_source,
                                paired_session_id=(paired_session_id or ""))
    sid = sess["id"]
    sess_dir = os.path.join(store.sessions_dir(bid), sid)
    video_dst = os.path.join(sess_dir, video_rel)
    tmpdir = tempfile.mkdtemp(prefix="appr_vid_")
    try:
        shutil.copyfile(video_src_path, video_dst)
        proc = subprocess.run(
            [HELPER_BIN, "frames", video_dst, tmpdir, str(float(fps))],
            capture_output=True, text=True, timeout=180,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "视频抽帧失败")
        meta = {}
        try:
            meta = json.loads((proc.stdout or "").strip() or "{}")
        except ValueError:
            pass

        files = sorted(f for f in os.listdir(tmpdir) if f.endswith(".jpg"))
        prev_small = None
        saved_small = None
        history = []
        unstable = 0
        prev_has_home = False
        sens = float(sensitivity)
        stable_thr = max(0.004, sens / 2.0)

        for fname in files:
            m = _FRAME_NAME_RE.match(fname)
            sec = float(m.group(2)) if m else 0.0
            fpath = os.path.join(tmpdir, fname)
            with Image.open(fpath) as raw_im:
                raw_im.load()
                img = raw_im.copy()
            clean = crop_device_bezel(img) if crop_bezel else img
            small = _small(clean, allow_crop=False)
            if is_blank(small):
                prev_small = small
                continue
            stable = True if prev_small is None else (change_ratio(small, prev_small, pixel_thr=22) <= stable_thr)
            unstable = 0 if stable else unstable + 1
            changed = True if saved_small is None else (change_ratio(small, saved_small, pixel_thr=22) > sens)
            prev_small = small

            if changed and (stable or unstable >= 4):
                if _is_visual_dup(small, history, sens, require_bottom_change=True, bot_thr=0.025):
                    continue
                frame, png_path, _ = _save_processed_frame(
                    bid, sid, clean, sec, manual=False, crop_bezel=False, trigger="video"
                )
                saved_small = small
                history.append((small, _bottom_strip(small)))
                if len(history) > 24:
                    history.pop(0)
                unstable = 0
                res = run_ocr_boxes(png_path)
                text = (res.get("text") or "").strip()
                boxes = compact_ocr_boxes(res.get("boxes"))
                patch = {}
                if text:
                    patch["ocrText"] = text
                if boxes:
                    patch["ocrBoxes"] = boxes
                if text and auto_tag:
                    inferred = infer_tags_from_text(text, idx=frame["idx"], prev_has_home=prev_has_home)
                    if inferred:
                        patch["tags"] = inferred
                        patch["manualTags"] = False
                        if "home" in inferred:
                            prev_has_home = True
                if patch:
                    store.update_frame(bid, sid, frame["idx"], patch)

        patch = {"endedAt": store.now_iso()}
        if meta.get("duration"):
            patch["videoDuration"] = meta["duration"]
        store.update_session(bid, sid, patch)
        with store._lock:
            cur = store.get_session(bid, sid)
            if cur:
                compute_stage_ranges(cur)
                chapters.analyze_session(cur)
                store.save_session(bid, cur)
        return store.get_session(bid, sid)
    except Exception:
        store.delete_session(bid, sid)
        raise
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def dedupe_session(bid, sid, synthesize_video=True):
    """整理已有会话：先将原始序列帧合成为同步视频，再去除动画/淡入重复帧并重算阶段区间与标签。"""
    sess = store.get_session(bid, sid)
    if not sess:
        raise RuntimeError("找不到该流程")
    orig_frames = list(sess.get("frames") or [])
    sess_dir = os.path.join(store.sessions_dir(bid), sess["id"])
    if not orig_frames:
        return {"before": 0, "after": 0, "removed": 0, "videoFile": sess.get("videoFile"), "session": sess}

    video_file = sess.get("videoFile")
    video_duration = sess.get("videoDuration")
    if synthesize_video and not video_file and len(orig_frames) >= 2:
        timeline = []
        for f in orig_frames:
            p = os.path.join(sess_dir, f["file"])
            if os.path.isfile(p):
                timeline.append({"path": p, "t": float(f.get("t") or 0.0)})
        if len(timeline) >= 2:
            end_t = max([float(f.get("t") or 0.0) for f in orig_frames] + [0.0]) + 1.0
            vinfo = assemble_video_from_frames(timeline, end_t, os.path.join(sess_dir, "video.mp4"))
            if vinfo:
                video_file = "video.mp4"
                video_duration = vinfo.get("duration") or round(end_t, 2)

    kept = []
    for f in orig_frames:
        img_path = os.path.join(sess_dir, f["file"])
        if not os.path.isfile(img_path):
            continue
        with Image.open(img_path) as raw_im:
            raw_im.load()
            img = raw_im.copy()
        sm = _small(img, allow_crop=False)
        bs = _bottom_strip(sm)
        ocr = f.get("ocrText") or ""
        boxes = f.get("ocrBoxes") or []
        if not ocr or not boxes:
            res = run_ocr_boxes(img_path)
            if not ocr:
                ocr = (res.get("text") or "").strip()
            if not boxes:
                boxes = compact_ocr_boxes(res.get("boxes"))
        f_copy = dict(f)
        if ocr and not f_copy.get("ocrText"):
            f_copy["ocrText"] = ocr
        if boxes and not f_copy.get("ocrBoxes"):
            f_copy["ocrBoxes"] = boxes

        if f_copy.get("manual"):
            kept.append({"frame": f_copy, "sm": sm, "bs": bs, "ocr": ocr})
            continue

        # 淡入/过渡帧替换：若与上一帧间隔 <= 0.8s 且下方相同或文字高度重合，保留较清晰的后一帧
        if kept and not kept[-1]["frame"].get("manual"):
            dt = float(f_copy.get("t") or 0.0) - float(kept[-1]["frame"].get("t") or 0.0)
            r_prev_bot = change_ratio(bs, kept[-1]["bs"], pixel_thr=22)
            tsim_prev = _ocr_similarity(ocr, kept[-1]["ocr"])
            if 0 <= dt <= 0.8 and (r_prev_bot <= 0.12 or tsim_prev >= 0.40):
                kept[-1] = {"frame": f_copy, "sm": sm, "bs": bs, "ocr": ocr}
                continue

        is_dup = False
        for k in kept[-20:]:
            r_full = change_ratio(sm, k["sm"], pixel_thr=22)
            r_bot = change_ratio(bs, k["bs"], pixel_thr=22)
            tsim = _ocr_similarity(ocr, k["ocr"])
            if r_full <= 0.05:
                is_dup = True
                break
            if r_bot <= 0.04 and (tsim >= 0.45 or r_bot <= 0.015):
                is_dup = True
                break
            if tsim >= 0.72 and r_full <= 0.45:
                is_dup = True
                break
        if not is_dup:
            kept.append({"frame": f_copy, "sm": sm, "bs": bs, "ocr": ocr})

    kept_idxs = {k["frame"]["idx"] for k in kept}
    new_frames = []
    prev_has_home = False
    for pos, k in enumerate(kept, 1):
        fr = k["frame"]
        if not fr.get("manualTags"):
            inferred = infer_tags_from_text(fr.get("ocrText") or "", idx=pos, prev_has_home=prev_has_home)
            fr["tags"] = inferred
            fr["manualTags"] = False
        if "home" in (fr.get("tags") or []):
            prev_has_home = True
        new_frames.append(fr)

    # 删除已判重帧对应的物理图片文件
    for f in orig_frames:
        if f["idx"] not in kept_idxs:
            for key in ("file", "thumb"):
                rel = f.get(key)
                if rel:
                    p = os.path.join(sess_dir, rel)
                    if os.path.isfile(p):
                        try:
                            os.remove(p)
                        except OSError:
                            pass

    with store._lock:
        cur = store.get_session(bid, sid) or dict(sess)
        if video_file:
            cur["videoFile"] = video_file
        if video_duration:
            cur["videoDuration"] = video_duration
        cur["frames"] = new_frames
        compute_stage_ranges(cur)
        chapters.analyze_session(cur)
        store.save_session(bid, cur)

    return {
        "before": len(orig_frames),
        "after": len(new_frames),
        "removed": max(0, len(orig_frames) - len(new_frames)),
        "videoFile": video_file,
        "session": store.get_session(bid, sid),
    }


def import_image_file(bid, sid, img_path, timestamp_sec=0.0, crop_bezel=True, auto_tag=True):
    """把单张图片导入指定流程并做裁边与 OCR。"""
    with Image.open(img_path) as raw_im:
        raw_im.load()
        img = raw_im.convert("RGB")
    cur_sess = store.get_session(bid, sid) or {}
    prev_has_home = any("home" in (f.get("tags") or []) for f in (cur_sess.get("frames") or []))
    frame, png_path, _ = _save_processed_frame(bid, sid, img, timestamp_sec, manual=True, crop_bezel=crop_bezel, trigger="manual")
    res = run_ocr_boxes(png_path)
    text = (res.get("text") or "").strip()
    boxes = compact_ocr_boxes(res.get("boxes"))
    patch = {}
    if text:
        patch["ocrText"] = text
    if boxes:
        patch["ocrBoxes"] = boxes
    if text and auto_tag:
        inferred = infer_tags_from_text(text, idx=frame["idx"], prev_has_home=prev_has_home)
        if inferred:
            patch["tags"] = inferred
            patch["manualTags"] = False
    if patch:
        frame = store.update_frame(bid, sid, frame["idx"], patch) or frame
    store.update_session(bid, sid, {"endedAt": store.now_iso()})
    return frame


def reocr_app(bid, auto_tag=True, force_boxes=False):
    """对某 App 下历史截图补跑本地文字识别、ocrBoxes 坐标框与规则打标。"""
    updated = 0
    for s in store.list_sessions(bid):
        prev_has_home = False
        for pos, f in enumerate(s.get("frames", []), 1):
            png_path = os.path.join(store.sessions_dir(bid), s["id"], f["file"])
            if not os.path.isfile(png_path):
                continue
            need_text = not (f.get("ocrText") or "").strip()
            need_boxes = force_boxes or not f.get("ocrBoxes")
            text = f.get("ocrText") or ""
            patch = {}
            if need_text or need_boxes:
                res = run_ocr_boxes(png_path)
                if need_text and (res.get("text") or "").strip():
                    text = (res.get("text") or "").strip()
                    patch["ocrText"] = text
                if need_boxes:
                    boxes = compact_ocr_boxes(res.get("boxes"))
                    if boxes:
                        patch["ocrBoxes"] = boxes
            cur_tags = f.get("tags") or []
            if auto_tag and text and not f.get("manualTags"):
                inferred = infer_tags_from_text(text, idx=pos, prev_has_home=prev_has_home)
                if inferred and inferred != cur_tags:
                    patch["tags"] = inferred
                    patch["manualTags"] = False
                    cur_tags = inferred
            if "home" in cur_tags:
                prev_has_home = True
            if patch:
                store.update_frame(bid, s["id"], f["idx"], patch)
                updated += 1
        refresh_session_chapters(bid, s["id"])
    return updated
