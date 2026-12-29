"""App Store 公开数据抓取（免费）：
- iTunes Lookup/Search API：名称、开发者、分类、评分、评分数、上架时间、截图、描述等；
- App Store Storefront JSON API（X-Apple-Store-Front）：跨 18 国家/地区稳定获取内购定价、内部 SKU(offerName)、
  副标题、版本迭代历史、支持设备、官网/隐私政策、宣传视频/iPad 截图、榜单排名、相似竞品与同开发者应用；
- 智能输入识别（App Store URL / Developer URL / App ID / Bundle ID / 关键词）与并发批量入库/多区快照。
"""
import concurrent.futures
import datetime
import gzip
import html
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from . import store

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
DEFAULT_COUNTRIES = ["cn", "us"]

STOREFRONTS = {
    "us": "143441-1,29",
    "cn": "143465-19,29",
    "hk": "143463-18,29",
    "tw": "143470-18,29",
    "jp": "143462-9,29",
    "gb": "143444-2,29",
    "kr": "143466-13,29",
    "de": "143443-4,29",
    "fr": "143442-3,29",
    "ca": "143455-6,29",
    "au": "143460-27,29",
    "sg": "143464,29",
    "es": "143454,29",
    "it": "143450-7,29",
    "br": "143503-15,29",
    "in": "143467,29",
    "mx": "143468,29",
    "nl": "143452,29",
}

COUNTRY_ACCEPT_LANG = {
    "cn": "zh-Hans-CN,zh-CN;q=0.9,en;q=0.7",
    "us": "en-US,en;q=0.9",
    "hk": "zh-Hant-HK,zh-HK;q=0.9,en;q=0.7",
    "tw": "zh-Hant-TW,zh-TW;q=0.9,en;q=0.7",
    "jp": "ja-JP,ja;q=0.9,en;q=0.7",
    "gb": "en-GB,en;q=0.9",
    "kr": "ko-KR,ko;q=0.9,en;q=0.7",
    "de": "de-DE,de;q=0.9,en;q=0.7",
    "fr": "fr-FR,fr;q=0.9,en;q=0.7",
    "ca": "en-CA,en;q=0.9,fr-CA;q=0.6",
    "au": "en-AU,en;q=0.9",
    "sg": "en-SG,en;q=0.9,zh-Hans-SG;q=0.7",
    "es": "es-ES,es;q=0.9,en;q=0.7",
    "it": "it-IT,it;q=0.9,en;q=0.7",
    "br": "pt-BR,pt;q=0.9,en;q=0.7",
    "in": "en-IN,en;q=0.9",
    "mx": "es-MX,es;q=0.9,en;q=0.7",
    "nl": "nl-NL,nl;q=0.9,en;q=0.7",
}

COUNTRY_OPTIONS = [
    {"code": "us", "label": "US 美国", "currency": "USD"},
    {"code": "cn", "label": "CN 中国大陆", "currency": "CNY"},
    {"code": "tw", "label": "TW 中国台湾", "currency": "TWD"},
    {"code": "hk", "label": "HK 中国香港", "currency": "HKD"},
    {"code": "jp", "label": "JP 日本", "currency": "JPY"},
    {"code": "gb", "label": "GB 英国", "currency": "GBP"},
    {"code": "kr", "label": "KR 韩国", "currency": "KRW"},
    {"code": "de", "label": "DE 德国", "currency": "EUR"},
    {"code": "fr", "label": "FR 法国", "currency": "EUR"},
    {"code": "ca", "label": "CA 加拿大", "currency": "CAD"},
    {"code": "au", "label": "AU 澳大利亚", "currency": "AUD"},
    {"code": "sg", "label": "SG 新加坡", "currency": "SGD"},
    {"code": "es", "label": "ES 西班牙", "currency": "EUR"},
    {"code": "it", "label": "IT 意大利", "currency": "EUR"},
    {"code": "br", "label": "BR 巴西", "currency": "BRL"},
    {"code": "in", "label": "IN 印度", "currency": "INR"},
    {"code": "mx", "label": "MX 墨西哥", "currency": "MXN"},
    {"code": "nl", "label": "NL 荷兰", "currency": "EUR"},
]

CYCLE_LABELS = {
    "weekly": "周付",
    "monthly": "月付",
    "quarterly": "季付",
    "semiannual": "半年",
    "annual": "年付",
    "lifetime": "买断",
    "consumable": "消耗点数包",
    "other": "",
}

_RETRY_STATUSES = {429, 500, 502, 503, 504}


def _decode_body(raw, resp):
    if not raw:
        return b""
    hdrs = getattr(resp, "headers", None)
    enc = ""
    if hdrs is not None:
        try:
            enc = (hdrs.get("Content-Encoding") or "").lower()
        except Exception:
            enc = ""
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(raw)
        except Exception:
            return raw
    return raw


def _get(url, timeout=20, extra_headers=None, retries=2):
    headers = {
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip",
    }
    if extra_headers:
        headers.update(extra_headers)
    attempts = max(0, int(retries or 0))
    last_err = None
    for idx in range(attempts + 1):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return _decode_body(r.read(), r)
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code not in _RETRY_STATUSES or idx >= attempts:
                raise
            wait_s = 0.6 * (idx + 1)
            hdrs = getattr(e, "headers", None)
            if hdrs is not None:
                ra = hdrs.get("Retry-After")
                if ra:
                    try:
                        wait_s = min(3.0, max(0.2, float(ra)))
                    except (TypeError, ValueError):
                        pass
            time.sleep(wait_s)
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as e:
            last_err = e
            if idx >= attempts:
                raise
            time.sleep(0.6 * (idx + 1))
    if last_err is not None:
        raise last_err
    return b""


def _itunes(path, params):
    url = "https://itunes.apple.com/%s?%s" % (path, urllib.parse.urlencode(params))
    return json.loads(_get(url).decode("utf-8")).get("results", [])


def lookup(bundle_id=None, track_id=None, countries=None, platform=None, strict=False):
    """按 bundleId 或 App ID 查询，依次尝试多个国家/地区与 iOS/Mac 商店。返回 (result, country)。"""
    seen = set()
    order = []
    raw_list = list(countries or DEFAULT_COUNTRIES)
    if not strict:
        raw_list += ["us", "cn"]
    for c in raw_list:
        c = (c or "").lower()
        if c and c not in seen:
            seen.add(c)
            order.append(c)
    entities = ["macSoftware", "software"] if platform == "mac" else ["software", "macSoftware"]
    for ent in entities:
        for c in order:
            params = {"country": c, "entity": ent}
            if track_id:
                params["id"] = track_id
            else:
                params["bundleId"] = bundle_id
            try:
                res = _itunes("lookup", params)
            except Exception:
                res = []
            if res:
                return res[0], c
    return None, None


def lookup_many(track_ids, country="us"):
    """批量查询关联 App 摘要，支持跨区自动补全。"""
    ids = [str(x).strip() for x in (track_ids or []) if str(x).strip()]
    if not ids:
        return []
    found = {}
    countries = [country or "us"]
    for c in ("us", "cn"):
        if c not in countries:
            countries.append(c)
    for c in countries:
        missing = [i for i in ids if i not in found]
        if not missing:
            break
        try:
            res = _itunes("lookup", {"id": ",".join(missing[:20]), "country": c, "entity": "software"})
        except Exception:
            res = []
        for r in res:
            tid = str(r.get("trackId") or "")
            if tid and tid not in found and r.get("bundleId"):
                found[tid] = {
                    "trackId": r.get("trackId"),
                    "bundleId": r.get("bundleId"),
                    "name": r.get("trackName"),
                    "developer": r.get("artistName"),
                    "icon": r.get("artworkUrl100"),
                    "category": r.get("primaryGenreName"),
                    "rating": round(r.get("averageUserRating") or 0, 2),
                    "ratingCount": r.get("userRatingCount") or 0,
                    "formattedPrice": r.get("formattedPrice"),
                    "country": c,
                }
    return [found[i] for i in ids if i in found]


def fetch_developer_portfolio(developer_id, country="us"):
    """按 App Store 开发者 ID 查询名下全部上线应用（免费 iTunes Lookup API），用于透视矩阵产品线。"""
    dev_id = str(developer_id or "").strip()
    if not dev_id:
        raise RuntimeError("缺少开发者 ID")
    order = []
    for c in ((country or "us").lower(), "us", "cn"):
        if c and c not in order:
            order.append(c)

    results = []
    used_country = order[0]
    for c in order:
        try:
            res = _itunes("lookup", {"id": dev_id, "entity": "software", "country": c})
        except Exception:
            res = []
        if any(r.get("wrapperType") == "software" for r in res):
            results = res
            used_country = c
            break

    dev_name = ""
    apps = []
    seen_bids = set()
    for r in results:
        if r.get("wrapperType") == "artist" and not dev_name:
            dev_name = r.get("artistName") or ""
            continue
        if r.get("wrapperType") != "software":
            continue
        bid = r.get("bundleId") or ""
        if not bid or bid in seen_bids:
            continue
        seen_bids.add(bid)
        if not dev_name:
            dev_name = r.get("artistName") or ""
        apps.append({
            "trackId": r.get("trackId"),
            "bundleId": bid,
            "name": r.get("trackName") or bid,
            "category": r.get("primaryGenreName") or "",
            "rating": round(r.get("averageUserRating") or 0, 2),
            "ratingCount": r.get("userRatingCount") or 0,
            "formattedPrice": r.get("formattedPrice") or "免费",
            "version": r.get("version") or "",
            "releaseDate": (r.get("releaseDate") or "")[:10],
            "updatedDate": (r.get("currentVersionReleaseDate") or "")[:10],
            "icon": r.get("artworkUrl100") or r.get("artworkUrl60") or "",
            "storeUrl": (r.get("trackViewUrl") or "").split("?")[0],
            "country": used_country,
        })

    apps.sort(key=lambda x: (x.get("ratingCount") or 0, x.get("releaseDate") or ""), reverse=True)
    return {
        "developerId": dev_id,
        "developer": dev_name or dev_id,
        "country": used_country,
        "apps": apps,
    }


_APP_ID_RE = re.compile(r"(?:^(?:id)?(\d{5,14})$|/id(\d{5,14})(?:[/?#]|$)|[?&]id=(\d{5,14})(?:&|$))", re.I)
_APPLE_URL_RE = re.compile(r"^https?://(?:apps|itunes)\.apple\.com/", re.I)
_APPLE_COUNTRY_RE = re.compile(r"^/([a-z]{2})/(?:app|developer|mac|story)/", re.I)
_BUNDLE_ID_RE = re.compile(r"^[A-Za-z0-9-]+(?:\.[A-Za-z0-9_-]+)+$")
_NON_BUNDLE_EXTS = {
    "html", "htm", "php", "asp", "aspx", "jsp", "json", "xml",
    "png", "jpg", "jpeg", "webp", "gif", "mp4", "mov", "zip", "pdf",
}


def parse_store_input(raw):
    """智能解析用户输入的 App Store URL / Developer URL / App ID / Bundle ID / 搜索词。"""
    t = str(raw or "").strip()
    if not t:
        return {"kind": "query", "query": "", "country": None, "platform": None}

    if _APPLE_URL_RE.match(t):
        parsed = urllib.parse.urlparse(t)
        path = parsed.path or ""
        qs = urllib.parse.parse_qs(parsed.query or "")
        cm = _APPLE_COUNTRY_RE.match(path)
        country = cm.group(1).lower() if cm else None
        is_mac = "/mac/" in path.lower() or "12" in (qs.get("mt") or [])
        platform = "mac" if is_mac else None
        idm = re.search(r"/id(\d{5,14})(?:[/?#]|$)", path, re.I)
        tid = idm.group(1) if idm else ((qs.get("id") or [""])[0] or "")
        if tid and tid.isdigit():
            if "/developer/" in path.lower():
                return {"kind": "developer", "developerId": tid, "country": country, "platform": platform}
            return {"kind": "track", "trackId": tid, "country": country, "platform": platform}

    m = _APP_ID_RE.search(t)
    if m and (t.isdigit() or re.fullmatch(r"id\d{5,14}", t, re.I)):
        tid = m.group(1) or m.group(2) or m.group(3)
        return {"kind": "track", "trackId": tid, "country": None, "platform": None}

    if (" " not in t and "/" not in t and ":" not in t and _BUNDLE_ID_RE.match(t)):
        ext = t.rsplit(".", 1)[-1].lower()
        if ext not in _NON_BUNDLE_EXTS:
            return {"kind": "bundle", "bundleId": t, "country": None, "platform": None}

    return {"kind": "query", "query": t, "country": None, "platform": None}


def _search_item_from_lookup(r, country, platform="ios"):
    return {
        "trackId": r.get("trackId"),
        "bundleId": r.get("bundleId"),
        "name": r.get("trackName"),
        "developer": r.get("artistName"),
        "developerId": r.get("artistId"),
        "icon": r.get("artworkUrl100") or r.get("artworkUrl60") or "",
        "category": r.get("primaryGenreName") or "",
        "rating": round(r.get("averageUserRating") or 0, 2) if r.get("averageUserRating") is not None else None,
        "ratingCount": r.get("userRatingCount") or 0,
        "formattedPrice": r.get("formattedPrice") or "免费",
        "version": r.get("version") or "",
        "releaseDate": (r.get("releaseDate") or "")[:10],
        "storeUrl": (r.get("trackViewUrl") or "").split("?")[0],
        "country": country,
        "platform": "mac" if r.get("kind") == "mac-software" else (platform or "ios"),
    }


def search(term, country="cn", limit=15, platform="ios"):
    c = (country or "cn").lower()
    parsed = parse_store_input(term)
    kind = parsed["kind"]

    if kind == "track":
        countries = [parsed["country"], c] if parsed.get("country") else [c]
        eff_plat = parsed.get("platform") or platform or "ios"
        r, got_c = lookup(track_id=parsed["trackId"], countries=countries, platform=eff_plat)
        if r:
            return [_search_item_from_lookup(r, got_c or c, eff_plat)]

    if kind == "bundle":
        r, got_c = lookup(bundle_id=parsed["bundleId"], countries=[c], platform=platform)
        if r:
            return [_search_item_from_lookup(r, got_c or c, platform)]

    if kind == "developer":
        pf = fetch_developer_portfolio(parsed["developerId"], country=parsed.get("country") or c)
        dev_name = pf.get("developer") or ""
        out = []
        for a in (pf.get("apps") or [])[:limit]:
            out.append({
                "trackId": a.get("trackId"),
                "bundleId": a.get("bundleId"),
                "name": a.get("name"),
                "developer": dev_name,
                "developerId": pf.get("developerId"),
                "icon": a.get("icon") or "",
                "category": a.get("category") or "",
                "rating": a.get("rating"),
                "ratingCount": a.get("ratingCount") or 0,
                "formattedPrice": a.get("formattedPrice") or "免费",
                "version": a.get("version") or "",
                "releaseDate": a.get("releaseDate") or "",
                "storeUrl": a.get("storeUrl") or "",
                "country": a.get("country") or pf.get("country") or c,
                "platform": platform or "ios",
                "fromDeveloper": True,
            })
        return out

    ent = "macSoftware" if platform == "mac" else "software"
    res = _itunes("search", {"term": term, "country": c, "entity": ent, "limit": limit})
    return [_search_item_from_lookup(r, c, platform) for r in res]


_PAIR = re.compile(r'<div class="text-pair[^"]*"><span>(.*?)</span>\s*<span>(.*?)</span>', re.S)
_PRICE = re.compile(r"[\d.,]+")


def _clean_price_str(raw):
    return re.sub(r"[\xa0\u2009\u202f]+", " ", str(raw or "")).strip()


def _price_value(p):
    raw = _clean_price_str(p)
    m = _PRICE.search(raw)
    if not m:
        return None
    token = m.group(0)
    if "," in token and "." in token:
        # 兼容欧洲千分位点+小数逗号（如 "1.299,00 €"）与美式千分位逗号（如 "1,299.00"）
        if token.rfind(",") > token.rfind("."):
            parts = token.rsplit(",", 1)
            if len(parts[1]) in (1, 2):
                token = parts[0].replace(".", "") + "." + parts[1]
            else:
                token = token.replace(",", "")
        else:
            token = token.replace(",", "")
    elif "," in token and "." not in token:
        # 兼容欧洲小数逗号（如 "9,99 €"）与千分位逗号（如 "1,200"）
        if re.fullmatch(r"\d+(?:,\d{3})+", token):
            token = token.replace(",", "")
        else:
            parts = token.split(",")
            if len(parts) == 2 and len(parts[1]) in (1, 2):
                token = parts[0] + "." + parts[1]
            else:
                token = token.replace(",", "")
    else:
        token = token.replace(",", "")
    try:
        return float(token)
    except ValueError:
        return None


_CYCLE_BOUNDARY_RES = (
    ("lifetime", re.compile(r"lifet|forever|perm(?:anent)?|onetime|one[._-]?time|one[._-]?off|(?:^|[._\-\s])(life|lf)(?:$|[._\-\s\d])", re.I)),
    ("semiannual", re.compile(r"(?:^|[._\-\s])(6m|semi\w*|half\w*)(?:$|[._\-\s\d])", re.I)),
    ("quarterly", re.compile(r"(?:^|[._\-\s])(3m|qtr|quarter\w*)(?:$|[._\-\s\d])", re.I)),
    ("annual", re.compile(r"(?:^|[._\-\s])(1?y|yr|year\w*|ann\w*)(?:$|[._\-\s\d])", re.I)),
    ("weekly", re.compile(r"(?:^|[._\-\s])(1?w|wk|week\w*)(?:$|[._\-\s\d])", re.I)),
    ("monthly", re.compile(r"(?:^|[._\-\s])(1?m|mo|mon|month\w*)(?:$|[._\-\s\d])", re.I)),
    ("consumable", re.compile(r"(?:^|[._\-\s])(credits?|coins?|tokens?|gems?|passes|boosts?|top[._-]?up)(?:$|[._\-\s\d])", re.I)),
)


def infer_cycle(name, offer_name=""):
    """根据商品名称与内部 SKU 标识推断订阅周期（多语种 + 边界正则 + 消耗包后置判定）。"""
    t = ("%s %s" % (name or "", offer_name or "")).lower()
    if any(k in t for k in (
        "lifetime", "forever", "permanent", "one-time", "onetime",
        "终身", "終身", "永久", "买断", "買斷",
        "買い切り", "買切り", "無期限", "生涯",
        "평생", "영구", "일시불",
        "einmalig", "lebenslang", "à vie", "de por vida", "vitalício",
    )):
        return "lifetime"
    if any(k in t for k in (
        "semiannual", "6month", "6_month", "6-month", "6m", "180day", "halfyear", "half_year",
        "半年", "6ヶ月", "6か月", "6个月", "6個月", "6개월", "반기", "halbjahr", "semestriel", "semestral",
    )):
        return "semiannual"
    if any(k in t for k in (
        "quarter", "3month", "3_month", "3-month", "3m", "90day",
        "3个月", "3個月", "季度", "季付", "3ヶ月", "3か月", "3개월", "분기",
        "vierteljähr", "trimestriel", "trimestral",
    )):
        return "quarterly"
    if any(k in t for k in (
        "annual", "yearly", "year", "12month", "12m", "365day", "1y",
        "年付", "包年", "年度", "年费", "年卡", "年会员", "1年", "一年", "每年", "年額", "年間", "1 年",
        "연간", "1년", "매년", "jährlich", "jahr", "annuel", "anual", "annuale",
    )):
        return "annual"
    if any(k in t for k in (
        "weekly", "week", "7day", "1w",
        "周付", "週付", "包周", "包週", "每周", "每週", "周度", "周费", "周卡", "週卡", "周会员", "1周", "1週", "一周", "一週", "7日",
        "週額", "1週間", "週間", "7日間", "주간", "1주", "매주",
        "wöchentlich", "woche", "hebdomadaire", "semaine", "semanal", "semana", "settimanale",
    )):
        return "weekly"
    if any(k in t for k in (
        "monthly", "month", "30day", "1month", "1_month", "1m",
        "月付", "包月", "月度", "月费", "月卡", "月会员", "1个月", "1個月", "一个月", "一個月", "每月",
        "月額", "1ヶ月", "1か月", "月間", "월간", "1개월", "매월",
        "monatlich", "monat", "mensuel", "mensual", "mensile",
    )):
        return "monthly"
    for cy, rx in _CYCLE_BOUNDARY_RES:
        if rx.search(t):
            return cy
    if any(k in t for k in (
        "点数包", "點數包", "额度包", "額度包", "消耗包", "金币", "金幣", "点数", "點數", "充值", "加购", "加購",
        "credit pack", "top up", "top-up", "ポイント", "クレジット", "コイン", "크레딧", "코인", "포인트",
    )):
        return "consumable"
    return "other"


def _extract_iaps_from_serialized_data(html_txt):
    """尝试从 Apple 新版 SvelteKit 页面内 serialized-server-data 提取内购列表（跳过地域重定向的 TodayPage）。"""
    m = re.search(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', html_txt, re.S)
    if not m:
        return []
    try:
        raw = json.loads(m.group(1))
    except Exception:
        return []
    entries = raw.get("data") if isinstance(raw, dict) else raw
    if not isinstance(entries, list) or not entries:
        return []
    page_data = (entries[0] or {}).get("data") if isinstance(entries[0], dict) else {}
    if not isinstance(page_data, dict):
        return []
    if page_data.get("$kind") != "ShelfBasedProductPage":
        return []

    found = []
    seen = set()

    def _walk(node, in_iap_ctx=False):
        if isinstance(node, dict):
            ctx = in_iap_ctx
            sid = str(node.get("id") or node.get("contentType") or node.get("title") or "").lower()
            if any(k in sid for k in ("inapp", "in-app", "addon", "内购", "內購", "subscrip")):
                ctx = True
            nm = (node.get("title") or node.get("name") or node.get("subtitle") or "").strip() if ctx else ""
            pr = _clean_price_str(node.get("priceFormatted") or node.get("price") or node.get("formattedPrice") or "") if ctx else ""
            if ctx and nm and pr and _PRICE.search(pr) and len(nm) <= 120:
                offer = (node.get("offerName") or node.get("productId") or "").strip()
                sig = (nm.lower(), pr, offer.lower())
                if sig not in seen:
                    seen.add(sig)
                    found.append({
                        "name": nm,
                        "price": pr,
                        "priceValue": _price_value(pr),
                        "offerName": offer,
                        "cycle": infer_cycle(nm, offer),
                    })
            for k, v in node.items():
                child_ctx = ctx or any(kw in str(k).lower() for kw in ("inapp", "addon", "purchase"))
                _walk(v, child_ctx)
        elif isinstance(node, list):
            for it in node:
                _walk(it, in_iap_ctx)

    _walk(page_data.get("shelfMapping") or page_data.get("shelves") or {}, False)
    return found


def fetch_iaps_html(track_id, country):
    """HTML 回退解析（优先识别 serialized-server-data 商品页，未命中再退回 text-pair 正则）。"""
    c = (country or "us").lower()
    try:
        headers = {"Accept-Language": COUNTRY_ACCEPT_LANG.get(c, "zh-CN,zh;q=0.9,en;q=0.8")}
        page = _get("https://apps.apple.com/%s/app/id%s" % (c, track_id), extra_headers=headers).decode("utf-8", "ignore")
    except Exception:
        return []

    s_iaps = _extract_iaps_from_serialized_data(page)
    if s_iaps:
        return s_iaps

    m = re.search(r"<dt[^>]*>\s*(App\s*内购买|App\s*內購買|In-App Purchases)\s*</dt>(.*?)</details>", page, re.S)
    block = m.group(2) if m else page
    out = []
    for name, price in _PAIR.findall(block):
        name = html.unescape(re.sub("<.*?>", "", name)).strip()
        price = _clean_price_str(html.unescape(re.sub("<.*?>", "", price)))
        if _PRICE.search(price):
            out.append({
                "name": name,
                "price": price,
                "priceValue": _price_value(price),
                "offerName": "",
                "cycle": infer_cycle(name),
            })
    return out


def _resolve_apple_artwork_url(art):
    if not isinstance(art, dict):
        return ""
    tmpl = (art.get("url") or "").strip()
    if not tmpl:
        return ""
    w = int(art.get("width") or 1200)
    h = int(art.get("height") or 1600)
    if w > 1600 or h > 1600:
        scale = 1600.0 / max(w, h)
        w = max(1, int(round(w * scale)))
        h = max(1, int(round(h * scale)))
    return (
        tmpl.replace("{w}", str(w))
        .replace("{h}", str(h))
        .replace("{c}", "bb")
        .replace("{f}", "jpg")
    )


def analyze_version_history(version_history, release_date="", updated_date=""):
    """基于版本历史日期，离线量化迭代节奏（平均间隔天数、近90/365天更新频次与活跃标签）。"""
    vh = [v for v in (version_history or []) if isinstance(v, dict)]
    dates = []
    seen_dates = set()
    for v in vh:
        ds = str(v.get("date") or "").strip()[:10]
        if len(ds) != 10:
            continue
        try:
            dt = datetime.date.fromisoformat(ds)
        except ValueError:
            continue
        if ds not in seen_dates:
            seen_dates.add(ds)
            dates.append(dt)

    if not dates and updated_date:
        try:
            dates.append(datetime.date.fromisoformat(str(updated_date)[:10]))
        except ValueError:
            pass

    dates.sort(reverse=True)
    today = datetime.date.today()
    days_since = (today - dates[0]).days if dates else None
    if days_since is not None and days_since < 0:
        days_since = 0

    avg_interval = None
    if len(dates) >= 2:
        gaps = [max(0, (dates[i] - dates[i + 1]).days) for i in range(len(dates) - 1)]
        if gaps:
            avg_interval = round(sum(gaps) / len(gaps), 1)

    cnt_90 = sum(1 for d in dates if 0 <= (today - d).days <= 90)
    cnt_365 = sum(1 for d in dates if 0 <= (today - d).days <= 365)

    cadence_label = "更新记录不足"
    if days_since is not None and days_since >= 180 and cnt_90 == 0:
        cadence_label = "长期未更新 (%d 天前)" % days_since
    elif avg_interval is not None:
        if avg_interval <= 14:
            cadence_label = "高频迭代 (约每 %.0f 天)" % max(1.0, avg_interval)
        elif avg_interval <= 45:
            cadence_label = "稳定迭代 (约每 %.0f 天)" % avg_interval
        else:
            cadence_label = "低频维护 (约每 %.0f 天)" % avg_interval
    elif days_since is not None:
        if days_since <= 30:
            cadence_label = "近期活跃 (%d 天前更新)" % days_since
        else:
            cadence_label = "单版记录 (%d 天前)" % days_since

    return {
        "versionCount": len(vh),
        "daysSinceLastUpdate": days_since,
        "avgIntervalDays": avg_interval,
        "updatesLast90d": cnt_90,
        "updatesLast365d": cnt_365,
        "latestVersionDate": dates[0].isoformat() if dates else "",
        "firstKnownVersionDate": dates[-1].isoformat() if dates else "",
        "cadenceLabel": cadence_label,
    }


def fetch_storefront_detail(track_id, country):
    """通过 X-Apple-Store-Front 请求 App Store 结构化 JSON，拿全区 IAP、SKU、副标题、版本历史与扩展元信息。"""
    c = (country or "us").lower()
    sf = STOREFRONTS.get(c)
    detail = {
        "iaps": [],
        "subtitle": "",
        "promotionalText": "",
        "versionHistory": [],
        "similarIds": [],
        "developerAppIds": [],
        "websiteUrl": "",
        "supportUrl": "",
        "privacyPolicyUrl": "",
        "requirementsString": "",
        "deviceFamilies": [],
        "familySharing": False,
        "hasInAppPurchases": False,
        "ipadScreenshots": [],
        "previewVideos": [],
        "categoryChart": None,
    }
    if sf:
        try:
            url = "https://apps.apple.com/%s/app/id%s" % (c, track_id)
            headers = {
                "X-Apple-Store-Front": sf,
                "Accept": "application/json",
                "Accept-Language": COUNTRY_ACCEPT_LANG.get(c, "zh-CN,zh;q=0.9,en;q=0.8"),
            }
            raw = _get(url, extra_headers=headers).decode("utf-8", "ignore")
            data = json.loads(raw)
            pd = data.get("pageData") or {}
            spd = (data.get("storePlatformData") or {}).get("product-dv") or {}
            item = (spd.get("results") or {}).get(str(track_id)) or {}

            detail["subtitle"] = item.get("subtitle") or pd.get("subtitle") or ""
            detail["promotionalText"] = item.get("promotionalText") or pd.get("promotionalText") or ""

            iaps = []
            for a in pd.get("addOns") or []:
                name = (a.get("name") or "").strip()
                price = _clean_price_str(a.get("price") or "")
                bp = urllib.parse.parse_qs(a.get("buyParams") or "")
                offer = (bp.get("offerName") or [""])[0]
                adam = (bp.get("salableAdamId") or [""])[0]
                pv = _price_value(price)
                if pv is None:
                    raw_bp_price = (bp.get("price") or [""])[0]
                    if raw_bp_price.isdigit() and int(raw_bp_price) > 0:
                        pv = round(int(raw_bp_price) / 1000.0, 2)
                if name or price:
                    iaps.append({
                        "name": name,
                        "price": price,
                        "priceValue": pv,
                        "offerName": offer,
                        "adamId": adam,
                        "cycle": infer_cycle(name, offer),
                    })
            detail["iaps"] = iaps

            vh = []
            for v in (pd.get("versionHistory") or [])[:30]:
                vh.append({
                    "version": v.get("versionString") or "",
                    "date": (v.get("releaseDate") or "")[:10],
                    "notes": v.get("releaseNotes") or "",
                })
            detail["versionHistory"] = vh

            detail["similarIds"] = [str(x) for x in (pd.get("customersAlsoBoughtApps") or [])[:12]]
            detail["developerAppIds"] = [str(x) for x in (pd.get("moreByThisDeveloper") or [])[:12]]

            sw_info = item.get("softwareInfo") if isinstance(item.get("softwareInfo"), dict) else {}
            detail["websiteUrl"] = (sw_info.get("websiteUrl") or "").strip()
            detail["supportUrl"] = (sw_info.get("supportUrl") or "").strip()
            detail["privacyPolicyUrl"] = (sw_info.get("privacyPolicyUrl") or sw_info.get("privacyPolicyTextUrl") or "").strip()
            detail["requirementsString"] = (sw_info.get("requirementsString") or "").strip()
            detail["familySharing"] = bool(item.get("familyShareEnabledDate"))
            detail["hasInAppPurchases"] = bool(item.get("hasInAppPurchases") or iaps)

            fams = []
            for fam in (item.get("deviceFamilies") or []):
                f_low = str(fam or "").strip().lower()
                if f_low and f_low not in fams:
                    fams.append(f_low)
            detail["deviceFamilies"] = fams

            shots_by_type = item.get("screenshotsByType") if isinstance(item.get("screenshotsByType"), dict) else {}
            ipad_shots = []
            for sk, slist in shots_by_type.items():
                if "ipad" in str(sk).lower() and isinstance(slist, list):
                    for art in slist[:10]:
                        u = _resolve_apple_artwork_url(art)
                        if u and u not in ipad_shots:
                            ipad_shots.append(u)
            detail["ipadScreenshots"] = ipad_shots

            vids = []
            vmap = item.get("videoPreviewByType") if isinstance(item.get("videoPreviewByType"), dict) else {}
            for dk, vlist in vmap.items():
                if not isinstance(vlist, list):
                    continue
                for v_it in vlist[:3]:
                    if not isinstance(v_it, dict):
                        continue
                    vurl = (v_it.get("video") or v_it.get("previewVideoUrl") or "").strip()
                    if not vurl:
                        continue
                    poster = _resolve_apple_artwork_url(v_it.get("previewFrame") or {})
                    vids.append({
                        "deviceType": str(dk),
                        "previewUrl": vurl,
                        "posterUrl": poster,
                    })
            detail["previewVideos"] = vids

            top_apps = pd.get("topApps") if isinstance(pd.get("topApps"), dict) else {}
            tid_s = str(track_id)
            for block in top_apps.values():
                if not isinstance(block, dict):
                    continue
                ids = [str(x) for x in (block.get("ids") or [])]
                if tid_s in ids:
                    detail["categoryChart"] = {
                        "title": (block.get("title") or "").strip(),
                        "rank": ids.index(tid_s) + 1,
                    }
                    break
        except Exception:
            pass

    if not detail["iaps"]:
        detail["iaps"] = fetch_iaps_html(track_id, c)
        if detail["iaps"]:
            detail["hasInAppPurchases"] = True
    return detail


def _snapshot_from_app(app_dict, fetched_at=None):
    c = (app_dict.get("storeCountry") or "").lower()
    if not c or not app_dict.get("name"):
        return None
    return {
        "country": c,
        "language": app_dict.get("targetLanguage") or store.COUNTRY_DEFAULT_LANG.get(c) or "",
        "name": app_dict.get("name"),
        "subtitle": app_dict.get("subtitle") or "",
        "promotionalText": app_dict.get("promotionalText") or "",
        "category": app_dict.get("category"),
        "formattedPrice": app_dict.get("formattedPrice"),
        "currency": app_dict.get("currency"),
        "rating": app_dict.get("rating"),
        "ratingCount": app_dict.get("ratingCount"),
        "version": app_dict.get("version"),
        "updatedDate": app_dict.get("updatedDate"),
        "iaps": app_dict.get("iaps") or [],
        "iapMin": app_dict.get("iapMin"),
        "iapMax": app_dict.get("iapMax"),
        "storeScreenshots": app_dict.get("storeScreenshots") or [],
        "description": app_dict.get("description") or "",
        "storeUrl": app_dict.get("storeUrl") or "",
        "fetchedAt": fetched_at or app_dict.get("updatedAt") or store.now_iso(),
    }


def _index_iaps_for_diff(iaps):
    out = {}
    seen = {}
    for item in (iaps or []):
        offer = (item.get("offerName") or "").strip().lower()
        name = (item.get("name") or "").strip()
        base = ("sku:" + offer) if offer else ("name:" + name.lower())
        cnt = seen.get(base, 0) + 1
        seen[base] = cnt
        key = base if cnt == 1 else "%s#%d" % (base, cnt)
        out[key] = item
    return out


def diff_store_snapshot(prev_snap, cur_snap):
    """比对同一地区新旧快照，提取版本更新、改名、基础价、内购增删/改名/调价、评分波动、宣传图及文案异动。"""
    if not isinstance(prev_snap, dict) or not isinstance(cur_snap, dict):
        return []
    changes = []

    old_name = (prev_snap.get("name") or "").strip()
    new_name = (cur_snap.get("name") or "").strip()
    if old_name and new_name and old_name != new_name:
        changes.append({
            "type": "name_changed",
            "label": "应用改名",
            "detail": "%s → %s" % (old_name, new_name),
            "direction": "info",
        })

    old_v = (prev_snap.get("version") or "").strip()
    new_v = (cur_snap.get("version") or "").strip()
    if old_v and new_v and old_v != new_v:
        changes.append({
            "type": "version",
            "label": "版本更新",
            "detail": "v%s → v%s" % (old_v, new_v),
            "direction": "info",
        })

    old_bp = (prev_snap.get("formattedPrice") or "").strip()
    new_bp = (cur_snap.get("formattedPrice") or "").strip()
    if old_bp and new_bp and old_bp != new_bp:
        ov_bp = _price_value(old_bp)
        nv_bp = _price_value(new_bp)
        bp_dir = "info"
        if ov_bp is not None and nv_bp is not None and abs(nv_bp - ov_bp) > 0.005:
            bp_dir = "up" if nv_bp > ov_bp else "down"
        changes.append({
            "type": "base_price_changed",
            "label": "下载价变更",
            "detail": "%s → %s" % (old_bp, new_bp),
            "direction": bp_dir,
        })

    old_map = _index_iaps_for_diff(prev_snap.get("iaps"))
    new_map = _index_iaps_for_diff(cur_snap.get("iaps"))
    for k, it in new_map.items():
        if k not in old_map:
            changes.append({
                "type": "iap_added",
                "label": "新增内购项",
                "detail": "%s (%s)" % (it.get("name") or it.get("offerName") or "-", it.get("price") or "-"),
                "direction": "add",
            })
        else:
            old_it = old_map[k]
            if k.startswith("sku:"):
                oname = (old_it.get("name") or "").strip()
                nname = (it.get("name") or "").strip()
                if oname and nname and oname != nname:
                    changes.append({
                        "type": "iap_renamed",
                        "label": "内购文案变更",
                        "detail": "%s → %s (%s)" % (oname, nname, it.get("offerName") or k),
                        "direction": "info",
                    })
            ov = old_it.get("priceValue")
            if ov is None:
                ov = _price_value(old_it.get("price"))
            nv = it.get("priceValue")
            if nv is None:
                nv = _price_value(it.get("price"))
            if ov is not None and nv is not None and abs(nv - ov) > 0.005:
                delta_pct = round((nv - ov) / ov * 100, 1) if ov > 0 else None
                direction = "up" if nv > ov else "down"
                pct_txt = (" (%+.1f%%)" % delta_pct) if delta_pct is not None else ""
                changes.append({
                    "type": "iap_price_changed",
                    "label": "内购调价",
                    "detail": "%s: %s → %s%s" % (
                        it.get("name") or old_it.get("name") or k,
                        old_it.get("price") or str(ov),
                        it.get("price") or str(nv),
                        pct_txt,
                    ),
                    "direction": direction,
                    "deltaPct": delta_pct,
                })

    for k, old_it in old_map.items():
        if k not in new_map:
            changes.append({
                "type": "iap_removed",
                "label": "下架内购项",
                "detail": "%s (%s)" % (old_it.get("name") or old_it.get("offerName") or "-", old_it.get("price") or "-"),
                "direction": "del",
            })

    old_rc = int(prev_snap.get("ratingCount") or 0)
    new_rc = int(cur_snap.get("ratingCount") or 0)
    old_rt = prev_snap.get("rating")
    new_rt = cur_snap.get("rating")
    if old_rc >= 20 and new_rc >= 20 and old_rt is not None and new_rt is not None:
        if abs(float(new_rt) - float(old_rt)) >= 0.1:
            r_dir = "up" if float(new_rt) > float(old_rt) else "down"
            changes.append({
                "type": "rating_changed",
                "label": "评分变化",
                "detail": "★ %.2f → ★ %.2f (%d → %d 条)" % (float(old_rt), float(new_rt), old_rc, new_rc),
                "direction": r_dir,
            })

    old_shots = list(prev_snap.get("storeScreenshots") or [])
    new_shots = list(cur_snap.get("storeScreenshots") or [])
    if old_shots != new_shots:
        first_changed = old_shots[:1] != new_shots[:1]
        if first_changed and len(old_shots) != len(new_shots):
            shot_detail = "首图已更换，数量 %d → %d 张" % (len(old_shots), len(new_shots))
        elif first_changed:
            shot_detail = "商店首图及宣传图已更新（%d 张）" % len(new_shots)
        else:
            shot_detail = "商店宣传图已调整（%d → %d 张）" % (len(old_shots), len(new_shots))
        changes.append({
            "type": "screenshots_changed",
            "label": "宣传图更新",
            "detail": shot_detail,
            "direction": "info",
        })

    old_sub = (prev_snap.get("subtitle") or "").strip()
    new_sub = (cur_snap.get("subtitle") or "").strip()
    if old_sub != new_sub:
        changes.append({
            "type": "subtitle_changed",
            "label": "副标题变更",
            "detail": "%s → %s" % (old_sub or "空", new_sub or "空"),
            "direction": "info",
        })

    old_promo = (prev_snap.get("promotionalText") or "").strip()
    new_promo = (cur_snap.get("promotionalText") or "").strip()
    if old_promo != new_promo:
        changes.append({
            "type": "promo_changed",
            "label": "推广文案变更",
            "detail": "%s → %s" % ((old_promo or "空")[:40], (new_promo or "空")[:40]),
            "direction": "info",
        })

    return changes


def _append_rating_history(existing_history, snap):
    """按 (date, country) 去重沉淀评分、评分数、版本与最低/最高内购价格趋势点，最多保留 60 条。"""
    if not isinstance(snap, dict):
        return list(existing_history or [])[:60]
    dt = str(snap.get("fetchedAt") or store.now_iso())[:10]
    c = (snap.get("country") or "").lower()
    if not dt or not c:
        return list(existing_history or [])[:60]
    entry = {
        "date": dt,
        "country": c,
        "rating": snap.get("rating"),
        "ratingCount": snap.get("ratingCount") or 0,
        "version": snap.get("version") or "",
        "iapCount": len(snap.get("iaps") or []),
        "iapMin": snap.get("iapMin"),
        "iapMax": snap.get("iapMax"),
    }
    by_key = {}
    for row in (existing_history or []):
        if not isinstance(row, dict):
            continue
        k = (str(row.get("date") or "")[:10], (row.get("country") or "").lower())
        if k[0] and k[1]:
            by_key[k] = row
    by_key[(dt, c)] = entry
    out = sorted(by_key.values(), key=lambda x: (x.get("date") or "", x.get("country") or ""), reverse=True)
    return out[:60]


def _record_snapshot_changes(clog, country, prev_snap, cur_snap):
    if not prev_snap or not cur_snap:
        return clog
    changes = diff_store_snapshot(prev_snap, cur_snap)
    if not changes:
        return clog
    out = list(clog or [])
    out.insert(0, {"at": store.now_iso(), "country": country, "changes": changes})
    return out[:50]


def _merge_device_families(sf_fams, supported_devices):
    out = list(sf_fams or [])
    for d in (supported_devices or []):
        dl = str(d or "").lower()
        fam = None
        if "iphone" in dl or "ipod" in dl:
            fam = "iphone"
        elif "ipad" in dl:
            fam = "ipad"
        elif "watch" in dl:
            fam = "watch"
        elif "mac" in dl:
            fam = "mac"
        elif "reality" in dl or "vision" in dl:
            fam = "vision"
        if fam and fam not in out:
            out.append(fam)
    return out


def build_app(bundle_id=None, track_id=None, fallback_name=None, countries=None, platform=None, target_language=None):
    """抓取并组装一个 App 的完整元数据（保留各地区快照、趋势点与异动日志），写入资料库，返回 app dict。"""
    r, country = lookup(bundle_id=bundle_id, track_id=track_id, countries=countries, platform=platform)
    existing = store.get_app(bundle_id or (r or {}).get("bundleId")) or {}
    if not r:
        if not bundle_id:
            raise RuntimeError("App Store 中找不到该 App")
        app = dict(existing)
        app.update({"bundleId": bundle_id, "name": existing.get("name") or fallback_name or bundle_id,
                    "platform": existing.get("platform") or platform or "ios",
                    "inStore": False})
        if target_language is not None:
            app["targetLanguage"] = target_language
        return store.save_app(app)

    bid = r.get("bundleId") or bundle_id
    sf = fetch_storefront_detail(r["trackId"], country)
    iaps = sf["iaps"]
    prices = [v for v in (i.get("priceValue") or _price_value(i.get("price")) for i in iaps) if v]
    snapshots = dict(existing.get("storeSnapshots") or {})
    prev_c = (existing.get("storeCountry") or "").lower()
    if prev_c and prev_c not in snapshots:
        prev_snap = _snapshot_from_app(existing)
        if prev_snap:
            snapshots[prev_c] = prev_snap

    if target_language is not None:
        resolved_lang = target_language
    elif country != prev_c:
        resolved_lang = store.COUNTRY_DEFAULT_LANG.get((country or "").lower()) or existing.get("targetLanguage") or ""
    else:
        resolved_lang = existing.get("targetLanguage") or store.COUNTRY_DEFAULT_LANG.get((country or "").lower()) or ""

    ipad_shots = list(r.get("ipadScreenshotUrls") or [])
    for u in (sf.get("ipadScreenshots") or []):
        if u and u not in ipad_shots:
            ipad_shots.append(u)
    rel_date = (r.get("releaseDate") or "")[:10]
    upd_date = (r.get("currentVersionReleaseDate") or "")[:10]
    vh = sf["versionHistory"]
    cadence = analyze_version_history(vh, release_date=rel_date, updated_date=upd_date)

    app = dict(existing)
    app.update({
        "bundleId": bid,
        "trackId": r.get("trackId"),
        "platform": "mac" if r.get("kind") == "mac-software" else (platform or existing.get("platform") or "ios"),
        "name": r.get("trackName"),
        "subtitle": sf["subtitle"],
        "promotionalText": sf["promotionalText"],
        "developer": r.get("artistName"),
        "developerId": r.get("artistId"),
        "sellerName": r.get("sellerName"),
        "category": r.get("primaryGenreName"),
        "genres": r.get("genres", []),
        "supportedLanguages": r.get("languageCodesISO2A") or existing.get("supportedLanguages") or [],
        "targetLanguage": resolved_lang,
        "price": r.get("price"),
        "formattedPrice": r.get("formattedPrice"),
        "currency": r.get("currency"),
        "rating": round(r.get("averageUserRating") or 0, 2),
        "ratingCount": r.get("userRatingCount") or 0,
        "releaseDate": rel_date,
        "updatedDate": upd_date,
        "version": r.get("version"),
        "minimumOsVersion": r.get("minimumOsVersion"),
        "contentRating": r.get("contentAdvisoryRating"),
        "sizeMB": round(int(r.get("fileSizeBytes") or 0) / 1048576.0, 1),
        "description": r.get("description", ""),
        "releaseNotes": r.get("releaseNotes", ""),
        "storeUrl": (r.get("trackViewUrl") or "").split("?")[0],
        "iconUrl": r.get("artworkUrl512") or r.get("artworkUrl100"),
        "storeScreenshots": r.get("screenshotUrls", []),
        "ipadScreenshots": ipad_shots[:10],
        "previewVideos": sf.get("previewVideos") or [],
        "websiteUrl": sf.get("websiteUrl") or (r.get("sellerUrl") or "").strip(),
        "supportUrl": sf.get("supportUrl") or "",
        "privacyPolicyUrl": sf.get("privacyPolicyUrl") or "",
        "requirementsString": sf.get("requirementsString") or "",
        "deviceFamilies": _merge_device_families(sf.get("deviceFamilies"), r.get("supportedDevices")),
        "familySharing": bool(sf.get("familySharing")),
        "hasInAppPurchases": bool(sf.get("hasInAppPurchases") or iaps),
        "categoryChart": sf.get("categoryChart"),
        "releaseCadence": cadence,
        "iaps": iaps,
        "iapMin": min(prices) if prices else None,
        "iapMax": max(prices) if prices else None,
        "versionHistory": vh,
        "similarIds": sf["similarIds"],
        "developerAppIds": sf["developerAppIds"],
        "storeCountry": country,
        "inStore": True,
    })
    cur_snap = _snapshot_from_app(app, fetched_at=store.now_iso())
    if cur_snap and country:
        prev_same = snapshots.get(country)
        app["changeLog"] = _record_snapshot_changes(existing.get("changeLog"), country, prev_same, cur_snap)
        app["ratingHistory"] = _append_rating_history(existing.get("ratingHistory"), cur_snap)
        snapshots[country] = cur_snap
    app["storeSnapshots"] = snapshots
    app.setdefault("notes", "")
    store.save_app(app)
    _download_icon(app)
    return store.get_app(bid)


def fetch_multi_country_snapshots(bid, countries=None, refresh=False):
    """并发批量补充抓取多国家/地区商店快照用于跨区价格矩阵，不改变当前主展示地区。"""
    existing = store.get_app(bid)
    if not existing:
        raise RuntimeError("应用不存在")
    if existing.get("platform") == "web" or (existing.get("inStore") is False and not existing.get("trackId")):
        raise RuntimeError("该应用非商店收录应用，无法抓取多地区快照")

    raw_list = countries or ["us", "cn", "jp", "tw"]
    targets = []
    for c in raw_list:
        cc = (c or "").strip().lower()
        if cc in STOREFRONTS and cc not in targets:
            targets.append(cc)
        if len(targets) >= 8:
            break
    if not targets:
        targets = ["us", "cn", "jp", "tw"]

    snapshots = dict(existing.get("storeSnapshots") or {})
    prev_c = (existing.get("storeCountry") or "").lower()
    if prev_c and prev_c not in snapshots:
        seed = _snapshot_from_app(existing)
        if seed:
            snapshots[prev_c] = seed

    clog = list(existing.get("changeLog") or [])
    rhist = list(existing.get("ratingHistory") or [])
    fetched = []
    skipped = []
    failed = []
    to_fetch = []

    for c in targets:
        if c in snapshots and not refresh:
            skipped.append(c)
        else:
            to_fetch.append(c)

    def _fetch_one(country_code):
        r, _ = lookup(
            bundle_id=existing.get("bundleId") or bid,
            track_id=existing.get("trackId"),
            countries=[country_code],
            platform=existing.get("platform"),
            strict=True,
        )
        if not r:
            return country_code, None, "该地区商店未上架"
        sf = fetch_storefront_detail(r["trackId"], country_code)
        iaps = sf["iaps"]
        prices = [v for v in (i.get("priceValue") or _price_value(i.get("price")) for i in iaps) if v]
        snap = {
            "country": country_code,
            "language": store.COUNTRY_DEFAULT_LANG.get(country_code) or "",
            "name": r.get("trackName") or existing.get("name") or bid,
            "subtitle": sf["subtitle"],
            "promotionalText": sf["promotionalText"],
            "category": r.get("primaryGenreName") or existing.get("category") or "",
            "formattedPrice": r.get("formattedPrice"),
            "currency": r.get("currency") or "",
            "rating": round(r.get("averageUserRating") or 0, 2),
            "ratingCount": r.get("userRatingCount") or 0,
            "version": r.get("version") or "",
            "updatedDate": (r.get("currentVersionReleaseDate") or "")[:10],
            "iaps": iaps,
            "iapMin": min(prices) if prices else None,
            "iapMax": max(prices) if prices else None,
            "storeScreenshots": r.get("screenshotUrls", []),
            "description": r.get("description", ""),
            "storeUrl": (r.get("trackViewUrl") or "").split("?")[0],
            "fetchedAt": store.now_iso(),
        }
        return country_code, snap, None

    results_by_c = {}
    if to_fetch:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(to_fetch))) as pool:
            futs = {pool.submit(_fetch_one, cc): cc for cc in to_fetch}
            for fut in concurrent.futures.as_completed(futs):
                cc = futs[fut]
                try:
                    c_code, snap, err_msg = fut.result()
                    results_by_c[c_code] = (snap, err_msg)
                except Exception as exc:
                    results_by_c[cc] = (None, str(exc))

    for c in to_fetch:
        snap, err_msg = results_by_c.get(c, (None, "抓取异常"))
        if not snap:
            failed.append({"country": c, "reason": err_msg or "该地区商店未上架"})
            continue
        if c in snapshots:
            clog = _record_snapshot_changes(clog, c, snapshots[c], snap)
        snapshots[c] = snap
        rhist = _append_rating_history(rhist, snap)
        fetched.append(c)

    app = dict(existing)
    app["storeSnapshots"] = snapshots
    if clog:
        app["changeLog"] = clog[:50]
    if rhist:
        app["ratingHistory"] = rhist[:60]
    store.save_app(app)
    return store.get_app(bid), {"fetched": fetched, "skipped": skipped, "failed": failed}


def batch_import_apps(raw_items, default_country="us", platform="ios", refresh_existing=False):
    """批量导入多个 App Store URL / App ID / Bundle ID（最多 30 条，4 线程并发）。"""
    if isinstance(raw_items, str):
        lines = [ln.strip() for ln in re.split(r"[\r\n,;]+", raw_items) if ln.strip()]
    else:
        lines = [str(x or "").strip() for x in (raw_items or []) if str(x or "").strip()]

    unique_lines = list(dict.fromkeys(lines))[:30]
    def_c = (default_country or "us").strip().lower() or "us"
    in_lib = set(store.list_app_ids())
    imported = []
    updated = []
    skipped = []
    failed = []
    jobs = []

    for raw in unique_lines:
        parsed = parse_store_input(raw)
        kind = parsed["kind"]
        if kind == "bundle":
            bid = parsed["bundleId"]
            if store.safe_id(bid) in in_lib and not refresh_existing:
                app = store.get_app(bid) or {}
                skipped.append({"input": raw, "bundleId": bid, "name": app.get("name") or bid, "reason": "已在应用库中"})
                continue
            jobs.append((raw, parsed))
        elif kind == "track":
            if not refresh_existing:
                matched_app = None
                for cur_bid in in_lib:
                    ca = store.get_app(cur_bid) or {}
                    if str(ca.get("trackId") or "") == parsed["trackId"]:
                        matched_app = ca
                        break
                if matched_app:
                    skipped.append({
                        "input": raw,
                        "bundleId": matched_app.get("bundleId") or "",
                        "name": matched_app.get("name") or parsed["trackId"],
                        "reason": "已在应用库中",
                    })
                    continue
            jobs.append((raw, parsed))
        else:
            failed.append({"input": raw, "error": "仅支持 App Store 链接、App ID 或 Bundle ID（不支持关键词批量入库）"})

    def _run_job(raw, parsed):
        was_in_lib = False
        c = parsed.get("country") or def_c
        countries = [c] + DEFAULT_COUNTRIES
        eff_plat = parsed.get("platform") or platform or "ios"
        if parsed["kind"] == "bundle":
            bid = parsed["bundleId"]
            was_in_lib = store.safe_id(bid) in in_lib
            app = build_app(bundle_id=bid, countries=countries, platform=eff_plat)
        else:
            tid = parsed["trackId"]
            was_in_lib = any(str((store.get_app(x) or {}).get("trackId") or "") == tid for x in in_lib)
            app = build_app(track_id=tid, countries=countries, platform=eff_plat)
        return raw, app, was_in_lib

    if jobs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(jobs))) as pool:
            futs = {pool.submit(_run_job, raw, parsed): raw for raw, parsed in jobs}
            for fut in concurrent.futures.as_completed(futs):
                raw = futs[fut]
                try:
                    _, app, was_in_lib = fut.result()
                    if not app or app.get("inStore") is False:
                        failed.append({"input": raw, "error": "App Store 中未找到该应用"})
                        continue
                    summary = {
                        "input": raw,
                        "bundleId": app.get("bundleId") or "",
                        "trackId": app.get("trackId"),
                        "name": app.get("name") or app.get("bundleId") or raw,
                        "storeCountry": app.get("storeCountry") or "",
                        "iapCount": len(app.get("iaps") or []),
                    }
                    if was_in_lib:
                        updated.append(summary)
                    else:
                        imported.append(summary)
                except Exception as exc:
                    failed.append({"input": raw, "error": str(exc)})

    return {
        "imported": imported,
        "updated": updated,
        "skipped": skipped,
        "failed": failed,
    }


def switch_app_snapshot(bid, country):
    """快速切换到已缓存地区/语言版本的商店快照；若尚未缓存则联网抓取。"""
    c = (country or "").lower()
    existing = store.get_app(bid)
    if not existing:
        raise RuntimeError("应用不存在")
    snap = (existing.get("storeSnapshots") or {}).get(c)
    if not snap:
        return build_app(bundle_id=existing["bundleId"], track_id=existing.get("trackId"),
                         fallback_name=existing.get("name"), countries=[c] + DEFAULT_COUNTRIES,
                         platform=existing.get("platform"))
    with store._lock:
        app = dict(store.get_app(bid) or existing)
        for k in ("name", "subtitle", "promotionalText", "category", "formattedPrice", "currency",
                  "rating", "ratingCount", "version", "updatedDate", "iaps", "iapMin", "iapMax",
                  "storeScreenshots", "description", "storeUrl"):
            if k in snap:
                app[k] = snap[k]
        app["storeCountry"] = c
        app["targetLanguage"] = snap.get("language") or store.COUNTRY_DEFAULT_LANG.get(c) or app.get("targetLanguage") or ""
        return store.save_app(app)


def _download_icon(app):
    url = app.get("iconUrl")
    if not url:
        return
    path = os.path.join(store.app_dir(app["bundleId"]), "icon.jpg")
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return
    tmp = path + ".tmp"
    try:
        data = _get(url)
        if not data:
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


# ---------- App Store 公开评论与差评痛点分析 ----------

REVIEW_PAIN_TOPICS = [
    {"id": "billing", "name": "扣费与退费陷阱"},
    {"id": "price", "name": "定价过高/强付费"},
    {"id": "ads", "name": "广告干扰"},
    {"id": "bug", "name": "闪退与性能卡顿"},
    {"id": "login", "name": "账号/恢复购买异常"},
    {"id": "ai_quality", "name": "生成效果/准确度差"},
    {"id": "ux", "name": "引导繁琐/体验不佳"},
]
REVIEW_PAIN_LABELS = {p["id"]: p["name"] for p in REVIEW_PAIN_TOPICS}

_PAIN_REGEX = {
    "billing": re.compile(
        r"\bcharg(?:e|ed|ing)\b|\brefund\w*|\bcancel\w*|auto.?renew\w*|\bbilled\b|\bscam\b|\bfraud\b|unauthori[sz]ed|trial ended"
        r"|扣费|扣費|扣款|自动续费|自動續費|退款|退费|退費|取消订阅|取消訂閱|骗钱|騙錢|欺诈|欺詐|霸王条款",
        re.I,
    ),
    "price": re.compile(
        r"\bexpensive\b|overpriced|too much|paywall\w*|subscription\w*|money.?grab|\bgreedy\b|nothing is free|not free|(?:can'?t|cannot) use without pay"
        r"|太贵|太貴|好贵|价格高|價格高|收费|收費|付费墙|付費牆|都要钱|全要钱|不付费不能用|不付費不能用|吃相",
        re.I,
    ),
    "ads": re.compile(
        r"\bads?\b|\badvert\w*|\bcommercials?\b|pop.?ups?|广告|廣告|弹窗|彈窗|开屏",
        re.I,
    ),
    "bug": re.compile(
        r"\bcrash\w*|\bfreez\w*|\bfroze\b|\bbugs?\b|\bglitch\w*|\bslow\b|\blags?\b|not working|\bbroken\b|\berror\b|loading forever|won't open|doesn't open"
        r"|闪退|閃退|崩溃|崩潰|卡顿|卡頓|打不开|打不開|无法使用|無法使用|黑屏|加载失败",
        re.I,
    ),
    "login": re.compile(
        r"\blog ?in\b|\bsign ?in\b|\baccount\b|restore purchase\w*|\bpassword\b|\bverification\b"
        r"|登录|登入|账号|帳號|恢复购买|恢復購買|验证码|驗證碼|同步失败",
        re.I,
    ),
    "ai_quality": re.compile(
        r"inaccurate|\bwrong\b|hallucinat\w*|\buseless\b|bad quality|\bblurry\b|\bfake\b|doesn't understand|\bgarbage\b"
        r"|不准|不準|胡说|效果差|不准确|不準確|识别错|辨識錯|智障|画质差|没用|沒用",
        re.I,
    ),
    "ux": re.compile(
        r"confusing|onboarding|questionnaire|too long|complicated|clunky|hard to use|annoying|\bui\b|interface"
        r"|繁琐|繁瑣|麻烦|麻煩|难用|難用|引导太长|引導太長|交互差|界面乱",
        re.I,
    ),
}


def classify_review_pains(title, content, rating=1):
    """仅对 1-3 星低分评价归类痛点标签，避免 5 星好评中的订阅描述被误判。"""
    try:
        r = int(rating or 0)
    except (TypeError, ValueError):
        r = 0
    if r <= 0 or r > 3:
        return []
    text = "%s\n%s" % (title or "", content or "")
    if not text.strip():
        return []
    return [t["id"] for t in REVIEW_PAIN_TOPICS if _PAIN_REGEX[t["id"]].search(text)]


def summarize_reviews(items):
    star_counts = {str(i): 0 for i in range(1, 6)}
    pain_counts = {}
    total = len(items or [])
    rating_sum = 0
    low_star = 0
    for it in (items or []):
        r = int(it.get("rating") or 0)
        if 1 <= r <= 5:
            star_counts[str(r)] += 1
            rating_sum += r
            if r <= 2:
                low_star += 1
        for pid in (it.get("pains") or []):
            pain_counts[pid] = pain_counts.get(pid, 0) + 1
    ordered_pains = dict(sorted(pain_counts.items(), key=lambda kv: -kv[1]))
    return {
        "total": total,
        "avgRating": round(rating_sum / total, 2) if total else 0.0,
        "starCounts": star_counts,
        "lowStarCount": low_star,
        "lowStarRatio": round(low_star * 100.0 / total, 1) if total else 0.0,
        "painCounts": ordered_pains,
        "painLabels": dict(REVIEW_PAIN_LABELS),
    }


def _safe_int(val, default=0):
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def fetch_reviews(track_id, country="us", max_pages=3, sort_by="mostrecent"):
    """通过 App Store 公开 RSS JSON 接口抓取近期评论并完成痛点归类（100% 免费）。"""
    tid = str(track_id or "").strip()
    if not tid:
        raise RuntimeError("该应用缺少 App Store ID (trackId)，无法抓取商店评论")
    c = (country or "us").strip().lower() or "us"
    pages = max(1, min(5, int(max_pages or 3)))
    sort_mode = "mosthelpful" if str(sort_by or "").strip().lower() == "mosthelpful" else "mostrecent"
    items = []
    seen = set()

    for page in range(1, pages + 1):
        url = "https://itunes.apple.com/%s/rss/customerreviews/page=%d/id=%s/sortby=%s/json" % (c, page, tid, sort_mode)
        try:
            raw = _get(url, timeout=12)
            data = json.loads(raw.decode("utf-8"))
        except Exception as e:
            if page == 1 and not items:
                raise RuntimeError("抓取商店评论失败：%s" % e)
            break

        entries = (data.get("feed") or {}).get("entry") or []
        if isinstance(entries, dict):
            entries = [entries]
        if not entries:
            break

        page_count = 0
        for idx, e in enumerate(entries):
            if not isinstance(e, dict) or "im:rating" not in e:
                continue
            page_count += 1
            rid = ((e.get("id") or {}).get("label") or ("%d_%d" % (page, idx))).strip()
            if rid in seen:
                continue
            seen.add(rid)
            rating = _safe_int((e.get("im:rating") or {}).get("label"), 0)
            title = html.unescape(((e.get("title") or {}).get("label") or "")).strip()
            content = html.unescape(((e.get("content") or {}).get("label") or "")).strip()
            author = (((e.get("author") or {}).get("name") or {}).get("label") or "").strip()
            version = ((e.get("im:version") or {}).get("label") or "").strip()
            updated = (((e.get("updated") or {}).get("label") or "")[:10]).strip()
            vote_sum = _safe_int((e.get("im:voteSum") or {}).get("label"), 0)
            pains = classify_review_pains(title, content, rating)
            items.append({
                "id": rid,
                "rating": rating,
                "title": title,
                "content": content,
                "author": author,
                "version": version,
                "updated": updated,
                "voteSum": vote_sum,
                "pains": pains,
            })
        if page_count < 40:
            break

    return {
        "fetchedAt": store.now_iso(),
        "country": c,
        "sortBy": sort_mode,
        "trackId": tid,
        "summary": summarize_reviews(items),
        "items": items,
    }
