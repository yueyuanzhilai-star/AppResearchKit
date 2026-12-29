"""P9 端到端测试：App Store 能力升级（18国/智能解析/周期修正/版本节奏/HTML serialized-server-data/多国评论缓存/并发批量）与排版 UI 静态合约。"""
import contextlib
import gzip
import http.client
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock

from research import appstore, mcp_server, pricing, server, store


def _call_mcp(method, params=None, req_id=1):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        mcp_server.handle_message({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {},
        })
    raw = buf.getvalue().strip().splitlines()
    return json.loads(raw[-1]) if raw else {}


def _snapshot_tree(root_dir):
    out = {}
    if not os.path.isdir(root_dir):
        return out
    for cur, dirs, files in os.walk(root_dir):
        dirs.sort()
        for fn in sorted(files):
            fp = os.path.join(cur, fn)
            rel = os.path.relpath(fp, root_dir)
            st = os.stat(fp)
            out[rel] = (st.st_size, st.st_mtime_ns)
    return out


class TestP9AppstoreAndUi(unittest.TestCase):
    def setUp(self):
        self._orig_data_dir = store.DATA_DIR
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = os.path.join(self._tmp.name, "data")
        os.makedirs(self.data_dir, exist_ok=True)
        store.set_data_dir(self.data_dir)

    def tearDown(self):
        store.set_data_dir(self._orig_data_dir)
        self._tmp.cleanup()

    def test_01_store_input_parser_price_and_cycle_inference(self):
        # 1) 链接 / ID / Bundle ID / 开发者 / 文件名排除
        p_ios = appstore.parse_store_input("https://apps.apple.com/jp/app/foo-ai/id123456789?l=en")
        self.assertEqual(p_ios["kind"], "track")
        self.assertEqual(p_ios["trackId"], "123456789")
        self.assertEqual(p_ios["country"], "jp")
        self.assertIsNone(p_ios["platform"])

        p_mac = appstore.parse_store_input("https://apps.apple.com/us/app/mac-tool/id987654321?mt=12")
        self.assertEqual(p_mac["kind"], "track")
        self.assertEqual(p_mac["trackId"], "987654321")
        self.assertEqual(p_mac["country"], "us")
        self.assertEqual(p_mac["platform"], "mac")

        p_dev = appstore.parse_store_input("https://apps.apple.com/us/developer/acme/id555666777")
        self.assertEqual(p_dev["kind"], "developer")
        self.assertEqual(p_dev["developerId"], "555666777")
        self.assertEqual(p_dev["country"], "us")

        for raw_tid in ("id123456", "123456"):
            pt = appstore.parse_store_input(raw_tid)
            self.assertEqual(pt["kind"], "track")
            self.assertEqual(pt["trackId"], "123456")

        pb = appstore.parse_store_input("com.example.demo")
        self.assertEqual(pb["kind"], "bundle")
        self.assertEqual(pb["bundleId"], "com.example.demo")

        self.assertEqual(appstore.parse_store_input("report.pdf")["kind"], "query")
        self.assertEqual(appstore.parse_store_input("AI Photo Editor")["kind"], "query")

        # 2) NBSP 清理与欧式/多币种价格解析
        self.assertEqual(appstore._clean_price_str("$\xa09.99\n"), "$ 9.99")
        self.assertAlmostEqual(appstore._price_value("1.299,00\xa0€"), 1299.0, places=2)
        self.assertAlmostEqual(appstore._price_value("9,99 €"), 9.99, places=2)
        self.assertAlmostEqual(appstore._price_value("¥68"), 68.0, places=2)
        self.assertAlmostEqual(appstore._price_value("NT$1,290"), 1290.0, places=2)
        self.assertAlmostEqual(appstore._price_value("$9.99"), 9.99, places=2)
        self.assertIsNone(appstore._price_value("Free"))

        # 3) 多语言周期与真实历史 misclassified SKU 修复
        self.assertEqual(appstore.infer_cycle("VIP Access", "car_life_150"), "lifetime")
        self.assertEqual(appstore.infer_cycle("Pro", "com.livetranslator.lf"), "lifetime")
        self.assertEqual(appstore.infer_cycle("Unlock Full", "demoapp_1999_onetime"), "lifetime")
        self.assertEqual(appstore.infer_cycle("Monthly Pro", "sub_monthly_notrial"), "monthly")
        self.assertEqual(appstore.infer_cycle("年会员"), "annual")
        self.assertEqual(appstore.infer_cycle("月度会员"), "monthly")
        self.assertEqual(appstore.infer_cycle("週額プラン"), "weekly")
        self.assertEqual(appstore.infer_cycle("Pro 终身"), "lifetime")
        self.assertEqual(appstore.infer_cycle("Abonnement mensuel"), "monthly")
        self.assertEqual(appstore.infer_cycle("Jährlich Pro"), "annual")
        self.assertEqual(appstore.infer_cycle("100 Credits"), "consumable")
        self.assertEqual(appstore.infer_cycle("500 Coins"), "consumable")
        self.assertEqual(appstore.infer_cycle("Pro Monthly + 100 Credits"), "monthly")

    def test_02_version_cadence_diff_rating_history_and_html_iap(self):
        # 1) 版本历史迭代节奏统计
        vh = [
            {"version": "2.3.0", "date": "2026-12-10", "notes": "fix"},
            {"version": "2.2.0", "date": "2026-11-30", "notes": "feat"},
            {"version": "2.1.0", "date": "2026-11-20", "notes": "init"},
        ]
        cadence = appstore.analyze_version_history(vh, release_date="2026-01-01", updated_date="2026-12-10")
        self.assertEqual(cadence["versionCount"], 3)
        self.assertAlmostEqual(cadence["avgIntervalDays"], 10.0, places=1)
        self.assertGreaterEqual(cadence["updatesLast90d"], 1)
        self.assertGreaterEqual(cadence["updatesLast365d"], 1)
        self.assertTrue(cadence["cadenceLabel"])

        # 2) 快照 Diff（改名 / 基础价 / IAP 改名 / 新增 / 调价 / 评分波动）
        prev_snap = {
            "country": "us",
            "name": "OldApp",
            "version": "1.0.0",
            "formattedPrice": "Free",
            "rating": 4.2,
            "ratingCount": 120,
            "iaps": [
                {"name": "Pro Weekly", "price": "$4.99", "priceValue": 4.99, "offerName": "sku_w", "cycle": "weekly"},
            ],
        }
        cur_snap = {
            "country": "us",
            "name": "NewApp",
            "version": "1.1.0",
            "formattedPrice": "$1.99",
            "rating": 4.6,
            "ratingCount": 180,
            "iaps": [
                {"name": "Pro Weekly Plus", "price": "$5.99", "priceValue": 5.99, "offerName": "sku_w", "cycle": "weekly"},
                {"name": "Annual VIP", "price": "$39.99", "priceValue": 39.99, "offerName": "sku_y", "cycle": "annual"},
            ],
        }
        changes = appstore.diff_store_snapshot(prev_snap, cur_snap)
        types = {c["type"] for c in changes}
        self.assertTrue({"name_changed", "base_price_changed", "iap_renamed", "iap_price_changed", "iap_added", "rating_changed"}.issubset(types))

        # 3) ratingHistory 按 (date, country) 去重与 60 条上限
        rhist = []
        for day_idx in range(65):
            dt_str = "2026-%02d-%02dT10:00:00" % (10 + day_idx // 28, (day_idx % 28) + 1)
            rhist = appstore._append_rating_history(rhist, {
                "country": "us",
                "fetchedAt": dt_str,
                "rating": 4.5,
                "ratingCount": 100 + day_idx,
                "version": "1.0",
                "iaps": [],
            })
        # 同日同区覆盖去重
        rhist = appstore._append_rating_history(rhist, {
            "country": "us",
            "fetchedAt": rhist[0]["date"] + "T23:59:00",
            "rating": 4.8,
            "ratingCount": 999,
            "version": "1.1",
            "iaps": [],
        })
        self.assertLessEqual(len(rhist), 60)
        self.assertEqual(rhist[0]["rating"], 4.8)

        # 4) serialized-server-data HTML IAP 提取 & TodayPage 过滤
        prod_payload = {
            "data": [{
                "data": {
                    "$kind": "ShelfBasedProductPage",
                    "shelfMapping": {
                        "inAppPurchases": {
                            "items": [
                                {"title": "Weekly Pro", "priceFormatted": "$4.99", "offerName": "com.x.weekly"},
                                {"title": "Lifetime Unlock", "price": "$49.99", "productId": "com.x.lf"},
                            ]
                        }
                    },
                }
            }]
        }
        prod_html = '<html><script id="serialized-server-data">%s</script></html>' % json.dumps(prod_payload)
        today_html = '<html><script id="serialized-server-data">%s</script></html>' % json.dumps({
            "data": [{"data": {"$kind": "TodayPage", "shelfMapping": {"inAppPurchases": {"items": [{"title": "Weekly", "price": "$1.99"}]}}}}]
        })
        with mock.patch("research.appstore._get", return_value=prod_html.encode("utf-8")):
            parsed_iaps = appstore.fetch_iaps_html("123456", "us")
        self.assertEqual(len(parsed_iaps), 2)
        self.assertEqual(parsed_iaps[0]["cycle"], "weekly")
        self.assertEqual(parsed_iaps[1]["cycle"], "lifetime")

        with mock.patch("research.appstore._get", return_value=today_html.encode("utf-8")):
            self.assertEqual(appstore.fetch_iaps_html("123456", "us"), [])

        # 5) _get gzip 解压与 503 重试退避
        class _GzipResp:
            def __init__(self, payload):
                self.headers = {"Content-Encoding": "gzip"}
                self._payload = payload

            def read(self):
                return gzip.compress(self._payload)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        calls = {"n": 0}

        def _fake_urlopen(req, timeout=20):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError(req.full_url, 503, "Busy", {"Retry-After": "0.1"}, None)
            return _GzipResp(b'{"ok":true}')

        with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen), \
             mock.patch("research.appstore.time.sleep") as m_sleep:
            raw_bytes = appstore._get("https://example.com/api", retries=2)
        self.assertEqual(raw_bytes, b'{"ok":true}')
        self.assertEqual(calls["n"], 2)
        m_sleep.assert_called_once()

    def test_03_multi_country_reviews_and_batch_import(self):
        bid = "com.p9.reviews"
        store.save_app({"bundleId": bid, "trackId": "111", "name": "Demo App", "storeCountry": "us", "iaps": []})

        us_rev = {
            "country": "us",
            "fetchedAt": "2026-12-16T10:00:00",
            "count": 1,
            "summary": {"total": 1, "avgRating": 5.0, "dist": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 1}, "pains": []},
            "items": [{"id": "r1", "rating": 5, "title": "Great", "content": "Fast", "pains": []}],
        }
        jp_rev = {
            "country": "jp",
            "fetchedAt": "2026-12-16T11:00:00",
            "count": 1,
            "summary": {"total": 1, "avgRating": 2.0, "dist": {"1": 0, "2": 1, "3": 0, "4": 0, "5": 0}, "pains": []},
            "items": [{"id": "r2", "rating": 2, "title": "高い", "content": "高い", "pains": ["price"]}],
        }
        store.save_reviews(bid, us_rev)
        store.save_reviews(bid, jp_rev)
        self.assertEqual(store.list_review_countries(bid), ["jp", "us"])

        got_us = store.get_reviews(bid, country="us")
        self.assertEqual(got_us["country"], "us")
        self.assertEqual(got_us["cachedCountries"], ["jp", "us"])
        self.assertEqual(got_us["items"][0]["id"], "r1")
        got_latest = store.get_reviews(bid)
        self.assertEqual(got_latest["country"], "jp")
        self.assertIn("us", got_latest["byCountry"])

        # fetch_reviews sort_by 透传与非法值回落
        seen_urls = []
        rss_json = json.dumps({"feed": {"entry": [{"id": {"label": "x1"}, "im:rating": {"label": "5"}, "title": {"label": "ok"}, "content": {"label": "good"}}]}}).encode("utf-8")

        def _fake_rev_get(url, timeout=12):
            seen_urls.append(url)
            return rss_json

        with mock.patch("research.appstore._get", side_effect=_fake_rev_get):
            appstore.fetch_reviews("111", country="us", max_pages=1, sort_by="mosthelpful")
            appstore.fetch_reviews("111", country="us", max_pages=1, sort_by="invalid_mode")
        self.assertIn("sortby=mosthelpful", seen_urls[0])
        self.assertIn("sortby=mostrecent", seen_urls[1])

        # batch_import_apps 跳过已存在 vs 强制刷新 & 无效关键词拒收
        def _fake_build(bundle_id=None, track_id=None, countries=None, platform=None, **kw):
            c = (countries or ["us"])[0]
            res_bid = bundle_id or ("com.p9.id%s" % track_id)
            app_obj = {
                "bundleId": res_bid,
                "trackId": str(track_id or "111"),
                "name": "Built " + res_bid,
                "storeCountry": c,
                "iaps": [{"name": "Weekly", "price": "$4.99", "priceValue": 4.99, "cycle": "weekly"}],
                "inStore": True,
            }
            store.save_app(app_obj)
            return app_obj

        with mock.patch("research.appstore.build_app", side_effect=_fake_build):
            rep1 = appstore.batch_import_apps(
                "com.p9.reviews\nhttps://apps.apple.com/jp/app/x/id222222\nnot a valid id",
                default_country="us",
                refresh_existing=False,
            )
            self.assertEqual(len(rep1["skipped"]), 1)
            self.assertEqual(len(rep1["imported"]), 1)
            self.assertEqual(rep1["imported"][0]["storeCountry"], "jp")
            self.assertEqual(len(rep1["failed"]), 1)

            rep2 = appstore.batch_import_apps(["com.p9.reviews"], refresh_existing=True)
            self.assertEqual(len(rep2["updated"]), 1)

        # fetch_multi_country_snapshots 并发补齐多区快照
        store.save_app({
            "bundleId": bid,
            "trackId": "111",
            "name": "Demo App",
            "storeCountry": "us",
            "iaps": [],
            "storeSnapshots": {"us": {"country": "us", "version": "1.0", "iaps": []}},
        })

        def _fake_lookup(bundle_id=None, track_id=None, countries=None, platform=None, strict=True):
            cc = countries[0]
            return ({
                "trackId": 111,
                "bundleId": bid,
                "trackName": "Demo " + cc.upper(),
                "currency": "JPY" if cc == "jp" else "GBP",
                "formattedPrice": "Free",
                "averageUserRating": 4.6,
                "userRatingCount": 200,
                "version": "2.0",
            }, cc)

        def _fake_sf(tid, cc):
            return {
                "subtitle": "Sub " + cc,
                "promotionalText": "",
                "iaps": [{"name": "Pro", "price": "¥900" if cc == "jp" else "£6.99", "priceValue": 900.0 if cc == "jp" else 6.99, "offerName": "p1", "cycle": "monthly"}],
            }

        with mock.patch("research.appstore.lookup", side_effect=_fake_lookup), \
             mock.patch("research.appstore.fetch_storefront_detail", side_effect=_fake_sf):
            updated_app, rep_mc = appstore.fetch_multi_country_snapshots(bid, countries=["us", "jp", "gb"], refresh=False)
        self.assertEqual(rep_mc["skipped"], ["us"])
        self.assertEqual(sorted(rep_mc["fetched"]), ["gb", "jp"])
        self.assertIn("jp", updated_app["storeSnapshots"])
        self.assertIn("gb", updated_app["storeSnapshots"])
        self.assertGreaterEqual(len(updated_app.get("ratingHistory") or []), 2)

    def test_04_http_p9_endpoints_and_static_assets(self):
        bid = "com.p9.http"
        store.save_app({
            "bundleId": bid,
            "trackId": "888111",
            "name": "HTTP Test App",
            "storeCountry": "us",
            "inStore": True,
            "iaps": [],
        })
        store.save_reviews(bid, {
            "country": "jp",
            "fetchedAt": "2026-12-16T09:00:00",
            "count": 1,
            "summary": {"total": 1, "avgRating": 4.0, "dist": {"1": 0, "2": 0, "3": 0, "4": 1, "5": 0}, "pains": []},
            "items": [{"id": "j1", "rating": 4, "title": "良い", "content": "便利", "pains": []}],
        })

        srv = server.ReusableHTTPServer(("127.0.0.1", 0), server.Handler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()

        def _req(method, path, payload=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                hdrs = {}
                body = None
                if payload is not None:
                    hdrs["Content-Type"] = "application/json"
                    body = json.dumps(payload).encode("utf-8")
                conn.request(method, path, body=body, headers=hdrs)
                resp = conn.getresponse()
                raw = resp.read()
                return resp.status, raw
            finally:
                conn.close()

        try:
            # GET /api/meta
            st, raw = _req("GET", "/api/meta")
            self.assertEqual(st, 200)
            meta = json.loads(raw.decode("utf-8"))
            self.assertEqual(len(meta["storeCountries"]), 18)

            # GET /api/search -> inLibrary 标记
            mock_hits = [
                {"trackId": "888111", "bundleId": bid, "name": "HTTP Test App", "country": "us", "platform": "ios"},
                {"trackId": "999222", "bundleId": "com.other.app", "name": "Other App", "country": "us", "platform": "ios"},
            ]
            with mock.patch("research.appstore.search", return_value=mock_hits):
                st, raw = _req("GET", "/api/search?q=demo&country=us")
            self.assertEqual(st, 200)
            res = json.loads(raw.decode("utf-8"))["results"]
            self.assertTrue(res[0]["inLibrary"])
            self.assertFalse(res[1]["inLibrary"])

            # POST /api/apps 智能链接解析
            with mock.patch("research.appstore.build_app", return_value={"bundleId": "com.new.p9", "trackId": "999000", "name": "New P9"}) as m_build:
                st, raw = _req("POST", "/api/apps", {"input": "https://apps.apple.com/us/app/new-p9/id999000"})
            self.assertEqual(st, 200)
            self.assertEqual(m_build.call_args.kwargs["track_id"], "999000")
            self.assertEqual(m_build.call_args.kwargs["countries"][0], "us")

            # POST /api/apps/batch-import 参数校验与正常调用
            st, _ = _req("POST", "/api/apps/batch-import", {"text": "   "})
            self.assertEqual(st, 400)
            with mock.patch("research.appstore.batch_import_apps", return_value={
                "imported": [{"bundleId": "com.b1", "name": "B1"}],
                "updated": [],
                "skipped": [],
                "failed": [],
            }):
                st, raw = _req("POST", "/api/apps/batch-import", {"text": "id999000", "country": "us"})
            self.assertEqual(st, 200)
            batch_res = json.loads(raw.decode("utf-8"))
            self.assertEqual(len(batch_res["imported"]), 1)
            self.assertIn("apps", batch_res)

            # POST /api/apps/refresh-all 并发返回值字段
            with mock.patch("research.appstore.build_app", return_value=store.get_app(bid)):
                st, raw = _req("POST", "/api/apps/refresh-all", {})
            self.assertEqual(st, 200)
            ref_res = json.loads(raw.decode("utf-8"))
            self.assertEqual(ref_res["updated"], 1)
            self.assertEqual(ref_res["unchanged"], 1)
            self.assertEqual(ref_res["failed"], [])
            self.assertIn("changedApps", ref_res)
            self.assertIn("apps", ref_res)

            # GET /api/apps/<bid>/reviews?country=jp & POST /reviews/fetch sortBy
            st, raw = _req("GET", "/api/apps/%s/reviews?country=jp" % bid)
            self.assertEqual(st, 200)
            rv = json.loads(raw.decode("utf-8"))
            self.assertEqual(rv["reviews"]["country"], "jp")
            self.assertEqual(rv["cachedCountries"], ["jp"])

            with mock.patch("research.appstore.fetch_reviews", return_value={
                "country": "gb",
                "fetchedAt": "2026-12-16T12:00:00",
                "count": 0,
                "summary": {"total": 0, "avgRating": None, "dist": {}, "pains": []},
                "items": [],
            }) as m_fr:
                st, raw = _req("POST", "/api/apps/%s/reviews/fetch" % bid, {"country": "gb", "pages": 1, "sortBy": "mosthelpful"})
            self.assertEqual(st, 200)
            self.assertEqual(m_fr.call_args.kwargs["sort_by"], "mosthelpful")
            rv_post = json.loads(raw.decode("utf-8"))
            self.assertEqual(rv_post["cachedCountries"], ["gb", "jp"])

            # 静态前端关键节点与样式校验
            st, html_raw = _req("GET", "/")
            self.assertEqual(st, 200)
            self.assertIn('id="storeAddModal"', html_raw.decode("utf-8"))

            st, css_raw = _req("GET", "/style.css")
            self.assertEqual(st, 200)
            css_txt = css_raw.decode("utf-8")
            self.assertIn(".store-facts-bar", css_txt)
            self.assertIn(".cap-store-box", css_txt)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2)

    def test_05_mcp_v22_enrichment_and_readonly_zero_writes(self):
        bid = "com.p9.mcp"
        cadence = appstore.analyze_version_history([
            {"version": "3.1", "date": "2026-12-10"},
            {"version": "3.0", "date": "2026-12-01"},
        ])
        store.save_app({
            "bundleId": bid,
            "trackId": "777666",
            "name": "MCP P9 App",
            "storeCountry": "us",
            "websiteUrl": "https://example.com",
            "privacyPolicyUrl": "https://example.com/privacy",
            "supportUrl": "https://example.com/support",
            "deviceFamilies": ["iPhone", "iPad"],
            "categoryChart": {"category": "Productivity", "rank": 12},
            "ipadScreenshots": ["https://example.com/ipad1.png"],
            "previewVideos": [{"previewUrl": "https://example.com/p.mp4", "posterUrl": "https://example.com/p.jpg"}],
            "ratingHistory": [{"date": "2026-12-10", "country": "us", "rating": 4.8, "ratingCount": 500}],
            "releaseCadence": cadence,
            "iaps": [{"name": "Annual", "price": "$29.99", "priceValue": 29.99, "cycle": "annual"}],
        })
        store.save_reviews(bid, {
            "country": "us",
            "fetchedAt": "2026-12-16T08:00:00",
            "count": 1,
            "summary": {"total": 1, "avgRating": 5.0, "dist": {"5": 1}, "pains": []},
            "items": [{"id": "m1", "rating": 5, "title": "Nice", "content": "Clean UI", "pains": []}],
        })

        init_res = _call_mcp("initialize", {"protocolVersion": "2024-11-05"}, req_id=1)["result"]
        self.assertEqual(init_res["serverInfo"]["version"], "2.2.0")

        tools = _call_mcp("tools/list", {}, req_id=2)["result"]["tools"]
        names = [t["name"] for t in tools]
        self.assertEqual(len(names), 29)
        self.assertFalse(any(n.startswith("delete_") for n in names))

        shutil.rmtree(os.path.join(self.data_dir, ".locks"), ignore_errors=True)
        before = _snapshot_tree(self.data_dir)

        apps_resp = json.loads(_call_mcp("tools/call", {"name": "list_apps", "arguments": {}}, req_id=3)["result"]["content"][0]["text"])
        row = next(x for x in apps_resp["apps"] if x["bundleId"] == bid)
        self.assertEqual(row["deviceFamilies"], ["iPhone", "iPad"])
        self.assertEqual(row["websiteUrl"], "https://example.com")
        self.assertEqual(row["ipadScreenshotCount"], 1)
        self.assertEqual(row["previewVideoCount"], 1)
        self.assertEqual(row["ratingHistoryCount"], 1)
        self.assertEqual(row["releaseCadence"]["versionCount"], 2)

        rep_resp = json.loads(_call_mcp("tools/call", {"name": "get_app_report", "arguments": {"bundle_id": bid}}, req_id=4)["result"]["content"][0]["text"])
        self.assertEqual(rep_resp["deviceFamilies"], ["iPhone", "iPad"])
        self.assertEqual(rep_resp["privacyPolicyUrl"], "https://example.com/privacy")
        self.assertEqual(rep_resp["categoryChart"]["rank"], 12)

        rev_resp = json.loads(_call_mcp("tools/call", {"name": "get_app_reviews", "arguments": {"bundle_id": bid}}, req_id=5)["result"]["content"][0]["text"])
        self.assertTrue(rev_resp["cached"])
        self.assertEqual(rev_resp["count"], 1)

        after = _snapshot_tree(self.data_dir)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
