import plistlib
"""P34 零解密进程级网络遥测与章节对齐模块（100% 离线解析、无 TLS 解密、Python 3.9 兼容）。

设计原则（对齐 App Research v2 架构）：
1. 绝不进行 MITM 代理、证书注入或 TLS 流量解密，仅提取明文元数据（TLS ClientHello SNI 与 DNS QNAME）；
2. 纯 Python stdlib 解析 libpcap / pcapng（兼容 Ethernet、Raw IP、BSD Loopback 与 Apple PKTAP 链路层）；
3. 内置商业化与增长 SDK 域名指纹库（订阅/付费墙、归因/MMP、产品分析、A/B 实验四大类）；
4. 将采集到的域名与 SDK 触发事件按时间戳精准对齐到 session.json 章节（Onboarding / Paywall / Home），
   帮助产品经理一眼看出竞品在哪个页面触发了 RevenueCat / Superwall / AppsFlyer / Firebase 等 SDK。
"""
import json
import os
import re
import shutil
import struct
import subprocess
import time

CATEGORY_LABELS = {
    "subscription": "订阅与付费墙",
    "attribution": "归因与买量",
    "analytics": "产品分析与推送",
    "experiment": "A/B 实验与配置",
    "ai_backend": "AI 与大模型推理",
}

# ((domain_labels...), sdk_name, category)
_SDK_FINGERPRINT_SPECS = (
    # 订阅与付费墙
    (("revenuecat", "com"), "RevenueCat", "subscription"),
    (("adapty", "io"), "Adapty", "subscription"),
    (("superwall", "com"), "Superwall", "subscription"),
    (("qonversion", "io"), "Qonversion", "subscription"),
    (("glassfy", "io"), "Glassfy", "subscription"),
    (("purchasely", "io"), "Purchasely", "subscription"),
    (("apphud", "com"), "Apphud", "subscription"),
    (("storekit", "itunes", "apple", "com"), "Apple StoreKit", "subscription"),
    (("buy", "itunes", "apple", "com"), "Apple StoreKit", "subscription"),
    (("sandbox", "itunes", "apple", "com"), "Apple StoreKit Sandbox", "subscription"),
    # 归因与买量 MMP
    (("appsflyersdk", "com"), "AppsFlyer", "attribution"),
    (("appsflyer", "com"), "AppsFlyer", "attribution"),
    (("adjust", "com"), "Adjust", "attribution"),
    (("adjust", "io"), "Adjust", "attribution"),
    (("adj", "st"), "Adjust", "attribution"),
    (("branch", "io"), "Branch", "attribution"),
    (("singular", "net"), "Singular", "attribution"),
    (("kochava", "com"), "Kochava", "attribution"),
    (("tenjin", "io"), "Tenjin", "attribution"),
    (("api-adservices", "apple", "com"), "Apple AdServices", "attribution"),
    (("graph", "facebook", "com"), "Meta Ads / SDK", "attribution"),
    (("an", "facebook", "com"), "Meta Audience Network", "attribution"),
    (("analytics", "tiktok", "com"), "TikTok Ads", "attribution"),
    (("ads", "tiktok", "com"), "TikTok Ads", "attribution"),
    (("googleadservices", "com"), "Google Ads", "attribution"),
    (("doubleclick", "net"), "Google AdMob / Ads", "attribution"),
    (("applovin", "com"), "AppLovin MAX", "attribution"),
    # 产品分析与推送
    (("amplitude", "com"), "Amplitude", "analytics"),
    (("mixpanel", "com"), "Mixpanel", "analytics"),
    (("posthog", "com"), "PostHog", "analytics"),
    (("app-measurement", "com"), "Firebase / GA4", "analytics"),
    (("firebaseinstallations", "googleapis", "com"), "Firebase Core", "analytics"),
    (("crashlytics", "com"), "Firebase Crashlytics", "analytics"),
    (("sentry", "io"), "Sentry", "analytics"),
    (("braze", "com"), "Braze", "analytics"),
    (("onesignal", "com"), "OneSignal", "analytics"),
    (("customer", "io"), "Customer.io", "analytics"),
    (("segment", "io"), "Segment", "analytics"),
    (("segment", "com"), "Segment", "analytics"),
    # A/B 实验与远程配置
    (("firebaseremoteconfig", "googleapis", "com"), "Firebase Remote Config", "experiment"),
    (("statsigapi", "net"), "Statsig", "experiment"),
    (("featureassets", "org"), "Statsig", "experiment"),
    (("launchdarkly", "com"), "LaunchDarkly", "experiment"),
    (("optimizely", "com"), "Optimizely", "experiment"),
    (("growthbook", "io"), "GrowthBook", "experiment"),
    (("split", "io"), "Split.io", "experiment"),
    (("eppo", "cloud"), "Eppo", "experiment"),
    (("configcat", "com"), "ConfigCat", "experiment"),
    (("flagsmith", "com"), "Flagsmith", "experiment"),
    # 扩展订阅与 Web2App 支付
    (("revenuecat", "app"), "RevenueCat", "subscription"),
    (("superwall", "me"), "Superwall", "subscription"),
    (("stripe", "com"), "Stripe", "subscription"),
    (("paddle", "com"), "Paddle Web2App", "subscription"),
    (("paddle", "io"), "Paddle Web2App", "subscription"),
    # 扩展广告与移动归因网络
    (("tr", "snapchat", "com"), "Snap Ads", "attribution"),
    (("sc-static", "net"), "Snap Ads", "attribution"),
    (("unity3d", "com"), "Unity Ads", "attribution"),
    (("vungle", "com"), "Liftoff / Vungle", "attribution"),
    (("ironsrc", "mobi"), "ironSource", "attribution"),
    (("mintegral", "com"), "Mintegral", "attribution"),
    (("pangle-global", "com"), "Pangle", "attribution"),
    # 扩展分析、会话回放与消息触达
    (("telemetrydeck", "com"), "TelemetryDeck", "analytics"),
    (("datadoghq", "com"), "Datadog", "analytics"),
    (("bugsnag", "com"), "Bugsnag", "analytics"),
    (("instabug", "com"), "Instabug", "analytics"),
    (("intercom", "io"), "Intercom", "analytics"),
    (("clevertap-prod", "com"), "CleverTap", "analytics"),
    (("mparticle", "com"), "mParticle", "analytics"),
    (("clarity", "ms"), "Microsoft Clarity", "analytics"),
    (("fullstory", "com"), "FullStory", "analytics"),
    # AI 与大模型推理后端（零解密 SNI/DNS 识别）
    (("api", "openai", "com"), "OpenAI API", "ai_backend"),
    (("api", "anthropic", "com"), "Anthropic Claude API", "ai_backend"),
    (("generativelanguage", "googleapis", "com"), "Google Gemini API", "ai_backend"),
    (("openrouter", "ai"), "OpenRouter", "ai_backend"),
    (("api", "deepseek", "com"), "DeepSeek API", "ai_backend"),
    (("api", "groq", "com"), "Groq API", "ai_backend"),
    (("api", "elevenlabs", "io"), "ElevenLabs Voice API", "ai_backend"),
    (("fal", "run"), "Fal.ai", "ai_backend"),
    (("api", "fal", "ai"), "Fal.ai", "ai_backend"),
    (("api", "replicate", "com"), "Replicate", "ai_backend"),
    (("api", "perplexity", "ai"), "Perplexity API", "ai_backend"),
    (("api", "mistral", "ai"), "Mistral AI API", "ai_backend"),
    (("api", "together", "xyz"), "Together AI", "ai_backend"),
    (("api", "fireworks", "ai"), "Fireworks AI", "ai_backend"),
    (("api", "x", "ai"), "xAI Grok API", "ai_backend"),
)

SDK_FINGERPRINTS = tuple(
    (".".join(parts), sdk_name, cat)
    for parts, sdk_name, cat in _SDK_FINGERPRINT_SPECS
)

_DOMAIN_RE = re.compile(r"\b([a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+)\b")
_VALID_TLD_RE = re.compile(r"\.[a-z]{2,12}$")


def normalize_domain(domain):
    d = (domain or "").strip().lower().rstrip(".")
    if not d or len(d) > 253 or ".." in d:
        return ""
    if not _VALID_TLD_RE.search(d):
        return ""
    return d


def match_sdk(domain):
    """根据域名后缀匹配已知商业化/归因/分析/实验 SDK 指纹。"""
    d = normalize_domain(domain)
    if not d:
        return None
    for suffix, sdk_name, cat in SDK_FINGERPRINTS:
        if d == suffix or d.endswith("." + suffix):
            return {
                "domain": d,
                "sdk": sdk_name,
                "category": cat,
                "categoryLabel": CATEGORY_LABELS.get(cat, cat),
            }
    return None


def extract_tls_sni(payload):
    """从 TCP 负载中零解密提取 TLS ClientHello 的 Server Name Indication (SNI)。"""
    if not payload or len(payload) < 43:
        return ""
    if payload[0] != 0x16 or payload[1] != 0x03:
        return ""
    rec_len = struct.unpack("!H", payload[3:5])[0]
    end_rec = min(len(payload), 5 + rec_len)
    if end_rec < 43:
        return ""
    if payload[5] != 0x01:
        return ""
    pos = 5 + 4
    pos += 2 + 32
    if pos >= end_rec:
        return ""
    sid_len = payload[pos]
    pos += 1 + sid_len
    if pos + 2 > end_rec:
        return ""
    cs_len = struct.unpack("!H", payload[pos:pos + 2])[0]
    pos += 2 + cs_len
    if pos >= end_rec:
        return ""
    comp_len = payload[pos]
    pos += 1 + comp_len
    if pos + 2 > end_rec:
        return ""
    ext_total = struct.unpack("!H", payload[pos:pos + 2])[0]
    pos += 2
    ext_end = min(end_rec, pos + ext_total)
    while pos + 4 <= ext_end:
        ext_type, ext_len = struct.unpack("!HH", payload[pos:pos + 4])
        pos += 4
        if pos + ext_len > ext_end:
            break
        if ext_type == 0x0000 and ext_len >= 5:
            sni_pos = pos + 2
            sni_end = pos + ext_len
            while sni_pos + 3 <= sni_end:
                name_type = payload[sni_pos]
                name_len = struct.unpack("!H", payload[sni_pos + 1:sni_pos + 3])[0]
                sni_pos += 3
                if sni_pos + name_len > sni_end:
                    break
                if name_type == 0x00:
                    try:
                        host = payload[sni_pos:sni_pos + name_len].decode("ascii", errors="ignore")
                    except Exception:
                        host = ""
                    return normalize_domain(host)
                sni_pos += name_len
        pos += ext_len
    return ""


def extract_dns_qname(payload):
    """从 UDP 53 DNS 查询报文中提取首个 QNAME 域名。"""
    if not payload or len(payload) < 17:
        return ""
    flags, qdcount = struct.unpack("!HH", payload[2:6])
    if (flags & 0x8000) != 0 or qdcount < 1:
        return ""
    pos = 12
    labels = []
    limit = min(len(payload), 268)
    while pos < limit:
        ln = payload[pos]
        pos += 1
        if ln == 0:
            break
        if (ln & 0xC0) != 0 or pos + ln > limit:
            return ""
        try:
            labels.append(payload[pos:pos + ln].decode("ascii", errors="ignore"))
        except Exception:
            return ""
        pos += ln
    if not labels:
        return ""
    return normalize_domain(".".join(labels))


def _strip_link_layer(raw, link_type):
    """剥离常见链路层头部（Ethernet / Loopback / Raw IP / Apple PKTAP），返回 IP 报文体。"""
    if not raw or len(raw) < 20:
        return b""
    if link_type == 1:
        if len(raw) < 14:
            return b""
        eth_type = struct.unpack("!H", raw[12:14])[0]
        off = 14
        if eth_type == 0x8100 and len(raw) >= 18:
            eth_type = struct.unpack("!H", raw[16:18])[0]
            off = 18
        if eth_type in (0x0800, 0x86DD):
            return raw[off:]
        return b""
    if link_type in (0, 108):
        return raw[4:] if len(raw) > 24 else b""
    if link_type in (12, 101):
        return raw
    if link_type in (149, 258):
        if len(raw) < 12:
            return b""
        hdr_len = struct.unpack("<I", raw[0:4])[0]
        if 4 <= hdr_len < len(raw):
            inner = raw[hdr_len:]
            if len(inner) >= 20 and (inner[0] >> 4) in (4, 6):
                return inner
            if len(inner) >= 34:
                eth_type = struct.unpack("!H", inner[12:14])[0]
                if eth_type in (0x0800, 0x86DD):
                    return inner[14:]
        return b""
    if (raw[0] >> 4) in (4, 6):
        return raw
    return b""


def _extract_event_from_ip(ip_pkt, ts):
    """解析单个 IPv4/IPv6 报文中的 TCP TLS SNI 或 UDP DNS 查询。"""
    if not ip_pkt or len(ip_pkt) < 20:
        return None
    ver = ip_pkt[0] >> 4
    if ver == 4:
        ihl = (ip_pkt[0] & 0x0F) * 4
        if ihl < 20 or len(ip_pkt) <= ihl:
            return None
        proto = ip_pkt[9]
        l4 = ip_pkt[ihl:]
    elif ver == 6:
        if len(ip_pkt) <= 40:
            return None
        proto = ip_pkt[6]
        l4 = ip_pkt[40:]
    else:
        return None

    if proto == 6 and len(l4) >= 20:
        data_off = ((l4[12] >> 4) & 0x0F) * 4
        if data_off < 20 or len(l4) <= data_off:
            return None
        payload = l4[data_off:]
        sni = extract_tls_sni(payload)
        if sni:
            hit = match_sdk(sni)
            return {
                "ts": round(float(ts), 3),
                "domain": sni,
                "protocol": "tls_sni",
                "sdk": hit["sdk"] if hit else None,
                "category": hit["category"] if hit else None,
                "categoryLabel": hit["categoryLabel"] if hit else None,
            }
    elif proto == 17 and len(l4) >= 8:
        sport, dport = struct.unpack("!HH", l4[0:4])
        if dport == 53 or sport == 53:
            qname = extract_dns_qname(l4[8:])
            if qname:
                hit = match_sdk(qname)
                return {
                    "ts": round(float(ts), 3),
                    "domain": qname,
                    "protocol": "dns",
                    "sdk": hit["sdk"] if hit else None,
                    "category": hit["category"] if hit else None,
                    "categoryLabel": hit["categoryLabel"] if hit else None,
                }
    return None


def parse_pcap_bytes(data):
    """纯 Python 解析 libpcap 与 pcapng 字节流，返回零解密 SNI/DNS 事件列表。"""
    if not data or len(data) < 24:
        return []
    magic = data[0:4]
    events = []

    if magic in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d"):
        endian = "<" if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1") else ">"
        is_nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
        _v_maj, _v_min, _tz, _sig, _snap, link_type = struct.unpack(endian + "HHiiii", data[4:24])
        pos = 24
        n = len(data)
        while pos + 16 <= n:
            ts_sec, ts_sub, incl_len, _orig_len = struct.unpack(endian + "IIII", data[pos:pos + 16])
            pos += 16
            if incl_len <= 0 or pos + incl_len > n:
                break
            raw = data[pos:pos + incl_len]
            pos += incl_len
            ts = float(ts_sec) + (float(ts_sub) / (1e9 if is_nano else 1e6))
            ip_pkt = _strip_link_layer(raw, link_type)
            ev = _extract_event_from_ip(ip_pkt, ts)
            if ev:
                events.append(ev)
        return events

    if magic == b"\x0a\x0d\x0d\x0a":
        pos = 0
        n = len(data)
        endian = "<"
        ifaces = []
        while pos + 12 <= n:
            btype = struct.unpack(endian + "I", data[pos:pos + 4])[0]
            blen = struct.unpack(endian + "I", data[pos + 4:pos + 8])[0]
            if blen < 12 or pos + blen > n:
                break
            body = data[pos + 8:pos + blen - 4]
            if btype == 0x0A0D0D0A and len(body) >= 4:
                bom = body[0:4]
                endian = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">"
                ifaces = []
            elif btype == 0x00000001 and len(body) >= 8:
                link_type = struct.unpack(endian + "H", body[0:2])[0]
                ifaces.append(link_type)
            elif btype == 0x00000006 and len(body) >= 20:
                iface_id, ts_hi, ts_lo, cap_len, _orig_len = struct.unpack(endian + "IIIII", body[0:20])
                raw = body[20:20 + cap_len]
                ts = ((ts_hi << 32) | ts_lo) / 1e6
                lt = ifaces[iface_id] if iface_id < len(ifaces) else 1
                ip_pkt = _strip_link_layer(raw, lt)
                ev = _extract_event_from_ip(ip_pkt, ts)
                if ev:
                    events.append(ev)
            pos += blen
        return events

    return []


def parse_pcap_file(path):
    if not path or not os.path.isfile(path):
        return []
    with open(path, "rb") as f:
        return parse_pcap_bytes(f.read())


def extract_domains_from_syslog(lines, base_ts=None):
    """从 syslog 文本行中被动提取域名并匹配 SDK 指纹（作为无 pcap 时的轻量回退）。"""
    out = []
    t0 = float(base_ts) if base_ts is not None else time.time()
    for idx, line in enumerate(lines or []):
        s = str(line or "")
        for m in _DOMAIN_RE.finditer(s):
            dom = normalize_domain(m.group(1))
            if not dom:
                continue
            hit = match_sdk(dom)
            if hit:
                out.append({
                    "ts": round(t0 + idx * 0.1, 3),
                    "domain": dom,
                    "protocol": "syslog",
                    "sdk": hit["sdk"],
                    "category": hit["category"],
                    "categoryLabel": hit["categoryLabel"],
                })
    return out


def _resolve_chapter_bounds(sess):
    """计算会话各章节的 [tStart, tEnd] 时间区间，供遥测事件精准归属。"""
    frames = sess.get("frames") or []
    by_idx = {f.get("idx"): f for f in frames}
    chs = sess.get("chapters") or []
    bounds = []
    for ch in chs:
        fidxs = ch.get("frameIdxs") or []
        ts_list = []
        te_list = []
        for fi in fidxs:
            fr = by_idx.get(fi)
            if not fr:
                continue
            ts_list.append(float(fr.get("t") or 0.0))
            te_list.append(float(fr.get("tEnd") if fr.get("tEnd") is not None else (fr.get("t") or 0.0)))
        if ts_list:
            t_start = min(ts_list)
            t_end = max(te_list) if te_list else max(ts_list)
        else:
            t_start = float(ch.get("tStart") or 0.0)
            t_end = float(ch.get("tEnd") or t_start)
        bounds.append({
            "id": ch.get("id") or "ch_%d" % (len(bounds) + 1),
            "title": ch.get("title") or ch.get("type") or "未命名章节",
            "type": ch.get("type") or "other",
            "tStart": round(t_start, 2),
            "tEnd": round(max(t_start, t_end), 2),
        })
    bounds.sort(key=lambda x: x["tStart"])
    return bounds


def align_telemetry_to_chapters(events, sess, session_start_ts=None):
    """将遥测域名/SDK 事件按时间戳对齐到 session.json 章节，输出结构化 telemetrySummary。"""
    bounds = _resolve_chapter_bounds(sess or {})
    norm_events = []
    min_ts = None
    for ev in (events or []):
        if ev.get("t") is None and ev.get("ts") is not None:
            ts_v = float(ev["ts"])
            if min_ts is None or ts_v < min_ts:
                min_ts = ts_v

    ref_start = float(session_start_ts) if session_start_ts is not None else (min_ts if min_ts is not None else 0.0)

    for ev in (events or []):
        dom = normalize_domain(ev.get("domain") or "")
        if not dom:
            continue
        if ev.get("t") is not None:
            rel_t = round(max(0.0, float(ev["t"])), 2)
        elif ev.get("ts") is not None:
            rel_t = round(max(0.0, float(ev["ts"]) - ref_start), 2)
        else:
            rel_t = 0.0

        hit = match_sdk(dom)
        sdk = ev.get("sdk") or (hit["sdk"] if hit else None)
        cat = ev.get("category") or (hit["category"] if hit else None)
        cat_lbl = ev.get("categoryLabel") or (hit["categoryLabel"] if hit else None)

        ch_match = None
        for b in bounds:
            if b["tStart"] <= rel_t <= b["tEnd"] + 0.5:
                ch_match = b
                break
        if ch_match is None and bounds:
            prior = [b for b in bounds if b["tStart"] <= rel_t]
            ch_match = prior[-1] if prior else bounds[0]

        norm_events.append({
            "t": rel_t,
            "domain": dom,
            "protocol": ev.get("protocol") or "tls_sni",
            "sdk": sdk,
            "category": cat,
            "categoryLabel": cat_lbl,
            "chapterId": ch_match["id"] if ch_match else "session",
            "chapterTitle": ch_match["title"] if ch_match else "整段会话",
            "chapterType": ch_match["type"] if ch_match else "other",
        })

    norm_events.sort(key=lambda x: x["t"])

    sdk_map = {}
    cat_map = {}
    ch_map = {}
    dom_counts = {}

    for ev in norm_events:
        d = ev["domain"]
        dom_counts[d] = dom_counts.get(d, 0) + 1
        cid = ev["chapterId"]
        ch_entry = ch_map.setdefault(cid, {
            "chapterId": cid,
            "chapterTitle": ev["chapterTitle"],
            "chapterType": ev["chapterType"],
            "sdks": [],
            "domains": [],
            "eventCount": 0,
        })
        ch_entry["eventCount"] += 1
        if d not in ch_entry["domains"] and len(ch_entry["domains"]) < 20:
            ch_entry["domains"].append(d)

        if ev["sdk"]:
            sk = ev["sdk"]
            if sk not in ch_entry["sdks"]:
                ch_entry["sdks"].append(sk)
            s_entry = sdk_map.setdefault(sk, {
                "sdk": sk,
                "category": ev["category"] or "other",
                "categoryLabel": ev["categoryLabel"] or "其他",
                "domains": [],
                "chapters": [],
                "count": 0,
                "firstT": ev["t"],
            })
            s_entry["count"] += 1
            if d not in s_entry["domains"]:
                s_entry["domains"].append(d)
            if ev["chapterTitle"] not in s_entry["chapters"]:
                s_entry["chapters"].append(ev["chapterTitle"])
            s_entry["firstT"] = min(s_entry["firstT"], ev["t"])

            c_key = ev["category"] or "other"
            c_entry = cat_map.setdefault(c_key, {
                "category": c_key,
                "label": ev["categoryLabel"] or CATEGORY_LABELS.get(c_key, c_key),
                "sdks": [],
                "eventCount": 0,
            })
            c_entry["eventCount"] += 1
            if sk not in c_entry["sdks"]:
                c_entry["sdks"].append(sk)

    detected_sdks = sorted(sdk_map.values(), key=lambda x: (x["firstT"], -x["count"]))
    by_category = sorted(cat_map.values(), key=lambda x: x["eventCount"], reverse=True)
    by_chapter = list(ch_map.values())
    top_domains = [
        {"domain": k, "count": v, "sdk": (match_sdk(k) or {}).get("sdk")}
        for k, v in sorted(dom_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:30]
    ]

    first_perm_t = None
    for ch in by_chapter:
        if ch.get("chapterType") == "permission":
            ch_ts = [e.get("t", 0.0) for e in norm_events if e.get("chapterType") == "permission"]
            if ch_ts:
                t_min = min(ch_ts)
                if first_perm_t is None or t_min < first_perm_t:
                    first_perm_t = t_min

    # Also check session chapters directly for earliest permission frame timestamp
    if first_perm_t is None and isinstance(sess, dict):
        f_by_idx = {f.get("idx"): float(f.get("t") or 0.0) for f in (sess.get("frames") or []) if isinstance(f, dict)}
        for ch in (sess.get("chapters") or []):
            if isinstance(ch, dict) and ch.get("type") == "permission":
                for idx in (ch.get("frameIdxs") or []):
                    if idx in f_by_idx:
                        if first_perm_t is None or f_by_idx[idx] < first_perm_t:
                            first_perm_t = f_by_idx[idx]

    ai_backends = [
        {
            "sdk": s["sdk"],
            "domains": s.get("domains") or [],
            "firstT": s.get("firstT", 0.0),
            "chapters": s.get("chapters") or [],
            "count": s.get("count", 0),
        }
        for s in detected_sdks
        if s.get("category") == "ai_backend"
    ]

    pre_permission_trackers = []
    for s in detected_sdks:
        if s.get("category") != "attribution":
            continue
        chs = s.get("chapters") or []
        fired_early = (
            (first_perm_t is not None and float(s.get("firstT") or 0.0) < first_perm_t)
            or any(c in ("splash", "value_prop") for c in chs)
        )
        if fired_early:
            pre_permission_trackers.append({
                "sdk": s["sdk"],
                "domains": s.get("domains") or [],
                "firstT": s.get("firstT", 0.0),
                "chapters": chs,
                "count": s.get("count", 0),
            })

    return {
        "zeroDecryption": True,
        "totalEvents": len(norm_events),
        "uniqueDomains": len(dom_counts),
        "sdkCount": len(detected_sdks),
        "detectedSdks": detected_sdks,
        "aiBackends": ai_backends,
        "prePermissionTrackers": pre_permission_trackers,
        "byCategory": by_category,
        "byChapter": by_chapter,
        "topDomains": top_domains,
        "timeline": norm_events[:120],
    }


class TelemetryCollector(object):
    """真机会话可选的零解密网络元数据采集器（后台运行 pymobiledevice3 pcap，不阻塞主循环）。"""

    def __init__(self, udid="", process_name="", out_dir="", enabled=True):
        self.udid = (udid or "").strip()
        self.process_name = (process_name or "").strip()
        self.out_dir = out_dir or ""
        self.enabled = bool(enabled)
        self._proc = None
        self._pcap_path = os.path.join(self.out_dir, "telemetry.pcap") if self.out_dir else ""
        self.status = "idle"
        self.note = ""

    def start(self):
        if not self.enabled or not self.out_dir:
            self.status = "disabled"
            return False
        bin_path = shutil.which("pymobiledevice3")
        if not bin_path:
            self.status = "unavailable"
            self.note = "未检测到 pymobiledevice3，已跳过网络元数据采集"
            return False
        os.makedirs(self.out_dir, exist_ok=True)
        cmd = [bin_path, "pcap"]
        if self.udid:
            cmd += ["--udid", self.udid]
        if self.process_name:
            cmd += ["--process", self.process_name]
        cmd.append(self._pcap_path)
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.status = "running"
            return True
        except Exception as e:
            self._proc = None
            self.status = "error"
            self.note = "启动 pcap 失败: %s" % e
            return False

    def stop_and_summarize(self, sess, session_start_ts=None, keep_pcap=None):
        """停止后台采集，解析 SNI/DNS 并与章节对齐，落盘 telemetry.json。"""
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

        if not self._pcap_path or not os.path.isfile(self._pcap_path):
            if self.status == "running":
                self.status = "empty"
            return None

        events = parse_pcap_file(self._pcap_path)
        summary = align_telemetry_to_chapters(events, sess, session_start_ts=session_start_ts)
        summary["collectorStatus"] = "ok" if events else "empty"

        out_json = os.path.join(self.out_dir, "telemetry.json")
        try:
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

        should_keep = (os.environ.get("APP_RESEARCH_KEEP_PCAP") == "1") if keep_pcap is None else bool(keep_pcap)
        if not should_keep:
            try:
                os.remove(self._pcap_path)
            except OSError:
                pass
        self.status = summary["collectorStatus"]
        return summary


_CATEGORY_TO_APPLE_DATA_TYPES = {
    "attribution": [
        "NSPrivacyCollectedDataTypeDeviceID",
        "NSPrivacyCollectedDataTypeAdvertisingData",
    ],
    "ads": [
        "NSPrivacyCollectedDataTypeAdvertisingData",
        "NSPrivacyCollectedDataTypeDeviceID",
    ],
    "analytics": [
        "NSPrivacyCollectedDataTypeProductInteraction",
    ],
    "monetization": [
        "NSPrivacyCollectedDataTypePurchaseHistory",
    ],
    "ai_backend": [
        "NSPrivacyCollectedDataTypeOtherUserContent",
    ],
}


def _host_matches_declared(host, declared_domains):
    h = str(host or "").strip().lower().rstrip(".")
    if not h:
        return False
    for d in declared_domains:
        dl = str(d or "").strip().lower().rstrip(".")
        if not dl:
            continue
        if h == dl or h.endswith("." + dl):
            return True
    return False


def audit_privacy_manifest_alignment(telemetry_summary, manifest_xml=None):
    """P42 基于零解密 SNI/DNS 遥测核验 PrivacyInfo.xcprivacy 追踪域名与数据声明（100% 本地，Python 3.9 兼容）。

    对标 PrivacyLint / rn-privacy：从真实运行期观测到的外联域名自动提取建议声明的
    NSPrivacyTrackingDomains 与 NSPrivacyCollectedDataTypes，并在提供现有
    PrivacyInfo.xcprivacy XML 时核查未声明追踪域名、NSPrivacyTracking 标记冲突与 AI 披露提醒。
    """
    summary = telemetry_summary or {}
    detected = list(summary.get("detectedSdks") or [])
    ai_backends = list(summary.get("aiBackends") or [])

    observed_tracking_domains = []
    recommended_data_types = []

    for sdk in detected:
        cat = str(sdk.get("category") or "").strip().lower()
        for dt in _CATEGORY_TO_APPLE_DATA_TYPES.get(cat, []):
            if dt not in recommended_data_types:
                recommended_data_types.append(dt)
        if cat in ("attribution", "ads"):
            hosts = list(sdk.get("hosts") or [])
            if sdk.get("host") and sdk.get("host") not in hosts:
                hosts.append(sdk.get("host"))
            for h in hosts:
                hl = str(h or "").strip().lower().rstrip(".")
                if hl and hl not in observed_tracking_domains:
                    observed_tracking_domains.append(hl)

    observed_tracking_domains.sort()
    recommended_data_types.sort()

    declared_tracking = None
    declared_domains = []
    declared_data_types = []
    manifest_parsed = False

    if manifest_xml:
        raw_bytes = manifest_xml.encode("utf-8") if isinstance(manifest_xml, str) else bytes(manifest_xml)
        parsed = plistlib.loads(raw_bytes)
        if isinstance(parsed, dict):
            manifest_parsed = True
            declared_tracking = bool(parsed.get("NSPrivacyTracking"))
            declared_domains = [str(x).strip().lower() for x in (parsed.get("NSPrivacyTrackingDomains") or []) if str(x).strip()]
            for item in (parsed.get("NSPrivacyCollectedDataTypes") or []):
                if isinstance(item, dict) and item.get("NSPrivacyCollectedDataType"):
                    declared_data_types.append(str(item["NSPrivacyCollectedDataType"]).strip())

    undeclared_domains = []
    missing_data_types = []
    tracking_flag_mismatch = False

    if manifest_parsed:
        for h in observed_tracking_domains:
            if not _host_matches_declared(h, declared_domains):
                undeclared_domains.append(h)
        for dt in recommended_data_types:
            if dt not in declared_data_types:
                missing_data_types.append(dt)
        if observed_tracking_domains and not declared_tracking:
            tracking_flag_mismatch = True

    ai_consent_reminder = [str(x.get("sdk") or "") for x in ai_backends if x.get("sdk")]

    if manifest_parsed and (undeclared_domains or tracking_flag_mismatch):
        status = "fail"
    elif (manifest_parsed and missing_data_types) or ai_consent_reminder:
        status = "warn"
    else:
        status = "pass"

    return {
        "manifestProvided": manifest_parsed,
        "observedTrackingDomains": observed_tracking_domains,
        "undeclaredTrackingDomains": undeclared_domains,
        "trackingFlagMismatch": tracking_flag_mismatch,
        "recommendedDataTypes": recommended_data_types,
        "missingDataTypes": missing_data_types,
        "aiConsentReminder": ai_consent_reminder,
        "status": status,
    }


def render_privacy_manifest_xml(audit_result):
    """根据遥测核验结果生成可直接放入 Xcode 工程的 PrivacyInfo.xcprivacy XML 骨架。"""
    res = audit_result or {}
    domains = list(res.get("observedTrackingDomains") or [])
    data_types = list(res.get("recommendedDataTypes") or [])
    plist_obj = {
        "NSPrivacyTracking": bool(domains),
        "NSPrivacyTrackingDomains": domains,
        "NSPrivacyCollectedDataTypes": [
            {
                "NSPrivacyCollectedDataType": dt,
                "NSPrivacyCollectedDataTypeLinked": False,
                "NSPrivacyCollectedDataTypeTracking": dt in (
                    "NSPrivacyCollectedDataTypeAdvertisingData",
                    "NSPrivacyCollectedDataTypeDeviceID",
                ),
                "NSPrivacyCollectedDataTypePurposes": [
                    "NSPrivacyCollectedDataTypePurposeThirdPartyAdvertising"
                    if dt == "NSPrivacyCollectedDataTypeAdvertisingData"
                    else "NSPrivacyCollectedDataTypePurposeAppFunctionality"
                ],
            }
            for dt in data_types
        ],
        "NSPrivacyAccessedAPITypes": [],
    }
    return plistlib.dumps(plist_obj, fmt=plistlib.FMT_XML, sort_keys=True).decode("utf-8")
