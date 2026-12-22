"""App 定价深度剖析与多地区价格矩阵计算（100% 本地离线，Python 3.9 兼容）。

核心能力：
1. 对单条内购 SKU 实时补判订阅周期，计算等效年价 / 等效月价，识别免费试用天数与折扣/挽留标志；
2. 汇总周付年化溢价倍数、年付相比月付省幅、买断回本年数与自动中文定价策略标签；
3. 基于已缓存的多地区 Store 快照，生成跨国家/地区 SKU 对齐的价格对比矩阵。
"""
import re

from . import appstore

_ANNUAL_MULT = {
    "weekly": 52.0,
    "monthly": 12.0,
    "quarterly": 4.0,
    "semiannual": 2.0,
    "annual": 1.0,
}

_CYCLE_ORDER = {
    "weekly": 0,
    "monthly": 1,
    "quarterly": 2,
    "semiannual": 3,
    "annual": 4,
    "lifetime": 5,
    "consumable": 6,
    "other": 7,
}

_TRIAL_DAYS_RES = (
    re.compile(r"(?:^|[^0-9a-z])(\d{1,2})[._\-\s]*(?:days?|d)[._\-\s]*(?:free|trial|0)(?:$|[^0-9a-z])", re.I),
    re.compile(r"trial[._\-\s]*(\d{1,2})(?:$|[^0-9])", re.I),
    re.compile(r"(?:^|[^0-9a-z])(\d{1,2})[._\-\s]*free(?:$|[^0-9a-z])", re.I),
    re.compile(r"(\d{1,2})\s*天(?:免费|免費|试用|試用)"),
)
_DISCOUNT_RE = re.compile(
    r"(off\b|discount|promo|special|save\s*\d|sale\b|offer\b|立减|立減|特惠|折扣|优惠|優惠|半价|半價)",
    re.I,
)
_PCT_OFF_RE = re.compile(r"(\d{1,2})\s*%?\s*off\b", re.I)
_ZH_ZHE_RE = re.compile(r"(\d(?:\.\d)?)\s*折")


def _extract_trial_days(text):
    for rx in _TRIAL_DAYS_RES:
        m = rx.search(text)
        if m:
            try:
                d = int(m.group(1))
                if 1 <= d <= 90:
                    return d
            except (TypeError, ValueError):
                pass
    return None


def _extract_discount(text):
    if not _DISCOUNT_RE.search(text):
        return False, ""
    m = _PCT_OFF_RE.search(text)
    if m:
        pct = int(m.group(1))
        if 1 <= pct <= 99:
            return True, "%d%% OFF" % pct
    mz = _ZH_ZHE_RE.search(text)
    if mz:
        return True, "%s 折" % mz.group(1)
    return True, "折扣/特惠"


def enrich_iap(iap):
    """为单条内购项补充实时周期、等效年价/月价、试用天数与折扣标记（返回新字典）。"""
    out = dict(iap or {})
    name = (out.get("name") or "").strip()
    offer = (out.get("offerName") or "").strip()
    cy = (out.get("cycle") or "").strip().lower()
    if not cy or cy == "other":
        cy = appstore.infer_cycle(name, offer)
    out["cycle"] = cy or "other"

    pv = out.get("priceValue")
    if pv is None:
        pv = appstore._price_value(out.get("price"))
    else:
        try:
            pv = float(pv)
        except (TypeError, ValueError):
            pv = None
    out["priceValue"] = pv

    mult = _ANNUAL_MULT.get(out["cycle"])
    if pv is not None and pv > 0 and mult:
        eq_annual = round(pv * mult, 2)
        eq_monthly = round(eq_annual / 12.0, 2)
    else:
        eq_annual = None
        eq_monthly = None
    out["equivAnnual"] = eq_annual
    out["equivMonthly"] = eq_monthly

    hay = "%s %s" % (name, offer)
    existing_td = out.get("trialDays")
    parsed_td = None
    if existing_td not in (None, "") and not isinstance(existing_td, bool):
        try:
            cand_td = int(existing_td)
            if 1 <= cand_td <= 90:
                parsed_td = cand_td
        except (TypeError, ValueError):
            pass
    out["trialDays"] = parsed_td if parsed_td is not None else _extract_trial_days(hay)
    is_disc, disc_hint = _extract_discount(hay)
    out["isDiscount"] = is_disc
    out["discountHint"] = disc_hint
    return out


def _build_region_matrix(app):
    raw_snaps = dict(app.get("storeSnapshots") or {})
    cur_c = (app.get("storeCountry") or "").strip().lower()
    if not raw_snaps and (cur_c or app.get("iaps")):
        c = cur_c or "us"
        raw_snaps[c] = {
            "country": c,
            "currency": app.get("currency") or "",
            "iaps": app.get("iaps") or [],
        }

    if not raw_snaps:
        return {"countries": [], "regionSummary": {}, "rows": []}

    ordered_countries = []
    if cur_c and cur_c in raw_snaps:
        ordered_countries.append(cur_c)
    for c in sorted(raw_snaps.keys()):
        if c not in ordered_countries:
            ordered_countries.append(c)

    region_summary = {}
    row_map = {}

    for c in ordered_countries:
        snap = raw_snaps[c] or {}
        snap_cur = snap.get("currency") or (app.get("currency") if c == cur_c else "") or ""
        enriched = [enrich_iap(x) for x in (snap.get("iaps") or [])]

        cyc_min = {}
        for item in enriched:
            pv = item.get("priceValue")
            cy = item.get("cycle") or "other"
            if pv is not None and pv > 0:
                if cy not in cyc_min or pv < cyc_min[cy]:
                    cyc_min[cy] = pv

        region_summary[c] = {
            "country": c,
            "currency": snap_cur,
            "iapCount": len(enriched),
            "fetchedAt": snap.get("fetchedAt") or "",
            "weeklyMin": cyc_min.get("weekly"),
            "monthlyMin": cyc_min.get("monthly"),
            "annualMin": cyc_min.get("annual"),
            "lifetimeMin": cyc_min.get("lifetime"),
            "consumableMin": cyc_min.get("consumable"),
        }

        seen_in_country = {}
        for item in enriched:
            offer = (item.get("offerName") or "").strip()
            cy = item.get("cycle") or "other"
            nm = (item.get("name") or "").strip()
            base_key = ("sku:%s" % offer.lower()) if offer else ("name:%s::%s" % (cy, nm.lower()))
            cnt = seen_in_country.get(base_key, 0) + 1
            seen_in_country[base_key] = cnt
            key = base_key if cnt == 1 else "%s#%d" % (base_key, cnt)

            if key not in row_map:
                row_map[key] = {
                    "key": key,
                    "name": nm or offer or "-",
                    "offerName": offer,
                    "cycle": cy,
                    "prices": {},
                    "values": {},
                    "currencies": {},
                }
            row = row_map[key]
            if not row["offerName"] and offer:
                row["offerName"] = offer
            row["prices"][c] = item.get("price") or "-"
            row["values"][c] = item.get("priceValue")
            row["currencies"][c] = snap_cur

    rows = list(row_map.values())
    rows.sort(key=lambda r: (
        _CYCLE_ORDER.get(r.get("cycle") or "other", 9),
        min([v for v in (r.get("values") or {}).values() if v is not None] or [1e12]),
        (r.get("name") or "").lower(),
    ))
    return {
        "countries": ordered_countries,
        "regionSummary": region_summary,
        "rows": rows,
    }


def analyze_app_pricing(app):
    """计算单款 App 的全量定价策略剖析与多地区对比矩阵。"""
    if not app:
        return {
            "items": [], "byCycle": {}, "cycles": [],
            "weeklyMin": None, "monthlyMin": None, "annualMin": None, "lifetimeMin": None, "consumableMin": None,
            "weeklyAnnualMin": None, "weeklyAnnualMax": None,
            "weeklyToAnnualRatio": None, "weeklyToMonthlyRatio": None,
            "annualVsMonthlySavePct": None, "lifetimePaybackYears": None,
            "trialDaysOptions": [], "discountSkuCount": 0, "strategyTags": [],
            "regionMatrix": {"countries": [], "regionSummary": {}, "rows": []},
        }

    items = [enrich_iap(x) for x in (app.get("iaps") or [])]
    by_cycle = {}
    trial_days_set = set()
    discount_count = 0

    for it in items:
        cy = it["cycle"]
        pv = it.get("priceValue")
        eq_a = it.get("equivAnnual")
        bucket = by_cycle.setdefault(cy, {
            "count": 0, "min": None, "max": None,
            "minEquivAnnual": None, "maxEquivAnnual": None,
        })
        bucket["count"] += 1
        if pv is not None and pv > 0:
            bucket["min"] = pv if bucket["min"] is None else min(bucket["min"], pv)
            bucket["max"] = pv if bucket["max"] is None else max(bucket["max"], pv)
        if eq_a is not None and eq_a > 0:
            bucket["minEquivAnnual"] = eq_a if bucket["minEquivAnnual"] is None else min(bucket["minEquivAnnual"], eq_a)
            bucket["maxEquivAnnual"] = eq_a if bucket["maxEquivAnnual"] is None else max(bucket["maxEquivAnnual"], eq_a)
        if it.get("trialDays"):
            trial_days_set.add(int(it["trialDays"]))
        if it.get("isDiscount"):
            discount_count += 1

    weekly_min = (by_cycle.get("weekly") or {}).get("min")
    monthly_min = (by_cycle.get("monthly") or {}).get("min")
    annual_min = (by_cycle.get("annual") or {}).get("min")
    lifetime_min = (by_cycle.get("lifetime") or {}).get("min")
    consumable_min = (by_cycle.get("consumable") or {}).get("min")

    weekly_annual_min = (by_cycle.get("weekly") or {}).get("minEquivAnnual")
    weekly_annual_max = (by_cycle.get("weekly") or {}).get("maxEquivAnnual")

    weekly_to_annual = None
    if weekly_annual_min and annual_min and annual_min > 0:
        weekly_to_annual = round(weekly_annual_min / annual_min, 1)

    weekly_to_monthly = None
    if weekly_min and monthly_min and monthly_min > 0:
        weekly_to_monthly = round((weekly_min * 52.0 / 12.0) / monthly_min, 1)

    annual_save_pct = None
    if annual_min and monthly_min and monthly_min > 0:
        pct = round((1.0 - annual_min / (monthly_min * 12.0)) * 100)
        if 0 < pct < 99:
            annual_save_pct = int(pct)

    lifetime_payback = None
    if lifetime_min and annual_min and annual_min > 0:
        lifetime_payback = round(lifetime_min / annual_min, 2)

    trial_opts = sorted(trial_days_set)
    strategy_tags = []
    if weekly_to_annual is not None and weekly_to_annual >= 1.5:
        strategy_tags.append("周+年锚点 %.1f×" % weekly_to_annual)
    elif weekly_to_monthly is not None and weekly_to_monthly >= 1.2:
        strategy_tags.append("周付溢价 %.1f×" % weekly_to_monthly)
    elif weekly_min is not None:
        strategy_tags.append("含周付档位")

    if annual_save_pct is not None:
        strategy_tags.append("年付省 %d%%" % annual_save_pct)
    if trial_opts:
        strategy_tags.append("含 %s 天试用" % "/".join(str(d) for d in trial_opts))
    if discount_count:
        strategy_tags.append("%d 项折扣/挽留 SKU" % discount_count)
    if lifetime_payback is not None:
        strategy_tags.append("含买断 (%.1f年回本)" % lifetime_payback)
    elif lifetime_min is not None:
        strategy_tags.append("含终身买断")
    if "consumable" in by_cycle:
        strategy_tags.append("含消耗点数包")
    if len(items) >= 5:
        strategy_tags.append("多档分级 (%d项)" % len(items))

    cycles = sorted(by_cycle.keys(), key=lambda c: _CYCLE_ORDER.get(c, 9))
    region_matrix = _build_region_matrix(app)

    return {
        "items": items,
        "byCycle": by_cycle,
        "cycles": cycles,
        "weeklyMin": weekly_min,
        "monthlyMin": monthly_min,
        "annualMin": annual_min,
        "lifetimeMin": lifetime_min,
        "consumableMin": consumable_min,
        "weeklyAnnualMin": weekly_annual_min,
        "weeklyAnnualMax": weekly_annual_max,
        "weeklyToAnnualRatio": weekly_to_annual,
        "weeklyToMonthlyRatio": weekly_to_monthly,
        "annualVsMonthlySavePct": annual_save_pct,
        "lifetimePaybackYears": lifetime_payback,
        "trialDaysOptions": trial_opts,
        "discountSkuCount": discount_count,
        "strategyTags": strategy_tags,
        "regionMatrix": region_matrix,
    }


def pricing_summary(app):
    """返回供应用库列表、MCP 汇总及竞品对比使用的轻量定价摘要。"""
    full = analyze_app_pricing(app)
    rm = full.get("regionMatrix") or {}
    return {
        "iapCount": len(full["items"]),
        "cycles": full["cycles"],
        "hasWeekly": "weekly" in full["byCycle"],
        "hasMonthly": "monthly" in full["byCycle"],
        "hasAnnual": "annual" in full["byCycle"],
        "hasLifetime": "lifetime" in full["byCycle"],
        "hasConsumable": "consumable" in full["byCycle"],
        "weeklyMin": full["weeklyMin"],
        "monthlyMin": full["monthlyMin"],
        "annualMin": full["annualMin"],
        "lifetimeMin": full["lifetimeMin"],
        "consumableMin": full["consumableMin"],
        "weeklyToAnnualRatio": full["weeklyToAnnualRatio"],
        "weeklyToMonthlyRatio": full["weeklyToMonthlyRatio"],
        "annualVsMonthlySavePct": full["annualVsMonthlySavePct"],
        "lifetimePaybackYears": full["lifetimePaybackYears"],
        "trialDaysOptions": full["trialDaysOptions"],
        "discountSkuCount": full["discountSkuCount"],
        "strategyTags": full["strategyTags"],
        "snapshotCount": len(rm.get("countries") or []),
    }
