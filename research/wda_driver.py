# -*- coding: utf-8 -*-
"""真机 iPhone 全自动采集驱动：对接开源 WebDriverAgent (WDA) + pymobiledevice3 / iproxy 端口转发。

全部基于 Python 标准库实现（兼容 Python 3.9，零强制第三方依赖）：
- GET  /status                           健康检查与会话复用
- GET  /screenshot                       真机原比例高速截屏（Base64 PNG）
- GET  /source?format=xml                原生 XCUIElement 控件树 -> 归一化为 AutoExplorer 格式
- POST /session/<id>/actions             W3C Touch 指针点击（降级兼容 /wda/tap/0）
- POST /session/<id>/alert/dismiss       关闭系统弹窗 / 支付确认页
- POST /session/<id>/wda/apps/launch     在真机上启动目标竞品 App
"""
import base64
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

DEFAULT_WDA_HOST = os.environ.get("APPR_WDA_HOST") or "127.0.0.1"
DEFAULT_WDA_PORT = int(os.environ.get("APPR_WDA_PORT") or 8100)


def build_wda_url(host=None, port=None):
    h = (host or DEFAULT_WDA_HOST).strip()
    p = int(port or DEFAULT_WDA_PORT)
    return urllib.parse.urlunparse(("http", "%s:%d" % (h, p), "", "", "", ""))


DEFAULT_WDA_URL = (os.environ.get("APPR_WDA_URL") or build_wda_url()).rstrip("/")

_lock = threading.Lock()
_cached_session_id = None
_configured_session_id = None
_cached_win_size = None  # (width, height) in iOS logical points
_cached_screen_scale = None
_forward_proc = None
_mjpeg_forward_proc = None
DEFAULT_MJPEG_PORT = int(os.environ.get("APPR_WDA_MJPEG_PORT") or 9100)


def _base_url(url=None):
    return (url or DEFAULT_WDA_URL).rstrip("/")


def reset_session():
    """清空缓存的 WDA 会话与尺寸状态，下次调用将自动重建并重新应用快速设置。"""
    global _cached_session_id, _configured_session_id, _cached_win_size
    with _lock:
        _cached_session_id = None
        _configured_session_id = None
        _cached_win_size = None


def _is_stale_session_error(exc):
    """判断异常是否源于 WDA 会话失效/过期（HTTP 404 或 session 不存在）。"""
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
        return True
    msg = str(exc or "").lower()
    return any(k in msg for k in (
        "invalid session", "session does not exist", "no such session",
        "session is either terminated", "unknown session", "404",
    ))


def _call_with_session(fn, base_url=None):
    """带单次会话自愈重试的 WDA 操作包装器：遇到 session 过期时自动重建会话并重试一次。"""
    sid = ensure_session(base_url=base_url)
    try:
        return fn(sid)
    except Exception as exc:
        if not _is_stale_session_error(exc):
            raise
        reset_session()
        sid2 = ensure_session(base_url=base_url, force_new=True)
        return fn(sid2)


def _http_json(method, path, payload=None, base_url=None, timeout=5.0):
    url = _base_url(base_url) + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def _find_tool(name):
    found = shutil.which(name)
    if found:
        return found
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv_bin = os.path.join(repo_root, ".venv", "bin", name)
    if os.path.isfile(venv_bin) and os.access(venv_bin, os.X_OK):
        return venv_bin
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")):
        cand = os.path.join(prefix, name)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return ""


def wda_status(base_url=None, timeout=1.5):
    """检测本机 WDA HTTP 接口是否在线，以及 pymobiledevice3/tidevice3/iproxy 可用状态。"""
    url = _base_url(base_url)
    pymd3 = _find_tool("pymobiledevice3")
    tidevice3 = _find_tool("tidevice3")
    iproxy = _find_tool("iproxy")
    out = {
        "connected": False,
        "url": url,
        "sessionId": None,
        "os": None,
        "pymobiledevice3": bool(pymd3),
        "tidevice3": bool(tidevice3),
        "iproxy": bool(iproxy),
        "forwardRunning": bool(_forward_proc is not None and _forward_proc.poll() is None),
        "error": None,
    }
    try:
        data = _http_json("GET", "/status", base_url=url, timeout=timeout)
        val = data.get("value") if isinstance(data.get("value"), dict) else {}
        out["connected"] = True
        out["sessionId"] = data.get("sessionId") or val.get("sessionId")
        out["os"] = val.get("os") or val.get("ios")
    except Exception as e:
        out["error"] = str(e)
    return out


def start_wda_forward(udid=None, local_port=None, remote_port=8100):
    """优先使用 pymobiledevice3（其次 iproxy）建立 USB 8100 端口转发。"""
    global _forward_proc
    lport = int(local_port or DEFAULT_WDA_PORT)
    rport = int(remote_port or 8100)
    url = build_wda_url("127.0.0.1", lport)

    st = wda_status(base_url=url, timeout=1.0)
    if st["connected"]:
        return {**st, "ok": True, "message": "WDA 已在线，无需重复转发"}

    pymd3 = _find_tool("pymobiledevice3")
    iproxy = _find_tool("iproxy")

    cmd = None
    tool_used = ""
    fallback_cmd = None
    if pymd3:
        cmd = [pymd3, "usbmux", "forward", str(lport), str(rport)]
        if udid:
            fallback_cmd = list(cmd)
            cmd.extend(["--serial", str(udid)])
        tool_used = "pymobiledevice3"
    elif iproxy:
        cmd = [iproxy, str(lport), str(rport)]
        if udid:
            fallback_cmd = list(cmd)
            cmd.extend(["-u", str(udid)])
        tool_used = "iproxy"
    else:
        return {
            **st,
            "ok": False,
            "message": "未检测到 pymobiledevice3 或 iproxy。请先运行：pip install pymobiledevice3（或 brew install libimobiledevice）",
        }

    with _lock:
        if _forward_proc is not None and _forward_proc.poll() is None:
            try:
                _forward_proc.terminate()
            except Exception:
                pass
        _forward_proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    time.sleep(0.65)
    with _lock:
        if _forward_proc is not None and _forward_proc.poll() is not None and fallback_cmd:
            _forward_proc = subprocess.Popen(
                fallback_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    _start_mjpeg_forward_unlocked(pymd3=pymd3, iproxy=iproxy, udid=udid, port=DEFAULT_MJPEG_PORT)
    time.sleep(0.75)
    st2 = wda_status(base_url=url, timeout=1.5)
    st2["tool"] = tool_used
    st2["ok"] = st2["connected"]
    st2["mjpegPort"] = DEFAULT_MJPEG_PORT
    st2["mjpegForwardRunning"] = bool(_mjpeg_forward_proc is not None and _mjpeg_forward_proc.poll() is None)
    if st2["connected"]:
        st2["message"] = "已通过 %s 转发 8100/9100 端口，WDA 真机全自动巡航与 MJPEG 推流已就绪" % tool_used
    else:
        st2["message"] = "已启动 %s 端口转发（%d -> %d），但尚未检测到手机上的 WDA 服务：请确认已在 Xcode 启动 WebDriverAgentRunner" % (tool_used, lport, rport)
    return st2


def _start_mjpeg_forward_unlocked(pymd3="", iproxy="", udid=None, port=9100):
    global _mjpeg_forward_proc
    mport = int(port or DEFAULT_MJPEG_PORT)
    mcmd = None
    if pymd3:
        mcmd = [pymd3, "usbmux", "forward", str(mport), str(mport)]
        if udid:
            mcmd.extend(["--serial", str(udid)])
    elif iproxy:
        mcmd = [iproxy, str(mport), str(mport)]
        if udid:
            mcmd.extend(["-u", str(udid)])
    if not mcmd:
        return
    with _lock:
        if _mjpeg_forward_proc is not None and _mjpeg_forward_proc.poll() is None:
            return
        try:
            _mjpeg_forward_proc = subprocess.Popen(
                mcmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            _mjpeg_forward_proc = None


def stop_wda_forward():
    global _forward_proc, _mjpeg_forward_proc
    with _lock:
        for p in (_forward_proc, _mjpeg_forward_proc):
            if p is not None and p.poll() is None:
                try:
                    p.terminate()
                except Exception:
                    pass
        _forward_proc = None
        _mjpeg_forward_proc = None


FAST_WDA_SETTINGS = {
    "waitForIdleTimeout": 0,
    "animationCoolOffTimeout": 0,
    "waitForQuiescence": False,
    "shouldUseTestManagerForVisibilityDetection": False,
    "accessibilityDeadline": 4.0,
    "useJSONSource": True,
    "snapshotMaxDepth": 35,
    "snapshotMaxChildren": 120,
    "pageSourceExcludedAttributes": "accessible,nativeAccessibilityElement,focused,placeholderValue,minValue,maxValue",
    "reduceMotion": True,
    "screenshotQuality": 2,
    "mjpegServerPort": DEFAULT_MJPEG_PORT,
    "mjpegServerFramerate": 15,
    "mjpegServerScreenshotQuality": 55,
    "mjpegScalingFactor": 75,
    "mjpegFixOrientation": True,
}


def _apply_fast_wda_settings(sid, base_url=None):
    """应用 WDA v13 性能与稳定性调优参数：有界等待、JSON 控件树、限深快照、JPEG 压缩与 MJPEG 推流。"""
    global _configured_session_id
    if not sid:
        return
    with _lock:
        if _configured_session_id == sid:
            return
    try:
        _http_json(
            "POST",
            "/session/%s/appium/settings" % sid,
            payload={"settings": dict(FAST_WDA_SETTINGS)},
            base_url=base_url,
            timeout=3.0,
        )
        with _lock:
            _configured_session_id = sid
    except Exception:
        try:
            _http_json(
                "POST",
                "/session/%s/appium/settings" % sid,
                payload={
                    "settings": {
                        "waitForIdleTimeout": 0,
                        "animationCoolOffTimeout": 0,
                        "waitForQuiescence": False,
                        "shouldUseTestManagerForVisibilityDetection": False,
                    }
                },
                base_url=base_url,
                timeout=3.0,
            )
            with _lock:
                _configured_session_id = sid
        except Exception:
            pass


def ensure_session(base_url=None, force_new=False):
    """获取或创建 WDA 会话 ID，并自动关闭 XCUITest 动画空闲阻塞。"""
    global _cached_session_id, _cached_win_size
    url = _base_url(base_url)
    with _lock:
        if _cached_session_id and not force_new:
            sid_cached = _cached_session_id
        else:
            sid_cached = None
    if sid_cached:
        _apply_fast_wda_settings(sid_cached, base_url=url)
        return sid_cached

    if not force_new:
        try:
            st = _http_json("GET", "/status", base_url=url, timeout=2.5)
            sid = st.get("sessionId") or (st.get("value") or {}).get("sessionId")
            if sid:
                with _lock:
                    _cached_session_id = sid
                _apply_fast_wda_settings(sid, base_url=url)
                return sid
        except Exception:
            pass

    caps = {
        "capabilities": {
            "alwaysMatch": {
                "shouldWaitForQuiescence": False,
                "waitForQuiescence": False,
                "waitForIdleTimeout": 0,
                "animationCoolOffTimeout": 0,
            },
            "firstMatch": [{}],
        }
    }
    try:
        res = _http_json("POST", "/session", payload=caps, base_url=url, timeout=8.0)
    except Exception:
        res = _http_json("POST", "/session", payload={"capabilities": {}}, base_url=url, timeout=8.0)
    sid = res.get("sessionId") or (res.get("value") or {}).get("sessionId")
    if not sid:
        raise RuntimeError("无法创建 WDA 会话，请检查手机端 WebDriverAgentRunner 状态")
    with _lock:
        _cached_session_id = sid
        _cached_win_size = None
    _apply_fast_wda_settings(sid, base_url=url)
    return sid


def _screen_scale(sid, base_url=None, img_size=None):
    global _cached_screen_scale
    with _lock:
        if _cached_screen_scale:
            return _cached_screen_scale
    try:
        res = _http_json("GET", "/session/%s/wda/screen" % sid, base_url=base_url, timeout=2.5)
        sc = float((res.get("value") or {}).get("scale") or 0)
        if sc in (1.0, 2.0, 3.0):
            with _lock:
                _cached_screen_scale = sc
            return sc
    except Exception:
        pass
    if img_size and len(img_size) == 2:
        iw, ih = int(img_size[0] or 0), int(img_size[1] or 0)
        if iw > 0 and ih > 0:
            if iw % 3 != 0 and iw % 2 == 0:
                return 2.0
            if ih >= 2200:
                return 3.0
    return 3.0


def window_size(base_url=None, refresh=False, img_size=None):
    """获取真机当前逻辑点尺寸，针对折叠屏/双屏（如 iPhone Duo 2006×2852）做比例一致性校验。"""
    global _cached_win_size
    with _lock:
        cached = _cached_win_size
    if cached and not refresh:
        if not img_size or not img_size[0] or not img_size[1]:
            return cached
        if abs((cached[0] / float(cached[1])) - (img_size[0] / float(img_size[1]))) <= 0.08:
            return cached

    def _fetch(sid):
        try:
            res = _http_json("GET", "/session/%s/window/size" % sid, base_url=base_url, timeout=3.0)
            val = res.get("value") or {}
            w = int(val.get("width") or 0)
            h = int(val.get("height") or 0)
            if w > 0 and h > 0:
                if not img_size or not img_size[0] or not img_size[1] or abs((w / float(h)) - (img_size[0] / float(img_size[1]))) <= 0.08:
                    with _lock:
                        _cached_win_size = (w, h)
                    return (w, h)
        except Exception as exc:
            if _is_stale_session_error(exc):
                raise
        if img_size and img_size[0] and img_size[1]:
            sc = _screen_scale(sid, base_url=base_url, img_size=img_size)
            cw = max(200, int(round(float(img_size[0]) / sc)))
            ch = max(300, int(round(float(img_size[1]) / sc)))
            with _lock:
                _cached_win_size = (cw, ch)
            return (cw, ch)
        return cached or (393, 852)

    try:
        return _call_with_session(_fetch, base_url=base_url)
    except Exception:
        if img_size and img_size[0] and img_size[1]:
            sc = _screen_scale(None, base_url=base_url, img_size=img_size)
            cw = max(200, int(round(float(img_size[0]) / sc)))
            ch = max(300, int(round(float(img_size[1]) / sc)))
            with _lock:
                _cached_win_size = (cw, ch)
            return (cw, ch)
        return cached or (393, 852)


def wda_mjpeg_frame(dest, port=None, timeout=1.6):
    """从 WDA MJPEG 推流端口（默认 9100）抓取一帧最新 JPEG，显著快于 HTTP /screenshot 轮询。"""
    mport = int(port or DEFAULT_MJPEG_PORT)
    url = build_wda_url("127.0.0.1", mport)
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        buf = bytearray()
        soi = b"\xff\xd8"
        eoi = b"\xff\xd9"
        deadline = time.time() + float(timeout)
        while time.time() < deadline:
            chunk = resp.read(16384)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > 4 * 1024 * 1024:
                raise RuntimeError("MJPEG 单帧超出上限")
            s_idx = buf.find(soi)
            if s_idx != -1:
                e_idx = buf.find(eoi, s_idx + 2)
                if e_idx != -1:
                    jpg = bytes(buf[s_idx:e_idx + 2])
                    tmp = dest + ".mjpeg.tmp"
                    with open(tmp, "wb") as f:
                        f.write(jpg)
                    os.replace(tmp, dest)
                    return dest
    raise RuntimeError("MJPEG 流未返回完整 JPEG 帧")


def wda_screenshot(dest, base_url=None, timeout=6.0, prefer_mjpeg=True):
    """优先从 WDA MJPEG 推流（9100）抓帧，失败时无缝降级回 HTTP /screenshot。"""
    if prefer_mjpeg:
        try:
            return wda_mjpeg_frame(dest, port=DEFAULT_MJPEG_PORT, timeout=min(1.4, timeout))
        except Exception:
            pass
    res = _http_json("GET", "/screenshot", base_url=base_url, timeout=timeout)
    b64 = res.get("value")
    if not b64 or not isinstance(b64, str):
        raise RuntimeError("WDA 截屏返回为空")
    raw = base64.b64decode(b64)
    tmp = dest + ".wda.tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, dest)
    return dest


def parse_wda_source_xml(xml_text, win_w=393, win_h=852):
    """把 WDA /source?format=xml 解析为 AutoExplorer 统一的归一化控件列表。"""
    global _cached_win_size
    if not xml_text or not isinstance(xml_text, str):
        return []
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except Exception:
        return []

    win_w = max(1.0, float(win_w or 393))
    win_h = max(1.0, float(win_h or 852))
    if root.tag == "XCUIElementTypeApplication":
        try:
            rw = float(root.attrib.get("width") or 0)
            rh = float(root.attrib.get("height") or 0)
            if rw >= 200 and rh >= 300:
                win_w, win_h = rw, rh
                with _lock:
                    _cached_win_size = (int(round(rw)), int(round(rh)))
        except ValueError:
            pass

    interactive_tags = {
        "XCUIElementTypeButton",
        "XCUIElementTypeStaticText",
        "XCUIElementTypeLink",
        "XCUIElementTypeCell",
        "XCUIElementTypeSwitch",
        "XCUIElementTypeImage",
        "XCUIElementTypeTextField",
        "XCUIElementTypeSegmentedControl",
        "XCUIElementTypeOther",
    }

    items = []
    for el in root.iter():
        tag = el.tag or ""
        if tag not in interactive_tags:
            continue
        if el.attrib.get("visible") == "false":
            continue
        if el.attrib.get("enabled") == "false":
            continue
        title = (el.attrib.get("label") or el.attrib.get("name") or el.attrib.get("value") or "").strip()
        if not title and tag != "XCUIElementTypeButton":
            continue
        try:
            x = float(el.attrib.get("x") or 0)
            y = float(el.attrib.get("y") or 0)
            w = float(el.attrib.get("width") or 0)
            h = float(el.attrib.get("height") or 0)
        except ValueError:
            continue
        if w <= 2 or h <= 2:
            continue
        cx = (x + w * 0.5) / win_w
        cy = (y + h * 0.5) / win_h
        if cx < 0.0 or cx > 1.0 or cy < 0.0 or cy > 1.0:
            continue
        role_short = tag.replace("XCUIElementType", "AX")
        lbl = title[:120]
        rx = round(cx, 4)
        ry = round(cy, 4)
        rw_n = round(w / win_w, 4)
        rh_n = round(h / win_h, 4)
        items.append({
            "role": role_short,
            "label": lbl,
            "title": lbl,
            "x": rx,
            "y": ry,
            "relX": rx,
            "relY": ry,
            "w": rw_n,
            "h": rh_n,
            "enabled": True,
        })
        if len(items) >= 180:
            break
    return items


_PURCHASE_ALERT_HINTS = (
    "app内购买", "app 内购买", "app內購買", "apple pay", "storekit",
    "confirm subscription", "double-click", "按两下侧边按钮", "双击侧边按钮",
    "面容 id", "face id", "touch id",
)


def wda_get_alert(base_url=None, timeout=1.5):
    """探测真机 SpringBoard 当前是否弹出系统权限框或系统内购框，并读取所有按钮名。"""
    def _do(sid):
        try:
            res = _http_json("GET", "/session/%s/alert/text" % sid, base_url=base_url, timeout=timeout)
            txt = (res.get("value") or "").strip() if isinstance(res.get("value"), str) else ""
            if not txt:
                return None
        except Exception as exc:
            if _is_stale_session_error(exc):
                raise
            return None

        btn_names = []
        try:
            bres = _http_json("GET", "/session/%s/wda/alert/buttons" % sid, base_url=base_url, timeout=timeout)
            raw_btns = bres.get("value")
            if isinstance(raw_btns, list):
                btn_names = [str(b).strip() for b in raw_btns if str(b).strip()]
        except Exception as exc:
            if _is_stale_session_error(exc):
                raise
            btn_names = []

        low = txt.lower()
        is_purchase = any(k in low for k in _PURCHASE_ALERT_HINTS)
        return {
            "bundleId": "com.apple.storekituiservice" if is_purchase else "com.apple.springboard",
            "text": txt,
            "buttons": [{"label": b, "wdaAlertButton": b} for b in btn_names],
        }

    try:
        return _call_with_session(_do, base_url=base_url)
    except Exception:
        return None


def parse_wda_source_json(node, win_w=393, win_h=852):
    """把 WDA /source?format=json 解析为 AutoExplorer 统一的归一化控件列表（卸载 iPhone 端 XML 序列化）。"""
    global _cached_win_size
    if isinstance(node, str):
        try:
            node = json.loads(node)
        except Exception:
            return []
    if not isinstance(node, dict):
        return []

    win_w = max(1.0, float(win_w or 393))
    win_h = max(1.0, float(win_h or 852))
    root_rect = node.get("rect") if isinstance(node.get("rect"), dict) else {}
    root_type = str(node.get("type") or "")
    if root_type == "XCUIElementTypeApplication":
        rw = float(root_rect.get("width") or 0)
        rh = float(root_rect.get("height") or 0)
        if rw >= 200 and rh >= 300:
            win_w, win_h = rw, rh
            with _lock:
                _cached_win_size = (int(round(rw)), int(round(rh)))

    interactive_tags = {
        "XCUIElementTypeButton",
        "XCUIElementTypeStaticText",
        "XCUIElementTypeLink",
        "XCUIElementTypeCell",
        "XCUIElementTypeSwitch",
        "XCUIElementTypeImage",
        "XCUIElementTypeTextField",
        "XCUIElementTypeSegmentedControl",
        "XCUIElementTypeOther",
    }
    items = []
    stack = [(node, 0)]
    while stack and len(items) < 180:
        el, depth = stack.pop()
        if not isinstance(el, dict):
            continue
        children = el.get("children")
        if isinstance(children, list) and depth < 40:
            for ch in reversed(children):
                stack.append((ch, depth + 1))
        tag = str(el.get("type") or "")
        if tag not in interactive_tags:
            continue
        if el.get("isVisible") in (False, "0", "false") or el.get("visible") is False:
            continue
        if el.get("isEnabled") in (False, "0", "false") or el.get("enabled") is False:
            continue
        title = str(el.get("label") or el.get("name") or el.get("value") or "").strip()
        if not title and tag != "XCUIElementTypeButton":
            continue
        rc = el.get("rect") if isinstance(el.get("rect"), dict) else {}
        try:
            x = float(rc.get("x") if rc.get("x") is not None else el.get("x") or 0)
            y = float(rc.get("y") if rc.get("y") is not None else el.get("y") or 0)
            w = float(rc.get("width") if rc.get("width") is not None else el.get("width") or 0)
            h = float(rc.get("height") if rc.get("height") is not None else el.get("height") or 0)
        except (TypeError, ValueError):
            continue
        if w <= 2 or h <= 2:
            continue
        cx = (x + w * 0.5) / win_w
        cy = (y + h * 0.5) / win_h
        if cx < 0.0 or cx > 1.0 or cy < 0.0 or cy > 1.0:
            continue
        role_short = tag.replace("XCUIElementType", "AX")
        lbl = title[:120]
        rx = round(cx, 4)
        ry = round(cy, 4)
        items.append({
            "role": role_short,
            "label": lbl,
            "title": lbl,
            "x": rx,
            "y": ry,
            "relX": rx,
            "relY": ry,
            "w": round(w / win_w, 4),
            "h": round(h / win_h, 4),
            "depth": depth,
            "enabled": True,
        })
    return items


def wda_active_app(base_url=None, timeout=1.5):
    """读取当前前台应用 Bundle ID（用于 Stoat 风格 restore_app 防跳出守护）。"""
    try:
        res = _http_json("GET", "/wda/activeAppInfo", base_url=base_url, timeout=timeout)
        val = res.get("value") if isinstance(res.get("value"), dict) else {}
        bid = str(val.get("bundleId") or "").strip()
        if bid:
            return {"bundleId": bid, "name": str(val.get("name") or "")}
    except Exception:
        pass
    def _do(sid):
        res = _http_json("GET", "/session/%s/wda/activeAppInfo" % sid, base_url=base_url, timeout=timeout)
        val = res.get("value") if isinstance(res.get("value"), dict) else {}
        bid = str(val.get("bundleId") or "").strip()
        if bid:
            return {"bundleId": bid, "name": str(val.get("name") or "")}
        return None

    try:
        return _call_with_session(_do, base_url=base_url)
    except Exception:
        return None


def wda_activate_app(bundle_id, base_url=None, timeout=4.0):
    """将目标 App 重新拉回前台（当误点外跳 Safari/App Store/设置时自愈）。"""
    def _do(sid):
        _http_json(
            "POST",
            "/session/%s/wda/apps/activate" % sid,
            payload={"bundleId": bundle_id},
            base_url=base_url,
            timeout=timeout,
        )
        return {"ok": True, "bundleId": bundle_id}

    return _call_with_session(_do, base_url=base_url)


def wda_ui_tree(base_url=None, timeout=4.0, img_size=None):
    """读取真机当前原生控件树与系统弹窗（优先 JSON 源，失败降级 XML），返回 AutoExplorer 标准字典。"""
    win_w, win_h = window_size(base_url=base_url, img_size=img_size)
    sys_dlg = wda_get_alert(base_url=base_url, timeout=1.2)
    elements = []
    try:
        res = _http_json("GET", "/source?format=json", base_url=base_url, timeout=timeout)
        val = res.get("value")
        elements = parse_wda_source_json(val, win_w=win_w, win_h=win_h)
    except Exception:
        elements = []
    if not elements:
        try:
            res = _http_json("GET", "/source?format=xml", base_url=base_url, timeout=timeout)
            xml_text = res.get("value") or ""
            elements = parse_wda_source_xml(xml_text, win_w=win_w, win_h=win_h)
        except Exception:
            elements = []
    return {
        "elements": elements,
        "systemDialog": sys_dlg,
    }


def _try_click_element_by_label(sid, target_label, base_url=None, timeout=2.5):
    """若存在匹配的原生可见控件（如 SwiftUI Button('开始吧')），优先通过 XCTest 原生 element/click 直接触发，不受任何屏幕缩放比例影响。"""
    lbl = (target_label or "").strip()
    if not lbl or len(lbl) > 22 or "'" in lbl or '"' in lbl:
        return False
    pred = "visible == 1 AND enabled == 1 AND (label == '%s' OR name == '%s')" % (lbl, lbl)
    try:
        res = _http_json(
            "POST",
            "/session/%s/elements" % sid,
            payload={"using": "predicate string", "value": pred},
            base_url=base_url,
            timeout=timeout,
        )
        els = res.get("value")
        if not isinstance(els, list) or not els:
            return False
        el_obj = els[-1] if isinstance(els[-1], dict) else els[0]
        eid = el_obj.get("ELEMENT") or el_obj.get("element-6066-11e4-a52e-4f735466cecf")
        if not eid:
            return False
        _http_json("POST", "/session/%s/element/%s/click" % (sid, eid), payload={}, base_url=base_url, timeout=timeout)
        return True
    except Exception:
        return False


def wda_tap(rel_x, rel_y, base_url=None, timeout=5.0, target_label=None, img_size=None):
    """在真机 iPhone 上点击目标控件：优先按原生控件名直点，其次按校准后的逻辑点坐标发送触摸点击（含会话过期自愈重试）。"""
    def _do(sid):
        if target_label and _try_click_element_by_label(sid, target_label, base_url=base_url, timeout=2.5):
            return {"ok": True, "method": "element_click", "label": target_label}
        win_w, win_h = window_size(base_url=base_url, img_size=img_size)
        px = max(1, min(int(win_w) - 1, int(round(float(rel_x) * win_w))))
        py = max(1, min(int(win_h) - 1, int(round(float(rel_y) * win_h))))
        w3c_payload = {
            "actions": [
                {
                    "type": "pointer",
                    "id": "finger1",
                    "parameters": {"pointerType": "touch"},
                    "actions": [
                        {"type": "pointerMove", "duration": 0, "x": px, "y": py},
                        {"type": "pointerDown", "button": 0},
                        {"type": "pause", "duration": 80},
                        {"type": "pointerUp", "button": 0},
                    ],
                }
            ]
        }
        try:
            _http_json("POST", "/session/%s/actions" % sid, payload=w3c_payload, base_url=base_url, timeout=timeout)
            return {"ok": True, "x": px, "y": py, "win": (win_w, win_h)}
        except Exception as exc:
            if _is_stale_session_error(exc):
                raise
            try:
                _http_json("POST", "/session/%s/wda/tap" % sid, payload={"x": px, "y": py}, base_url=base_url, timeout=timeout)
                return {"ok": True, "x": px, "y": py, "fallback": "wda_tap"}
            except Exception as exc2:
                if _is_stale_session_error(exc2):
                    raise
                _http_json("POST", "/session/%s/wda/tap/0" % sid, payload={"x": px, "y": py}, base_url=base_url, timeout=timeout)
                return {"ok": True, "x": px, "y": py, "fallback": True}

    return _call_with_session(_do, base_url=base_url)


def wda_swipe(from_x=0.5, from_y=0.74, to_x=0.5, to_y=0.28, base_url=None, timeout=5.0, img_size=None):
    """按归一化坐标在真机上执行平滑滑动（支持纵向滚屏与横向轮播翻页，含会话过期自愈重试）。"""
    def _do(sid):
        win_w, win_h = window_size(base_url=base_url, img_size=img_size)
        x0 = max(1, min(int(win_w) - 1, int(round(float(from_x) * win_w))))
        y0 = max(1, min(int(win_h) - 1, int(round(float(from_y) * win_h))))
        x1 = max(1, min(int(win_w) - 1, int(round(float(to_x) * win_w))))
        y1 = max(1, min(int(win_h) - 1, int(round(float(to_y) * win_h))))
        w3c_payload = {
            "actions": [
                {
                    "type": "pointer",
                    "id": "finger1",
                    "parameters": {"pointerType": "touch"},
                    "actions": [
                        {"type": "pointerMove", "duration": 0, "x": x0, "y": y0},
                        {"type": "pointerDown", "button": 0},
                        {"type": "pause", "duration": 80},
                        {"type": "pointerMove", "duration": 360, "x": x1, "y": y1},
                        {"type": "pointerUp", "button": 0},
                    ],
                }
            ]
        }
        _http_json("POST", "/session/%s/actions" % sid, payload=w3c_payload, base_url=base_url, timeout=timeout)
        return {"ok": True, "from": (x0, y0), "to": (x1, y1)}

    return _call_with_session(_do, base_url=base_url)


def wda_accept_alert(button_name=None, fallback_xy=None, base_url=None, timeout=4.0, img_size=None):
    """自动确认/允许 iOS SpringBoard 系统权限弹窗（如允许完全访问照片、允许通知、允许跟踪）；若为远程隐私面板则降级坐标点击。"""
    def _do(sid):
        payload = {"name": button_name} if button_name else {}
        try:
            _http_json("POST", "/session/%s/alert/accept" % sid, payload=payload, base_url=base_url, timeout=timeout)
            return {"ok": True, "method": "alert_accept", "button": button_name}
        except Exception as exc:
            if _is_stale_session_error(exc):
                raise
            if button_name:
                try:
                    _http_json("POST", "/session/%s/alert/accept" % sid, payload={}, base_url=base_url, timeout=timeout)
                    return {"ok": True, "method": "alert_accept_default"}
                except Exception as exc2:
                    if _is_stale_session_error(exc2):
                        raise
            if fallback_xy and fallback_xy[0] is not None and fallback_xy[1] is not None:
                return wda_tap(fallback_xy[0], fallback_xy[1], base_url=base_url, timeout=timeout, img_size=img_size)
            raise

    return _call_with_session(_do, base_url=base_url)


def wda_dismiss_alert(button_name=None, fallback_xy=None, base_url=None, timeout=4.0, img_size=None):
    """关闭 iOS 系统弹窗或 StoreKit 2 底部支付面板（绝不确认扣款）；若无标准 Alert 则点击顶部空白遮罩关闭面板。"""
    def _do(sid):
        payload = {"name": button_name} if button_name else {}
        try:
            _http_json("POST", "/session/%s/alert/dismiss" % sid, payload=payload, base_url=base_url, timeout=timeout)
            return {"ok": True, "method": "alert_dismiss", "button": button_name}
        except Exception as exc:
            if _is_stale_session_error(exc):
                raise
            if button_name:
                try:
                    _http_json("POST", "/session/%s/alert/dismiss" % sid, payload={}, base_url=base_url, timeout=timeout)
                    return {"ok": True, "method": "alert_dismiss_default"}
                except Exception as exc2:
                    if _is_stale_session_error(exc2):
                        raise
            if fallback_xy and fallback_xy[0] is not None and fallback_xy[1] is not None:
                return wda_tap(fallback_xy[0], fallback_xy[1], base_url=base_url, timeout=timeout, img_size=img_size)
            return wda_tap(0.50, 0.14, base_url=base_url, timeout=timeout, img_size=img_size)

    return _call_with_session(_do, base_url=base_url)


def wda_launch_app(bundle_id, base_url=None, timeout=10.0):
    """通过 WDA 创建绑定到目标 Bundle ID 且关闭动画空闲等待的专属会话（避免停留在 SpringBoard 默认会话）。"""
    global _cached_session_id, _cached_win_size, _configured_session_id
    url = _base_url(base_url)
    caps = {
        "capabilities": {
            "alwaysMatch": {
                "bundleId": bundle_id,
                "shouldWaitForQuiescence": False,
                "waitForQuiescence": False,
                "waitForIdleTimeout": 0,
                "animationCoolOffTimeout": 0,
            },
            "firstMatch": [{}],
        }
    }
    try:
        res = _http_json("POST", "/session", payload=caps, base_url=url, timeout=timeout)
        sid = res.get("sessionId") or (res.get("value") or {}).get("sessionId")
        if sid:
            with _lock:
                _cached_session_id = sid
                _cached_win_size = None
                _configured_session_id = None
            _apply_fast_wda_settings(sid, base_url=url)
            return {"ok": True, "bundleId": bundle_id, "sessionId": sid}
    except Exception:
        pass

    def _launch_existing(sid):
        global _cached_win_size
        _http_json(
            "POST",
            "/session/%s/wda/apps/launch" % sid,
            payload={"bundleId": bundle_id},
            base_url=url,
            timeout=timeout,
        )
        with _lock:
            _cached_win_size = None
        _apply_fast_wda_settings(sid, base_url=url)
        return {"ok": True, "bundleId": bundle_id, "sessionId": sid}

    return _call_with_session(_launch_existing, base_url=url)


def wda_hid_tap(rel_x, rel_y, udid=None, timeout=6.0):
    """CoreDevice HID 备选触控通道（Tier 1 Loop Breaker 脱困用，不依赖 WDA 无障碍树）。"""
    pymd3 = _find_tool("pymobiledevice3")
    if not pymd3:
        raise RuntimeError("未检测到 pymobiledevice3，无法使用 CoreDevice HID 备选触控")
    hx = max(0, min(65535, int(round(float(rel_x) * 65535.0))))
    hy = max(0, min(65535, int(round(float(rel_y) * 65535.0))))
    cmd = [pymd3, "developer", "core-device", "universal-hid-service", "session"]
    if udid:
        cmd.extend(["--udid", str(udid)])
    proc = subprocess.run(
        cmd,
        input=("tap %d %d\n" % (hx, hy)),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "CoreDevice HID tap 失败").strip()[:240])
    return {"ok": True, "method": "coredevice_hid", "hx": hx, "hy": hy}
