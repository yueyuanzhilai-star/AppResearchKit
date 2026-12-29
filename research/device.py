"""三端设备控制统一封装：
1. iPhone 真机（xcrun devicectl）：支持 Wi-Fi / USB 采集商店全部第三方 App；
2. 本机 Mac（Mac App Store + CGWindow + screencapture）：支持原生 Mac 应用与 iOS 兼容应用窗口采集；
3. Xcode 主流机型模拟器（xcrun simctl）：支持主流 iPhone/iPad 机型一键开机、自研包及 Web2App 落地页采集。
"""
import json
import os
import plistlib
import re
import subprocess
import tempfile
import threading
import time

from . import store

DEVICECTL = ["xcrun", "devicectl"]
SIMCTL = ["xcrun", "simctl"]
HELPER_BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "media_helper")

PREFERRED_SIM_MODELS = [
    "iPhone 18 Pro Max", "iPhone 18 Pro", "iPhone 17", "iPhone Air",
    "iPhone 17e", "iPhone 16 Pro Max", "iPhone 16 Pro", "iPhone 16",
    "iPad Pro 13-inch", "iPad Pro 11-inch", "iPad Air 13-inch", "iPad mini",
]


class DeviceError(RuntimeError):
    pass


def _xcrun_env():
    env = os.environ.copy()
    cur_dev = env.get("DEVELOPER_DIR") or ""
    xcode_dev = "/Applications/Xcode.app/Contents/Developer"
    if (not cur_dev or "CommandLineTools" in cur_dev) and os.path.isdir(xcode_dev):
        env["DEVELOPER_DIR"] = xcode_dev
    return env


def _run_cmd(cmd, timeout=15, input_text=None, timeout_msg="命令执行超时"):
    try:
        env = _xcrun_env() if (cmd and cmd[0] == "xcrun") else None
        return subprocess.run(cmd, input=input_text, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        raise DeviceError(timeout_msg)


def _run_json(args, timeout=30):
    """执行 devicectl 命令并返回解析后的 JSON 结果。"""
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        proc = _run_cmd(
            DEVICECTL + args + ["-j", path, "-q"],
            timeout=timeout,
            timeout_msg="devicectl 执行超时",
        )
        data = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (ValueError, OSError):
            pass
        outcome = (data.get("info") or {}).get("outcome")
        if proc.returncode != 0 or outcome not in (None, "success"):
            err = (data.get("error") or {}).get("userInfo", {})
            msg = proc.stderr.strip() or json.dumps(err, ensure_ascii=False)[:500]
            raise DeviceError(msg or "devicectl 执行失败")
        return data.get("result") or {}
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ---------- 1. iPhone 真机 (physical) ----------

def list_devices(timeout=8):
    """返回已配对的真机 iPhone/iPad 列表（排除模拟器）。"""
    result = _run_json(["list", "devices"], timeout=timeout)
    devices = []
    for d in result.get("devices", []):
        props = d.get("properties") or {}
        hw = props.get("hardware") or {}
        conn = props.get("connection") or {}
        state = props.get("state") or {}
        if hw.get("reality") != "physical":
            continue
        raw_name = state.get("name") or ""
        model_name = hw.get("marketingName") or ""
        if raw_name in ("", "iPhone", "iPad") and model_name:
            disp_name = model_name
        elif model_name and model_name not in raw_name and model_name not in ("iPhone", "iPad"):
            disp_name = "%s · %s" % (model_name, raw_name)
        elif raw_name and "iPhone" not in raw_name and "iPad" not in raw_name:
            disp_name = "iPhone 真机 · %s" % raw_name
        else:
            disp_name = raw_name or model_name or "iPhone 真机"
        devices.append({
            "udid": hw.get("udid"),
            "name": disp_name,
            "model": model_name,
            "productType": hw.get("productType"),
            "kind": "physical",
            "state": conn.get("state"),
            "transport": conn.get("transportType"),
            "connected": conn.get("state") == "connected",
            "developerMode": state.get("developerModeStatus"),
        })
    devices.sort(key=lambda x: (not x["connected"], x["name"] or ""))
    return devices


def default_device():
    for d in list_devices():
        if d["connected"]:
            return d
    return None


def list_apps(udid):
    """列出真机上安装的第三方 App（含 bundleId）。"""
    result = _run_json(["device", "info", "apps", "--device", udid, "--include-all-apps"], timeout=60)
    apps = []
    for a in result.get("apps", []):
        bid = a.get("bundleIdentifier") or ""
        if a.get("hidden") or a.get("appClip"):
            continue
        if bid.startswith("com.apple.") and not a.get("removable"):
            continue
        apps.append({
            "bundleId": bid,
            "name": a.get("name") or bid,
            "version": a.get("version"),
            "builtByDeveloper": a.get("builtByDeveloper", False),
            "platform": "ios",
        })
    apps.sort(key=lambda x: x["name"].lower())
    return apps


_ACTIVE_DISPLAY_CACHE = {}


def invalidate_display_cache(udid=None):
    """清空指定或全部物理设备的激活屏幕缓存。"""
    if udid is None:
        _ACTIVE_DISPLAY_CACHE.clear()
    else:
        _ACTIVE_DISPLAY_CACHE.pop(udid, None)


def active_display_unique_id(udid, refresh=False, ttl=4.0):
    """为双屏/折叠真机自动选择当前点亮激活的显示面板 uniqueId；单屏设备返回 None。"""
    if not udid:
        return None
    now = time.time()
    if not refresh and udid in _ACTIVE_DISPLAY_CACHE:
        ts, cached_uid = _ACTIVE_DISPLAY_CACHE[udid]
        if (now - ts) < float(ttl):
            return cached_uid
    try:
        res = _run_json(["device", "info", "displays", "--device", udid], timeout=8)
    except Exception:
        return None
    displays = res.get("displays") or []
    if len(displays) <= 1:
        _ACTIVE_DISPLAY_CACHE[udid] = (now, None)
        return None

    chosen = None
    for d in displays:
        if d.get("active") is True and d.get("backlightState") == "activeOn" and d.get("uniqueId"):
            chosen = str(d["uniqueId"])
            break
    if not chosen:
        for d in displays:
            if d.get("active") is True and d.get("uniqueId"):
                chosen = str(d["uniqueId"])
                break
    if not chosen:
        for d in displays:
            if d.get("backlightState") not in ("off", None) and d.get("uniqueId"):
                chosen = str(d["uniqueId"])
                break
    _ACTIVE_DISPLAY_CACHE[udid] = (now, chosen)
    return chosen


def _run_screenshot_cmd(udid, dest, unique_id=None):
    cmd = DEVICECTL + ["device", "capture", "screenshot", "--device", udid, "--destination", dest]
    if unique_id:
        cmd += ["--display-unique-id", str(unique_id)]
    cmd.append("-q")
    return _run_cmd(cmd, timeout=20, timeout_msg="真机截图超时")


def screenshot(udid, dest, display_unique_id=None):
    """截取真机当前激活屏幕，保存为 PNG（自动兼容折叠/双屏设备）。"""
    uid = display_unique_id if display_unique_id is not None else active_display_unique_id(udid)
    proc = _run_screenshot_cmd(udid, dest, unique_id=uid)
    if (proc.returncode != 0 or not os.path.exists(dest)) and uid:
        invalidate_display_cache(udid)
        uid2 = active_display_unique_id(udid, refresh=True)
        retry_uid = uid2 if (uid2 and uid2 != uid) else None
        proc = _run_screenshot_cmd(udid, dest, unique_id=retry_uid)
    if proc.returncode != 0 or not os.path.exists(dest):
        raise DeviceError(proc.stderr.strip() or "截图失败")
    return dest


def build_language_args(language):
    """根据语言代码生成 Cocoa / Apple App 启动语言命令行参数。"""
    info = store.LANG_MAP.get((language or "").strip())
    if not info:
        return []
    return ["-AppleLanguages", "(%s)" % info["appleLang"], "-AppleLocale", info["appleLocale"]]


def launch_app(udid, bundle_id, terminate_existing=True, payload_url=None, language=None):
    """在真机上启动指定 App，可选注入目标启动语言参数（失败时自动回退普通启动）。"""
    args = ["device", "process", "launch", "--device", udid]
    if terminate_existing:
        args.append("--terminate-existing")
    if payload_url:
        args += ["--payload-url", payload_url]
    args.append(bundle_id)
    lang_args = [] if payload_url else build_language_args(language)
    if lang_args:
        try:
            return _run_json(args + ["--"] + lang_args, timeout=30)
        except DeviceError:
            pass
    return _run_json(args, timeout=30)


def open_app_store(udid, track_id):
    """在真机上打开该 App 的 App Store 页面。"""
    return launch_app(udid, "com.apple.AppStore", terminate_existing=False,
                      payload_url="itms-apps://apps.apple.com/app/id%s" % track_id)


# ---------- 2. 本机 Mac（原生 Mac App + Mac App Store 下载的 iOS 兼容应用） ----------

def mac_device_info():
    return {
        "udid": "local-mac",
        "name": "本机 Mac（Mac 商店 / iOS兼容）",
        "model": "Mac",
        "kind": "mac",
        "state": "connected",
        "transport": "local",
        "connected": True,
        "runtime": "macOS",
    }


def list_mac_apps():
    """扫描 /Applications 与 ~/Applications，自动区分原生 Mac 应用和 Mac App Store 的 iOS 兼容应用。"""
    apps = []
    seen = set()
    dirs = ["/Applications", os.path.expanduser("~/Applications")]
    for root in dirs:
        if not os.path.isdir(root):
            continue
        for entry in sorted(os.listdir(root)):
            if not entry.endswith(".app"):
                continue
            app_path = os.path.join(root, entry)
            wrapped = os.path.join(app_path, "WrappedBundle", "Info.plist")
            native = os.path.join(app_path, "Contents", "Info.plist")
            ios_on_mac = os.path.exists(wrapped)
            plist_path = wrapped if ios_on_mac else native
            if not os.path.exists(plist_path):
                continue
            try:
                with open(plist_path, "rb") as f:
                    pl = plistlib.load(f)
            except Exception:
                continue
            bid = pl.get("CFBundleIdentifier") or ""
            if not bid or bid in seen:
                continue
            seen.add(bid)
            name = pl.get("CFBundleDisplayName") or pl.get("CFBundleName") or entry[:-4]
            ver = pl.get("CFBundleShortVersionString") or pl.get("CFBundleVersion") or ""
            try:
                mtime = int(os.path.getmtime(app_path))
            except OSError:
                mtime = 0
            res_dir = os.path.join(app_path, "WrappedBundle") if ios_on_mac else os.path.join(app_path, "Contents", "Resources")
            langs = []
            if os.path.isdir(res_dir):
                try:
                    langs = sorted({
                        x[:-6] for x in os.listdir(res_dir)
                        if x.endswith(".lproj") and x[:-6] != "Base"
                    })
                except OSError:
                    langs = []
            apps.append({
                "bundleId": bid,
                "name": str(name),
                "version": str(ver),
                "iosOnMac": ios_on_mac,
                "platform": "ios" if ios_on_mac else "mac",
                "appPath": app_path,
                "mtime": mtime,
                "languages": langs,
            })
    apps.sort(key=lambda x: (not x["iosOnMac"], x["name"].lower()))
    return apps


def open_screen_capture_settings():
    """直接打开 macOS 系统设置 -> 隐私与安全性 -> 录屏与系统音频录音面板。"""
    url = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
    proc = subprocess.run(["open", url], capture_output=True, text=True, timeout=10)
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "无法打开系统设置")
    return {"ok": True}


def relaunch_in_terminal():
    """通过 macOS 系统「终端 (Terminal)」运行 启动拆解库.command，自动接管 8765 端口并触发系统录屏授权列表加入。"""
    cmd_script = os.path.join(store.ROOT, "启动拆解库.command")
    if not os.path.isfile(cmd_script):
        raise DeviceError("未找到启动脚本：启动拆解库.command")
    try:
        os.chmod(cmd_script, os.stat(cmd_script).st_mode | 0o111)
    except OSError:
        pass
    proc = subprocess.run(["open", "-a", "Terminal", cmd_script], capture_output=True, text=True, timeout=10)
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "无法唤起系统终端运行 启动拆解库.command")
    return {"ok": True, "script": cmd_script}


def detect_host_app():
    """识别当前运行拆解库服务的宿主终端或桌面应用名称，用于精准提示 macOS 录屏授权对象。"""
    try:
        term_prog = os.environ.get("TERM_PROGRAM", "")
        term_map = {
            "Apple_Terminal": "终端 (Terminal)",
            "iTerm.app": "iTerm2",
            "WarpTerminal": "Warp",
        }
        if term_prog in term_map:
            return term_map[term_prog]
        pid = os.getpid()
        for _ in range(8):
            proc = subprocess.run(
                ["ps", "-o", "ppid=,comm=", "-p", str(pid)],
                capture_output=True, text=True, timeout=2,
            )
            line = (proc.stdout or "").strip()
            if not line:
                break
            parts = line.split(None, 1)
            if len(parts) < 2:
                break
            ppid_str, comm = parts[0], parts[1]
            if "Terminal.app" in comm or comm.endswith("/Terminal"):
                return "终端 (Terminal)"
            if "iTerm" in comm:
                return "iTerm2"
            m_app = re.search(r"/([^/]+)\.app/", comm)
            if m_app:
                app_name = m_app.group(1)
                if app_name not in ("Python", "python3"):
                    return app_name
            if "Code" in comm:
                return "IDE"
            if not ppid_str.isdigit():
                break
            ppid = int(ppid_str)
            if ppid <= 1 or ppid == pid:
                break
            pid = ppid
    except Exception:
        pass
    return "当前终端或应用"


def mac_screen_permission(request=False):
    if not os.path.isfile(HELPER_BIN):
        return False
    cmd = "mac-request-permission" if request else "mac-permission"
    try:
        proc = subprocess.run([HELPER_BIN, cmd], capture_output=True, text=True, timeout=10)
        return bool(json.loads(proc.stdout.strip() or "{}").get("granted"))
    except Exception:
        return False


def mac_ax_permission(request=False):
    """检测当前进程是否具备 macOS 辅助功能控制权限（AI 自动点击巡航所需）。"""
    if not os.path.isfile(HELPER_BIN):
        return False
    cmd = "mac-request-ax-permission" if request else "mac-ax-permission"
    try:
        proc = subprocess.run([HELPER_BIN, cmd], capture_output=True, text=True, timeout=10)
        return bool(json.loads(proc.stdout.strip() or "{}").get("granted"))
    except Exception:
        return False


def open_accessibility_settings():
    """直接打开 macOS 系统设置 -> 隐私与安全性 -> 辅助功能面板。"""
    url = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
    proc = _run_cmd(["open", url], timeout=10, timeout_msg="打开辅助功能设置超时")
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "无法打开辅助功能设置")
    return {"ok": True}


def open_apple_subscriptions():
    """在本机打开 Apple 账户订阅管理页（方便开完免费试用的第一时间取消自动续订）。"""
    url = "https://apps.apple.com/account/subscriptions"
    proc = _run_cmd(["open", url], timeout=10, timeout_msg="打开 Apple 订阅管理页超时")
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "无法打开 Apple 订阅管理页")
    return {"ok": True}


def _clean_applescript_text(val):
    s = str(val or "").replace("\x00", "")
    return re.sub(r"[\r\n]+", " ", s).strip()


_REMINDER_LOCKS_GUARD = threading.Lock()
_REMINDER_LOCKS = {}


def _reminder_lock_for(tid):
    key = str(tid or "_default_")
    with _REMINDER_LOCKS_GUARD:
        lk = _REMINDER_LOCKS.get(key)
        if lk is None:
            lk = threading.Lock()
            _REMINDER_LOCKS[key] = lk
        return lk


_REMINDER_APPLESCRIPT = (
    "on run argv\n"
    "  set remTitle to item 1 of argv\n"
    "  set remBody to item 2 of argv\n"
    "  set hasDue to (item 3 of argv) is \"1\"\n"
    "  tell application \"Reminders\"\n"
    "    set targetList to default list\n"
    "    if hasDue then\n"
    "      set y to (item 4 of argv) as integer\n"
    "      set m to (item 5 of argv) as integer\n"
    "      set d to (item 6 of argv) as integer\n"
    "      set dueD to current date\n"
    "      set day of dueD to 1\n"
    "      set year of dueD to y\n"
    "      set month of dueD to m\n"
    "      set day of dueD to d\n"
    "      set time of dueD to 36000\n"
    "      tell targetList to make new reminder with properties {name:remTitle, body:remBody, due date:dueD, remind me date:dueD}\n"
    "    else\n"
    "      tell targetList to make new reminder with properties {name:remTitle, body:remBody}\n"
    "    end if\n"
    "  end tell\n"
    "end run\n"
)


def create_mac_trial_reminder(trial, ics_path=None):
    """通过 macOS 提醒事项写入防忘取消提醒；受权限限制失败时自动降级打开独立临时 .ics。"""
    t = store._enrich_trial(trial or {})
    raw_cancel = (trial or {}).get("cancelBy")
    if raw_cancel not in (None, "") and store._parse_date(raw_cancel) is None:
        raise DeviceError("建议取消日期格式无效（需 YYYY-MM-DD）：%s" % raw_cancel)
    app_name = _clean_applescript_text(t.get("appName") or t.get("bundleId") or "App") or "App"
    plan_txt = " ".join(x for x in (_clean_applescript_text(t.get("planName") or ""), _clean_applescript_text(t.get("price") or "")) if x).strip()
    cancel_by = (t.get("cancelBy") or "").strip()[:10]
    cancel_d = store._parse_date(cancel_by) if cancel_by else None
    title = _clean_applescript_text("⏰ 取消免费试用：%s%s" % (app_name, (" (%s)" % plan_txt) if plan_txt else ""))
    body = _clean_applescript_text("请前往 https://apps.apple.com/account/subscriptions 取消自动续订（Bundle: %s · 最晚取消日: %s · 到期日: %s）" % (
        t.get("bundleId") or "-", cancel_by or "-", t.get("expiresAt") or "-"
    ))

    args = [
        "osascript", "-",
        title, body,
        "1" if cancel_d else "0",
        str(cancel_d.year) if cancel_d else "0",
        str(cancel_d.month) if cancel_d else "0",
        str(cancel_d.day) if cancel_d else "0",
    ]

    err_detail = ""
    lk = _reminder_lock_for(t.get("id") or app_name)
    with lk:
        try:
            proc = subprocess.run(args, input=_REMINDER_APPLESCRIPT, capture_output=True, text=True, timeout=15)
            if proc.returncode == 0:
                return {"ok": True, "method": "reminders", "message": "已写入 macOS「提醒事项」防忘闹钟"}
            err_detail = (proc.stderr or proc.stdout or "").strip()[:300]
        except subprocess.TimeoutExpired:
            err_detail = "osascript 等待提醒事项授权超时（15s）"
        except Exception as e:
            err_detail = str(e)[:300]

        use_ics = ics_path if (ics_path and os.path.isfile(ics_path)) else None
        created_tmp = None
        if not use_ics:
            fd, created_tmp = tempfile.mkstemp(prefix="appr_trial_", suffix=".ics")
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                    f.write(store.build_trial_ics(t))
                use_ics = created_tmp
            except Exception:
                use_ics = None
                try:
                    os.remove(created_tmp)
                except OSError:
                    pass
        if use_ics and os.path.isfile(use_ics):
            try:
                proc2 = _run_cmd(["open", use_ics], timeout=8, timeout_msg="打开 .ics 日历文件超时")
                if proc2.returncode == 0:
                    if created_tmp:
                        tm = threading.Timer(15.0, lambda p=created_tmp: os.path.exists(p) and os.remove(p))
                        tm.daemon = True
                        tm.start()
                    return {
                        "ok": True,
                        "method": "calendar_ics",
                        "message": "提醒事项未授权或超时，已打开 .ics 日历文件导入提醒（请在日历弹窗确认加入）",
                        "reminderError": err_detail,
                    }
            except Exception as e2:
                if created_tmp and os.path.exists(created_tmp):
                    try:
                        os.remove(created_tmp)
                    except OSError:
                        pass
                err_detail = ("%s; open .ics 失败: %s" % (err_detail, e2)).strip("; ")
        elif created_tmp and os.path.exists(created_tmp):
            try:
                os.remove(created_tmp)
            except OSError:
                pass
    raise DeviceError(("未能写入 macOS 提醒事项（%s），请改用「📅 日历提醒 (.ics)」下载导入" % (err_detail or "无权限")).strip())


def mac_terminate_app(bundle_id, force=True):
    """通过原生 AppKit 安全关闭已运行的应用实例，不唤醒未运行应用也不使用 AppleScript。"""
    if not bundle_id or not os.path.isfile(HELPER_BIN):
        return {"terminated": 0, "remaining": 0}
    try:
        proc = subprocess.run(
            [HELPER_BIN, "mac-terminate", bundle_id, "1" if force else "0"],
            capture_output=True, text=True, timeout=6,
        )
        return json.loads((proc.stdout or "").strip() or "{}") or {"terminated": 0, "remaining": 0}
    except Exception:
        return {"terminated": 0, "remaining": 0}


def mac_find_window(bundle_id):
    if not os.path.isfile(HELPER_BIN):
        raise DeviceError("缺少 bin/media_helper 工具")
    proc = _run_cmd([HELPER_BIN, "mac-window", bundle_id], timeout=10, timeout_msg="窗口枚举超时")
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "窗口枚举失败")
    return json.loads(proc.stdout.strip() or "{}")


def mac_input_state(bundle_id):
    """查询体验官当前鼠标/键盘/滚轮操作状态与目标窗口激活情况，用于点击触发分阶段采集。"""
    if not bundle_id or not os.path.isfile(HELPER_BIN):
        return {}
    try:
        proc = subprocess.run(
            [HELPER_BIN, "mac-input-state", bundle_id],
            capture_output=True, text=True, timeout=3,
        )
        return json.loads((proc.stdout or "").strip() or "{}") or {}
    except Exception:
        return {}


def mac_ui_tree(bundle_id):
    """抓取指定应用的 Mac Accessibility 控件树与前台系统弹窗按钮坐标。"""
    if not bundle_id or not os.path.isfile(HELPER_BIN):
        return {}
    try:
        proc = subprocess.run(
            [HELPER_BIN, "mac-ui-tree", bundle_id],
            capture_output=True, text=True, timeout=4,
        )
        return json.loads((proc.stdout or "").strip() or "{}") or {}
    except Exception:
        return {}


def mac_click(bundle_id, rel_x, rel_y):
    """激活目标 Mac 应用并安全点击窗口内归一化坐标 (rel_x, rel_y)。"""
    if not os.path.isfile(HELPER_BIN):
        raise DeviceError("缺少 bin/media_helper 工具")
    proc = _run_cmd(
        [HELPER_BIN, "mac-click", bundle_id, "%.4f" % float(rel_x), "%.4f" % float(rel_y)],
        timeout=6, timeout_msg="窗口自动点击超时",
    )
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "窗口自动点击失败")
    return json.loads((proc.stdout or "").strip() or "{}")


def mac_click_abs(abs_x, abs_y):
    """点击系统弹窗上的安全按钮（如取消/不允许）。"""
    if not os.path.isfile(HELPER_BIN):
        raise DeviceError("缺少 bin/media_helper 工具")
    proc = _run_cmd(
        [HELPER_BIN, "mac-click-abs", "%.2f" % float(abs_x), "%.2f" % float(abs_y)],
        timeout=5, timeout_msg="弹窗自动点击超时",
    )
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "弹窗自动点击失败")
    return json.loads((proc.stdout or "").strip() or "{}")


def mac_press_key(bundle_id, keycode=53):
    """向目标 Mac 应用发送按键（默认 Esc=53）。"""
    if not os.path.isfile(HELPER_BIN):
        raise DeviceError("缺少 bin/media_helper 工具")
    proc = _run_cmd(
        [HELPER_BIN, "mac-press-key", bundle_id, str(int(keycode))],
        timeout=5, timeout_msg="发送按键超时",
    )
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "发送按键失败")
    return json.loads((proc.stdout or "").strip() or "{}")


def mac_resize_window(bundle_id, width=393, height=852):
    """尝试将 Mac / iOS 兼容应用主窗口规范化为 iPhone 竖屏比例（若 Apple 锁定尺寸则安全返回 locked=True）。"""
    if not bundle_id or not os.path.isfile(HELPER_BIN):
        return {"ok": False, "resized": False, "locked": False}
    try:
        proc = subprocess.run(
            [HELPER_BIN, "mac-resize-window", bundle_id, str(int(width)), str(int(height))],
            capture_output=True, text=True, timeout=5,
        )
        return json.loads((proc.stdout or "").strip() or "{}") or {"ok": False, "resized": False}
    except Exception:
        return {"ok": False, "resized": False}


def mac_launch_app(bundle_id, terminate_existing=False, language=None, background=False):
    """在 Mac 上按指定语言启动目标应用，必要时先通过 AppKit 退出旧实例；background=True 时后台启动不抢焦点。"""
    lang_args = build_language_args(language)
    if lang_args or terminate_existing:
        mac_terminate_app(bundle_id, force=True)
    bg_flags = ["-g"] if background else []
    cmd = (["open"] + bg_flags + ["-n", "-b", bundle_id, "--args"] + lang_args) if lang_args else (["open"] + bg_flags + ["-b", bundle_id])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        raise DeviceError("打开应用 %s 超时" % bundle_id)
    if proc.returncode != 0:
        # 兜底：部分 iOS 兼容包裹应用用 bundleId 定位失败时，改按实际 .app 路径启动
        app_path = None
        target = bundle_id.lower()
        for item in list_mac_apps():
            if (item.get("bundleId") or "").lower() == target:
                app_path = item.get("appPath")
                break
        if app_path:
            fallback_cmd = (["open"] + bg_flags + ["-n", app_path, "--args"] + lang_args) if lang_args else (["open"] + bg_flags + ["-n", app_path])
            try:
                proc = subprocess.run(fallback_cmd, capture_output=True, text=True, timeout=15)
            except subprocess.TimeoutExpired:
                raise DeviceError("打开应用 %s 超时" % bundle_id)
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or ("无法打开应用 %s" % bundle_id))
    return {"ok": True}


def open_mac_app_store(track_id):
    """直接在本机唤起 Mac App Store 并打开目标 App 下载页。"""
    url = "macappstore://apps.apple.com/app/id%s" % track_id
    proc = _run_cmd(["open", url], timeout=10, timeout_msg="打开 Mac App Store 超时")
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "无法打开 Mac App Store")
    return {"ok": True}


def mac_screenshot(bundle_id, dest):
    """仅截取本机指定应用的可见窗口（不截其他桌面内容）。"""
    if not bundle_id:
        raise DeviceError("请先在左侧选择要截取的 Mac 应用")
    if not mac_screen_permission(request=False):
        host_app = detect_host_app()
        raise DeviceError(
            "尚未开启 macOS 录屏权限：请点击「弹窗申请」，并在系统设置 -> 隐私与安全性 -> 录屏与系统音频录音中勾选「%s」" % host_app
        )
    info = mac_find_window(bundle_id)
    if not info.get("found"):
        raise DeviceError(info.get("reason") or "未找到该应用的可见窗口，请先打开并切到前台")
    wid = str(info["windowId"])
    cmd = ["/usr/sbin/screencapture", "-x", "-o"]
    if dest.lower().endswith((".jpg", ".jpeg")):
        cmd += ["-t", "jpg"]
    cmd += ["-l", wid, dest]
    proc = _run_cmd(cmd, timeout=15, timeout_msg="Mac 窗口截图超时")
    if proc.returncode != 0 or not os.path.exists(dest):
        raise DeviceError(proc.stderr.strip() or "窗口截图失败")
    return dest


# ---------- 3. Xcode 主流机型模拟器 (simulator) ----------

def _sim_rank(name):
    for i, prefix in enumerate(PREFERRED_SIM_MODELS):
        if name.startswith(prefix):
            return i
    return 99


_SIM_CACHE = {"ts": 0.0, "data": None}
_SIM_CACHE_LOCK = threading.Lock()


def invalidate_simulators_cache():
    with _SIM_CACHE_LOCK:
        _SIM_CACHE["ts"] = 0.0
        _SIM_CACHE["data"] = None


def list_simulators(timeout=6, refresh=False, ttl=30.0):
    """列出本机可用的主流 iPhone / iPad Xcode 模拟器（带 30s 缓存防高频阻塞）。"""
    now = time.time()
    if not refresh:
        with _SIM_CACHE_LOCK:
            if _SIM_CACHE["data"] is not None and (now - _SIM_CACHE["ts"]) < float(ttl):
                return [dict(x) for x in _SIM_CACHE["data"]]
    try:
        proc = subprocess.run(SIMCTL + ["list", "devices", "available", "-j"], capture_output=True, text=True, timeout=timeout, env=_xcrun_env())
        if proc.returncode != 0:
            return []
        data = json.loads(proc.stdout or "{}").get("devices") or {}
    except Exception:
        return []
    sims = []
    for rt_key, devs in data.items():
        rt_tail = rt_key.split(".")[-1]
        if not rt_tail.startswith("iOS"):
            continue
        rt_label = rt_tail.replace("iOS-", "iOS ").replace("-", ".")
        for d in devs:
            if not d.get("isAvailable", True):
                continue
            name = d.get("name") or "Simulator"
            state = d.get("state") or "Shutdown"
            booted = state == "Booted"
            sims.append({
                "udid": d.get("udid"),
                "name": name,
                "model": name,
                "kind": "simulator",
                "state": "connected" if booted else "shutdown",
                "simState": state,
                "transport": "simulator",
                "connected": booted,
                "runtime": rt_label,
            })
    sims.sort(key=lambda x: (not x["connected"], "iPad" in x["name"], _sim_rank(x["name"]), x["name"]))
    with _SIM_CACHE_LOCK:
        _SIM_CACHE["ts"] = time.time()
        _SIM_CACHE["data"] = [dict(x) for x in sims]
    return sims


def boot_simulator(udid, wait_sec=45):
    """启动指定 Xcode 模拟器并等待彻底进入桌面。"""
    sims = {s["udid"]: s for s in list_simulators(refresh=True)}
    cur = sims.get(udid)
    if cur and cur.get("connected"):
        return cur
    proc = _run_cmd(SIMCTL + ["bootstatus", udid, "-b"], timeout=wait_sec, timeout_msg="模拟器开机超时")
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        if "already booted" not in err.lower():
            raise DeviceError(err or "模拟器开机失败")
    subprocess.run(["open", "-g", "-a", "Simulator"], capture_output=True, timeout=5)
    invalidate_simulators_cache()
    for s in list_simulators(refresh=True):
        if s["udid"] == udid:
            return s
    return {"udid": udid, "connected": True}


def list_sim_apps(udid):
    """列出已开机模拟器内的用户应用与 Safari（用于 Web2App 落地页拆解）。"""
    sims = {s["udid"]: s for s in list_simulators()}
    sim = sims.get(udid)
    if not sim or not sim["connected"]:
        return []
    p1 = subprocess.run(SIMCTL + ["listapps", udid], capture_output=True, timeout=15, env=_xcrun_env())
    if p1.returncode != 0 or not p1.stdout:
        return [{
            "bundleId": "com.apple.mobilesafari",
            "name": "Safari（Web2App 落地页研究）",
            "version": sim.get("runtime") or "",
            "platform": "ios",
            "isSafari": True,
        }]
    p2 = subprocess.run(["plutil", "-convert", "json", "-o", "-", "-"], input=p1.stdout, capture_output=True, timeout=10)
    apps = [{
        "bundleId": "com.apple.mobilesafari",
        "name": "Safari（Web2App 落地页研究）",
        "version": sim.get("runtime") or "",
        "platform": "ios",
        "isSafari": True,
    }]
    if p2.returncode == 0 and p2.stdout:
        try:
            raw = json.loads(p2.stdout.decode("utf-8", "ignore"))
            user_apps = []
            for bid, info in raw.items():
                if not isinstance(info, dict):
                    continue
                if info.get("ApplicationType") == "User":
                    user_apps.append({
                        "bundleId": bid,
                        "name": info.get("CFBundleDisplayName") or info.get("CFBundleName") or bid,
                        "version": info.get("CFBundleVersion") or "",
                        "builtByDeveloper": True,
                        "platform": "ios",
                    })
            user_apps.sort(key=lambda x: x["name"].lower())
            apps = user_apps + apps
        except Exception:
            pass
    return apps


def sim_launch_app(udid, bundle_id, terminate_existing=False, language=None):
    lang_args = build_language_args(language)
    if (terminate_existing or lang_args) and bundle_id != "com.apple.mobilesafari":
        try:
            _run_cmd(SIMCTL + ["terminate", udid, bundle_id], timeout=10, timeout_msg="关闭模拟器应用超时")
        except DeviceError:
            pass
    cmd = SIMCTL + ["launch", udid, bundle_id] + lang_args
    proc = _run_cmd(cmd, timeout=20, timeout_msg="模拟器启动应用超时")
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or ("模拟器启动 %s 失败" % bundle_id))
    return {"ok": True}


def sim_open_url(udid, url):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    proc = _run_cmd(SIMCTL + ["openurl", udid, url], timeout=15, timeout_msg="模拟器打开网址超时")
    if proc.returncode != 0:
        raise DeviceError(proc.stderr.strip() or "模拟器打开网址失败")
    return {"ok": True}


def sim_screenshot(udid, dest):
    proc = _run_cmd(SIMCTL + ["io", udid, "screenshot", dest], timeout=15, timeout_msg="模拟器截图超时")
    if proc.returncode != 0 or not os.path.exists(dest):
        raise DeviceError(proc.stderr.strip() or "模拟器截图失败")
    return dest


# ---------- 4. 三端统一调度 ----------

def list_all_devices(physical_devices=None):
    """合并真机 + 本机 Mac + Xcode 模拟器。"""
    phys = list(physical_devices) if physical_devices is not None else list_devices()
    mac = mac_device_info()
    sims = list_simulators()
    online_phys = [d for d in phys if d.get("connected")]
    offline_phys = [d for d in phys if not d.get("connected")]
    booted_sims = [s for s in sims if s.get("connected")]
    shut_sims = [s for s in sims if not s.get("connected")]
    return online_phys + [mac] + booted_sims + offline_phys + shut_sims


def infer_kind(udid, kind=None):
    if kind in ("physical", "mac", "simulator"):
        return kind
    if udid == "local-mac":
        return "mac"
    for s in list_simulators():
        if s["udid"] == udid:
            return "simulator"
    return "physical"


def list_apps_for(udid, kind=None):
    k = infer_kind(udid, kind)
    if k == "mac":
        return list_mac_apps()
    if k == "simulator":
        return list_sim_apps(udid)
    return list_apps(udid)


def launch_for(udid, kind, bundle_id, terminate_existing=True, url=None, language=None, background=False):
    k = infer_kind(udid, kind)
    if k == "mac":
        return mac_launch_app(bundle_id, terminate_existing=terminate_existing, language=language, background=background)
    if k == "simulator":
        boot_simulator(udid)
        if url:
            return sim_open_url(udid, url)
        return sim_launch_app(udid, bundle_id, terminate_existing=terminate_existing, language=language)
    return launch_app(udid, bundle_id, terminate_existing=terminate_existing, payload_url=url, language=language)


def screenshot_for(udid, kind, dest, bundle_id=None):
    k = infer_kind(udid, kind)
    if k == "mac":
        return mac_screenshot(bundle_id, dest)
    if k == "simulator":
        return sim_screenshot(udid, dest)
    return screenshot(udid, dest)


if __name__ == "__main__":
    t = time.time()
    print(json.dumps(list_all_devices([]), ensure_ascii=False, indent=2)[:1500])
    print("耗时 %.2fs" % (time.time() - t))
