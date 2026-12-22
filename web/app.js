/* App 拆解库 前端（原生 JS，零构建依赖） */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeHttpUrl = (u) => {
  const raw = String(u ?? "").trim();
  if (!raw) return "";
  try {
    const p = new URL(raw, location.origin);
    return (p.protocol === "http:" || p.protocol === "https:") ? p.href : "";
  } catch {
    return "";
  }
};
const view = $("#view");

/* 统一线性矢量图标库 */
const ICONS = {
  search: `<circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>`,
  plus: `<path d="M12 5v14M5 12h14"/>`,
  rows: `<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/>`,
  grid: `<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>`,
  crown: `<path d="M3 18h18l-1.5-10-4.5 4-3-6-3 6-4.5-4L3 18z"/>`,
  smartphone: `<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M10 18h4"/>`,
  upload: `<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>`,
  download: `<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>`,
  refresh: `<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>`,
  trash: `<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/>`,
  copy: `<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>`,
  play: `<polygon points="6 4 20 12 6 20 6 4"/>`,
  stop: `<rect x="6" y="6" width="12" height="12" rx="2"/>`,
  camera: `<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>`,
  back: `<polyline points="15 18 9 12 15 6"/>`,
  chevronRight: `<polyline points="9 18 15 12 9 6"/>`,
  sun: `<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>`,
  moon: `<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>`,
  sparkles: `<path d="M12 3l1.8 4.2L18 9l-4.2 1.8L12 15l-1.8-4.2L6 9l4.2-1.8L12 3z"/><path d="M5 17l.9 2.1L8 20l-2.1.9L5 23l-.9-2.1L2 20l2.1-.9L5 17z"/>`,
  flame: `<path d="M12 2c1 4-2 6-2 10a4 4 0 0 0 8 0c0-3-2-5-2-8 2 2 4 4.5 4 8a8 8 0 1 1-16 0c0-4.5 4-7.5 8-10z"/>`,
  layers: `<path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>`,
  external: `<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>`,
  more: `<circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/><circle cx="5" cy="12" r="1.4"/>`,
  sliders: `<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>`,
  check: `<polyline points="20 6 9 17 4 12"/>`,
  clock: `<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>`,
  bookmark: `<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>`,
  message: `<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>`,
  globe: `<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>`,
  blueprint: `<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>`,
  inbox: `<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>`,
  x: `<path d="M18 6L6 18M6 6l12 12"/>`,
};
const ico = (name, size = 15, cls = "") =>
  `<svg${cls ? ` class="${cls}"` : ""} width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;

const S = {
  tags: [], tagName: {}, chapterTypes: [], chapterTypeMap: {}, patterns: [], patternMap: {},
  placements: [], placementMap: {}, journeyNodes: [], watchConfig: {},
  reviewPainTopics: [], reviewPainMap: {}, teardownFields: [], chromeAvailable: false,
  cycles: {}, languages: [], langMap: {}, countryDefaultLang: {},
  storeCountries: [
    { code: "us", label: "US 美国", currency: "USD" },
    { code: "cn", label: "CN 中国大陆", currency: "CNY" },
    { code: "tw", label: "TW 中国台湾", currency: "TWD" },
    { code: "hk", label: "HK 中国香港", currency: "HKD" },
    { code: "jp", label: "JP 日本", currency: "JPY" },
    { code: "gb", label: "GB 英国", currency: "GBP" },
    { code: "kr", label: "KR 韩国", currency: "KRW" },
    { code: "de", label: "DE 德国", currency: "EUR" },
    { code: "fr", label: "FR 法国", currency: "EUR" },
    { code: "ca", label: "CA 加拿大", currency: "CAD" },
    { code: "au", label: "AU 澳大利亚", currency: "AUD" },
    { code: "sg", label: "SG 新加坡", currency: "SGD" },
    { code: "es", label: "ES 西班牙", currency: "EUR" },
    { code: "it", label: "IT 意大利", currency: "EUR" },
    { code: "br", label: "BR 巴西", currency: "BRL" },
    { code: "in", label: "IN 印度", currency: "INR" },
    { code: "mx", label: "MX 墨西哥", currency: "MXN" },
    { code: "nl", label: "NL 荷兰", currency: "EUR" },
  ],
  appsCache: [],
  blueprints: { activeSlug: "", list: [], previewTab: "prd", lastExport: null },
  devices: [], udid: localStorage.udid || null,
  lib: { q: "", cat: "", tag: "", pattern: "", dev: "", lang: "", paywallModel: "", onboardBand: "", pricingFlag: "", sort: "added", paywallFirst: false, scene: "all", mode: localStorage.libMode || "showcase", showMoreFilters: false },
  screens: { mode: "captures", tag: "", pattern: "", app: "", dev: "", lang: "", q: "", aso: { cat: "", country: "", q: "", top3: false } },
  compare: { selected: [], matrixFilter: "all", mode: "cross", diffBid: "", diffA: "", diffB: "" },
  trialsFilter: "all",
  activeColId: localStorage.activeColId || "",
  collectTarget: null,
  appViewMode: {},
  cap: {
    selected: null, filter: "", apps: [], newBids: new Set(), sessionName: "未订阅态 · 引导与付费墙",
    launch: true, sens: 0.02, cropBezel: true, autoTag: true, actionTriggered: true, recordVideo: true,
    allowPermissions: true, autoExplore: true, maxSteps: 20, subState: "free", pairedSessionId: "", tab: "live", listFilter: "all",
    country: "us", storePlatform: "ios", webUrl: "", launchLang: "", journey: null, liveNote: "",
  },
  lb: { list: [], i: 0, mode: "img" },
};

async function api(path, opts = {}) {
  const method = opts.method || "GET";
  const maxTries = method === "GET" ? 3 : 1;
  for (let attempt = 1; attempt <= maxTries; attempt++) {
    const o = { method, headers: {} };
    if (opts.rawBody !== undefined) {
      o.body = opts.rawBody;
    } else if (opts.body !== undefined) {
      o.body = JSON.stringify(opts.body);
      o.headers["Content-Type"] = "application/json";
    }
    let timer;
    if (opts.timeoutMs) {
      const ac = new AbortController();
      o.signal = ac.signal;
      timer = setTimeout(() => ac.abort(), opts.timeoutMs);
    }
    try {
      const r = await fetch("/api/" + path, o);
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(data.error || r.statusText);
      return data;
    } catch (err) {
      const isNetErr = err && (err.name === "TypeError" || /Load failed|Failed to fetch|NetworkError/i.test(err.message || ""));
      if (isNetErr && attempt < maxTries) {
        await new Promise((res) => setTimeout(res, 650 * attempt));
        continue;
      }
      throw err;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }
}
function toast(msg, err = false) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast" + (err ? " err" : "");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), err ? 5000 : 2400);
}
const storeCountryOptions = () => (S.storeCountries && S.storeCountries.length) ? S.storeCountries : [
  { code: "us", label: "US 美国", currency: "USD" },
  { code: "cn", label: "CN 中国大陆", currency: "CNY" },
  { code: "tw", label: "TW 中国台湾", currency: "TWD" },
  { code: "hk", label: "HK 中国香港", currency: "HKD" },
  { code: "jp", label: "JP 日本", currency: "JPY" },
  { code: "gb", label: "GB 英国", currency: "GBP" },
  { code: "kr", label: "KR 韩国", currency: "KRW" },
];
const fmtNum = (n) => n == null ? "-" : n >= 1e4 ? (n / 1e4).toFixed(n >= 1e5 ? 0 : 1) + " 万" : String(n);
const curSym = (c) => ({
  CNY: "¥", USD: "$", HKD: "HK$", JPY: "¥", GBP: "£", EUR: "€", TWD: "NT$",
  KRW: "₩", CAD: "CA$", AUD: "A$", SGD: "S$", BRL: "R$", INR: "₹", MXN: "MX$",
}[c] || "");
const tagChip = (t) => `<span class="tag ${esc(t)}">${esc(S.tagName[t] || t)}</span>`;
const chTypeObj = (ct) => S.chapterTypeMap[ct] || { id: ct, name: ct || "其他", color: "neutral" };
const chColorClass = (ct) => `ch-c-${chTypeObj(ct).color || "neutral"}`;
const chTypeName = (ct) => chTypeObj(ct).name;
function patternChip(pid, clickable = false) {
  const p = S.patternMap[pid] || { id: pid, name: pid, group: "onboarding", desc: "" };
  const gCls = p.group === "monetize" ? "g-monetize"
    : p.group === "growth" ? "g-growth"
    : p.group === "retention" ? "g-retention"
    : p.group === "post" ? "g-post" : "";
  if (clickable) {
    return `<button type="button" class="pattern-pill ${gCls}" data-pat="${esc(pid)}" title="${esc(p.desc || p.name)}">${esc(p.name)}</button>`;
  }
  return `<span class="pattern-pill static ${gCls}" title="${esc(p.desc || p.name)}">${esc(p.name)}</span>`;
}
function fmtDec(v) {
  if (v == null || !Number.isFinite(Number(v))) return "-";
  const n = Number(v);
  return n >= 100 ? n.toLocaleString("en-US", { maximumFractionDigits: 0 }) : n.toFixed(2).replace(/\.00$/, "");
}
function pricingAnchorPillHtml(a) {
  const ps = a?.pricingSummary;
  if (!ps) return "";
  if (ps.weeklyToAnnualRatio >= 1.5) {
    return `<span class="pricing-anchor-pill" title="周付年化与年付价对比倍数">周付锚 ${ps.weeklyToAnnualRatio}×</span>`;
  }
  if (ps.weeklyToMonthlyRatio >= 1.2) {
    return `<span class="pricing-anchor-pill" title="周付折算月价与月付价对比倍数">周/月 ${ps.weeklyToMonthlyRatio}×</span>`;
  }
  if (ps.annualVsMonthlySavePct > 0) {
    return `<span class="pricing-anchor-pill" title="年付相比月付省幅">年付省 ${ps.annualVsMonthlySavePct}%</span>`;
  }
  return "";
}
function changeBadgePillHtml(a) {
  if (!a?.changeCount) return "";
  return `<span class="change-badge-pill" title="已监测到商店版本、定价或宣传图变更">${a.changeCount} 次异动</span>`;
}
function funnelMiniHtml(a) {
  const f = a?.funnel;
  if (!f || !f.totalFrames) return "";
  const parts = [`引导 ${f.onboardingSteps || 0} 步`];
  if (f.quizSteps) parts.push(`问卷 ${f.quizSteps} 题`);
  if (f.firstPaywallStep) {
    const modelShort = f.paywallModel === "hard" ? "Hard" : f.paywallModel === "soft" ? "Soft" : "墙";
    parts.push(`首墙 #${f.firstPaywallStep} (${modelShort})`);
  } else {
    parts.push(f.paywallModelLabel || "无付费墙");
  }
  const topPats = (a.patterns || []).slice(0, 3).map((p) => patternChip(p, false)).join("");
  return `<div class="tagline"><span class="funnel-mini">${esc(parts.join(" · "))}</span>${topPats}</div>`;
}
function funnelBarHtml(summary) {
  const f = summary?.funnel;
  if (!f || !f.totalFrames) return "";
  const firstPw = f.firstPaywallStep
    ? `#${f.firstPaywallStep} <span class="muted small" style="font-weight:500">(${f.firstPaywallTime ?? 0}s)</span>`
    : `<span class="muted">未触发</span>`;
  return `
    <div class="funnel-bar">
      <div class="funnel-kpis">
        <div class="funnel-kpi"><span class="fk-l">引导步数</span><span class="fk-v">${f.onboardingSteps ?? 0} 步</span></div>
        <div class="funnel-kpi"><span class="fk-l">问卷筛选</span><span class="fk-v">${f.quizSteps ?? 0} 题</span></div>
        <div class="funnel-kpi"><span class="fk-l">首堵付费墙</span><span class="fk-v">${firstPw}</span></div>
        <div class="funnel-kpi"><span class="fk-l">变现机制</span><span class="fk-v">${esc(f.paywallModelLabel || "未定型")}</span></div>
      </div>
      <div class="funnel-pats">
        ${(f.patterns || []).length
          ? (f.patterns || []).map((p) => patternChip(p, true)).join("")
          : `<span class="muted small">暂未触发特定转化套路</span>`}
      </div>
    </div>`;
}
function parseShortNum(raw) {
  const s = String(raw ?? "").trim().replace(/[$,，\s]/g, "").toLowerCase();
  if (!s) return null;
  const m = s.match(/^(-?\d+(?:\.\d+)?)([kmw万]?)$/);
  if (!m) {
    const n = Number(s);
    return Number.isFinite(n) && n >= 0 ? n : null;
  }
  const base = Number(m[1]);
  if (!Number.isFinite(base) || base < 0) return null;
  const mult = m[2] === "k" ? 1e3 : m[2] === "m" ? 1e6 : (m[2] === "w" || m[2] === "万") ? 1e4 : 1;
  return Math.round(base * mult * 100) / 100;
}
function fmtMoneyCompact(n) {
  if (n == null || !Number.isFinite(Number(n))) return "-";
  const v = Number(n);
  if (v >= 1e6) return `$${(v / 1e6).toFixed(2).replace(/\.?0+$/, "")}M`;
  if (v >= 1e3) return `$${(v / 1e3).toFixed(1).replace(/\.0$/, "")}K`;
  return `$${v >= 10 ? Math.round(v) : v.toFixed(2).replace(/\.?0+$/, "")}`;
}
function fmtCountCompact(n) {
  if (n == null || !Number.isFinite(Number(n))) return "-";
  const v = Number(n);
  if (v >= 1e6) return `${(v / 1e6).toFixed(2).replace(/\.?0+$/, "")}M`;
  if (v >= 1e4) return `${(v / 1e4).toFixed(1).replace(/\.0$/, "")} 万`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1).replace(/\.0$/, "")}K`;
  return String(Math.round(v));
}
function calcRpd(rev, dl) {
  const r = Number(rev), d = Number(dl);
  if (!Number.isFinite(r) || !Number.isFinite(d) || r < 0 || d <= 0) return null;
  return Math.round((r / d) * 100) / 100;
}
function revMiniPillHtml(a) {
  const rev = a?.estRevenue, dl = a?.estDownloads;
  const rpd = a?.rpd ?? calcRpd(rev, dl);
  if (rev == null && dl == null) return "";
  const parts = [];
  if (rev != null) parts.push(`月收 ${fmtMoneyCompact(rev)}`);
  if (dl != null) parts.push(`下载 ${fmtCountCompact(dl)}`);
  if (rpd != null) parts.push(`RPD $${rpd.toFixed(2)}`);
  return `<span class="rev-mini-pill" title="手工估算商业数据">${esc(parts.join(" · "))}</span>`;
}
const appTargetLang = (a) => a?.targetLanguage || S.countryDefaultLang[(a?.storeCountry || "").toLowerCase()] || "";
const langLabel = (id) => (id && S.langMap[id]?.name) || id || "";
const langShort = (id) => (id && S.langMap[id]?.short) || (id ? id.split("-")[0].toUpperCase() : "");
const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

function iosSwitch(id, checked, label) {
  return `<label class="ios-switch"><input type="checkbox" id="${id}" ${checked ? "checked" : ""}><span class="track"></span><span>${label}</span></label>`;
}

async function refreshTrialBadge() {
  const b = $("#trialBadge");
  if (!b) return;
  try {
    const { summary } = await api("trials");
    if (!summary) return;
    if (summary.urgentCount > 0) {
      b.textContent = String(summary.urgentCount);
      b.className = "nav-badge urgent";
      b.title = `${summary.urgentCount} 条试用今天/明天到期急需取消`;
    } else if (summary.activeCount > 0) {
      b.textContent = String(summary.activeCount);
      b.className = "nav-badge";
      b.title = `${summary.activeCount} 条进行中的免费试用待取消`;
    } else {
      b.className = "nav-badge hidden";
    }
  } catch {}
}

/* 全局单击关闭浮层菜单 */
document.addEventListener("click", () => {
  const menu = $("#appMoreMenu");
  if (menu && !menu.classList.contains("hidden")) {
    menu.classList.add("hidden");
    $("#appMoreBtn")?.setAttribute("aria-expanded", "false");
  }
});

/* ---------------- 路由 ---------------- */
let macAppsPollTimer = null;
let lastCapKey = "";
let lastW2aKey = "";
let lastFrames = -1;
async function route() {
  clearInterval(macAppsPollTimer);
  macAppsPollTimer = null;
  clearTimeout(capTimer);
  view.onclick = null;
  lastCapKey = "";
  lastW2aKey = "";
  lastFrames = -1;
  const h = location.hash.slice(1) || "/";
  const [hPath, hQuery = ""] = h.split("?");
  const qParams = new URLSearchParams(hQuery);
  const [, page, arg] = hPath.split("/");
  const nav = page === "screens" ? "screens"
    : page === "collections" ? "collections"
    : page === "blueprints" ? "blueprints"
    : page === "capture" ? "capture"
    : page === "compare" ? "compare"
    : page === "trials" ? "trials"
    : "library";
  const pageTitles = {
    library: "应用库 · App 拆解库",
    screens: "截图库 · App 拆解库",
    collections: "灵感板 · App 拆解库",
    compare: "竞品对比 · App 拆解库",
    blueprints: "立项蓝图 · App 拆解库",
    capture: "采集台 · App 拆解库",
    trials: "IAP 试用记录 · App 拆解库",
  };
  document.title = page === "app" ? "应用详情 · App 拆解库" : (pageTitles[nav] || "App 拆解库");
  $$(".top-nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === nav));
  try {
    if (page === "app" && arg) await renderApp(decodeURIComponent(arg));
    else if (page === "screens") await renderScreens();
    else if (page === "collections") await renderCollections();
    else if (page === "compare") await renderCompare();
    else if (page === "blueprints") await renderBlueprints(arg ? decodeURIComponent(arg) : "");
    else if (page === "trials") await renderTrials(qParams.get("add") || "", qParams);
    else if (page === "capture") await renderCapture(arg ? decodeURIComponent(arg) : null, qParams);
    else await renderLibrary();
  } catch (e) {
    view.innerHTML = `<div class="empty">
      <div>加载失败：${esc(e.message)}</div>
      <div style="margin-top:12px"><button type="button" class="btn sm" id="retryRouteBtn">🔄 重新连接本地服务</button></div>
    </div>`;
    $("#retryRouteBtn")?.addEventListener("click", () => route());
  }
}
window.addEventListener("hashchange", route);

/* ---------------- 应用库 ---------------- */
function buildActiveTrialMap(trials) {
  const rank = { overdue: 3, urgent: 2, active: 1 };
  const map = {};
  (trials || []).forEach((t) => {
    if (!t.bundleId || t.status === "cancelled" || t.urgency === "expired") return;
    const prev = map[t.bundleId];
    if (!prev || (rank[t.urgency] || 0) > (rank[prev.urgency] || 0)) map[t.bundleId] = t;
  });
  return map;
}

async function renderLibrary() {
  const [{ apps }, trialsRes] = await Promise.all([
    api("apps"),
    api("trials").catch(() => ({ trials: [] })),
  ]);
  S.appsCache = apps;
  const trialByBid = buildActiveTrialMap(trialsRes?.trials);
  const cats = [...new Set(apps.map((a) => a.category).filter(Boolean))].sort();
  const devModels = [...new Set(apps.flatMap((a) => a.devices || []).filter(Boolean))].sort();
  const appLangs = [...new Set(apps.map((a) => appTargetLang(a)).filter(Boolean))];
  const patSet = new Set(apps.flatMap((a) => a.patterns || []).filter(Boolean));
  const appPatterns = S.patterns.filter((p) => patSet.has(p.id));
  const totalScreens = apps.reduce((s, a) => s + a.screenCount, 0);

  const scenes = [
    { id: "all", icon: "layers", name: "全部应用", count: apps.length },
    { id: "captured", icon: "smartphone", name: "已录真机流程", count: apps.filter((a) => a.screenCount > 0).length },
    { id: "paywall", icon: "crown", name: "含付费墙 / 优惠", count: apps.filter((a) => a.tagCounts.paywall || a.tagCounts.offer).length },
    { id: "popular", icon: "flame", name: "高热度 (1万+)", count: apps.filter((a) => (a.ratingCount || 0) >= 10000).length },
    { id: "multi_sku", icon: "sparkles", name: "多档订阅 (5+)", count: apps.filter((a) => a.iapCount >= 5).length },
    { id: "web2app", icon: "globe", name: "Web2App 漏斗", count: apps.filter((a) => a.hasWebFlow || a.webFunnelUrl).length },
  ];

  const extraFilterCount = [
    S.lib.tag, S.lib.pattern, S.lib.dev, S.lib.lang,
    S.lib.paywallModel, S.lib.onboardBand, S.lib.pricingFlag,
  ].filter(Boolean).length;
  const drawerOpen = S.lib.showMoreFilters || extraFilterCount > 0;
  const hasSecondaryOpts = true;

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>应用库</h1>
        <div class="page-sub">已收录 <b>${apps.length}</b> 款 App · 共拆解 <b>${totalScreens}</b> 个页面 · 点击画面可放大标注与复制 OCR 文案</div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn soft" id="openStoreAddBtn" title="搜索 App Store、粘贴商店链接或批量导入应用">${ico("search", 14)} 搜 App Store</button>
        <button type="button" class="btn ghost" id="batchRevBtn" title="粘贴 CSV / 表格一键批量导入月营收、月下载与 RPD">${ico("upload", 14)} 导入营收</button>
        <button type="button" class="btn ghost" id="refreshAllBtn" title="一键同步全部已收录 App 的最新商店评分、版本与内购价格">${ico("refresh", 14)} 更新商店数据</button>
        <div class="segmented" id="modeSeg" title="切换展示视图">
          <button type="button" data-m="showcase" class="${S.lib.mode === "showcase" ? "on" : ""}">${ico("rows", 14)} 画廊</button>
          <button type="button" data-m="grid" class="${S.lib.mode === "grid" ? "on" : ""}">${ico("grid", 14)} 网格</button>
          <button type="button" data-m="publishers" class="${S.lib.mode === "publishers" ? "on" : ""}">${ico("layers", 14)} 发行商矩阵</button>
        </div>
        <a class="btn" href="#/capture">${ico("plus", 15)} 采集 / 导入</a>
      </div>
    </div>

    <div class="scene-tabs" role="tablist" aria-label="快捷筛选">
      ${scenes.map((sc) => `
        <button type="button" class="scene-tab ${S.lib.scene === sc.id ? "on" : ""}" data-scene="${sc.id}">
          ${ico(sc.icon, 14)}<span>${sc.name}</span><span class="cnt">${sc.count}</span>
        </button>`).join("")}
    </div>

    <div class="filter-bar">
      <div class="input-icon">
        ${ico("search", 15)}
        <input type="search" id="q" placeholder="搜索 App 名称 / 副标题 / 开发者 / Bundle ID" value="${esc(S.lib.q)}">
      </div>
      ${cats.length > 1 ? `<select id="cat"><option value="">全部分类</option>${cats.map((c) => `<option ${c === S.lib.cat ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>` : ""}
      <select id="sort" title="排序方式">
        ${[["added", "最近添加"], ["captured", "最近采集"], ["ratings", "评分数（热度）"], ["rating", "评分"], ["release", "上架时间（新→旧）"],
           ["screens", "页面数"], ["iap", "最高内购价"], ["estRevenue", "月估算营收"], ["estDownloads", "月估算下载"], ["rpd", "RPD（单下载营收）"], ["name", "名称 A-Z"]].map(([v, n]) => `<option value="${v}" ${v === S.lib.sort ? "selected" : ""}>${n}</option>`).join("")}
      </select>
      ${hasSecondaryOpts ? `<button type="button" id="moreFilterBtn" class="toggle-btn ${drawerOpen ? "on" : ""}">${ico("sliders", 14)} 更多筛选${extraFilterCount ? ` (${extraFilterCount})` : ""}</button>` : ""}
      <div class="spacer"></div>
      <button type="button" id="resetLibBtn" class="btn subtle sm hidden">${ico("x", 13)} 重置筛选</button>
      <button type="button" id="pwFirst" class="toggle-btn ${S.lib.paywallFirst ? "on" : ""}" title="优先展示付费墙和优惠页">${ico("crown", 14)} 付费墙优先</button>
      ${hasSecondaryOpts ? `
      <div id="libFilterDrawer" class="filter-drawer ${drawerOpen ? "" : "hidden"}">
        <select id="pwModelF" title="按付费墙形态筛选">
          <option value="">全部付费墙形态</option>
          <option value="hard" ${S.lib.paywallModel === "hard" ? "selected" : ""}>硬付费墙 (Hard)</option>
          <option value="soft" ${S.lib.paywallModel === "soft" ? "selected" : ""}>软付费墙 (Soft)</option>
          <option value="freemium" ${S.lib.paywallModel === "freemium" ? "selected" : ""}>免费 / 延后付费</option>
        </select>
        <select id="obBandF" title="按冷启动引导步数区间筛选">
          <option value="">全部引导步数</option>
          <option value="short" ${S.lib.onboardBand === "short" ? "selected" : ""}>短引导 (≤5 步)</option>
          <option value="mid" ${S.lib.onboardBand === "mid" ? "selected" : ""}>中等引导 (6–10 步)</option>
          <option value="long" ${S.lib.onboardBand === "long" ? "selected" : ""}>长漏斗 (&gt;10 步)</option>
        </select>
        <select id="priceFlagF" title="按定价特征与数据完备度筛选">
          <option value="">全部定价与情报</option>
          <option value="weekly" ${S.lib.pricingFlag === "weekly" ? "selected" : ""}>含周付定锚</option>
          <option value="lifetime" ${S.lib.pricingFlag === "lifetime" ? "selected" : ""}>含终身买断</option>
          <option value="discount" ${S.lib.pricingFlag === "discount" ? "selected" : ""}>含折扣 / 挽留 SKU</option>
          <option value="multi_region" ${S.lib.pricingFlag === "multi_region" ? "selected" : ""}>已抓多区快照 (2+)</option>
          <option value="has_rev" ${S.lib.pricingFlag === "has_rev" ? "selected" : ""}>已填营收 / RPD</option>
          <option value="has_change" ${S.lib.pricingFlag === "has_change" ? "selected" : ""}>有商店异动记录</option>
        </select>
        ${S.tags.length ? `<select id="tagf"><option value="">全部页面类型</option>${S.tags.map((t) => `<option value="${esc(t.id)}" ${t.id === S.lib.tag ? "selected" : ""}>含「${esc(t.name)}」</option>`).join("")}</select>` : ""}
        ${appPatterns.length ? `<select id="patf"><option value="">全部转化套路</option>${appPatterns.map((p) => `<option value="${esc(p.id)}" ${p.id === S.lib.pattern ? "selected" : ""}>含「${esc(p.name)}」</option>`).join("")}</select>` : ""}
        ${devModels.length ? `<select id="devf"><option value="">全部采集机型</option>${devModels.map((dm) => `<option value="${esc(dm)}" ${dm === S.lib.dev ? "selected" : ""}>${esc(dm)}</option>`).join("")}</select>` : ""}
        ${appLangs.length ? `<select id="langf"><option value="">全部地区 / 语言</option>${appLangs.map((l) => `<option value="${esc(l)}" ${l === S.lib.lang ? "selected" : ""}>${esc(langLabel(l))}</option>`).join("")}</select>` : ""}
      </div>` : ""}
    </div>

    <div id="libBody"></div>`;

  const appByBid = Object.fromEntries(apps.map((a) => [a.bundleId, a]));

  const syncResetBtn = () => {
    const dirty = !!(S.lib.q || S.lib.cat || S.lib.tag || S.lib.pattern || S.lib.dev || S.lib.lang
      || S.lib.paywallModel || S.lib.onboardBand || S.lib.pricingFlag || S.lib.scene !== "all" || S.lib.paywallFirst);
    $("#resetLibBtn")?.classList.toggle("hidden", !dirty);
    const cnt = [S.lib.tag, S.lib.pattern, S.lib.dev, S.lib.lang, S.lib.paywallModel, S.lib.onboardBand, S.lib.pricingFlag].filter(Boolean).length;
    if ($("#moreFilterBtn")) {
      const open = !$("#libFilterDrawer")?.classList.contains("hidden");
      $("#moreFilterBtn").classList.toggle("on", open || cnt > 0);
      $("#moreFilterBtn").innerHTML = `${ico("sliders", 14)} 更多筛选${cnt ? ` (${cnt})` : ""}`;
    }
  };

  const draw = () => {
    syncResetBtn();
    const q = S.lib.q.toLowerCase();
    let list = apps.filter((a) => {
      if (q && !(a.name || "").toLowerCase().includes(q)
          && !(a.subtitle || "").toLowerCase().includes(q)
          && !(a.developer || "").toLowerCase().includes(q)
          && !a.bundleId.toLowerCase().includes(q)) return false;
      if (S.lib.cat && a.category !== S.lib.cat) return false;
      if (S.lib.tag && !a.tagCounts[S.lib.tag]) return false;
      if (S.lib.pattern && !(a.patterns || []).includes(S.lib.pattern)) return false;
      if (S.lib.dev && !(a.devices || []).includes(S.lib.dev)) return false;
      if (S.lib.lang && appTargetLang(a) !== S.lib.lang) return false;
      if (S.lib.paywallModel && a.funnel?.paywallModel !== S.lib.paywallModel) return false;
      if (S.lib.onboardBand) {
        if (!a.funnel?.totalFrames) return false;
        const steps = a.funnel.onboardingSteps || 0;
        if (S.lib.onboardBand === "short" && steps > 5) return false;
        if (S.lib.onboardBand === "mid" && (steps < 6 || steps > 10)) return false;
        if (S.lib.onboardBand === "long" && steps <= 10) return false;
      }
      if (S.lib.pricingFlag) {
        const ps = a.pricingSummary || {};
        if (S.lib.pricingFlag === "weekly" && !ps.hasWeekly) return false;
        if (S.lib.pricingFlag === "lifetime" && !ps.hasLifetime) return false;
        if (S.lib.pricingFlag === "discount" && !(ps.discountSkuCount > 0)) return false;
        if (S.lib.pricingFlag === "multi_region" && !((a.snapshotCountries || []).length >= 2)) return false;
        if (S.lib.pricingFlag === "has_rev" && a.estRevenue == null && a.estDownloads == null) return false;
        if (S.lib.pricingFlag === "has_change" && !(a.changeCount > 0)) return false;
      }
      if (S.lib.scene === "captured" && !a.screenCount) return false;
      if (S.lib.scene === "paywall" && !(a.tagCounts.paywall || a.tagCounts.offer)) return false;
      if (S.lib.scene === "popular" && (a.ratingCount || 0) < 10000) return false;
      if (S.lib.scene === "multi_sku" && a.iapCount < 5) return false;
      if (S.lib.scene === "web2app" && !(a.hasWebFlow || a.webFunnelUrl)) return false;
      return true;
    });
    const numDesc = (fn) => (a, b) => {
      const va = fn(a), vb = fn(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      return vb - va;
    };
    const by = {
      added: (a, b) => (b.addedAt || "").localeCompare(a.addedAt || ""),
      captured: (a, b) => (b.lastCapturedAt || "").localeCompare(a.lastCapturedAt || ""),
      ratings: (a, b) => (b.ratingCount || 0) - (a.ratingCount || 0),
      rating: (a, b) => (b.rating || 0) - (a.rating || 0),
      release: (a, b) => (b.releaseDate || "").localeCompare(a.releaseDate || ""),
      screens: (a, b) => b.screenCount - a.screenCount,
      iap: (a, b) => (b.iapMax || 0) - (a.iapMax || 0),
      estRevenue: numDesc((x) => x.estRevenue),
      estDownloads: numDesc((x) => x.estDownloads),
      rpd: numDesc((x) => x.rpd ?? calcRpd(x.estRevenue, x.estDownloads)),
      name: (a, b) => (a.name || "").localeCompare(b.name || "", "zh"),
    }[S.lib.sort];
    list.sort((a, b) => {
      if (S.lib.paywallFirst) {
        const pa = (a.paywallPreview || []).length ? 1 : 0;
        const pb = (b.paywallPreview || []).length ? 1 : 0;
        if (pb !== pa) return pb - pa;
      }
      return by(a, b);
    });

    const box = $("#libBody");
    if (S.lib.mode === "publishers") {
      box.className = "pub-list";
      renderPublishersView(box, draw);
      return;
    }
    if (!list.length) {
      box.className = "";
      box.innerHTML = `<div class="panel empty">${apps.length ? "没有符合当前筛选条件的应用" : "资料库还是空的。<br>连接 iPhone 或选择本机 Mac 应用，到「采集台」开始拆解吧。"}
        <div class="empty-actions">
          ${apps.length ? `<button type="button" class="btn ghost" id="emptyClearFilter">清空筛选条件</button>` : ""}
          <a class="btn" href="#/capture">${ico("plus", 15)} 去采集台</a>
        </div>
      </div>`;
      $("#emptyClearFilter")?.addEventListener("click", () => $("#resetLibBtn")?.click());
      return;
    }
    if (S.lib.mode === "grid") {
      box.className = "grid";
      box.innerHTML = list.map((a) => appCard(a, trialByBid[a.bundleId])).join("");
    } else {
      box.className = "showcase-list";
      box.innerHTML = list.map((a) => showcaseRow(a, trialByBid[a.bundleId])).join("");
    }
  };

  $$(".scene-tab").forEach((c) => (c.onclick = () => {
    S.lib.scene = c.dataset.scene;
    $$(".scene-tab").forEach((x) => x.classList.toggle("on", x === c));
    draw();
  }));
  $$("#modeSeg button").forEach((b) => (b.onclick = () => {
    S.lib.mode = localStorage.libMode = b.dataset.m;
    $$("#modeSeg button").forEach((x) => x.classList.toggle("on", x === b));
    if (S.lib.mode !== "publishers" && _pubDirtyApps) { _pubDirtyApps = false; renderLibrary(); }
    else draw();
  }));
  $("#q").oninput = debounce((e) => { S.lib.q = e.target.value; draw(); }, 150);
  if ($("#cat")) $("#cat").onchange = (e) => { S.lib.cat = e.target.value; draw(); };
  if ($("#pwModelF")) $("#pwModelF").onchange = (e) => { S.lib.paywallModel = e.target.value; draw(); };
  if ($("#obBandF")) $("#obBandF").onchange = (e) => { S.lib.onboardBand = e.target.value; draw(); };
  if ($("#priceFlagF")) $("#priceFlagF").onchange = (e) => { S.lib.pricingFlag = e.target.value; draw(); };
  if ($("#tagf")) $("#tagf").onchange = (e) => { S.lib.tag = e.target.value; draw(); };
  if ($("#patf")) $("#patf").onchange = (e) => { S.lib.pattern = e.target.value; draw(); };
  if ($("#devf")) $("#devf").onchange = (e) => { S.lib.dev = e.target.value; draw(); };
  if ($("#langf")) $("#langf").onchange = (e) => { S.lib.lang = e.target.value; draw(); };
  $("#sort").onchange = (e) => { S.lib.sort = e.target.value; draw(); };
  $("#pwFirst").onclick = (e) => { S.lib.paywallFirst = !S.lib.paywallFirst; e.currentTarget.classList.toggle("on", S.lib.paywallFirst); draw(); };
  $("#moreFilterBtn")?.addEventListener("click", () => {
    const dr = $("#libFilterDrawer");
    if (!dr) return;
    dr.classList.toggle("hidden");
    S.lib.showMoreFilters = !dr.classList.contains("hidden");
    syncResetBtn();
  });
  $("#resetLibBtn")?.addEventListener("click", () => {
    S.lib.q = ""; S.lib.cat = ""; S.lib.tag = ""; S.lib.pattern = ""; S.lib.dev = ""; S.lib.lang = "";
    S.lib.paywallModel = ""; S.lib.onboardBand = ""; S.lib.pricingFlag = "";
    S.lib.scene = "all"; S.lib.paywallFirst = false;
    $("#q").value = "";
    if ($("#cat")) $("#cat").value = "";
    if ($("#pwModelF")) $("#pwModelF").value = "";
    if ($("#obBandF")) $("#obBandF").value = "";
    if ($("#priceFlagF")) $("#priceFlagF").value = "";
    if ($("#tagf")) $("#tagf").value = "";
    if ($("#patf")) $("#patf").value = "";
    if ($("#devf")) $("#devf").value = "";
    if ($("#langf")) $("#langf").value = "";
    $("#pwFirst").classList.remove("on");
    $$(".scene-tab").forEach((x) => x.classList.toggle("on", x.dataset.scene === "all"));
    draw();
  });

  $("#openStoreAddBtn")?.addEventListener("click", () => openStoreAddModal("search", "", renderLibrary));
  $("#batchRevBtn")?.addEventListener("click", () => openBatchRevenueModal(renderLibrary));

  $("#refreshAllBtn").onclick = async () => {
    const btn = $("#refreshAllBtn");
    btn.disabled = true;
    toast("正在并发同步全部商店评分、版本与内购价格…");
    try {
      const res = await api("apps/refresh-all", { method: "POST", body: {} });
      const chCount = (res.changedApps || []).length;
      const failCount = (res.failed || []).length;
      const parts = [`已同步 ${res.updated} 款应用`];
      if (chCount) parts.push(`${chCount} 款检测到商店异动`);
      if (failCount) parts.push(`${failCount} 款同步失败`);
      toast(parts.join(" · "), failCount > 0 && res.updated === 0);
      renderLibrary();
    } catch (e) {
      toast(e.message, true);
      btn.disabled = false;
    }
  };

  $("#libBody").onclick = (e) => {
    const navBtn = e.target.closest(".track-nav");
    if (navBtn) {
      e.stopPropagation();
      const track = navBtn.closest(".track-wrap")?.querySelector(".showcase-track");
      if (track) track.scrollBy({ left: navBtn.classList.contains("next") ? 380 : -380, behavior: "smooth" });
      return;
    }
    const slide = e.target.closest(".phone-slide[data-fidx]");
    if (slide) {
      const bid = slide.closest("[data-bid]").dataset.bid;
      const app = appByBid[bid];
      const frames = getOrderedPreviewFrames(app);
      if (frames.length) {
        openLightbox(frames, +slide.dataset.fidx, renderLibrary);
        return;
      }
    }
    if (e.target.closest("a, button")) return;
    const card = e.target.closest("[data-bid]");
    if (card) location.hash = "#/app/" + encodeURIComponent(card.dataset.bid);
  };
  draw();
}

let _pubDirtyApps = false;
async function renderPublishersView(box, redraw) {
  box.innerHTML = `<div class="panel empty muted">正在聚合本地资料库发行商与产品线矩阵…</div>`;
  try {
    const { publishers } = await api("publishers");
    if (!$("#libBody") || S.lib.mode !== "publishers") return;
    const q = (S.lib.q || "").trim().toLowerCase();
    const cat = S.lib.cat || "";
    const filtered = (publishers || []).filter((p) => {
      if (cat && !(p.categories || []).includes(cat)) return false;
      if (!q) return true;
      return (p.developer || "").toLowerCase().includes(q)
        || (p.developerId || "").toLowerCase().includes(q)
        || (p.categories || []).some((c) => c.toLowerCase().includes(q))
        || (p.apps || []).some((a) => (a.name || "").toLowerCase().includes(q) || (a.bundleId || "").toLowerCase().includes(q));
    });
    if (!filtered.length) {
      box.className = "";
      box.innerHTML = `<div class="panel empty">没有符合当前筛选条件的发行商</div>`;
      return;
    }
    box.className = "pub-list";
    box.innerHTML = filtered.map((p) => {
      const devId = p.developerId || "";
      const key = p.developerKey || devId || p.developer;
      return `
      <div class="pub-card" data-pub-key="${esc(key)}">
        <div class="pub-head">
          <div class="pub-title">
            <span>${esc(p.developer)}</span>
            ${devId ? `<span class="badge">Dev #${esc(devId)}</span>` : ""}
            <span class="badge accent">已收录 ${p.appCount} 款</span>
            ${p.knownPortfolioCount > p.appCount ? `<span class="badge warn">商店已知 ${p.knownPortfolioCount}+ 款</span>` : ""}
            ${p.totalRatingCount ? `<span class="badge">${ico("sparkles", 11)} 总评 ${fmtCountCompact(p.totalRatingCount)}${p.avgRating ? ` · ★${p.avgRating}` : ""}</span>` : ""}
            ${p.totalScreens ? `<span class="badge">${p.totalScreens} 张实录截图</span>` : ""}
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${devId ? `<button type="button" class="btn sm ghost pub-expand-btn" data-dev="${esc(devId)}" data-country="${esc(p.storeCountry || "us")}">${ico("search", 13)} 查 App Store 全矩阵</button>` : ""}
            <button type="button" class="btn sm ghost pub-filter-btn" data-devname="${esc(p.developer)}">在库内筛选此厂商</button>
          </div>
        </div>
        <div class="pub-apps-row">
          ${(p.apps || []).map((a) => `
            <a class="pub-app-chip" href="#/app/${encodeURIComponent(a.bundleId)}">
              ${a.iconUrl ? `<img src="${esc(a.iconUrl)}" alt="">` : ""}
              <div style="min-width:0;flex:1">
                <div class="ellipsis" style="font-weight:600;font-size:13px">${esc(a.name)}</div>
                <div class="muted small ellipsis">${esc(a.category || a.platform)}${a.screenCount ? ` · ${a.screenCount}页` : ""}${a.estRevenue != null ? ` · ${fmtMoneyCompact(a.estRevenue)}/月` : ""}</div>
              </div>
            </a>
          `).join("")}
        </div>
        <div class="pub-portfolio-box hidden" data-pf-box="${esc(key)}"></div>
      </div>`;
    }).join("");

    $$(".pub-filter-btn", box).forEach((b) => {
      b.onclick = () => {
        S.lib.q = b.dataset.devname || "";
        S.lib.dev = "";
        S.lib.mode = localStorage.libMode = "showcase";
        if ($("#q")) $("#q").value = S.lib.q;
        if ($("#devf")) $("#devf").value = "";
        $$("#modeSeg button").forEach((x) => x.classList.toggle("on", x.dataset.m === "showcase"));
        if (_pubDirtyApps) { _pubDirtyApps = false; renderLibrary(); }
        else redraw();
      };
    });

    $$(".pub-expand-btn", box).forEach((b) => {
      b.onclick = async () => {
        const card = b.closest(".pub-card");
        const pfBox = card.querySelector(".pub-portfolio-box");
        const devId = b.dataset.dev;
        const country = b.dataset.country || "us";
        if (!pfBox.classList.contains("hidden") && pfBox.dataset.loaded === "1") {
          pfBox.classList.add("hidden");
          b.innerHTML = `${ico("search", 13)} 查 App Store 全矩阵`;
          return;
        }
        b.disabled = true;
        b.textContent = "查询 App Store…";
        try {
          const pf = await api(`publishers/${encodeURIComponent(devId)}/portfolio?country=${encodeURIComponent(country)}`);
          const list = pf.apps || [];
          pfBox.classList.remove("hidden");
          pfBox.dataset.loaded = "1";
          b.innerHTML = `${ico("x", 13)} 收起全矩阵 (${list.length})`;
          pfBox.innerHTML = `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
              <span class="small muted"><b>${esc(pf.developer || devId)}</b> · 商店 (${esc((pf.country || country).toUpperCase())}) 共查到 <b>${list.length}</b> 款在线应用（按热度排序）</span>
            </div>
            <div class="pub-portfolio-grid">
              ${list.map((it) => `
                <div class="pub-pf-item">
                  ${it.icon ? `<img src="${esc(it.icon)}" alt="">` : ""}
                  <div style="min-width:0;flex:1">
                    <div class="ellipsis" style="font-weight:600;font-size:12.5px" title="${esc(it.name)}">${esc(it.name)}</div>
                    <div class="muted small ellipsis">${esc(it.category || "-")} · ★${esc(it.rating)} (${fmtCountCompact(it.ratingCount)}) · ${esc(it.formattedPrice)}</div>
                    <div class="muted small ellipsis">v${esc(it.version || "-")} · 更新 ${esc(it.updatedDate || it.releaseDate || "-")}</div>
                  </div>
                  <div class="pf-act">
                    ${it.inLibrary
                      ? `<a class="btn sm ghost" href="#/app/${encodeURIComponent(it.bundleId)}">已在库 →</a>`
                      : `<button type="button" class="btn sm pub-add-btn" data-bid="${esc(it.bundleId)}" data-tid="${esc(it.trackId || "")}" data-name="${esc(it.name)}" data-country="${esc(it.country || country)}">${ico("plus", 12)} 入库</button>`}
                  </div>
                </div>
              `).join("")}
            </div>`;
          $$(".pub-add-btn", pfBox).forEach((ab) => {
            ab.onclick = async () => {
              ab.disabled = true;
              ab.textContent = "入库中…";
              try {
                await api("apps", {
                  method: "POST",
                  body: {
                    bundleId: ab.dataset.bid,
                    trackId: ab.dataset.tid || undefined,
                    name: ab.dataset.name,
                    country: ab.dataset.country || "us",
                  },
                });
                _pubDirtyApps = true;
                ab.parentElement.innerHTML = `<a class="btn sm ghost" href="#/app/${encodeURIComponent(ab.dataset.bid)}">已在库 →</a>`;
                toast("已收录 " + ab.dataset.name);
              } catch (err) {
                toast(err.message, true);
                ab.disabled = false;
                ab.textContent = "+ 入库";
              }
            };
          });
        } catch (err) {
          toast(err.message, true);
          b.innerHTML = `${ico("search", 13)} 查 App Store 全矩阵`;
        } finally {
          b.disabled = false;
        }
      };
    });
  } catch (err) {
    box.className = "";
    box.innerHTML = `<div class="panel empty">加载发行商矩阵失败：${esc(err.message)}</div>`;
  }
}

function splitBatchCols(line) {
  if (line.includes("\t")) return line.split("\t").map((s) => s.trim().replace(/^"|"$/g, ""));
  if (line.includes(";")) return line.split(";").map((s) => s.trim().replace(/^"|"$/g, ""));
  if (line.includes("|")) return line.split("|").map((s) => s.trim().replace(/^"|"$/g, ""));
  const out = [];
  let cur = "", inQ = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') inQ = !inQ;
    else if (ch === "," && !inQ) { out.push(cur.trim().replace(/^"|"$/g, "")); cur = ""; }
    else cur += ch;
  }
  out.push(cur.trim().replace(/^"|"$/g, ""));
  return out;
}

function parseBatchNum(raw) {
  let s = String(raw || "").trim().toLowerCase();
  if (!s || s === "-" || s === "null" || s === "n/a") return null;
  s = s.replace(/[$¥￥,\s]/g, "").replace(/usd|\/mo|\/月|\/m$/g, "");
  let mult = 1;
  if (s.endsWith("k") || s.endsWith("千")) { mult = 1e3; s = s.slice(0, -1); }
  else if (s.endsWith("m") || s.endsWith("百万")) { mult = 1e6; s = s.replace(/(m|百万)$/, ""); }
  else if (s.endsWith("w") || s.endsWith("万")) { mult = 1e4; s = s.slice(0, -1); }
  else if (s.endsWith("b") || s.endsWith("十亿")) { mult = 1e9; s = s.replace(/(b|十亿)$/, ""); }
  const n = Number(s);
  return Number.isFinite(n) && n >= 0 ? Math.round(n * mult) : null;
}

function openBatchRevenueModal(onDone) {
  const modal = $("#batchRevModal");
  if (!modal) return;
  const periodSel = $("#batchPeriodSel");
  const sourceInp = $("#batchSourceInp");
  const txt = $("#batchRevInput");
  const preview = $("#batchRevPreview");
  const summary = $("#batchRevSummary");
  const applyBtn = $("#batchRevApply");
  const apps = S.appsCache || [];

  const matchApp = (qRaw) => {
    const ql = (qRaw || "").trim().toLowerCase();
    if (!ql) return null;
    return apps.find((a) => a.bundleId.toLowerCase() === ql)
      || apps.find((a) => (a.name || "").toLowerCase() === ql)
      || apps.find((a) => (a.name || "").toLowerCase().includes(ql) || a.bundleId.toLowerCase().includes(ql))
      || null;
  };

  let validItems = [];
  const recompute = () => {
    const lines = (txt.value || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const period = periodSel.value || "近30天";
    const source = (sourceInp.value || "").trim() || "Sensor Tower";
    const rows = [];
    validItems = [];
    lines.forEach((line, idx) => {
      const cols = splitBatchCols(line);
      if (!cols.length || !cols[0]) return;
      const rev = cols.length >= 2 ? parseBatchNum(cols[1]) : null;
      const dl = cols.length >= 3 ? parseBatchNum(cols[2]) : null;
      if (idx === 0 && rev === null && dl === null && /app|name|bundle|应用|营收|收入|下载/i.test(line)) return;
      const matched = matchApp(cols[0]);
      const ok = !!(matched && (rev !== null || dl !== null));
      if (ok) {
        const item = { bundleId: matched.bundleId, estPeriod: period, estSource: source };
        if (rev !== null) item.estRevenue = rev;
        if (dl !== null) item.estDownloads = dl;
        validItems.push(item);
      }
      const rpd = (rev != null && dl && dl > 0) ? `$${(rev / dl).toFixed(2)}` : "-";
      rows.push({ rawQuery: cols[0], matched, rev, dl, rpd, ok });
    });

    if (!rows.length) {
      preview.innerHTML = `<div class="muted small" style="padding:12px">在上方粘贴数据后，将在此实时预览匹配与 RPD 计算结果</div>`;
      summary.textContent = "等待解析…";
      applyBtn.disabled = true;
      return;
    }
    const skipCnt = rows.length - validItems.length;
    summary.textContent = `已解析 ${rows.length} 行 · 可更新 ${validItems.length} 款${skipCnt ? `（跳过 ${skipCnt} 行未匹配或无数字）` : ""}`;
    applyBtn.disabled = !validItems.length;
    preview.innerHTML = `<table class="batch-preview-table">
      <thead><tr><th>输入名 / ID</th><th>匹配应用</th><th>月营收</th><th>月下载</th><th>估算 RPD</th></tr></thead>
      <tbody>${rows.map((r) => `<tr>
        <td>${esc(r.rawQuery)}</td>
        <td>${r.matched ? `<span style="color:var(--ok);font-weight:600">✓ ${esc(r.matched.name)}</span>` : `<span style="color:var(--danger)">✕ 未匹配库内应用</span>`}</td>
        <td>${r.rev != null ? `${fmtMoneyCompact(r.rev)}` : `<span class="muted">-</span>`}</td>
        <td>${r.dl != null ? fmtCountCompact(r.dl) : `<span class="muted">-</span>`}</td>
        <td>${esc(r.rpd)}</td>
      </tr>`).join("")}</tbody>
    </table>`;
  };

  txt.value = "";
  recompute();
  modal.classList.remove("hidden");
  setTimeout(() => txt.focus(), 20);

  const close = () => {
    modal.classList.add("hidden");
    document.removeEventListener("keydown", onEsc);
  };
  const onEsc = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onEsc);

  $("#batchRevClose").onclick = close;
  $("#batchRevCancel").onclick = close;
  modal.onclick = (e) => { if (e.target === modal) close(); };
  txt.oninput = recompute;
  periodSel.onchange = recompute;
  sourceInp.oninput = recompute;

  applyBtn.onclick = async () => {
    if (!validItems.length) return;
    applyBtn.disabled = true;
    applyBtn.textContent = "导入中…";
    try {
      const res = await api("apps/batch-revenue", { method: "POST", body: { items: validItems } });
      if (Array.isArray(res.apps)) S.appsCache = res.apps;
      toast(`已批量更新 ${res.updated} 款应用的商业估算数据`);
      close();
      if (onDone) onDone();
    } catch (err) {
      toast(err.message, true);
      applyBtn.disabled = false;
      applyBtn.textContent = "确认导入更新";
    }
  };
}

function classifyStoreInputPreview(raw) {
  const t = String(raw || "").trim();
  if (!t) return null;
  if (/^https?:\/\/(?:apps|itunes)\.apple\.com\//i.test(t)) {
    const cm = t.match(/apple\.com\/([a-z]{2})\/(?:app|developer|mac|story)\//i);
    const cTxt = cm ? `${cm[1].toUpperCase()} ` : "";
    if (/\/developer\//i.test(t)) return { kind: "developer", label: `${cTxt}开发者主页` };
    if (/\/id\d{5,14}/i.test(t) || /[?&]id=\d{5,14}/i.test(t)) return { kind: "track", label: `${cTxt}App 链接` };
    return { kind: "invalid", label: "未识别链接" };
  }
  if (/^(?:id)?\d{5,14}$/i.test(t)) return { kind: "track", label: "App ID" };
  if (/^[A-Za-z0-9-]+(?:\.[A-Za-z0-9_-]+)+$/.test(t) && !/\.(?:html?|php|png|jpe?g|mp4|mov|zip|pdf)$/i.test(t)) {
    return { kind: "bundle", label: "Bundle ID" };
  }
  return { kind: "query", label: "关键词" };
}

function openStoreAddModal(initialTab = "search", initialQuery = "", onDone = null) {
  const modal = $("#storeAddModal");
  if (!modal) return;
  const opts = storeCountryOptions();
  const fillCountrySel = (sel, val) => {
    if (!sel) return;
    sel.innerHTML = opts.map((c) => `<option value="${esc(c.code)}" ${c.code === val ? "selected" : ""}>${esc(c.label)}</option>`).join("");
  };
  fillCountrySel($("#saCountry"), S.cap.country || "us");
  fillCountrySel($("#saBatchCountry"), S.cap.country || "us");
  if ($("#saPlatform")) $("#saPlatform").value = S.cap.storePlatform || "ios";
  if ($("#saBatchPlatform")) $("#saBatchPlatform").value = S.cap.storePlatform || "ios";

  const setTab = (tab) => {
    const isBatch = tab === "batch";
    $$("#storeAddTabs button").forEach((b) => b.classList.toggle("on", b.dataset.sat === (isBatch ? "batch" : "search")));
    $("#storeAddSearchPane")?.classList.toggle("hidden", isBatch);
    $("#storeAddBatchPane")?.classList.toggle("hidden", !isBatch);
    $("#storeAddBatchFoot")?.classList.toggle("hidden", !isBatch);
  };
  setTab(initialTab);
  $$("#storeAddTabs button").forEach((b) => {
    b.onclick = () => {
      setTab(b.dataset.sat);
      if (b.dataset.sat === "batch") setTimeout(() => $("#saBatchInput")?.focus(), 20);
      else setTimeout(() => $("#saQuery")?.focus(), 20);
    };
  });

  const qEl = $("#saQuery");
  const hintEl = $("#saHint");
  const resEl = $("#saResults");
  const syncHint = () => {
    const raw = (qEl?.value || "").trim();
    const cls = classifyStoreInputPreview(raw);
    if (!cls || !hintEl) { hintEl?.classList.add("hidden"); return; }
    hintEl.classList.remove("hidden");
    hintEl.textContent = cls.kind === "track" ? `已识别为：${cls.label}（点击搜索将精准定位该应用）`
      : cls.kind === "bundle" ? `已识别为：Bundle ID（优先精准查库，未命中再搜关键词）`
      : cls.kind === "developer" ? `已识别为：${cls.label}（将列出该厂商全部在线应用）`
      : `按关键词搜索 App Store（也支持直接粘贴 apps.apple.com 链接或 Bundle ID）`;
  };
  if (qEl) {
    qEl.value = initialQuery || "";
    syncHint();
    qEl.oninput = syncHint;
  }

  let changedAny = false;
  const close = () => {
    modal.classList.add("hidden");
    document.removeEventListener("keydown", onEsc);
    if (changedAny && onDone) onDone();
  };
  const onEsc = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onEsc);
  $("#storeAddClose").onclick = close;
  $("#saBatchCancel").onclick = close;
  modal.onclick = (e) => { if (e.target === modal) close(); };

  const runSearch = async () => {
    const q = (qEl?.value || "").trim();
    if (!q) return toast("请输入关键词、链接或 ID", true);
    const c = $("#saCountry")?.value || "us";
    const p = $("#saPlatform")?.value || "ios";
    S.cap.country = c;
    S.cap.storePlatform = p;
    resEl.innerHTML = `<div class="muted small" style="padding:18px 8px;text-align:center">正在查询 App Store…</div>`;
    try {
      const { results } = await api(`search?q=${encodeURIComponent(q)}&country=${encodeURIComponent(c)}&platform=${encodeURIComponent(p)}`);
      const list = results || [];
      if (!list.length) {
        resEl.innerHTML = `<div class="muted small" style="padding:18px 8px;text-align:center">未搜索到匹配应用，可尝试切换地区（如 US / CN / JP / TW）或核对 ID</div>`;
        return;
      }
      resEl.innerHTML = list.map((r) => `
        <div class="store-res-item">
          <img src="${esc(r.icon || "")}" onerror="this.style.visibility='hidden'" alt="">
          <div class="store-res-meta">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <strong class="ellipsis" style="font-size:13.5px;max-width:260px">${esc(r.name)}</strong>
              <span class="country-pill">${esc((r.country || c).toUpperCase())}</span>
              ${r.fromDeveloper ? `<span class="badge accent">开发者作品</span>` : ""}
            </div>
            <div class="muted small ellipsis" style="margin-top:2px">
              ${esc(r.developer || "-")} · ${esc(r.category || "-")}${r.rating ? ` · ★${r.rating}` : ""} (${fmtNum(r.ratingCount)}) · ${esc(r.formattedPrice || "免费")}${r.version ? ` · v${esc(r.version)}` : ""}
            </div>
            <div class="muted small ellipsis">${esc(r.bundleId || "")}</div>
          </div>
          <div class="store-res-acts">
            <button type="button" class="btn ghost sm sa-mac-dl" data-tid="${esc(r.trackId)}">Mac 下载</button>
            ${r.inLibrary
              ? `<a class="btn ghost sm sa-open-lib" href="#/app/${encodeURIComponent(r.bundleId)}">已在库 →</a>`
              : `<button type="button" class="btn sm sa-add-btn" data-tid="${esc(r.trackId)}" data-c="${esc(r.country || c)}" data-plat="${esc(r.platform || p)}">${ico("plus", 12)} 入库</button>`}
          </div>
        </div>`).join("");
    } catch (err) {
      resEl.innerHTML = `<div class="small" style="color:var(--danger);padding:12px">${esc(err.message)}</div>`;
    }
  };
  $("#saSearchBtn").onclick = runSearch;
  if (qEl) qEl.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); runSearch(); } };
  resEl.onclick = async (e) => {
    const openLib = e.target.closest(".sa-open-lib");
    if (openLib) { close(); return; }
    const dl = e.target.closest(".sa-mac-dl");
    if (dl) {
      try { await api("device/mac-appstore", { method: "POST", body: { trackId: dl.dataset.tid } }); toast("已唤起 Mac App Store"); }
      catch (err) { toast(err.message, true); }
      return;
    }
    const addBtn = e.target.closest(".sa-add-btn");
    if (!addBtn) return;
    addBtn.disabled = true; addBtn.textContent = "抓取中…";
    try {
      const { app } = await api("apps", {
        method: "POST",
        body: { trackId: addBtn.dataset.tid, country: addBtn.dataset.c, platform: addBtn.dataset.plat },
      });
      changedAny = true;
      addBtn.outerHTML = `<a class="btn ghost sm sa-open-lib" href="#/app/${encodeURIComponent(app.bundleId)}">查看详情 →</a>`;
      toast(`已入库「${app.name}」`);
    } catch (err) {
      toast(err.message, true);
      addBtn.disabled = false;
      addBtn.textContent = "+ 入库";
    }
  };

  // Batch pane
  const batchTxt = $("#saBatchInput");
  const batchPrev = $("#saBatchPreview");
  const batchSum = $("#saBatchSummary");
  const batchBtn = $("#saBatchApply");
  let parsedRows = [];
  const recomputeBatch = () => {
    const lines = [...new Set((batchTxt?.value || "").split(/[\r\n,;]+/).map((s) => s.trim()).filter(Boolean))].slice(0, 30);
    parsedRows = lines.map((ln) => ({ raw: ln, cls: classifyStoreInputPreview(ln) }));
    const valid = parsedRows.filter((x) => x.cls && (x.cls.kind === "track" || x.cls.kind === "bundle"));
    if (!parsedRows.length) {
      batchPrev.innerHTML = `<div class="muted small" style="padding:12px">粘贴多个链接、App ID 或 Bundle ID 后将在此预览解析结果（单次最多 30 条）</div>`;
      batchSum.textContent = "等待输入…";
      batchBtn.disabled = true;
      return;
    }
    batchSum.textContent = `已解析 ${parsedRows.length} 条 · 可批量入库 ${valid.length} 条`;
    batchBtn.disabled = !valid.length;
    batchPrev.innerHTML = `<table class="batch-preview-table">
      <thead><tr><th>输入条目</th><th>识别类型</th></tr></thead>
      <tbody>${parsedRows.map((r) => `<tr>
        <td style="font-family:var(--font-mono);font-size:11.5px;word-break:break-all">${esc(r.raw)}</td>
        <td>${(r.cls?.kind === "track" || r.cls?.kind === "bundle")
          ? `<span class="badge ok">${esc(r.cls.label)}</span>`
          : `<span class="badge warn">不支持：${esc(r.cls?.label || "未知")}</span>`}</td>
      </tr>`).join("")}</tbody>
    </table>`;
  };
  if (batchTxt) {
    batchTxt.value = "";
    batchTxt.oninput = recomputeBatch;
  }
  recomputeBatch();
  batchBtn.onclick = async () => {
    const rawText = (batchTxt?.value || "").trim();
    if (!rawText) return;
    batchBtn.disabled = true; batchBtn.textContent = "并发导入中…";
    try {
      const rep = await api("apps/batch-import", {
        method: "POST",
        body: {
          text: rawText,
          country: $("#saBatchCountry")?.value || "us",
          platform: $("#saBatchPlatform")?.value || "ios",
          refreshExisting: !!$("#saBatchRefresh")?.checked,
        },
      });
      if (Array.isArray(rep.apps)) S.appsCache = rep.apps;
      changedAny = true;
      const impN = (rep.imported || []).length, updN = (rep.updated || []).length, skpN = (rep.skipped || []).length, failN = (rep.failed || []).length;
      toast(`批量完成：新增 ${impN} · 更新 ${updN} · 跳过 ${skpN}${failN ? ` · 失败 ${failN}` : ""}`, failN > 0 && impN + updN === 0);
      const summaryRows = [
        ...(rep.imported || []).map((x) => `<tr><td>${esc(x.name)}</td><td><span class="badge ok">已新增 (${esc((x.storeCountry || "").toUpperCase())})</span></td><td>${x.iapCount || 0} SKU</td></tr>`),
        ...(rep.updated || []).map((x) => `<tr><td>${esc(x.name)}</td><td><span class="badge accent">已刷新</span></td><td>${x.iapCount || 0} SKU</td></tr>`),
        ...(rep.skipped || []).map((x) => `<tr><td>${esc(x.name || x.input)}</td><td><span class="badge">跳过 (${esc(x.reason)})</span></td><td>-</td></tr>`),
        ...(rep.failed || []).map((x) => `<tr><td>${esc(x.input)}</td><td><span class="badge warn">失败</span></td><td>${esc(x.error)}</td></tr>`),
      ].join("");
      batchPrev.innerHTML = `<table class="batch-preview-table"><thead><tr><th>应用 / 输入</th><th>状态</th><th>详情</th></tr></thead><tbody>${summaryRows}</tbody></table>`;
      batchSum.textContent = `导入结束：新增 ${impN}，更新 ${updN}，跳过 ${skpN}，失败 ${failN}`;
      batchBtn.textContent = "继续导入";
      batchBtn.disabled = false;
    } catch (err) {
      toast(err.message, true);
      batchBtn.disabled = false;
      batchBtn.textContent = "开始批量导入";
    }
  };

  modal.classList.remove("hidden");
  setTimeout(() => (initialTab === "batch" ? $("#saBatchInput") : $("#saQuery"))?.focus(), 20);
}

function getOrderedPreviewFrames(a) {
  const frames = a.previewFrames || [];
  if (!S.lib.paywallFirst) return frames;
  const pw = frames.filter((f) => (f.tags || []).includes("paywall") || (f.tags || []).includes("offer"));
  const rest = frames.filter((f) => !(f.tags || []).includes("paywall") && !(f.tags || []).includes("offer"));
  return [...pw, ...rest];
}

function metricsHtml(a) {
  const sym = curSym(a.currency);
  const iapText = a.iapMax ? `${sym}${a.iapMin}~${sym}${a.iapMax}` : (a.formattedPrice || "免费");
  const iapSub = a.iapCount ? `${a.iapCount} 个内购 SKU` : "内购定价";
  const rateText = a.rating ? `★ ${a.rating} · ${fmtNum(a.ratingCount)}` : "暂无评分";
  const cad = a.releaseCadence || {};
  const verText = a.version ? `v${a.version}` : (a.releaseDate ? a.releaseDate.slice(0, 7) : "-");
  const verSub = cad.daysSinceLastUpdate != null
    ? (cad.daysSinceLastUpdate <= 14 ? "近期更新" : cad.daysSinceLastUpdate >= 180 ? `${cad.daysSinceLastUpdate}天未更` : (a.updatedDate || "").slice(0, 7))
    : (a.releaseDate ? a.releaseDate.slice(0, 7) : "");
  const flowText = `${a.screenCount} 页 / ${a.sessionCount} 流程`;
  return `
    <div class="bento-metrics">
      <div class="metric-box"><div class="ml">${iapSub}</div><div class="mv">${esc(iapText)}</div></div>
      <div class="metric-box"><div class="ml">评分热度</div><div class="mv">${esc(rateText)}</div></div>
      <div class="metric-box"><div class="ml">版本 / 更新</div><div class="mv">${esc(verText)}${verSub ? ` <span class="muted small" style="font-weight:500">${esc(verSub)}</span>` : ""}</div></div>
      <div class="metric-box"><div class="ml">真机拆解</div><div class="mv">${esc(flowText)}</div></div>
    </div>`;
}

function trialMiniPillHtml(tr) {
  if (!tr) return "";
  const ur = tr.urgency === "overdue" ? "overdue" : tr.urgency === "urgent" ? "urgent" : "";
  const txt = tr.urgency === "overdue" ? "试用已超期" : tr.urgency === "urgent" ? "急需取消试用" : "试用中";
  return `<a class="trial-mini-pill ${ur}" href="#/trials" title="${esc(tr.planName || "")} · 最晚 ${esc(tr.cancelBy)} 取消">${ico("clock", 10)} ${txt}</a>`;
}

function wrapTrackWithNav(trackInner) {
  return `<div class="track-wrap">
    <button type="button" class="track-nav prev" aria-label="向左滚动">${ico("back", 15)}</button>
    <div class="showcase-track">${trackInner}</div>
    <button type="button" class="track-nav next" aria-label="向右滚动">${ico("chevronRight", 15)}</button>
  </div>`;
}

function showcaseRow(a, activeTrial = null) {
  const tags = Object.entries(a.tagCounts).sort((x, y) => y[1] - x[1]);
  const frames = getOrderedPreviewFrames(a);
  const hasReal = frames.length > 0;
  const storeImgs = a.storeScreenshots || [];
  const capHref = `#/capture/${encodeURIComponent(a.bundleId)}`;
  const appHref = `#/app/${encodeURIComponent(a.bundleId)}`;

  let stageHtml = "";
  if (hasReal) {
    stageHtml = `
      <div class="stage-badge-row">
        <span class="stage-badge">${ico("smartphone", 12)} 真机流程画面（${a.screenCount} 页）</span>
        <span class="small">点击画面放大标注与复制 OCR 文案</span>
      </div>
      ${wrapTrackWithNav(frames.map((f, i) => `
        <div class="phone-slide" data-fidx="${i}">
          <img loading="lazy" src="${esc(f.thumbUrl)}">
          <div class="slide-overlay">
            <span>#${i + 1} · ${f.t}s</span>
            <span>${f.tags?.[0] ? esc(S.tagName[f.tags[0]] || f.tags[0]) : "查看"}</span>
          </div>
        </div>`).join(""))}`;
  } else if (storeImgs.length) {
    stageHtml = `
      <div class="stage-badge-row">
        <span class="stage-badge">${ico("sparkles", 12)} App Store 商店预览图 · 待真机采集</span>
        <a class="btn subtle sm" href="${appHref}">查看全部宣传图 →</a>
      </div>
      ${wrapTrackWithNav(storeImgs.map((u, i) => `
        <div class="phone-slide store-preview">
          <img loading="lazy" src="${esc(u)}">
          <div class="slide-overlay"><span>商店图 #${i + 1}</span><span>详情 →</span></div>
        </div>`).join(""))}`;
  } else {
    stageHtml = `
      <div class="empty" style="padding:36px 20px">
        还没有采集界面或商店截图<br>
        <a class="btn soft sm" href="${capHref}">${ico("smartphone", 13)} 去采集该 App</a>
      </div>`;
  }

  const tLang = appTargetLang(a);
  const tLangShort = langShort(tLang);
  const signals = [
    trialMiniPillHtml(activeTrial),
    revMiniPillHtml(a),
    pricingAnchorPillHtml(a),
    changeBadgePillHtml(a),
    ...tags.map(([t, n]) => tagChip(t).replace("</span>", ` ${n}</span>`)),
  ].filter(Boolean);
  const shownSignals = signals.slice(0, 4);
  const extraSignals = signals.length - shownSignals.length;
  return `
    <article class="showcase-row" data-bid="${esc(a.bundleId)}">
      <div class="bento-card">
        <div class="bento-head">
          <img class="app-icon" src="${esc(a.iconUrl || "")}" onerror="this.style.visibility='hidden'">
          <div style="min-width:0;flex:1">
            <div class="app-name">${esc(a.name || a.bundleId)}</div>
            <div class="app-sub">${esc(a.subtitle || a.developer || a.bundleId)}</div>
          </div>
          <div class="head-pills">
            ${a.platform === "mac" ? `<span class="country-pill">MAC</span>` : a.platform === "web" ? `<span class="country-pill">WEB</span>` : ""}
            ${a.storeCountry ? `<span class="country-pill">${esc(a.storeCountry.toUpperCase())}</span>` : ""}
            ${tLangShort ? `<span class="lang-pill" title="${esc(langLabel(tLang))}">${esc(tLangShort)}</span>` : ""}
          </div>
        </div>
        ${metricsHtml(a)}
        ${funnelMiniHtml(a)}
        <div class="tagline">
          ${shownSignals.length ? shownSignals.join("") + (extraSignals > 0 ? `<span class="bento-more-tag">+${extraSignals}</span>` : "")
            : `<span class="muted small">${esc(a.category || "未分类")} · ${esc(a.developer || "")}</span>`}
        </div>
        <div class="bento-actions">
          <a class="btn ghost sm" href="${appHref}">拆解详情</a>
          <a class="btn soft sm" href="${capHref}">${ico("smartphone", 13)} 采集流程</a>
        </div>
      </div>
      <div class="showcase-stage">${stageHtml}</div>
    </article>`;
}

function appCard(a, activeTrial = null) {
  const tags = Object.entries(a.tagCounts).sort((x, y) => y[1] - x[1]).slice(0, 4);
  const realImgs = (S.lib.paywallFirst && a.paywallPreview?.length) ? a.paywallPreview : a.preview;
  const imgs = realImgs.length ? realImgs : (a.storeScreenshots || []).slice(0, 4);
  const isStoreOnly = !realImgs.length && imgs.length > 0;
  const tLang = appTargetLang(a);
  const tLangShort = langShort(tLang);
  return `
    <div class="app-card" data-bid="${esc(a.bundleId)}">
      <div class="bento-head">
        <img class="app-icon" src="${esc(a.iconUrl || "")}" onerror="this.style.visibility='hidden'">
        <div style="min-width:0;flex:1">
          <div class="app-name">${esc(a.name || a.bundleId)}</div>
          <div class="app-sub">${esc(a.subtitle || a.developer || a.bundleId)}</div>
        </div>
        <div class="head-pills">
          ${a.platform === "mac" ? `<span class="country-pill">MAC</span>` : a.platform === "web" ? `<span class="country-pill">WEB</span>` : ""}
          ${a.storeCountry ? `<span class="country-pill">${esc(a.storeCountry.toUpperCase())}</span>` : ""}
          ${tLangShort ? `<span class="lang-pill" title="${esc(langLabel(tLang))}">${esc(tLangShort)}</span>` : ""}
        </div>
      </div>
      ${metricsHtml(a)}
      ${funnelMiniHtml(a)}
      ${(tags.length || activeTrial || a.estRevenue != null || a.estDownloads != null || a.pricingSummary?.weeklyToAnnualRatio || a.pricingSummary?.annualVsMonthlySavePct || a.changeCount)
        ? `<div class="tagline">${trialMiniPillHtml(activeTrial)}${revMiniPillHtml(a)}${pricingAnchorPillHtml(a)}${changeBadgePillHtml(a)}${tags.map(([t, n]) => tagChip(t).replace("</span>", ` ${n}</span>`)).join("")}</div>` : ""}
      ${a.devices?.length ? `<div class="tagline">${a.devices.slice(0, 2).map((dn) => `<span class="device-tag">${ico("smartphone", 11)} ${esc(dn)}</span>`).join("")}</div>` : ""}
      <div class="strip">
        ${imgs.length ? imgs.map((u) => `<img loading="lazy" src="${esc(u)}" title="${isStoreOnly ? "App Store 商店预览图" : "真机页面"}">`).join("")
          : `<span class="none">还没有采集页面</span>`}
      </div>
    </div>`;
}

/* ---------------- 上传录屏/截图拆解辅助 ---------------- */
async function handleMediaUpload(bid, files, opts, onDone) {
  const arr = [...files].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  if (!arr.length) return;
  const videos = arr.filter((f) => /\.(mp4|mov|m4v)$/i.test(f.name) || f.type.startsWith("video/"));
  const imgs = arr.filter((f) => /\.(png|jpe?g|webp|heic)$/i.test(f.name) || f.type.startsWith("image/"));
  if (videos.length) {
    for (const vf of videos) {
      toast(`正在拆解录屏「${vf.name}」并识别文字，请稍候…`);
      const qs = new URLSearchParams({
        name: opts.name || vf.name.replace(/\.[^.]+$/, ""),
        sensitivity: String(opts.sensitivity ?? 0.02),
        crop: opts.crop ? "1" : "0",
        autoTag: opts.autoTag ? "1" : "0",
        subState: opts.subState || "free",
        pairedSessionId: opts.pairedSessionId || "",
        filename: vf.name,
      });
      const res = await api(`apps/${encodeURIComponent(bid)}/import-video?${qs}`, { method: "POST", rawBody: vf });
      toast(`录屏拆解完成，提取 ${res.session.frames.length} 个页面`);
    }
  }
  if (imgs.length) {
    toast(`正在导入 ${imgs.length} 张截图并识别文字…`);
    const { session } = await api(`apps/${encodeURIComponent(bid)}/sessions`, {
      method: "POST",
      body: {
        name: opts.name || `截图导入 ${imgs.length} 张`,
        subState: opts.subState || "free",
        pairedSessionId: opts.pairedSessionId || "",
      },
    });
    for (let i = 0; i < imgs.length; i++) {
      const f = imgs[i];
      const qs = new URLSearchParams({
        t: String(i * 2),
        crop: opts.crop ? "1" : "0",
        autoTag: opts.autoTag ? "1" : "0",
        skipRebuild: i < imgs.length - 1 ? "1" : "0",
        filename: f.name,
      });
      await api(`apps/${encodeURIComponent(bid)}/sessions/${session.id}/upload-frame?${qs}`, { method: "POST", rawBody: f });
    }
    toast(`已导入 ${imgs.length} 张截图`);
  }
  if (!videos.length && !imgs.length) {
    toast("请拖入 .mp4 / .mov 录屏视频或 .png / .jpg 截图", true);
    return;
  }
  if (onDone) onDone();
}

/* ---------------- App 详情 ---------------- */
function pricingPanelHtml(app, curCountry, cur) {
  const pr = app.pricing || {};
  const items = pr.items?.length ? pr.items : (app.iaps || []);
  const rm = pr.regionMatrix || { countries: [], rows: [], regionSummary: {} };
  const rmCountries = rm.countries || [];
  const kpis = [];
  if (pr.weeklyToAnnualRatio != null) {
    kpis.push({ l: "周付年化溢价", v: `${pr.weeklyToAnnualRatio}×` });
  } else if (pr.weeklyToMonthlyRatio != null) {
    kpis.push({ l: "周付折月溢价", v: `${pr.weeklyToMonthlyRatio}×` });
  }
  if (pr.annualVsMonthlySavePct != null) {
    kpis.push({ l: "年付比月付省", v: `${pr.annualVsMonthlySavePct}%` });
  }
  if ((pr.trialDaysOptions || []).length) {
    kpis.push({ l: "免费试用天数", v: `${pr.trialDaysOptions.join(" / ")} 天` });
  }
  if ((pr.discountSkuCount || 0) > 0) {
    kpis.push({ l: "折扣 / 挽留 SKU", v: `${pr.discountSkuCount} 项` });
  } else if (pr.lifetimePaybackYears != null) {
    kpis.push({ l: "买断回本周期", v: `${pr.lifetimePaybackYears} 年` });
  }
  const hasAllCore = ["us", "cn", "jp", "tw"].every((c) => rmCountries.includes(c));
  const multiBtnHtml = (app.platform !== "web" && app.trackId)
    ? `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <button type="button" class="btn ghost sm" id="toggleRegionPickerBtn">自选地区 (${storeCountryOptions().length} 国)</button>
        <button type="button" class="btn soft sm" id="fetchMultiSnapBtn">${ico("refresh", 12)} ${hasAllCore ? "刷新多区对比" : "一键抓取多区 (US/CN/JP/TW)"}</button>
      </div>`
    : "";
  const defaultChecked = new Set(rmCountries.length >= 2 ? rmCountries : ["us", "cn", "jp", "tw"]);

  return `<div class="panel" id="sec-pricing"><h2>${ico("crown", 16)} Pricing 深度剖析 &amp; SKU（${items.length}）</h2>
    ${kpis.length ? `<div class="pricing-kpis">${kpis.slice(0, 4).map((k) => `<div class="pricing-kpi"><div class="pk-l">${esc(k.l)}</div><div class="pk-v">${esc(k.v)}</div></div>`).join("")}</div>` : ""}
    ${(pr.strategyTags || []).length ? `<div class="pricing-tags">${pr.strategyTags.map((t) => `<span class="pricing-tag">${esc(t)}</span>`).join("")}</div>` : ""}
    ${items.length ? `<table class="iap-table">${items.map((i) => {
      const cy = S.cycles[i.cycle] || "";
      const eqText = i.equivAnnual != null
        ? `折合 ${cur}${fmtDec(i.equivAnnual)}/年 · ${cur}${fmtDec(i.equivMonthly)}/月`
        : "";
      return `<tr><td>
        <div>${esc(i.name)}${cy ? `<span class="cycle-badge c-${esc(i.cycle || "other")}">${esc(cy)}</span>` : ""}${i.trialDays ? `<span class="iap-badge trial">${i.trialDays}天试用</span>` : ""}${i.isDiscount ? `<span class="iap-badge disc">${esc(i.discountHint || "折扣")}</span>` : ""}</div>
        ${i.offerName ? `<div class="sku-id" data-sku="${esc(i.offerName)}" title="点击复制 SKU">${ico("copy", 11)} ${esc(i.offerName)}</div>` : ""}
        ${eqText ? `<div class="iap-sub-meta">${esc(eqText)}</div>` : ""}
      </td><td>${esc(i.price)}</td></tr>`;
    }).join("")}</table>`
      : `<div class="muted small">${app.inStore === false ? "App Store 中未找到该 App" : "暂无公开内购项目"}</div>`}
    <div class="region-head-row">
      <span style="font-weight:600;font-size:13px">多地区价格矩阵（${rmCountries.length || 1} 区）</span>
      ${multiBtnHtml}
    </div>
    <div id="regionPickerBar" class="region-picker-bar hidden">
      ${storeCountryOptions().map((co) => `
        <label class="region-chk-pill">
          <input type="checkbox" value="${esc(co.code)}" ${defaultChecked.has(co.code) ? "checked" : ""}>
          <span>${esc(co.code.toUpperCase())}</span>
        </label>`).join("")}
      <button type="button" class="btn sm" id="fetchPickedRegionsBtn">抓取所选地区 (最多8个)</button>
    </div>
    ${rmCountries.length >= 2 && (rm.rows || []).length ? `<div class="region-matrix-wrap">
      <table class="region-matrix-table">
        <thead><tr>
          <th>SKU / 周期</th>
          ${rmCountries.map((c) => {
            const rs = (rm.regionSummary || {})[c] || {};
            const fAt = rs.fetchedAt ? ` · ${rs.fetchedAt.slice(5, 10)}` : "";
            return `<th title="${esc(rs.fetchedAt ? `同步于 ${rs.fetchedAt.slice(0, 16).replace("T", " ")}` : "")}">${esc(c.toUpperCase())}${rs.currency ? ` <span class="muted small">(${esc(rs.currency)}${esc(fAt)})</span>` : ""}</th>`;
          }).join("")}
        </tr></thead>
        <tbody>
          ${rm.rows.map((r) => `<tr>
            <td class="region-sku-cell" title="${esc(r.offerName || r.name)}">
              <div>${esc(r.name)}</div>
              ${S.cycles[r.cycle] ? `<span class="cycle-badge c-${esc(r.cycle)}" style="margin-left:0">${esc(S.cycles[r.cycle])}</span>` : ""}
            </td>
            ${rmCountries.map((c) => `<td>${esc((r.prices || {})[c] || "-")}</td>`).join("")}
          </tr>`).join("")}
        </tbody>
      </table>
    </div>` : `<div class="muted small">当前仅缓存 ${esc(curCountry.toUpperCase())} 快照，点击右侧按钮抓取多区对照价格</div>`}
  </div>`;
}

function changeLogPanelHtml(app) {
  const clog = app.changeLog || [];
  const rhist = app.ratingHistory || [];
  return `<div class="panel"><h2>${ico("clock", 15)} 商店异动监测（${clog.length}）</h2>
    ${!clog.length
      ? `<div class="muted small">暂无变更记录。后续刷新商店数据时，若检测到改名、调价、SKU 增删、评分波动或更换首图将自动记录于此。</div>`
      : `<div class="changelog-list">
        ${clog.slice(0, 10).map((entry) => `<div class="changelog-entry">
          <div class="changelog-head">
            <span>${esc((entry.at || "").slice(0, 16).replace("T", " "))}</span>
            ${entry.country ? `<span class="country-pill">${esc(entry.country.toUpperCase())}</span>` : ""}
          </div>
          ${(entry.changes || []).map((c) => `<div class="diff-row">
            <span class="diff-tag t-${esc(c.direction || "info")}">${esc(c.label || c.type)}</span>
            <span style="min-width:0;overflow-wrap:anywhere">${esc(c.detail || "")}</span>
          </div>`).join("")}
        </div>`).join("")}
      </div>`}
    ${rhist.length ? `<details class="desc" style="margin-top:12px"><summary>快照记录轨迹（最近 ${rhist.length} 次采样）</summary>
      <div style="margin-top:8px;overflow:auto">
        <table class="region-matrix-table">
          <thead><tr><th>日期</th><th>区</th><th>版本</th><th>评分</th><th>评分数</th><th>SKU</th></tr></thead>
          <tbody>${rhist.slice(0, 12).map((h) => `<tr>
            <td>${esc(h.date || "-")}</td>
            <td>${esc((h.country || "-").toUpperCase())}</td>
            <td>v${esc(h.version || "-")}</td>
            <td>★ ${esc(h.rating ?? "-")}</td>
            <td>${fmtNum(h.ratingCount)}</td>
            <td>${esc(h.iapCount ?? 0)}</td>
          </tr>`).join("")}</tbody>
        </table>
      </div>
    </details>` : ""}
  </div>`;
}

function versionIntelPanelHtml(app) {
  const vh = app.versionHistory || [];
  const cad = app.releaseCadence || {};
  return `<div class="panel">
    <h2>${ico("sparkles", 15)} 版本迭代节奏与历史（${vh.length}）</h2>
    ${(cad.cadenceLabel || cad.daysSinceLastUpdate != null) ? `<div class="pricing-kpis" style="margin-bottom:12px">
      <div class="pricing-kpi"><div class="pk-l">更新节奏</div><div class="pk-v" style="font-size:13px">${esc(cad.cadenceLabel || "-")}</div></div>
      <div class="pricing-kpi"><div class="pk-l">近 90 天 / 1 年</div><div class="pk-v">${cad.updatesLast90d ?? 0} 次 / ${cad.updatesLast365d ?? 0} 次</div></div>
    </div>` : ""}
    ${vh.length ? `<div class="timeline">${vh.map((v) => `<div class="vh-item"><b>v${esc(v.version)}</b> <span class="muted small">${esc(v.date)}</span><div class="muted small" style="white-space:pre-wrap;margin-top:3px">${esc(v.notes || "无更新说明")}</div></div>`).join("")}</div>`
      : `<div class="muted small">暂无版本迭代记录</div>`}
  </div>`;
}

function storeMediaPanelHtml(app, curCountry) {
  const shots = app.storeScreenshots || [];
  const ipadShots = app.ipadScreenshots || [];
  const vids = app.previewVideos || [];
  const hasPromo = !!(app.promotionalText || "").trim();
  const hasDesc = !!(app.description || "").trim();
  if (!shots.length && !ipadShots.length && !vids.length && !hasPromo && !hasDesc) return "";
  return `<div class="panel" id="sec-media">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:12px">
      <h2 style="margin:0">${ico("layers", 16)} 商店媒体素材与官方文案</h2>
      ${(shots.length || ipadShots.length || vids.length) ? `<div class="segmented" id="storeMediaTabs">
        ${shots.length ? `<button type="button" data-mt="iphone" class="on">iPhone 宣传图 (${shots.length})</button>` : ""}
        ${ipadShots.length ? `<button type="button" data-mt="ipad" class="${!shots.length ? "on" : ""}">iPad 宣传图 (${ipadShots.length})</button>` : ""}
        ${vids.length ? `<button type="button" data-mt="video" class="${!shots.length && !ipadShots.length ? "on" : ""}">预览视频 (${vids.length})</button>` : ""}
      </div>` : ""}
    </div>
    ${shots.length ? `<div class="store-shots" id="appStoreShots">${shots.map((u, idx) => `<img loading="lazy" src="${esc(u)}" data-i="${idx}">`).join("")}</div>` : ""}
    ${ipadShots.length ? `<div class="store-shots ${shots.length ? "hidden" : ""}" id="appIpadShots">${ipadShots.map((u, idx) => `<img loading="lazy" src="${esc(u)}" data-ii="${idx}">`).join("")}</div>` : ""}
    ${vids.length ? `<div class="media-preview-videos ${(shots.length || ipadShots.length) ? "hidden" : ""}" id="appPreviewVideos">${vids.map((v) => `<video controls preload="none" poster="${esc(safeHttpUrl(v.posterUrl))}" src="${esc(safeHttpUrl(v.previewUrl))}"></video>`).join("")}</div>` : ""}
    ${hasPromo ? `<div style="margin-top:12px;padding:10px 12px;border-radius:10px;background:var(--panel2);border:1px solid var(--line);font-size:12.5px">
      <div class="muted small" style="font-weight:600;margin-bottom:4px">推广文本 (Promotional Text · ${esc(curCountry.toUpperCase())})</div>
      <div style="max-width:72ch;text-wrap:pretty">${esc(app.promotionalText)}</div>
    </div>` : ""}
    ${hasDesc ? `<details class="desc" style="margin-top:14px"><summary>App Store 完整描述</summary><div class="desc-body">${esc(app.description)}</div></details>` : ""}
  </div>`;
}

async function renderApp(bid) {
  const [{ app }, trialsRes] = await Promise.all([
    api("apps/" + encodeURIComponent(bid)),
    api("trials").catch(() => ({ trials: [] })),
  ]);
  if (app?.name) document.title = `${app.name} · App 拆解库`;
  const appTrials = (trialsRes?.trials || []).filter((t) => t.bundleId === bid && t.status !== "cancelled" && t.urgency !== "expired");
  const rd = app.summary?.readiness || null;
  const rdWarnsRaw = (rd?.warnings || []).filter((w) => w.severity === "high" || w.severity === "medium");
  const rdWarns = appTrials.length ? rdWarnsRaw.filter((w) => w.code !== "TRIAL_CANCEL_URGENT") : rdWarnsRaw;
  const freeSessFirst = (app.sessions || []).find((s) => (s.subState || "free") === "free") || null;
  const pairedParam = freeSessFirst ? `&paired=${encodeURIComponent(freeSessFirst.id)}` : "";
  const rdActionBtn = (() => {
    const code = rdWarns[0]?.code || "";
    if (code === "MISSING_TRIAL_SESSION") {
      return `<a class="btn soft sm" href="#/capture/${encodeURIComponent(app.bundleId)}?sub=trial${pairedParam}">💎 去补录试用后体验 →</a>`;
    }
    if (code === "MISSING_FREE_SESSION" || code === "NO_CAPTURE") {
      return `<a class="btn soft sm" href="#/capture/${encodeURIComponent(app.bundleId)}?sub=free">📲 去采集未订阅流程 →</a>`;
    }
    if (code === "MISSING_REVIEWS") {
      return `<button type="button" class="btn ghost sm" id="rdActionBtn" data-rd-act="reviews">💬 去拉取商店差评</button>`;
    }
    if (code === "MISSING_MULTI_REGION") {
      return `<button type="button" class="btn ghost sm" id="rdActionBtn" data-rd-act="regions">🌏 一键抓取多区价格</button>`;
    }
    if (code === "MISSING_5FPS_DEEP") {
      return `<button type="button" class="btn ghost sm" id="rdActionBtn" data-rd-act="ux5fps">⚡ 去跑 5fps UX 精测</button>`;
    }
    if (code === "TRIAL_CANCEL_URGENT") {
      return `<a class="btn soft sm" href="#/trials">⏰ 查看急需取消试用</a>`;
    }
    return `<a class="btn ghost sm" href="#/capture/${encodeURIComponent(app.bundleId)}">去采集台</a>`;
  })();
  const hasAnyTrialOrPaid = !!(app.summary?.hasTrialSession || (app.sessions || []).some((s) => s.subState === "trial" || s.subState === "paid"));
  const safeStoreUrl = safeHttpUrl(app.storeUrl);
  const safeWebUrl = safeHttpUrl(app.websiteUrl);
  const safePrivacyUrl = safeHttpUrl(app.privacyPolicyUrl);
  const safeSupportUrl = safeHttpUrl(app.supportUrl);
  const sm = app.summary;
  const cur = curSym(app.currency);
  const curCountry = (app.storeCountry || "us").toLowerCase();
  const curTargetLang = appTargetLang(app);
  const snapKeys = Object.keys(app.storeSnapshots || {});
  if (app.storeCountry && !snapKeys.includes(curCountry)) snapKeys.unshift(curCountry);
  const cad = app.releaseCadence || {};
  const famList = app.deviceFamilies || [];
  const langCount = (app.supportedLanguages || []).length;

  view.innerHTML = `
    <a class="crumb" href="#/">${ico("back", 14)} 返回应用库</a>

    <div class="detail-hero">
      <div class="detail-head">
        <div class="detail-head-main">
          <img class="app-icon lg" src="${esc(sm.iconUrl || "")}" onerror="this.style.visibility='hidden'">
          <div class="info">
            <h1>${esc(app.name)}</h1>
            <div class="muted" style="margin-top:4px">${app.subtitle ? `<b style="color:var(--text);font-weight:600">${esc(app.subtitle)}</b> · ` : ""}${esc(app.developer || "")} · <span class="small">${esc(app.bundleId)}</span></div>
          </div>
        </div>
        <div class="detail-actions">
          <a class="btn" href="#/capture/${encodeURIComponent(app.bundleId)}">${ico("smartphone", 14)} 真机采集</a>
          <a class="btn ${appTrials.length ? "soft" : "ghost"}" href="#/trials?add=${encodeURIComponent(app.bundleId)}" title="登记免费试用与防忘取消提醒">
            ${ico(appTrials.length ? "clock" : "plus", 14)} ${appTrials.length ? "管理试用" : "登记试用"}
          </a>
          <button class="btn ghost" id="toggleImport" type="button">${ico("upload", 14)} 导入录屏</button>
          <div class="menu-wrap">
            <button class="btn ghost" id="appMoreBtn" type="button" aria-expanded="false" title="更多操作">${ico("more", 15)}</button>
            <div id="appMoreMenu" class="dropdown-menu hidden">
              <a class="menu-item" href="/api/apps/${encodeURIComponent(app.bundleId)}/export.md?download=1">${ico("download", 14)} 导出 Markdown 报告</a>
              <button class="menu-item" id="reocrBtn" type="button">${ico("sparkles", 14)} 补跑本地 OCR 识别</button>
              <div class="menu-sep"></div>
              <button class="menu-item danger" id="delApp" type="button">${ico("trash", 14)} 删除该应用</button>
            </div>
          </div>
        </div>
      </div>

      <div class="detail-meta-bar">
        ${app.trackId ? `<span class="app-id-pill" id="copyAppId" data-id="${esc(app.trackId)}" title="点击复制 App ID">${ico("copy", 11)} ID: ${esc(app.trackId)}</span>` : ""}
        ${safeStoreUrl ? `<a class="app-id-pill" href="${esc(safeStoreUrl)}" target="_blank" rel="noopener">${ico("external", 11)} App Store</a>` : ""}
        <div class="snap-bar" id="snapBar">
          <span class="muted small">地区版本：</span>
          ${snapKeys.map((c) => {
            const sn = (app.storeSnapshots || {})[c];
            const lTxt = sn?.language ? ` · ${langShort(sn.language)}` : "";
            return `<button type="button" class="snap-pill ${c === curCountry ? "on" : ""}" data-c="${esc(c)}" title="${esc(sn?.name || c.toUpperCase())}">${esc(c.toUpperCase() + lTxt)}</button>`;
          }).join("")}
        </div>
        <div style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;margin-left:auto">
          <select id="countrySel" title="选择要抓取最新商店数据的地区">${storeCountryOptions().map((co) => `<option value="${esc(co.code)}" ${co.code === curCountry ? "selected" : ""}>${esc(co.label)}</option>`).join("")}</select>
          <button class="btn soft sm" id="refresh" type="button" title="从 App Store 拉取所选地区最新元数据">${ico("refresh", 12)} 刷新商店</button>
          <select id="appLangSel" title="默认采集语言">
            ${S.languages.map((l) => `<option value="${esc(l.id)}" ${l.id === curTargetLang ? "selected" : ""}>${esc(l.name)}</option>`).join("")}
          </select>
        </div>
      </div>

      ${(famList.length || langCount || cad.cadenceLabel || app.categoryChart || app.familySharing || safeWebUrl || safePrivacyUrl || safeSupportUrl || app.updatedAt) ? `
      <div class="store-facts-bar">
        ${famList.length ? `<span class="fact-chip">📱 支持 ${esc(famList.join(" / "))}</span>` : ""}
        ${langCount ? `<span class="fact-chip">🌐 ${langCount} 种语言</span>` : ""}
        ${cad.cadenceLabel ? `<span class="fact-chip">🔄 ${esc(cad.cadenceLabel)}</span>` : ""}
        ${app.categoryChart ? `<span class="fact-chip">🏆 #${app.categoryChart.rank} · ${esc(app.categoryChart.title || "分类榜")}</span>` : ""}
        ${app.familySharing ? `<span class="fact-chip">👨‍👩‍👧 支持家人共享</span>` : ""}
        ${safeWebUrl ? `<a class="fact-chip link" href="${esc(safeWebUrl)}" target="_blank" rel="noopener">${ico("globe", 11)} 官网</a>` : ""}
        ${safePrivacyUrl ? `<a class="fact-chip link" href="${esc(safePrivacyUrl)}" target="_blank" rel="noopener">${ico("external", 11)} 隐私政策</a>` : ""}
        ${safeSupportUrl ? `<a class="fact-chip link" href="${esc(safeSupportUrl)}" target="_blank" rel="noopener">${ico("external", 11)} 技术支持</a>` : ""}
        ${app.updatedAt ? `<span class="muted small" style="margin-left:auto">最近同步 ${esc((app.updatedAt || "").slice(5, 16).replace("T", " "))}</span>` : ""}
      </div>` : ""}

      ${appTrials.length ? `<div class="alert-banner ${appTrials.some((t) => t.urgency === "overdue" || t.urgency === "urgent") ? "warn" : ""}" style="margin-top:14px;margin-bottom:0">
        <span>⏰ 当前有 <b>${appTrials.length}</b> 条待取消免费试用（${esc(appTrials[0].planName || "订阅方案")} · 建议最晚 <b>${esc(appTrials[0].cancelBy)}</b> 取消 · ${esc(appTrials[0].statusText)}）</span>
        <a class="btn soft sm" href="#/trials">去试用台账管理 →</a>
      </div>` : ""}
      ${rdWarns.length ? `<div class="readiness-banner ${rdWarns.some((w) => w.severity === "high") ? "high" : "medium"}" style="margin-top:12px">
        <div style="flex:1;min-width:220px">
          <b>调研完备度 ${esc(rd?.level || "PARTIAL")}（${rd?.score ?? 0}/100）</b>：${esc(rdWarns[0].message)}
        </div>
        ${rdActionBtn}
      </div>` : (rd ? `<div class="readiness-banner ok" style="margin-top:12px">
        <div style="flex:1;min-width:220px">
          <span class="badge ok">READY</span> <b>调研完备度 ${esc(rd.level || "READY")}（${rd.score ?? 100}/100）</b>：未订阅态、试用后体验、差评与多区价格均已覆盖
        </div>
        <a class="btn ghost sm" href="#/trials">试用台账</a>
      </div>` : "")}

      <div class="stat-strip inset" style="margin-top:16px">
        <div class="stat-cell"><div class="sl">应用分类</div><div class="sv">${esc(app.category || "-")}</div></div>
        <div class="stat-cell"><div class="sl">评分与热度</div><div class="sv">${app.rating ? `★ ${app.rating} · ${fmtNum(app.ratingCount)}` : "-"}</div></div>
        <div class="stat-cell"><div class="sl">内购价格区间</div><div class="sv">${app.iapMax ? `${cur}${app.iapMin} ~ ${cur}${app.iapMax}` : (app.formattedPrice || "免费")}</div></div>
        <div class="stat-cell"><div class="sl">版本与最近更新</div><div class="sv">v${esc(app.version || "-")} · ${esc(app.updatedDate || "-")}</div></div>
        <div class="stat-cell"><div class="sl">首发日期 / 体积</div><div class="sv">${esc(app.releaseDate || "-")} · ${app.sizeMB || "-"} MB</div></div>
      </div>
    </div>

    <div class="detail-tabs-bar">
      <div class="segmented" id="detailTabSeg">
        <button type="button" data-dtab="overview" class="on">🎯 拆解总览</button>
        <button type="button" data-dtab="flows">📱 交互实录 (${app.sessions.length})</button>
        <button type="button" data-dtab="intel">📊 商店情报 (${(app.iaps || []).length} SKU)</button>
      </div>
      <span class="muted small">点击拆解中的 <code>#帧号</code> 可直接弹出对应原图</span>
    </div>

    <div id="importBox" class="panel hidden" style="margin-bottom:18px">
      <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap">
        <input type="text" id="impName" placeholder="流程名称（留空自动按文件名命名）" style="min-width:200px;flex:1">
        <select id="impSubState" style="width:160px">
          <option value="free">🆓 未订阅态</option>
          <option value="trial">💎 已订阅·试用态</option>
          <option value="paid">💳 已付费态</option>
        </select>
        <select id="impPairedSel" style="min-width:190px" title="可选：关联配对的未订阅前置流程">
          <option value="">无配对前置流程</option>
          ${(app.sessions || []).map((sx) => `<option value="${esc(sx.id)}">配对：${esc(sx.name || sx.id)} (${esc(sx.subState || "free")})</option>`).join("")}
        </select>
        ${iosSwitch("impCrop", true, "自动裁黑边")}
        ${iosSwitch("impOcr", true, "自动识别文字与标签")}
      </div>
      <div class="dropzone" id="impDrop">
        ${ico("upload", 18)} &nbsp;拖入 iPhone 录屏文件（<code>.mov</code> / <code>.mp4</code>）或多张截图（<code>.png</code> / <code>.jpg</code>），或点击选择文件
      </div>
      <input type="file" id="impFile" multiple accept=".mp4,.mov,.m4v,.png,.jpg,.jpeg,.webp,video/*,image/*" class="hidden">
    </div>

    ${funnelBarHtml(app.summary)}

    <div class="two-col">
      <div class="detail-main-col">
        <div id="sec-overview" data-dtab-pane="overview">
          ${app.sessions.length ? "" : `<div class="empty-compact-bar" style="margin-bottom:14px">
            <div>
              <strong>暂无真机录制流程</strong>
              <div class="muted small">先去采集台录一趟「未订阅态 → 关墙测权限与二次弹墙 → 试用态」，拆解总览会自动生成体检卡与多墙对照。</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <a class="btn sm" href="#/capture/${encodeURIComponent(app.bundleId)}">${ico("smartphone", 13)} 去采集台录制</a>
              <button type="button" class="btn ghost sm" id="emptyImportBtn">${ico("upload", 13)} 导入录屏 / 截图</button>
            </div>
          </div>`}
          <div id="teardownBriefPanel" class="td-brief-stack">
            <div class="panel"><div class="muted small">正在汇总转化摩擦、权限时机与多墙拆解…</div></div>
          </div>
          ${hasAnyTrialOrPaid ? `<div class="panel post-pw-card" id="freeVsTrialPanel">
            <h2 style="margin:0 0 8px">💎 Free vs Trial 付费后解锁拆解</h2>
            <div class="muted small">分析中…</div>
          </div>` : ""}
        </div>

        <div id="sec-flows" data-dtab-pane="flows" class="hidden">
          ${app.sessions.length ? app.sessions.slice().reverse().map((s) => sessionBlock(app, s)).join("") : `<div class="panel"><div class="muted small">暂无已录制流程，点击顶部「真机采集」或「导入录屏」开始。</div></div>`}
        </div>

        <div id="sec-intel" data-dtab-pane="intel" class="hidden">
          ${pricingPanelHtml(app, curCountry, cur)}
          <div class="intel-grid" style="margin-top:14px">
            ${changeLogPanelHtml(app)}
            ${versionIntelPanelHtml(app)}
          </div>
          <div class="panel reviews-panel" id="reviewsPanel" style="margin-top:14px">
            <h2>${ico("message", 16)} App Store 公开评论与差评痛点</h2>
            <div class="muted small">加载中…</div>
          </div>
          ${storeMediaPanelHtml(app, curCountry)}
        </div>
      </div>
      <div class="side-stack">
        <div class="panel">
          <div class="teardown-head">
            <h2 id="notesPanelTitle">${ico("sparkles", 15)} 深度拆解记录</h2>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn soft sm" id="autoDraftTdBtn" title="基于已录流程、权限时机、多墙与差评自动填充空白拆解项">✨ 一键初稿</button>
              <div class="segmented" id="notesTabSeg">
                <button type="button" data-nt="teardown" class="on">结构化拆解</button>
                <button type="button" data-nt="notes">自由笔记</button>
              </div>
            </div>
          </div>
          <div id="teardownPane" class="teardown-grid">
            ${(S.teardownFields || []).map((f) => `
              <div class="teardown-field">
                <label for="td_${esc(f.id)}">${esc(f.name)}</label>
                <textarea id="td_${esc(f.id)}" class="td-inp" data-td="${esc(f.id)}" rows="2" placeholder="${esc(f.placeholder || "")}">${esc((app.teardown || {})[f.id] || "")}</textarea>
                <div class="td-ref-chips" data-ref-for="${esc(f.id)}"></div>
              </div>
            `).join("")}
          </div>
          <div id="freeNotesPane" class="hidden">
            <textarea id="appNotes" rows="7" placeholder="变现模式、付费墙位置、定价策略、试用期、引导步数、值得借鉴的点…">${esc(app.notes || "")}</textarea>
          </div>
          <div class="muted small" id="notesSaveHint" style="margin-top:8px">自动保存</div>
        </div>
        <div class="panel" id="revEstPanel">
          <h2>${ico("sliders", 15)} 营收与下载估算（RPD）</h2>
          <div class="rev-grid">
            <div class="rev-field">
              <label for="estRevInp">月估算营收 (USD)</label>
              <input type="text" id="estRevInp" value="${app.estRevenue != null ? esc(String(app.estRevenue)) : ""}" placeholder="如 180000 或 180k">
            </div>
            <div class="rev-field">
              <label for="estDlInp">月估算下载</label>
              <input type="text" id="estDlInp" value="${app.estDownloads != null ? esc(String(app.estDownloads)) : ""}" placeholder="如 120000 或 120k">
            </div>
            <div class="rev-field">
              <label for="estPeriodSel">统计口径</label>
              <select id="estPeriodSel">
                ${["近30天", "上月", "季度月均", "历史累计"].map((p) => `<option value="${esc(p)}" ${(app.estPeriod || "近30天") === p ? "selected" : ""}>${esc(p)}</option>`).join("")}
              </select>
            </div>
            <div class="rev-field">
              <label for="estSrcInp">数据来源</label>
              <input type="text" id="estSrcInp" value="${esc(app.estSource || "")}" placeholder="Sensor Tower / 点点">
            </div>
          </div>
          <div class="rpd-box" id="estRpdBox">
            <span class="muted small">单次下载营收 (RPD)</span>
            <span class="rpd-val" id="estRpdVal">${calcRpd(app.estRevenue, app.estDownloads) != null ? `$${calcRpd(app.estRevenue, app.estDownloads).toFixed(2)} / 下载` : "填写后自动计算"}</span>
          </div>
        </div>
        <div class="panel" id="relatedBox"><h2>相似竞品 & 同开发者应用</h2><div class="muted small">加载中…</div></div>
      </div>
    </div>`;

  const switchDetailTab = (tabName) => {
    $$("#detailTabSeg button", view).forEach((b) => b.classList.toggle("on", b.dataset.dtab === tabName));
    $$("[data-dtab-pane]", view).forEach((pane) => pane.classList.toggle("hidden", pane.dataset.dtabPane !== tabName));
  };
  $$("#detailTabSeg button", view).forEach((btn) => {
    btn.onclick = () => switchDetailTab(btn.dataset.dtab);
  });

  $("#appMoreBtn").onclick = (e) => {
    e.stopPropagation();
    const menu = $("#appMoreMenu");
    const willOpen = menu.classList.contains("hidden");
    menu.classList.toggle("hidden", !willOpen);
    e.currentTarget.setAttribute("aria-expanded", String(willOpen));
  };
  $("#appMoreMenu").onclick = (e) => e.stopPropagation();

  $("#toggleImport").onclick = () => $("#importBox").classList.toggle("hidden");
  $("#emptyImportBtn")?.addEventListener("click", () => {
    $("#importBox").classList.remove("hidden");
    $("#importBox").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  $("#rdActionBtn")?.addEventListener("click", () => {
    const act = $("#rdActionBtn")?.dataset.rdAct;
    if (act === "reviews") {
      $("#reviewsPanel")?.scrollIntoView({ behavior: "smooth", block: "center" });
      $("#fetchRevBtn")?.click();
    } else if (act === "regions") {
      $("#fetchMultiSnapBtn")?.scrollIntoView({ behavior: "smooth", block: "center" });
      $("#fetchMultiSnapBtn")?.click();
    } else if (act === "ux5fps") {
      const btn = $(".session .ux-panel-btn", view);
      btn?.scrollIntoView({ behavior: "smooth", block: "center" });
      btn?.click();
    }
  });

  const impDrop = $("#impDrop"), impFile = $("#impFile");
  const getImportOpts = () => ({
    name: $("#impName").value.trim(),
    crop: $("#impCrop").checked,
    autoTag: $("#impOcr").checked,
    subState: $("#impSubState")?.value || "free",
    pairedSessionId: ($("#impSubState")?.value || "free") !== "free" ? ($("#impPairedSel")?.value || "") : "",
  });
  impFile.onclick = (e) => e.stopPropagation();
  impDrop.onclick = (e) => { if (e.target === impFile) return; impFile.click(); };
  impDrop.ondragover = (e) => { e.preventDefault(); impDrop.classList.add("over"); };
  impDrop.ondragleave = () => impDrop.classList.remove("over");
  impDrop.ondrop = async (e) => {
    e.preventDefault(); impDrop.classList.remove("over");
    try {
      await handleMediaUpload(bid, e.dataTransfer.files, getImportOpts(), () => renderApp(bid));
    } catch (err) { toast(err.message, true); }
  };
  impFile.onchange = async () => {
    try {
      await handleMediaUpload(bid, impFile.files, getImportOpts(), () => renderApp(bid));
    } catch (err) { toast(err.message, true); }
    impFile.value = "";
  };

  view.querySelectorAll("[data-sku]").forEach((el) => {
    el.onclick = () => navigator.clipboard?.writeText(el.dataset.sku).then(() => toast(`已复制 SKU: ${el.dataset.sku}`));
  });
  if ($("#copyAppId")) {
    $("#copyAppId").onclick = () => navigator.clipboard?.writeText($("#copyAppId").dataset.id).then(() => toast(`已复制 App ID: ${$("#copyAppId").dataset.id}`));
  }
  $("#snapBar")?.addEventListener("click", async (e) => {
    const p = e.target.closest(".snap-pill[data-c]");
    if (!p || p.classList.contains("on")) return;
    toast(`正在切换到 ${p.dataset.c.toUpperCase()} 版本…`);
    await api(`apps/${encodeURIComponent(bid)}/refresh`, { method: "POST", body: { country: p.dataset.c, useCache: true } });
    renderApp(bid);
  });
  const runMultiFetch = async (pickedCountries, btnEl) => {
    const hasAll = pickedCountries.every((c) => (app.pricing?.regionMatrix?.countries || []).includes(c));
    if (btnEl) { btnEl.disabled = true; btnEl.textContent = "抓取多区中…"; }
    try {
      const res = await api(`apps/${encodeURIComponent(bid)}/snapshots/fetch`, {
        method: "POST", body: { countries: pickedCountries, refresh: hasAll },
      });
      const fetched = (res.report?.fetched || []).map((c) => c.toUpperCase());
      const failed = (res.report?.failed || []).map((x) => x.country.toUpperCase());
      const parts = [];
      if (fetched.length) parts.push(`已抓取 ${fetched.join("/")}`);
      if (failed.length) parts.push(`${failed.join("/")} 暂未上架`);
      toast(parts.length ? parts.join(" · ") : "多区快照已就绪");
      renderApp(bid);
    } catch (err) {
      toast(err.message, true);
      if (btnEl) { btnEl.disabled = false; btnEl.textContent = "重试抓取"; }
    }
  };
  $("#toggleRegionPickerBtn")?.addEventListener("click", () => $("#regionPickerBar")?.classList.toggle("hidden"));
  $("#fetchMultiSnapBtn")?.addEventListener("click", (e) => runMultiFetch(["us", "cn", "jp", "tw"], e.currentTarget));
  $("#fetchPickedRegionsBtn")?.addEventListener("click", (e) => {
    const picked = $$("#regionPickerBar input:checked").map((el) => el.value).slice(0, 8);
    if (!picked.length) return toast("请至少勾选 1 个国家或地区", true);
    runMultiFetch(picked, e.currentTarget);
  });
  $("#appStoreShots")?.addEventListener("click", (e) => {
    const im = e.target.closest("img[data-i]");
    if (!im) return;
    const asoList = (app.storeScreenshots || []).map((u, idx) => ({
      kind: "aso", url: u, appName: app.name || bid, bundleId: bid,
      country: curCountry, subtitle: app.subtitle || app.category || "", idx: idx + 1,
    }));
    openLightbox(asoList, +im.dataset.i);
  });
  $("#appIpadShots")?.addEventListener("click", (e) => {
    const im = e.target.closest("img[data-ii]");
    if (!im) return;
    const list = (app.ipadScreenshots || []).map((u, idx) => ({
      kind: "aso", url: u, appName: app.name || bid, bundleId: bid,
      country: curCountry, subtitle: `${app.subtitle || app.category || ""} · iPad`, idx: idx + 1,
    }));
    openLightbox(list, +im.dataset.ii);
  });
  $$("#storeMediaTabs button").forEach((b) => {
    b.onclick = () => {
      const mt = b.dataset.mt;
      $$("#storeMediaTabs button").forEach((x) => x.classList.toggle("on", x === b));
      $("#appStoreShots")?.classList.toggle("hidden", mt !== "iphone");
      $("#appIpadShots")?.classList.toggle("hidden", mt !== "ipad");
      $("#appPreviewVideos")?.classList.toggle("hidden", mt !== "video");
    };
  });
  $("#appLangSel").onchange = async (e) => {
    const val = e.target.value;
    await api("apps/" + encodeURIComponent(bid), { method: "PATCH", body: { targetLanguage: val } });
    toast(`已设定默认采集语言：${langLabel(val) || "跟随系统默认"}`);
  };
  $$("#notesTabSeg button").forEach((b) => {
    b.onclick = () => {
      const nt = b.dataset.nt;
      $$("#notesTabSeg button").forEach((x) => x.classList.toggle("on", x === b));
      $("#teardownPane")?.classList.toggle("hidden", nt !== "teardown");
      $("#freeNotesPane")?.classList.toggle("hidden", nt !== "notes");
    };
  });
  const openAppFrameByRef = (sid, fidx) => {
    const sessions = app.sessions || [];
    let targetSess = sid ? sessions.find((sx) => sx.id === sid) : null;
    if (!targetSess) targetSess = sessions.find((sx) => (sx.frames || []).some((fr) => Number(fr.idx) === Number(fidx)));
    if (!targetSess) { toast(`未找到第 #${fidx} 帧`, true); return; }
    const list = (targetSess.frames || []).filter((fr) => !fr.hidden).map((fr) => ({ ...fr, bundleId: app.bundleId, appName: app.name, sessionId: targetSess.id, videoUrl: targetSess.videoUrl }));
    const pos = list.findIndex((fr) => Number(fr.idx) === Number(fidx));
    if (pos < 0) { toast(`未找到第 #${fidx} 帧`, true); return; }
    openLightbox(list, pos);
  };
  const renderTdRefChips = () => {
    $$("#teardownPane .td-inp").forEach((el) => {
      const box = $(`.td-ref-chips[data-ref-for="${CSS.escape(el.dataset.td)}"]`);
      if (!box) return;
      const matches = [...(el.value || "").matchAll(/#(\d+)/g)].map((m) => Number(m[1]));
      const uniq = [...new Set(matches)].slice(0, 6);
      box.innerHTML = uniq.map((n) => `<button type="button" class="td-ref-chip" data-fidx="${n}" title="点击直接查看第 #${n} 帧原图">#${n} →</button>`).join("");
      box.querySelectorAll(".td-ref-chip").forEach((b) => {
        b.onclick = () => openAppFrameByRef("", Number(b.dataset.fidx));
      });
    });
  };
  renderTdRefChips();
  const saveTeardown = debounce(async () => {
    const td = {};
    $$("#teardownPane .td-inp").forEach((el) => { td[el.dataset.td] = el.value; });
    await api("apps/" + encodeURIComponent(bid), { method: "PATCH", body: { teardown: td } });
    if ($("#notesSaveHint")) $("#notesSaveHint").textContent = "结构化拆解已自动保存";
  }, 600);
  $$("#teardownPane .td-inp").forEach((el) => {
    el.oninput = () => {
      if ($("#notesSaveHint")) $("#notesSaveHint").textContent = "正在保存…";
      renderTdRefChips();
      saveTeardown();
    };
  });
  let latestTeardownBrief = null;
  $("#autoDraftTdBtn")?.addEventListener("click", async () => {
    const btn = $("#autoDraftTdBtn");
    btn.disabled = true; btn.textContent = "生成中…";
    try {
      const br = latestTeardownBrief || await api(`apps/${encodeURIComponent(bid)}/teardown-brief`);
      latestTeardownBrief = br;
      const draft = br?.draftTeardown || {};
      const inputs = $$("#teardownPane .td-inp");
      const hasAnyEmpty = inputs.some((el) => !(el.value || "").trim() && (draft[el.dataset.td] || "").trim());
      const overwriteAll = !hasAnyEmpty && confirm("所有拆解项均已有内容，是否用最新实录证据覆盖重写？");
      let filled = 0;
      const td = {};
      inputs.forEach((el) => {
        const key = el.dataset.td;
        const val = (draft[key] || "").trim();
        if (val && (overwriteAll || !(el.value || "").trim())) {
          el.value = val;
          filled++;
        }
        td[key] = el.value;
      });
      if (filled > 0) {
        await api("apps/" + encodeURIComponent(bid), { method: "PATCH", body: { teardown: td } });
        renderTdRefChips();
        if ($("#notesSaveHint")) $("#notesSaveHint").textContent = `已自动填充 ${filled} 项拆解初稿并保存`;
        toast(`✨ 已基于实录自动填充 ${filled} 项拆解初稿`);
      } else {
        toast("暂无可补充的新实录初稿");
      }
    } catch (e) { toast(e.message, true); }
    btn.disabled = false; btn.textContent = "✨ 一键初稿";
  });
  (async () => {
    const box = $("#teardownBriefPanel");
    if (!box) return;
    try {
      const br = await api(`apps/${encodeURIComponent(bid)}/teardown-brief`);
      latestTeardownBrief = br;
      if (!box.isConnected) return;
      const fr = br.frictionAudit || {};
      const fm = fr.metrics || {};
      const pt = fr.permissionTimeline || {};
      const ent = br.entitlementMatrix || {};
      const pwc = br.paywallComparison || {};
      const tlHtml = (fr.timeline || []).length ? `<div class="td-timeline-row">${fr.timeline.map((nd, i) => `${i > 0 ? `<span class="td-tl-arrow">→</span>` : ""}<button type="button" class="td-tl-chip kind-${esc(nd.kind)}" data-sid="${esc(nd.sessionId)}" data-fidx="${nd.frameIdx}" title="点击查看该节点原图">${esc(nd.label)} <span class="muted">#${nd.frameIdx}</span></button>`).join("")}</div>` : `<div class="muted small">录制流程后将自动串联冷启动 → 权限 → 首墙 → 关墙模块 → 二次弹墙 → 订阅解锁时间线</div>`;
      const permHtml = (pt.events || []).length ? `<div class="perm-timing-bar"><span class="perm-timing-title">🔔 权限弹出时机</span><div class="perm-timing-chips">${pt.events.slice(0, 6).map((ev) => `<span class="perm-chip risk-${esc(ev.risk || "mid")}" style="cursor:pointer" data-sid="${esc(ev.sessionId)}" data-fidx="${ev.frameIdx}">${esc(ev.permType)} · 第${ev.step}步 (${ev.t ?? 0}s · ${esc(ev.stageLabel)})</span>`).join("")}</div></div>` : "";
      const insightsHtml = (fr.insights || []).length ? `<ul class="td-insights-list">${fr.insights.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : "";
      const entCard = `<div class="panel">
        <div class="td-card-head"><h2>🔓 免费版 vs 订阅后权限边界对照</h2><span class="muted small">关墙后免费权限与付费解锁差异</span></div>
        <div class="td-ent-grid">
          <div class="td-ent-col">
            <h3><span>🆓 关墙后免费态</span><span class="muted small">${(ent.freeTabs || []).length} 模块</span></h3>
            ${(ent.freeTabs || []).length ? `<div style="margin-bottom:6px">${ent.freeTabs.map((t) => `<span class="badge">${esc(t)}</span>`).join(" ")}</div>` : ""}
            <div class="td-ent-list">
              ${(ent.freeLimits || []).length ? ent.freeLimits.map((x) => `<div class="td-ent-item"><button type="button" class="td-ref-chip" data-sid="${esc(x.sessionId)}" data-fidx="${x.frameIdx}">#${x.frameIdx}</button><span>${esc(x.text)}</span></div>`).join("") : ((ent.freeHighlights || []).length ? ent.freeHighlights.slice(0, 4).map((x) => `<div class="td-ent-item"><button type="button" class="td-ref-chip" data-sid="${esc(x.sessionId)}" data-fidx="${x.frameIdx}">#${x.frameIdx}</button><span>${esc(x.label)}</span></div>`).join("") : `<div class="muted small">尚未录到关墙后的 App 内部免费模块</div>`)}
            </div>
          </div>
          <div class="td-ent-col">
            <h3><span>💎 订阅 / 试用解锁</span><span class="muted small">${(ent.paidTabs || []).length} 模块</span></h3>
            ${(ent.addedTabs || []).length ? `<div style="margin-bottom:6px"><span class="muted small">新增：</span>${ent.addedTabs.map((t) => `<span class="badge ok">+ ${esc(t)}</span>`).join(" ")}</div>` : ((ent.paidTabs || []).length ? `<div style="margin-bottom:6px">${ent.paidTabs.map((t) => `<span class="badge">${esc(t)}</span>`).join(" ")}</div>` : "")}
            <div class="td-ent-list">
              ${(ent.paidHighlights || []).length ? ent.paidHighlights.slice(0, 4).map((x) => `<div class="td-ent-item"><button type="button" class="td-ref-chip" data-sid="${esc(x.sessionId)}" data-fidx="${x.frameIdx}">#${x.frameIdx}</button><span>${esc(x.label)}</span></div>`).join("") : `<div class="muted small">尚未录制试用/订阅后流程</div>`}
            </div>
          </div>
        </div>
      </div>`;
      const pwCard = `<div class="panel">
        <div class="td-card-head"><h2>🧱 多堵付费墙策略对照</h2><span class="muted small">${esc(pwc.strategySummary || "")}</span></div>
        ${(pwc.items || []).length ? `<div style="overflow-x:auto"><table class="td-pw-table"><thead><tr><th>缩略图</th><th>触发节点</th><th>步数 / 耗时</th><th>价格档位</th><th>试用 / 折扣</th><th>CTA / 备注</th></tr></thead><tbody>${pwc.items.map((it) => `<tr>
          <td>${it.thumbUrl ? `<img class="td-pw-thumb" src="${esc(it.thumbUrl)}" data-sid="${esc(it.sessionId)}" data-fidx="${it.frameIdx}" title="点击放大">` : `#${it.frameIdx}`}</td>
          <td><b>${esc(it.slotLabel)}</b><div class="muted small">#${it.frameIdx}</div></td>
          <td>第 ${it.step} 步<div class="muted small">${it.t ?? 0}s</div></td>
          <td>${esc((it.pricePoints || []).join(" / ") || "-")}</td>
          <td>${esc([it.trialText, it.discountText].filter(Boolean).join(" · ") || "-")}</td>
          <td>${esc(it.ctaText || it.note || "-")}</td>
        </tr>`).join("")}</tbody></table></div>` : `<div class="muted small">暂未捕捉到付费墙页面</div>`}
      </div>`;
      box.innerHTML = `<div class="panel">
        <div class="td-card-head"><h2>🚦 冷启动摩擦与权限时机体检</h2><span class="badge ${fr.riskLevel === "high" ? "warn" : (fr.riskLevel === "low" ? "ok" : "")}">${fr.riskLevel === "high" ? "高摩擦风险" : (fr.riskLevel === "low" ? "低摩擦体验" : "中等摩擦")}</span></div>
        <div class="ux-kpi-row">
          <span class="ux-kpi">冷启动引导<strong>${fm.onboardingSteps || 0} 步${fm.quizSteps ? `（${fm.quizSteps} 问卷）` : ""}</strong></span>
          <span class="ux-kpi">首堵付费墙<strong>${fm.firstPaywallStep ? `第 ${fm.firstPaywallStep} 步 · ${fm.firstPaywallTime ?? 0}s` : "未触发"}</strong></span>
          <span class="ux-kpi">付费墙形态<strong>${esc(fm.paywallModelLabel || "-")}</strong></span>
          <span class="ux-kpi">权限弹窗<strong>${pt.count || 0} 次</strong></span>
          ${fm.closeDelaySec != null ? `<span class="ux-kpi">关闭延迟<strong>${fm.closeDelaySec}s</strong></span>` : ""}
          ${fm.timeToFirstValueSec != null ? `<span class="ux-kpi">购后首值 TTFV<strong>${fm.timeToFirstValueSec}s</strong></span>` : ""}
        </div>
        ${tlHtml}
        ${permHtml}
        ${insightsHtml}
      </div>${entCard}${pwCard}`;
      box.querySelectorAll("[data-fidx]").forEach((el) => {
        el.onclick = () => openAppFrameByRef(el.dataset.sid || "", Number(el.dataset.fidx));
      });
    } catch (e) {
      box.innerHTML = `<div class="panel"><div class="muted small">拆解总览加载失败：${esc(e.message)}</div></div>`;
    }
  })();
  $("#appNotes").oninput = debounce(async (e) => {
    await api("apps/" + encodeURIComponent(bid), { method: "PATCH", body: { notes: e.target.value } });
    if ($("#notesSaveHint")) $("#notesSaveHint").textContent = "自由笔记已自动保存";
  }, 600);
  wireRevenuePanel(bid, app);
  loadAppReviewsPanel(bid, app, curCountry);
  if (hasAnyTrialOrPaid && $("#freeVsTrialPanel")) {
    const loadPostPaywallPanel = async () => {
      const box = $("#freeVsTrialPanel");
      if (!box) return;
      try {
        const res = await api(`apps/${encodeURIComponent(bid)}/free-vs-trial`);
        if (!box.isConnected) return;
        if (!res?.comparable) {
          const trialSess = (app.sessions || []).find((s) => s.subState === "trial" || s.subState === "paid");
          if (trialSess) {
            try {
              const single = await api(`apps/${encodeURIComponent(bid)}/sessions/${encodeURIComponent(trialSess.id)}/post-paywall`);
              const sa = single?.settingsAudit || {};
              const secCnt = (single?.secondaryMonetization || []).length;
              box.innerHTML = `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
                  <h2 style="margin:0">💎 已订阅后体验单流程拆解</h2>
                  <a class="btn soft sm" href="#/capture/${encodeURIComponent(bid)}?sub=free">📲 补录未订阅态解锁对比 →</a>
                </div>
                <div class="ux-kpi-row" style="margin-bottom:10px">
                  <span class="ux-kpi">购后欢迎页<strong>${single?.hasPostPurchaseWelcome ? "有" : "无 / 直入首页"}</strong></span>
                  <span class="ux-kpi">首值耗时 (TTFV)<strong>${single?.timeToFirstValueSec != null ? `${single.timeToFirstValueSec}s` : "-"}</strong></span>
                  <span class="ux-kpi">底部 Tab<strong>${esc((single?.navigationTabs || []).join(" / ") || "-")}</strong></span>
                  <span class="ux-kpi">已订阅设置页<strong>${sa.cleanSubscribedSettings ? "极简隐藏升级" : (sa.hasSettingsScreen ? "保留升级入口" : "未录设置页")}</strong></span>
                  <span class="ux-kpi">二次变现点数包<strong>${secCnt} 处</strong></span>
                </div>
                <div class="muted small">${esc(res?.recommendation || "补录一条未订阅态流程后可自动生成 Free vs Trial 解锁清单")}</div>`;
              return;
            } catch {}
          }
          box.innerHTML = `<h2 style="margin:0 0 6px">💎 Free vs Trial 付费后解锁拆解</h2>
            <div class="muted small">${esc(res?.recommendation || "需同时具备未订阅态与试用态流程方可对比")}</div>`;
          return;
        }
        const ta = res.trialAnalysis || {};
        const ud = res.unlockDiff || {};
        const sa = ta.settingsAudit || {};
        const secCnt = (ud.secondaryMonetization || []).length;
        const newTabs = (ud.newNavigationTabs || []).join(" / ");
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
            <h2 style="margin:0">💎 Free vs Trial 付费后解锁拆解</h2>
            <span class="pill ${res.paired ? "ok" : ""}">${res.paired ? "已配对两段流程" : "跨流程对比"}</span>
          </div>
          <div class="ux-kpi-row" style="margin-bottom:10px">
            <span class="ux-kpi">购后欢迎页<strong>${ta.hasPostPurchaseWelcome ? "有" : "无 / 直入首页"}</strong></span>
            <span class="ux-kpi">首值耗时 (TTFV)<strong>${ta.timeToFirstValueSec != null ? `${ta.timeToFirstValueSec}s` : "-"}</strong></span>
            <span class="ux-kpi">底部 Tab<strong>${esc((ta.navigationTabs || []).join(" / ") || "-")}</strong></span>
            ${newTabs ? `<span class="ux-kpi">新增专属 Tab<strong>${esc(newTabs)}</strong></span>` : ""}
            <span class="ux-kpi">已订阅设置页<strong>${sa.cleanSubscribedSettings ? "极简隐藏升级" : (sa.hasSettingsScreen ? "保留升级入口" : "未录设置页")}</strong></span>
            <span class="ux-kpi">二次变现点数包<strong>${secCnt} 处</strong></span>
          </div>
          ${(res.takeaways || []).length ? `<ul class="tips" style="margin:0">${res.takeaways.map((tk) => `<li>${esc(tk)}</li>`).join("")}</ul>` : ""}`;
      } catch (err) {
        if (!box.isConnected) return;
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <h2 style="margin:0">💎 Free vs Trial 付费后解锁拆解</h2>
            <button type="button" class="btn ghost sm" id="retryFreeVsTrialBtn">重试</button>
          </div>
          <div class="small" style="color:var(--danger);margin-top:6px">分析加载失败：${esc(err.message)}</div>`;
        $("#retryFreeVsTrialBtn", box)?.addEventListener("click", () => {
          box.innerHTML = `<h2 style="margin:0 0 8px">💎 Free vs Trial 付费后解锁拆解</h2><div class="muted small">重新分析中…</div>`;
          loadPostPaywallPanel();
        });
      }
    };
    loadPostPaywallPanel();
  }
  $("#refresh").onclick = async () => {
    $("#appMoreMenu").classList.add("hidden");
    toast("正在抓取商店数据…");
    await api(`apps/${encodeURIComponent(bid)}/refresh`, { method: "POST", body: { country: $("#countrySel").value } });
    S.appsCache = [];
    renderApp(bid); toast("已刷新");
  };
  $("#reocrBtn").onclick = async () => {
    $("#appMoreMenu").classList.add("hidden");
    toast("正在运行本地 OCR 识别…");
    const res = await api(`apps/${encodeURIComponent(bid)}/reocr`, { method: "POST" });
    renderApp(bid); toast(`已更新 ${res.updated} 张截图文字与标签`);
  };
  $("#delApp").onclick = async () => {
    $("#appMoreMenu").classList.add("hidden");
    if (!confirm(`确定删除「${app.name}」及其所有采集截图？此操作不可恢复。`)) return;
    await api("apps/" + encodeURIComponent(bid), { method: "DELETE" });
    S.appsCache = [];
    location.hash = "#/";
  };

  const highlightPatternShots = (pid, scope = view) => {
    const matches = $$(".shot", scope).filter((sh) => (sh.dataset.pats || "").split(",").includes(pid));
    if (!matches.length) {
      toast(`当前视图暂无标记「${S.patternMap[pid]?.name || pid}」的页面`);
      return;
    }
    const visibleFirst = matches.find((sh) => !sh.classList.contains("hidden")) || matches[0];
    visibleFirst.scrollIntoView({ behavior: "smooth", block: "center" });
    matches.forEach((sh) => {
      sh.classList.remove("flash-ring");
      void sh.offsetWidth;
      sh.classList.add("flash-ring");
      setTimeout(() => sh.classList.remove("flash-ring"), 1800);
    });
    toast(`已定位「${S.patternMap[pid]?.name || pid}」（共 ${matches.length} 处）`);
  };

  $(".funnel-bar", view)?.addEventListener("click", (e) => {
    const pill = e.target.closest(".pattern-pill[data-pat]");
    if (pill) highlightPatternShots(pill.dataset.pat, view);
  });

  view.querySelectorAll(".session").forEach((el) => {
    const sid = el.dataset.sid;
    const s = app.sessions.find((x) => x.id === sid);
    const vid = $("video", el);
    const clipLabel = $(".clip-label", el);
    const clipReset = $(".clip-reset", el);
    const scrubCur = $(".scrubber-cur", el);
    let activeSeg = null;
    const rerenderKeepScroll = async () => {
      const y = window.scrollY;
      await renderApp(bid);
      window.scrollTo(0, y);
    };
    const playClipRange = (t0, t1, label) => {
      if (!vid) return;
      const start = Math.max(0, Number(t0) || 0);
      const end = (t1 != null && Number(t1) > start) ? Number(t1) : null;
      activeSeg = { start, end };
      if (clipLabel) clipLabel.textContent = label || `循环 (${start}s${end ? `–${end}s` : ""})`;
      if (clipReset) clipReset.classList.remove("hidden");
      const playFrom = () => {
        vid.currentTime = start;
        vid.play().catch(() => {});
      };
      if (vid.readyState >= 1) playFrom();
      else vid.addEventListener("loadedmetadata", playFrom, { once: true });
    };
    $("input.sname", el).onchange = (e) => api(`apps/${encodeURIComponent(bid)}/sessions/${sid}`, { method: "PATCH", body: { name: e.target.value } }).then(() => toast("已重命名"));
    $(".sub-pill", el)?.addEventListener("click", async () => {
      const order = ["free", "trial", "paid"];
      const curSub = order.includes(s.subState) ? s.subState : "free";
      const next = order[(order.indexOf(curSub) + 1) % order.length];
      await api(`apps/${encodeURIComponent(bid)}/sessions/${encodeURIComponent(sid)}`, { method: "PATCH", body: { subState: next } });
      toast(`已切换流程状态为：${SUB_STATE_INFO[next]?.label || next}`);
      rerenderKeepScroll();
    });
    $(".sess-view-toggle", el)?.addEventListener("click", () => {
      const cur = S.appViewMode[sid] || "chapters";
      S.appViewMode[sid] = cur === "chapters" ? "timeline" : "chapters";
      rerenderKeepScroll();
    });
    $(".rebuild-ch-btn", el)?.addEventListener("click", async (e) => {
      if (s.manualChapters && !confirm("当前流程已有手动章节编辑，重新自动划分将恢复默认分章，继续吗？")) return;
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}/chapters/rebuild`, { method: "POST", body: { retag: true } });
        toast("已重新划分章节与识别转化套路");
        await rerenderKeepScroll();
      } catch (err) { toast(err.message, true); btn.disabled = false; }
    });
    $(".dedupe-sess", el)?.addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true; btn.textContent = "整理中…";
      try {
        const res = await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}/dedupe`, { method: "POST", body: { synthesizeVideo: true } });
        toast(`已清理动画重复：${res.before} → ${res.after} 个阶段${res.videoFile ? "（已生成同步视频）" : ""}`);
        rerenderKeepScroll();
      } catch (err) { toast(err.message, true); btn.disabled = false; btn.textContent = "智能去重"; }
    });
    const renderUxPanel = async (deep = false) => {
      const box = $(".ux-panel", el);
      if (!box) return;
      box.classList.remove("hidden");
      box.innerHTML = `<div class="muted small">${deep ? "正在抽取 5fps 局部原视频精测关闭按钮延迟与假加载…" : "正在分析交互状态机、Quiz 决策树与微帧延迟…"}</div>`;
      try {
        const ux = await api(`apps/${encodeURIComponent(bid)}/sessions/${encodeURIComponent(sid)}/ux-analysis${deep ? "?deep=1" : ""}`);
        const sm = ux.stateMachine || {};
        const qt = ux.quizTree || {};
        const mt = ux.microTimings || {};
        const summ = mt.summary || {};
        const closeTxt = summ.maxCloseDelaySec != null ? `${summ.maxCloseDelaySec}s (${summ.measuredSource || "frames"})` : "无迟现关闭";
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong style="font-size:13px">UX 动效与路由反推</strong>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${s.videoUrl ? `<button type="button" class="btn soft sm ux-deep-btn">⚡ 5fps 原视频精测</button>` : ""}
              <button type="button" class="btn ghost sm ux-copy-mmd">复制 Mermaid</button>
            </div>
          </div>
          <div class="ux-kpi-row">
            <span class="ux-kpi">原始帧 → 去重节点<strong>${sm.rawFrameCount || 0} → ${sm.nodeCount || 0}</strong></span>
            <span class="ux-kpi">有效冷启动节点<strong>${sm.onboardingNodeCount || 0}</strong></span>
            <span class="ux-kpi">Quiz 题数<strong>${qt.questionCount || 0}</strong></span>
            <span class="ux-kpi">最大关闭延迟<strong>${esc(closeTxt)}</strong></span>
            <span class="ux-kpi">假加载总时长<strong>${summ.totalFakeLoadingSec || 0}s</strong></span>
          </div>
          ${(qt.questions || []).length ? `
            <div class="ux-quiz-list">
              ${qt.questions.slice(0, 6).map((q) => `
                <div class="ux-quiz-card">
                  <div><strong>${esc(q.id)}</strong> (${esc(q.selectionMode)}) · ${esc(q.question)}</div>
                  <div class="muted small" style="margin-top:3px">选项：${esc((q.options || []).map((o) => o.text).slice(0, 4).join(" / ") || "-")}${q.selectedOption ? ` · 选中：${esc(q.selectedOption)}` : ""}</div>
                </div>`).join("")}
            </div>` : ""}
          <pre class="ux-mmd-pre">${esc(sm.mermaid || "")}</pre>`;
        $(".ux-copy-mmd", box)?.addEventListener("click", () => {
          navigator.clipboard?.writeText(sm.mermaid || "").then(() => toast("已复制 Mermaid 状态机")).catch(() => toast("复制失败", true));
        });
        $(".ux-deep-btn", box)?.addEventListener("click", () => renderUxPanel(true));
      } catch (err) {
        box.innerHTML = `<div class="muted small">UX 反推失败：${esc(err.message)}</div>`;
      }
    };
    $(".ux-panel-btn", el)?.addEventListener("click", () => {
      const box = $(".ux-panel", el);
      if (!box) return;
      if (!box.classList.contains("hidden")) {
        box.classList.add("hidden");
        return;
      }
      renderUxPanel(false);
    });
    $(".del-sess", el).onclick = async () => {
      if (!confirm("删除这个流程及其全部截图？")) return;
      await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}`, { method: "DELETE" }); renderApp(bid);
    };
    el.querySelectorAll(".sess-filter .chip").forEach((c) => {
      c.onclick = () => {
        el.querySelectorAll(".sess-filter .chip").forEach((x) => x.classList.toggle("on", x === c));
        const t = c.dataset.t;
        el.querySelectorAll(".shot").forEach((sh) => {
          const tags = (sh.dataset.tags || "").split(",").filter(Boolean);
          sh.classList.toggle("hidden", !!(t && !tags.includes(t)));
        });
        el.querySelectorAll(".chapter-card").forEach((card) => {
          const vis = card.querySelectorAll(".shot:not(.hidden)").length;
          card.classList.toggle("hidden", vis === 0);
        });
      };
    });
    const spBtn = $(".speed-btn", el);
    if (spBtn && vid) {
      const speeds = [1, 1.5, 2];
      spBtn.onclick = () => {
        const next = speeds[(speeds.indexOf(vid.playbackRate) + 1) % speeds.length];
        vid.playbackRate = next;
        spBtn.textContent = `${next}x`;
      };
    }
    if (clipReset && vid) {
      clipReset.onclick = () => {
        activeSeg = null;
        if (clipLabel) clipLabel.textContent = "全片播放";
        clipReset.classList.add("hidden");
      };
    }
    el.querySelectorAll(".ch-seg").forEach((seg) => {
      seg.onclick = () => {
        const cid = seg.dataset.cid;
        const chTitle = seg.dataset.title || "本章";
        el.querySelectorAll(".ch-nav-pill, .chapter-card, .ch-seg").forEach((n) => n.classList.toggle("on", n.dataset.cid === cid));
        if (scrubCur) scrubCur.textContent = chTitle;
        [...el.querySelectorAll(".chapter-card")].find((n) => n.dataset.cid === cid)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        playClipRange(seg.dataset.t, seg.dataset.tend, `播本章 · ${chTitle}`);
      };
    });
    if (vid) {
      vid.ontimeupdate = () => {
        const curT = vid.currentTime;
        if (activeSeg && activeSeg.end != null && curT >= activeSeg.end) {
          vid.currentTime = activeSeg.start;
          return;
        }
        let activeFrame = null;
        for (const f of s.frames) {
          if (f.t <= curT + 0.35) activeFrame = f;
        }
        const activeIdx = activeFrame?.idx ?? null;
        const activeCid = activeFrame?.chapterId ?? null;
        el.querySelectorAll(".shot").forEach((sh) => sh.classList.toggle("active-step", +sh.dataset.idx === activeIdx));
        if (activeCid) {
          el.querySelectorAll(".chapter-card, .ch-nav-pill, .ch-seg").forEach((n) => n.classList.toggle("on", n.dataset.cid === activeCid));
          if (scrubCur) scrubCur.textContent = `${activeFrame.chapterTitle || "章节"} (${Math.floor(curT)}s)`;
        }
      };
    }
    el.querySelectorAll(".ch-title-inp").forEach((inp) => {
      inp.onchange = async () => {
        try {
          await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}/chapters/${encodeURIComponent(inp.dataset.cid)}`, {
            method: "PATCH", body: { title: inp.value.trim() },
          });
          toast("章节标题已更新");
          await rerenderKeepScroll();
        } catch (err) { toast(err.message, true); }
      };
    });
    el.querySelectorAll(".ch-type-sel").forEach((sel) => {
      sel.onchange = async () => {
        try {
          await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}/chapters/${encodeURIComponent(sel.dataset.cid)}`, {
            method: "PATCH", body: { type: sel.value },
          });
          toast(`已调整章节类型为「${chTypeName(sel.value)}」`);
          await rerenderKeepScroll();
        } catch (err) { toast(err.message, true); }
      };
    });
    ($(".flows-wrap", el) || el).onclick = async (e) => {
      const navPill = e.target.closest(".ch-nav-pill[data-cid]");
      if (navPill) {
        const cid = navPill.dataset.cid;
        el.querySelectorAll(".ch-nav-pill, .chapter-card, .ch-seg").forEach((n) => n.classList.toggle("on", n.dataset.cid === cid));
        [...el.querySelectorAll(".chapter-card")].find((n) => n.dataset.cid === cid)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        if (vid && navPill.dataset.t !== undefined) {
          try { vid.currentTime = Math.max(0, +navPill.dataset.t || 0); } catch {}
        }
        return;
      }
      const chPlay = e.target.closest(".ch-play-btn");
      if (chPlay) {
        e.stopPropagation();
        playClipRange(chPlay.dataset.t, chPlay.dataset.tend, `播本章 · ${chPlay.dataset.title || ""}`);
        return;
      }
      const mergeBtn = e.target.closest(".ch-merge-btn");
      if (mergeBtn) {
        e.stopPropagation();
        mergeBtn.disabled = true;
        try {
          await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}/chapters/${encodeURIComponent(mergeBtn.dataset.cid)}/merge-prev`, { method: "POST", body: {} });
          toast("已合并到上一章");
          await rerenderKeepScroll();
        } catch (err) { toast(err.message, true); mergeBtn.disabled = false; }
        return;
      }
      const splitBtn = e.target.closest(".shot-split-btn");
      if (splitBtn) {
        e.stopPropagation();
        splitBtn.disabled = true;
        try {
          await api(`apps/${encodeURIComponent(bid)}/sessions/${sid}/chapters/split`, { method: "POST", body: { frameIdx: +splitBtn.dataset.fidx } });
          toast("已拆分为新章节");
          await rerenderKeepScroll();
        } catch (err) { toast(err.message, true); splitBtn.disabled = false; }
        return;
      }
      const colBtn = e.target.closest(".ch-collect-btn");
      if (colBtn) {
        e.stopPropagation();
        openCollectModal({
          kind: "chapter", bundleId: bid, sessionId: sid, chapterId: colBtn.dataset.cid,
          label: `${app.name || bid} · ${colBtn.dataset.title || "章节"}`,
        });
        return;
      }
      const shotColBtn = e.target.closest(".shot-collect-btn");
      if (shotColBtn) {
        e.stopPropagation();
        openCollectModal({
          kind: "frame", bundleId: bid, sessionId: sid, frameIdx: +shotColBtn.dataset.fidx,
          label: `${app.name || bid} · #${shotColBtn.dataset.fidx}`,
        });
        return;
      }
      const patBtn = e.target.closest(".pattern-pill[data-pat]");
      if (patBtn) {
        e.stopPropagation();
        highlightPatternShots(patBtn.dataset.pat, el);
        return;
      }
      const seek = e.target.closest(".seek-btn");
      if (seek && vid) {
        e.stopPropagation();
        const t0 = Math.max(0, +seek.dataset.t || 0);
        const t1 = seek.dataset.tend ? +seek.dataset.tend : null;
        const stepNo = seek.dataset.idx || "";
        playClipRange(t0, t1, `循环 #${stepNo} (${t0}s${t1 != null && t1 > t0 ? `–${t1}s` : ""})`);
        return;
      }
      if (e.target.closest("input, select, button")) return;
      const sh = e.target.closest(".shot"); if (!sh) return;
      if (vid) { vid.currentTime = Math.max(0, +sh.dataset.t || 0); }
      const list = s.frames.map((f) => ({
        ...f, bundleId: bid, sessionId: sid, appName: app.name,
        videoUrl: f.videoUrl || s.videoUrl || "",
        language: s.language || "", deviceName: s.deviceName || "",
        sessionName: s.deviceName ? `${s.name} · ${s.deviceName}` : s.name,
      }));
      openLightbox(list, list.findIndex((f) => f.idx === +sh.dataset.idx), () => rerenderKeepScroll());
    };
  });

  api(`apps/${encodeURIComponent(bid)}/related`).then((rel) => {
    const box = $("#relatedBox");
    if (!box) return;
    const renderList = (title, items) => items.length ? `<div class="muted small" style="margin:8px 0 4px">${title}</div>` + items.map((x) => `
      <div class="rel-row">
        <img src="${esc(x.icon)}" onerror="this.style.visibility='hidden'">
        <div style="min-width:0;flex:1">
          <div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:500">${esc(x.name)}</div>
          <div class="muted small">${esc(x.category || "")} · ★ ${x.rating || "-"} (${fmtNum(x.ratingCount)})</div>
        </div>
        ${x.inLibrary
          ? `<a class="btn ghost sm" href="#/app/${encodeURIComponent(x.bundleId)}">查看</a>`
          : `<button class="btn soft sm" data-add-bid="${esc(x.bundleId)}" data-c="${esc(x.country || "us")}">＋ 入库</button>`}
      </div>`).join("") : "";
    const html = renderList("用户还购买 / 相似竞品", rel.similar) + renderList("同开发者其他应用", rel.developerApps);
    box.innerHTML = `<h2>相似竞品 & 同开发者应用</h2>${html || `<div class="muted small">暂无推荐竞品数据</div>`}`;
    box.onclick = async (e) => {
      const btn = e.target.closest("[data-add-bid]"); if (!btn) return;
      btn.disabled = true; btn.textContent = "抓取中…";
      try {
        await api("apps", { method: "POST", body: { bundleId: btn.dataset.addBid, country: btn.dataset.c } });
        btn.outerHTML = `<a class="btn ghost sm" href="#/app/${encodeURIComponent(btn.dataset.addBid)}">查看</a>`;
        toast("已加入应用库");
      } catch (err) { toast(err.message, true); btn.disabled = false; btn.textContent = "＋ 入库"; }
    };
  }).catch(() => {
    const box = $("#relatedBox");
    if (box) box.innerHTML = `<h2>相似竞品 & 同开发者应用</h2><div class="muted small">暂时无法获取关联数据</div>`;
  });
}

function wireRevenuePanel(bid, app) {
  const revEl = $("#estRevInp"), dlEl = $("#estDlInp"), perEl = $("#estPeriodSel"), srcEl = $("#estSrcInp"), rpdEl = $("#estRpdVal");
  if (!revEl || !dlEl) return;
  const updateRpdPreview = () => {
    const r = parseShortNum(revEl.value), d = parseShortNum(dlEl.value);
    const val = calcRpd(r, d);
    if (rpdEl) rpdEl.textContent = val != null ? `$${val.toFixed(2)} / 下载` : "填写营收与下载后自动计算";
    return { estRevenue: r, estDownloads: d };
  };
  const saveEst = async () => {
    const { estRevenue, estDownloads } = updateRpdPreview();
    if (revEl.value.trim() && estRevenue == null) { toast("月营收格式无效，可输入如 180000 或 180k", true); return; }
    if (dlEl.value.trim() && estDownloads == null) { toast("月下载格式无效，可输入如 120000 或 120k", true); return; }
    try {
      await api("apps/" + encodeURIComponent(bid), {
        method: "PATCH",
        body: {
          estRevenue,
          estDownloads,
          estPeriod: perEl?.value || "近30天",
          estSource: srcEl?.value.trim() || "",
        },
      });
      if (estRevenue != null) revEl.value = String(estRevenue);
      if (estDownloads != null) dlEl.value = String(estDownloads);
      toast("已保存营收与 RPD 估算");
    } catch (e) { toast(e.message, true); }
  };
  revEl.oninput = updateRpdPreview;
  dlEl.oninput = updateRpdPreview;
  [revEl, dlEl, srcEl].forEach((el) => { if (el) el.onchange = saveEst; });
  if (perEl) perEl.onchange = saveEst;
}

function loadAppReviewsPanel(bid, app, curCountry) {
  const box = $("#reviewsPanel");
  if (!box) return;
  const allCodes = storeCountryOptions().map((c) => c.code);
  const countries = [...new Set([curCountry || "us", ...(app.snapshotCountries || []), ...allCodes].filter(Boolean))];
  const state = { data: null, cachedCountries: [], country: curCountry || "us", sortBy: "mostrecent", starMode: "low", pain: "", showAll: false, fetching: false };

  const renderBox = () => {
    if (!box.isConnected) return;
    const rev = state.data;
    const items = rev?.items || [];
    const sm = rev?.summary || {};
    const pains = sm.painCounts || {};
    const starCounts = sm.starCounts || {};
    const totalRev = sm.total || items.length || 0;
    const painLabels = sm.painLabels || S.reviewPainMap || {};

    const filtered = items.filter((it) => {
      if (state.starMode === "low" && (it.rating || 0) > 2) return false;
      if (state.pain && !(it.pains || []).includes(state.pain)) return false;
      return true;
    });
    const shown = state.showAll ? filtered : filtered.slice(0, 10);

    box.innerHTML = `
      <div class="rev-head-row">
        <h2>${ico("message", 16)} App Store 公开评论与差评痛点</h2>
        <div class="rev-ctrl-group">
          <select id="revCountrySel" title="选择评论抓取地区">${countries.map((c) => `<option value="${esc(c)}" ${c === state.country ? "selected" : ""}>${esc(c.toUpperCase())}</option>`).join("")}</select>
          <select id="revSortSel" title="评论排序方式">
            <option value="mostrecent" ${state.sortBy === "mostrecent" ? "selected" : ""}>最新评论</option>
            <option value="mosthelpful" ${state.sortBy === "mosthelpful" ? "selected" : ""}>最有帮助</option>
          </select>
          ${app.trackId
            ? `<button type="button" class="btn soft sm" id="fetchRevBtn" ${state.fetching ? "disabled" : ""}>${ico("refresh", 12)} ${state.fetching ? "抓取中…" : (items.length ? "刷新评论" : "拉取最新评论")}</button>`
            : `<span class="muted small">缺少 App ID</span>`}
        </div>
      </div>
      ${state.cachedCountries.length > 1 ? `<div class="snap-bar" style="margin-bottom:10px">
        <span class="muted small">已缓存地区：</span>
        ${state.cachedCountries.map((c) => `<button type="button" class="snap-pill ${c === (rev?.country || state.country) ? "on" : ""}" data-rev-c="${esc(c)}">${esc(c.toUpperCase())}</button>`).join("")}
      </div>` : ""}
      ${!items.length ? `<div class="muted small" style="padding:8px 0">
        ${rev ? "该地区近百条样本中暂无评论记录，可切换商店地区或稍后重试。" : "点击「拉取最新评论」免费获取近期 App Store 公开评价，自动聚焦 1–2★ 扣费、强付费与功能吐槽。"}
      </div>` : `
      <div class="rev-summary-row">
        <div class="rev-kpis">
          <span>样本 <b>${totalRev}</b> 条</span>
          <span>样本均分 <b>★ ${sm.avgRating || "-"}</b></span>
          <span>1–2★ 差评 <b>${sm.lowStarCount || 0}</b> 条 (${sm.lowStarRatio ?? 0}%)</span>
        </div>
        ${totalRev ? `<div class="star-bars">${[5, 4, 3, 2, 1].map((s) => {
          const cnt = Number(starCounts[String(s)] || 0);
          const pct = Math.round(cnt * 100 / totalRev);
          return `<div class="star-bar-row"><span style="width:24px">${s}★</span><div class="star-bar-track"><div class="star-bar-fill" style="width:${pct}%${s <= 2 ? ";background:var(--danger)" : ""}"></div></div><span style="width:28px;text-align:right">${cnt}</span></div>`;
        }).join("")}</div>` : ""}
        <span class="muted small">地区 ${esc((rev.country || state.country).toUpperCase())} · ${(rev.fetchedAt || "").slice(5, 16).replace("T", " ")}</span>
      </div>
      <div class="pain-bar">
        <button type="button" class="pain-pill ${state.starMode === "low" ? "on" : ""}" data-star="low">1–2★ 差评痛点 (${sm.lowStarCount || 0})</button>
        <button type="button" class="pain-pill ${state.starMode === "all" ? "on" : ""}" data-star="all">全部评价 (${items.length})</button>
        ${Object.entries(pains).map(([pid, cnt]) => `<button type="button" class="pain-pill ${state.pain === pid ? "on" : ""}" data-pain="${esc(pid)}">${esc(painLabels[pid] || pid)} <b>${cnt}</b></button>`).join("")}
      </div>
      ${shown.length ? `<div class="review-list">
        ${shown.map((rv) => {
          const r = rv.rating || 1;
          const sCls = r <= 2 ? "star-low" : r === 3 ? "star-mid" : "star-high";
          return `<div class="review-card">
            <div class="review-card-head">
              <span class="star-pill ${sCls}">${r}★</span>
              <b style="font-size:13px">${esc(rv.title || "无标题")}</b>
              ${(rv.pains || []).map((pid) => `<span class="pattern-pill static g-monetize">${esc(painLabels[pid] || pid)}</span>`).join("")}
              <span class="muted small" style="margin-left:auto">${esc(rv.author || "匿名")} · v${esc(rv.version || "-")} · ${esc(rv.updated || "")}</span>
            </div>
            <p class="review-body">${esc(rv.content || "")}</p>
          </div>`;
        }).join("")}
      </div>` : `<div class="muted small" style="padding:10px 0">当前筛选条件下暂无匹配评价</div>`}
      ${!state.showAll && filtered.length > 10 ? `<div style="margin-top:10px;text-align:center"><button type="button" class="btn ghost sm" id="revShowAllBtn">展开其余 ${filtered.length - 10} 条评价</button></div>` : ""}
      `}`;

    $("#revCountrySel", box)?.addEventListener("change", (e) => { state.country = e.target.value; });
    $("#revSortSel", box)?.addEventListener("change", (e) => { state.sortBy = e.target.value; });
    box.querySelectorAll("[data-rev-c]").forEach((btn) => {
      btn.onclick = async () => {
        const c = btn.dataset.revC;
        try {
          const res = await api(`apps/${encodeURIComponent(bid)}/reviews?country=${encodeURIComponent(c)}`);
          if (res?.reviews) {
            state.data = res.reviews;
            state.country = c;
            if (Array.isArray(res.cachedCountries)) state.cachedCountries = res.cachedCountries;
            state.starMode = (state.data?.summary?.lowStarCount || 0) > 0 ? "low" : "all";
            state.pain = "";
            state.showAll = false;
            renderBox();
          }
        } catch (err) { toast(err.message, true); }
      };
    });
    $("#fetchRevBtn", box)?.addEventListener("click", async () => {
      state.fetching = true;
      renderBox();
      try {
        const res = await api(`apps/${encodeURIComponent(bid)}/reviews/fetch`, {
          method: "POST", body: { country: state.country, pages: 3, sortBy: state.sortBy },
        });
        state.data = res.reviews;
        if (Array.isArray(res.cachedCountries)) state.cachedCountries = res.cachedCountries;
        state.starMode = (state.data?.summary?.lowStarCount || 0) > 0 ? "low" : "all";
        state.pain = "";
        state.showAll = false;
        toast(`已获取 ${state.data?.items?.length || 0} 条公开评论`);
      } catch (err) { toast(err.message, true); }
      state.fetching = false;
      renderBox();
    });
    box.querySelectorAll("[data-star]").forEach((btn) => {
      btn.onclick = () => { state.starMode = btn.dataset.star; state.showAll = false; renderBox(); };
    });
    box.querySelectorAll("[data-pain]").forEach((btn) => {
      btn.onclick = () => { state.pain = state.pain === btn.dataset.pain ? "" : btn.dataset.pain; state.showAll = false; renderBox(); };
    });
    $("#revShowAllBtn", box)?.addEventListener("click", () => { state.showAll = true; renderBox(); });
  };

  renderBox();
  api(`apps/${encodeURIComponent(bid)}/reviews`).then((res) => {
    if (Array.isArray(res?.cachedCountries)) state.cachedCountries = res.cachedCountries;
    if (res?.reviews) {
      state.data = res.reviews;
      if (res.reviews.country) state.country = res.reviews.country;
      if (res.reviews.sortBy) state.sortBy = res.reviews.sortBy;
      state.starMode = (res.reviews.summary?.lowStarCount || 0) > 0 ? "low" : "all";
      renderBox();
    }
  }).catch(() => {});
}

const TRIGGER_NAMES = {
  launch: "启动", click: "点击", auto_click: "AI点击", right_click: "右键", scroll: "滚动", key: "按键", manual: "手动", checkpoint: "节点打点", auto: "跳转",
};
function triggerBadge(tr) {
  const lbl = TRIGGER_NAMES[tr];
  return lbl ? `<span class="trigger-badge">${esc(lbl)}</span>` : "";
}
function clickDotHtml(f) {
  const a = f?.nextAction;
  if (!a || a.x == null || a.y == null) return "";
  const tip = a.label ? `AI 点击「${a.label}」(${a.t ?? f.t}s)` : `体验官操作 (${a.t ?? f.t}s): ${a.type || "click"}`;
  return `<span class="click-dot" style="left:${(a.x * 100).toFixed(1)}%;top:${(a.y * 100).toFixed(1)}%" title="${esc(tip)}"></span>`;
}
function stageSpanText(f) {
  return (f.tEnd != null && f.tEnd > f.t) ? `${f.t}s–${f.tEnd}s` : `${f.t}s`;
}
const SUB_STATE_INFO = {
  free: { cls: "sub-free", label: "🆓 未订阅态" },
  trial: { cls: "sub-trial", label: "💎 已订阅 · 试用态" },
  paid: { cls: "sub-paid", label: "👑 已付费态" },
};
function chaptersScrubberHtml(s) {
  const chs = s.chapters || [];
  if (!chs.length) return "";
  return chs.map((c) => {
    const w = Math.max(1, Number(c.duration || c.count || (c.frameIdxs || []).length || 1));
    return `<button type="button" class="ch-seg ${chColorClass(c.type)}" style="flex:${w} 1 0" data-cid="${esc(c.id)}" data-t="${c.tStart ?? 0}" data-tend="${c.tEnd ?? ""}" data-title="${esc(c.title)}" title="${esc(c.title)} · ${c.tStart ?? 0}s–${c.tEnd ?? 0}s (${c.count ?? (c.frameIdxs || []).length} 页)"></button>`;
  }).join("");
}
function renderChapterFlows(s, hasVideo, bid) {
  const chs = s.chapters || [];
  if (!chs.length) {
    return `<div class="flow">${s.frames.length ? s.frames.map((f, i) => shotTile(f, i, hasVideo)).join("") : `<span class="muted small">这个流程没有保存到页面</span>`}</div>`;
  }
  const byIdx = Object.fromEntries(s.frames.map((f, globalIdx) => [f.idx, { f, globalIdx }]));
  const typeOpts = (selType) => {
    const list = S.chapterTypes.length ? S.chapterTypes : [{ id: selType, name: chTypeName(selType) }];
    return list.map((ct) => `<option value="${esc(ct.id)}" ${ct.id === selType ? "selected" : ""}>${esc(ct.name)}</option>`).join("");
  };
  const navHtml = `<div class="chapter-nav">
    ${chs.map((c, ci) => `<button type="button" class="ch-nav-pill ${chColorClass(c.type)} ${ci === 0 ? "on" : ""}" data-cid="${esc(c.id)}" data-t="${c.tStart ?? 0}">
      <span class="ch-dot"></span><span>${esc(c.title)}</span><span class="cn-cnt">${(c.frameIdxs || []).length}</span>
    </button>`).join("")}
  </div>`;
  const cardsHtml = chs.map((c, ci) => {
    const chFrames = (c.frameIdxs || []).map((idx) => byIdx[idx]).filter(Boolean);
    if (!chFrames.length) return "";
    const t0 = c.tStart ?? chFrames[0].f.t ?? 0;
    const t1 = c.tEnd ?? chFrames[chFrames.length - 1].f.tEnd ?? chFrames[chFrames.length - 1].f.t ?? t0;
    const spanTxt = t1 > t0 ? `${t0}s–${t1}s` : `${t0}s`;
    const encBid = encodeURIComponent(bid), encSid = encodeURIComponent(s.id), encCid = encodeURIComponent(c.id);
    return `<div class="chapter-card ${chColorClass(c.type)} ${ci === 0 ? "on" : ""}" data-cid="${esc(c.id)}">
      <div class="chapter-head">
        <span class="ch-dot"></span>
        <span class="ch-idx">Ch.${ci + 1}</span>
        <input class="ch-title-inp" value="${esc(c.title)}" data-cid="${esc(c.id)}" title="修改章节标题">
        <select class="ch-type-sel" data-cid="${esc(c.id)}" title="修改章节类型">${typeOpts(c.type)}</select>
        <span class="muted small">${spanTxt} · ${chFrames.length} 页</span>
        <div class="spacer"></div>
        ${hasVideo ? `<button type="button" class="btn soft sm ch-play-btn" data-cid="${esc(c.id)}" data-t="${t0}" data-tend="${t1 > t0 ? t1 : ""}" data-title="${esc(c.title)}" title="循环播放本章片段">${ico("play", 11)} 播本章</button>` : ""}
        <a class="btn ghost sm" href="/api/apps/${encBid}/sessions/${encSid}/flowboard.png?chapter_id=${encCid}" target="_blank" title="生成并预览本章横向流程图 PNG">长图</a>
        <a class="btn ghost sm" href="/api/apps/${encBid}/sessions/${encSid}/export.zip?chapter_id=${encCid}" title="打包下载本章原图 ZIP">ZIP</a>
        <button type="button" class="btn ghost sm ch-collect-btn" data-cid="${esc(c.id)}" data-title="${esc(c.title)}" title="收藏本章到专题灵感板">${ico("bookmark", 11)} 收藏</button>
        ${ci > 0 ? `<button type="button" class="btn ghost sm ch-merge-btn" data-cid="${esc(c.id)}" title="合并到上一章">合并上章</button>` : ""}
      </div>
      ${(c.patterns?.length || c.summary) ? `<div class="ch-pats-row">
        ${(c.patterns || []).map((pid) => patternChip(pid, true)).join("")}
        ${c.summary ? `<span class="ch-summary" title="${esc(c.summary)}">${esc(c.summary)}</span>` : ""}
      </div>` : ""}
      <div class="flow">${chFrames.map(({ f, globalIdx }, fi) => shotTile(f, globalIdx, hasVideo, { canSplit: fi > 0 && chFrames.length > 1, canCollect: true })).join("")}</div>
    </div>`;
  }).join("");
  return `${navHtml}<div class="chapter-list">${cardsHtml}</div>`;
}
function sessionBlock(app, s) {
  const visible = s.frames.filter((f) => !f.hidden).length;
  const tagSet = new Set();
  s.frames.forEach((f) => (f.tags || []).forEach((t) => tagSet.add(t)));
  const devLabel = s.deviceName || (s.source === "video" ? "录屏拆解" : s.source === "web2app" ? "Chrome 移动视口" : "");
  const resLabel = s.resolution ? ` · ${s.resolution}` : "";
  const sLang = s.language ? langLabel(s.language) : "";
  const sub = SUB_STATE_INFO[s.subState] || null;
  const hasChapters = (s.chapters || []).length > 0;
  const viewMode = S.appViewMode[s.id] || "chapters";
  const isChapters = viewMode === "chapters" && hasChapters;
  const wm = s.webMeta || {};
  const hasWebMeta = !!(s.webUrl || (wm.urls && wm.urls.length) || (wm.paymentHints && wm.paymentHints.length) || (wm.appStoreLinks && wm.appStoreLinks.length));
  const encBid = encodeURIComponent(app.bundleId), encSid = encodeURIComponent(s.id);
  const safeWebUrl = safeHttpUrl(s.webUrl);
  const safeStoreLinks = (wm.appStoreLinks || []).slice(0, 3).map((lk) => safeHttpUrl(lk)).filter(Boolean);
  return `<div class="panel session" data-sid="${esc(s.id)}">
    <div class="session-head">
      <div class="session-head-top">
        <input class="sname" value="${esc(s.name)}">
        <button type="button" class="sub-pill ${sub ? sub.cls : ""}" title="点击切换订阅状态（未订阅态 → 试用态 → 已付费态）">${sub ? sub.label : "+ 标订阅态"}</button>
        ${s.mode === "auto-explore" ? `<span class="device-tag">🤖 AI 自动巡航</span>` : s.mode === "experience" ? `<span class="device-tag">体验官记录</span>` : ""}
        ${devLabel ? `<span class="device-tag">${ico(s.source === "web2app" ? "globe" : "smartphone", 12)} ${esc(devLabel)}${esc(resLabel)}</span>` : ""}
        ${sLang ? `<span class="lang-pill">${esc(sLang)}</span>` : ""}
        <span class="muted small">${s.createdAt.slice(5, 16).replace("T", " ")} · ${visible} 页${hasChapters ? ` · ${s.chapters.length} 章` : ""}</span>
        <div class="session-head-actions">
          ${visible > 0 ? `<button class="btn ghost sm ux-panel-btn" type="button" title="展开交互状态机、Quiz 决策树与微帧延迟">UX 状态机</button>` : ""}
          ${visible > 0 ? `<a class="btn ghost sm" href="/api/apps/${encBid}/sessions/${encSid}/flowboard.png" target="_blank" title="生成整条流程的横向长图 PNG">流程图</a>` : ""}
          ${visible > 0 ? `<a class="btn ghost sm" href="/api/apps/${encBid}/sessions/${encSid}/export.zip" title="打包下载本流程所有原图 PNG 与说明">ZIP</a>` : ""}
          ${s.frames.length >= 1 ? `<button class="btn ghost sm sess-view-toggle" type="button" title="在 Chapters 章节视图与时间线平铺视图间切换">${isChapters ? "⏱ 时间线" : "📖 章节"}</button>` : ""}
          ${s.frames.length >= 1 ? `<button class="btn ghost sm rebuild-ch-btn" type="button" title="按 OCR 与上下文重新自动划分章节与转化套路">${ico("refresh", 12)} 重算</button>` : ""}
          ${s.frames.length >= 3 ? `<button class="btn soft sm dedupe-sess" type="button" title="合并动画重复帧并生成同步视频">${ico("sparkles", 12)} 去重</button>` : ""}
          <button class="btn subtle sm del-sess" type="button" title="删除流程" style="color:var(--danger)">${ico("trash", 13)}</button>
        </div>
      </div>
      ${hasWebMeta ? `<div class="web-meta-bar">
        ${safeWebUrl ? `<a href="${esc(safeWebUrl)}" target="_blank" rel="noopener" style="color:inherit;text-decoration:underline">${ico("globe", 12)} ${esc(s.webUrl)}</a>` : (s.webUrl ? `<span>${ico("globe", 12)} ${esc(s.webUrl)}</span>` : "")}
        ${(wm.urls || []).length > 1 ? `<span class="badge">采集经过 ${wm.urls.length} 个 URL</span>` : ""}
        ${(wm.paymentHints || []).map((h) => `<span class="web-clue-pill">${esc(h)}</span>`).join("")}
        ${safeStoreLinks.map((lk) => `<a class="web-clue-pill" href="${esc(lk)}" target="_blank" rel="noopener">${ico("external", 11)} App Store 跳转</a>`).join("")}
      </div>` : ""}
      ${tagSet.size ? `<div class="session-head-filters chips sess-filter">
        <span class="chip sm on" data-t="">全部</span>
        ${[...tagSet].map((t) => `<span class="chip sm" data-t="${esc(t)}">${esc(S.tagName[t] || t)}</span>`).join("")}
      </div>` : ""}
    </div>
    <div class="ux-panel hidden"></div>
    <div class="session-body">
      ${s.videoUrl ? `<div class="video-col">
        <div class="video-box">
          <video controls preload="metadata" playsinline src="${esc(s.videoUrl)}"></video>
          <div class="video-clip-bar">
            <span class="clip-label">全片播放</span>
            <button type="button" class="speed-btn" title="切换倍速 (1x / 1.5x / 2x)">1x</button>
            <button type="button" class="clip-reset hidden">回全片</button>
          </div>
        </div>
        ${hasChapters ? `<div class="scrubber-box">
          <div class="scrubber-head"><span>章节进度条</span><span class="scrubber-cur">${s.chapters.length} 章</span></div>
          <div class="chapter-scrubber">${chaptersScrubberHtml(s)}</div>
        </div>` : ""}
      </div>` : ""}
      <div class="flows-wrap">
        ${isChapters
          ? renderChapterFlows(s, !!s.videoUrl, app.bundleId)
          : `<div class="flow">${s.frames.length ? s.frames.map((f, i) => shotTile(f, i, !!s.videoUrl, { canCollect: true })).join("") : `<span class="muted small">这个流程没有保存到页面</span>`}</div>`}
      </div>
    </div>
  </div>`;
}
function shotTile(f, i, hasVideo, opts = {}) {
  const span = stageSpanText(f);
  return `<div class="shot ${f.hidden ? "hidden-shot" : ""}" data-idx="${f.idx}" data-t="${f.t}" data-tend="${f.tEnd ?? ""}" data-tags="${esc((f.tags || []).join(","))}" data-pats="${esc((f.patterns || []).join(","))}">
    <div class="shot-frame">
      <img loading="lazy" src="${esc(f.thumbUrl)}">
      ${clickDotHtml(f)}
      ${opts.canCollect ? `<button type="button" class="shot-collect-btn" data-fidx="${f.idx}" title="收藏此画面到灵感板">${ico("bookmark", 11)}</button>` : ""}
      ${opts.canSplit ? `<button type="button" class="shot-split-btn" data-fidx="${f.idx}" title="从本帧切分为新章节">✂ 切新章</button>` : ""}
    </div>
    <div class="cap">
      ${hasVideo
        ? `<span class="step seek-btn" data-t="${f.t}" data-tend="${f.tEnd ?? ""}" data-idx="${i + 1}" title="点击循环播放第 #${i + 1} 阶段片段">${ico("play", 10)} 播本段 (${span})</span>`
        : `<span class="step">#${i + 1} · ${span}</span>`}
      ${triggerBadge(f.trigger)}
      ${(f.tags || []).map(tagChip).join("")}
    </div>
    ${f.note ? `<div class="note-dot">✎ ${esc(f.note)}</div>` : ""}
  </div>`;
}

/* ---------------- 截图库（App 实录 + ASO 宣传图库） ---------------- */
async function renderAsoScreens() {
  const countryParam = S.screens.aso.country ? `?country=${encodeURIComponent(S.screens.aso.country)}` : "";
  const { items: rawItems } = await api(`store-screenshots${countryParam}`);
  const items = rawItems || [];
  const cats = [...new Set(items.map((x) => x.category).filter(Boolean))].sort();
  const totalShots = items.reduce((s, x) => s + (x.screenshots || []).length, 0);

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>截图库 · ASO 宣传图</h1>
        <div class="page-sub" id="asoSub">汇总 ${items.length} 条商店版本 · 共 ${totalShots} 张 App Store 官方宣传图，支持跨地区与首图卖点横比</div>
      </div>
      <div class="segmented" id="scrModeSeg" title="切换画面库模式">
        <button type="button" data-sm="captures" class="${S.screens.mode === "captures" ? "on" : ""}">App 实录截图</button>
        <button type="button" data-sm="aso" class="${S.screens.mode === "aso" ? "on" : ""}">ASO 宣传图库</button>
      </div>
    </div>
    <div class="filter-bar">
      <div class="input-icon" style="max-width:400px">
        ${ico("search", 15)}
        <input type="search" id="asoQ" placeholder="搜索 App 名称 / 副标题 / 开发者" value="${esc(S.screens.aso.q)}">
      </div>
      ${cats.length > 1 ? `<select id="asoCat"><option value="">全部分类</option>${cats.map((c) => `<option value="${esc(c)}" ${c === S.screens.aso.cat ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>` : ""}
      <select id="asoCountry" title="商店地区快照">
        <option value="" ${S.screens.aso.country === "" ? "selected" : ""}>当前主地区版本</option>
        <option value="all" ${S.screens.aso.country === "all" ? "selected" : ""}>全部已缓存地区（跨区对比）</option>
        ${storeCountryOptions().map((co) => `<option value="${esc(co.code)}" ${S.screens.aso.country === co.code ? "selected" : ""}>仅 ${esc(co.label)}</option>`).join("")}
      </select>
      <button type="button" id="asoTop3Btn" class="toggle-btn ${S.screens.aso.top3 ? "on" : ""}" title="仅看每个 App 前 3 张首图">${ico("crown", 14)} 仅看前 3 张首图</button>
      <div class="spacer"></div>
      <button type="button" id="resetAsoBtn" class="btn subtle sm hidden">${ico("x", 13)} 重置</button>
    </div>
    <div id="asoBody" class="aso-list"></div>`;

  const drawAso = () => {
    const kw = S.screens.aso.q.trim().toLowerCase();
    const list = items.filter((it) => (!S.screens.aso.cat || it.category === S.screens.aso.cat)
      && (!kw || (it.appName || "").toLowerCase().includes(kw) || (it.subtitle || "").toLowerCase().includes(kw) || (it.developer || "").toLowerCase().includes(kw)));
    const dirty = !!(S.screens.aso.cat || S.screens.aso.country || S.screens.aso.top3 || kw);
    $("#resetAsoBtn")?.classList.toggle("hidden", !dirty);

    const flatLb = [];
    const html = list.length ? list.map((it) => {
      const shots = S.screens.aso.top3 ? (it.screenshots || []).slice(0, 3) : (it.screenshots || []);
      const cur = curSym(it.currency);
      const priceTxt = it.iapMax ? `${cur}${it.iapMin}~${cur}${it.iapMax}` : "";
      return `<article class="aso-row">
        <div class="aso-head">
          <img class="aso-ico" src="${esc(it.iconUrl || "")}" onerror="this.style.visibility='hidden'">
          <div class="aso-meta">
            <div class="aso-title">
              <a href="#/app/${encodeURIComponent(it.bundleId)}">${esc(it.appName)}</a>
              ${it.country ? `<span class="country-pill">${esc(it.country.toUpperCase())}</span>` : ""}
              ${it.category ? `<span class="muted small" style="font-weight:500">${esc(it.category)}</span>` : ""}
            </div>
            <div class="muted small" style="margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(it.subtitle || it.developer || it.bundleId)}</div>
          </div>
          <div class="tagline" style="align-items:center">
            ${it.rating ? `<span class="funnel-mini">★ ${it.rating} · ${fmtNum(it.ratingCount)}</span>` : ""}
            ${priceTxt ? `<span class="funnel-mini">${esc(priceTxt)}</span>` : ""}
            ${revMiniPillHtml(it)}
            ${pricingAnchorPillHtml(it)}
            <a class="btn ghost sm" href="#/app/${encodeURIComponent(it.bundleId)}">详情 →</a>
          </div>
        </div>
        <div class="aso-strip">
          ${shots.map((sh) => {
            const lbIdx = flatLb.length;
            flatLb.push({
              kind: "aso", url: sh.url, appName: it.appName, bundleId: it.bundleId,
              country: it.country, subtitle: it.subtitle || it.category || "", idx: sh.index,
            });
            return `<div class="aso-shot" data-lbi="${lbIdx}">
              <span class="aso-shot-idx">#${sh.index}</span>
              <img loading="lazy" src="${esc(sh.url)}">
            </div>`;
          }).join("")}
        </div>
      </article>`;
    }).join("") : `<div class="panel empty">没有符合条件的商店宣传图。<div class="empty-actions"><button type="button" class="btn ghost" id="emptyResetAso">重置筛选</button></div></div>`;

    const shownShots = flatLb.length;
    $("#asoSub").textContent = dirty
      ? `匹配 ${list.length} 条记录 · 共 ${shownShots} 张宣传图${S.screens.aso.top3 ? "（仅前 3 张首图）" : ""}`
      : `汇总 ${items.length} 条商店版本 · 共 ${totalShots} 张 App Store 官方宣传图，支持跨地区与首图卖点横比`;
    $("#asoBody").innerHTML = html;
    $("#emptyResetAso")?.addEventListener("click", () => $("#resetAsoBtn")?.click());
    $("#asoBody").onclick = (e) => {
      const card = e.target.closest(".aso-shot[data-lbi]");
      if (card) openLightbox(flatLb, +card.dataset.lbi);
    };
  };

  $$("#scrModeSeg button").forEach((b) => {
    b.onclick = () => {
      S.screens.mode = b.dataset.sm;
      renderScreens();
    };
  });
  $("#asoQ").oninput = debounce((e) => { S.screens.aso.q = e.target.value; drawAso(); }, 150);
  if ($("#asoCat")) $("#asoCat").onchange = (e) => { S.screens.aso.cat = e.target.value; drawAso(); };
  $("#asoCountry").onchange = (e) => { S.screens.aso.country = e.target.value; renderAsoScreens(); };
  $("#asoTop3Btn").onclick = (e) => {
    S.screens.aso.top3 = !S.screens.aso.top3;
    e.currentTarget.classList.toggle("on", S.screens.aso.top3);
    drawAso();
  };
  $("#resetAsoBtn").onclick = () => {
    const needRefetch = S.screens.aso.country !== "";
    S.screens.aso = { cat: "", country: "", q: "", top3: false };
    if (needRefetch) {
      renderAsoScreens();
      return;
    }
    $("#asoQ").value = "";
    if ($("#asoCat")) $("#asoCat").value = "";
    $("#asoTop3Btn").classList.remove("on");
    drawAso();
  };
  drawAso();
}

async function renderScreens() {
  if (S.screens.mode === "aso") {
    return renderAsoScreens();
  }
  const [{ screens: all }, { apps }] = await Promise.all([api("screens"), api("apps")]);
  S.appsCache = apps;
  const counts = {}; all.forEach((s) => s.tags.forEach((t) => (counts[t] = (counts[t] || 0) + 1)));
  const icon = Object.fromEntries(apps.map((a) => [a.bundleId, a.iconUrl]));
  const devModels = [...new Set(all.map((s) => s.deviceName).filter(Boolean))].sort();
  const scrLangs = [...new Set(all.map((s) => s.language).filter(Boolean))];
  const scrPatSet = new Set(all.flatMap((s) => s.patterns || []).filter(Boolean));
  const scrPatterns = S.patterns.filter((p) => scrPatSet.has(p.id));
  const orderedTags = [...S.tags].sort((a, b) => (a.id === "paywall" ? -1 : b.id === "paywall" ? 1 : 0));

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>截图库</h1>
        <div class="page-sub" id="scrSub">共 ${all.length} 张已拆解画面，支持按页面类型、机型/语言或画面内 OCR 文案毫秒检索</div>
      </div>
      <div class="segmented" id="scrModeSeg" title="切换画面库模式">
        <button type="button" data-sm="captures" class="${S.screens.mode === "captures" ? "on" : ""}">App 实录截图</button>
        <button type="button" data-sm="aso" class="${S.screens.mode === "aso" ? "on" : ""}">ASO 宣传图库</button>
      </div>
    </div>
    <div class="filter-bar">
      <div class="input-icon" style="max-width:440px">
        ${ico("search", 15)}
        <input type="search" id="scrQ" placeholder="搜画面内文字 / 笔记 / App 名称 / 机型" value="${esc(S.screens.q)}">
      </div>
      <select id="appf"><option value="">全部 App</option>${apps.map((a) => `<option value="${esc(a.bundleId)}" ${a.bundleId === S.screens.app ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</select>
      ${scrPatterns.length ? `<select id="scrPatf"><option value="">全部转化套路</option>${scrPatterns.map((p) => `<option value="${esc(p.id)}" ${p.id === S.screens.pattern ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>` : ""}
      ${devModels.length ? `<select id="devf"><option value="">全部采集机型</option>${devModels.map((dm) => `<option value="${esc(dm)}" ${dm === S.screens.dev ? "selected" : ""}>${esc(dm)}</option>`).join("")}</select>` : ""}
      ${scrLangs.length ? `<select id="scrLangf"><option value="">全部语言版本</option>${scrLangs.map((l) => `<option value="${esc(l)}" ${l === S.screens.lang ? "selected" : ""}>${esc(langLabel(l))}</option>`).join("")}</select>` : ""}
      <div class="spacer"></div>
      <button type="button" id="resetScrBtn" class="btn subtle sm hidden">${ico("x", 13)} 重置</button>
    </div>
    <div class="chips" style="margin-bottom:18px">
      <span class="chip ${!S.screens.tag ? "on" : ""}" data-t="">全部<span class="n">${all.length}</span></span>
      ${orderedTags.map((t) => `<span class="chip ${S.screens.tag === t.id ? "on" : ""}" data-t="${t.id}">${t.name}<span class="n">${counts[t.id] || 0}</span></span>`).join("")}
      <span class="chip ${S.screens.tag === "__none" ? "on" : ""}" data-t="__none">未标注</span>
    </div>
    <div id="mason" class="screens-grid"></div>`;

  const draw = () => {
    const kw = S.screens.q.trim().toLowerCase();
    const list = all.filter((s) => (!S.screens.app || s.bundleId === S.screens.app)
      && (!S.screens.pattern || (s.patterns || []).includes(S.screens.pattern))
      && (!S.screens.dev || s.deviceName === S.screens.dev)
      && (!S.screens.lang || s.language === S.screens.lang)
      && (!S.screens.tag || (S.screens.tag === "__none" ? !s.tags.length : s.tags.includes(S.screens.tag)))
      && (!kw || (s.ocrText || "").toLowerCase().includes(kw) || (s.note || "").toLowerCase().includes(kw) || (s.appName || "").toLowerCase().includes(kw) || (s.deviceName || "").toLowerCase().includes(kw) || (s.language || "").toLowerCase().includes(kw)));

    const dirty = !!(S.screens.app || S.screens.pattern || S.screens.dev || S.screens.lang || S.screens.tag || kw);
    $("#resetScrBtn")?.classList.toggle("hidden", !dirty);
    $("#scrSub").textContent = dirty
      ? `匹配 ${list.length} / ${all.length} 张画面${kw ? `（关键词：${S.screens.q.trim()}）` : ""}`
      : `共 ${all.length} 张已拆解画面，支持按页面类型、机型/语言或画面内 OCR 文案毫秒检索`;

    $("#mason").innerHTML = list.length ? list.map((s, i) => `<div class="shot" data-i="${i}">
        <div class="shot-frame"><img loading="lazy" src="${esc(s.thumbUrl)}"><button type="button" class="shot-collect-btn" data-i="${i}" title="收藏此画面到灵感板">${ico("bookmark", 11)}</button></div>
        <div class="app-line"><img src="${esc(icon[s.bundleId] || "")}" onerror="this.style.display='none'"><span>${esc(s.appName || s.bundleId)}</span>${s.language ? `<span class="lang-pill" style="margin-left:auto">${esc(langShort(s.language))}</span>` : ""}</div>
        ${(s.chapterTitle || s.patterns?.length) ? `<div class="tagline" style="padding:0 2px">${s.chapterTitle ? `<span class="ch-dot ${chColorClass(s.chapterType)}"></span><span class="small muted">${esc(s.chapterTitle)}</span>` : ""}${(s.patterns || []).slice(0, 2).map((p) => patternChip(p, false)).join("")}</div>` : ""}
        ${s.deviceName ? `<div class="muted small" style="padding:0 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s.deviceName)}${s.resolution ? ` · ${esc(s.resolution)}` : ""}</div>` : ""}
        <div class="cap">${s.tags.map(tagChip).join("")}<span class="step" style="margin-left:auto">${s.t}s</span></div>
      </div>`).join("") : `<div class="panel empty" style="grid-column:1/-1">
        ${all.length ? "没有符合当前筛选条件的页面。" : "实录截图库还是空的，去采集台录一段产品流程后就会汇总到这里；也可以先切换浏览全库「ASO 宣传图库」。"}
        <div class="empty-actions">
          ${dirty ? `<button type="button" class="btn ghost" id="emptyResetScr">重置筛选</button>` : ""}
          ${!all.length ? `<button type="button" class="btn soft" id="switchToAsoBtn">看 App Store 宣传图库 →</button>` : ""}
          <a class="btn" href="#/capture">${ico("smartphone", 14)} 去采集台</a>
        </div>
      </div>`;
    $("#emptyResetScr")?.addEventListener("click", () => $("#resetScrBtn")?.click());
    $("#switchToAsoBtn")?.addEventListener("click", () => { S.screens.mode = "aso"; renderScreens(); });
    $("#mason").onclick = (e) => {
      const cb = e.target.closest(".shot-collect-btn");
      if (cb) {
        e.stopPropagation();
        const scr = list[+cb.dataset.i];
        if (scr) {
          openCollectModal({
            kind: "frame", bundleId: scr.bundleId, sessionId: scr.sessionId, frameIdx: scr.idx,
            label: `${scr.appName || scr.bundleId} · #${scr.idx}`,
          });
        }
        return;
      }
      const sh = e.target.closest(".shot");
      if (sh) openLightbox(list, +sh.dataset.i, renderScreens);
    };
  };
  $$("#scrModeSeg button").forEach((b) => {
    b.onclick = () => {
      S.screens.mode = b.dataset.sm;
      renderScreens();
    };
  });
  $$(".chips .chip").forEach((c) => (c.onclick = () => { S.screens.tag = c.dataset.t; $$(".chips .chip").forEach((x) => x.classList.toggle("on", x === c)); draw(); }));
  $("#appf").onchange = (e) => { S.screens.app = e.target.value; draw(); };
  if ($("#scrPatf")) $("#scrPatf").onchange = (e) => { S.screens.pattern = e.target.value; draw(); };
  if ($("#devf")) $("#devf").onchange = (e) => { S.screens.dev = e.target.value; draw(); };
  if ($("#scrLangf")) $("#scrLangf").onchange = (e) => { S.screens.lang = e.target.value; draw(); };
  $("#scrQ").oninput = debounce((e) => { S.screens.q = e.target.value; draw(); }, 150);
  $("#resetScrBtn").onclick = () => {
    S.screens.tag = ""; S.screens.pattern = ""; S.screens.app = ""; S.screens.dev = ""; S.screens.lang = ""; S.screens.q = "";
    $("#scrQ").value = ""; $("#appf").value = "";
    if ($("#scrPatf")) $("#scrPatf").value = "";
    if ($("#devf")) $("#devf").value = "";
    if ($("#scrLangf")) $("#scrLangf").value = "";
    $$(".chips .chip").forEach((x) => x.classList.toggle("on", !x.dataset.t));
    draw();
  };
  draw();
}

/* ---------------- 竞品对比 ---------------- */
async function renderCompare() {
  const { apps } = await api("apps");
  S.appsCache = apps;
  if (!apps.length) {
    view.innerHTML = `<div class="panel empty">应用库里还没有 App，无法对比。<br><a class="btn" href="#/capture">去添加 App</a></div>`;
    return;
  }
  const valid = new Set(apps.map((a) => a.bundleId));
  S.compare.selected = S.compare.selected.filter((id) => valid.has(id));
  if (!S.compare.selected.length) {
    S.compare.selected = apps.slice(0, Math.min(3, apps.length)).map((a) => a.bundleId);
  }
  const details = await Promise.all(S.compare.selected.map((bid) => api("apps/" + encodeURIComponent(bid)).then((r) => r.app).catch(() => null)));
  const items = details.filter(Boolean);

  const pickByCycle = (app, cy) => {
    const hits = (app.iaps || []).filter((i) => i.cycle === cy);
    return hits.length ? hits.map((i) => `<div><b>${esc(i.price)}</b> <span class="muted">${esc(i.name)}</span></div>`).join("") : `<span class="muted">-</span>`;
  };
  const hasCycle = (cy) => items.some((a) => (a.iaps || []).some((i) => i.cycle === cy));
  const rpdOf = (a) => a.summary?.rpd ?? calcRpd(a.estRevenue, a.estDownloads);
  const maxRpd = Math.max(0, ...items.map((a) => rpdOf(a) || 0));

  view.innerHTML = `
    <div class="page-head">
      <div><h1>竞品对比</h1><div class="page-sub">${S.compare.mode === "diff"
        ? "纵向对比同一款 App 的多条流程（版本迭代、未订阅/试用态、Web2App vs 原生或不同地区差异）"
        : `勾选 2–4 款应用，并排对比内购定价、漏斗节奏、RPD 变现效率与 ${S.patterns.length || 22} 项转化/增长/留存矩阵`}</div></div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <div class="segmented" id="cmpModeSeg">
          <button type="button" data-cm="cross" class="${S.compare.mode !== "diff" ? "on" : ""}">跨竞品横向对比</button>
          <button type="button" data-cm="diff" class="${S.compare.mode === "diff" ? "on" : ""}">同 App 纵向对比 (Flow Diff)</button>
        </div>
        ${S.compare.mode !== "diff" && items.length ? `<button type="button" class="btn soft sm" id="cmpCopyMdBtn">${ico("copy", 13)} 复制对比结论 Markdown</button>` : ""}
        ${S.compare.mode !== "diff" ? `<span class="pill">已选 ${items.length} / 4 款</span>` : ""}
      </div>
    </div>
    ${S.compare.mode === "diff" ? `<div id="cmpDiffWrap"><div class="panel empty muted">正在加载纵向对比视图…</div></div>` : `
    <div class="compare-picker">
      ${apps.map((a) => `<span class="compare-chip ${S.compare.selected.includes(a.bundleId) ? "on" : ""}" data-bid="${esc(a.bundleId)}" title="${esc(a.name)}">
        <img src="${esc(a.iconUrl || "")}" onerror="this.style.visibility='hidden'"><span>${esc(a.name)}</span></span>`).join("")}
    </div>
    ${items.length ? `
    <div class="panel compare-table-wrap" style="margin-bottom:18px;padding:0">
      <table class="compare-table">
        <thead>
          <tr><th>App</th>${items.map((a) => `<td><a href="#/app/${encodeURIComponent(a.bundleId)}" style="display:flex;align-items:center;gap:10px;font-weight:700">
            <img class="app-icon" style="width:36px;height:36px;border-radius:10px" src="${esc(a.summary?.iconUrl || "")}"><span>${esc(a.name)}</span></a>
            <div class="muted small" style="margin-top:4px">${esc(a.subtitle || a.category || "")}</div></td>`).join("")}</tr>
        </thead>
        <tbody>
          <tr><th>评分 / 热度</th>${items.map((a) => `<td>★ <b>${a.rating || "-"}</b> · ${fmtNum(a.ratingCount)}</td>`).join("")}</tr>
        <tr><th>月营收 / 下载 / RPD</th>${items.map((a) => {
          const rev = a.estRevenue, dl = a.estDownloads, rpd = rpdOf(a);
          if (rev == null && dl == null) return `<td class="muted">-</td>`;
          const isBest = maxRpd > 0 && rpd === maxRpd;
          return `<td><b>${fmtMoneyCompact(rev)}</b> <span class="muted small">/ ${fmtCountCompact(dl)} 下载</span><br>${rpd != null ? `<span class="rev-mini-pill">${isBest ? "🏆 " : ""}RPD $${rpd.toFixed(2)}</span>` : `<span class="muted small">未算 RPD</span>`}</td>`;
        }).join("")}</tr>
        <tr><th>首发 / 更新</th>${items.map((a) => `<td>首发 ${esc(a.releaseDate || "-")}<br><span class="muted small">更新 ${esc(a.updatedDate || "-")} (v${esc(a.version || "-")})</span></td>`).join("")}</tr>
        <tr><th>版本迭代节奏</th>${items.map((a) => {
          const rc = a.releaseCadence || {};
          if (!rc.cadenceLabel && !(a.versionHistory || []).length) return `<td class="muted">-</td>`;
          return `<td><b>${esc(rc.cadenceLabel || "暂无节奏统计")}</b>${rc.updatesLast90d != null ? `<br><span class="muted small">近 90 天 ${rc.updatesLast90d} 版 · 近一年 ${rc.updatesLast365d ?? "-"} 版</span>` : ""}</td>`;
        }).join("")}</tr>
        <tr><th>设备与语言支持</th>${items.map((a) => {
          const devs = a.deviceFamilies || [];
          const langs = a.languages || [];
          if (!devs.length && !langs.length) return `<td class="muted">-</td>`;
          return `<td>${devs.length ? `<div><b>${esc(devs.join(" / "))}</b>${a.familySharing ? ` <span class="muted small">· 家人共享</span>` : ""}</div>` : ""}${langs.length ? `<div class="muted small">${langs.length} 种语言 (${esc(langs.slice(0, 4).join(", "))}${langs.length > 4 ? "…" : ""})</div>` : ""}</td>`;
        }).join("")}</tr>
        <tr><th>内购价格区间</th>${items.map((a) => {
          const sym = curSym(a.currency);
          return `<td>${a.iapMax ? `<b>${sym}${a.iapMin} ~ ${sym}${a.iapMax}</b> <span class="muted small">(${(a.iaps || []).length} 项)</span>` : "无"}</td>`;
        }).join("")}</tr>
        <tr><th>周付档位</th>${items.map((a) => `<td class="small">${pickByCycle(a, "weekly")}</td>`).join("")}</tr>
        <tr><th>月付档位</th>${items.map((a) => `<td class="small">${pickByCycle(a, "monthly")}</td>`).join("")}</tr>
        ${hasCycle("quarterly") ? `<tr><th>季付档位</th>${items.map((a) => `<td class="small">${pickByCycle(a, "quarterly")}</td>`).join("")}</tr>` : ""}
        ${hasCycle("semiannual") ? `<tr><th>半年付档位</th>${items.map((a) => `<td class="small">${pickByCycle(a, "semiannual")}</td>`).join("")}</tr>` : ""}
        <tr><th>年付档位</th>${items.map((a) => `<td class="small">${pickByCycle(a, "annual")}</td>`).join("")}</tr>
        ${hasCycle("lifetime") ? `<tr><th>终身买断</th>${items.map((a) => `<td class="small">${pickByCycle(a, "lifetime")}</td>`).join("")}</tr>` : ""}
        ${hasCycle("consumable") ? `<tr><th>消耗点数包</th>${items.map((a) => `<td class="small">${pickByCycle(a, "consumable")}</td>`).join("")}</tr>` : ""}
        <tr><th>Pricing 策略</th>${items.map((a) => {
          const tags = a.pricing?.strategyTags || a.summary?.pricingSummary?.strategyTags || [];
          return `<td>${tags.length ? `<div class="pricing-tags" style="margin-bottom:0">${tags.map((t) => `<span class="pricing-tag">${esc(t)}</span>`).join("")}</div>` : `<span class="muted">-</span>`}</td>`;
        }).join("")}</tr>
        <tr><th>已采集流程</th>${items.map((a) => `<td><b>${a.summary?.screenCount || 0}</b> 页（${a.sessions.length} 流程）</td>`).join("")}</tr>
        <tr><th>引导与首墙</th>${items.map((a) => {
          const f = a.summary?.funnel;
          if (!f || !f.totalFrames) return `<td class="muted">-</td>`;
          const pw = f.firstPaywallStep ? `首墙 #${f.firstPaywallStep} (${f.firstPaywallTime ?? 0}s)` : "未出现付费墙";
          return `<td>引导 <b>${f.onboardingSteps}</b> 步${f.quizSteps ? ` · 问卷 <b>${f.quizSteps}</b> 题` : ""}<br><span class="muted small">${pw} · ${esc(f.paywallModelLabel || "-")}</span></td>`;
        }).join("")}</tr>
        <tr><th>转化心理套路</th>${items.map((a) => {
          const pats = a.summary?.patterns || [];
          return `<td>${pats.length ? `<div class="tagline">${pats.map((p) => patternChip(p, false)).join("")}</div>` : `<span class="muted">-</span>`}</td>`;
        }).join("")}</tr>
        </tbody>
      </table>
    </div>
    ${compareFunnelHtml(items)}
    <div class="panel" id="cmpMatrixPanel" style="margin-bottom:18px"></div>
    <div class="panel" style="margin-bottom:18px">
      <h2>${ico("crown", 16)} 付费墙 & 优惠页并排对比</h2>
      <div class="compare-grid">
        ${items.map((a) => {
          const pws = [];
          a.sessions.forEach((s) => s.frames.forEach((f) => {
            if (!f.hidden && ((f.tags || []).includes("paywall") || (f.tags || []).includes("offer"))) {
              pws.push({ ...f, bundleId: a.bundleId, sessionId: s.id, appName: a.name, sessionName: s.name });
            }
          }));
          return `<div style="min-width:0">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px">
              <span style="font-weight:600">${esc(a.name)} <span class="muted small">(${pws.length} 张)</span></span>
              ${!pws.length ? `<a class="btn subtle sm" href="#/capture/${encodeURIComponent(a.bundleId)}">去采集 →</a>` : ""}
            </div>
            <div class="compare-paywall" data-bid="${esc(a.bundleId)}">${pws.length ? pws.map((f, idx) => `<img src="${esc(f.thumbUrl)}" data-i="${idx}">`).join("") : `<span class="muted small">暂未标注付费墙页面</span>`}</div>
          </div>`;
        }).join("")}
      </div>
    </div>
    <div class="panel" style="margin-bottom:18px">
      <h2>${ico("layers", 16)} 主流程步骤对比</h2>
      ${items.map((a) => {
        const latest = a.sessions[a.sessions.length - 1];
        return `<div style="margin-bottom:16px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
            <div style="font-weight:600"><a href="#/app/${encodeURIComponent(a.bundleId)}">${esc(a.name)}</a>
              <span class="muted small">${latest ? `· ${esc(latest.name)} (${latest.frames.length} 步)` : "· 暂无流程"}</span></div>
            ${!latest ? `<a class="btn subtle sm" href="#/capture/${encodeURIComponent(a.bundleId)}">去采集 →</a>` : ""}
          </div>
          ${latest ? `<div class="flow compare-flow" data-flow-bid="${esc(a.bundleId)}">${latest.frames.map((f, i) => shotTile(f, i, false)).join("")}</div>` : ""}
        </div>`;
      }).join("")}
    </div>
    <div class="panel">
      <details class="desc" ${items.every((a) => !a.sessions.length) ? "open" : ""}>
        <summary><span>${ico("sparkles", 15)} App Store 商店宣传图并排对比</span></summary>
        <div class="compare-grid" style="margin-top:14px">
          ${items.map((a) => `<div style="min-width:0">
            <div style="font-weight:600;margin-bottom:6px">${esc(a.name)} <span class="muted small">(${(a.storeScreenshots || []).length} 张)</span></div>
            <div class="compare-paywall" data-aso-bid="${esc(a.bundleId)}">${(a.storeScreenshots || []).length ? a.storeScreenshots.map((u, idx) => `<img loading="lazy" src="${esc(u)}" data-i="${idx}">`).join("") : `<span class="muted small">暂无宣传图</span>`}</div>
          </div>`).join("")}
        </div>
      </details>
    </div>` : ""}`}
  `;

  $$("#cmpModeSeg button").forEach((b) => {
    b.onclick = () => {
      S.compare.mode = b.dataset.cm;
      renderCompare();
    };
  });
  if (S.compare.mode === "diff") {
    await renderCompareFlowDiff(apps);
    return;
  }

  if (items.length) {
    renderCompareMatrix(items);
    $("#cmpCopyMdBtn")?.addEventListener("click", async () => {
      try {
        await navigator.clipboard?.writeText(buildCompareMarkdown(items, rpdOf));
        toast("已复制竞品对比与套路矩阵 Markdown");
      } catch { toast("复制失败", true); }
    });
  }

  $$(".compare-picker .compare-chip").forEach((c) => {
    c.onclick = () => {
      const bid = c.dataset.bid;
      const idx = S.compare.selected.indexOf(bid);
      if (idx >= 0) S.compare.selected.splice(idx, 1);
      else {
        if (S.compare.selected.length >= 4) S.compare.selected.shift();
        S.compare.selected.push(bid);
      }
      renderCompare();
    };
  });
  view.querySelectorAll(".compare-paywall[data-bid]").forEach((el) => {
    const a = items.find((x) => x.bundleId === el.dataset.bid);
    if (!a) return;
    const pws = [];
    a.sessions.forEach((s) => s.frames.forEach((f) => {
      if (!f.hidden && ((f.tags || []).includes("paywall") || (f.tags || []).includes("offer"))) {
        pws.push({ ...f, bundleId: a.bundleId, sessionId: s.id, appName: a.name, sessionName: s.name });
      }
    }));
    el.onclick = (e) => { const im = e.target.closest("img"); if (im) openLightbox(pws, +im.dataset.i, renderCompare); };
  });
  view.querySelectorAll(".compare-paywall[data-aso-bid]").forEach((el) => {
    const a = items.find((x) => x.bundleId === el.dataset.asoBid);
    if (!a) return;
    const shots = (a.storeScreenshots || []).map((u, idx) => ({
      kind: "aso", url: u, appName: a.name || a.bundleId, bundleId: a.bundleId,
      country: a.storeCountry || "us", subtitle: a.subtitle || a.category || "", idx: idx + 1,
    }));
    el.onclick = (e) => { const im = e.target.closest("img[data-i]"); if (im) openLightbox(shots, +im.dataset.i); };
  });
  view.querySelectorAll(".compare-flow[data-flow-bid]").forEach((el) => {
    const a = items.find((x) => x.bundleId === el.dataset.flowBid);
    const latest = a?.sessions?.[a.sessions.length - 1];
    if (!a || !latest) return;
    const frames = (latest.frames || []).map((f) => ({
      ...f, bundleId: a.bundleId, sessionId: latest.id, appName: a.name,
      videoUrl: f.videoUrl || latest.videoUrl || "", sessionName: latest.name,
    }));
    el.onclick = (e) => {
      if (e.target.closest("button, input, select")) return;
      const sh = e.target.closest(".shot");
      if (!sh) return;
      const fi = frames.findIndex((f) => f.idx === +sh.dataset.idx);
      openLightbox(frames, fi >= 0 ? fi : 0, renderCompare);
    };
  });
}

async function renderCompareFlowDiff(apps) {
  const wrap = $("#cmpDiffWrap");
  if (!wrap) return;
  if (!S.compare.diffBid || !apps.some((a) => a.bundleId === S.compare.diffBid)) {
    const pick = apps.find((a) => (a.sessionCount || 0) >= 2) || apps.find((a) => a.screenCount > 0) || apps[0];
    S.compare.diffBid = pick?.bundleId || "";
  }
  const bid = S.compare.diffBid;
  if (!bid) {
    wrap.innerHTML = `<div class="panel empty">暂无应用可对比</div>`;
    return;
  }

  let app;
  try {
    app = (await api("apps/" + encodeURIComponent(bid))).app;
  } catch (e) {
    wrap.innerHTML = `<div class="panel empty">加载应用详情失败：${esc(e.message)}</div>`;
    return;
  }
  const sessions = app.sessions || [];
  const appSelHtml = `<select id="diffAppSel">${apps.map((a) => `<option value="${esc(a.bundleId)}" ${a.bundleId === bid ? "selected" : ""}>${esc(a.name)} (${a.screenCount || 0} 页)</option>`).join("")}</select>`;

  if (sessions.length < 2) {
    wrap.innerHTML = `
      <div class="diff-toolbar">
        <span class="small muted">目标应用</span>
        ${appSelHtml}
        <span class="badge warn">当前仅有 ${sessions.length} 条流程</span>
      </div>
      <div class="panel empty">
        <b>「${esc(app.name)}」当前不足 2 条采集流程，无法进行纵向 Flow Diff。</b><br>
        <span class="small muted">建议同一款 App 采集「未订阅态 vs 已订阅试用态」、「Web2App 落地页 vs 原生首启」或不同版本流程后再做版本对比。</span>
        <div class="empty-actions">
          <a class="btn" href="#/capture/${encodeURIComponent(bid)}">${ico("plus", 14)} 去采集第 2 条流程</a>
          <a class="btn ghost" href="#/app/${encodeURIComponent(bid)}">打开应用详情</a>
        </div>
      </div>`;
    $("#diffAppSel").onchange = (e) => {
      S.compare.diffBid = e.target.value;
      S.compare.diffA = "";
      S.compare.diffB = "";
      renderCompareFlowDiff(apps);
    };
    return;
  }

  if (!sessions.some((s) => s.id === S.compare.diffA)) S.compare.diffA = sessions[Math.max(0, sessions.length - 2)].id;
  if (!sessions.some((s) => s.id === S.compare.diffB)) S.compare.diffB = sessions[sessions.length - 1].id;
  if (S.compare.diffA === S.compare.diffB && sessions.length >= 2) {
    S.compare.diffB = sessions.find((s) => s.id !== S.compare.diffA)?.id || sessions[sessions.length - 1].id;
  }
  const sidA = S.compare.diffA, sidB = S.compare.diffB;
  const sessOpt = (selId) => sessions.map((s) => {
    const label = `${s.name || s.id} · ${(s.createdAt || "").slice(5, 16).replace("T", " ")} (${(s.frames || []).filter((f) => !f.hidden).length}页)`;
    return `<option value="${esc(s.id)}" ${s.id === selId ? "selected" : ""}>${esc(label)}</option>`;
  }).join("");

  wrap.innerHTML = `
    <div class="diff-toolbar">
      <span class="small muted">目标 App</span>
      ${appSelHtml}
      <span class="small muted">基准流程 A</span>
      <select id="diffSessA">${sessOpt(sidA)}</select>
      <button type="button" class="btn ghost sm" id="diffSwapBtn" title="对调 A 与 B">⇄ 交换</button>
      <span class="small muted">对比流程 B</span>
      <select id="diffSessB">${sessOpt(sidB)}</select>
    </div>
    <div id="diffResultArea"><div class="panel empty muted">正在计算两版流程的指标与套路差异…</div></div>`;

  const rebindDiff = () => renderCompareFlowDiff(apps);
  $("#diffAppSel").onchange = (e) => { S.compare.diffBid = e.target.value; S.compare.diffA = ""; S.compare.diffB = ""; rebindDiff(); };
  $("#diffSessA").onchange = (e) => { S.compare.diffA = e.target.value; rebindDiff(); };
  $("#diffSessB").onchange = (e) => { S.compare.diffB = e.target.value; rebindDiff(); };
  $("#diffSwapBtn").onclick = () => { const tmp = S.compare.diffA; S.compare.diffA = S.compare.diffB; S.compare.diffB = tmp; rebindDiff(); };

  try {
    const res = await api(`apps/${encodeURIComponent(bid)}/sessions/diff?a=${encodeURIComponent(sidA)}&b=${encodeURIComponent(sidB)}`);
    const df = res.diff || {};
    const sa = df.sessionA || {}, sb = df.sessionB || {};
    const fnA = sa.funnel || {}, fnB = sb.funnel || {};
    const deltas = df.deltas || {};
    const metrics = [
      { k: "totalFrames", label: "总步数 (页)", unit: "" },
      { k: "chapterCount", label: "流程章节数", unit: " 章" },
      { k: "onboardingSteps", label: "引导步数", unit: "" },
      { k: "quizSteps", label: "问卷题数", unit: "" },
      { k: "paywallCount", label: "付费墙露出数", unit: "" },
      { k: "firstPaywallStep", label: "首墙出现步数", unit: "" },
    ];
    const deltaHtml = (d) => {
      if (d == null) return `<span class="diff-delta zero">-</span>`;
      const cls = d > 0 ? "pos" : d < 0 ? "neg" : "zero";
      return `<span class="diff-delta ${cls}">${d > 0 ? "+" + d : d}</span>`;
    };
    const renderColItems = (pats, cts, emptyText) => {
      if (!(pats || []).length && !(cts || []).length) return `<span class="muted small">${emptyText}</span>`;
      return `<div class="tagline">
        ${(pats || []).map((p) => patternChip(p, false)).join("")}
        ${(cts || []).map((c) => `<span class="ch-nav-pill ${chColorClass(c)}" style="cursor:default;padding:2px 8px;font-size:11px"><span class="ch-dot"></span><span>${esc(chTypeName(c))}</span></span>`).join("")}
      </div>`;
    };
    const renderMiniSession = (sv, tagLabel) => {
      const chs = sv?.chapters || [];
      const visFrames = (sv?.frames || []).filter((f) => !f.hidden).map((f) => ({
        ...f, bundleId: bid, sessionId: sv.id, appName: app.name || bid, sessionName: sv.name || "", videoUrl: sv.videoUrl || "",
      }));
      return `<div class="panel" style="min-width:0">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
          <b>${esc(tagLabel)}：${esc(sv?.name || sv?.id || "-")}</b>
          <span class="muted small">${visFrames.length} 页 · ${chs.length} 章${sv?.source === "web2app" ? " · 🌐 Web2App" : ""}</span>
        </div>
        ${chs.length ? `<div style="display:flex;gap:3px;height:8px;border-radius:99px;overflow:hidden;margin-bottom:10px">${chs.map((c) => `<span class="ch-seg ${chColorClass(c.type)}" style="flex:${Math.max(1, c.count || 1)} 1 0" title="${esc(c.title)} (${c.count || 0} 页)"></span>`).join("")}</div>` : ""}
        <div class="flow" data-diff-sv="${esc(sv?.id || "")}">
          ${visFrames.length ? visFrames.map((f, i) => shotTile(f, i, false)).join("") : `<span class="muted small">无可见截图</span>`}
        </div>
      </div>`;
    };

    const area = $("#diffResultArea");
    if (!area) return;
    area.innerHTML = `
      <div class="diff-kpi-grid">
        ${metrics.map((m) => {
          const va = fnA[m.k], vb = fnB[m.k];
          return `<div class="diff-kpi">
            <div class="dk-l">${m.label}</div>
            <div class="dk-v">
              <span>${va ?? "-"} → ${vb ?? "-"}${m.unit}</span>
              ${deltaHtml(deltas[m.k])}
            </div>
          </div>`;
        }).join("")}
      </div>
      <div class="diff-pat-cols">
        <div class="diff-pat-col">
          <h3>➕ B 流程新增套路与章节</h3>
          ${renderColItems(df.patternsDiff?.added, df.chapterTypesDiff?.added, "无新增套路或章节")}
        </div>
        <div class="diff-pat-col">
          <h3>➖ B 流程移除套路与章节</h3>
          ${renderColItems(df.patternsDiff?.removed, df.chapterTypesDiff?.removed, "无移除套路或章节")}
        </div>
        <div class="diff-pat-col">
          <h3>⚖ 共同保留套路与章节</h3>
          ${renderColItems(df.patternsDiff?.common, df.chapterTypesDiff?.common, "暂无重合项")}
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
        ${renderMiniSession(res.sessionAView, "基准流程 A")}
        ${renderMiniSession(res.sessionBView, "对比流程 B")}
      </div>`;

    [res.sessionAView, res.sessionBView].forEach((sv) => {
      if (!sv) return;
      const box = area.querySelector(`.flow[data-diff-sv="${CSS.escape(sv.id)}"]`);
      if (!box) return;
      const list = (sv.frames || []).filter((f) => !f.hidden).map((f) => ({
        ...f, bundleId: bid, sessionId: sv.id, appName: app.name || bid, sessionName: sv.name || "", videoUrl: sv.videoUrl || "",
      }));
      box.onclick = (e) => {
        const sh = e.target.closest(".shot[data-idx]");
        if (!sh) return;
        const idx = list.findIndex((x) => x.idx === +sh.dataset.idx);
        openLightbox(list, idx >= 0 ? idx : 0, rebindDiff);
      };
    });
  } catch (err) {
    const area = $("#diffResultArea");
    if (area) area.innerHTML = `<div class="panel empty">对比计算失败：${esc(err.message)}</div>`;
  }
}

function primarySessionForCompare(app) {
  const sess = (app.sessions || []).filter((s) => (s.frames || []).some((f) => !f.hidden));
  if (!sess.length) return null;
  const score = (s) => [
    (!s.subState || s.subState === "free") ? 1 : 0,
    (s.funnel?.paywallCount || 0) > 0 ? 1 : 0,
    s.funnel?.totalFrames || s.frames.length || 0,
  ];
  return [...sess].sort((a, b) => {
    const sa = score(a), sb = score(b);
    for (let i = 0; i < 3; i++) {
      if (sb[i] !== sa[i]) return sb[i] - sa[i];
    }
    return 0;
  })[0];
}

function compareFunnelHtml(items) {
  const rows = items.map((a) => {
    const s = primarySessionForCompare(a);
    const chs = s?.chapters || [];
    const fn = s?.funnel || a.summary?.funnel || {};
    const weight = chs.reduce((acc, c) => acc + Math.max(1, Number(c.duration || c.count || 1)), 0);
    return { a, s, chs, fn, weight };
  });
  const maxW = Math.max(1, ...rows.map((r) => r.weight || 0));
  return `<div class="panel" style="margin-bottom:18px">
    <div class="matrix-head">
      <h2>${ico("clock", 16)} 冷启动漏斗节奏对比</h2>
      <span class="muted small">色块按各流程相对节奏与章节比例展示 · 悬停色块可看章节摘要</span>
    </div>
    <div class="cmp-funnel-list">
      ${rows.map(({ a, s, chs, fn, weight }) => {
        const pct = s && weight ? Math.max(16, Math.round((weight * 100) / maxW)) : 0;
        const meta = s && fn.totalFrames
          ? `引导 ${fn.onboardingSteps || 0} 步${fn.quizSteps ? ` · 问卷 ${fn.quizSteps} 题` : ""} · ${fn.firstPaywallStep ? `首墙 #${fn.firstPaywallStep} (${fn.paywallModel === "hard" ? "Hard" : "Soft"})` : (fn.paywallModelLabel || "-")}`
          : "尚未采集真机流程";
        return `<div class="cmp-funnel-row">
          <div class="cmp-funnel-info">
            <img src="${esc(a.summary?.iconUrl || "")}" onerror="this.style.visibility='hidden'">
            <div style="min-width:0">
              <a href="#/app/${encodeURIComponent(a.bundleId)}" style="font-weight:600;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(a.name)}</a>
              <div class="muted small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(meta)}</div>
            </div>
          </div>
          <div class="cmp-funnel-track">
            ${chs.length ? `<div class="cmp-funnel-fill" style="width:${pct}%">
              ${chs.map((c) => {
                const w = Math.max(1, Number(c.duration || c.count || 1));
                return `<span class="ch-seg ${chColorClass(c.type)}" style="flex:${w} 1 0;cursor:default" title="${esc(c.title)} · ${c.tStart ?? 0}s–${c.tEnd ?? 0}s (${c.count ?? 0} 页)"></span>`;
              }).join("")}
            </div>` : `<span class="muted small" style="padding:0 10px">暂无章节数据</span>`}
          </div>
          <div class="cmp-funnel-steps">${s ? `${s.frames.filter((f) => !f.hidden).length} 步` : "-"}</div>
        </div>`;
      }).join("")}
    </div>
  </div>`;
}

function renderCompareMatrix(items) {
  const box = $("#cmpMatrixPanel");
  if (!box) return;
  const pats = S.patterns || [];
  const patSets = items.map((a) => new Set(a.summary?.patterns || []));
  const rows = pats.map((p) => {
    const hits = patSets.map((st) => st.has(p.id));
    const cnt = hits.filter(Boolean).length;
    return { p, hits, cnt, isDiff: cnt > 0 && cnt < items.length };
  });
  const hitTotal = rows.filter((r) => r.cnt > 0).length;
  const diffTotal = rows.filter((r) => r.isDiff).length;
  const fMode = S.compare.matrixFilter || "all";
  const shown = rows.filter((r) => fMode === "hit" ? r.cnt > 0 : fMode === "diff" ? r.isDiff : true);
  const groups = [
    { id: "monetize", title: "变现与付费墙机制" },
    { id: "onboarding", title: "引导、问卷与心理杠杆" },
    { id: "growth", title: "裂变增长与传播闭环" },
    { id: "retention", title: "留存促活与防流失挽回" },
    { id: "post", title: "订阅后欢迎与承接" },
  ];

  box.innerHTML = `
    <div class="matrix-head">
      <div>
        <h2>${ico("sparkles", 16)} 转化心理学套路打勾矩阵（${pats.length} 项）</h2>
        <div class="muted small" style="margin-top:2px">汇总已命中 <b>${hitTotal}</b> 项 · 竞品差异项 <b>${diffTotal}</b> 项</div>
      </div>
      <div class="segmented" id="matrixFilterSeg">
        <button type="button" data-mf="all" class="${fMode === "all" ? "on" : ""}">全部 (${rows.length})</button>
        <button type="button" data-mf="hit" class="${fMode === "hit" ? "on" : ""}">已命中 (${hitTotal})</button>
        <button type="button" data-mf="diff" class="${fMode === "diff" ? "on" : ""}">仅看差异项 (${diffTotal})</button>
      </div>
    </div>
    ${!shown.length ? `<div class="empty" style="padding:24px 12px">当前筛选模式下暂无符合条件的转化套路</div>` : `
    <div class="compare-table-wrap">
      <table class="matrix-table">
        <thead>
          <tr>
            <th>转化策略与心理学套路</th>
            <th style="width:76px">命中率</th>
            ${items.map((a) => `<th>${esc(a.name)}</th>`).join("")}
          </tr>
        </thead>
        <tbody>
          ${groups.map((g) => {
            const gRows = shown.filter((r) => r.p.group === g.id);
            if (!gRows.length) return "";
            return `<tr class="mx-group-row"><td colspan="${items.length + 2}">${esc(g.title)}</td></tr>`
              + gRows.map((r) => `<tr>
                <td><div class="mx-pat-name">${esc(r.p.name)}</div><div class="mx-pat-desc">${esc(r.p.desc)}</div></td>
                <td class="mx-rate-cell"><span class="mx-rate">${r.cnt}/${items.length}</span></td>
                ${r.hits.map((h) => `<td class="mx-cell">${h
                  ? `<span class="mx-hit" title="已命中「${esc(r.p.name)}」">${ico("check", 13)}</span>`
                  : `<span class="mx-miss" title="未命中">—</span>`}</td>`).join("")}
              </tr>`).join("");
          }).join("")}
        </tbody>
      </table>
    </div>`}`;

  $$("#matrixFilterSeg button").forEach((b) => {
    b.onclick = () => {
      S.compare.matrixFilter = b.dataset.mf;
      renderCompareMatrix(items);
    };
  });
}

function buildCompareMarkdown(items, rpdOf) {
  const escMd = (v) => String(v ?? "-").replace(/\|/g, "/").replace(/\n+/g, " ");
  const head = ["维度", ...items.map((a) => escMd(a.name))];
  const sep = head.map(() => "---");
  const rows = [
    ["评分 / 热度", ...items.map((a) => `★ ${a.rating || "-"} (${fmtNum(a.ratingCount)})`)],
    ["内购区间", ...items.map((a) => a.iapMax ? `${curSym(a.currency)}${a.iapMin}~${curSym(a.currency)}${a.iapMax}` : "免费")],
    ["月营收 / 下载 / RPD", ...items.map((a) => {
      const rpd = rpdOf(a);
      if (a.estRevenue == null && a.estDownloads == null) return "-";
      return `${fmtMoneyCompact(a.estRevenue)} / ${fmtCountCompact(a.estDownloads)}${rpd != null ? ` (RPD $${rpd.toFixed(2)})` : ""}`;
    })],
    ["Pricing 策略", ...items.map((a) => {
      const tags = a.pricing?.strategyTags || a.summary?.pricingSummary?.strategyTags || [];
      return tags.length ? tags.join(" · ") : "-";
    })],
    ["引导 / 问卷 / 首墙", ...items.map((a) => {
      const f = a.summary?.funnel;
      if (!f || !f.totalFrames) return "-";
      return `引导 ${f.onboardingSteps} 步 · 问卷 ${f.quizSteps} 题 · ${f.firstPaywallStep ? `首墙 #${f.firstPaywallStep}` : "无墙"} (${escMd(f.paywallModelLabel || "-")})`;
    })],
  ];
  const overview = [
    "# 竞品对比与转化矩阵报告",
    "",
    `| ${head.join(" | ")} |`,
    `| ${sep.join(" | ")} |`,
    ...rows.map((r) => `| ${r.map(escMd).join(" | ")} |`),
    "",
    "## 转化心理学套路打勾矩阵",
    "",
    `| 转化套路 | 命中数 | ${items.map((a) => escMd(a.name)).join(" | ")} |`,
    `| --- | --- | ${items.map(() => "---").join(" | ")} |`,
  ];
  (S.patterns || []).forEach((p) => {
    const hits = items.map((a) => (a.summary?.patterns || []).includes(p.id));
    const cnt = hits.filter(Boolean).length;
    overview.push(`| ${escMd(p.name)} | ${cnt}/${items.length} | ${hits.map((h) => (h ? "✅" : "—")).join(" | ")} |`);
  });
  return overview.join("\n");
}

/* ---------------- 专题灵感板 & 收藏弹窗 ---------------- */
function findMatchedColItem(col, target) {
  if (!col || !target) return null;
  return (col.items || []).find((x) => {
    if (x.kind !== target.kind || x.bundleId !== target.bundleId || x.sessionId !== target.sessionId) return false;
    return target.kind === "chapter"
      ? x.chapterId === target.chapterId
      : Number(x.frameIdx) === Number(target.frameIdx);
  }) || null;
}

function closeCollectModal() {
  $("#collectModal")?.classList.add("hidden");
  S.collectTarget = null;
}

async function openCollectModal(target) {
  const modal = $("#collectModal");
  if (!modal || !target) return;
  S.collectTarget = target;
  $("#collectTitle").textContent = target.kind === "chapter" ? "收藏整章到灵感板" : "收藏画面到灵感板";
  $("#collectSub").textContent = target.label || "";
  $("#collectList").innerHTML = `<div class="muted small" style="padding:12px">读取灵感板中…</div>`;
  modal.classList.remove("hidden");

  let cols = [];
  const renderList = () => {
    if (!cols.length) {
      $("#collectList").innerHTML = `<div class="muted small" style="padding:12px">还没有灵感板，在下方输入名称新建一个吧</div>`;
      return;
    }
    $("#collectList").innerHTML = cols.map((c) => {
      const hit = findMatchedColItem(c, target);
      return `<button type="button" class="collect-row ${hit ? "on" : ""}" data-cid="${esc(c.id)}" data-iid="${esc(hit?.id || "")}">
        <span class="collect-check">${hit ? "✓" : ""}</span>
        <div style="min-width:0;flex:1">
          <div style="font-weight:600;font-size:13.5px">${esc(c.name)}</div>
          ${c.desc ? `<div class="muted small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(c.desc)}</div>` : ""}
        </div>
        <span class="muted small">${c.itemCount ?? (c.items || []).length} 条</span>
      </button>`;
    }).join("");
  };

  try {
    const res = await api("collections");
    cols = res.collections || [];
    renderList();
  } catch (e) {
    $("#collectList").innerHTML = `<div class="small" style="padding:12px;color:var(--danger)">${esc(e.message)}</div>`;
  }

  $("#collectList").onclick = async (e) => {
    const row = e.target.closest(".collect-row[data-cid]");
    if (!row || !S.collectTarget) return;
    const cid = row.dataset.cid;
    const iid = row.dataset.iid;
    row.disabled = true;
    try {
      if (iid) {
        const res = await api(`collections/${encodeURIComponent(cid)}/items/${encodeURIComponent(iid)}`, { method: "DELETE" });
        cols = cols.map((c) => (c.id === cid ? res.collection : c));
        toast("已从灵感板移出");
      } else {
        const res = await api(`collections/${encodeURIComponent(cid)}/items`, { method: "POST", body: S.collectTarget });
        cols = cols.map((c) => (c.id === cid ? res.collection : c));
        toast(res.added ? "已收藏到灵感板" : "已在灵感板中");
      }
      renderList();
      if (location.hash.startsWith("#/collections")) renderCollections();
    } catch (err) { toast(err.message, true); row.disabled = false; }
  };

  $("#collectNewForm").onsubmit = async (e) => {
    e.preventDefault();
    const inp = $("#collectNewName");
    const name = inp.value.trim();
    if (!name || !S.collectTarget) return;
    try {
      const created = await api("collections", { method: "POST", body: { name } });
      const newCid = created.collection.id;
      const addedRes = await api(`collections/${encodeURIComponent(newCid)}/items`, { method: "POST", body: S.collectTarget });
      cols.push(addedRes.collection);
      inp.value = "";
      renderList();
      toast(`已创建「${name}」并加入收藏`);
      if (location.hash.startsWith("#/collections")) renderCollections();
    } catch (err) { toast(err.message, true); }
  };
}

$("#collectClose")?.addEventListener("click", closeCollectModal);
$("#collectModal")?.addEventListener("click", (e) => { if (e.target === $("#collectModal")) closeCollectModal(); });

async function renderCollections() {
  const { collections } = await api("collections");
  const cols = collections || [];
  let active = cols.find((c) => c.id === S.activeColId) || cols[0] || null;
  if (active) {
    S.activeColId = active.id;
    localStorage.activeColId = active.id;
  }

  const chItems = (active?.items || []).filter((x) => x.kind === "chapter");
  const frItems = (active?.items || []).filter((x) => x.kind !== "chapter");
  const validFrames = frItems.filter((x) => !x.missing);

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>灵感板</h1>
        <div class="page-sub">把散落在不同 App 中的付费墙、挽留弹窗与高转化章节汇总成可复用的设计参考库</div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn" id="toggleNewColBtn">${ico("plus", 15)} 新建灵感板</button>
      </div>
    </div>

    <div id="newColPanel" class="panel hidden" style="margin-bottom:16px">
      <form id="newColForm" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <input type="text" id="newColName" placeholder="灵感板名称（如：AI 扫描类首屏与付费墙）" style="min-width:220px;flex:1" required>
        <input type="text" id="newColDesc" placeholder="一句话说明（选填）" style="min-width:220px;flex:1">
        <button type="submit" class="btn">创建</button>
        <button type="button" class="btn ghost" id="cancelNewColBtn">取消</button>
      </form>
    </div>

    ${cols.length ? `<div class="col-tabs" id="colTabs">
      ${cols.map((c) => `<button type="button" class="col-tab ${active && c.id === active.id ? "on" : ""}" data-cid="${esc(c.id)}">
        ${ico("bookmark", 13)}<span>${esc(c.name)}</span><span class="cnt">${c.itemCount ?? (c.items || []).length}</span>
      </button>`).join("")}
    </div>` : ""}

    ${!active ? `<div class="panel empty">还没有专题灵感板。<div class="empty-actions"><button type="button" class="btn" id="emptyNewColBtn">${ico("plus", 14)} 新建第一个灵感板</button></div></div>` : `
    <div class="panel col-head-card" data-cid="${esc(active.id)}">
      <div class="col-head-meta">
        <input class="col-title-inp" id="colTitleInp" value="${esc(active.name)}" title="修改灵感板名称">
        <input class="col-desc-inp" id="colDescInp" value="${esc(active.desc || "")}" placeholder="点击补充灵感板说明或拆解维度…">
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <span class="muted small">共 ${(active.items || []).length} 项</span>
        <button type="button" class="btn soft sm" id="colCopyMd">${ico("copy", 13)} 复制 Markdown</button>
        <a class="btn ghost sm" href="/api/collections/${encodeURIComponent(active.id)}/export.md?download=1">${ico("download", 13)} 导出 .md</a>
        <a class="btn ghost sm" href="/api/collections/${encodeURIComponent(active.id)}/export.zip">${ico("download", 13)} 导出图包 .zip</a>
        <button type="button" class="btn subtle sm" id="colDelBtn" style="color:var(--danger)" title="删除灵感板">${ico("trash", 14)}</button>
      </div>
    </div>

    ${!(active.items || []).length ? `<div class="panel empty">
      当前灵感板还是空的。<br><span class="small muted">在应用详情、截图库或灯箱大图里点击「${ico("bookmark", 12)} 收藏」，即可将高价值画面或整章收录至此。</span>
      <div class="empty-actions"><a class="btn ghost" href="#/">去应用库浏览</a><a class="btn soft" href="#/screens">去截图库筛选</a></div>
    </div>` : `
      ${chItems.length ? `<div style="margin-bottom:8px;font-weight:600;font-size:14px">整章流程参考（${chItems.length}）</div>
      <div class="col-chapter-list">
        ${chItems.map((it) => {
          if (it.missing) {
            return `<div class="col-chapter-card"><div class="col-ch-head">
              <span class="muted small">${esc(it.appName || it.bundleId)} · 原章节已移除</span>
              <div class="spacer"></div>
              <button type="button" class="btn ghost sm col-rm-btn" data-iid="${esc(it.id)}">移出</button>
            </div></div>`;
          }
          return `<div class="col-chapter-card ${chColorClass(it.chapterType)}" data-iid="${esc(it.id)}">
            <div class="col-ch-head">
              <a class="col-app-mini" href="#/app/${encodeURIComponent(it.bundleId)}">
                <img src="${esc(it.iconUrl || "")}" onerror="this.style.visibility='hidden'">
                <span>${esc(it.appName)}</span>
              </a>
              <span class="ch-nav-pill ${chColorClass(it.chapterType)}" style="cursor:default;padding:2px 9px;font-size:11.5px"><span class="ch-dot"></span><span>${esc(it.chapterTitle)}</span></span>
              <span class="muted small">${it.tStart}s–${it.tEnd}s · ${it.count} 页</span>
              ${(it.patterns || []).map((p) => patternChip(p, false)).join("")}
              <div class="spacer"></div>
              <a class="btn ghost sm" href="#/app/${encodeURIComponent(it.bundleId)}">打开详情 →</a>
              <button type="button" class="btn subtle sm col-rm-btn" data-iid="${esc(it.id)}" title="移出灵感板">${ico("x", 13)}</button>
            </div>
            ${it.summary ? `<div class="muted small" style="margin-bottom:8px">${esc(it.summary)}</div>` : ""}
            <div class="col-strip">
              ${(it.frames || []).map((fr, fi) => `<div class="col-strip-shot" data-iid="${esc(it.id)}" data-fi="${fi}">
                <img loading="lazy" src="${esc(fr.thumbUrl)}">
              </div>`).join("")}
            </div>
          </div>`;
        }).join("")}
      </div>` : ""}

      ${frItems.length ? `<div style="margin-bottom:10px;font-weight:600;font-size:14px">精选单页截图（${frItems.length}）</div>
      <div class="col-items-grid" id="colFramesGrid">
        ${frItems.map((it) => {
          if (it.missing) {
            return `<div class="col-frame-card"><div class="muted small" style="padding:24px 8px;text-align:center">${esc(it.appName || it.bundleId)} · 原画面已删除</div>
              <button type="button" class="btn ghost sm col-rm-btn" data-iid="${esc(it.id)}">移出</button></div>`;
          }
          const vIdx = validFrames.findIndex((x) => x.id === it.id);
          return `<div class="col-frame-card" data-vi="${vIdx}">
            <div class="shot-frame" data-open-lb="${vIdx}"><img loading="lazy" src="${esc(it.thumbUrl)}"></div>
            <div class="col-frame-foot">
              <a class="col-app-mini" href="#/app/${encodeURIComponent(it.bundleId)}" style="min-width:0">
                <img src="${esc(it.iconUrl || "")}" onerror="this.style.visibility='hidden'">
                <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(it.appName)}</span>
              </a>
              <button type="button" class="btn subtle sm col-rm-btn" data-iid="${esc(it.id)}" title="移出灵感板">${ico("x", 13)}</button>
            </div>
            <div class="tagline">
              ${it.chapterTitle ? `<span class="ch-dot ${chColorClass(it.chapterType)}"></span><span class="small muted">${esc(it.chapterTitle)}</span>` : ""}
              ${(it.patterns || []).slice(0, 2).map((p) => patternChip(p, false)).join("")}
              ${(it.tags || []).slice(0, 2).map(tagChip).join("")}
            </div>
            ${it.ocrText ? `<div class="muted small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(it.ocrText.replace(/\s+/g, " "))}</div>` : ""}
          </div>`;
        }).join("")}
      </div>` : ""}
    `}`}`;

  $("#toggleNewColBtn")?.addEventListener("click", () => {
    $("#newColPanel")?.classList.toggle("hidden");
    $("#newColName")?.focus();
  });
  $("#emptyNewColBtn")?.addEventListener("click", () => {
    $("#newColPanel")?.classList.remove("hidden");
    $("#newColName")?.focus();
  });
  $("#cancelNewColBtn")?.addEventListener("click", () => $("#newColPanel")?.classList.add("hidden"));
  $("#newColForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("#newColName").value.trim();
    const desc = $("#newColDesc").value.trim();
    if (!name) return;
    try {
      const res = await api("collections", { method: "POST", body: { name, desc } });
      S.activeColId = res.collection.id;
      localStorage.activeColId = S.activeColId;
      toast(`已创建灵感板「${name}」`);
      renderCollections();
    } catch (err) { toast(err.message, true); }
  });

  $$("#colTabs .col-tab").forEach((b) => {
    b.onclick = () => {
      S.activeColId = b.dataset.cid;
      localStorage.activeColId = S.activeColId;
      renderCollections();
    };
  });

  if (active) {
    $("#colTitleInp").onchange = async (e) => {
      const name = e.target.value.trim();
      if (!name) return;
      await api(`collections/${encodeURIComponent(active.id)}`, { method: "PATCH", body: { name } });
      toast("已更新灵感板名称");
      renderCollections();
    };
    $("#colDescInp").onchange = async (e) => {
      await api(`collections/${encodeURIComponent(active.id)}`, { method: "PATCH", body: { desc: e.target.value.trim() } });
      toast("已更新灵感板说明");
    };
    $("#colCopyMd").onclick = async () => {
      try {
        const res = await fetch(`/api/collections/${encodeURIComponent(active.id)}/export.md`);
        const md = await res.text();
        await navigator.clipboard?.writeText(md);
        toast("已复制灵感板 Markdown 到剪贴板");
      } catch { toast("复制失败", true); }
    };
    $("#colDelBtn").onclick = async () => {
      if (!confirm(`确定删除灵感板「${active.name}」吗？（不会删除原 App 截图）`)) return;
      await api(`collections/${encodeURIComponent(active.id)}`, { method: "DELETE" });
      S.activeColId = "";
      localStorage.activeColId = "";
      toast("已删除灵感板");
      renderCollections();
    };
    view.onclick = async (e) => {
      const rm = e.target.closest(".col-rm-btn[data-iid]");
      if (rm) {
        e.stopPropagation();
        await api(`collections/${encodeURIComponent(active.id)}/items/${encodeURIComponent(rm.dataset.iid)}`, { method: "DELETE" });
        toast("已移出灵感板");
        renderCollections();
        return;
      }
      const chShot = e.target.closest(".col-strip-shot[data-iid]");
      if (chShot) {
        const it = chItems.find((x) => x.id === chShot.dataset.iid);
        if (it?.frames?.length) openLightbox(it.frames, +chShot.dataset.fi || 0, renderCollections);
        return;
      }
      const frBox = e.target.closest("[data-open-lb]");
      if (frBox) {
        const vi = +frBox.dataset.openLb;
        if (validFrames[vi]) openLightbox(validFrames, vi, renderCollections);
      }
    };
  }
}

/* ---------------- 灯箱（查看 + 标注 + OCR + 阶段视频联动） ---------------- */
let lbOnClose = null;
function openLightbox(list, i, onClose, mode = "img") {
  S.lb = { list, i: Math.max(0, i), mode }; lbOnClose = onClose; $("#lightbox").classList.remove("hidden"); drawLb();
}
function stopLbVideo() {
  const v = $("#lbVid");
  if (!v) return;
  v.pause();
  v.ontimeupdate = null;
  v.onloadedmetadata = null;
}
function closeLightbox() { stopLbVideo(); $("#lightbox").classList.add("hidden"); if (lbOnClose) lbOnClose(); lbOnClose = null; }
function lbFrame() { return S.lb.list[S.lb.i]; }
function framePath(f) { return `apps/${encodeURIComponent(f.bundleId)}/sessions/${f.sessionId}/frames/${f.idx}`; }
function syncLbMedia(f) {
  const hasVid = !!f.videoUrl;
  const tabs = $("#lbModeTabs"), fullBtn = $("#lbFullVidBtn"), img = $("#lbImg"), vid = $("#lbVid"), box = $("#lbFrameBox");
  box.querySelectorAll(".click-dot").forEach((n) => n.remove());
  if (!hasVid && S.lb.mode !== "img") S.lb.mode = "img";
  tabs.classList.toggle("hidden", !hasVid);
  fullBtn.classList.toggle("hidden", !hasVid);
  $$("#lbModeTabs .lb-tab").forEach((b) => b.classList.toggle("on", b.dataset.mode === S.lb.mode));

  if (S.lb.mode === "img" || !hasVid) {
    stopLbVideo();
    vid.classList.add("hidden");
    img.classList.remove("hidden");
    img.src = f.url;
    const dot = clickDotHtml(f);
    if (dot) box.insertAdjacentHTML("beforeend", dot);
    return;
  }

  img.classList.add("hidden");
  vid.classList.remove("hidden");
  const clipStart = Math.max(0, Number(f.t || 0));
  const clipEnd = (f.tEnd != null && Number(f.tEnd) > clipStart) ? Number(f.tEnd) : null;
  const isStageClip = S.lb.mode === "vid";
  vid.ontimeupdate = isStageClip && clipEnd != null ? () => {
    if (vid.currentTime >= clipEnd) vid.currentTime = clipStart;
  } : null;
  const seekAndPlay = () => {
    try { vid.currentTime = isStageClip ? clipStart : 0; } catch {}
    vid.play().catch(() => {});
  };
  const absUrl = new URL(f.videoUrl, location.origin).href;
  if (vid.src !== absUrl) {
    vid.onloadedmetadata = seekAndPlay;
    vid.src = f.videoUrl;
  } else if (vid.readyState >= 1) {
    seekAndPlay();
  } else {
    vid.onloadedmetadata = seekAndPlay;
  }
}
function drawLb() {
  const f = lbFrame(); if (!f) return closeLightbox();
  $("#lbDesignGuardWrap")?.classList.add("hidden");
  if ($("#lbGuardBody")) $("#lbGuardBody").innerHTML = "";
  $("#lbSimilarWrap")?.classList.add("hidden");
  if ($("#lbSimilarGrid")) $("#lbSimilarGrid").innerHTML = "";
  const isAso = f.kind === "aso";
  const span = !isAso && f.t != null ? ` · ${stageSpanText(f)}` : "";
  $("#lbStageBadge").textContent = isAso
    ? `${f.appName || f.bundleId} · ASO 宣传图 #${S.lb.i + 1} / ${S.lb.list.length}`
    : `${f.appName || f.bundleId} · #${S.lb.i + 1} / ${S.lb.list.length}${span}`;
  $("#lbTitle").textContent = `${f.appName || f.bundleId}`;
  const subParts = isAso
    ? [`${(f.country || "us").toUpperCase()} App Store`, f.idx ? `宣传图 #${f.idx}` : "", f.subtitle || ""]
    : [
      f.sessionName, f.deviceName && !(f.sessionName || "").includes(f.deviceName) ? f.deviceName : "",
      f.resolution, f.language ? langLabel(f.language) : "",
      f.t != null ? (f.tEnd != null && f.tEnd > f.t ? `阶段 ${f.t}s–${f.tEnd}s` : `第 ${f.t} 秒`) : "",
    ];
  $("#lbSub").textContent = subParts.filter(Boolean).join(" · ");
  const extraEl = $("#lbMetaExtra");
  if (extraEl) {
    if (isAso) {
      extraEl.innerHTML = "";
      extraEl.classList.add("hidden");
    } else {
      const chBadge = (f.chapterTitle || f.chapterType)
        ? `<span class="ch-nav-pill ${chColorClass(f.chapterType)}" style="cursor:default;padding:2px 8px;font-size:11px"><span class="ch-dot"></span><span>${esc(f.chapterTitle || chTypeName(f.chapterType))}</span></span>`
        : "";
      const patBadges = (f.patterns || []).map((p) => patternChip(p, false)).join("");
      const safePageUrl = safeHttpUrl(f.pageUrl);
      const pagePill = safePageUrl
        ? `<a class="web-clue-pill" href="${esc(safePageUrl)}" target="_blank" rel="noopener">${ico("globe", 11)} ${esc(f.pageUrl)}</a>`
        : (f.pageUrl ? `<span class="web-clue-pill">${ico("globe", 11)} ${esc(f.pageUrl)}</span>` : "");
      extraEl.innerHTML = chBadge + patBadges + pagePill;
      extraEl.classList.toggle("hidden", !(chBadge || patBadges || pagePill));
    }
  }
  const canSim = (isAso && !!f.url) || (!isAso && !!f.bundleId && !!f.sessionId && f.idx != null);
  $("#lbSimilarBtn")?.classList.toggle("hidden", !canSim);
  const canGuard = !isAso && !!f.bundleId && !!f.sessionId && f.idx != null;
  $("#lbGuardBtn")?.classList.toggle("hidden", !canGuard);
  const safeOpenUrl = safeHttpUrl(f.url);
  if (safeOpenUrl) {
    $("#lbOpen").href = safeOpenUrl;
    $("#lbOpen").classList.remove("hidden");
  } else {
    $("#lbOpen").removeAttribute("href");
    $("#lbOpen").classList.add("hidden");
  }
  $("#lbTagsSection")?.classList.toggle("hidden", isAso);
  $("#lbPlacementSection")?.classList.toggle("hidden", isAso);
  $("#lbNoteSection")?.classList.toggle("hidden", isAso);
  $("#lbAnatomyWrap")?.classList.toggle("hidden", isAso || !f.paywallAnatomy);
  $("#lbCollect")?.classList.toggle("hidden", isAso);
  $("#lbHide")?.classList.toggle("hidden", isAso);
  $("#lbDelete")?.classList.toggle("hidden", isAso);
  const goAppBtn = $("#lbGoApp");
  if (goAppBtn) {
    goAppBtn.classList.toggle("hidden", !isAso || !f.bundleId);
    if (isAso && f.bundleId) {
      goAppBtn.href = "#/app/" + encodeURIComponent(f.bundleId);
      goAppBtn.onclick = closeLightbox;
    }
  }
  if (isAso) {
    $("#lbOcrWrap").classList.add("hidden");
  } else {
    $("#lbHide").textContent = f.hidden ? "取消隐藏" : "隐藏";
    $("#lbNote").value = f.note || "";
    const citeRow = $("#lbCiteRow");
    const citeSel = $("#lbCiteField");
    if (citeRow && citeSel) {
      const canCite = !!(f.bundleId && f.idx && (S.teardownFields || []).length);
      citeRow.classList.toggle("hidden", !canCite);
      if (canCite) {
        const tgs = new Set(f.tags || []);
        const cpNode = f.checkpoint?.node || "";
        let defField = "uxHighlights";
        if (tgs.has("permission") || cpNode === "permission") defField = "permissionFriction";
        else if (["free_home", "free_feature", "inapp_paywall"].includes(cpNode)) defField = "entitlementGates";
        else if (tgs.has("paywall") || tgs.has("offer") || cpNode === "paywall" || cpNode === "exit_offer") defField = "monetization";
        else if (tgs.has("retention") || tgs.has("growth")) defField = "growthRetention";
        citeSel.innerHTML = (S.teardownFields || []).map((tf) => `<option value="${esc(tf.id)}" ${tf.id === defField ? "selected" : ""}>${esc(tf.name)}</option>`).join("");
      }
    }
    const hasOcr = !!(f.ocrText || "").trim();
    $("#lbOcrWrap").classList.toggle("hidden", !hasOcr);
    $("#lbOcr").textContent = f.ocrText || "";
    $("#lbTags").innerHTML = S.tags.map((t, k) => `<span class="chip sm ${(f.tags || []).includes(t.id) ? "on" : ""}" data-t="${t.id}">${k < 10 ? `<kbd>${k < 9 ? k + 1 : 0}</kbd>` : ""}${t.name}</span>`).join("");
    const plSel = $("#lbPlacementSel");
    if (plSel) {
      const curPl = f.placement || "";
      plSel.innerHTML = `<option value="">自动推断（当前：${esc(S.placementMap[curPl]?.name || "非变现页")}）</option>`
        + (S.placements || []).map((p) => `<option value="${esc(p.id)}" ${p.id === curPl && f.manualPlacement ? "selected" : ""}>${esc(p.name)} (${esc(p.id)})</option>`).join("");
      plSel.value = f.manualPlacement && curPl ? curPl : "";
      if ($("#lbPlacementHint")) {
        $("#lbPlacementHint").textContent = f.manualPlacement ? "已手动锁定" : (curPl ? `自动：${S.placementMap[curPl]?.name || curPl}` : "自动推断");
      }
    }
    const ana = f.paywallAnatomy;
    if (ana && $("#lbAnatomyBody")) {
      const sc = ana.structureScore || {};
      if ($("#lbAnatomyScore")) $("#lbAnatomyScore").textContent = `${sc.score ?? 0}/${sc.maxScore ?? 7} 要素`;
      const plansTxt = (ana.plans || []).map((p) => `${p.cycle || "-"}: ${p.priceText}${p.badge ? ` [${p.badge}]` : ""}`).join(" · ");
      const closeTxt = ana.closeHint?.detected ? `${ana.closeHint.corner} (${ana.closeHint.text})` : "未检测到显性关闭";
      $("#lbAnatomyBody").innerHTML = [
        ana.hero?.length ? `<div class="anatomy-row"><span class="anatomy-k">主标题</span><span class="anatomy-v">${esc(ana.hero.join(" / "))}</span></div>` : "",
        ana.bullets?.length ? `<div class="anatomy-row"><span class="anatomy-k">卖点</span><span class="anatomy-v">${esc(ana.bullets.slice(0, 3).join(" · "))}</span></div>` : "",
        plansTxt ? `<div class="anatomy-row"><span class="anatomy-k">SKU 卡片</span><span class="anatomy-v">${esc(plansTxt)}</span></div>` : "",
        `<div class="anatomy-row"><span class="anatomy-k">试用开关</span><span class="anatomy-v">${ana.hasTrialToggle ? "有 Free Trial Switch" : "无开关"}</span></div>`,
        ana.ctaText ? `<div class="anatomy-row"><span class="anatomy-k">主 CTA</span><span class="anatomy-v">${esc(ana.ctaText)}</span></div>` : "",
        `<div class="anatomy-row"><span class="anatomy-k">关闭按钮</span><span class="anatomy-v">${esc(closeTxt)}</span></div>`,
        ana.legalFooter?.length ? `<div class="anatomy-row"><span class="anatomy-k">合规页脚</span><span class="anatomy-v">${esc(ana.legalFooter.join(", "))}</span></div>` : "",
      ].filter(Boolean).join("");
    }
  }
  $(".lb-prev").disabled = S.lb.i <= 0;
  $(".lb-next").disabled = S.lb.i >= S.lb.list.length - 1;
  syncLbMedia(f);
}
$("#lbModeTabs").onclick = (e) => {
  const btn = e.target.closest(".lb-tab");
  if (!btn || !lbFrame()) return;
  S.lb.mode = btn.dataset.mode;
  syncLbMedia(lbFrame());
};
function flashLbSaved() {
  const st = $("#lbSaveState");
  if (!st) return;
  st.textContent = "已保存 ✓";
  st.classList.add("saved");
  clearTimeout(flashLbSaved._t);
  flashLbSaved._t = setTimeout(() => { st.textContent = "自动保存"; st.classList.remove("saved"); }, 1800);
}
async function saveFrame(patch, redraw = false) {
  const f = lbFrame(); Object.assign(f, patch);
  try {
    const res = await api(framePath(f), { method: "PATCH", body: patch });
    if (res?.frame) Object.assign(f, res.frame);
    flashLbSaved();
    if (redraw) drawLb();
  } catch (e) { toast(e.message, true); }
}
function toggleTag(id) {
  const f = lbFrame(); const tags = new Set(f.tags || []);
  tags.has(id) ? tags.delete(id) : tags.add(id); saveFrame({ tags: [...tags] }, true); drawLb();
}
$("#lbTags").onclick = (e) => { const c = e.target.closest(".chip"); if (c) toggleTag(c.dataset.t); };
$("#lbPlacementSel")?.addEventListener("change", (e) => {
  const val = e.target.value || "";
  saveFrame({ placement: val, manualPlacement: !!val }, true);
});
$("#lbNote").oninput = debounce((e) => saveFrame({ note: e.target.value }), 500);
$("#lbCiteBtn")?.addEventListener("click", async () => {
  const f = lbFrame();
  const fieldId = $("#lbCiteField")?.value;
  if (!f || !f.bundleId || !fieldId) return;
  const btn = $("#lbCiteBtn");
  btn.disabled = true;
  try {
    const { app } = await api("apps/" + encodeURIComponent(f.bundleId));
    const td = { ...(app?.teardown || {}) };
    const lbl = f.checkpoint?.label || f.chapterTitle || (f.tags?.[0] ? (S.tagName[f.tags[0]] || f.tags[0]) : "画面");
    const rawNote = ($("#lbNote")?.value || f.note || "").trim();
    const snippet = rawNote || ((f.ocrText || "").split(/\r?\n/).map((x) => x.trim()).find(Boolean) || "").slice(0, 48);
    const line = `[#${f.idx} ${lbl}]${snippet ? " " + snippet : ""}`;
    td[fieldId] = td[fieldId] ? `${td[fieldId].trim()}\n${line}` : line;
    await api("apps/" + encodeURIComponent(f.bundleId), { method: "PATCH", body: { teardown: td } });
    const liveInp = $(`#td_${CSS.escape(fieldId)}`);
    if (liveInp) { liveInp.value = td[fieldId]; liveInp.dispatchEvent(new Event("input")); }
    toast(`📌 已将 #${f.idx} 记入「${(S.teardownFields || []).find((x) => x.id === fieldId)?.name || fieldId}」`);
  } catch (e) { toast(e.message, true); }
  btn.disabled = false;
});
$("#navMoreBtn")?.addEventListener("click", (e) => {
  e.stopPropagation();
  const menu = $("#navMoreMenu");
  if (!menu) return;
  const opening = menu.classList.toggle("hidden") === false;
  $("#navMoreBtn")?.setAttribute("aria-expanded", opening ? "true" : "false");
});
document.addEventListener("click", (e) => {
  if (!e.target.closest?.("#navMoreWrap")) {
    $("#navMoreMenu")?.classList.add("hidden");
    $("#navMoreBtn")?.setAttribute("aria-expanded", "false");
  }
});
$$("#navMoreMenu a").forEach((a) => a.addEventListener("click", () => {
  $("#navMoreMenu")?.classList.add("hidden");
  $("#navMoreBtn")?.setAttribute("aria-expanded", "false");
}));
$("#lbCopyOcr").onclick = () => {
  navigator.clipboard?.writeText($("#lbOcr").textContent).then(() => toast("已复制画面文案")).catch(() => toast("复制失败", true));
};
$(".lb-close").onclick = closeLightbox;
$(".lb-prev").onclick = () => { if (S.lb.i > 0) { S.lb.i--; drawLb(); } };
$(".lb-next").onclick = () => { if (S.lb.i < S.lb.list.length - 1) { S.lb.i++; drawLb(); } };
$("#lbHide").onclick = () => { saveFrame({ hidden: !lbFrame().hidden }); drawLb(); };
$("#lbCollect")?.addEventListener("click", () => {
  const f = lbFrame();
  if (!f || !f.bundleId || !f.sessionId) { toast("该画面暂不支持加入灵感板", true); return; }
  openCollectModal({
    kind: "frame", bundleId: f.bundleId, sessionId: f.sessionId, frameIdx: f.idx,
    label: `${f.appName || f.bundleId} · #${f.idx}`,
  });
});
$("#lbSimilarBtn")?.addEventListener("click", async () => {
  const f = lbFrame();
  if (!f) return;
  const btn = $("#lbSimilarBtn"), wrap = $("#lbSimilarWrap"), grid = $("#lbSimilarGrid"), cnt = $("#lbSimilarCount");
  const isAso = f.kind === "aso";
  btn.disabled = true;
  btn.textContent = "检索中…";
  try {
    const qs = isAso
      ? `kind=aso&url=${encodeURIComponent(f.url)}&limit=12`
      : `bundle_id=${encodeURIComponent(f.bundleId)}&session_id=${encodeURIComponent(f.sessionId)}&idx=${encodeURIComponent(f.idx)}&limit=12`;
    const res = await api(`screens/similar?${qs}`);
    const items = res.items || [];
    wrap?.classList.remove("hidden");
    if (cnt) cnt.textContent = `${items.length} 条参考`;
    if (!items.length) {
      grid.innerHTML = `<div class="muted small" style="grid-column:1/-1;padding:6px 0">${isAso ? "暂无足够缓存的商店宣传图对比，可先浏览「商店宣传图库」预热缓存" : "全库暂无其它可用于比对的实录截图"}</div>`;
    } else {
      grid.innerHTML = items.map((it, idx) => `
        <button type="button" class="lb-sim-card" data-sim-i="${idx}" title="${esc(it.appName || it.bundleId)}">
          <img src="${esc(it.thumbUrl || it.url)}" loading="lazy" alt="">
          <div class="lb-sim-meta">
            <div style="display:flex;justify-content:space-between;gap:4px">
              <span class="ellipsis" style="font-weight:600">${esc(it.appName || it.bundleId)}</span>
              <span class="lb-sim-score">${it.score}%</span>
            </div>
            <div class="muted ellipsis">${esc((it.reasons || []).slice(0, 2).join(" · ") || (it.kind === "aso" ? "ASO 宣传图" : `#${it.idx}`))}</div>
          </div>
        </button>`).join("");
      $$(".lb-sim-card", grid).forEach((card) => {
        card.onclick = () => {
          const prevOnClose = lbOnClose;
          openLightbox(items, +card.dataset.simI, prevOnClose);
        };
      });
    }
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "找相似";
  }
});
$("#lbGuardBtn")?.addEventListener("click", async () => {
  const f = lbFrame();
  if (!f || !f.bundleId || !f.sessionId || f.idx == null) return;
  const btn = $("#lbGuardBtn"), wrap = $("#lbDesignGuardWrap"), badge = $("#lbGuardBadge"), body = $("#lbGuardBody");
  btn.disabled = true; btn.textContent = "查重中…";
  try {
    const rep = await api("guard/43-check", {
      method: "POST",
      body: { bundleId: f.bundleId, sessionId: f.sessionId, idx: f.idx, limit: 4 },
    });
    wrap?.classList.remove("hidden");
    const st = (rep.status || "PASS").toLowerCase();
    if (badge) {
      badge.className = `guard-pill ${st}`;
      badge.textContent = `${rep.status} · 最高 ${rep.maxScore ?? 0}%`;
    }
    const cols = rep.targetTokens?.colors || {};
    const typo = rep.targetTokens?.typography || {};
    const sw = [
      ["背景", cols.background],
      ["表面", cols.surface],
      ["CTA", cols.primaryAccent],
      ["主字", cols.textPrimary],
    ].filter((x) => x[1]).map(([lbl, hx]) => `<span class="swatch-chip"><span class="swatch-dot" style="background:${esc(hx)}"></span>${lbl} ${esc(hx)}</span>`).join("");
    const topStr = (rep.topMatches || []).slice(0, 3).map((m) => `${m.appName || m.bundleId} (${m.score}%)`).join(" · ") || "无竞品命中";
    if (body) {
      body.innerHTML = `
        <div class="swatch-row">${sw}</div>
        <div class="anatomy-row"><span class="anatomy-k">对比度</span><span class="anatomy-v">WCAG ${esc(cols.contrastRatio ?? "-")} · ${cols.isDark ? "暗色" : "浅色"} · 对齐 ${esc(typo.alignment || "-")}</span></div>
        <div class="anatomy-row"><span class="anatomy-k">最相似</span><span class="anatomy-v">${esc(topStr)}</span></div>
        <div class="anatomy-row"><span class="anatomy-k">门禁建议</span><span class="anatomy-v">${esc((rep.recommendations || [])[0] || "")}</span></div>`;
    }
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false; btn.textContent = "4.3 查重";
  }
});
$("#lbDelete").onclick = async () => {
  if (!confirm("删除这张截图？")) return;
  await api(framePath(lbFrame()), { method: "DELETE" });
  S.lb.list.splice(S.lb.i, 1); if (S.lb.i >= S.lb.list.length) S.lb.i--; drawLb();
};
$("#lightbox").onclick = (e) => { if (e.target.classList.contains("lb-img-wrap")) closeLightbox(); };

/* ---------------- 全局 ⌘K 命令面板 ---------------- */
const cmdState = { items: [], idx: 0 };
function closeCmdPalette() {
  $("#cmdModal")?.classList.add("hidden");
}
function buildCmdItems(q) {
  const kw = q.trim().toLowerCase();
  const navs = [
    { group: "页面导航", title: "应用库", meta: "首页", icon: "grid", run: () => { location.hash = "#/"; } },
    { group: "页面导航", title: "截图库（全文搜索 OCR）", meta: "全部画面", icon: "layers", run: () => { location.hash = "#/screens"; } },
    { group: "页面导航", title: "灵感板（专题收藏参考）", meta: "Collections", icon: "bookmark", run: () => { location.hash = "#/collections"; } },
    { group: "页面导航", title: "竞品对比", meta: "SKU & 付费墙", icon: "rows", run: () => { location.hash = "#/compare"; } },
    { group: "页面导航", title: "立项蓝图（0→1 规格包导出）", meta: "Blueprints / StoreKit 2", icon: "blueprint", run: () => { location.hash = "#/blueprints"; } },
    { group: "页面导航", title: "采集台", meta: "真机 / Mac / 收件箱 / 巡航", icon: "smartphone", run: () => { location.hash = "#/capture"; } },
    { group: "页面导航", title: "IAP 试用记录", meta: "防忘取消台账", icon: "clock", run: () => { location.hash = "#/trials"; } },
  ];
  const actions = [
    { group: "快捷操作", title: "从 App Store 搜索 / 批量导入应用", meta: "商店入库（18 国 / 链接 / 批量）", icon: "plus", run: () => { openStoreAddModal("search", "", () => { if (!location.hash || location.hash === "#/" || location.hash.startsWith("#/?")) renderLibrary(); }); } },
    { group: "快捷操作", title: "登记新的免费试用", meta: "试用台账", icon: "plus", run: () => { location.hash = "#/trials?add=1"; } },
    { group: "快捷操作", title: "切换深色 / 浅色外观", meta: document.documentElement.dataset.theme === "dark" ? "切至浅色" : "切至深色", icon: document.documentElement.dataset.theme === "dark" ? "sun" : "moon", run: () => { $("#themeBtn")?.click(); } },
  ];
  const appsList = (S.appsCache || []).map((a) => ({
    group: "已收录应用",
    title: a.name || a.bundleId,
    meta: `${a.screenCount || 0} 页 · ${a.bundleId}`,
    img: a.iconUrl,
    searchStr: `${a.name || ""} ${a.subtitle || ""} ${a.developer || ""} ${a.bundleId}`.toLowerCase(),
    run: () => { location.hash = "#/app/" + encodeURIComponent(a.bundleId); },
  }));

  if (!kw) {
    return [...navs, ...actions, ...appsList.slice(0, 6)];
  }
  const matchedApps = appsList.filter((it) => it.searchStr.includes(kw)).slice(0, 8);
  const matchedCmds = [...navs, ...actions].filter((it) => it.title.toLowerCase().includes(kw) || it.meta.toLowerCase().includes(kw));
  const list = [...matchedApps, ...matchedCmds];
  list.push({
    group: "全文检索",
    title: `在截图库 OCR 文案中搜索「${q.trim()}」`,
    meta: "回车搜索",
    icon: "search",
    run: () => {
      S.screens.q = q.trim();
      location.hash = "#/screens";
    },
  });
  return list;
}
function renderCmdList() {
  const q = $("#cmdInput").value;
  cmdState.items = buildCmdItems(q);
  cmdState.idx = Math.min(cmdState.idx, Math.max(0, cmdState.items.length - 1));
  let lastGroup = "";
  $("#cmdList").innerHTML = cmdState.items.map((it, i) => {
    const grp = it.group !== lastGroup ? `<div class="cmd-group">${esc(it.group)}</div>` : "";
    lastGroup = it.group;
    const iconHtml = it.img
      ? `<img class="cmd-ico" src="${esc(it.img)}" onerror="this.style.visibility='hidden'">`
      : `<span class="cmd-ico">${ico(it.icon || "search", 14)}</span>`;
    return `${grp}<button type="button" class="cmd-item ${i === cmdState.idx ? "active" : ""}" data-ci="${i}">
      ${iconHtml}
      <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(it.title)}</span>
      <span class="cmd-meta">${esc(it.meta || "")}</span>
    </button>`;
  }).join("") || `<div class="muted small" style="padding:20px;text-align:center">没有找到匹配项</div>`;
  $("#cmdList .cmd-item.active")?.scrollIntoView({ block: "nearest" });
}
async function openCmdPalette() {
  const modal = $("#cmdModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  cmdState.idx = 0;
  $("#cmdInput").value = "";
  renderCmdList();
  $("#cmdInput").focus();
  if (!S.appsCache.length) {
    api("apps").then(({ apps }) => {
      S.appsCache = apps || [];
      if (!modal.classList.contains("hidden")) renderCmdList();
    }).catch(() => {});
  }
}
$("#cmdInput")?.addEventListener("input", () => { cmdState.idx = 0; renderCmdList(); });
$("#cmdInput")?.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown") {
    e.preventDefault();
    if (cmdState.items.length) { cmdState.idx = (cmdState.idx + 1) % cmdState.items.length; renderCmdList(); }
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    if (cmdState.items.length) { cmdState.idx = (cmdState.idx - 1 + cmdState.items.length) % cmdState.items.length; renderCmdList(); }
  } else if (e.key === "Enter") {
    e.preventDefault();
    const it = cmdState.items[cmdState.idx];
    if (it) { closeCmdPalette(); it.run(); }
  } else if (e.key === "Escape") {
    e.preventDefault();
    closeCmdPalette();
  }
});
$("#cmdList")?.addEventListener("click", (e) => {
  const btn = e.target.closest(".cmd-item");
  if (!btn) return;
  const it = cmdState.items[+btn.dataset.ci];
  if (it) { closeCmdPalette(); it.run(); }
});
$("#cmdModal")?.addEventListener("click", (e) => { if (e.target === $("#cmdModal")) closeCmdPalette(); });

document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if ($("#cmdModal")?.classList.contains("hidden")) openCmdPalette();
    else closeCmdPalette();
    return;
  }
  if (e.key === "Escape") {
    if (!$("#collectModal")?.classList.contains("hidden")) { closeCollectModal(); return; }
    if (!$("#cmdModal")?.classList.contains("hidden")) { closeCmdPalette(); return; }
    const more = $("#appMoreMenu");
    if (more && !more.classList.contains("hidden")) {
      more.classList.add("hidden");
      $("#appMoreBtn")?.setAttribute("aria-expanded", "false");
      return;
    }
  }
  if ($("#lightbox").classList.contains("hidden")) return;
  if (e.target.tagName === "TEXTAREA" || e.target.tagName === "INPUT" || e.target.tagName === "SELECT") {
    if (e.key === "Escape") e.target.blur();
    return;
  }
  if (e.key === "Escape") closeLightbox();
  else if (e.key === "ArrowLeft") $(".lb-prev").click();
  else if (e.key === "ArrowRight") $(".lb-next").click();
  else if (lbFrame()?.kind === "aso") return;
  else if (e.key === " " && lbFrame()?.videoUrl) {
    e.preventDefault();
    S.lb.mode = S.lb.mode === "img" ? "vid" : "img";
    syncLbMedia(lbFrame());
  } else if (/^[0-9]$/.test(e.key)) { const k = e.key === "0" ? 9 : +e.key - 1; if (S.tags[k]) toggleTag(S.tags[k].id); }
});

/* ---------------- IAP 试用记录 & 防忘取消台账 ---------------- */
function localTodayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function addDaysStr(baseStr, delta) {
  const d = new Date((baseStr || localTodayStr()) + "T12:00:00");
  if (Number.isNaN(d.getTime())) return localTodayStr();
  d.setDate(d.getDate() + delta);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

async function renderTrials(preBid = "", qParams = null) {
  const [{ trials, summary }, { apps }] = await Promise.all([api("trials"), api("apps")]);
  S.appsCache = apps;
  const appMap = Object.fromEntries(apps.map((a) => [a.bundleId, a]));
  const effBid = (preBid || qParams?.get("bundleId") || "").trim();
  const preSelectedBid = (effBid && appMap[effBid]) ? effBid : "";
  const prePlan = (qParams?.get("planName") || qParams?.get("plan") || "").trim();
  const prePrice = (qParams?.get("price") || "").trim();
  const rawDays = parseInt(qParams?.get("trialDays") || qParams?.get("days") || "3", 10);
  const preDays = Number.isFinite(rawDays) && rawDays >= 1 && rawDays <= 90 ? rawDays : 3;
  const preLinkedSid = (qParams?.get("linkedSessionId") || qParams?.get("session") || "").trim();
  const showForm = !!(effBid || prePlan || prePrice || preLinkedSid);
  const today = localTodayStr();
  const initMaxExp = addDaysStr(today, preDays);
  const initCancel = addDaysStr(today, Math.max(1, preDays - 1));

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>IAP 免费试用防忘台账</h1>
        <div class="page-sub">防反薅最佳实践：开完试用立刻打开 Apple 订阅取消续订，Pro 权限仍保留至到期日，验资余额循环利用不扣费</div>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <button type="button" class="btn ghost" id="openAppleSubBtn">${ico("external", 14)} 打开 Apple 订阅管理</button>
        <button type="button" class="btn" id="toggleTrialForm">${ico("plus", 14)} 登记新试用</button>
      </div>
    </div>

    <div class="stat-strip" style="margin-bottom:18px">
      <div class="stat-cell"><div class="sl">待取消续订</div><div class="sv lg">${summary?.activeCount || 0}</div></div>
      <div class="stat-cell"><div class="sl">24h 内急需处理</div><div class="sv lg" style="${(summary?.urgentCount || 0) > 0 ? "color:var(--danger)" : ""}">${summary?.urgentCount || 0}</div></div>
      <div class="stat-cell"><div class="sl">已安全取消</div><div class="sv lg">${summary?.cancelledCount || 0}</div></div>
      <div class="stat-cell"><div class="sl">累计调研试用</div><div class="sv lg">${summary?.total || 0}</div></div>
    </div>

    <div id="trialFormBox" class="panel ${showForm ? "" : "hidden"}" style="margin-bottom:18px">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <h2 style="margin:0">登记免费试用订阅</h2>
        ${preLinkedSid ? `<span class="badge accent">已关联前置流程：${esc(preLinkedSid)}</span>` : ""}
      </div>
      <input type="hidden" id="trLinkedSid" value="${esc(preLinkedSid)}">
      <div class="trial-form-grid">
        <div class="form-row" style="margin:0"><label>关联应用库 App</label>
          <select id="trApp">
            <option value="">（手动填写产品名）</option>
            ${apps.map((a) => `<option value="${esc(a.bundleId)}" ${a.bundleId === preSelectedBid ? "selected" : ""}>${esc(a.name)} (${esc((a.storeCountry || "us").toUpperCase())})</option>`).join("")}
          </select>
        </div>
        <div class="form-row" style="margin:0"><label>产品名称</label><input type="text" id="trName" placeholder="例如：TranslateAll" value="${esc(appMap[preSelectedBid]?.name || (effBid && !preSelectedBid ? effBid : ""))}"></div>
        <div class="form-row" style="margin:0"><label>Apple ID 备注（美区 / 台区号）</label><input type="text" id="trAppleId" placeholder="例如：美区调研号 / @example.com" value="${esc(localStorage.lastAppleId || "")}"></div>
      </div>
      <div id="trSkuWrap" class="hidden" style="margin-bottom:14px">
        <div class="muted small">快捷填入该 App 已抓到的内购 SKU：</div>
        <div id="trSkuChips" class="sku-chips"></div>
      </div>
      <div class="trial-form-grid">
        <div class="form-row" style="margin:0"><label>试用套餐名称</label><input type="text" id="trPlan" placeholder="例如：3天免费试用转周付" value="${esc(prePlan)}"></div>
        <div class="form-row" style="margin:0"><label>到期后扣费价格</label><input type="text" id="trPrice" placeholder="例如：$9.99/周 或 NT$290" value="${esc(prePrice)}"></div>
        <div class="form-row" style="margin:0">
          <label>试用天数
            <span class="qday-pills">
              <button type="button" class="qday-pill ${preDays === 3 ? "on" : ""}" data-d="3">3天</button>
              <button type="button" class="qday-pill ${preDays === 7 ? "on" : ""}" data-d="7">7天</button>
              <button type="button" class="qday-pill ${preDays === 14 ? "on" : ""}" data-d="14">14天</button>
            </span>
          </label>
          <input type="number" id="trDays" min="1" max="90" value="${preDays}">
        </div>
        <div class="form-row" style="margin:0"><label>开通日期</label><input type="date" id="trStart" value="${today}"></div>
        <div class="form-row" style="margin:0"><label>建议最晚取消日（提前 1 天余量）</label><input type="date" id="trCancelBy" min="${today}" max="${initMaxExp}" value="${initCancel}"></div>
        <div class="form-row" style="margin:0"><label>备注（锁点或测试重点）</label><input type="text" id="trNote" placeholder="开通后已点设置取消 / 待录 Pro 态"></div>
      </div>
      <div style="display:flex;gap:10px;justify-content:flex-end">
        <button type="button" class="btn ghost" id="cancelTrialForm">收起</button>
        <button type="button" class="btn" id="saveTrialBtn">${ico("plus", 14)} 保存试用记录</button>
      </div>
    </div>

    <div class="chips" style="margin-bottom:16px">
      ${[
        ["all", `全部 (${trials.length})`],
        ["active", `待取消 (${summary?.activeCount || 0})`],
        ["urgent", `急需处理 (${summary?.urgentCount || 0})`],
        ...(summary?.overdueCount ? [["overdue", `已超期 (${summary.overdueCount})`]] : []),
        ["cancelled", `已安全取消 (${summary?.cancelledCount || 0})`],
        ...(summary?.expiredCount ? [["expired", `已过期 (${summary.expiredCount})`]] : []),
      ].map(([k, lbl]) => `<span class="chip ${S.trialsFilter === k ? "on" : ""}" data-tf="${esc(k)}">${esc(lbl)}</span>`).join("")}
    </div>
    <div id="trialList" class="trial-list"></div>`;

  const syncDates = () => {
    const raw = parseInt($("#trDays").value || "3", 10);
    const days = Number.isFinite(raw) ? Math.max(1, Math.min(90, raw)) : 3;
    const st = $("#trStart").value || today;
    const exp = addDaysStr(st, days);
    const cbEl = $("#trCancelBy");
    if (cbEl) {
      cbEl.min = st;
      cbEl.max = exp;
      cbEl.value = addDaysStr(st, Math.max(1, days - 1));
    }
    view.querySelectorAll(".qday-pill").forEach((b) => b.classList.toggle("on", +b.dataset.d === days));
  };
  $("#trDays").oninput = syncDates;
  $("#trStart").onchange = syncDates;
  view.querySelectorAll(".qday-pill").forEach((a) => (a.onclick = () => { $("#trDays").value = a.dataset.d; syncDates(); }));

  const loadAppSkus = async (bid) => {
    const wrap = $("#trSkuWrap"), chips = $("#trSkuChips");
    if (!bid) { wrap.classList.add("hidden"); return; }
    try {
      const { app } = await api("apps/" + encodeURIComponent(bid));
      if (app?.name && (!$("#trName").value.trim() || Object.values(appMap).some((x) => x.name === $("#trName").value.trim()))) {
        $("#trName").value = app.name;
      }
      const iaps = app?.iaps || [];
      if (!iaps.length) { wrap.classList.add("hidden"); return; }
      wrap.classList.remove("hidden");
      chips.innerHTML = iaps.slice(0, 8).map((i) => `<button type="button" class="sku-chip" data-n="${esc(i.name)}" data-p="${esc(i.price)}" data-cy="${esc(i.cycle || "")}">${esc(i.name)} · <b>${esc(i.price)}</b></button>`).join("");
      chips.onclick = (e) => {
        const b = e.target.closest(".sku-chip"); if (!b) return;
        const cy = S.cycles[b.dataset.cy] ? ` (${S.cycles[b.dataset.cy]})` : "";
        $("#trPlan").value = b.dataset.n + cy;
        $("#trPrice").value = b.dataset.p;
        if (/7|week|周|週/i.test(b.dataset.n)) { $("#trDays").value = "3"; syncDates(); }
        else if (/14/i.test(b.dataset.n)) { $("#trDays").value = "14"; syncDates(); }
      };
    } catch { wrap.classList.add("hidden"); }
  };
  $("#trApp").onchange = (e) => {
    const bid = e.target.value;
    if (bid && appMap[bid]) $("#trName").value = appMap[bid].name;
    loadAppSkus(bid);
  };
  if (preSelectedBid) loadAppSkus(preSelectedBid);

  $("#openAppleSubBtn").onclick = async () => {
    try { await api("device/open-subscriptions", { method: "POST", body: {} }); toast("已打开 Apple 订阅管理页，请取消不再续费的试用项目"); }
    catch (e) { toast(e.message, true); }
  };
  $("#toggleTrialForm").onclick = () => $("#trialFormBox").classList.toggle("hidden");
  $("#cancelTrialForm").onclick = () => $("#trialFormBox").classList.add("hidden");
  $("#saveTrialBtn").onclick = async () => {
    const bid = $("#trApp").value;
    const appName = $("#trName").value.trim();
    if (!appName && !bid) return toast("请选择 App 或填写产品名称", true);
    const days = parseInt($("#trDays").value || "3", 10);
    if (!Number.isFinite(days) || days < 1 || days > 90) {
      return toast("试用天数需在 1 ~ 90 天之间", true);
    }
    const st = $("#trStart").value || today;
    const exp = addDaysStr(st, days);
    const cancelBy = ($("#trCancelBy").value || "").trim() || addDaysStr(st, Math.max(1, days - 1));
    if (cancelBy < st || cancelBy > exp) {
      return toast(`建议取消日须在开通日 (${st}) 与到期日 (${exp}) 之间`, true);
    }
    const appleId = $("#trAppleId").value.trim();
    if (appleId) localStorage.lastAppleId = appleId;
    const btn = $("#saveTrialBtn");
    btn.disabled = true;
    try {
      await api("trials", {
        method: "POST",
        body: {
          bundleId: bid,
          appName: appName || bid,
          planName: $("#trPlan").value.trim(),
          price: $("#trPrice").value.trim(),
          appleId,
          trialDays: days,
          startedAt: st,
          expiresAt: exp,
          cancelBy,
          linkedSessionId: ($("#trLinkedSid")?.value || "").trim(),
          note: $("#trNote").value.trim(),
        },
      });
      S.trialsFilter = "all";
      await refreshTrialBadge();
      toast("已登记试用提醒！记得开通后立即取消续订");
      renderTrials("", null);
    } catch (err) {
      toast(err.message, true);
      btn.disabled = false;
    }
  };

  const drawList = () => {
    const f = S.trialsFilter;
    const list = trials.filter((t) => f === "all" ? true
      : f === "active" ? (t.urgency === "overdue" || t.urgency === "urgent" || t.urgency === "active")
      : f === "urgent" ? (t.urgency === "overdue" || t.urgency === "urgent")
      : f === "overdue" ? (t.urgency === "overdue")
      : f === "expired" ? (t.urgency === "expired")
      : t.urgency === "cancelled");
    $("#trialList").innerHTML = list.length ? list.map((t) => {
      const iconUrl = t.iconUrl || appMap[t.bundleId]?.iconUrl || "";
      const urCls = t.urgency === "overdue" ? "overdue" : t.urgency === "urgent" ? "urgent" : t.urgency === "cancelled" ? "cancelled" : "";
      const tbCls = `tb-${t.urgency || "active"}`;
      return `<div class="trial-card ${urCls}" data-tid="${esc(t.id)}">
        ${iconUrl ? `<img class="app-icon" style="width:46px;height:46px;border-radius:12px" src="${esc(iconUrl)}" onerror="this.style.visibility='hidden'">` : ""}
        <div style="flex:1;min-width:240px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            ${t.bundleId ? `<a href="#/app/${encodeURIComponent(t.bundleId)}" style="font-weight:700;font-size:15px">${esc(t.appName)}</a>` : `<span style="font-weight:700;font-size:15px">${esc(t.appName)}</span>`}
            ${t.country ? `<span class="country-pill">${esc(t.country.toUpperCase())}</span>` : ""}
            <span class="trial-badge ${tbCls}">${esc(t.statusText)}</span>
          </div>
          <div class="muted small" style="margin-top:4px">
            ${t.planName ? `<b>${esc(t.planName)}</b> · ` : ""}${t.price ? `续费价 <b>${esc(t.price)}</b> · ` : ""}开通 ${esc(t.startedAt)}（${t.trialDays}天） · 建议取消 <b>${esc(t.cancelBy)}</b> · 到期 ${esc(t.expiresAt)}
            ${t.appleId ? ` · 账号：${esc(t.appleId)}` : ""}
          </div>
          ${t.note ? `<div class="small" style="margin-top:4px;color:var(--text2)">✎ ${esc(t.note)}</div>` : ""}
        </div>
        <div class="trial-actions">
          ${t.status !== "cancelled" ? `<button type="button" class="btn ghost sm tr-open-sub">${ico("external", 12)} 去 Apple 取消</button>` : ""}
          <a class="btn ghost sm" href="/api/trials/${encodeURIComponent(t.id)}/reminder.ics" download>📅 日历提醒 (.ics)</a>
          <button type="button" class="btn ghost sm tr-mac-rem">${t.reminderAdded ? "✓ 已写 Mac 提醒" : "🔔 写入 Mac 提醒"}</button>
          <button type="button" class="btn ${t.status === "cancelled" ? "ghost" : "soft"} sm tr-toggle">${t.status === "cancelled" ? "恢复待取消" : "✓ 标记已取消"}</button>
          ${t.bundleId ? `<a class="btn ghost sm" href="#/capture/${encodeURIComponent(t.bundleId)}?sub=trial">去录 Pro 态</a>` : ""}
          <button type="button" class="btn subtle sm tr-del" style="color:var(--danger)" title="删除记录">${ico("trash", 13)}</button>
        </div>
      </div>`;
    }).join("") : `<div class="panel empty">
      <div style="font-weight:600;color:var(--text);font-size:15px">${trials.length ? "当前筛选下暂无记录" : "还没有登记任何免费试用"}</div>
      <div class="trial-guide-steps">
        <span><b>1</b> 开通 0 元试用</span>
        <span><b>2</b> 立即点顶部「打开 Apple 订阅管理」关闭自动续订</span>
        <span><b>3</b> 在到期前完成 Pro 全功能录屏</span>
      </div>
      ${!trials.length ? `<div class="empty-actions"><button type="button" class="btn" id="emptyAddTrialBtn">${ico("plus", 14)} 登记第一条免费试用</button></div>` : ""}
    </div>`;

    $("#emptyAddTrialBtn")?.addEventListener("click", () => {
      $("#trialFormBox").classList.remove("hidden");
      $("#trName")?.focus();
    });

    $("#trialList").onclick = async (e) => {
      const card = e.target.closest(".trial-card"); if (!card) return;
      const tid = card.dataset.tid;
      const item = trials.find((x) => x.id === tid); if (!item) return;
      if (e.target.closest(".tr-open-sub")) {
        try { await api("device/open-subscriptions", { method: "POST", body: {} }); toast("已打开 Apple 订阅页，取消完成后记得点击「✓ 标记已取消」"); }
        catch (err) { toast(err.message, true); }
      } else if (e.target.closest(".tr-mac-rem")) {
        const btn = e.target.closest(".tr-mac-rem");
        btn.disabled = true;
        try {
          const r = await api(`trials/${encodeURIComponent(tid)}/mac-reminder`, { method: "POST", body: {} });
          toast(r?.result?.message || "已写入系统提醒");
          renderTrials("", null);
        } catch (err) {
          toast(err.message, true);
          btn.disabled = false;
        }
      } else if (e.target.closest(".tr-toggle")) {
        const nextSt = item.status === "cancelled" ? "active" : "cancelled";
        await api(`trials/${encodeURIComponent(tid)}`, { method: "PATCH", body: { status: nextSt } });
        await refreshTrialBadge();
        toast(nextSt === "cancelled" ? "已标记为已取消续订！" : "已恢复为待取消");
        renderTrials("", null);
      } else if (e.target.closest(".tr-del")) {
        if (!confirm(`删除「${item.appName}」这条试用记录？`)) return;
        await api(`trials/${encodeURIComponent(tid)}`, { method: "DELETE" });
        await refreshTrialBadge();
        renderTrials("", null);
      }
    };
  };

  view.querySelectorAll("[data-tf]").forEach((c) => (c.onclick = () => {
    S.trialsFilter = c.dataset.tf;
    view.querySelectorAll("[data-tf]").forEach((x) => x.classList.toggle("on", x === c));
    drawList();
  }));
  drawList();
}

/* ---------------- 采集台（真机 / 本机 Mac / 主流机型模拟器） ---------------- */
let capTimer = null;
const curDevice = () => S.devices.find((x) => x.udid === S.udid) || null;
const devLabel = (d) => !d ? "未连接" : d.kind === "mac" ? "本机 Mac" : d.kind === "simulator"
  ? `${d.name} · 模拟器` : `${d.name} · ${d.transport === "localNetwork" ? "Wi-Fi" : "USB"}`;
function updateCapAdvSummary() {
  const el = $("#capAdvSummary");
  if (!el) return;
  const k = curDevice()?.kind || "physical";
  const parts = [];
  if (k === "mac") parts.push(S.cap.autoExplore ? "AI 巡航" : "手动体验");
  if (S.cap.launchLang) parts.push(langLabel(S.cap.launchLang));
  if (S.cap.recordVideo) parts.push("录屏");
  if (S.cap.autoTag) parts.push("OCR");
  const sensWord = S.cap.sens <= 0.01 ? "灵敏度高" : S.cap.sens >= 0.05 ? "灵敏度低" : "灵敏度中";
  parts.push(sensWord);
  el.textContent = parts.join(" · ");
}

async function renderCapture(preselect, qParams = null) {
  lastFrames = -1;
  lastCapKey = "";
  lastW2aKey = "";
  const tabFromQuery = qParams?.get("tab");
  if (tabFromQuery === "live" || tabFromQuery === "import" || tabFromQuery === "web2app" || tabFromQuery === "inbox") {
    S.cap.tab = tabFromQuery;
  }
  const webUrlFromQuery = qParams?.get("webUrl");
  if (webUrlFromQuery) S.cap.webUrl = webUrlFromQuery;
  const pairedFromQuery = (qParams?.get("paired") || "").trim();
  const subFromQuery = qParams?.get("sub");
  if (subFromQuery === "free" || subFromQuery === "trial" || subFromQuery === "paid") {
    S.cap.subState = subFromQuery;
    if (!S.cap.sessionName || S.cap.sessionName.startsWith("未订阅态") || S.cap.sessionName.startsWith("已订阅") || S.cap.sessionName.startsWith("已付费") || S.cap.sessionName === "首次启动 / 引导流程") {
      S.cap.sessionName = subFromQuery === "paid"
        ? "已付费态 · 全功能拆解"
        : subFromQuery === "trial"
          ? "已订阅 Pro 态 · 全功能拆解"
          : "未订阅态 · 引导与付费墙";
    }
    if (subFromQuery === "free") S.cap.pairedSessionId = "";
  }
  if (preselect) {
    if (S.cap.selected?.bundleId && S.cap.selected.bundleId !== preselect && !pairedFromQuery) {
      S.cap.pairedSessionId = "";
    }
    S.cap.selected = { bundleId: preselect, name: preselect };
  }
  if (pairedFromQuery) {
    S.cap.pairedSessionId = pairedFromQuery;
  }

  view.innerHTML = `
    <div class="page-head" style="margin-bottom:10px">
      <div><h1>采集台</h1><div class="page-sub">按「未订阅态 → 订阅后」两段式记录 App 关键节点，录完自动在详情页对照拆解</div></div>
    </div>
    <div class="cap-steps-bar">
      <span class="cap-step"><b>①</b> 左侧选 App</span>
      <span class="cap-step-sep">→</span>
      <span class="cap-step"><b>②</b> 录未订阅态（首堵墙 → 关墙测各模块权限与二次弹墙）</span>
      <span class="cap-step-sep">→</span>
      <span class="cap-step"><b>③</b> 开试用后再录已订阅态</span>
      <span class="cap-step-sep">→</span>
      <span class="cap-step"><b>④</b> 详情页自动对照 & 拆解</span>
    </div>
    <div class="capture-layout">
      <div class="panel">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
          <h2 style="margin:0">① 采集源 & App</h2>
          <button type="button" class="btn subtle sm" id="refreshAppsBtn" title="立即重新读取最新已装应用">${ico("refresh", 12)} 刷新</button>
        </div>
        <div class="form-row" style="margin-bottom:10px"><label>采集设备 / 机型</label><select id="devSel"></select></div>
        <div id="simBootBar" class="alert-banner hidden"></div>
        <div class="input-icon" style="width:100%">
          ${ico("search", 14)}
          <input type="search" id="appFilter" placeholder="筛选应用名称 / Bundle ID" value="${esc(S.cap.filter)}">
        </div>
        <div class="mini-pills" id="capListFilter"></div>
        <div id="appList" class="app-list"><div class="muted small" style="padding:12px">读取应用列表…</div></div>
        <details style="margin-top:12px"><summary class="muted small" style="cursor:pointer;font-weight:500">搜 App Store（iOS / Mac 商店入库与下载）</summary>
          <div class="cap-store-box">
            <div class="cap-store-row">
              <select id="storeP" style="width:76px"><option value="ios" ${S.cap.storePlatform === "ios" ? "selected" : ""}>iOS</option><option value="mac" ${S.cap.storePlatform === "mac" ? "selected" : ""}>Mac</option></select>
              <select id="storeC" style="flex:1">${storeCountryOptions().map((co) => `<option value="${esc(co.code)}" ${co.code === S.cap.country ? "selected" : ""}>${esc(co.label)}</option>`).join("")}</select>
              <button class="btn subtle sm" id="capOpenBatchBtn" type="button" title="批量粘贴多个 App 链接 / ID / Bundle ID">批量导入</button>
            </div>
            <div class="cap-store-row">
              <input type="text" id="storeQ" placeholder="关键词、apps.apple.com 链接或 App/Bundle ID">
              <button class="btn ghost sm" id="storeGo" type="button">搜索</button>
            </div>
          </div>
          <div id="storeRes" class="search-results"></div>
        </details>
      </div>

      <div class="panel">
        <div class="cap-head-bar">
          <h2 style="margin:0">② 采集与拆解</h2>
          <div class="segmented" id="capPaneSeg">
            <button type="button" data-pane="live" class="${!["import", "web2app", "inbox"].includes(S.cap.tab) ? "on" : ""}">${ico("smartphone", 13)} 实时采集</button>
            <button type="button" data-pane="import" class="${S.cap.tab === "import" ? "on" : ""}">${ico("upload", 13)} 导入录屏 / 截图</button>
            <button type="button" data-pane="web2app" class="${S.cap.tab === "web2app" ? "on" : ""}">${ico("globe", 13)} Web2App 落地页</button>
            <button type="button" data-pane="inbox" class="${S.cap.tab === "inbox" ? "on" : ""}">${ico("inbox", 13)} 收件箱 & 迁移</button>
          </div>
        </div>

        <div id="macPermBar" class="alert-banner warn hidden"></div>
        <div id="macAxBar" class="alert-banner warn hidden"></div>
        <div id="simTipBar" class="alert-banner hidden"></div>
        <div id="wdaStatusBar" class="alert-banner hidden"></div>

        <div id="selInfo" class="selected-app-bar">
          <span class="sa-dot idle"></span>
          <span class="muted">请先在左侧选择一个目标 App</span>
        </div>
        <div id="capJourneyBoard" class="journey-board hidden"></div>
        <div id="capSessionsBox" class="cap-sessions-box hidden"></div>

        <div id="capLivePane" class="${["import", "web2app", "inbox"].includes(S.cap.tab) ? "hidden" : ""}">
          <div id="capPrepBox" class="cap-prep-box">
            <div id="subStateBox" class="cap-sub-strip">
              <span class="cap-sub-lbl">录制阶段</span>
              <div class="cap-sub-pills">
                <button type="button" class="cap-sub-pill sub-mode-btn ${S.cap.subState === "free" || !S.cap.subState ? "on" : ""}" data-sub="free" title="冷启动、首堵付费墙，以及关墙后的 App 内部模块、免费权限与二次弹墙">🆓 未订阅态</button>
                <button type="button" class="cap-sub-pill sub-mode-btn ${S.cap.subState === "trial" ? "on" : ""}" data-sub="trial" title="解锁 Pro 后的全套核心功能">💎 试用 / Pro 态</button>
                <button type="button" class="cap-sub-pill sub-mode-btn ${S.cap.subState === "paid" ? "on" : ""}" data-sub="paid" title="正式买断 / 持续订阅后体验">💳 已付费态</button>
              </div>
            </div>
            <div id="trialQuickBar" class="alert-banner ${S.cap.subState === "trial" ? "" : "hidden"}">
              <span style="flex:1;min-width:200px">💡 <b>防反薅提醒</b>：开完 0 元试用后请立刻登记台账并去 Apple 订阅页取消续订（Pro 权限仍保留）。</span>
              <div class="perm-actions">
                <a class="btn soft sm" id="capAddTrialLink" href="#/trials">＋ 登记试用</a>
                <button type="button" class="btn ghost sm" id="capAppleSubBtn">Apple 订阅</button>
              </div>
            </div>

            <div id="capModeBox" class="cap-mode-box hidden" style="margin:8px 0 6px">
              <div class="cap-mode-tabs">
                <button type="button" class="cap-mode-btn ${S.cap.autoExplore ? "on" : ""}" data-exp="1">
                  <strong>🤖 全自动巡航采集（默认）</strong>
                  <small>自动跳开屏/内置广告 (×)、允许权限、过引导、关首墙并测模块与二次弹墙</small>
                </button>
                <button type="button" class="cap-mode-btn ${!S.cap.autoExplore ? "on" : ""}" data-exp="0">
                  <strong>👆 手动操作录制</strong>
                  <small>你来点按，自动抓关键帧与同步视频</small>
                </button>
              </div>
            </div>
            <div id="autoExploreOpts" class="auto-opt-box ${S.cap.autoExplore ? "" : "hidden"}" style="margin:0 0 8px">
              <div class="form-row" style="margin-bottom:4px">
                <label>最大全自动步数：<span id="maxStepsV" style="color:var(--text);font-weight:700">${S.cap.maxSteps} 步</span></label>
                <input type="range" id="maxSteps" min="5" max="40" step="1" value="${S.cap.maxSteps}">
              </div>
              <div class="auto-guard">🛡 全自动安全护栏：自动跳广告/允许权限/推进引导/关墙测免费权限；<b>严禁点击广告下载或确认购买</b>，遇系统付款弹窗自动安全拦截。</div>
            </div>

            <details class="adv-disclosure" id="capAdvBox">
              <summary>
                <span>${ico("sliders", 13)} 更多采集选项（名称、语言、录屏与灵敏度）</span>
                <span class="adv-sum-val" id="capAdvSummary">默认配置</span>
                ${ico("chevronRight", 13, "adv-chev")}
              </summary>
              <div class="adv-disclosure-body">
                <div class="cap-form-row-2" style="margin-top:0">
                  <div class="form-row" style="margin:0"><label>流程名称</label><input type="text" id="sessName" value="${esc(S.cap.sessionName)}"></div>
                  <div class="form-row" style="margin:0"><label>App 启动语言版本</label>
                    <select id="launchLang">${S.languages.map((l) => `<option value="${esc(l.id)}" ${l.id === S.cap.launchLang ? "selected" : ""}>${esc(l.name)}</option>`).join("")}</select>
                  </div>
                </div>
                <div id="webUrlRow" class="form-row hidden" style="margin-bottom:0">
                  <label>Web2App 落地页网址（可选，在模拟器 Safari 打开采集）</label>
                  <input type="text" id="webUrl" placeholder="https://example.com/quiz" value="${esc(S.cap.webUrl)}">
                </div>
                <div class="switch-list" style="margin-top:0">
                  ${iosSwitch("launch", S.cap.launch, "开始时自动打开 / 激活目标应用")}
                  <div id="actionTrigRow">${iosSwitch("actionTriggered", S.cap.actionTriggered, "体验官点击触发（仅点击或整页跳转记帧，防付费墙动画刷屏）")}</div>
                  ${iosSwitch("recordVideo", S.cap.recordVideo, "同步录制全流程视频（每阶段支持动效片段循环回放）")}
                  <div id="cropRow">${iosSwitch("cropBezel", S.cap.cropBezel, "自动裁去真机硬件状态黑边")}</div>
                  ${iosSwitch("autoTag", S.cap.autoTag, "自动本地 OCR 识别文字并打基础标签")}
                  ${iosSwitch("allowPermissions", S.cap.allowPermissions, "权限弹窗自动点「允许」（不卡壳，并自动记录弹出时机）")}
                </div>
                <div class="form-row" style="margin-bottom:0"><label>换页灵敏度：<span id="sensV" style="color:var(--text);font-weight:600"></span></label>
                  <input type="range" id="sens" min="0.005" max="0.08" step="0.005" value="${S.cap.sens}">
                </div>
              </div>
            </details>
          </div>

          <div class="cap-cta-bar">
            <button class="btn big" id="startBtn" type="button">${ico("play", 15)} 开始采集</button>
            <button class="btn big danger hidden" id="stopBtn" type="button">${ico("stop", 15)} 停止采集</button>
            <button class="btn big ghost danger-text hidden" id="discardBtn" type="button" title="立即停止并删除本次未录完的流程">${ico("trash", 15)} 停止并丢弃</button>
            <button class="btn big ghost hidden" id="snapBtn" type="button">${ico("camera", 15)} 手动截一张</button>
          </div>
          <div id="cpSnapBar" class="cp-snap-bar hidden"></div>
          <div id="capStatStrip" class="stat-strip inset hidden" style="margin:12px 0">
            <div class="stat-cell"><div class="sl">已保存页面</div><div class="sv lg" id="stFrames">0</div></div>
            <div class="stat-cell"><div class="sl">截图采样</div><div class="sv lg" id="stShots">0</div></div>
            <div class="stat-cell"><div class="sl">运行状态</div><div class="sv" id="stMsg" style="font-size:14px;padding-top:3px">空闲</div></div>
          </div>
          <div id="stErr" class="small" style="color:var(--danger)"></div>
          <div id="liveFlow" class="live-flow"></div>
        </div>

        <div id="capImportPane" class="${S.cap.tab === "import" ? "" : "hidden"}">
          <div class="cap-web-card" style="margin-bottom:12px">
            <div class="cap-form-row-2" style="margin:0">
              <div class="form-row" style="margin:0">
                <label for="capImpName">流程名称</label>
                <input type="text" id="capImpName" value="${esc(S.cap.sessionName)}" placeholder="留空自动按文件名命名">
              </div>
              <div class="form-row" style="margin:0">
                <label for="capImpSubState">订阅状态</label>
                <select id="capImpSubState">
                  <option value="free" ${S.cap.subState === "free" || !S.cap.subState ? "selected" : ""}>🆓 未订阅态 · 引导与付费墙</option>
                  <option value="trial" ${S.cap.subState === "trial" ? "selected" : ""}>💎 已订阅 · 试用态</option>
                  <option value="paid" ${S.cap.subState === "paid" ? "selected" : ""}>💳 已付费态</option>
                </select>
              </div>
            </div>
            <div class="form-row ${S.cap.subState === "free" ? "hidden" : ""}" id="capImpPairedRow" style="margin:0">
              <label for="capImpPairedSel">关联配对的未订阅前置流程（可选）</label>
              <select id="capImpPairedSel">
                <option value="">不显式指定（按最早未订阅流程自动匹配）</option>
              </select>
            </div>
          </div>
          <div class="dropzone" id="capDrop">
            ${ico("upload", 20)}<br>
            <b>拖入手机录屏（<code>.mov</code> / <code>.mp4</code>）或批量截图</b><br>
            <span class="small muted">或点击选择文件 · 自动抽帧去重、关联视频时间点并本地 OCR 打标</span>
          </div>
          <input type="file" id="capFile" multiple accept=".mp4,.mov,.m4v,.png,.jpg,.jpeg,.webp,video/*,image/*" class="hidden">
          <ul class="tips">
            <li>建议先在左侧选中目标 App（若尚未入库会自动从商店抓取基础资料并保存流程）。</li>
            <li>想看<b>完整引导与付费墙</b>：在手机删除重装（点右侧「打开 App Store」重下）后再录制。</li>
          </ul>
        </div>

        <div id="capWebPane" class="${S.cap.tab === "web2app" ? "" : "hidden"}">
          ${S.chromeAvailable ? "" : `<div class="alert-banner warn">未检测到本机 Google Chrome，无法启动 CDP 移动视口采集（请安装 Chrome 至 /Applications/Google Chrome.app）。</div>`}
          <div class="cap-web-card">
            <div class="form-row" style="margin:0">
              <label for="w2aUrl">Web2App 落地页 / Quiz 付费漏斗网址</label>
              <input type="url" id="w2aUrl" placeholder="https://example.com/quiz" value="${esc(S.cap.webUrl)}">
            </div>
            <div class="cap-form-row-2" style="margin:0">
              <div class="form-row" style="margin:0">
                <label for="w2aTargetApp">归属到库内应用（留空则按域名自动新建 Web2App 档案）</label>
                <select id="w2aTargetApp"><option value="">自动新建 / 按域名归档 (web2app.&lt;域名&gt;)</option></select>
              </div>
              <div class="form-row" style="margin:0">
                <label for="w2aSubState">订阅状态</label>
                <select id="w2aSubState">
                  <option value="free" ${S.cap.subState !== "trial" ? "selected" : ""}>🆓 未订阅态 · 落地页与网页付费墙</option>
                  <option value="trial" ${S.cap.subState === "trial" ? "selected" : ""}>💎 已订阅 / 付费后流程</option>
                </select>
              </div>
            </div>
            <div class="form-row" style="margin:0">
              <label for="w2aSessName">流程名称（可选，留空自动按域名命名）</label>
              <input type="text" id="w2aSessName" placeholder="例如：TikTok 投流 Quiz → Stripe 网页付费墙">
            </div>
            <div class="cap-web-actions">
              <button type="button" class="btn big" id="w2aStartBtn">${ico("play", 15)} 启动移动视口录制 (390×844)</button>
              <button type="button" class="btn soft big" id="w2aProbeBtn" title="无头 Chrome 自动抓取首屏并识别支付信号与 App Store 跳转链接">⚡ 3 秒快速抓首屏</button>
              <button type="button" class="btn danger big hidden" id="w2aStopBtn">${ico("stop", 15)} 停止录制</button>
              <button type="button" class="btn ghost danger-text big hidden" id="w2aDiscardBtn" title="立即停止并删除本次未录完的 Web2App 流程">${ico("trash", 15)} 停止并丢弃</button>
              <button type="button" class="btn ghost big hidden" id="w2aSnapBtn">${ico("camera", 15)} 手动补拍</button>
            </div>
          </div>
          <div class="stat-strip inset" style="margin:14px 0">
            <div class="stat-cell"><div class="sl">已采页面</div><div class="sv lg" id="w2aFrames">0</div></div>
            <div class="stat-cell"><div class="sl">轮询采样</div><div class="sv lg" id="w2aShots">0</div></div>
            <div class="stat-cell"><div class="sl">Chrome 采集状态</div><div class="sv" id="w2aMsg" style="font-size:14px;padding-top:3px">空闲</div></div>
          </div>
          <div id="w2aCurUrl" class="small muted ellipsis" style="margin-bottom:6px"></div>
          <div id="w2aErr" class="small" style="color:var(--danger);margin-bottom:8px"></div>
          <div id="w2aLiveFlow" class="live-flow"></div>
          <ul class="tips" style="margin-top:12px">
            <li>「启动移动视口录制」会打开手机尺寸（390×844）的真实 Chrome 窗口，你在窗口里点击 Quiz、填表到 Stripe/Paddle 网页付费墙会自动换页存图，右侧手机框同步预览。</li>
            <li>「3 秒快速抓首屏」无需弹窗即可后台抓图，并自动提取落地页内的 <b>Stripe / Paddle / PayPal</b> 支付信号与 <b>App Store 跳转链接</b>。</li>
          </ul>
        </div>

        <div id="capInboxPane" class="${S.cap.tab === "inbox" ? "" : "hidden"}">
          <div class="cap-web-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
              <div>
                <strong>AirDrop / 录屏监听收件箱 (Watch Folder)</strong>
                <div class="muted small">把 iPhone 录屏直接 AirDrop 或拖入监听目录，随本地服务进程自动识别 App 并抽帧拆解（零系统常驻进程）。</div>
              </div>
              <span class="pill" id="inboxRunPill">检测中…</span>
            </div>
            ${iosSwitch("inboxEnabled", !!S.watchConfig?.enabled, "开启收件箱自动轮询监听（仅 ./appr serve 运行期间有效）")}
            <div class="cap-form-row-2" style="margin:0">
              <div class="form-row" style="margin:0">
                <label for="inboxDir">监听目录路径</label>
                <input type="text" id="inboxDir" value="${esc(S.watchConfig?.dir || "")}" placeholder="默认 data/inbox">
              </div>
              <div class="form-row" style="margin:0">
                <label for="inboxPollSec">轮询间隔（秒）</label>
                <input type="number" id="inboxPollSec" min="2" max="120" value="${esc(S.watchConfig?.pollIntervalSec || 5)}">
              </div>
            </div>
            <div class="cap-web-actions">
              <button type="button" class="btn sm" id="inboxSaveCfgBtn">保存配置</button>
              <button type="button" class="btn soft sm" id="inboxScanBtn">${ico("refresh", 13)} 立即扫描收件箱</button>
              <button type="button" class="btn ghost sm" id="legacyImportBtn">📦 一键迁入旧拆解库 (AppFlowResearch)</button>
            </div>
            <div id="legacyImportRes" class="small muted"></div>
          </div>

          <div style="margin-top:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <strong style="font-size:13.5px">待指派录屏 (<span id="inboxPendingCount">0</span>)</strong>
              <span class="muted small" id="inboxLastScan"></span>
            </div>
            <div id="inboxPendingList" style="display:flex;flex-direction:column;gap:8px"></div>
          </div>

          <div style="margin-top:16px">
            <strong style="font-size:13.5px;display:block;margin-bottom:8px">最近自动入库记录</strong>
            <div id="inboxRecentList" class="small muted"></div>
          </div>
        </div>
      </div>

      <div class="panel phone-col">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px">
          <h2 style="margin:0" id="stageTitle">设备实时画面</h2>
          <span class="muted small" id="stageSub">约 1 秒刷新</span>
        </div>
        <div id="previewStage"></div>
        <div style="display:flex;gap:8px;justify-content:center;margin-top:16px;flex-wrap:wrap">
          <button class="btn ghost sm" id="launchOnly" type="button">${ico("external", 13)} 在设备上打开</button>
          <button class="btn ghost sm" id="openStore" type="button">${ico("smartphone", 13)} 打开 App Store</button>
        </div>
      </div>
    </div>`;

  const renderPreviewFrame = (imgUrl) => {
    const d = curDevice();
    const isMac = d?.kind === "mac";
    const isIpad = d?.kind === "simulator" && (d.name || "").includes("iPad");
    if (isMac) {
      $("#previewStage").innerHTML = `<div class="mac-mockup"><div class="mac-bar"><i></i><i></i><i></i></div>
        <div class="mac-screen" id="phone">${imgUrl ? `<img src="${imgUrl}">` : `<div class="ph">只抓取所选 Mac 应用窗口<br><br><button class="btn ghost sm" id="peek" type="button">${ico("camera", 13)} 截窗口预览</button></div>`}</div></div>`;
    } else {
      $("#previewStage").innerHTML = `<div class="iphone-mockup ${isIpad ? "ipad" : ""}"><div class="iphone-screen" id="phone">
        <div class="dynamic-island"></div>${imgUrl ? `<img src="${imgUrl}">` : `<div class="ph">开始采集后在此显示实时画面<br><br><button class="btn ghost sm" id="peek" type="button">${ico("camera", 13)} 截一张预览</button></div>`}</div></div>`;
    }
    if ($("#peek")) $("#peek").onclick = peek;
  };

  const fillDevSelect = () => {
    const phys = S.devices.filter((d) => d.kind === "physical");
    const macs = S.devices.filter((d) => d.kind === "mac");
    const sims = S.devices.filter((d) => d.kind === "simulator");
    const opt = (d, label) => `<option value="${esc(d.udid)}" ${d.udid === S.udid ? "selected" : ""}>${esc(label)}</option>`;
    $("#devSel").innerHTML = [
      phys.length ? `<optgroup label="iPhone 真机">${phys.map((d) => opt(d, `${d.name}（${d.connected ? (d.transport === "localNetwork" ? "Wi-Fi" : "USB") : "未连接"}）`)).join("")}</optgroup>` : "",
      macs.length ? `<optgroup label="本机 Mac（App Store 下载 & 窗口）">${macs.map((d) => opt(d, d.name)).join("")}</optgroup>` : "",
      sims.length ? `<optgroup label="Xcode 主流机型模拟器">${sims.map((d) => opt(d, `${d.name}（${d.runtime} · ${d.connected ? "已开机" : "未开机"}）`)).join("")}</optgroup>` : "",
    ].join("") || `<option>未发现设备</option>`;
  };

  const syncExploreUI = () => {
    const k = curDevice()?.kind || "physical";
    const supportsAuto = (k === "mac" || k === "physical");
    const isAutoMode = supportsAuto && S.cap.autoExplore;
    $$("#capModeBox .cap-mode-btn").forEach((b) => b.classList.toggle("on", (b.dataset.exp === "1") === S.cap.autoExplore));
    $$("#subStateBox .sub-mode-btn").forEach((b) => b.classList.toggle("on", b.dataset.sub === S.cap.subState));
    $("#trialQuickBar")?.classList.toggle("hidden", S.cap.subState !== "trial");
    const addLink = $("#capAddTrialLink");
    if (addLink) addLink.href = S.cap.selected?.bundleId ? `#/trials?add=${encodeURIComponent(S.cap.selected.bundleId)}` : "#/trials";
    if ($("#capImpSubState")) $("#capImpSubState").value = S.cap.subState || "free";
    if ($("#capImpName") && document.activeElement !== $("#capImpName")) $("#capImpName").value = S.cap.sessionName;
    if ($("#sessName") && document.activeElement !== $("#sessName")) $("#sessName").value = S.cap.sessionName;
    $("#capImpPairedRow")?.classList.toggle("hidden", S.cap.subState === "free");
    $("#autoExploreOpts")?.classList.toggle("hidden", !isAutoMode);
    $("#actionTrigRow")?.classList.toggle("hidden", k !== "mac" || isAutoMode);
    if ($("#startBtn")) {
      $("#startBtn").innerHTML = ico("play", 15) + (isAutoMode ? (k === "physical" ? " 🤖 启动真机 WDA 自动巡航" : " 🤖 启动 AI 自动巡航") : " 开始采集");
    }
    updateCapAdvSummary();
    renderCapJourneyBoard();
  };

  const refreshWdaBar = async (d) => {
    const bar = $("#wdaStatusBar");
    if (!bar) return;
    if (!d || d.kind !== "physical") { bar.classList.add("hidden"); return; }
    try {
      const wst = await api("device/wda-status");
      bar.classList.remove("hidden");
      bar.classList.toggle("warn", !wst.connected);
      if (wst.connected) {
        bar.innerHTML = `
          <div style="flex:1;min-width:200px">
            <b>🟢 真机 WebDriverAgent 已就绪</b> · 100% 真机原比例，AI 自动巡航全程在 iPhone 上运行，<b>零干扰 Mac 键鼠</b>。
          </div>
          <div class="perm-actions">
            <button type="button" class="btn ghost sm" id="wdaRecheckBtn">重新检测</button>
          </div>`;
      } else {
        bar.innerHTML = `
          <div style="flex:1;min-width:220px">
            <b>📱 真机全自动巡航需连接 WebDriverAgent（8100 端口未就绪）</b><br>
            <span class="small">手动采集可直接使用；如需全自动无人值守巡航，先在 Xcode 启动手机上的 <code>WebDriverAgentRunner</code>，再点右侧转发端口。</span>
            <details style="margin-top:6px">
              <summary class="small" style="cursor:pointer;font-weight:600">📖 首次 Xcode 签名 4 步清单（约 10 分钟，不越狱）</summary>
              <ol class="small" style="margin:6px 0 0 18px;line-height:1.65">
                <li>iPhone 开启：设置 → 隐私与安全性 → 开发者模式；设置 → 开发者 → Enable UI Automation。</li>
                <li>终端拉取：<code>git clone https://github.com/appium/WebDriverAgent ~/WDA</code> 并打开 <code>WebDriverAgent.xcodeproj</code>。</li>
                <li>在 <b>WebDriverAgentLib</b> 与 <b>WebDriverAgentRunner</b> 的 Signing &amp; Capabilities 选你的 Apple Team（免费账号需改一下 Bundle ID）。</li>
                <li>Scheme 选 <b>WebDriverAgentRunner</b> + 你的 iPhone，按 <b>⌘U</b> 运行后点右侧「一键转发 8100 端口」。</li>
              </ol>
            </details>
          </div>
          <div class="perm-actions">
            <button type="button" class="btn ghost sm" id="wdaRecheckBtn">重新检测</button>
            <button type="button" class="btn sm" id="wdaForwardBtn">🔌 一键转发 8100 端口</button>
          </div>`;
      }
      $("#wdaRecheckBtn", bar)?.addEventListener("click", () => refreshWdaBar(d));
      $("#wdaForwardBtn", bar)?.addEventListener("click", async () => {
        const btn = $("#wdaForwardBtn", bar);
        if (btn) { btn.disabled = true; btn.textContent = "正在转发…"; }
        try {
          const res = await api("device/wda-forward", { method: "POST", body: { udid: d.udid } });
          toast(res.message || (res.connected ? "WDA 端口转发成功" : "未检测到手机端 WDA"), !res.connected);
        } catch (err) { toast(err.message, true); }
        await refreshWdaBar(d);
      });
    } catch { bar.classList.add("hidden"); }
  };

  const syncModeUI = async (resetPreview = true) => {
    const d = curDevice();
    const k = d?.kind || "physical";
    $("#cropRow").classList.toggle("hidden", k !== "physical");
    $("#capModeBox").classList.toggle("hidden", k !== "mac" && k !== "physical");
    $("#webUrlRow").classList.toggle("hidden", k !== "simulator");
    syncExploreUI();
    $("#stageTitle").textContent = k === "mac" ? "应用窗口实时画面" : k === "simulator" ? `${d.name} 模拟器` : "手机实时画面";
    $("#launchOnly").innerHTML = ico("external", 13) + (k === "mac" ? " 在 Mac 打开" : k === "simulator" ? " 在模拟器打开" : " 在手机上打开");
    $("#openStore").innerHTML = ico("smartphone", 13) + (k === "mac" ? " Mac App Store 下载" : k === "simulator" ? " 模拟器打开网址" : " 打开 App Store");
    if (resetPreview || !$("#phone")) renderPreviewFrame(null);

    const simBoot = $("#simBootBar"), simTip = $("#simTipBar"), macPerm = $("#macPermBar"), macAx = $("#macAxBar"), wdaBar = $("#wdaStatusBar");
    simBoot.classList.add("hidden");
    simTip.classList.add("hidden");
    macPerm.classList.add("hidden");
    macAx.classList.add("hidden");
    wdaBar?.classList.add("hidden");
    if (k === "physical") { refreshWdaBar(d); }

    if (k === "simulator") {
      simTip.classList.remove("hidden");
      simTip.innerHTML = `<span><b>Xcode 主流机型模拟器：</b>适合录制自研包或按主流机型分辨率拆解 Web2App 落地页。</span>`;
      if (!d.connected) {
        simBoot.classList.remove("hidden");
        simBoot.innerHTML = `<span>${esc(d.name)} 尚未开机</span><button type="button" class="btn sm" id="bootSimBtn">${ico("play", 12)} 一键开机</button>`;
        $("#bootSimBtn").onclick = async () => {
          $("#bootSimBtn").disabled = true; $("#bootSimBtn").textContent = "开机中…";
          try {
            await api("device/boot", { method: "POST", body: { udid: d.udid } });
            toast(`${d.name} 已启动`);
            await loadDevices(true);
            fillDevSelect();
            await syncModeUI();
            loadPhoneApps(true);
          } catch (e) { toast(e.message, true); $("#bootSimBtn").disabled = false; $("#bootSimBtn").textContent = "一键开机"; }
        };
      }
    } else if (k === "mac") {
      try {
        const perm = await api("device/mac-permission");
        const hostApp = perm.hostApp || "当前终端";
        const isTerm = /Terminal|终端|iTerm|Warp/i.test(hostApp);
        if (!perm.granted) {
          macPerm.classList.remove("hidden");
          macPerm.innerHTML = isTerm ? `
            <div style="flex:1;min-width:220px">
              <b>「${esc(hostApp)}」尚未开启 macOS 窗口录屏权限</b><br>
              <span>点击右侧<b>「弹窗申请」</b>把「终端」加入系统列表，打开开关后重新双击 <code>启动拆解库.command</code> 即可生效。</span>
            </div>
            <div class="perm-actions">
              <button type="button" class="btn ghost sm" id="openPermSysBtn">打开系统设置</button>
              <button type="button" class="btn soft sm" id="recheckPermBtn">重新检测</button>
              <button type="button" class="btn sm" id="reqPermBtn">弹窗申请</button>
            </div>` : `
            <div style="flex:1;min-width:220px">
              <b>「${esc(hostApp)}」尚未获得生效的 macOS 窗口录屏权限</b><br>
              <span>macOS 禁止脚本静默加权限；推荐点右侧<b>「改用系统终端重启」</b>，给系统自带「终端」授权一次即可永久生效（编辑器升级后也不会失效）。</span>
            </div>
            <div class="perm-actions">
              <button type="button" class="btn ghost sm" id="openPermSysBtn">打开系统设置</button>
              <button type="button" class="btn soft sm" id="recheckPermBtn">重新检测</button>
              <button type="button" class="btn ghost sm" id="reqPermBtn">弹窗申请</button>
              <button type="button" class="btn sm" id="relaunchTermBtn">改用系统终端重启</button>
            </div>`;
          $("#openPermSysBtn").onclick = async () => {
            try { await api("device/open-screen-capture-settings", { method: "POST", body: {} }); toast("已打开「录屏与系统音频录音」设置面板"); }
            catch (e) { toast(e.message, true); }
          };
          $("#recheckPermBtn").onclick = async () => {
            const res = await api("device/mac-permission");
            if (res.granted) { macPerm.classList.add("hidden"); toast("录屏权限已生效，可以开始截取应用窗口！"); }
            else toast(isTerm ? `「${hostApp}」仍未检测到生效权限：若刚打开开关，请退出并重新双击 启动拆解库.command` : `当前进程仍未检测到生效权限（可点「改用系统终端重启」）`, true);
          };
          $("#reqPermBtn").onclick = async () => {
            const res = await api("device/mac-permission", { method: "POST", body: {} });
            if (res.granted) { macPerm.classList.add("hidden"); toast("已获得录屏权限"); }
            else toast(isTerm ? "请在系统弹出的「录屏与系统录音」中打开「终端」开关，随后重新双击 启动拆解库.command" : `已触发系统权限登记；若列表未出现「${hostApp}」，推荐点「改用系统终端重启」`);
          };
          $("#relaunchTermBtn")?.addEventListener("click", async () => {
            const btn = $("#relaunchTermBtn");
            btn.disabled = true; btn.textContent = "正在拉起终端…";
            try {
              await api("device/relaunch-in-terminal", { method: "POST", body: {} });
              toast("已唤起系统「终端」接管服务，请稍候自动刷新（约 2 秒）…");
              setTimeout(() => location.reload(), 2200);
            } catch (e) {
              toast(e.message, true);
              btn.disabled = false; btn.textContent = "改用系统终端重启";
            }
          });
        }
        if (S.cap.autoExplore && perm.axGranted === false) {
          macAx.classList.remove("hidden");
          macAx.innerHTML = `
            <div style="flex:1;min-width:220px">
              <b>「AI 自动点击巡航」需要「${esc(hostApp)}」的辅助功能权限</b><br>
              <span>用于向目标 App 发送安全点击与读取界面按钮树（手动体验官模式无需此权限）。</span>
            </div>
            <div class="perm-actions">
              <button type="button" class="btn ghost sm" id="openAxSysBtn">打开辅助功能</button>
              <button type="button" class="btn soft sm" id="recheckAxBtn">重新检测</button>
              <button type="button" class="btn sm" id="reqAxBtn">弹窗申请</button>
            </div>`;
          $("#openAxSysBtn").onclick = async () => {
            try { await api("device/open-accessibility-settings", { method: "POST", body: {} }); toast("已打开「辅助功能」设置面板"); }
            catch (e) { toast(e.message, true); }
          };
          $("#recheckAxBtn").onclick = async () => {
            const res = await api("device/mac-permission");
            if (res.axGranted) { macAx.classList.add("hidden"); toast("辅助功能权限已开启，可立即启动 AI 自动巡航！"); }
            else toast("尚未检测到辅助功能权限：勾选后一般立即生效，再点一次检测即可", true);
          };
          $("#reqAxBtn").onclick = async () => {
            const res = await api("device/mac-ax-permission", { method: "POST", body: {} });
            if (res.axGranted) { macAx.classList.add("hidden"); toast("辅助功能权限已开启！"); }
            else toast("请在弹出的「辅助功能」设置中勾选「" + hostApp + "」后点重新检测");
          };
        }
      } catch {}
    }
  };

  await loadDevices();
  fillDevSelect();
  await syncModeUI();

  $$("#capPaneSeg button").forEach((b) => (b.onclick = () => {
    S.cap.tab = b.dataset.pane;
    $$("#capPaneSeg button").forEach((x) => x.classList.toggle("on", x === b));
    $("#capLivePane").classList.toggle("hidden", S.cap.tab !== "live");
    $("#capImportPane").classList.toggle("hidden", S.cap.tab !== "import");
    $("#capWebPane").classList.toggle("hidden", S.cap.tab !== "web2app");
    $("#capInboxPane")?.classList.toggle("hidden", S.cap.tab !== "inbox");
    if (S.cap.tab === "inbox") loadInboxStatus();
  }));

  async function loadInboxStatus() {
    try {
      const [st, appsRes] = await Promise.all([
        api("inbox"),
        S.appsCache.length ? Promise.resolve({ apps: S.appsCache }) : api("apps").catch(() => ({ apps: [] })),
      ]);
      if (appsRes?.apps) S.appsCache = appsRes.apps;
      S.watchConfig = st.config || {};
      if ($("#inboxEnabled")) $("#inboxEnabled").checked = !!S.watchConfig.enabled;
      if ($("#inboxDir")) $("#inboxDir").value = S.watchConfig.dir || "";
      if ($("#inboxPollSec")) $("#inboxPollSec").value = S.watchConfig.pollIntervalSec || 5;
      const pill = $("#inboxRunPill");
      if (pill) {
        pill.className = "pill " + (st.running ? "ok" : "");
        pill.textContent = st.running ? "监听中" : (S.watchConfig.enabled ? "等待扫描" : "未开启自动监听");
      }
      if ($("#inboxLastScan")) $("#inboxLastScan").textContent = st.lastScanAt ? `上次扫描：${st.lastScanAt.slice(0, 16).replace("T", " ")}` : "";
      const pend = st.pending || [];
      if ($("#inboxPendingCount")) $("#inboxPendingCount").textContent = String(pend.length);
      const apps = S.appsCache || [];
      const opts = `<option value="">选择目标 App…</option>` + apps.map((a) => `<option value="${esc(a.bundleId)}">${esc(a.name)} (${esc(a.bundleId)})</option>`).join("");
      const subLabels = { free: "未订阅态", trial: "试用态", paid: "已付费态" };
      if ($("#inboxPendingList")) {
        $("#inboxPendingList").innerHTML = pend.length ? pend.map((it) => {
          const infSub = it.suggestedSubState || "free";
          return `
          <div class="pend-card" data-pend-id="${esc(it.id)}">
            ${it.thumbUrl ? `<img src="${esc(it.thumbUrl)}" alt="">` : ""}
            <div style="flex:1;min-width:0">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                <span style="font-weight:600;font-size:13px" class="ellipsis">${esc(it.filename)}</span>
                ${it.suggestedSubState ? `<span class="badge ${infSub === "trial" || infSub === "paid" ? "accent" : ""}">识别为：${esc(subLabels[infSub] || infSub)}</span>` : ""}
              </div>
              <div class="muted small ellipsis">${esc(it.ocrSample || "无 OCR 摘要")}</div>
              <div style="display:flex;gap:6px;margin-top:6px;align-items:center;flex-wrap:wrap">
                <select class="pend-app-sel" style="flex:1;min-width:160px">${opts}</select>
                <select class="pend-sub-sel" style="width:136px">
                  <option value="free" ${infSub === "free" ? "selected" : ""}>🆓 未订阅态</option>
                  <option value="trial" ${infSub === "trial" ? "selected" : ""}>💎 试用态</option>
                  <option value="paid" ${infSub === "paid" ? "selected" : ""}>💳 已付费态</option>
                </select>
                <button type="button" class="btn sm pend-assign-btn">指派并拆解</button>
              </div>
            </div>
          </div>`;
        }).join("") : `<div class="muted small">收件箱暂无待指派录屏</div>`;
        $$(".pend-card", $("#inboxPendingList")).forEach((card) => {
          const item = pend.find((x) => x.id === card.dataset.pendId);
          const sel = $(".pend-app-sel", card);
          const subSel = $(".pend-sub-sel", card);
          if (sel && item?.suggestedBundleIds?.[0]) sel.value = item.suggestedBundleIds[0];
          $(".pend-assign-btn", card).onclick = async () => {
            const bid = sel?.value || "";
            if (!bid) return toast("请先选择目标 App", true);
            const btn = $(".pend-assign-btn", card);
            btn.disabled = true; btn.textContent = "拆解中…";
            try {
              await api(`inbox/${encodeURIComponent(item.id)}/assign`, {
                method: "POST", body: { bundleId: bid, subState: subSel?.value || "free" },
              });
              toast("指派拆解完成！");
              await loadInboxStatus();
            } catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = "指派并拆解"; }
          };
        });
      }
      const rec = st.recentProcessed || [];
      if ($("#inboxRecentList")) {
        $("#inboxRecentList").innerHTML = rec.length
          ? rec.slice(0, 8).map((r) => `<div>• <code>${esc(r.bundleId)}</code> · ${esc(r.file)} <span class="muted">(${esc((r.at || "").slice(0, 16).replace("T", " "))})</span></div>`).join("")
          : "暂无最近自动入库记录";
      }
    } catch (e) { toast(e.message, true); }
  }
  if (S.cap.tab === "inbox") loadInboxStatus();
  $("#inboxSaveCfgBtn")?.addEventListener("click", async () => {
    try {
      const res = await api("inbox/config", {
        method: "PATCH",
        body: {
          enabled: !!$("#inboxEnabled")?.checked,
          dir: ($("#inboxDir")?.value || "").trim(),
          pollIntervalSec: +($("#inboxPollSec")?.value || 5),
        },
      });
      S.watchConfig = res.config || {};
      toast("收件箱配置已保存");
      await loadInboxStatus();
    } catch (e) { toast(e.message, true); }
  });
  $("#inboxScanBtn")?.addEventListener("click", async () => {
    const btn = $("#inboxScanBtn");
    btn.disabled = true;
    try {
      const res = await api("inbox/scan", { method: "POST", body: {} });
      const sc = res.scan || {};
      toast(`扫描完成：入库 ${(sc.imported || []).length} 个，待指派 ${(sc.pendingAdded || []).length} 个`);
      await loadInboxStatus();
    } catch (e) { toast(e.message, true); }
    btn.disabled = false;
  });
  $("#legacyImportBtn")?.addEventListener("click", async () => {
    const btn = $("#legacyImportBtn");
    btn.disabled = true; btn.textContent = "迁入并提取 OCR 坐标中…";
    try {
      const rep = await api("legacy/import", { method: "POST", body: { ocrBoxes: true } });
      if ($("#legacyImportRes")) {
        $("#legacyImportRes").textContent = `旧库共 ${rep.totalStudies} 条：本次新迁入 ${rep.imported} 条（${rep.importedFrames} 帧），已跳过幂等重复 ${rep.skipped} 条，新建应用 ${rep.appsCreated} 个。`;
      }
      toast(`旧库迁移完成：新迁 ${rep.imported} 条 / 跳过 ${rep.skipped} 条`);
      api("apps").then((r) => { S.appsCache = r.apps || []; }).catch(() => {});
    } catch (e) { toast(e.message, true); }
    btn.disabled = false; btn.textContent = "📦 一键迁入旧拆解库 (AppFlowResearch)";
  });

  const fillW2aTargets = () => {
    const sel = $("#w2aTargetApp");
    if (!sel) return;
    const prev = sel.value || (S.cap.selected?.bundleId || "");
    const list = S.appsCache || [];
    sel.innerHTML = `<option value="">自动新建 / 按域名归档 (web2app.&lt;域名&gt;)</option>` + list.map((a) =>
      `<option value="${esc(a.bundleId)}">${esc(a.name)} (${esc(a.bundleId)})</option>`).join("");
    if (prev && list.some((a) => a.bundleId === prev)) sel.value = prev;
  };
  fillW2aTargets();
  if (!S.appsCache.length) {
    api("apps").then((r) => { S.appsCache = r.apps || []; fillW2aTargets(); }).catch(() => {});
  }
  $("#w2aUrl").oninput = (e) => { S.cap.webUrl = e.target.value; };
  $("#w2aStartBtn").onclick = async () => {
    const u = ($("#w2aUrl").value || "").trim();
    if (!u) return toast("请输入要采集的 Web2App 落地页网址", true);
    S.cap.webUrl = u;
    $("#w2aStartBtn").disabled = true;
    try {
      await api("web2app/start", {
        method: "POST",
        body: {
          url: u,
          bundleId: $("#w2aTargetApp")?.value || "",
          sessionName: ($("#w2aSessName")?.value || "").trim(),
          subState: $("#w2aSubState")?.value || "free",
          sensitivity: S.cap.sens,
        },
      });
      toast("已启动 Chrome 390×844 移动视口窗口，请在弹出的网页中操作体验");
    } catch (e) { toast(e.message, true); }
    $("#w2aStartBtn").disabled = false;
    pollCapture();
  };
  $("#w2aProbeBtn").onclick = async () => {
    const u = ($("#w2aUrl").value || "").trim();
    if (!u) return toast("请输入要抓取的 Web2App 网址", true);
    S.cap.webUrl = u;
    const btn = $("#w2aProbeBtn");
    btn.disabled = true;
    btn.textContent = "抓取分析中…";
    try {
      const res = await api("web2app/probe", {
        method: "POST",
        body: {
          url: u,
          bundleId: $("#w2aTargetApp")?.value || "",
          sessionName: ($("#w2aSessName")?.value || "").trim(),
          subState: $("#w2aSubState")?.value || "free",
        },
      });
      const bid = res.app?.bundleId || "";
      const sess = res.session || {};
      const wm = res.webMeta || {};
      const hints = [...(wm.paymentHints || []), ...(wm.appStoreLinks?.length ? [`${wm.appStoreLinks.length}条 App Store 跳转`] : [])].join(" · ");
      toast(`抓取完成！保存了 ${(sess.frames || []).length} 页${hints ? "（" + hints + "）" : ""}`);
      if ($("#w2aLiveFlow")) {
        $("#w2aLiveFlow").innerHTML = (sess.frames || []).map((f) => `<img src="${esc(f.thumbUrl)}">`).join("")
          + (bid ? `<a class="btn" style="grid-column:1/-1;justify-content:center" href="#/app/${encodeURIComponent(bid)}">查看 Web2App 流程与线索 →</a>` : "");
      }
      api("apps").then((r) => { S.appsCache = r.apps || []; fillW2aTargets(); }).catch(() => {});
    } catch (e) { toast(e.message, true); }
    btn.disabled = false;
    btn.textContent = "⚡ 3 秒快速抓首屏";
  };
  $("#w2aStopBtn").onclick = async () => {
    try { await api("web2app/stop", { method: "POST" }); toast("Web2App 录制已停止，请到应用详情查看"); }
    catch (e) { toast(e.message, true); }
    pollCapture();
  };
  $("#w2aDiscardBtn").onclick = async () => {
    if (!confirm("确定立即停止并删除本次未录完的 Web2App 流程？已采截图将一并清空。")) return;
    try {
      $("#w2aDiscardBtn").disabled = true;
      await api("web2app/stop", { method: "POST", body: { discard: true } });
      lastW2aKey = "";
      if ($("#w2aLiveFlow")) $("#w2aLiveFlow").innerHTML = "";
      if (S.cap.selected?.bundleId) loadCapSessions(S.cap.selected.bundleId);
      toast("已停止并丢弃本次 Web2App 录制");
    } catch (e) { toast(e.message, true); }
    if ($("#w2aDiscardBtn")) $("#w2aDiscardBtn").disabled = false;
    pollCapture();
  };
  $("#w2aSnapBtn").onclick = () => api("web2app/snap", { method: "POST" }).then(() => toast("已补拍当前网页视口")).catch((e) => toast(e.message, true));

  $("#devSel").onchange = async (e) => {
    S.udid = localStorage.udid = e.target.value;
    S.cap.selected = null;
    S.cap.listFilter = "all";
    $("#selInfo").innerHTML = `<span class="sa-dot idle"></span><span class="muted">请先在左侧选择一个目标 App</span>`;
    await syncModeUI();
    loadPhoneApps(true);
    const d = curDevice();
    if (d) {
      const pill = $("#devPill");
      pill.className = "pill pill-link" + (d.connected ? " ok" : "");
      pill.textContent = devLabel(d);
    }
  };
  $("#refreshAppsBtn").onclick = () => { toast("正在读取最新已装应用…"); loadPhoneApps(true); };

  const sensLabel = () => {
    $("#sensV").textContent = S.cap.sens <= 0.01 ? "高（细微变化也截）" : S.cap.sens >= 0.05 ? "低（只截大幅换页）" : "中";
    updateCapAdvSummary();
  };
  $("#sens").oninput = (e) => { S.cap.sens = +e.target.value; sensLabel(); }; sensLabel();
  $("#maxSteps").oninput = (e) => { S.cap.maxSteps = +e.target.value; $("#maxStepsV").textContent = `${S.cap.maxSteps} 步`; };
  $$("#capModeBox .cap-mode-btn").forEach((b) => (b.onclick = async () => {
    S.cap.autoExplore = b.dataset.exp === "1";
    await syncModeUI(false);
  }));
  const applySubStateChoice = (nextSub) => {
    S.cap.subState = nextSub;
    if (S.cap.subState === "free") S.cap.pairedSessionId = "";
    if (!S.cap.sessionName || S.cap.sessionName.startsWith("未订阅态") || S.cap.sessionName.startsWith("已订阅") || S.cap.sessionName.startsWith("已付费") || S.cap.sessionName === "首次启动 / 引导流程") {
      S.cap.sessionName = S.cap.subState === "paid"
        ? "已付费态 · 全功能拆解"
        : S.cap.subState === "trial"
          ? "已订阅 Pro 态 · 全功能拆解"
          : "未订阅态 · 引导与付费墙";
    }
    syncExploreUI();
  };
  $$("#subStateBox .sub-mode-btn").forEach((b) => (b.onclick = () => applySubStateChoice(b.dataset.sub)));
  $("#capImpSubState")?.addEventListener("change", (e) => applySubStateChoice(e.target.value));
  $("#capImpName")?.addEventListener("input", (e) => {
    S.cap.sessionName = e.target.value;
    if ($("#sessName")) $("#sessName").value = e.target.value;
  });
  $("#capImpPairedSel")?.addEventListener("change", (e) => {
    S.cap.pairedSessionId = e.target.value || "";
  });
  $("#capAppleSubBtn").onclick = async () => {
    try { await api("device/open-subscriptions", { method: "POST", body: {} }); toast("已打开 Apple 订阅管理页"); }
    catch (e) { toast(e.message, true); }
  };
  $("#sessName").oninput = (e) => {
    S.cap.sessionName = e.target.value;
    if ($("#capImpName")) $("#capImpName").value = e.target.value;
  };
  $("#webUrl").oninput = (e) => (S.cap.webUrl = e.target.value);
  $("#launch").onchange = (e) => { S.cap.launch = e.target.checked; updateCapAdvSummary(); };
  $("#actionTriggered").onchange = (e) => { S.cap.actionTriggered = e.target.checked; updateCapAdvSummary(); };
  $("#recordVideo").onchange = (e) => { S.cap.recordVideo = e.target.checked; updateCapAdvSummary(); };
  $("#cropBezel").onchange = (e) => { S.cap.cropBezel = e.target.checked; updateCapAdvSummary(); };
  $("#autoTag").onchange = (e) => { S.cap.autoTag = e.target.checked; updateCapAdvSummary(); };
  $("#allowPermissions").onchange = (e) => { S.cap.allowPermissions = e.target.checked; updateCapAdvSummary(); };
  $("#storeC").onchange = (e) => (S.cap.country = e.target.value);
  $("#storeP").onchange = (e) => (S.cap.storePlatform = e.target.value);
  $("#launchLang").onchange = (e) => (S.cap.launchLang = e.target.value);
  $("#appFilter").oninput = (e) => { S.cap.filter = e.target.value; drawPhoneApps(); };
  $("#capListFilter").onclick = (e) => {
    const p = e.target.closest(".mini-pill[data-lf]");
    if (!p) return;
    S.cap.listFilter = p.dataset.lf;
    drawPhoneApps();
  };
  $("#appList").onclick = (e) => {
    const r = e.target.closest(".app-row");
    if (r) {
      const found = S.cap.apps.find((x) => x.bundleId === r.dataset.bid);
      selectApp(found || { bundleId: r.dataset.bid, name: r.dataset.name, platform: r.dataset.plat || "ios" });
    }
  };

  const resolveWeb2App = () => {
    const u = ($("#webUrl")?.value || "").trim();
    if (!u) return null;
    try {
      const parsed = new URL(u.startsWith("http") ? u : "https://" + u);
      return { bundleId: "web2app." + parsed.hostname, name: "Web2App · " + parsed.hostname, url: parsed.href, platform: "web" };
    } catch { return null; }
  };

  $("#startBtn").onclick = async () => {
    const d = curDevice();
    if (!d) return toast("没有可用采集设备", true);
    let target = S.cap.selected;
    const webTarget = d.kind === "simulator" ? resolveWeb2App() : null;
    if (!target && webTarget) target = webTarget;
    if (!target) return toast("请先在左侧选择一个 App（或填写 Web2App 网址）", true);
    try {
      $("#startBtn").disabled = true;
      await api("capture/start", {
        method: "POST",
        body: {
          bundleId: target.bundleId, name: target.name, platform: target.platform || "ios",
          udid: d.udid, deviceKind: d.kind,
          deviceName: d.kind === "simulator" ? `${d.name}（模拟器）` : d.name,
          sessionName: S.cap.sessionName, launch: S.cap.launch, sensitivity: S.cap.sens,
          cropBezel: S.cap.cropBezel, autoTag: S.cap.autoTag,
          actionTriggered: S.cap.actionTriggered, recordVideo: S.cap.recordVideo,
          allowPermissions: S.cap.allowPermissions,
          autoExplore: (d.kind === "mac" || d.kind === "physical") && S.cap.autoExplore, maxSteps: S.cap.maxSteps,
          subState: S.cap.subState || "free",
          pairedSessionId: S.cap.subState !== "free" ? (S.cap.pairedSessionId || "") : "",
          country: S.cap.country, url: webTarget?.url || null, language: S.cap.launchLang || "",
        },
      });
      toast(d.kind === "physical" && S.cap.autoExplore ? "🤖 真机 WDA 自动巡航已启动，Mac 键鼠完全不受干扰" : (d.kind === "mac" && S.cap.autoExplore ? "🤖 AI 体验官已出发自动巡航，请勿干扰鼠标键盘" : "开始采集，请操作目标应用"));
    } catch (e) { toast(e.message, true); }
    $("#startBtn").disabled = false; pollCapture();
  };
  $("#stopBtn").onclick = async () => { await api("capture/stop", { method: "POST" }); pollCapture(); toast("已停止，可到 App 详情页查看与标注"); };
  $("#discardBtn").onclick = async () => {
    if (!confirm("确定立即停止并删除本次未录完的流程？已采截图将一并清空。")) return;
    try {
      $("#discardBtn").disabled = true;
      const bid = S.cap.selected?.bundleId;
      await api("capture/stop", { method: "POST", body: { discard: true } });
      lastCapKey = "";
      if ($("#liveFlow")) $("#liveFlow").innerHTML = "";
      if (bid) { loadCapJourney(bid); loadCapSessions(bid); }
      toast("已停止并丢弃本次未完成录制");
    } catch (e) { toast(e.message, true); }
    if ($("#discardBtn")) $("#discardBtn").disabled = false;
    pollCapture();
  };
  $("#snapBtn").onclick = () => api("capture/snap", { method: "POST" }).then(() => toast("已截取"));
  $("#launchOnly").onclick = async () => {
    const d = curDevice();
    if (!d || !S.cap.selected) return toast("请先选择 App", true);
    try {
      await api("device/launch", {
        method: "POST",
        body: { udid: d.udid, kind: d.kind, bundleId: S.cap.selected.bundleId, language: S.cap.launchLang || "" },
      });
      toast(S.cap.launchLang ? `已按「${langLabel(S.cap.launchLang)}」启动` : "已打开");
    } catch (e) { toast(e.message, true); }
  };
  $("#openStore").onclick = async () => {
    const d = curDevice();
    if (d?.kind === "simulator") {
      const u = ($("#webUrl")?.value || "").trim() || prompt("输入要在模拟器 Safari 打开的落地页网址：", "https://");
      if (!u) return;
      try {
        await api("device/boot", { method: "POST", body: { udid: d.udid } });
        await api("device/open-url", { method: "POST", body: { udid: d.udid, url: u } });
        toast("已在模拟器 Safari 打开");
      } catch (e) { toast(e.message, true); }
      return;
    }
    if (!S.cap.selected) return toast("请先选择 App", true);
    try {
      let { app } = await api("apps/" + encodeURIComponent(S.cap.selected.bundleId)).catch(() => ({}));
      if (!app) app = (await api("apps", { method: "POST", body: { bundleId: S.cap.selected.bundleId, name: S.cap.selected.name } })).app;
      if (!app.trackId) return toast("App Store 中找不到该 App", true);
      await api("device/appstore", { method: "POST", body: { udid: d?.udid || "local-mac", kind: d?.kind, trackId: app.trackId } });
      toast(d?.kind === "mac" ? "已打开 Mac App Store 下载页" : "已在手机上打开 App Store");
    } catch (e) { toast(e.message, true); }
  };
  $("#storeGo").onclick = storeSearch;
  $("#storeQ").onkeydown = (e) => { if (e.key === "Enter") storeSearch(); };
  $("#capOpenBatchBtn")?.addEventListener("click", () => openStoreAddModal("batch", "", () => loadPhoneApps(true)));

  const capDrop = $("#capDrop"), capFile = $("#capFile");
  const doUpload = async (files) => {
    if (!S.cap.selected) return toast("请先在左侧选择或搜索入库一个 App", true);
    const impName = ($("#capImpName")?.value || S.cap.sessionName || "").trim();
    const impSub = ($("#capImpSubState")?.value || S.cap.subState || "free").trim();
    const impPaired = impSub !== "free" ? ($("#capImpPairedSel")?.value || S.cap.pairedSessionId || "").trim() : "";
    try {
      await api("apps/" + encodeURIComponent(S.cap.selected.bundleId)).catch(async () => {
        await api("apps", { method: "POST", body: { bundleId: S.cap.selected.bundleId, name: S.cap.selected.name, country: S.cap.country } });
      });
      await handleMediaUpload(S.cap.selected.bundleId, files, {
        name: impName, sensitivity: S.cap.sens, crop: S.cap.cropBezel, autoTag: S.cap.autoTag,
        subState: impSub,
        pairedSessionId: impPaired,
      }, () => { location.hash = "#/app/" + encodeURIComponent(S.cap.selected.bundleId); });
    } catch (e) { toast(e.message, true); }
  };
  capFile.onclick = (e) => e.stopPropagation();
  capDrop.onclick = (e) => { if (e.target === capFile) return; capFile.click(); };
  capDrop.ondragover = (e) => { e.preventDefault(); capDrop.classList.add("over"); };
  capDrop.ondragleave = () => capDrop.classList.remove("over");
  capDrop.ondrop = (e) => { e.preventDefault(); capDrop.classList.remove("over"); doUpload(e.dataTransfer.files); };
  capFile.onchange = () => { doUpload(capFile.files); capFile.value = ""; };

  if (preselect) {
    selectApp(S.cap.selected);
    api("apps/" + encodeURIComponent(preselect)).then(({ app }) => {
      if (app && S.cap.selected?.bundleId === preselect) {
        selectApp({
          bundleId: app.bundleId, name: app.name, platform: app.platform,
          storeCountry: app.storeCountry, targetLanguage: appTargetLang(app), inLibrary: true,
        });
      }
    }).catch(() => {});
  }
  loadPhoneApps(false);
  clearInterval(macAppsPollTimer);
  macAppsPollTimer = setInterval(() => {
    const d = curDevice();
    if (d?.kind === "mac" && $("#appList")) loadPhoneApps(false, true);
  }, 10000);
  pollCapture();
}

let _devPromise = null;
function loadDevices(refresh) {
  if (_devPromise && !refresh) return _devPromise;
  const run = (async () => {
    try {
      const { devices } = await api("devices" + (refresh ? "?refresh=1" : ""), { timeoutMs: 8000 });
      S.devices = devices;
      const valid = new Set(devices.map((d) => d.udid));
      if (!S.udid || !valid.has(S.udid)) {
        const online = devices.find((d) => d.connected);
        S.udid = online?.udid || "local-mac";
      }
      const d = curDevice();
      const pill = $("#devPill");
      pill.className = "pill pill-link" + (d?.connected ? " ok" : "");
      pill.textContent = devLabel(d);
    } catch {
      const pill = $("#devPill");
      if (pill.textContent.includes("检测")) pill.textContent = "设备检测超时";
    } finally {
      if (_devPromise === run) _devPromise = null;
    }
  })();
  _devPromise = run;
  return run;
}

async function loadPhoneApps(refresh, silent = false) {
  const d = curDevice();
  if (!d) { if ($("#appList")) $("#appList").innerHTML = `<div class="muted small" style="padding:12px">请选择采集源。</div>`; return; }
  if (d.kind === "simulator" && !d.connected) {
    if ($("#appList")) $("#appList").innerHTML = `<div class="muted small" style="padding:12px">${esc(d.name)} 尚未开机。点击上方「一键开机」，或切换「导入录屏 / 截图」。</div>`;
    return;
  }
  try {
    const { apps } = await api(`device/apps?udid=${encodeURIComponent(d.udid)}&kind=${encodeURIComponent(d.kind)}${refresh ? "&refresh=1" : ""}`);
    const storageKey = "seenApps_" + d.udid;
    let seen = null;
    try { seen = JSON.parse(localStorage.getItem(storageKey) || "null"); } catch {}
    const nowSec = Date.now() / 1000;
    const prevNewCount = S.cap.newBids.size;
    if (!Array.isArray(seen)) {
      localStorage.setItem(storageKey, JSON.stringify(apps.map((a) => a.bundleId)));
      S.cap.newBids = new Set(d.kind === "mac" ? apps.filter((a) => a.mtime && (nowSec - a.mtime) < 7200).map((a) => a.bundleId) : []);
    } else {
      const seenSet = new Set(seen);
      const fresh = apps.filter((a) => !seenSet.has(a.bundleId) || (d.kind === "mac" && a.mtime && (nowSec - a.mtime) < 7200)).map((a) => a.bundleId);
      fresh.forEach((bid) => S.cap.newBids.add(bid));
      if (S.cap.newBids.size > prevNewCount) {
        toast(`发现 ${S.cap.newBids.size} 款新安装应用，已自动置顶`);
      }
      localStorage.setItem(storageKey, JSON.stringify([...new Set([...seen, ...apps.map((a) => a.bundleId)])]));
    }
    S.cap.apps = [...apps].sort((a, b) => {
      const na = S.cap.newBids.has(a.bundleId) ? 1 : 0;
      const nb = S.cap.newBids.has(b.bundleId) ? 1 : 0;
      return nb - na;
    });
    if ($("#appList")) drawPhoneApps();
  } catch (e) {
    if (!silent && $("#appList")) $("#appList").innerHTML = `<div class="small" style="padding:12px;color:var(--danger)">${esc(e.message)}</div>`;
  }
}
function drawPhoneApps() {
  const all = S.cap.apps;
  const inLibCount = all.filter((a) => a.inLibrary).length;
  const iosCompatCount = all.filter((a) => a.iosOnMac).length;
  const filterBar = $("#capListFilter");
  if (filterBar) {
    const pills = [["all", `全部 ${all.length}`]];
    if (inLibCount > 0) pills.push(["inlib", `已在库 ${inLibCount}`]);
    if (iosCompatCount > 0) pills.push(["ios", `iOS兼容 ${iosCompatCount}`]);
    if (S.cap.listFilter === "inlib" && !inLibCount) S.cap.listFilter = "all";
    if (S.cap.listFilter === "ios" && !iosCompatCount) S.cap.listFilter = "all";
    filterBar.innerHTML = pills.length > 1 ? pills.map(([k, lbl]) =>
      `<button type="button" class="mini-pill ${S.cap.listFilter === k ? "on" : ""}" data-lf="${k}">${lbl}</button>`).join("") : "";
  }

  const q = S.cap.filter.toLowerCase();
  const list = all.filter((a) => {
    if (S.cap.listFilter === "inlib" && !a.inLibrary) return false;
    if (S.cap.listFilter === "ios" && !a.iosOnMac) return false;
    return !q || a.name.toLowerCase().includes(q) || a.bundleId.toLowerCase().includes(q);
  });
  $("#appList").innerHTML = list.map((a) => {
    const newBadge = S.cap.newBids.has(a.bundleId) ? `<span class="badge badge-new">新安装</span>` : "";
    const kindBadge = a.iosOnMac ? `<span class="badge badge-ios">iOS兼容</span>`
      : a.isSafari ? `<span class="badge badge-ios">Web2App</span>`
      : a.platform === "mac" ? `<span class="badge badge-mac">Mac</span>` : "";
    const appLang = a.targetLanguage || (a.storeCountry ? S.countryDefaultLang[a.storeCountry] : "");
    const langTxt = appLang ? langShort(appLang) : (a.languages?.length > 1 ? `${a.languages.length}语言` : "");
    const tip = a.languages?.length ? `内置语言包：${a.languages.join(", ")}` : "";
    return `<div class="app-row ${S.cap.selected?.bundleId === a.bundleId ? "sel" : ""}" data-bid="${esc(a.bundleId)}" data-name="${esc(a.name)}" data-plat="${esc(a.platform || "ios")}" title="${esc(tip)}">
      <div class="nm"><div>${esc(a.name)}</div><div class="muted small">${esc(a.bundleId)}${langTxt ? ` · ${esc(langTxt)}` : ""}</div></div>
      ${newBadge}${kindBadge}${a.inLibrary ? `<span class="badge">已在库</span>` : ""}</div>`;
  }).join("") || `<div class="muted small" style="padding:12px">没有匹配的应用</div>`;
}
function phaseNodesForSubState(subState) {
  const phase = (subState === "trial" || subState === "paid") ? "post_sub" : "pre_sub";
  return (S.journeyNodes || []).filter((n) => n.phase === phase);
}

function applyCapPhaseSelection(phaseId, pairedSid = "") {
  const nextSub = phaseId === "post_sub" ? (S.cap.subState === "paid" ? "paid" : "trial") : "free";
  S.cap.subState = nextSub;
  S.cap.pairedSessionId = nextSub === "free" ? "" : (pairedSid || S.cap.journey?.latestFreeSessionId || S.cap.pairedSessionId || "");
  if (!S.cap.sessionName || S.cap.sessionName.startsWith("未订阅态") || S.cap.sessionName.startsWith("已订阅") || S.cap.sessionName.startsWith("已付费") || S.cap.sessionName === "首次启动 / 引导流程") {
    S.cap.sessionName = nextSub === "paid" ? "已付费态 · 全功能拆解" : nextSub === "trial" ? "已订阅 Pro 态 · 全功能拆解" : "未订阅态 · 引导与付费墙";
  }
  if ($("#sessName")) $("#sessName").value = S.cap.sessionName;
  if ($("#capImpName")) $("#capImpName").value = S.cap.sessionName;
  $$("#subStateBox .sub-mode-btn").forEach((b) => b.classList.toggle("on", b.dataset.sub === nextSub));
  $("#trialQuickBar")?.classList.toggle("hidden", nextSub !== "trial");
  if ($("#capImpSubState")) $("#capImpSubState").value = nextSub;
  $("#capImpPairedRow")?.classList.toggle("hidden", nextSub === "free");
  if ($("#capImpPairedSel") && S.cap.pairedSessionId && [...$("#capImpPairedSel").options].some((o) => o.value === S.cap.pairedSessionId)) {
    $("#capImpPairedSel").value = S.cap.pairedSessionId;
  }
  renderCapJourneyBoard();
}

function renderCapJourneyBoard() {
  const box = $("#capJourneyBoard");
  if (!box) return;
  const sel = S.cap.selected;
  if (!sel?.bundleId) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  const j = S.cap.journey;
  const activePhase = (S.cap.subState === "trial" || S.cap.subState === "paid") ? "post_sub" : "pre_sub";
  const buildFallbackPhase = (pid, title, subtitle) => {
    const nodes = (S.journeyNodes || []).filter((n) => n.phase === pid).map((n) => ({ ...n, covered: false, count: 0 }));
    return { id: pid, title, subtitle, sessionCount: 0, frameCount: 0, coveredCount: 0, totalNodes: nodes.length, coveragePct: 0, latestSessionId: "", nodes };
  };
  const pre = (j && j.bundleId === sel.bundleId && j.phases?.pre_sub) || buildFallbackPhase("pre_sub", "试用前 / 未订阅态", "冷启动到付费墙与挽留");
  const post = (j && j.bundleId === sel.bundleId && j.phases?.post_sub) || buildFallbackPhase("post_sub", "试用 / 订阅后", "购后欢迎到核心功能与设置");
  const rec = (j && j.bundleId === sel.bundleId && j.nextRecommendation) || null;
  const pt = (j && j.bundleId === sel.bundleId && j.permissionTimeline) || null;
  const renderPhaseCard = (ph, isAct) => `
    <div class="journey-phase ${isAct ? "active" : ""}" data-jphase="${esc(ph.id)}" title="点击切换至此阶段录制">
      <div class="journey-phase-head">
        <div>
          <div class="journey-phase-title">${ph.id === "pre_sub" ? "🆓" : "💎"} ${esc(ph.title)}</div>
          <div class="muted small">${ph.sessionCount ? `${ph.sessionCount} 流程 · ${ph.frameCount} 页` : "尚未录制"}</div>
        </div>
        <span class="journey-cov-pill ${ph.coveredCount === ph.totalNodes && ph.totalNodes > 0 ? "done" : ph.coveredCount > 0 ? "part" : ""}">${ph.coveredCount}/${ph.totalNodes} 节点</span>
      </div>
      <div class="journey-nodes">
        ${(ph.nodes || []).map((nd) => `
          <span class="journey-node ${nd.covered ? "covered" : ""}" title="${esc(nd.desc || nd.label)}${nd.count ? `（已覆盖 ${nd.count} 帧）` : "（待录制）"}">
            <span class="jn-dot">${nd.covered ? "✓" : "○"}</span><span>${esc(nd.short || nd.label)}</span>
          </span>`).join("")}
      </div>
    </div>`;

  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="journey-head">
      <span class="journey-head-title">全链路双阶段节点进度</span>
      <span class="muted small">点击左侧/右侧阶段卡可一键切换对应录制状态与配对流程</span>
    </div>
    <div class="journey-grid">
      ${renderPhaseCard(pre, activePhase === "pre_sub")}
      ${renderPhaseCard(post, activePhase === "post_sub")}
    </div>
    ${pt && pt.events && pt.events.length ? `<div class="perm-timing-bar">
      <span class="perm-timing-title">🔔 权限弹出时机</span>
      <div class="perm-timing-chips">
        ${pt.events.slice(0, 6).map((ev) => `<span class="perm-chip risk-${esc(ev.risk || "mid")}" title="${esc(pt.summary || "")}">${esc(ev.permType)} · 第${ev.step}步 (${ev.t ?? 0}s · ${esc(ev.stageLabel)})</span>`).join("")}
      </div>
    </div>` : ""}
    ${rec ? `<div class="journey-rec">
      <span>🎯 ${esc(rec.title)}</span>
      ${rec.phase === "post_sub" && activePhase !== "post_sub" ? `<button type="button" class="btn soft sm" id="journeyRecSwitchBtn" data-rphase="post_sub" data-rpair="${esc(rec.pairedSessionId || "")}">切至订阅后录制</button>` : ""}
      ${rec.phase === "pre_sub" && activePhase !== "pre_sub" ? `<button type="button" class="btn ghost sm" id="journeyRecSwitchBtn" data-rphase="pre_sub">切至未订阅录制</button>` : ""}
      ${rec.phase === "done" ? `<a class="btn ghost sm" href="#/app/${encodeURIComponent(sel.bundleId)}">查看 Free vs Trial →</a>` : ""}
    </div>` : ""}`;

  box.querySelectorAll(".journey-phase[data-jphase]").forEach((card) => {
    card.onclick = () => {
      const pid = card.dataset.jphase;
      applyCapPhaseSelection(pid, pid === "post_sub" ? (pre.latestSessionId || "") : "");
      toast(pid === "post_sub" ? "已切换至「试用 / 订阅后」阶段（自动关联前置未订阅流程）" : "已切换至「试用前 / 未订阅态」阶段");
    };
  });
  $("#journeyRecSwitchBtn", box)?.addEventListener("click", (e) => {
    e.stopPropagation();
    const btn = e.currentTarget;
    applyCapPhaseSelection(btn.dataset.rphase, btn.dataset.rpair || "");
  });
}

async function loadCapJourney(bid) {
  if (!bid) { S.cap.journey = null; renderCapJourneyBoard(); return; }
  try {
    const data = await api(`apps/${encodeURIComponent(bid)}/journey`);
    if (S.cap.selected?.bundleId !== bid) return;
    S.cap.journey = data;
    if (S.cap.subState !== "free" && !S.cap.pairedSessionId && data.latestFreeSessionId) {
      S.cap.pairedSessionId = data.latestFreeSessionId;
    }
    renderCapJourneyBoard();
  } catch {
    if (S.cap.selected?.bundleId === bid) {
      S.cap.journey = null;
      renderCapJourneyBoard();
    }
  }
}

function renderCapSessions(bid, sessions = [], activeSid = "") {
  const box = $("#capSessionsBox");
  if (!box) return;
  if (!bid || !sessions.length) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  const sorted = [...sessions].sort((a, b) => (b.startedAt || "").localeCompare(a.startedAt || ""));
  const subBadge = (ss) => ss === "paid" ? "💳" : ss === "trial" ? "💎" : "🆓";
  box.classList.remove("hidden");
  box.innerHTML = `
    <details class="cap-sessions-details" ${sorted.length <= 4 ? "open" : ""}>
      <summary>
        <span>🗂 本 App 已录流程（<b>${sorted.length}</b>）<span class="muted small" style="margin-left:6px">录半截的流程可直接在这里删除</span></span>
        ${ico("chevronRight", 13, "adv-chev")}
      </summary>
      <div class="cap-sessions-list">
        ${sorted.map((s) => {
          const isActive = activeSid && s.id === activeSid;
          const cnt = Array.isArray(s.frames) ? s.frames.length : (s.frameCount ?? 0);
          const ts = (s.startedAt || "").replace("T", " ").slice(5, 16);
          return `<div class="cap-sess-row" data-sid="${esc(s.id)}">
            <span class="cap-sess-tag">${subBadge(s.subState)}</span>
            <div class="cap-sess-meta">
              <div class="cap-sess-name ellipsis" title="${esc(s.name || s.id)}">${esc(s.name || s.id)}</div>
              <div class="small muted">${cnt} 页${ts ? ` · ${esc(ts)}` : ""}${isActive ? ` · <span style="color:var(--danger);font-weight:600">录制中</span>` : ""}</div>
            </div>
            <a class="btn subtle sm" href="#/app/${encodeURIComponent(bid)}">查看</a>
            <button type="button" class="btn ghost danger-text sm cap-sess-del" data-sid="${esc(s.id)}" data-sname="${esc(s.name || s.id)}" ${isActive ? "disabled title=\"正在录制中，请用上方停止并丢弃\"" : "title=\"删除这个流程及所有截图\""}>${ico("trash", 13)} 删除</button>
          </div>`;
        }).join("")}
      </div>
    </details>`;
  box.querySelectorAll(".cap-sess-del[data-sid]").forEach((btn) => {
    btn.onclick = async () => {
      const sid = btn.dataset.sid;
      const sname = btn.dataset.sname || sid;
      if (!confirm(`确定删除流程「${sname}」及其全部截图？此操作不可撤销。`)) return;
      btn.disabled = true;
      try {
        await api(`apps/${encodeURIComponent(bid)}/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" });
        lastCapKey = "";
        if ($("#liveFlow") && $("#delLastCapBtn")?.dataset.sid === sid) $("#liveFlow").innerHTML = "";
        toast(`已删除流程「${sname}」`);
        await Promise.all([loadCapJourney(bid), loadCapSessions(bid)]);
        pollCapture();
      } catch (err) {
        toast(err.message, true);
        btn.disabled = false;
      }
    };
  });
}

async function loadCapSessions(bid, activeSid = "") {
  if (!bid) { renderCapSessions("", []); return; }
  try {
    const { app } = await api("apps/" + encodeURIComponent(bid));
    if (S.cap.selected?.bundleId !== bid) return;
    renderCapSessions(bid, app?.sessions || [], activeSid);
  } catch {
    if (S.cap.selected?.bundleId === bid) renderCapSessions("", []);
  }
}

function renderCpSnapBar(running, subState, coveredList = []) {
  const bar = $("#cpSnapBar");
  if (!bar) return;
  if (!running) {
    bar.classList.add("hidden");
    return;
  }
  const nodes = phaseNodesForSubState(subState);
  const coveredSet = new Set(coveredList || []);
  const phaseLabel = (subState === "trial" || subState === "paid") ? "💎 订阅后节点快拍" : "🆓 试用前节点快拍";
  const prevNote = $("#cpLiveNote", bar)?.value ?? S.cap.liveNote ?? "";
  const hadFocus = document.activeElement?.id === "cpLiveNote";
  bar.classList.remove("hidden");
  bar.innerHTML = `
    <div class="cp-snap-head">
      <span><b>${phaseLabel}</b> <span class="muted small">点任意节点立即拍帧并自动归入对应章节</span></span>
      <span class="badge accent">本轮已打点 ${coveredSet.size}/${nodes.length}</span>
    </div>
    <div class="cp-snap-grid">
      ${nodes.map((nd) => `
        <button type="button" class="cp-node-btn ${coveredSet.has(nd.id) ? "covered" : ""}" data-cpnode="${esc(nd.id)}" title="${esc(nd.desc || nd.label)}">
          <span>${coveredSet.has(nd.id) ? "✓" : "⚡"}</span><span>${esc(nd.label)}</span>
        </button>`).join("")}
    </div>
    <div class="cp-note-row">
      <input type="text" id="cpLiveNote" placeholder="可选：输入当下观察备注，再点上方节点按钮一并写入该帧…" value="${esc(prevNote)}">
    </div>`;
  const noteInp = $("#cpLiveNote", bar);
  if (noteInp) {
    noteInp.oninput = (e) => { S.cap.liveNote = e.target.value; };
    if (hadFocus) noteInp.focus();
  }
  bar.querySelectorAll(".cp-node-btn[data-cpnode]").forEach((btn) => {
    btn.onclick = async () => {
      const nid = btn.dataset.cpnode;
      const spec = nodes.find((x) => x.id === nid);
      if (!spec) return;
      const noteVal = ($("#cpLiveNote", bar)?.value || "").trim();
      btn.disabled = true;
      try {
        await api("capture/snap", {
          method: "POST",
          body: {
            checkpoint: {
              node: spec.id,
              label: spec.label,
              phase: spec.phase,
              chapterType: spec.chapterType,
              tags: spec.defaultTags || [],
              note: noteVal,
            },
          },
        });
        S.cap.liveNote = "";
        if ($("#cpLiveNote", bar)) $("#cpLiveNote", bar).value = "";
        btn.classList.add("covered");
        toast(`已打点快拍：${spec.label}`);
      } catch (err) { toast(err.message, true); }
      btn.disabled = false;
    };
  });
}

function selectApp(a) {
  if (S.cap.selected?.bundleId && S.cap.selected.bundleId !== a.bundleId) {
    S.cap.pairedSessionId = "";
    S.cap.journey = null;
  }
  S.cap.selected = a;
  $$(".app-row").forEach((r) => r.classList.toggle("sel", r.dataset.bid === a.bundleId));
  const preferredLang = a.targetLanguage || (a.storeCountry ? S.countryDefaultLang[a.storeCountry.toLowerCase()] : "");
  if (preferredLang !== undefined && (a.targetLanguage || a.storeCountry)) {
    S.cap.launchLang = preferredLang || "";
    if ($("#launchLang")) $("#launchLang").value = S.cap.launchLang;
  }
  const lName = S.cap.launchLang ? `<span class="lang-pill">${esc(langLabel(S.cap.launchLang))}</span>` : "";
  const detailLink = a.inLibrary ? `<a class="btn subtle sm" style="margin-left:auto" href="#/app/${encodeURIComponent(a.bundleId)}">详情 →</a>` : "";
  $("#selInfo").innerHTML = `<span class="sa-dot"></span><div style="min-width:0;flex:1;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
    <b style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:260px">${esc(a.name)}</b>
    <span class="small muted">${esc(a.bundleId)}</span>${lName}
  </div>${detailLink}`;
  const addLink = $("#capAddTrialLink");
  if (addLink) addLink.href = `#/trials?add=${encodeURIComponent(a.bundleId)}`;
  const w2aSel = $("#w2aTargetApp");
  if (w2aSel && [...w2aSel.options].some((o) => o.value === a.bundleId)) w2aSel.value = a.bundleId;
  renderCapJourneyBoard();
  renderCapSessions("", []);
  if (a.bundleId && a.inLibrary !== false) { loadCapJourney(a.bundleId); loadCapSessions(a.bundleId); }
  const impPairSel = $("#capImpPairedSel");
  if (impPairSel) {
    impPairSel.innerHTML = `<option value="">不显式指定（按最早未订阅流程自动匹配）</option>`;
    if (a.bundleId) {
      api("apps/" + encodeURIComponent(a.bundleId)).then(({ app }) => {
        if (!impPairSel.isConnected || S.cap.selected?.bundleId !== a.bundleId) return;
        const opts = (app?.sessions || []).map((sx) =>
          `<option value="${esc(sx.id)}">${esc(sx.name || sx.id)} (${esc(sx.subState || "free")})</option>`
        ).join("");
        impPairSel.innerHTML = `<option value="">不显式指定（按最早未订阅流程自动匹配）</option>` + opts;
        if (S.cap.pairedSessionId && [...impPairSel.options].some((o) => o.value === S.cap.pairedSessionId)) {
          impPairSel.value = S.cap.pairedSessionId;
        }
      }).catch(() => {});
    }
  }
}
async function storeSearch() {
  const q = $("#storeQ").value.trim(); if (!q) return;
  const c = $("#storeC")?.value || S.cap.country;
  const p = $("#storeP")?.value || S.cap.storePlatform;
  $("#storeRes").innerHTML = `<div class="muted small">搜索中…</div>`;
  try {
    const { results } = await api(`search?q=${encodeURIComponent(q)}&country=${encodeURIComponent(c)}&platform=${encodeURIComponent(p)}`);
    $("#storeRes").innerHTML = (results || []).map((r) => {
      const rc = (r.country || c).toUpperCase();
      const ratingTxt = r.rating ? `★ ${Number(r.rating).toFixed(1)} (${fmtNum(r.ratingCount)})` : `${fmtNum(r.ratingCount)} 评分`;
      const priceTxt = r.formattedPrice ? ` · ${esc(r.formattedPrice)}` : "";
      return `<div class="app-row" data-tid="${r.trackId}">
        <img class="app-icon" style="width:34px;height:34px;border-radius:9px" src="${esc(r.icon)}" onerror="this.style.visibility='hidden'">
        <div class="nm">
          <div>${esc(r.name)} ${r.inLibrary ? `<a class="badge accent" href="#/app/${encodeURIComponent(r.bundleId)}" style="margin-left:4px">已在库</a>` : ""}</div>
          <div class="muted small">${esc(r.developer)} · ${ratingTxt}${priceTxt} · ${esc(rc)}</div>
        </div>
        <button class="btn ghost sm" data-macdl="${r.trackId}" type="button" title="在 Mac App Store 打开下载">Mac 下载</button>
        <button class="btn soft sm" data-add="${r.trackId}" data-plat="${esc(r.platform)}" data-country="${esc(r.country || c)}" type="button">${r.inLibrary ? "更新" : "加入"}</button></div>`;
    }).join("") || `<div class="muted small">没有结果</div>`;
    $("#storeRes").onclick = async (e) => {
      const dl = e.target.closest("[data-macdl]");
      if (dl) {
        try { await api("device/mac-appstore", { method: "POST", body: { trackId: dl.dataset.macdl } }); toast("已唤起 Mac App Store，下载后点「刷新」即可采集"); }
        catch (err) { toast(err.message, true); }
        return;
      }
      const b = e.target.closest("[data-add]"); if (!b) return;
      const itemCountry = b.dataset.country || c;
      b.disabled = true; b.textContent = "抓取中…";
      try {
        const { app } = await api("apps", { method: "POST", body: { trackId: b.dataset.add, country: itemCountry, platform: b.dataset.plat } });
        b.textContent = "已入库";
        selectApp({
          bundleId: app.bundleId, name: app.name, platform: app.platform,
          storeCountry: app.storeCountry, targetLanguage: appTargetLang(app), inLibrary: true,
        });
        toast(`已按 ${itemCountry.toUpperCase()} 地区入库，可立即按对应语言采集`);
      } catch (err) { toast(err.message, true); b.disabled = false; b.textContent = "加入"; }
    };
  } catch (e) { $("#storeRes").innerHTML = `<div class="small" style="color:var(--danger)">${esc(e.message)}</div>`; }
}
async function peek() {
  const d = curDevice();
  if (!d) return toast("没有可用设备", true);
  if (d.kind === "mac" && !S.cap.selected) return toast("Mac 模式下请先在左侧选中要预览窗口的应用", true);
  try {
    const { url } = await api("device/screenshot", {
      method: "POST", body: { udid: d.udid, kind: d.kind, bundleId: S.cap.selected?.bundleId },
    });
    if (d.kind === "mac") $("#phone").innerHTML = `<img src="${url}">`;
    else $("#phone").innerHTML = `<div class="dynamic-island"></div><img src="${url}">`;
  } catch (e) { toast(e.message, true); }
}

async function pollCapture() {
  clearTimeout(capTimer);
  let st = null, wst = null;
  try {
    [st, wst] = await Promise.all([
      api("capture/status").catch(() => null),
      api("web2app/status").catch(() => null),
    ]);
  } catch {}
  if (!st && !wst) { capTimer = setTimeout(pollCapture, 3000); return; }
  const pill = $("#capPill");
  if (st?.running) {
    pill.className = "pill rec";
    pill.textContent = st.autoExplore && st.step ? `🤖 巡航 ${st.step}/${st.maxSteps} · ${st.frames} 页` : `采集中 · ${st.frames} 页`;
    pill.onclick = () => (location.hash = "#/capture");
  } else if (wst?.running) {
    pill.className = "pill rec";
    pill.textContent = `🌐 Web2App · ${wst.frames} 页`;
    pill.onclick = () => { S.cap.tab = "web2app"; location.hash = "#/capture"; };
  } else {
    pill.className = "pill hidden";
  }

  if (st && $("#startBtn")) {
    $("#capPrepBox")?.classList.toggle("hidden", !!st.running);
    $("#capStatStrip")?.classList.toggle("hidden", !st.running && !st.frames && !st.error);
    $("#startBtn").classList.toggle("hidden", st.running);
    $("#stopBtn").classList.toggle("hidden", !st.running);
    $("#discardBtn")?.classList.toggle("hidden", !st.running);
    $("#snapBtn").classList.toggle("hidden", !st.running);
    $("#stFrames").textContent = st.frames; $("#stShots").textContent = st.shots; $("#stMsg").textContent = st.message;
    $("#stErr").textContent = st.error || "";
    renderCpSnapBar(!!st.running, st.subState || S.cap.subState, st.coveredNodes || []);
    if (st.running && st.shots && $("#phone")) {
      if (st.deviceKind === "mac") $("#phone").innerHTML = `<img src="/data/live.jpg?t=${Date.now()}">`;
      else $("#phone").innerHTML = `<div class="dynamic-island"></div><img src="/data/live.jpg?t=${Date.now()}">`;
    }
    const capKey = `${st.sessionId || ""}:${st.frames}:${!!st.running}:${st.stopReason || ""}:${(st.coveredNodes || []).join(",")}`;
    if (st.sessionId && capKey !== lastCapKey) {
      lastCapKey = capKey;
      try {
        const showFreeHandoff = !st.running && (st.handoff?.shouldPrompt || (st.handoff?.canSwitchToTrial && !st.handoff?.hasExistingTrialSession));
        const [{ app }, trialsRes] = await Promise.all([
          api("apps/" + encodeURIComponent(st.bundleId)),
          showFreeHandoff
            ? api(`trials?bundle_id=${encodeURIComponent(st.bundleId)}`).catch(() => ({ trials: [] }))
            : Promise.resolve({ trials: [] }),
        ]);
        if (st.bundleId && S.cap.selected?.bundleId === st.bundleId) {
          loadCapJourney(st.bundleId);
          renderCapSessions(st.bundleId, app?.sessions || [], st.running ? st.sessionId : "");
        }
        const s = app.sessions.find((x) => x.id === st.sessionId);
        const frames = s?.frames || [];
        const liveCovered = [...new Set([...(st.coveredNodes || []), ...frames.map((f) => f.checkpoint?.node).filter(Boolean)])];
        if (st.running) renderCpSnapBar(true, st.subState || S.cap.subState, liveCovered);
        const flowEl = $("#liveFlow");
        if (flowEl) {
          flowEl.innerHTML = frames.length ? frames.map((f, i) => {
            const nodeLbl = f.checkpoint?.label || f.chapterTitle || (f.chapterType ? chTypeName(f.chapterType) : "") || (f.tags?.[0] ? (S.tagName[f.tags[0]] || f.tags[0]) : "页面");
            const chCls = chColorClass(f.checkpoint?.chapterType || f.chapterType || "");
            return `<div class="live-node-card ${f.checkpoint ? "is-cp" : ""}" data-lidx="${i}" data-fidx="${f.idx}">
              <div class="live-node-thumb" title="点击放大查看与打标签"><img src="${esc(f.thumbUrl)}" alt=""></div>
              <div class="live-node-body">
                <div class="live-node-top">
                  <span class="ch-dot ${chCls}"></span>
                  <b class="ellipsis" title="${esc(nodeLbl)}">${esc(nodeLbl)}</b>
                  <span class="muted small" style="margin-left:auto">#${i + 1} · ${f.t ?? 0}s</span>
                </div>
                <div class="live-node-badges">
                  ${triggerBadge(f.trigger)}
                  ${(f.tags || []).slice(0, 2).map(tagChip).join("")}
                </div>
                <input type="text" class="live-note-inp" data-fidx="${f.idx}" value="${esc(f.note || "")}" placeholder="行内备注（失焦自动保存）">
              </div>
            </div>`;
          }).join("") : `<span class="muted small" style="grid-column:1/-1">等待第一个页面…</span>`;

          const lbFrames = frames.map((f) => ({
            ...f, bundleId: st.bundleId, sessionId: st.sessionId, appName: app.name || st.bundleId,
            videoUrl: f.videoUrl || s?.videoUrl || "", sessionName: s?.name || "",
          }));
          flowEl.querySelectorAll(".live-node-thumb").forEach((th) => {
            th.onclick = () => {
              const card = th.closest(".live-node-card");
              if (card) openLightbox(lbFrames, +card.dataset.lidx || 0);
            };
          });
          flowEl.querySelectorAll(".live-note-inp").forEach((inp) => {
            inp.onchange = async () => {
              const fidx = +inp.dataset.fidx;
              try {
                await api(`apps/${encodeURIComponent(st.bundleId)}/sessions/${encodeURIComponent(st.sessionId)}/frames/${fidx}`, {
                  method: "PATCH", body: { note: inp.value.trim() },
                });
                toast(`已保存第 #${fidx} 帧备注`);
              } catch (err) { toast(err.message, true); }
            };
          });
        }
        if (!st.running && s) {
          const hf = st.handoff || {};
          const appDispName = hf.appName || app?.name || st.bundleId;
          if (showFreeHandoff) {
            const sug = hf.suggestedTrial || {};
            const activeTrial = (trialsRes?.trials || []).find((t) => t.bundleId === st.bundleId && t.status !== "cancelled" && t.urgency !== "expired") || null;
            const titleTxt = hf.shouldPrompt ? (hf.headline || "建议接力补录试用后体验") : "试用前流程已录完 —— 顺手接力录制订阅/试用后体验？";
            const detailTxt = hf.detail || "可在设备上开启 0 元试用、立即取消续订，并切至「试用态」不重启 App 接力录制付费后节点。";
            $("#liveFlow").insertAdjacentHTML("beforeend", `
              <div class="handoff-card" style="grid-column:1/-1">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
                  <div class="handoff-title">💎 ${esc(appDispName)}：${esc(titleTxt)}</div>
                  ${activeTrial ? `<span class="badge ok">已登记试用 · 最晚 ${esc(activeTrial.cancelBy)} 取消</span>` : ""}
                </div>
                <div class="small muted">${esc(detailTxt)}${sug.cancelBy ? ` · 建议最晚取消日：<b>${esc(sug.cancelBy)}</b>` : ""}</div>
                <div class="handoff-actions">
                  <button type="button" class="btn sm" id="handoffTrialBtn" ${activeTrial ? "disabled" : ""}>${activeTrial ? "✓ 已在试用台账" : "⏰ 一键登记试用并下载日历提醒"}</button>
                  <button type="button" class="btn ghost sm" id="handoffAppleSubBtn">🍎 打开 Apple 订阅页取消续订</button>
                  <button type="button" class="btn soft sm" id="handoffSwitchBtn">💎 切至试用态继续录（不重杀 App）</button>
                </div>
              </div>`);
            $("#handoffTrialBtn")?.addEventListener("click", async () => {
              const btn = $("#handoffTrialBtn");
              if (!btn || btn.disabled) return;
              btn.disabled = true;
              btn.textContent = "登记中…";
              try {
                const { trial } = await api("trials", {
                  method: "POST",
                  body: {
                    bundleId: st.bundleId,
                    appName: appDispName,
                    planName: sug.planName || "Pro 免费试用",
                    price: sug.price || "",
                    country: sug.country || app?.storeCountry || "us",
                    trialDays: sug.trialDays || 3,
                    linkedSessionId: st.sessionId,
                    note: "付费墙接力自动登记",
                  },
                });
                await refreshTrialBadge();
                btn.textContent = "✓ 已登记试用台账";
                if (trial?.id) {
                  const a = document.createElement("a");
                  a.href = `/api/trials/${encodeURIComponent(trial.id)}/reminder.ics`;
                  a.download = "";
                  document.body.appendChild(a);
                  a.click();
                  a.remove();
                }
                toast("已登记防忘台账并生成 .ics 日历提醒！");
              } catch (err) {
                toast(err.message, true);
                btn.disabled = false;
                btn.textContent = "⏰ 一键登记试用并下载日历提醒";
              }
            });
            $("#handoffAppleSubBtn")?.addEventListener("click", async () => {
              try { await api("device/open-subscriptions", { method: "POST", body: {} }); toast("已打开 Apple 订阅管理页，取消续订后 Pro 仍可用"); }
              catch (err) { toast(err.message, true); }
            });
            $("#handoffSwitchBtn")?.addEventListener("click", () => {
              S.cap.launch = false;
              if ($("#launch")) $("#launch").checked = false;
              S.cap.sessionName = "已订阅 Pro 态 · 接力拆解";
              applyCapPhaseSelection("post_sub", st.sessionId);
              if (typeof updateCapAdvSummary === "function") updateCapAdvSummary();
              $("#startBtn")?.focus();
              toast("已切至试用态（不重启 App），确认开启试用后点「开始采集」续录");
            });
          } else if (s.subState === "trial" || s.subState === "paid") {
            $("#liveFlow").insertAdjacentHTML("beforeend", `
              <div class="handoff-card post-done" style="grid-column:1/-1">
                <div class="handoff-title">✅ ${esc(appDispName)}：订阅后流程已保存（${frames.length} 帧）</div>
                <div class="small muted">已可前往应用详情页查看「Free vs Trial 付费后解锁拆解」并对照双阶段差异。</div>
              </div>`);
          }
          $("#liveFlow").insertAdjacentHTML("beforeend",
            `<div class="cap-post-actions" style="grid-column:1/-1">
              <a class="btn" style="flex:1;justify-content:center" href="#/app/${encodeURIComponent(st.bundleId)}">${(s.subState === "trial" || s.subState === "paid") ? "去查看 Free vs Trial 对比与详情 →" : "去查看与标注这个流程 →"}</a>
              <button type="button" class="btn ghost danger-text" id="delLastCapBtn" data-bid="${esc(st.bundleId)}" data-sid="${esc(st.sessionId)}">${ico("trash", 14)} 删除本次录制</button>
            </div>`);
          $("#delLastCapBtn")?.addEventListener("click", async () => {
            if (!confirm("确定删除本次录制及全部截图？此操作不可撤销。")) return;
            const btn = $("#delLastCapBtn");
            if (btn) btn.disabled = true;
            try {
              await api(`apps/${encodeURIComponent(st.bundleId)}/sessions/${encodeURIComponent(st.sessionId)}`, { method: "DELETE" });
              lastCapKey = "";
              if ($("#liveFlow")) $("#liveFlow").innerHTML = "";
              toast("已删除本次录制");
              if (S.cap.selected?.bundleId === st.bundleId) {
                await Promise.all([loadCapJourney(st.bundleId), loadCapSessions(st.bundleId)]);
              }
              pollCapture();
            } catch (err) {
              toast(err.message, true);
              if (btn) btn.disabled = false;
            }
          });
        }
      } catch {}
    }
  }

  if (wst && $("#w2aStartBtn")) {
    $("#w2aStartBtn").classList.toggle("hidden", wst.running);
    $("#w2aProbeBtn")?.classList.toggle("hidden", wst.running);
    $("#w2aStopBtn")?.classList.toggle("hidden", !wst.running);
    $("#w2aDiscardBtn")?.classList.toggle("hidden", !wst.running);
    $("#w2aSnapBtn")?.classList.toggle("hidden", !wst.running);
    $("#w2aFrames").textContent = wst.frames ?? 0;
    $("#w2aShots").textContent = wst.shots ?? 0;
    $("#w2aMsg").textContent = wst.message || "空闲";
    $("#w2aErr").textContent = wst.error || "";
    $("#w2aCurUrl").textContent = wst.currentUrl ? `当前网页：${wst.currentUrl}` : "";
    if (!st?.running && wst.running && wst.shots && $("#phone")) {
      $("#phone").innerHTML = `<div class="dynamic-island"></div><img src="/data/live.jpg?t=${Date.now()}">`;
    }
    const curKey = `${wst.sessionId || ""}:${wst.frames}:${wst.running}`;
    if (wst.sessionId && curKey !== lastW2aKey) {
      lastW2aKey = curKey;
      try {
        const { app } = await api("apps/" + encodeURIComponent(wst.bundleId));
        const s = app.sessions.find((x) => x.id === wst.sessionId);
        $("#w2aLiveFlow").innerHTML = (s?.frames || []).map((f) => `<img src="${esc(f.thumbUrl)}">`).join("") ||
          `<span class="muted small">等待第一个页面…</span>`;
        if (!wst.running && s) {
          $("#w2aLiveFlow").insertAdjacentHTML("beforeend",
            `<div class="cap-post-actions" style="grid-column:1/-1">
              <a class="btn" style="flex:1;justify-content:center" href="#/app/${encodeURIComponent(wst.bundleId)}">去查看与标注这个 Web2App 流程 →</a>
              <button type="button" class="btn ghost danger-text" id="delLastW2aBtn" data-bid="${esc(wst.bundleId)}" data-sid="${esc(wst.sessionId)}">${ico("trash", 14)} 删除本次录制</button>
            </div>`);
          $("#delLastW2aBtn")?.addEventListener("click", async () => {
            if (!confirm("确定删除本次 Web2App 录制及全部截图？此操作不可撤销。")) return;
            const btn = $("#delLastW2aBtn");
            if (btn) btn.disabled = true;
            try {
              await api(`apps/${encodeURIComponent(wst.bundleId)}/sessions/${encodeURIComponent(wst.sessionId)}`, { method: "DELETE" });
              lastW2aKey = "";
              if ($("#w2aLiveFlow")) $("#w2aLiveFlow").innerHTML = "";
              toast("已删除本次 Web2App 录制");
              if (S.cap.selected?.bundleId === wst.bundleId) loadCapSessions(wst.bundleId);
              pollCapture();
            } catch (err) {
              toast(err.message, true);
              if (btn) btn.disabled = false;
            }
          });
        }
      } catch {}
    }
  }
  const anyRunning = !!(st?.running || wst?.running);
  capTimer = setTimeout(pollCapture, anyRunning ? 1000 : 4000);
}

function applyTheme(t, instant = false) {
  let noTransStyle = null;
  if (instant && document.head && document.body) {
    noTransStyle = document.createElement("style");
    noTransStyle.textContent = "*,*::before,*::after{transition:none !important}";
    document.head.appendChild(noTransStyle);
  }
  document.documentElement.dataset.theme = localStorage.theme = t;
  $("#themeBtn").innerHTML = ico(t === "dark" ? "sun" : "moon", 16);
  if (noTransStyle) {
    void document.body.offsetHeight;
    requestAnimationFrame(() => requestAnimationFrame(() => noTransStyle.remove()));
  }
}

function initDesktopLayout() {
  const isDesktop = new URLSearchParams(location.search).get("desktop") === "1"
    || /AppResearchDesktop/i.test(navigator.userAgent || "")
    || !!window.webkit?.messageHandlers?.apprDesktop;
  if (!isDesktop) return;
  document.documentElement.classList.add("desktop-app");
  document.body.classList.add("desktop-app");
  const sub = $(".brand-text small");
  if (sub) sub.textContent = "Desktop Studio";
  const nav = $(".top-nav");
  if (nav && !nav.dataset.desktopReady) {
    nav.dataset.desktopReady = "1";
    const grp1 = document.createElement("div");
    grp1.className = "sidebar-group-lbl";
    grp1.textContent = "拆解工作台";
    nav.prepend(grp1);
    const moreWrap = $("#navMoreWrap");
    const moreItems = $$("#navMoreMenu .menu-item");
    if (moreItems.length) {
      const grp2 = document.createElement("div");
      grp2.className = "sidebar-group-lbl";
      grp2.textContent = "规划与工具";
      nav.appendChild(grp2);
      moreItems.forEach((item) => {
        const a = item.cloneNode(true);
        a.className = "sidebar-extra-link";
        if (a.dataset.nav === "trials") {
          const b = document.createElement("span");
          b.className = "nav-badge hidden";
          b.id = "desktopTrialBadge";
          a.appendChild(b);
        }
        nav.appendChild(a);
      });
    }
    if (moreWrap) moreWrap.classList.add("hidden");
  }
  const cmdBtn = $("#cmdKBtn");
  const brand = $(".brand");
  if (cmdBtn && brand && brand.parentElement) {
    brand.insertAdjacentElement("afterend", cmdBtn);
  }
  window.__apprOpenCmdK = openCmdPalette;
}

/* ---------------- 初始化 ---------------- */
(async function init() {
  initDesktopLayout();
  const theme = localStorage.theme || "light";
  applyTheme(theme, false);
  $("#themeBtn").onclick = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark", true);
  $("#cmdKBtn").onclick = openCmdPalette;
  try {
    const m = await api("meta");
    S.tags = m.tags || []; S.tagName = Object.fromEntries(S.tags.map((t) => [t.id, t.name]));
    S.chapterTypes = m.chapterTypes || [];
    S.chapterTypeMap = Object.fromEntries(S.chapterTypes.map((c) => [c.id, c]));
    S.journeyNodes = m.journeyNodes || [];
    S.patterns = m.patterns || [];
    S.patternMap = Object.fromEntries(S.patterns.map((p) => [p.id, p]));
    S.reviewPainTopics = m.reviewPainTopics || [];
    S.reviewPainMap = Object.fromEntries(S.reviewPainTopics.map((p) => [p.id, p.name]));
    S.cycles = m.cycles || {};
    S.languages = m.languages || [];
    S.langMap = Object.fromEntries(S.languages.map((x) => [x.id, x]));
    S.countryDefaultLang = m.countryDefaultLang || {};
    if (Array.isArray(m.storeCountries) && m.storeCountries.length) S.storeCountries = m.storeCountries;
    S.teardownFields = m.teardownFields || [];
    S.placements = m.placements || [];
    S.placementMap = Object.fromEntries(S.placements.map((p) => [p.id, p]));
    S.watchConfig = m.watchConfig || {};
    S.chromeAvailable = !!m.chromeAvailable;
  } catch {}
  loadDevices();
  refreshTrialBadge();
  (function devLoop() { setTimeout(async () => { await loadDevices(); refreshTrialBadge(); devLoop(); }, 25000); })();
  await route();
  void document.documentElement.offsetHeight;
  requestAnimationFrame(() => document.documentElement.classList.remove("preload"));
  setTimeout(() => document.documentElement.classList.remove("preload"), 120);
  pollCapture();
})();

/* ---------------- 立项蓝图（0→1 变现工程与 6 件套规格导出） ---------------- */
async function renderBlueprints(argSlug = "") {
  const [{ blueprints: bps }, { apps }, { collections }] = await Promise.all([
    api("blueprints"),
    api("apps"),
    api("collections"),
  ]);
  S.appsCache = apps || [];
  S.blueprints.list = bps || [];
  if (argSlug) S.blueprints.activeSlug = argSlug;
  if (!S.blueprints.activeSlug || !S.blueprints.list.some((x) => x.slug === S.blueprints.activeSlug)) {
    S.blueprints.activeSlug = S.blueprints.list[0]?.slug || "";
  }
  const active = S.blueprints.list.find((x) => x.slug === S.blueprints.activeSlug) || null;
  const matrixApps = active?.competitorBundleIds?.length ? `?apps=${encodeURIComponent(active.competitorBundleIds.join(","))}` : "";
  const [{ matrix }, bpReadiness] = await Promise.all([
    api("placements/matrix" + matrixApps).catch(() => ({ matrix: [] })),
    active ? api(`blueprints/${encodeURIComponent(active.slug)}/readiness`).catch(() => null) : Promise.resolve(null),
  ]);

  const skus = active?.monetization?.skus || [];
  const lastExp = S.blueprints.lastExport?.blueprint?.slug === active?.slug ? S.blueprints.lastExport : null;

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>立项蓝图（0→1 工程规格中心）</h1>
        <div class="page-sub">聚合竞品漏斗、Placement 矩阵、Design Tokens 与 Apple 4.3 门禁，一键生成可进 Xcode 的 9 件套 specs/ 研发规格包</div>
      </div>
    </div>
    <div class="bp-layout">
      <div class="panel">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <h2 style="margin:0">蓝图清单 (${S.blueprints.list.length})</h2>
        </div>
        <form id="bpNewForm" style="display:flex;flex-direction:column;gap:8px;margin-top:12px;padding-bottom:12px;border-bottom:1px solid var(--line)">
          <input type="text" id="bpNewName" placeholder="新 App 名称，如 VoiceMint AI" required>
          <div style="display:flex;gap:6px">
            <input type="text" id="bpNewSlug" placeholder="slug，如 voicemint-ai" style="flex:1;min-width:0">
            <button type="submit" class="btn sm">${ico("plus", 13)} 新建</button>
          </div>
        </form>
        <div class="bp-list">
          ${S.blueprints.list.length ? S.blueprints.list.map((b) => `
            <button type="button" class="bp-item ${b.slug === active?.slug ? "on" : ""}" data-slug="${esc(b.slug)}">
              <div class="bp-item-title" style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span class="ellipsis">${esc(b.name || b.slug)}</span>
                ${b.lastGuard43?.status ? `<span class="guard-pill ${esc(b.lastGuard43.status.toLowerCase())}">${esc(b.lastGuard43.status)}</span>` : ""}
              </div>
              <div class="bp-item-meta">${esc(b.slug)} · <span style="white-space:nowrap">${(b.competitorBundleIds || []).length} 竞品</span> · <span style="white-space:nowrap">${(b.exports || []).length} 次导出</span></div>
            </button>`).join("") : `<div class="muted small" style="padding:12px 0">暂无立项蓝图，请在上方输入名称新建。</div>`}
        </div>
      </div>

      <div class="panel">
        ${!active ? `<div class="empty">请在左侧新建或选择一个立项蓝图</div>` : `
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">
            <div>
              <h2 style="margin:0;display:flex;align-items:center;gap:8px;flex-wrap:wrap">${esc(active.name)} <span class="muted small" style="font-weight:500">(${esc(active.slug)})</span>${active.lastGuard43?.status ? `<span class="guard-pill ${esc(active.lastGuard43.status.toLowerCase())}">4.3 ${esc(active.lastGuard43.status)} (${active.lastGuard43.maxScore ?? 0}%)</span>` : ""}</h2>
              <div class="muted small" style="margin-top:4px">目标工程栈：SwiftUI + StoreKit 2 + Cloudflare Workers CMS</div>
              ${active.tokensSummary?.colors ? `<div class="swatch-row" style="margin-top:6px">
                ${[["BG", active.tokensSummary.colors.background], ["Surface", active.tokensSummary.colors.surface], ["Accent", active.tokensSummary.colors.primaryAccent], ["Text", active.tokensSummary.colors.textPrimary]].filter((x) => x[1]).map(([lbl, hx]) => `<span class="swatch-chip"><span class="swatch-dot" style="background:${esc(hx)}"></span>${lbl} ${esc(hx)}</span>`).join("")}
              </div>` : ""}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn soft sm" id="bpGuardBtn">4.3 预检</button>
              <button type="button" class="btn sm" id="bpSaveBtn">保存蓝图</button>
              <a class="btn ghost sm" href="/api/blueprints/${encodeURIComponent(active.slug)}/export.zip" target="_blank">${ico("download", 13)} 下载 ZIP</a>
              <button type="button" class="btn danger ghost sm" id="bpDelBtn">删除</button>
            </div>
          </div>
          <div id="bpGuardResult" class="ux-panel hidden" style="margin-top:12px"></div>
          ${bpReadiness ? `<div class="readiness-banner ${bpReadiness.status === "READY" ? "ok" : (bpReadiness.status === "INCOMPLETE" ? "high" : "medium")}" style="margin-top:12px">
            <div style="flex:1;min-width:220px">
              <b>调研完备度 ${esc(bpReadiness.status)}（${bpReadiness.score}/100）</b> · 已录竞品 ${bpReadiness.capturedCompetitorCount}/${bpReadiness.competitorCount} · 含试用态 ${bpReadiness.trialCoveredCompetitorCount}/${bpReadiness.competitorCount}
              ${(bpReadiness.warnings || []).length ? `<div class="small muted" style="margin-top:3px">${esc(bpReadiness.warnings.slice(0, 2).map((w) => w.message).join("；"))}</div>` : ""}
              ${(bpReadiness.urgentTrials || []).length ? `<div class="small" style="margin-top:4px;color:var(--danger)">⏰ 待取消试用预警：${bpReadiness.urgentTrials.map((t) => `${esc(t.appName || t.bundleId)} (${esc(t.cancelBy)})`).join("、")} · <a href="#/trials" style="text-decoration:underline">去处理</a></div>` : ""}
            </div>
          </div>` : ""}

          <div class="cap-form-row-2" style="margin-top:14px">
            <div class="form-row" style="margin:0"><label>产品名称</label><input type="text" id="bpNameInp" value="${esc(active.name || "")}"></div>
            <div class="form-row" style="margin:0"><label>Bundle ID 草案</label><input type="text" id="bpBidInp" value="${esc(active.bundleIdDraft || "")}"></div>
            <div class="form-row" style="margin:0"><label>分类</label><input type="text" id="bpCatInp" value="${esc(active.category || "Productivity")}"></div>
            <div class="form-row" style="margin:0"><label>埋点事件前缀</label><input type="text" id="bpPrefixInp" value="${esc(active.analyticsPrefix || "")}"></div>
          </div>
          <div class="form-row" style="margin-top:10px"><label>核心定位</label><textarea id="bpPosInp" rows="2">${esc(active.positioning || "")}</textarea></div>
          <div class="form-row"><label>差异化切入点（与 Apple 4.3 区隔）</label><textarea id="bpDiffInp" rows="2">${esc(active.differentiation || "")}</textarea></div>
          <div class="form-row"><label>MVP 工程边界</label><textarea id="bpMvpInp" rows="2">${esc(active.mvpScope || "")}</textarea></div>

          <div class="bp-section">
            <h3>关联参考竞品（勾选以聚合漏斗、定价与差评机会）</h3>
            <div class="bp-chip-grid" id="bpCompGrid">
              ${S.appsCache.map((a) => `
                <label class="bp-check-pill">
                  <input type="checkbox" value="${esc(a.bundleId)}" ${(active.competitorBundleIds || []).includes(a.bundleId) ? "checked" : ""}>
                  <span>${esc(a.name || a.bundleId)}</span>
                </label>`).join("")}
            </div>
          </div>

          <div class="bp-section">
            <h3>关联专题灵感板</h3>
            <div class="bp-chip-grid" id="bpColGrid">
              ${(collections || []).map((c) => `
                <label class="bp-check-pill">
                  <input type="checkbox" value="${esc(c.id)}" ${(active.collectionIds || []).includes(c.id) ? "checked" : ""}>
                  <span>${esc(c.name)} (${c.itemCount || 0})</span>
                </label>`).join("")}
            </div>
          </div>

          <div class="bp-section">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h3 style="margin:0">StoreKit 2 基准 SKU 方案</h3>
              <div style="display:flex;gap:6px">
                <button type="button" class="btn ghost sm" id="bpAddSkuBtn">＋ 加一档</button>
              </div>
            </div>
            <div style="overflow:auto">
              <table class="bp-sku-table" id="bpSkuTable">
                <thead><tr><th>Product ID</th><th>展示名</th><th>周期</th><th>价格($)</th><th>试用天</th><th>点数</th><th>挽留价($)</th><th>徽标</th><th>说明</th><th>主推</th><th></th></tr></thead>
                <tbody>
                  ${skus.map((s, i) => `
                    <tr data-si="${i}">
                      <td><input type="text" class="sku-pid" value="${esc(s.productId || "")}"></td>
                      <td><input type="text" class="sku-ref" style="width:110px" value="${esc(s.referenceName || "")}" placeholder="如 Yearly Pro"></td>
                      <td>
                        <select class="sku-cycle">
                          ${[["weekly", "周付"], ["monthly", "月付"], ["quarterly", "季付"], ["semiannual", "半年付"], ["annual", "年付"], ["lifetime", "买断"], ["consumable", "消耗点数包"]].map(([v, l]) =>
                            `<option value="${v}" ${s.cycle === v ? "selected" : ""}>${l}</option>`).join("")}
                        </select>
                      </td>
                      <td><input type="number" step="0.01" class="sku-price" style="width:74px" value="${esc(s.price ?? 9.99)}"></td>
                      <td><input type="number" min="0" max="90" class="sku-trial" style="width:56px" value="${esc(s.trialDays ?? 0)}"></td>
                      <td><input type="number" min="1" class="sku-credits" style="width:64px" value="${esc(s.credits ?? "")}" placeholder="-"></td>
                      <td><input type="number" step="0.01" class="sku-disc" style="width:74px" value="${esc(s.discountPrice ?? "")}"></td>
                      <td><input type="text" class="sku-badge" style="width:88px" value="${esc(s.badge || "")}"></td>
                      <td><input type="text" class="sku-desc" style="width:120px" value="${esc(s.description || "")}" placeholder="<=55 字 StoreKit 说明"></td>
                      <td><input type="checkbox" class="sku-prim" ${s.isPrimary ? "checked" : ""}></td>
                      <td><button type="button" class="btn ghost sm sku-del">✕</button></td>
                    </tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>

          <div class="bp-section">
            <h3>试用期配额与高成本接口守护策略 (Trial Guard)</h3>
            <div class="trial-form-grid" style="margin-bottom:10px">
              <div class="form-row" style="margin:0">
                <label for="bpTgFreeQuota">免费用户每日体验配额 (freeDailyQuota)</label>
                <input type="number" id="bpTgFreeQuota" min="0" value="${esc(active.monetization?.trialGuard?.freeDailyQuota ?? 5)}">
              </div>
              <div class="form-row" style="margin:0">
                <label for="bpTgTrialBonus">试用期赠送点数 (trialBonusCredits)</label>
                <input type="number" id="bpTgTrialBonus" min="0" value="${esc(active.monetization?.trialGuard?.trialBonusCredits ?? 0)}">
              </div>
              <div class="form-row" style="margin:0">
                <label for="bpTgPaidBonus">正式付费赠送点数 (paidBonusCredits)</label>
                <input type="number" id="bpTgPaidBonus" min="0" value="${esc(active.monetization?.trialGuard?.paidBonusCredits ?? 3)}">
              </div>
            </div>
            <div class="switch-list" style="margin:0">
              ${iosSwitch("bpTgRequirePaid", active.monetization?.trialGuard?.requirePaidForHighCostApi ?? true, "高成本接口仅限正式付费可用 (requirePaidForHighCostApi)")}
              ${iosSwitch("bpTgHideUpgrade", active.monetization?.trialGuard?.hideUpgradeEntryWhenSubscribed ?? true, "已订阅态隐藏升级付费入口 (hideUpgradeEntryWhenSubscribed)")}
              ${iosSwitch("bpTgAvoidCancelPush", active.monetization?.trialGuard?.avoidProactiveTrialCancelPush ?? true, "避免主动推送诱导取消试用弹窗 (avoidProactiveTrialCancelPush)")}
            </div>
          </div>

          <div class="bp-section">
            <h3>7 类 Placement 竞品覆盖透视</h3>
            <div style="overflow:auto">
              <table class="bp-sku-table">
                <thead><tr><th>触发位</th><th>命中 App 数</th><th>总帧数</th><th>Trial 开关占比</th><th>高频 CTA</th></tr></thead>
                <tbody>
                  ${(matrix || []).map((m) => `
                    <tr>
                      <td><strong>${esc(m.name)}</strong> <span class="muted small">(${esc(m.id)})</span></td>
                      <td>${m.appCount}</td>
                      <td>${m.frameCount}</td>
                      <td>${m.trialToggleRate}%</td>
                      <td>${esc((m.topCtas || []).slice(0, 2).map((x) => `${x.text}(${x.count})`).join(" · ") || "-")}</td>
                    </tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>

          <div class="bp-section">
            <h3>导出 9 件套研发规格包 (specs/)</h3>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input type="text" id="bpSyncRepoInp" placeholder="可选：同步到 ~/repos/<safe_slug>/specs/" style="flex:1;min-width:240px">
              <button type="button" class="btn" id="bpExportBtn">⚡ 一键生成并校验 9 件套</button>
            </div>
            <div id="bpExportMeta" class="small muted" style="margin-top:8px">
              ${(active.exports || []).length ? `最近导出：${esc(active.exports[0].exportedAt)} → <code>${esc(active.exports[0].exportDir)}</code>` : "尚未导出过规格包"}
            </div>
            ${lastExp ? `
              <div style="margin-top:12px">
                <div class="segmented" id="bpPrevTabs">
                  ${[["prd", "01 PRD"], ["stateMachine", "02 状态机"], ["storekit", "03 StoreKit"], ["remoteConfig", "03 RemoteCfg"], ["copyBank", "04 文案库"], ["analyticsSchema", "05 埋点字典"], ["asoChecklist", "06 ASO&审前"], ["designTokens", "07 Tokens"], ["guard43", "08 4.3门禁"]].map(([k, lbl]) =>
                    `<button type="button" data-ptab="${k}" class="${S.blueprints.previewTab === k ? "on" : ""}">${lbl}</button>`).join("")}
                </div>
                <pre class="bp-preview-pre" id="bpPreviewPre"></pre>
              </div>` : ""}
          </div>
        `}
      </div>
    </div>`;

  $("#bpNewForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = ($("#bpNewName")?.value || "").trim();
    const slug = ($("#bpNewSlug")?.value || "").trim() || name;
    if (!name) return;
    try {
      const { blueprint } = await api("blueprints", { method: "POST", body: { name, slug } });
      toast(`已创建蓝图：${blueprint.name}`);
      await renderBlueprints(blueprint.slug);
    } catch (err) { toast(err.message, true); }
  });
  $$(".bp-item", view).forEach((btn) => {
    btn.onclick = () => {
      location.hash = "#/blueprints/" + encodeURIComponent(btn.dataset.slug);
    };
  });

  if (!active) return;

  const collectFormPayload = () => {
    const compIds = $$("#bpCompGrid input:checked", view).map((x) => x.value);
    const colIds = $$("#bpColGrid input:checked", view).map((x) => x.value);
    const rows = $$("#bpSkuTable tbody tr", view).map((tr) => {
      const pid = $(".sku-pid", tr).value.trim();
      const refName = ($(".sku-ref", tr)?.value || "").trim() || pid;
      const discRaw = $(".sku-disc", tr).value.trim();
      const credRaw = ($(".sku-credits", tr)?.value || "").trim();
      const skuObj = {
        productId: pid,
        referenceName: refName,
        cycle: $(".sku-cycle", tr).value,
        price: parseFloat($(".sku-price", tr).value || "9.99"),
        trialDays: parseInt($(".sku-trial", tr).value || "0", 10),
        discountPrice: discRaw === "" ? null : parseFloat(discRaw),
        badge: $(".sku-badge", tr).value.trim(),
        description: ($(".sku-desc", tr)?.value || "").trim(),
        isPrimary: $(".sku-prim", tr).checked,
      };
      if (credRaw !== "") {
        const cv = parseInt(credRaw, 10);
        if (Number.isFinite(cv) && cv >= 1) skuObj.credits = cv;
      }
      return skuObj;
    }).filter((x) => x.productId);
    const parseNonNegInt = (sel, defVal) => {
      const v = parseInt($(sel)?.value ?? "", 10);
      return Number.isFinite(v) && v >= 0 ? v : defVal;
    };
    const tgObj = {
      freeDailyQuota: parseNonNegInt("#bpTgFreeQuota", 5),
      trialBonusCredits: parseNonNegInt("#bpTgTrialBonus", 0),
      paidBonusCredits: parseNonNegInt("#bpTgPaidBonus", 3),
      requirePaidForHighCostApi: !!$("#bpTgRequirePaid")?.checked,
      hideUpgradeEntryWhenSubscribed: !!$("#bpTgHideUpgrade")?.checked,
      avoidProactiveTrialCancelPush: !!$("#bpTgAvoidCancelPush")?.checked,
    };
    return {
      name: $("#bpNameInp").value.trim(),
      bundleIdDraft: $("#bpBidInp").value.trim(),
      category: $("#bpCatInp").value.trim(),
      analyticsPrefix: $("#bpPrefixInp").value.trim(),
      positioning: $("#bpPosInp").value.trim(),
      differentiation: $("#bpDiffInp").value.trim(),
      mvpScope: $("#bpMvpInp").value.trim(),
      competitorBundleIds: compIds,
      collectionIds: colIds,
      monetization: Object.assign({}, active.monetization || {}, { skus: rows, trialGuard: tgObj }),
    };
  };

  $$(".sku-del", view).forEach((b) => { b.onclick = () => b.closest("tr")?.remove(); });
  $("#bpAddSkuBtn")?.addEventListener("click", () => {
    const tbody = $("#bpSkuTable tbody", view);
    if (!tbody) return;
    tbody.insertAdjacentHTML("beforeend", `
      <tr>
        <td><input type="text" class="sku-pid" value="${esc(active.slug)}.custom.pro"></td>
        <td><input type="text" class="sku-ref" style="width:110px" value="Custom Pro" placeholder="如 Yearly Pro"></td>
        <td><select class="sku-cycle"><option value="weekly">周付</option><option value="monthly">月付</option><option value="quarterly">季付</option><option value="semiannual">半年付</option><option value="annual" selected>年付</option><option value="lifetime">买断</option><option value="consumable">消耗点数包</option></select></td>
        <td><input type="number" step="0.01" class="sku-price" style="width:74px" value="29.99"></td>
        <td><input type="number" min="0" max="90" class="sku-trial" style="width:56px" value="3"></td>
        <td><input type="number" min="1" class="sku-credits" style="width:64px" value="" placeholder="-"></td>
        <td><input type="number" step="0.01" class="sku-disc" style="width:74px" value=""></td>
        <td><input type="text" class="sku-badge" style="width:88px" value=""></td>
        <td><input type="text" class="sku-desc" style="width:120px" value="" placeholder="<=55 字 StoreKit 说明"></td>
        <td><input type="checkbox" class="sku-prim"></td>
        <td><button type="button" class="btn ghost sm sku-del">✕</button></td>
      </tr>`);
    $$(".sku-del", tbody).forEach((b) => { b.onclick = () => b.closest("tr")?.remove(); });
  });

  $("#bpGuardBtn")?.addEventListener("click", async () => {
    const btn = $("#bpGuardBtn"), box = $("#bpGuardResult");
    btn.disabled = true; btn.textContent = "检测中…";
    try {
      await api(`blueprints/${encodeURIComponent(active.slug)}`, { method: "PATCH", body: collectFormPayload() });
      const rep = await api("guard/43-check", { method: "POST", body: { blueprintSlug: active.slug } });
      if (box) {
        box.classList.remove("hidden");
        const st = (rep.status || "PASS").toLowerCase();
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>Apple 4.3 视觉与定位防撞脸预检</strong>
            <span class="guard-pill ${st}">${esc(rep.status)} · 风险分 ${rep.maxScore ?? 0}%</span>
          </div>
          <div class="muted small">${esc((rep.recommendations || []).join(" "))}</div>
          ${(rep.competitorComparisons || []).length ? `
            <div class="ux-kpi-row">
              ${rep.competitorComparisons.map((c) => `<span class="ux-kpi">${esc(c.appName)}<strong>风险 ${c.riskScore}% · ΔE(bg=${c.deltaEBackground}, cta=${c.deltaEAccent})</strong></span>`).join("")}
            </div>` : ""}`;
      }
    } catch (e) { toast(e.message, true); }
    btn.disabled = false; btn.textContent = "4.3 预检";
  });
  $("#bpSaveBtn")?.addEventListener("click", async () => {
    try {
      await api(`blueprints/${encodeURIComponent(active.slug)}`, { method: "PATCH", body: collectFormPayload() });
      toast("蓝图已保存");
      await renderBlueprints(active.slug);
    } catch (e) { toast(e.message, true); }
  });
  $("#bpDelBtn")?.addEventListener("click", async () => {
    if (!confirm(`确定删除蓝图「${active.name}」？`)) return;
    try {
      await api(`blueprints/${encodeURIComponent(active.slug)}`, { method: "DELETE" });
      toast("已删除蓝图");
      S.blueprints.activeSlug = "";
      await renderBlueprints("");
    } catch (e) { toast(e.message, true); }
  });
  $("#bpExportBtn")?.addEventListener("click", async () => {
    const btn = $("#bpExportBtn");
    btn.disabled = true; btn.textContent = "生成与校验中…";
    try {
      await api(`blueprints/${encodeURIComponent(active.slug)}`, { method: "PATCH", body: collectFormPayload() });
      const syncSlug = ($("#bpSyncRepoInp")?.value || "").trim();
      const res = await api(`blueprints/${encodeURIComponent(active.slug)}/export`, {
        method: "POST",
        body: { syncToRepoSlug: syncSlug },
      });
      S.blueprints.lastExport = res;
      toast("9 件套规格包生成并通过全部 Schema 校验！");
      await renderBlueprints(active.slug);
    } catch (e) { toast(e.message, true); }
    btn.disabled = false; btn.textContent = "⚡ 一键生成并校验 9 件套";
  });

  const renderPrevContent = () => {
    const pre = $("#bpPreviewPre");
    if (!pre || !lastExp?.previews) return;
    const val = lastExp.previews[S.blueprints.previewTab];
    pre.textContent = typeof val === "string" ? val : JSON.stringify(val, null, 2);
  };
  renderPrevContent();
  $$("#bpPrevTabs button").forEach((b) => {
    b.onclick = () => {
      S.blueprints.previewTab = b.dataset.ptab;
      $$("#bpPrevTabs button").forEach((x) => x.classList.toggle("on", x === b));
      renderPrevContent();
    };
  });
}
