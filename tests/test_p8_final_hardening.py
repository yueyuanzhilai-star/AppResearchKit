"""P8 终验加固回归测试：HTTP 边界、并发锁、脏引用清理、AppleScript 日期、Consumable 契约与 MCP 只读零写盘。"""
import datetime
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from research import (
    appstore,
    blueprints,
    capture,
    chapters,
    device,
    mcp_server,
    monetization,
    post_paywall,
    pricing,
    server,
    store,
    ux_reverse,
    watch_inbox,
    web2app,
)


def _make_png_bytes(color=(30, 80, 160), size=(64, 128)):
    buf = io.BytesIO()
    img = Image.new("RGB", size, color)
    try:
        img.save(buf, format="PNG")
        return buf.getvalue()
    finally:
        img.close()


def _write_png(path, color=(30, 80, 160), size=(64, 128)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = Image.new("RGB", size, color)
    try:
        img.save(path, format="PNG")
    finally:
        img.close()


def _seed_frame(bid, sid, idx, t=1.0, tags=None, ocr="", color=(40, 90, 180)):
    sdir = os.path.join(store.sessions_dir(bid), sid)
    os.makedirs(sdir, exist_ok=True)
    fn = "frame_%04d.png" % idx
    th = "thumb_%04d.jpg" % idx
    fp = os.path.join(sdir, fn)
    tp = os.path.join(sdir, th)
    _write_png(fp, color=color)
    with Image.open(fp) as im:
        im.convert("RGB").save(tp, quality=80)
    return {
        "idx": idx,
        "t": t,
        "tEnd": t + 2.0,
        "file": fn,
        "thumb": th,
        "tags": tags or ["onboarding"],
        "ocrText": ocr,
        "ocrBoxes": [{"text": ocr, "x": 0.1, "y": 0.8, "w": 0.8, "h": 0.08}] if ocr else [],
        "w": 64,
        "h": 128,
    }


def _seed_app_and_sessions(bid="com.p8.hardening", name="P8 Hardening App"):
    store.save_app({
        "bundleId": bid,
        "name": name,
        "subtitle": "Sub " + name,
        "category": "Productivity",
        "platform": "ios",
        "storeCountry": "us",
        "currency": "USD",
        "iapMin": 4.99,
        "iapMax": 39.99,
        "rating": 4.7,
        "ratingCount": 1200,
        "description": "P8 fixture app",
        "iaps": [
            {"name": "Pro Weekly", "price": "$4.99", "cycle": "weekly", "offerName": bid + ".wk", "trialDays": 3},
            {"name": "Pro Semiannual", "price": "$19.99", "cycle": "semiannual", "offerName": bid + ".6m"},
            {"name": "50 Credits Pack", "price": "$9.99", "cycle": "consumable", "offerName": bid + ".credits50"},
        ],
    })
    s_free = store.create_session(bid, "Free Flow", device="images", device_kind="images", source="images", sub_state="free")
    store.add_frame(bid, s_free["id"], _seed_frame(bid, s_free["id"], 1, 0.5, ["onboarding"], "Welcome Continue", (30, 60, 120)))
    store.add_frame(bid, s_free["id"], _seed_frame(bid, s_free["id"], 2, 2.5, ["paywall"], "Start Free Trial Continue", (80, 30, 120)))

    s_trial = store.create_session(
        bid, "Trial Flow", device="images", device_kind="images", source="images",
        sub_state="trial", paired_session_id=s_free["id"],
    )
    store.add_frame(bid, s_trial["id"], _seed_frame(bid, s_trial["id"], 1, 0.5, ["home"], "Welcome Pro Dashboard Home Export", (20, 130, 90)))
    return store.get_session(bid, s_free["id"]), store.get_session(bid, s_trial["id"])


class TestP8FinalHardening(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._orig_repos_root = os.environ.get("APPR_REPOS_ROOT")
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = os.path.join(self._tmp.name, "data")
        self.repos_root = os.path.join(self._tmp.name, "repos")
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.repos_root, exist_ok=True)
        store.set_data_dir(self.data_dir)
        os.environ["APPR_REPOS_ROOT"] = self.repos_root
        os.makedirs(store.APPS_DIR, exist_ok=True)
        capture.capturer.state = capture.capturer._idle_state()
        web2app.web_capturer.state = web2app.web_capturer._idle_state()

    def tearDown(self):
        capture.capturer.state = capture.capturer._idle_state()
        web2app.web_capturer.state = web2app.web_capturer._idle_state()
        store.set_data_dir(self._orig_data_dir)
        if self._orig_repos_root is None:
            os.environ.pop("APPR_REPOS_ROOT", None)
        else:
            os.environ["APPR_REPOS_ROOT"] = self._orig_repos_root
        self._tmp.cleanup()

    def _http_call(self, port, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            hdrs = dict(headers or {})
            payload = None
            if body is not None:
                if isinstance(body, (dict, list)):
                    payload = json.dumps(body).encode("utf-8")
                    hdrs.setdefault("Content-Type", "application/json")
                elif isinstance(body, str):
                    payload = body.encode("utf-8")
                else:
                    payload = body
            conn.request(method, path, body=payload, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read()
            hdr_map = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, hdr_map, raw
        finally:
            conn.close()

    def test_01_http_security_boundaries_crud_and_mac_reminder(self):
        s_free, _ = _seed_app_and_sessions("com.p8.http", "HTTP Test App")
        with open(os.path.join(store.app_dir("com.p8.http"), "ok.txt"), "w", encoding="utf-8") as f:
            f.write("ok")
        store._write(store._trials_file_path(), {"trials": []})

        httpd = server.ReusableHTTPServer(("127.0.0.1", 0), server.Handler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            # 1. Path traversal & allowlist
            st, _, _ = self._http_call(port, "GET", "/data/apps/../trials.json")
            self.assertEqual(st, 403)
            st, _, _ = self._http_call(port, "GET", "/data/trials.json")
            self.assertEqual(st, 403)
            st, _, _ = self._http_call(port, "GET", "/../../etc/passwd")
            self.assertEqual(st, 403)
            st, _, raw = self._http_call(port, "GET", "/data/apps/com.p8.http/ok.txt")
            self.assertEqual(st, 200)
            self.assertEqual(raw, b"ok")

            # 2. Body validation & 404s
            st, _, _ = self._http_call(port, "POST", "/api/trials", body=b"{bad", headers={"Content-Type": "application/json"})
            self.assertEqual(st, 400)
            st, _, _ = self._http_call(port, "POST", "/api/trials", body=[1, 2])
            self.assertEqual(st, 400)
            st, _, _ = self._http_call(port, "POST", "/api/trials", body=b"", headers={"Content-Length": "-5"})
            self.assertEqual(st, 400)
            st, _, _ = self._http_call(port, "POST", "/api/trials", body=b"", headers={"Content-Length": str(11 * 1024 * 1024)})
            self.assertEqual(st, 400)

            for m, p in (
                ("GET", "/api/apps/nonexistent"),
                ("POST", "/api/apps/nonexistent/sessions"),
                ("PATCH", "/api/apps/nonexistent/sessions/s1"),
                ("POST", "/api/apps/com.p8.http/sessions/nonexistent/dedupe"),
                ("GET", "/api/blueprints/nonexistent/readiness"),
                ("GET", "/api/apps/com.p8.http/sessions/nonexistent/flowboard.png"),
                ("POST", "/api/apps/com.p8.http/sessions/nonexistent/upload-frame"),
            ):
                st, _, _ = self._http_call(port, m, p, body={} if m in ("POST", "PATCH") else None)
                self.assertEqual(st, 404, (m, p))

            # 3. upload-frame?skipRebuild=1 & RFC 5987 headers
            png = _make_png_bytes()
            st, _, raw = self._http_call(
                port, "POST",
                "/api/apps/com.p8.http/sessions/%s/upload-frame?skipRebuild=1&filename=shot.png" % s_free["id"],
                body=png,
            )
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(raw)["frame"]["idx"], 3)

            st, hdrs, _ = self._http_call(port, "GET", "/api/apps/com.p8.http/export.md?download=1")
            self.assertEqual(st, 200)
            self.assertIn("filename*=UTF-8''", hdrs.get("content-disposition", ""))

            # 4. Trial + .ics + mac-reminder (no data/cache write & method=="reminders" check)
            st, _, raw = self._http_call(port, "POST", "/api/trials", body={
                "bundleId": "com.p8.http", "appName": "HTTP Test App", "trialDays": 3,
            })
            self.assertEqual(st, 200)
            tid = json.loads(raw)["trial"]["id"]
            st, hdrs, ics_raw = self._http_call(port, "GET", "/api/trials/%s/reminder.ics" % tid)
            self.assertEqual(st, 200)
            self.assertIn("filename*=UTF-8''", hdrs.get("content-disposition", ""))
            self.assertIn(b"BEGIN:VCALENDAR", ics_raw)

            with mock.patch("research.device.create_mac_trial_reminder", return_value={"ok": True, "method": "calendar_ics"}):
                st, _, raw = self._http_call(port, "POST", "/api/trials/%s/mac-reminder" % tid, body={})
            self.assertEqual(st, 200)
            self.assertFalse(json.loads(raw)["trial"]["reminderAdded"])
            self.assertFalse(os.path.exists(os.path.join(self.data_dir, "cache")))

            with mock.patch("research.device.create_mac_trial_reminder", return_value={"ok": True, "method": "reminders"}):
                st, _, raw = self._http_call(port, "POST", "/api/trials/%s/mac-reminder" % tid, body={})
            self.assertEqual(st, 200)
            self.assertTrue(json.loads(raw)["trial"]["reminderAdded"])
            self.assertFalse(os.path.exists(os.path.join(self.data_dir, "cache")))

            # 5. Running capture blocks delete; stopped cleans handoff & second delete -> 404
            capture.capturer.state = {
                "running": True, "bundleId": "com.p8.http", "sessionId": s_free["id"],
                "handoff": {"shouldPrompt": True, "sessionId": s_free["id"]},
            }
            st, _, _ = self._http_call(port, "DELETE", "/api/apps/com.p8.http/sessions/%s" % s_free["id"])
            self.assertEqual(st, 400)
            st, _, _ = self._http_call(port, "DELETE", "/api/apps/com.p8.http")
            self.assertEqual(st, 400)

            capture.capturer.state["running"] = False
            st, _, raw = self._http_call(port, "DELETE", "/api/apps/com.p8.http/sessions/%s" % s_free["id"])
            self.assertEqual(st, 200)
            self.assertTrue(json.loads(raw)["ok"])
            self.assertIsNone(capture.capturer.state.get("handoff"))
            st, _, _ = self._http_call(port, "DELETE", "/api/apps/com.p8.http/sessions/%s" % s_free["id"])
            self.assertEqual(st, 404)

            st, _, raw = self._http_call(port, "DELETE", "/api/apps/com.p8.http")
            self.assertEqual(st, 200)
            self.assertTrue(json.loads(raw)["ok"])
            st, _, _ = self._http_call(port, "DELETE", "/api/apps/com.p8.http")
            self.assertEqual(st, 404)
        finally:
            httpd.shutdown()
            httpd.server_close()
            t.join(timeout=2)

    def test_02_store_locks_corrupt_backup_cleanup_and_trials_ics(self):
        self.assertEqual(store.safe_id(".."), "")
        self.assertEqual(store.safe_id(""), "")
        self.assertEqual(store.safe_id("../foo"), "__foo")

        # Corrupt JSON backup
        with open(store._trials_file_path(), "w", encoding="utf-8") as f:
            f.write("{broken json")
        self.assertEqual(store.list_trials(), [])
        corrupt_files = [fn for fn in os.listdir(self.data_dir) if ".corrupt." in fn]
        self.assertTrue(corrupt_files)

        # Concurrent writes
        errors = []
        def _worker(i):
            try:
                store.add_trial({"bundleId": "com.p8.conc", "appName": "App%d" % i, "trialDays": 3})
                store.save_app({"bundleId": "com.p8.conc.%d" % i, "name": "C%d" % i})
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=_worker, args=(i,)) for i in range(6)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(store.list_trials()), 6)

        # Dirty reference cleanup on delete_session
        s_free, s_trial = _seed_app_and_sessions("com.p8.refs", "Ref Cleanup App")
        tr = store.add_trial({
            "bundleId": "com.p8.refs", "appName": "Ref Cleanup App",
            "trialDays": 3, "linkedSessionId": s_free["id"],
        })
        store._write(store.watch_state_path(), {
            "processed": {"clip.mov": {"bundleId": "com.p8.refs", "sessionId": s_free["id"]}},
            "pending": {},
        })
        self.assertTrue(store.delete_session("com.p8.refs", s_free["id"]))
        self.assertFalse(store.delete_session("com.p8.refs", s_free["id"]))
        reloaded_trial = store.get_session("com.p8.refs", s_trial["id"])
        self.assertEqual(reloaded_trial.get("pairedSessionId"), "")
        self.assertEqual(store.get_trial(tr["id"]).get("linkedSessionId"), "")
        self.assertEqual(store._read(store.watch_state_path(), {}).get("processed"), {})

        # Overdue vs expired & ICS folding / escaping
        yesterday = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        past_start = (datetime.date.today() - datetime.timedelta(days=5)).strftime("%Y-%m-%d")
        t_over = store.add_trial({
            "bundleId": "com.p8.refs", "appName": "OverdueApp",
            "startedAt": past_start, "expiresAt": yesterday, "cancelBy": past_start,
            "status": "active",
            "note": "Line1\r\nLine2;semi,comma\x00" + ("字" * 40),
        })
        self.assertEqual(t_over["urgency"], "overdue")
        t_exp = store.add_trial({
            "bundleId": "com.p8.refs", "appName": "ExpiredApp",
            "startedAt": past_start, "expiresAt": yesterday, "cancelBy": past_start,
            "status": "expired",
        })
        self.assertEqual(t_exp["urgency"], "expired")

        ics = store.build_trial_ics(t_over)
        self.assertNotIn("\x00", ics)
        self.assertIn("BEGIN:VALARM", ics)
        unfolded_ics = ics.replace("\r\n ", "")
        self.assertIn("\\;semi\\,comma", unfolded_ics)
        for line in ics.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75, line)

    def test_03_device_applescript_watch_inbox_and_web2app(self):
        # 1. Mock subprocess for AppleScript inspection (month-end day=1 ordering & argv)
        captured = {}
        def _fake_run(cmd, **kw):
            captured["cmd"] = cmd
            captured["input"] = kw.get("input")
            return subprocess.CompletedProcess(cmd, 0, "ok\n", "")

        tr = {
            "id": "tr_1", "appName": "MonthEnd;App", "bundleId": "com.p8.end",
            "planName": "Yearly \"Pro\"", "price": "$9.99",
            "cancelBy": "2026-02-28", "expiresAt": "2026-03-01", "note": "Check\r\nNote",
        }
        with mock.patch("research.device.subprocess.run", side_effect=_fake_run):
            res = device.create_mac_trial_reminder(tr)
        self.assertTrue(res["ok"])
        self.assertEqual(res["method"], "reminders")
        self.assertEqual(captured["cmd"][:2], ["osascript", "-"])
        scr = captured["input"]
        self.assertIn("on run argv", scr)
        self.assertLess(scr.index("set day of dueD to 1"), scr.index("set month of dueD"))

        if sys.platform == "darwin":
            # Read-only AppleScript date math verification (zero Reminders app interaction)
            test_as = "\n".join([
                "on run argv",
                "  set targetY to (item 1 of argv) as integer",
                "  set targetM to (item 2 of argv) as integer",
                "  set targetD to (item 3 of argv) as integer",
                "  set dueD to current date",
                "  set year of dueD to 2026",
                "  set month of dueD to January",
                "  set day of dueD to 31",
                "  set day of dueD to 1",
                "  set year of dueD to targetY",
                "  set month of dueD to targetM",
                "  set day of dueD to targetD",
                "  return ((year of dueD as string) & \"-\" & ((month of dueD as integer) as string) & \"-\" & (day of dueD as string))",
                "end run",
            ])
            p = subprocess.run(["osascript", "-", "2026", "2", "28"], input=test_as, text=True, capture_output=True, timeout=10)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stdout.strip(), "2026-2-28")

        # 2. Watch inbox filename inference false-positive guards & scan validation
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("CarPlay_Pro.mov", app_name="CarPlay Pro"), "free")
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("iPhone_16_Pro.mov", app_name="Demo"), "free")
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("CarHUD_free_trial_paywall.mov", app_name="CarHUD"), "free")
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("progress_onboarding.mov", app_name="Demo"), "free")
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("CarHUD_pro_flow.mp4", app_name="CarHUD"), "trial")
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("App_trial_unlocked.mov", app_name="App"), "trial")
        self.assertEqual(watch_inbox._infer_sub_state_from_filename("Demo_subscribed.mov", app_name="Demo"), "paid")

        inbox_dir = os.path.join(self._tmp.name, "inbox")
        os.makedirs(inbox_dir, exist_ok=True)
        with self.assertRaises(LookupError):
            watch_inbox.scan_once(inbox_path=inbox_dir, force_bundle_id="com.does.not.exist", check_stability=False)
        with self.assertRaises(ValueError):
            watch_inbox.scan_once(inbox_path=inbox_dir, sub_state="invalid_state", check_stability=False)

        # 3. Web2App Chrome failure rollback & stop cleanup
        w = web2app.Web2AppCapturer()
        with mock.patch("research.web2app.find_chrome_binary", return_value="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"), \
             mock.patch("research.web2app.subprocess.Popen", side_effect=RuntimeError("chrome failed")):
            with self.assertRaises(RuntimeError):
                w.start("https://example.com/quiz", bundle_id="web2app.example.com")
        self.assertFalse(w.state["running"])

        fake_cdp = mock.MagicMock()
        w2 = web2app.Web2AppCapturer()
        tmp_profile = tempfile.mkdtemp()
        w2._cdp = fake_cdp
        w2._tmp_dir = tmp_profile
        w2._active_sid = "s1"
        w2.state = {"running": True, "bundleId": "web2app.example.com", "sessionId": "s1", "url": "https://example.com", "currentUrl": "", "frames": 0, "shots": 0, "handoff": None, "message": "", "error": None, "startedAt": ""}
        end_st = w2.stop()
        self.assertFalse(end_st["running"])
        self.assertGreaterEqual(fake_cdp.close.call_count, 1)
        self.assertFalse(os.path.exists(tmp_profile))

    def test_04_consumables_pricing_monetization_blueprints_and_engines(self):
        self.assertEqual(appstore._price_value("9,99 €"), 9.99)
        enriched = pricing.enrich_iap({"name": "Pro", "price": "9,99 €", "trialDays": 7})
        self.assertEqual(enriched["trialDays"], 7)

        # chapters manualTags protection & empty OCR settings audit
        s_free, s_trial = _seed_app_and_sessions("com.p8.eng", "Engine Guard App")
        s_free["frames"][0]["tags"] = ["settings"]
        s_free["frames"][0]["manualTags"] = True
        s_free["frames"][0]["ocrText"] = "Welcome get started"
        capture.compute_stage_ranges(s_free)
        chapters.analyze_session(s_free)
        self.assertEqual(s_free["frames"][0]["chapterType"], "settings")

        empty_sess = {"id": "empty_t", "subState": "trial", "frames": [{"idx": 1, "t": 0.0, "tags": ["settings"], "ocrText": ""}]}
        pp = post_paywall.analyze_post_paywall_session(empty_sess)
        self.assertFalse(pp["settingsAudit"]["cleanSubscribedSettings"])

        # Pure consumable blueprint -> StoreKit & RemoteConfig + trialGuard validation + partial upsert + Mermaid %% check
        bp = blueprints.upsert_blueprint({
            "slug": "p8-credits-only",
            "name": "P8 Credits Pack",
            "competitorBundleIds": ["com.p8.eng"],
            "monetization": {
                "skus": [
                    {
                        "productId": "com.p8.credits.pack50",
                        "referenceName": "50 Credits",
                        "cycle": "consumable",
                        "price": 4.99,
                        "credits": 50,
                        "description": "50 AI credits valid for one-time generation",
                    }
                ],
                "trialGuard": {
                    "freeDailyQuota": 7,
                    "trialBonusCredits": 2,
                    "paidBonusCredits": 10,
                    "requirePaidForHighCostApi": True,
                    "hideUpgradeEntryWhenSubscribed": True,
                    "avoidProactiveTrialCancelPush": True,
                },
            },
        })
        sk = monetization.generate_storekit_config(bp)
        ok_sk, errs_sk = monetization.validate_storekit_config(sk)
        self.assertTrue(ok_sk, errs_sk)
        for p in sk.get("products", []):
            self.assertNotIn("recurringSubscriptionPeriod", p)

        # Bad StoreKit consumable checks
        bad_sk = json.loads(json.dumps(sk))
        bad_sk["products"][0]["recurringSubscriptionPeriod"] = "P1W"
        ok_bad, _ = monetization.validate_storekit_config(bad_sk)
        self.assertFalse(ok_bad)

        rc = monetization.generate_paywall_remote_config(bp)
        ok_rc, errs_rc = monetization.validate_paywall_remote_config(rc)
        self.assertTrue(ok_rc, errs_rc)
        self.assertEqual(rc["placements"], {})

        bad_rc = json.loads(json.dumps(rc))
        bad_rc["trialGuard"]["freeDailyQuota"] = True
        ok_brc, _ = monetization.validate_paywall_remote_config(bad_rc)
        self.assertFalse(ok_brc)

        # Partial monetization upsert preserves trialGuard
        bp2 = blueprints.upsert_blueprint({
            "slug": "p8-credits-only",
            "monetization": {
                "skus": [
                    {
                        "productId": "com.p8.credits.pack100",
                        "referenceName": "100 Credits",
                        "cycle": "consumable",
                        "price": 8.99,
                        "credits": 100,
                        "description": "100 AI credits pack",
                    }
                ],
            },
        })
        self.assertEqual(bp2["monetization"]["trialGuard"]["freeDailyQuota"], 7)

        res_exp = blueprints.export_blueprint_specs("p8-credits-only")
        mmd = res_exp["previews"]["stateMachine"]
        for mline in mmd.splitlines():
            sline = mline.lstrip()
            if sline.startswith("%"):
                self.assertTrue(sline.startswith("%%"), "Single-%% comment leaked: %s" % mline)

    def test_05_mcp_v22_readonly_zero_writes_and_failure_audits(self):
        self.assertEqual(mcp_server.SERVER_INFO["version"], "2.2.0")
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertFalse(any(t["name"].startswith("delete_") for t in mcp_server._TOOL_DEFS))

        s_free, s_trial = _seed_app_and_sessions("com.p8.mcp.a", "MCP App A")
        _seed_app_and_sessions("com.p8.mcp.b", "MCP App B")
        store.add_collection_item(
            store.create_collection("P8 Board")["id"],
            {"kind": "frame", "bundleId": "com.p8.mcp.a", "sessionId": s_free["id"], "frameIdx": 1},
        )
        col_id = store.list_collections(readonly=True)[0]["id"]
        blueprints.upsert_blueprint({
            "slug": "p8-mcp-bp",
            "name": "P8 MCP BP",
            "competitorBundleIds": ["com.p8.mcp.a", "com.p8.mcp.b"],
        })
        yesterday = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        past_start = (datetime.date.today() - datetime.timedelta(days=5)).strftime("%Y-%m-%d")
        store.add_trial({
            "bundleId": "com.p8.mcp.a", "appName": "MCP App A",
            "startedAt": past_start, "expiresAt": yesterday, "cancelBy": past_start, "status": "active",
        })
        # Remove any .locks created during fixture setup before read-only snapshot
        shutil.rmtree(os.path.join(self.data_dir, ".locks"), ignore_errors=True)

        def _snap_tree():
            items = set()
            for r, ds, fs in os.walk(self.data_dir):
                for x in ds + fs:
                    items.add(os.path.relpath(os.path.join(r, x), self.data_dir))
            return items

        before = _snap_tree()

        sent = []
        with mock.patch("research.mcp_server._send", side_effect=lambda obj: sent.append(obj)):
            mcp_server.handle_message({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2099-01-01"},
            })
            self.assertEqual(sent[-1]["result"]["protocolVersion"], mcp_server.SUPPORTED_VERSIONS[0])

            mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "resources/templates/list"})
            tmpl_uris = [t["uriTemplate"] for t in sent[-1]["result"]["resourceTemplates"]]
            self.assertIn("appr://blueprints/{slug}/prd.md", tmpl_uris)

            readonly_calls = [
                ("list_apps", {}),
                ("get_app_report", {"bundle_id": "com.p8.mcp.a"}),
                ("get_app_chapters", {"bundle_id": "com.p8.mcp.a"}),
                ("search_screens", {"tag": "paywall"}),
                ("compare_apps", {"bundle_ids": ["com.p8.mcp.a", "com.p8.mcp.b"]}),
                ("get_app_reviews", {"bundle_id": "com.p8.mcp.a"}),
                ("list_collections", {}),
                ("get_collection", {"collection_id": col_id}),
                ("get_pricing_analysis", {"bundle_id": "com.p8.mcp.a"}),
                ("list_store_screenshots", {}),
                ("list_publishers", {}),
                ("find_similar_screens", {"bundle_id": "com.p8.mcp.a", "session_id": s_free["id"], "idx": 1}),
                ("diff_app_sessions", {"bundle_id": "com.p8.mcp.a", "session_a": s_free["id"], "session_b": s_trial["id"]}),
                ("list_blueprints", {}),
                ("get_blueprint", {"slug": "p8-mcp-bp"}),
                ("get_paywall_anatomy", {"bundle_id": "com.p8.mcp.a"}),
                ("get_placement_matrix", {"bundle_ids": ["com.p8.mcp.a"]}),
                ("get_ux_state_machine", {"bundle_id": "com.p8.mcp.a"}),
                ("extract_design_tokens", {"bundle_id": "com.p8.mcp.a"}),
                ("check_apple_43_guard", {"blueprint_slug": "p8-mcp-bp"}),
                ("get_research_readiness", {"bundle_id": "com.p8.mcp.a"}),
                ("get_post_paywall_analysis", {"bundle_id": "com.p8.mcp.a", "free_session_id": s_free["id"], "trial_session_id": s_trial["id"]}),
                ("list_trials", {"status": "overdue"}),
            ]
            self.assertEqual(len(readonly_calls), 23)
            for req_i, (tname, targs) in enumerate(readonly_calls, start=10):
                mcp_server.handle_message({
                    "jsonrpc": "2.0", "id": req_i, "method": "tools/call",
                    "params": {"name": tname, "arguments": targs},
                })
                res = sent[-1]["result"]
                self.assertFalse(res.get("isError"), (tname, res))

            # Validate list_trials overdue & compare_apps assertions
            trials_payload = json.loads(sent[-1]["result"]["content"][0]["text"])
            self.assertEqual(trials_payload["count"], 1)
            self.assertEqual(trials_payload["filteredSummary"]["overdue"], 1)

            cmp_msg = [m for m in sent if m.get("id") == 14][0]
            cmp_data = json.loads(cmp_msg["result"]["content"][0]["text"])
            self.assertIn("semiannual", cmp_data["apps"][0]["cycles"])
            self.assertIn("consumable", cmp_data["apps"][0]["cycles"])
            self.assertIn("pricingSummary", cmp_data["apps"][0])

            # Also check resources/read read-only behavior
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 99, "method": "resources/read", "params": {"uri": "appr://blueprints/p8-mcp-bp/prd.md"}})
            self.assertIn("P8 MCP BP", sent[-1]["result"]["contents"][0]["text"])

            after = _snap_tree()
            self.assertEqual(before, after, "Read-only MCP created files: %s" % sorted(after - before))

            # Non-dict arguments, bad compare_apps dedup, invalid list_trials status
            mcp_server.handle_message({"jsonrpc": "2.0", "id": 100, "method": "tools/call", "params": {"name": "list_apps", "arguments": ["bad"]}})
            self.assertTrue(sent[-1]["result"]["isError"])

            mcp_server.handle_message({"jsonrpc": "2.0", "id": 101, "method": "tools/call", "params": {"name": "compare_apps", "arguments": {"bundle_ids": ["com.p8.mcp.a", "com.p8.mcp.a"]}}})
            self.assertTrue(sent[-1]["result"]["isError"])

            mcp_server.handle_message({"jsonrpc": "2.0", "id": 102, "method": "tools/call", "params": {"name": "list_trials", "arguments": {"status": "bogus"}}})
            self.assertTrue(sent[-1]["result"]["isError"])

            # Failure paths across ALL 6 write tools -> all log ok=false in mcp_audit.jsonl
            write_fail_calls = [
                ("save_teardown", {"bundle_id": "com.p8.mcp.a", "teardown": {"invalidKey": "x"}}),
                ("annotate_screen", {"bundle_id": "com.p8.mcp.a", "session_id": s_free["id"], "idx": "abc"}),
                ("add_to_collection", {"collection_id": col_id, "kind": "chapter", "bundle_id": "com.p8.mcp.a", "session_id": s_free["id"], "chapter_id": "ch_missing"}),
                ("upsert_blueprint", {"blueprint": "not-a-dict"}),
                ("export_blueprint_specs", {"slug": "missing-bp"}),
                ("record_trial", {"bundle_id": "com.p8.mcp.a", "trial_days": "not-an-int"}),
            ]
            for req_i, (tname, targs) in enumerate(write_fail_calls, start=200):
                mcp_server.handle_message({
                    "jsonrpc": "2.0", "id": req_i, "method": "tools/call",
                    "params": {"name": tname, "arguments": targs},
                })
                self.assertTrue(sent[-1]["result"]["isError"], tname)

        with open(store.mcp_audit_path(), encoding="utf-8") as af:
            audit_lines = [json.loads(ln) for ln in af.read().splitlines() if ln.strip()]
        self.assertEqual(len(audit_lines), 6)
        self.assertEqual([r["tool"] for r in audit_lines], [x[0] for x in write_fail_calls])
        self.assertTrue(all(r["ok"] is False for r in audit_lines))


if __name__ == "__main__":
    unittest.main()
