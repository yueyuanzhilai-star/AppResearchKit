"""Web2App 落地页直采引擎（Chrome DevTools Protocol + 移动视口，100% 本地免费，Python 3.9 兼容）。

核心能力：
1. 纯标准库实现 RFC 6455 WebSocket + CDP 客户端，免 Playwright / 免录屏权限 / 免模拟器；
2. 以 iPhone 390×844 移动视口拉起独立 Chrome 窗口或 Headless 快速抓拍任意 Web Onboarding / Paywall；
3. 自动截屏去重、无损提取 DOM 文案与跳转 URL，并嗅探 `apps.apple.com` 商店导流链与 Stripe/Checkout 支付线索；
4. 录制结果直接复用 Chapters 16 类章节与 22 套路引擎，支持挂接至已有 iOS App 或独立新建 Web2App 档案。
"""
import base64
import io
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request

from PIL import Image, ImageStat

from . import capture, post_paywall, store

IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"
)

_CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
)

_DOM_EXTRACT_JS = r"""(() => {
  try {
    const url = location.href || "";
    const title = document.title || "";
    const rawText = (document.body && document.body.innerText) ? document.body.innerText : "";
    const text = rawText.replace(/\n{3,}/g, "\n\n").trim().slice(0, 3200);
    const appStoreLinks = [];
    document.querySelectorAll('a[href*="apps.apple.com"], a[href*="itunes.apple.com"]').forEach((a) => {
      if (a.href && !appStoreLinks.includes(a.href) && appStoreLinks.length < 10) appStoreLinks.push(a.href);
    });
    const hints = [];
    const low = (rawText + " " + url).toLowerCase();
    const checks = [
      ["Stripe", /stripe\.com|stripe-js|card number|cvc|expir/i],
      ["Apple Pay", /apple\s*pay/i],
      ["PayPal", /paypal/i],
      ["Paddle", /paddle\.com|paddlejs/i],
      ["Checkout", /checkout|billing|credit\s*card|debit\s*card/i],
      ["App Store 导流", /apps\.apple\.com|download on the app store|get the app/i],
    ];
    const htmlLow = (document.documentElement ? document.documentElement.innerHTML.slice(0, 80000) : "").toLowerCase();
    for (const [label, rx] of checks) {
      if (rx.test(low) || rx.test(htmlLow)) hints.push(label);
    }
    return { readyState: document.readyState, url, title, text, appStoreLinks, paymentHints: hints };
  } catch (e) {
    return { readyState: "complete", url: location.href || "", title: "", text: "", appStoreLinks: [], paymentHints: [] };
  }
})()"""


def find_chrome_binary():
    """查找本机可用的 Chromium 系浏览器可执行文件。"""
    for p in _CHROME_CANDIDATES:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    for cmd in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def _normalize_url(raw_url):
    u = (raw_url or "").strip()
    if not u:
        raise RuntimeError("请填写 Web2App 落地页网址")
    if "://" not in u:
        u = "https://" + u
    parsed = urllib.parse.urlparse(u)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise RuntimeError("网址格式无效，请提供 http:// 或 https:// 地址")
    return parsed.geturl(), (parsed.hostname or "web")


def _alloc_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _CDPClient:
    """纯 Python 标准库极简 RFC 6455 WebSocket + Chrome DevTools Protocol 客户端。"""

    def __init__(self, ws_url, timeout=10.0):
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self._buf = bytearray()
        self._msg_id = 0
        try:
            self._handshake(host, port, path)
        except Exception:
            self.close()
            raise

    def _handshake(self, host, port, path):
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            "GET %s HTTP/1.1\r\n"
            "Host: %s:%d\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        ) % (path, host, port, key)
        self.sock.sendall(req.encode("ascii"))
        raw = bytearray()
        while b"\r\n\r\n" not in raw:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP WebSocket 握手失败：连接已关闭")
            raw.extend(chunk)
            if len(raw) > 65536:
                raise RuntimeError("CDP WebSocket 响应头过长")
        sep = raw.index(b"\r\n\r\n")
        head = raw[:sep].decode("latin1", errors="ignore")
        first_line = (head.splitlines()[0] if head.splitlines() else "").strip()
        if " 101 " not in first_line:
            raise RuntimeError("CDP WebSocket 握手失败：%s" % (first_line or "空响应头"))
        leftover = raw[sep + 4:]
        if leftover:
            self._buf.extend(leftover)

    def _recv_exact(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self._buf)))
            if not chunk:
                raise RuntimeError("CDP 连接已断开")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode, payload_bytes):
        data = payload_bytes or b""
        n = len(data)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        mask = os.urandom(4)
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + masked)

    def _recv_message(self):
        chunks = []
        msg_opcode = None
        while True:
            b1, b2 = self._recv_exact(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask_key = self._recv_exact(4) if masked else None
            payload = self._recv_exact(length) if length else b""
            if mask_key:
                payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

            if opcode == 0x8:  # Close
                raise RuntimeError("Chrome CDP 窗口已关闭")
            if opcode == 0x9:  # Ping -> Pong
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # Pong
                continue
            if opcode in (0x1, 0x2):
                msg_opcode = opcode
                chunks = [payload]
            elif opcode == 0x0:
                chunks.append(payload)

            if fin and msg_opcode is not None:
                full = b"".join(chunks)
                return full.decode("utf-8", errors="replace") if msg_opcode == 0x1 else full

    def call(self, method, params=None, timeout=15.0):
        self._msg_id += 1
        req_id = self._msg_id
        self.sock.settimeout(timeout)
        payload = json.dumps({"id": req_id, "method": method, "params": params or {}}).encode("utf-8")
        self._send_frame(0x1, payload)
        deadline = time.time() + timeout
        while True:
            rem = deadline - time.time()
            if rem <= 0:
                raise RuntimeError("CDP 调用超时: %s" % method)
            self.sock.settimeout(rem)
            raw = self._recv_message()
            if not isinstance(raw, str):
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(msg["error"].get("message") or str(msg["error"]))
                return msg.get("result") or {}

    def enable_mobile_emulation(self, width=390, height=844, dpr=2):
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Emulation.setDeviceMetricsOverride", {
            "width": int(width),
            "height": int(height),
            "deviceScaleFactor": int(dpr),
            "mobile": True,
        })
        self.call("Emulation.setUserAgentOverride", {
            "userAgent": IPHONE_UA,
            "platform": "iPhone",
        })

    def screenshot_png(self, timeout=15.0):
        res = self.call("Page.captureScreenshot", {"format": "png", "fromSurface": True}, timeout=timeout)
        b64 = res.get("data") or ""
        if not b64:
            raise RuntimeError("未获取到页面截图")
        return base64.b64decode(b64)

    def extract_dom(self, timeout=8.0):
        res = self.call(
            "Runtime.evaluate",
            {"expression": _DOM_EXTRACT_JS, "returnByValue": True},
            timeout=timeout,
        )
        val = ((res.get("result") or {}).get("value"))
        return val if isinstance(val, dict) else {}

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def _cleanup_chrome(proc, cdp, tmp_dir):
    if cdp is not None:
        cdp.close()
    if proc is not None:
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    if tmp_dir:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _launch_chrome_cdp(url, headless=False, width=390, height=844):
    chrome = find_chrome_binary()
    if not chrome:
        raise RuntimeError("未在本机找到 Google Chrome / Chromium，请安装 Chrome 后再使用 Web2App 直采")

    port = _alloc_free_port()
    tmp_dir = tempfile.mkdtemp(prefix="appr_chrome_")
    args = [
        chrome,
        "--remote-debugging-port=%d" % port,
        "--user-data-dir=%s" % tmp_dir,
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-sync",
        "--hide-scrollbars",
    ]
    if headless:
        args += ["--headless=new", "--disable-gpu", "--window-size=%d,%d" % (width, height), url]
    else:
        args += ["--window-size=%d,%d" % (width + 28, height + 72), "--app=%s" % url]

    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp = None
    try:
        ws_url = None
        deadline = time.time() + 10.0
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("Chrome 进程意外退出")
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=1.5) as r:
                    targets = json.loads(r.read().decode("utf-8"))
                page_target = next((t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")), None)
                if page_target:
                    ws_url = page_target["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("等待 Chrome CDP 就绪超时")
        cdp = _CDPClient(ws_url, timeout=12.0)
        cdp.enable_mobile_emulation(width=width, height=height, dpr=2)
        if not headless:
            try:
                cdp.call("Page.navigate", {"url": url}, timeout=12.0)
            except Exception:
                pass
        return proc, cdp, tmp_dir
    except Exception:
        _cleanup_chrome(proc, cdp, tmp_dir)
        raise


def _resolve_target_app(norm_url, host, bundle_id=""):
    bid = (bundle_id or "").strip()
    if bid:
        existing = store.get_app(bid)
        if existing:
            if not existing.get("webFunnelUrl"):
                store.update_app(bid, {"webFunnelUrl": norm_url})
            return store.get_app(bid)
        return store.save_app({
            "bundleId": bid,
            "name": "Web2App · %s" % host,
            "subtitle": norm_url,
            "category": "Web2App Funnel",
            "platform": "web",
            "inStore": False,
            "webFunnelUrl": norm_url,
            "notes": "",
        })

    bid = store.safe_id("web2app.%s" % host)
    existing = store.get_app(bid)
    if existing:
        if not existing.get("webFunnelUrl"):
            store.update_app(bid, {"webFunnelUrl": norm_url})
        return store.get_app(bid)
    return store.save_app({
        "bundleId": bid,
        "name": "Web2App · %s" % host,
        "subtitle": norm_url,
        "category": "Web2App Funnel",
        "platform": "web",
        "inStore": False,
        "webFunnelUrl": norm_url,
        "notes": "",
    })


def _merge_web_meta(meta, dom):
    out = dict(meta or {})
    urls = list(out.get("urls") or [])
    cur_u = (dom.get("url") or "").strip()
    if cur_u and cur_u not in urls and len(urls) < 40:
        urls.append(cur_u)
    links = list(out.get("appStoreLinks") or [])
    for lk in (dom.get("appStoreLinks") or []):
        if lk and lk not in links and len(links) < 15:
            links.append(lk)
    hints = list(out.get("paymentHints") or [])
    for h in (dom.get("paymentHints") or []):
        if h and h not in hints:
            hints.append(h)
    out["urls"] = urls
    out["appStoreLinks"] = links
    out["paymentHints"] = hints
    if dom.get("title"):
        out["lastTitle"] = dom["title"]
    return out


def _save_web_frame(bid, sid, img, elapsed_sec, dom, is_manual=False):
    frame, png_path, count = capture._save_processed_frame(
        bid, sid, img, elapsed_sec,
        manual=is_manual, crop_bezel=False,
        trigger=("manual" if is_manual else "web_auto"),
    )
    sess = store.get_session(bid, sid) or {}
    frames = sess.get("frames") or []
    prev_has_home = any("home" in (f.get("tags") or []) for f in frames[:-1])
    dom_text = (dom.get("text") or "").strip()
    ocr_res = capture.run_ocr_boxes(png_path)
    boxes = capture.compact_ocr_boxes(ocr_res.get("boxes"))
    final_text = dom_text or (ocr_res.get("text") or "").strip()
    inferred = capture.infer_tags_from_text(final_text, idx=count, prev_has_home=prev_has_home) if final_text else []
    patch = {
        "ocrText": final_text,
        "pageUrl": (dom.get("url") or "").strip(),
    }
    if boxes:
        patch["ocrBoxes"] = boxes
    if inferred:
        patch["tags"] = inferred
        patch["manualTags"] = False
    store.update_frame(bid, sid, frame["idx"], patch)
    new_meta = _merge_web_meta(sess.get("webMeta"), dom)
    store.update_session(bid, sid, {"webMeta": new_meta})
    capture.refresh_session_chapters(bid, sid)
    return frame, count


def _write_live_preview(img):
    try:
        os.makedirs(store.DATA_DIR, exist_ok=True)
        path = os.path.join(store.DATA_DIR, "live.jpg")
        tmp_path = path + ".tmp.jpg"
        pv = img.convert("RGB")
        pv.thumbnail((640, 1200))
        pv.save(tmp_path, quality=76)
        os.replace(tmp_path, path)
    except Exception:
        pass


def _url_path_key(url):
    try:
        p = urllib.parse.urlparse(url or "")
        return "%s%s" % (p.netloc.lower(), p.path or "/")
    except Exception:
        return url or ""


def probe_web2app(url, bundle_id="", session_name="", sub_state="free", wait_sec=1.5, width=390, height=844, paired_session_id=""):
    """无头 Chrome 快速抓拍指定 Web2App 落地页首屏并自动提取 DOM 文案与商业线索。"""
    norm_url, host = _normalize_url(url)
    app = _resolve_target_app(norm_url, host, bundle_id=bundle_id)
    bid = app["bundleId"]
    sname = (session_name or "").strip() or ("Web2App 首屏 · %s" % host)

    proc, cdp, tmp_dir = _launch_chrome_cdp(norm_url, headless=True, width=width, height=height)
    try:
        dom = {}
        deadline = time.time() + 10.0
        while time.time() < deadline:
            dom = cdp.extract_dom(timeout=6.0)
            if dom.get("readyState") == "complete" and (dom.get("text") or "").strip():
                break
            time.sleep(0.3)
        if wait_sec and wait_sec > 0:
            time.sleep(min(4.0, float(wait_sec)))
        dom = cdp.extract_dom(timeout=6.0)
        png_bytes = cdp.screenshot_png(timeout=15.0)
    finally:
        _cleanup_chrome(proc, cdp, tmp_dir)

    with Image.open(io.BytesIO(png_bytes)) as raw_im:
        img = raw_im.convert("RGB")
    _write_live_preview(img)

    sess = store.create_session(
        bid, sname,
        device="chrome-mobile",
        device_name="Chrome Mobile (%d×%d)" % (width, height),
        device_kind="web2app",
        source="web2app",
        sub_state=store.normalize_sub_state(sub_state, "free"),
        web_url=norm_url,
        paired_session_id=(paired_session_id or ""),
    )
    _save_web_frame(bid, sess["id"], img, 0.0, dom, is_manual=True)
    store.update_session(bid, sess["id"], {"endedAt": store.now_iso()})
    final_sess = store.get_session(bid, sess["id"])
    return {
        "app": store.get_app(bid),
        "session": final_sess,
        "webMeta": (final_sess or {}).get("webMeta") or {},
    }


class Web2AppCapturer:
    """管理 Chrome 移动视口交互式 Web2App 落地页录制的后台线程单例。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._discard_event = threading.Event()
        self._manual_flag = threading.Event()
        self._thread = None
        self._active_sid = None
        self._proc = None
        self._cdp = None
        self._tmp_dir = None
        self.state = self._idle_state()

    def _idle_state(self):
        return {
            "running": False,
            "bundleId": None,
            "sessionId": None,
            "url": "",
            "currentUrl": "",
            "frames": 0,
            "shots": 0,
            "handoff": None,
            "message": "空闲",
            "error": None,
            "startedAt": None,
        }

    def start(self, url, bundle_id="", session_name="", sub_state="free", sens=0.025, width=390, height=844, paired_session_id=""):
        norm_url, host = _normalize_url(url)
        with self._lock:
            if self.state.get("running") or (self._thread and self._thread.is_alive()):
                raise RuntimeError("Web2App 录制正在进行中，请先停止当前录制")
            app = _resolve_target_app(norm_url, host, bundle_id=bundle_id)
            bid = app["bundleId"]
            sname = (session_name or "").strip() or ("Web2App 漏斗 · %s" % host)

            proc, cdp, tmp_dir = _launch_chrome_cdp(norm_url, headless=False, width=width, height=height)
            try:
                sess = store.create_session(
                    bid, sname,
                    device="chrome-mobile",
                    device_name="Chrome Mobile (%d×%d)" % (width, height),
                    device_kind="web2app",
                    source="web2app",
                    sub_state=store.normalize_sub_state(sub_state, "free"),
                    web_url=norm_url,
                    paired_session_id=(paired_session_id or ""),
                )
            except Exception:
                _cleanup_chrome(proc, cdp, tmp_dir)
                raise
            self._proc = proc
            self._cdp = cdp
            self._tmp_dir = tmp_dir
            self._active_sid = sess["id"]
            self._stop_event.clear()
            self._discard_event.clear()
            self._manual_flag.clear()
            self.state = {
                "running": True,
                "bundleId": bid,
                "sessionId": sess["id"],
                "url": norm_url,
                "currentUrl": norm_url,
                "frames": 0,
                "shots": 0,
                "handoff": None,
                "message": "已在移动视口打开落地页，请在弹出的 Chrome 窗口中逐步点击问卷与付费墙…",
                "error": None,
                "startedAt": time.time(),
            }
            th = threading.Thread(
                target=self._loop,
                args=(bid, sess["id"], float(sens or 0.025)),
                daemon=True,
            )
            self._thread = th
            th.start()
            return sess

    def snap(self):
        with self._lock:
            if not self.state.get("running"):
                raise RuntimeError("当前没有正在进行的 Web2App 录制")
            self._manual_flag.set()

    def stop(self, discard=False):
        if discard:
            self._discard_event.set()
        self._stop_event.set()
        with self._lock:
            th = self._thread
            cdp = self._cdp
        if cdp is not None:
            cdp.close()
        if th and th.is_alive() and threading.current_thread() != th:
            th.join(timeout=6.0)
        with self._lock:
            _cleanup_chrome(self._proc, self._cdp, self._tmp_dir)
            self._proc = None
            self._cdp = None
            self._tmp_dir = None
            if not (th and th.is_alive()):
                self._thread = None
            self._active_sid = None
            self.state["running"] = False
            sid = self.state.get("sessionId")
            bid = self.state.get("bundleId")
            if discard:
                deleted = bool(sid and bid and store.delete_session(bid, sid))
                self._discard_event.clear()
                self.state = self._idle_state()
                self.state["message"] = "已停止并丢弃本次未完成录制" if deleted else "已停止"
                res = dict(self.state)
                res["discarded"] = deleted
                res["deletedSessionId"] = sid if deleted else None
                return res
            if sid and bid and store.get_session(bid, sid):
                store.update_session(bid, sid, {"endedAt": store.now_iso()})
                try:
                    self.state["handoff"] = post_paywall.build_handoff_payload(bid, sid, stop_reason="manual_stop")
                except Exception:
                    pass
            if not self.state.get("message") or "Chrome" not in self.state["message"]:
                self.state["message"] = "已停止录制，共保存 %d 个页面" % (self.state.get("frames") or 0)
            return dict(self.state)

    def _loop(self, bid, sid, sens):
        last_small = None
        last_url_key = ""
        last_dom_text = ""
        t0 = time.time()
        try:
            # 略等首屏加载
            time.sleep(0.8)
            while not self._stop_event.is_set():
                with self._lock:
                    proc = self._proc
                    cdp = self._cdp
                if proc and proc.poll() is not None:
                    self.state["message"] = "检测到 Chrome 窗口已关闭，已完成保存（%d 页）" % (self.state.get("frames") or 0)
                    break
                if cdp is None:
                    break

                is_manual = self._manual_flag.is_set()
                if is_manual:
                    self._manual_flag.clear()

                try:
                    png_bytes = cdp.screenshot_png(timeout=10.0)
                    dom = cdp.extract_dom(timeout=5.0)
                except Exception as e:
                    if self._stop_event.is_set():
                        break
                    self.state["error"] = "Chrome 采集读取中断：%s" % e
                    break

                self.state["shots"] = (self.state.get("shots") or 0) + 1
                if dom.get("url"):
                    self.state["currentUrl"] = dom["url"]

                with Image.open(io.BytesIO(png_bytes)) as raw_im:
                    img = raw_im.convert("RGB")
                _write_live_preview(img)

                small = capture._small(img, allow_crop=False)
                is_blank = ImageStat.Stat(small).stddev[0] < 3.0
                if is_blank and not is_manual:
                    time.sleep(0.45)
                    continue

                cur_url_key = _url_path_key(dom.get("url") or "")
                dom_text = (dom.get("text") or "").strip()
                should_save = is_manual or last_small is None
                if not should_save:
                    diff = capture.change_ratio(small, last_small, pixel_thr=20)
                    url_changed = bool(cur_url_key and last_url_key and cur_url_key != last_url_key)
                    text_sim = capture._ocr_similarity(dom_text, last_dom_text) if (dom_text and last_dom_text) else 1.0
                    if diff > max(0.015, sens) or url_changed or text_sim < 0.85:
                        should_save = True

                if should_save:
                    elapsed = round(time.time() - t0, 1)
                    _, cnt = _save_web_frame(bid, sid, img, elapsed, dom, is_manual=is_manual)
                    last_small = small
                    last_url_key = cur_url_key
                    last_dom_text = dom_text
                    self.state["frames"] = cnt
                    self.state["message"] = "已自动捕获 %d 个 Web 页面（点击窗内按钮会自动记录）" % cnt

                self._stop_event.wait(0.65)
        finally:
            with self._lock:
                _cleanup_chrome(self._proc, self._cdp, self._tmp_dir)
                self._proc = None
                self._cdp = None
                self._tmp_dir = None
                if self._active_sid == sid:
                    self.state["running"] = False
                    if sid and bid and store.get_session(bid, sid):
                        store.update_session(bid, sid, {"endedAt": store.now_iso()})
                        try:
                            self.state["handoff"] = post_paywall.build_handoff_payload(bid, sid, stop_reason="manual_stop")
                        except Exception:
                            pass
                    self._active_sid = None
                if self._thread is threading.current_thread():
                    self._thread = None


web_capturer = Web2AppCapturer()
