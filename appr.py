#!/usr/bin/env python3
"""App 拆解库 命令行入口。

用法：
  ./appr serve                         启动本地网页（默认 http://127.0.0.1:8765）
  ./appr devices                       查看已连接的 iPhone
  ./appr apps                          列出手机上安装的 App
  ./appr add <bundleId|App ID|关键词>  把 App 加入资料库（抓取 App Store 信息与内购价格）
  ./appr capture <bundleId> [-n 名称] [--launch]   命令行采集，Ctrl+C 结束
"""
import argparse
import json
import sys
import time

from research import appstore, blueprints, capture, design_guard, device, legacy_import, post_paywall, store, ux_reverse, watch_inbox
from research.capture import capturer


def _udid(args):
    if getattr(args, "udid", None):
        return args.udid
    d = device.default_device()
    if not d:
        sys.exit("没有已连接的 iPhone（请确认已配对、已开启开发者模式，且与 Mac 在同一网络或已插线）")
    return d["udid"]


def main():
    ap = argparse.ArgumentParser(description="App 拆解库")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    sub.add_parser("devices")
    a = sub.add_parser("apps")
    a.add_argument("--udid")
    a = sub.add_parser("add")
    a.add_argument("target")
    a.add_argument("--country", default=None)
    c = sub.add_parser("capture")
    c.add_argument("bundle_id")
    c.add_argument("-n", "--name", default="")
    c.add_argument("--launch", action="store_true", help="先重启目标 App 再开始采集")
    c.add_argument("--sensitivity", type=float, default=0.02, help="换页判定阈值，越小越敏感（默认 0.02）")
    c.add_argument("--udid")
    c.add_argument("--sub-state", choices=["free", "trial", "paid"], default="free", help="订阅状态（默认 free）")
    c.add_argument("--paired-session", default="", help="可选：配对的未订阅/源流程 ID")
    sub.add_parser("mcp", help="以 Stdio 模式启动本地 MCP Server v2.2.0（供 Claude / Cursor / MCP 客户端接入）")
    il = sub.add_parser("import-legacy", help="只读幂等迁入旧拆解库 (AppFlowResearch)")
    il.add_argument("--dir", default=None, help="旧库目录（默认 ~/Library/Application Support/AppFlowResearch）")
    il.add_argument("--offline", action="store_true", help="离线建档，不连 App Store 拉取缺失元数据")
    il.add_argument("--ocr-boxes", action="store_true", help="为每帧同步回填 ocrBoxes 坐标框")
    il.add_argument("--limit", type=int, default=None, help="最多迁入前 N 条 study")
    ro = sub.add_parser("reocr", help="对已入库 App 补跑离线 OCR 与 ocrBoxes 坐标框")
    ro.add_argument("target", nargs="?", default="--all", help="指定 bundleId 或 --all")
    ro.add_argument("--all", action="store_true", dest="all_apps", help="对全库所有 App 执行补跑")
    ro.add_argument("--boxes", action="store_true", help="强制补全缺少 ocrBoxes 的帧")
    ii = sub.add_parser("ingest-inbox", help="手动扫描 AirDrop 录屏收件箱并触发拆解")
    ii.add_argument("--dir", default=None, help="覆盖收件箱目录")
    ii.add_argument("--bundle-id", default=None, help="强制把扫描到的视频归属到指定 bundleId")
    ii.add_argument("--sub-state", choices=["free", "trial", "paid", ""], default="", help="可选：覆盖订阅状态 (free/trial/paid)")
    ii.add_argument("--paired-session", default="", help="可选：指定配对的未订阅/源流程 ID")
    be = sub.add_parser("blueprint-export", help="导出并校验指定立项蓝图的 9 件套 specs/")
    be.add_argument("slug", help="蓝图 slug")
    be.add_argument("--sync-repo", default=None, help="可选：安全同步至 ~/repos/<safe_slug>/specs/")
    ua = sub.add_parser("ux-analyze", help="运行交互路由状态机、Quiz 决策树与微帧延迟反推")
    ua.add_argument("bundle_id", help="应用 Bundle ID")
    ua.add_argument("--session-id", default=None, help="可选：指定流程 ID")
    ua.add_argument("--deep", action="store_true", help="对原视频进行 5fps 局部窗口精测并缓存")
    g4 = sub.add_parser("guard-43", help="运行 Apple 4.3 视觉防撞脸门禁（传蓝图 slug 或本地图片路径）")
    g4.add_argument("target", help="蓝图 slug 或本地截图路径")
    g4.add_argument("--limit", type=int, default=5, help="返回最相似竞品数量")
    rd = sub.add_parser("readiness", help="检查 App / 立项蓝图 / 全库的调研完备度与待取消试用预警")
    rd.add_argument("target", nargs="?", default="--all", help="bundleId、蓝图 slug 或 --all")
    rd.add_argument("--all", action="store_true", dest="all_apps", help="评估全库所有应用")
    fvt = sub.add_parser("free-vs-trial", help="对比指定 App 未订阅态与已订阅试用态的解锁及体验差异")
    fvt.add_argument("bundle_id", help="应用 Bundle ID")
    fvt.add_argument("--free", default=None, help="可选：基准 Free 流程 ID")
    fvt.add_argument("--trial", default=None, help="可选：目标 Trial/Paid 流程 ID")
    args = ap.parse_args()

    try:
        if args.cmd == "serve" or args.cmd is None:
            from research.server import serve
            serve(getattr(args, "host", "127.0.0.1"), getattr(args, "port", 8765))
        elif args.cmd == "mcp":
            from research.mcp_server import serve_stdio
            serve_stdio()
        elif args.cmd == "import-legacy":
            rep = legacy_import.import_legacy_studies(
                legacy_dir=args.dir,
                offline=bool(args.offline),
                run_ocr_boxes_backfill=bool(args.ocr_boxes),
                limit=args.limit,
            )
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        elif args.cmd == "reocr":
            if args.all_apps or args.target == "--all":
                bids = store.list_app_ids()
            else:
                if not store.get_app(args.target):
                    raise LookupError("资料库中不存在 App: %s" % args.target)
                bids = [args.target]
            total = 0
            for bid in bids:
                total += capture.reocr_app(bid, auto_tag=True, force_boxes=bool(args.boxes))
            print(json.dumps({"apps": len(bids), "updatedFrames": total}, ensure_ascii=False, indent=2))
        elif args.cmd == "ingest-inbox":
            rep = watch_inbox.scan_once(
                inbox_path=args.dir,
                force_bundle_id=args.bundle_id,
                check_stability=False,
                sub_state=args.sub_state,
                paired_session_id=args.paired_session,
            )
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        elif args.cmd == "blueprint-export":
            res = blueprints.export_blueprint_specs(args.slug, sync_to_repo_slug=args.sync_repo)
            print(json.dumps({"export": res["export"], "validation": res["validation"]}, ensure_ascii=False, indent=2))
        elif args.cmd == "ux-analyze":
            if not store.get_app(args.bundle_id):
                raise LookupError("资料库中不存在 App: %s" % args.bundle_id)
            sessions = store.list_sessions(args.bundle_id)
            if args.session_id:
                sessions = [s for s in sessions if s.get("id") == args.session_id]
                if not sessions:
                    raise LookupError("未找到会话: %s" % args.session_id)
            results = [
                ux_reverse.analyze_session_ux(args.bundle_id, s, deep_video=bool(args.deep), persist=bool(args.deep))
                for s in sessions
            ]
            print(json.dumps({
                "bundleId": args.bundle_id,
                "summary": ux_reverse.aggregate_app_ux(args.bundle_id),
                "sessions": results,
            }, ensure_ascii=False, indent=2))
        elif args.cmd == "guard-43":
            import os as _os
            if _os.path.isfile(_os.path.expanduser(args.target)):
                rep = design_guard.audit_43_visual_similarity(image_path=args.target, limit=args.limit)
            else:
                rep = design_guard.audit_43_visual_similarity(blueprint_slug=args.target, limit=args.limit)
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        elif args.cmd == "readiness":
            tgt = (args.target or "--all").strip()
            if getattr(args, "all_apps", False) or tgt == "--all":
                all_bids = store.list_app_ids()
                all_trials = store.list_trials()
                apps_rd = [post_paywall.evaluate_app_readiness(b, trials=all_trials) for b in all_bids]
                print(json.dumps({
                    "totalApps": len(apps_rd),
                    "trialCoveredCount": sum(1 for x in apps_rd if x["hasTrialSession"]),
                    "missingTrialBundleIds": [x["bundleId"] for x in apps_rd if not x["hasTrialSession"]],
                    "urgentTrials": [t for t in all_trials if t.get("urgency") in ("overdue", "urgent")],
                    "apps": apps_rd,
                }, ensure_ascii=False, indent=2))
            elif blueprints.get_blueprint(tgt):
                print(json.dumps(post_paywall.evaluate_blueprint_readiness(tgt), ensure_ascii=False, indent=2))
            else:
                print(json.dumps(post_paywall.evaluate_app_readiness(tgt), ensure_ascii=False, indent=2))
        elif args.cmd == "free-vs-trial":
            print(json.dumps(post_paywall.compare_free_vs_trial(
                args.bundle_id, free_session=args.free, trial_session=args.trial
            ), ensure_ascii=False, indent=2))
        elif args.cmd == "devices":
            print(json.dumps(device.list_devices(), ensure_ascii=False, indent=2))
        elif args.cmd == "apps":
            for x in device.list_apps_for(_udid(args)):
                print("%-40s %s" % (x["bundleId"], x["name"]))
        elif args.cmd == "add":
            t = args.target
            parsed = appstore.parse_store_input(t)
            c = args.country or parsed.get("country")
            countries = [c] + appstore.DEFAULT_COUNTRIES if c else None
            plat = parsed.get("platform")
            if parsed["kind"] == "track":
                app = appstore.build_app(track_id=parsed["trackId"], countries=countries, platform=plat)
            elif parsed["kind"] == "bundle":
                app = appstore.build_app(bundle_id=parsed["bundleId"], countries=countries, platform=plat)
            elif parsed["kind"] == "developer":
                pf = appstore.fetch_developer_portfolio(parsed["developerId"], country=c or "us")
                print("开发者「%s」共 %d 款应用：" % (pf.get("developer"), len(pf.get("apps") or [])))
                for x in (pf.get("apps") or [])[:20]:
                    print("  %-12s %-40s %s" % (x.get("trackId"), x.get("bundleId"), x.get("name")))
                return
            else:
                res = appstore.search(t, c or "cn")
                if not res:
                    sys.exit("没有搜索到：%s" % t)
                app = appstore.build_app(track_id=res[0]["trackId"], countries=countries)
            print("已加入：%s（%s） 分类=%s 评分=%s/%s 内购项=%d" % (
                app["name"], app["bundleId"], app.get("category"), app.get("rating"),
                app.get("ratingCount"), len(app.get("iaps") or [])))
        elif args.cmd == "capture":
            udid = _udid(args)
            if args.paired_session and not store.get_session(args.bundle_id, args.paired_session):
                raise LookupError("配对会话不存在: %s" % args.paired_session)
            if not store.get_app(args.bundle_id):
                appstore.build_app(bundle_id=args.bundle_id)
            sess = capturer.start(args.bundle_id, udid, name=args.name, launch=args.launch,
                                  sensitivity=args.sensitivity, sub_state=args.sub_state,
                                  paired_session_id=args.paired_session)
            print("开始采集 → 会话 %s，按 Ctrl+C 结束" % sess["id"])
            last = -1
            try:
                while capturer.state["running"]:
                    st = capturer.state
                    if st["frames"] != last:
                        last = st["frames"]
                        print("  已保存 %d 个页面（截图 %d 次）%s" % (st["frames"], st["shots"],
                                                             " ⚠ " + st["error"] if st["error"] else ""))
                    time.sleep(0.5)
            except KeyboardInterrupt:
                pass
            st_end = capturer.stop()
            print("完成，共 %d 个页面" % st_end["frames"])
            hf = st_end.get("handoff") or {}
            if hf.get("shouldPrompt"):
                sug = hf.get("suggestedTrial") or {}
                print("\n⚠️  %s" % hf.get("headline"))
                print("   %s" % hf.get("detail"))
                print("   建议取消日: %s (%s %s)" % (sug.get("cancelBy"), sug.get("planName"), sug.get("price")))
                print("   续录试用态命令: ./appr capture %s --udid %s --sub-state trial --paired-session %s" % (args.bundle_id, udid, sess["id"]))
    except (RuntimeError, LookupError, ValueError, OSError, device.DeviceError) as e:
        sys.stderr.write("错误：%s\n" % e)
        sys.exit(1)


if __name__ == "__main__":
    main()
