"""P33 离线单文件交互式 HTML 拆解报告生成器（100% 离线、零 CDN、Python 3.9 兼容）。

核心工程特性（对齐 App Research v2 架构）：
1. Finalize 阶段 Dump 压实：剔除冗余过程快照与原始 ocrBoxes 坐标数组，仅保留紧凑结构化数据；
2. 内容哈希去重 + WebP 压缩（默认 max_height=900, Q84）：相同画面共享单一 Base64 节点，体积较原始 PNG 报告大幅瘦身；
3. 交互式复盘视图：支持章节筛选、键盘 ←/→ 逐帧回放、点击热区红点叠加、步骤动作时间轴、浅/深色主题切换；
4. 内置 SOSA 2026 商业化基准对标卡（硬付费墙/多步式/首日退订压力）与机器可读 JSON 块（供 AI Coding Agent 直接消费）。
"""
import base64
import hashlib
import html
import io
import json
from research import design_guard, insights, monetization, telemetry
import os
import re

from PIL import Image

SOSA_2026_BENCHMARKS = {
    "hardPaywallD35": "10.7% (免费增值 2.1%，5.1×)",
    "hardPaywallD60Rpi": "$3.09 (免费增值 $0.38，8.1×)",
    "multiStepPaywallConv": "5.2% (单页 2.7%，行业采用 <3%)",
    "trial3dDay0Cancel": "55.0% (前两日累计 84%)",
    "trialLongConv": "42.5% (17-32天) vs 25.5% (≤4天)",
}


def encode_frame_webp_b64(img_path, max_height=900, quality=84):
    """将单帧缩放并压缩为 WebP Data URI，返回 (content_hash, data_uri, raw_bytes_len, encoded_bytes_len)。"""
    if not img_path or not os.path.isfile(img_path):
        return "", "", 0, 0
    raw_size = os.path.getsize(img_path)
    with Image.open(img_path) as raw_im:
        raw_im.load()
        im = raw_im.convert("RGB")
    w, h = im.size
    mh = max(320, int(max_height or 900))
    if h > mh and h > 0:
        nw = max(160, int(round(w * (mh / float(h)))))
        im = im.resize((nw, mh), Image.LANCZOS)
    buf = io.BytesIO()
    mime = "image/webp"
    try:
        im.save(buf, format="WEBP", quality=max(40, min(95, int(quality or 84))), method=4)
    except Exception:
        buf = io.BytesIO()
        mime = "image/jpeg"
        im.save(buf, format="JPEG", quality=max(50, min(95, int(quality or 84))), optimize=True)
    enc_bytes = buf.getvalue()
    digest = hashlib.sha256(enc_bytes).hexdigest()[:16]
    b64 = base64.b64encode(enc_bytes).decode("ascii")
    return digest, "data:%s;base64,%s" % (mime, b64), raw_size, len(enc_bytes)


def compute_teardown_signals(sess, frames):
    """基于已采集帧与章节提取本次会话的商业化与体验观察指标，便于对照 SOSA 2026 基准。"""
    paywall_frames = []
    onboarding_frames = []
    permission_frames = []
    home_frames = []
    for pos, f in enumerate(frames, 1):
        tags = set(f.get("tags") or [])
        ctype = (f.get("chapterType") or "").lower()
        if "paywall" in tags or "offer" in tags or ctype in ("paywall", "offer"):
            paywall_frames.append(pos)
        if "onboarding" in tags or "quiz" in tags or ctype in ("onboarding", "quiz"):
            onboarding_frames.append(pos)
        if "permission" in tags or ctype == "permission":
            permission_frames.append(pos)
        if "home" in tags or ctype == "home":
            home_frames.append(pos)

    utg = sess.get("utgSummary") or {}
    edges = int(utg.get("edges") or 0)
    ineff = int(utg.get("ineffectiveCount") or 0)
    ineff_rate = round((ineff / float(edges)) * 100.0, 1) if edges > 0 else 0.0
    paywall_style = "未命中付费墙"
    if len(paywall_frames) >= 2:
        paywall_style = "疑似多步/多档付费墙 (%d 帧)" % len(paywall_frames)
    elif len(paywall_frames) == 1:
        paywall_style = "单页付费墙 (1 帧)"

    first_pw = paywall_frames[0] if paywall_frames else None
    first_home = home_frames[0] if home_frames else None
    gate_type = "未观测到付费墙"
    if first_pw is not None:
        if first_home is None or first_pw < first_home:
            gate_type = "前置硬/强付费墙（首页前第 %d 帧出现）" % first_pw
        else:
            gate_type = "免费增值 / 后置付费墙（首页后第 %d 帧出现）" % first_pw

    return {
        "totalFrames": len(frames),
        "onboardingFrames": len(onboarding_frames),
        "permissionPopups": len(permission_frames),
        "paywallFrames": len(paywall_frames),
        "firstPaywallFrame": first_pw,
        "paywallStyle": paywall_style,
        "gateType": gate_type,
        "utgNodes": int(utg.get("nodes") or 0),
        "utgEdges": edges,
        "ineffectiveCount": ineff,
        "ineffectiveRatePct": ineff_rate,
    }


def compact_session_dump(app, sess, frames, image_path_resolver, max_height=900, quality=84):
    """执行 Finalize 压实与内容哈希 WebP 编码，生成单文件报告数据载荷与体积统计。"""
    image_pool = {}
    compact_frames = []
    raw_total = 0
    webp_total = 0

    for f in frames:
        img_path = image_path_resolver(f)
        digest, data_uri, r_len, e_len = encode_frame_webp_b64(img_path, max_height=max_height, quality=quality)
        raw_total += r_len
        if digest and digest not in image_pool:
            image_pool[digest] = data_uri
            webp_total += e_len

        ocr_clean = re.sub(r"\s+", " ", (f.get("ocrText") or "")).strip()[:280]
        na = f.get("nextAction") if isinstance(f.get("nextAction"), dict) else None
        compact_na = None
        if na:
            compact_na = {
                "type": na.get("type") or "click",
                "label": (na.get("label") or "")[:80],
                "t": na.get("t"),
            }
            if na.get("x") is not None and na.get("y") is not None:
                compact_na["x"] = round(float(na["x"]), 3)
                compact_na["y"] = round(float(na["y"]), 3)

        compact_frames.append({
            "idx": f.get("idx"),
            "t": f.get("t", 0.0),
            "tEnd": f.get("tEnd", f.get("t", 0.0)),
            "tags": list(f.get("tags") or []),
            "chapterType": f.get("chapterType") or "",
            "note": (f.get("note") or "")[:200],
            "ocrSummary": ocr_clean,
            "nextAction": compact_na,
            "imgHash": digest,
        })

    compact_chapters = []
    for ch in (sess.get("chapters") or []):
        compact_chapters.append({
            "id": ch.get("id") or "",
            "title": ch.get("title") or ch.get("type") or "未命名章节",
            "type": ch.get("type") or "other",
            "frameIdxs": list(ch.get("frameIdxs") or []),
        })

    signals = compute_teardown_signals(sess, frames)
    payload = {
        "schemaVersion": "app-research-report-v2",
        "app": {
            "name": app.get("name") or app.get("bundleId") or "",
            "bundleId": app.get("bundleId") or "",
            "category": app.get("category") or "",
        },
        "session": {
            "id": sess.get("id") or "",
            "name": sess.get("name") or "",
            "deviceName": sess.get("deviceName") or "",
            "deviceKind": sess.get("deviceKind") or "",
            "deviceSpec": sess.get("deviceSpec"),
            "stopReason": sess.get("stopReason") or "",
            "stopDetail": (sess.get("stopDetail") or "")[:200],
            "videoFile": sess.get("videoFile") or "",
            "videoDuration": sess.get("videoDuration") or 0,
            "startedAt": sess.get("startedAt") or "",
            "endedAt": sess.get("endedAt") or "",
        },
        "signals": signals,
        "sosa2026": SOSA_2026_BENCHMARKS,
        "telemetry": sess.get("telemetrySummary") or None,
        "designTokens": sess.get("designTokensSummary") or None,
        "reviewInsights": sess.get("reviewInsights") or None,
        "paywallAudit312": sess.get("paywallAudit312") or monetization.audit_paywall_compliance_312(frames, sess.get("chapters")),
        "onboardingFriction": sess.get("onboardingFriction") or insights.analyze_onboarding_friction(frames, sess.get("chapters")),
        "utgMermaid": sess.get("utgMermaid") or insights.render_utg_mermaid(frames, sess.get("chapters")),
        "accessibilityAudit": sess.get("accessibilityAudit") or design_guard.audit_accessibility_hig(frames, design_tokens=sess.get("designTokensSummary")),
        "dtcgTokens": sess.get("dtcgTokens") or design_guard.export_dtcg_tokens(sess.get("designTokensSummary"), app_meta=app),
        "privacyManifestAudit": sess.get("privacyManifestAudit") or (telemetry.audit_privacy_manifest_alignment(sess.get("telemetrySummary")) if sess.get("telemetrySummary") else None),
        "chapters": compact_chapters,
        "frames": compact_frames,
        "autoActions": list(sess.get("autoActions") or [])[-40:],
        "imagePool": image_pool,
    }
    stats = {
        "totalFrames": len(frames),
        "uniqueImages": len(image_pool),
        "dedupSavedFrames": max(0, len(frames) - len(image_pool)),
        "rawPngBytes": raw_total,
        "webpBytes": webp_total,
        "savingsPct": round((1.0 - (webp_total / float(raw_total))) * 100.0, 1) if raw_total > 0 else 0.0,
    }
    return payload, stats


def build_session_html_report(app, sess, frames, image_path_resolver, chapter_title="", max_height=900, quality=84):
    """生成 100% 离线单文件交互式 HTML 拆解报告，返回 (html_bytes, stats)。"""
    payload, stats = compact_session_dump(
        app, sess, frames, image_path_resolver, max_height=max_height, quality=quality
    )
    safe_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    title = "%s · %s 交互拆解报告" % (
        app.get("name") or app.get("bundleId") or "App",
        chapter_title or sess.get("name") or sess.get("id") or "Session",
    )
    esc_title = html.escape(title)

    doc = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>%(title)s</title>
<style>
:root {
  --bg:#F6F8FA; --surface:#FFFFFF; --subtle:#F8FAFC; --text:#1B1C1D; --muted:#5F6368;
  --border:#DCE1E7; --blue:#1A73E8; --blue-tint:rgba(26,115,232,.12);
  --red:#D93025; --green:#188038; --green-tint:#E6F4EA; --shadow:0 2px 10px rgba(15,23,42,.06);
}
:root[data-theme="dark"] {
  --bg:#0F1113; --surface:#181A1D; --subtle:#202328; --text:#F3F4F6; --muted:#9AA0A6;
  --border:#2D3238; --blue:#669DF6; --blue-tint:rgba(102,157,246,.18);
  --red:#F28B82; --green:#34D399; --green-tint:rgba(52,211,153,.16); --shadow:0 2px 12px rgba(0,0,0,.35);
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Segoe UI",sans-serif;line-height:1.5}
.topbar{position:sticky;top:0;z-index:20;background:var(--surface);border-bottom:1px solid var(--border);padding:10px 18px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;box-shadow:var(--shadow)}
.brand{font-weight:700;font-size:15px;display:flex;align-items:center;gap:8px}
.pill{font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--blue-tint);color:var(--blue)}
.btn{border:1px solid var(--border);background:var(--surface);color:var(--text);padding:5px 10px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer}
.btn:hover{border-color:var(--blue)}
.wrap{max-width:1280px;margin:0 auto;padding:18px;display:grid;grid-template-columns:280px 1fr 340px;gap:16px}
.panel{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px;box-shadow:var(--shadow)}
.panel h3{font-size:13.5px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center}
.filmstrip{display:flex;flex-direction:column;gap:8px;max-height:74vh;overflow-y:auto;padding-right:4px}
.fitem{display:flex;gap:10px;align-items:center;padding:7px;border:1px solid var(--border);border-radius:8px;cursor:pointer;background:var(--subtle)}
.fitem.active{border-color:var(--blue);background:var(--blue-tint)}
.fitem img{width:44px;height:78px;object-fit:cover;border-radius:4px;background:#111;flex-shrink:0}
.fmeta{min-width:0;font-size:12px}
.fmeta .ft{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fmeta .fs{color:var(--muted);font-size:11px}
.stage-head{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap}
.stage-box{position:relative;margin:0 auto;width:fit-content;max-width:100%%;background:#111;border-radius:12px;overflow:hidden;border:1px solid var(--border)}
.stage-box img{display:block;max-height:68vh;max-width:100%%;height:auto}
.hotspot{position:absolute;width:28px;height:28px;margin:-14px 0 0 -14px;border-radius:50%%;border:3px solid var(--red);background:rgba(217,48,37,.22);box-shadow:0 0 0 6px rgba(217,48,37,.16);pointer-events:none}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.chip{font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--subtle);border:1px solid var(--border)}
.kv{display:grid;grid-template-columns:110px 1fr;gap:6px 8px;font-size:12.5px;margin-bottom:10px}
.kv .k{color:var(--muted)}
.ocr-box{background:var(--subtle);border:1px solid var(--border);border-radius:8px;padding:10px;font-size:12px;color:var(--muted);max-height:140px;overflow-y:auto;white-space:pre-wrap}
.bench{margin-top:12px;padding-top:12px;border-top:1px dashed var(--border)}
.bench-row{font-size:12px;padding:6px 8px;border-radius:6px;background:var(--subtle);margin-bottom:6px;border-left:3px solid var(--blue)}
.bench-row strong{display:block;color:var(--text)}
.filter-bar{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.filter-btn{border:1px solid var(--border);background:var(--subtle);color:var(--muted);font-size:11px;padding:3px 8px;border-radius:999px;cursor:pointer}
.filter-btn.active{background:var(--blue);color:#fff;border-color:var(--blue)}
@media (max-width:1020px){.wrap{grid-template-columns:1fr}.filmstrip{max-height:240px;flex-direction:row;overflow-x:auto}}
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <span>%(title)s</span>
    <span class="pill">离线单文件 · WebP去重</span>
  </div>
  <div style="display:flex;gap:8px;align-items:center">
    <button class="btn" id="prev-btn">← 上一帧</button>
    <button class="btn" id="next-btn">下一帧 →</button>
    <button class="btn" id="theme-btn">深色模式</button>
  </div>
</header>
<main class="wrap">
  <section class="panel">
    <h3><span>流程时间轴</span><span id="frame-counter" style="color:var(--muted);font-weight:500"></span></h3>
    <div class="filter-bar" id="chapter-filters"></div>
    <div class="filmstrip" id="filmstrip"></div>
  </section>
  <section class="panel">
    <div class="stage-head">
      <strong id="stage-title">加载中…</strong>
      <span id="stage-action" class="pill"></span>
    </div>
    <div class="stage-box" id="stage-box">
      <img id="stage-img" alt="当前关键帧" />
      <div class="hotspot" id="hotspot" style="display:none"></div>
    </div>
    <div class="chips" id="stage-tags"></div>
    <div class="ocr-box" id="stage-ocr"></div>
  </section>
  <section class="panel">
    <h3><span>拆解洞察 &amp; SOSA 2026 对标</span></h3>
    <div class="kv" id="session-kv"></div>
    <div class="bench" id="telemetry-box" style="display:none"></div>
    <div class="bench" id="design-box" style="display:none"></div>
    <div class="bench" id="reviews-box" style="display:none"></div>
    <div class="bench" id="pw312-box" style="display:none"></div>
    <div class="bench" id="friction-box" style="display:none"></div>
    <div class="bench" id="mermaid-box" style="display:none"></div>
    <div class="bench" id="a11y-box" style="display:none"></div>
    <div class="bench" id="dtcg-box" style="display:none"></div>
    <div class="bench" id="xcprivacy-box" style="display:none"></div>
    <div class="bench" id="sosa-bench"></div>
  </section>
</main>
<script id="app-research-session-dump" type="application/json">%(payload)s</script>
<script>
(function(){
  const D = JSON.parse(document.getElementById("app-research-session-dump").textContent);
  let activeFilter = "all";
  let curIdx = 0;
  function visibleFrames(){
    if(activeFilter === "all") return D.frames;
    const ch = D.chapters.find(c => c.id === activeFilter);
    if(!ch) return D.frames;
    const set = new Set(ch.frameIdxs);
    return D.frames.filter(f => set.has(f.idx));
  }
  function renderFilters(){
    const el = document.getElementById("chapter-filters");
    const items = [{id:"all", title:"全部 ("+D.frames.length+")"}].concat(D.chapters.map(c => ({id:c.id, title:c.title+" ("+c.frameIdxs.length+")"})));
    el.innerHTML = "";
    items.forEach(it => {
      const b = document.createElement("button");
      b.className = "filter-btn" + (activeFilter === it.id ? " active" : "");
      b.textContent = it.title;
      b.onclick = () => { activeFilter = it.id; curIdx = 0; renderFilters(); renderList(); renderStage(); };
      el.appendChild(b);
    });
  }
  function renderList(){
    const list = visibleFrames();
    const el = document.getElementById("filmstrip");
    document.getElementById("frame-counter").textContent = (curIdx+1) + " / " + list.length;
    el.innerHTML = "";
    list.forEach((f, i) => {
      const div = document.createElement("div");
      div.className = "fitem" + (i === curIdx ? " active" : "");
      const src = D.imagePool[f.imgHash] || "";
      div.innerHTML = `<img src="${src}" alt="F${f.idx}" /><div class="fmeta"><div class="ft">#${f.idx} · ${(f.tags||[]).join("/") || f.chapterType || "页面"}</div><div class="fs">${f.t}s${f.nextAction ? " → " + f.nextAction.label : ""}</div></div>`;
      div.onclick = () => { curIdx = i; renderList(); renderStage(); };
      el.appendChild(div);
    });
  }
  function renderStage(){
    const list = visibleFrames();
    if(!list.length) return;
    const f = list[Math.min(curIdx, list.length-1)];
    document.getElementById("stage-title").textContent = `帧 #${f.idx} · ${f.t}s – ${f.tEnd}s`;
    const actEl = document.getElementById("stage-action");
    actEl.textContent = f.nextAction ? `${f.nextAction.type}: ${f.nextAction.label || "点击"}` : "终点帧 / 无后续动作";
    document.getElementById("stage-img").src = D.imagePool[f.imgHash] || "";
    const hs = document.getElementById("hotspot");
    if(f.nextAction && f.nextAction.x != null && f.nextAction.y != null){
      hs.style.display = "block";
      hs.style.left = (f.nextAction.x * 100) + "%%";
      hs.style.top = (f.nextAction.y * 100) + "%%";
    } else {
      hs.style.display = "none";
    }
    const tagsEl = document.getElementById("stage-tags");
    tagsEl.innerHTML = (f.tags || []).map(t => `<span class="chip">${t}</span>`).join("") + (f.note ? `<span class="chip">${f.note}</span>` : "");
    document.getElementById("stage-ocr").textContent = f.ocrSummary || "（本帧无 OCR 文案）";
  }
  function renderInsights(){
    const s = D.signals || {};
    const kv = document.getElementById("session-kv");
    const rows = [
      ["目标应用", `${D.app.name} (${D.app.bundleId})`],
      ["采集设备", `${D.session.deviceName || "-"} (${D.session.deviceKind || "-"})`],
      ["终止原因", D.session.stopReason || "-"],
      ["付费墙位置", s.gateType || "-"],
      ["付费墙形态", s.paywallStyle || "-"],
      ["引导/权限", `引导 ${s.onboardingFrames||0} 帧 · 权限 ${s.permissionPopups||0} 次`],
      ["UTG 覆盖", `${s.utgNodes||0} 节点 / ${s.utgEdges||0} 边 (无效 ${s.ineffectiveRatePct||0}%%)`],
    ];
    kv.innerHTML = rows.map(([k,v]) => `<div class="k">${k}</div><div>${v}</div>`).join("");
    const tel = D.telemetry;
    const telEl = document.getElementById("telemetry-box");
    if(tel && tel.detectedSdks && tel.detectedSdks.length){
      telEl.style.display = "block";
      const badges = tel.detectedSdks.map(x => `<span class="chip" title="${(x.chapters||[]).join(' / ')}">${x.sdk} · ${x.categoryLabel||x.category}</span>`).join("");
      const aiNote = (tel.aiBackends && tel.aiBackends.length)
        ? `<div style="margin-top:6px;font-size:12px"><b>AI 推理后端：</b>${tel.aiBackends.map(x => `${x.sdk} (${Number(x.firstT||0).toFixed(1)}s)`).join(" · ")}</div>`
        : "";
      const earlyNote = (tel.prePermissionTrackers && tel.prePermissionTrackers.length)
        ? `<div style="margin-top:6px;font-size:12px;color:#d97706"><b>权限前触发归因：</b>${tel.prePermissionTrackers.map(x => `${x.sdk} (${Number(x.firstT||0).toFixed(1)}s)`).join(" · ")}</div>`
        : "";
      telEl.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px">商业化、归因与 AI SDK 指纹（零解密 SNI/DNS）</div><div class="chips">${badges}</div>${aiNote}${earlyNote}`;
    }
    const dt = D.designTokens;
    const dtEl = document.getElementById("design-box");
    if(dt && dt.primaryAccent){
      dtEl.style.display = "block";
      dtEl.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px">视觉 Token 摘要</div><div class="chips"><span class="chip">背景 ${dt.background||'-'}</span><span class="chip">主色 ${dt.primaryAccent||'-'}</span><span class="chip">对比度 ${dt.contrastRatio||'-'}:1</span></div>`;
    }
    const ri = D.reviewInsights;
    const riEl = document.getElementById("reviews-box");
    if(ri && ri.chapterHotspots && ri.chapterHotspots.length){
      riEl.style.display = "block";
      const rowsHtml = ri.chapterHotspots.slice(0,4).map(h => `<div class="bench-row"><strong>${h.chapterTitle} (${h.painCount} 条低分痛点)</strong>${(h.topPains||[]).map(p=>p.painLabel).join(' · ')}</div>`).join("");
      riEl.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px">竞品 1–2 星差评章节热点</div>${rowsHtml}`;
    }
    const pw312 = D.paywallAudit312;
    const pw312El = document.getElementById("pw312-box");
    if(pw312 && pw312.paywallFrameCount > 0){
      pw312El.style.display = "block";
      const color = pw312.riskLevel === "high" ? "#dc2626" : (pw312.riskLevel === "medium" ? "#d97706" : "#16a34a");
      const items = (pw312.findings && pw312.findings.length)
        ? pw312.findings.map(x => `<div class="bench-row"><strong>[${x.guideline}] ${x.title}</strong>${x.detail}</div>`).join("")
        : `<div class="bench-row"><strong>全部 6 项 3.1.2 规则通过</strong>未发现常见付费墙拒审暗模式。</div>`;
      pw312El.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px;color:${color}">App Store 3.1.2 付费墙合规审计（风险分 ${pw312.riskScore}/100）</div>${items}`;
    }
    const fr = D.onboardingFriction;
    const frEl = document.getElementById("friction-box");
    if(fr && fr.totalFrames > 0){
      frEl.style.display = "block";
      const fColor = fr.frictionLevel === "high" ? "#dc2626" : (fr.frictionLevel === "medium" ? "#d97706" : "#16a34a");
      const fItems = (fr.flags && fr.flags.length)
        ? fr.flags.map(x => `<div class="bench-row"><strong>${x.title}</strong>${x.detail}</div>`).join("")
        : `<div class="bench-row"><strong>低摩擦首启路径</strong>未检测到明显流失阻塞点。</div>`;
      frEl.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px;color:${fColor}">首启摩擦度与 TTV（摩擦分 ${fr.frictionScore}/100 · 阻力墙 ${fr.wallCountBeforeValue||0} 道）</div>${fItems}`;
    }
    const mm = D.utgMermaid;
    const mmEl = document.getElementById("mermaid-box");
    if(mm){
      mmEl.style.display = "block";
      mmEl.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span style="font-size:12.5px;font-weight:700">Mermaid UTG 流程图</span><button class="btn" id="copy-mermaid-btn" style="padding:2px 8px;font-size:11px">复制 Mermaid</button></div><pre class="ocr-box" id="mermaid-code" style="max-height:130px;font-size:11px"></pre>`;
      document.getElementById("mermaid-code").textContent = mm;
      const cbtn = document.getElementById("copy-mermaid-btn");
      cbtn.onclick = () => {
        if(navigator.clipboard){ navigator.clipboard.writeText(mm).then(() => { cbtn.textContent = "已复制"; setTimeout(() => cbtn.textContent = "复制 Mermaid", 1500); }); }
      };
    }
    const a11y = D.accessibilityAudit;
    const a11yEl = document.getElementById("a11y-box");
    if(a11y && ((a11y.inspectedControls || 0) > 0 || (a11y.findings && a11y.findings.length))){
      a11yEl.style.display = "block";
      const aColor = a11y.status === "fail" ? "#dc2626" : (a11y.status === "warn" ? "#d97706" : "#16a34a");
      const aItems = (a11y.findings && a11y.findings.length)
        ? a11y.findings.map(x => `<div class="bench-row"><strong>[${x.standard}] ${x.title}</strong>${x.detail}</div>`).join("")
        : `<div class="bench-row"><strong>全部 5 项 HIG / WCAG 检查通过</strong>未发现 44pt 热区、VoiceOver 或对比度问题。</div>`;
      a11yEl.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px;color:${aColor}">Apple HIG &amp; WCAG 无障碍审计（${a11y.a11yScore}/100）</div>${aItems}`;
    }
    const dtcg = D.dtcgTokens;
    const dtcgEl = document.getElementById("dtcg-box");
    if(dtcg && dtcg.color){
      dtcgEl.style.display = "block";
      const dtcgText = JSON.stringify(dtcg, null, 2);
      dtcgEl.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span style="font-size:12.5px;font-weight:700">W3C Design Tokens (DTCG)</span><button class="btn" id="copy-dtcg-btn" style="padding:2px 8px;font-size:11px">复制 DTCG JSON</button></div><pre class="ocr-box" id="dtcg-code" style="max-height:130px;font-size:11px"></pre>`;
      document.getElementById("dtcg-code").textContent = dtcgText;
      const dbtn = document.getElementById("copy-dtcg-btn");
      dbtn.onclick = () => {
        if(navigator.clipboard){ navigator.clipboard.writeText(dtcgText).then(() => { dbtn.textContent = "已复制"; setTimeout(() => dbtn.textContent = "复制 DTCG JSON", 1500); }); }
      };
    }
    const xc = D.privacyManifestAudit;
    const xcEl = document.getElementById("xcprivacy-box");
    if(xc && ((xc.observedTrackingDomains && xc.observedTrackingDomains.length) || (xc.aiConsentReminder && xc.aiConsentReminder.length))){
      xcEl.style.display = "block";
      const xColor = xc.status === "fail" ? "#dc2626" : (xc.status === "warn" ? "#d97706" : "#16a34a");
      const doms = (xc.observedTrackingDomains || []).join(", ") || "无";
      const aiRem = (xc.aiConsentReminder || []).join(", ");
      xcEl.innerHTML = `<div style="font-size:12.5px;font-weight:700;margin-bottom:6px;color:${xColor}">PrivacyInfo.xcprivacy 追踪域名核验（${xc.status.toUpperCase()}）</div><div class="bench-row"><strong>建议声明 NSPrivacyTrackingDomains</strong>${doms}</div>` + (aiRem ? `<div class="bench-row"><strong>AI 第三方数据同意提醒</strong>观测到 ${aiRem}，提审前请核查隐私披露与用户授权提示。</div>` : "");
    }
    const b = D.sosa2026 || {};
    document.getElementById("sosa-bench").innerHTML = `
      <div style="font-size:12.5px;font-weight:700;margin-bottom:8px">SOSA 2026 订阅商业化基准</div>
      <div class="bench-row"><strong>硬付费墙 vs 免费增值 (D35)</strong>${b.hardPaywallD35 || ""}</div>
      <div class="bench-row"><strong>单次安装收入 (D60 RPI)</strong>${b.hardPaywallD60Rpi || ""}</div>
      <div class="bench-row"><strong>多步式 vs 单页付费墙</strong>${b.multiStepPaywallConv || ""}</div>
      <div class="bench-row"><strong>3天试用首日 (Day 0) 退订</strong>${b.trial3dDay0Cancel || ""}</div>
      <div class="bench-row"><strong>长试用 vs 超短试用转化</strong>${b.trialLongConv || ""}</div>
    `;
  }
  function step(delta){
    const list = visibleFrames();
    if(!list.length) return;
    curIdx = (curIdx + delta + list.length) %% list.length;
    renderList(); renderStage();
  }
  document.getElementById("prev-btn").onclick = () => step(-1);
  document.getElementById("next-btn").onclick = () => step(1);
  document.addEventListener("keydown", e => { if(e.key==="ArrowLeft") step(-1); if(e.key==="ArrowRight") step(1); });
  document.getElementById("theme-btn").onclick = () => {
    const r = document.documentElement;
    const dark = r.getAttribute("data-theme") === "dark";
    r.setAttribute("data-theme", dark ? "light" : "dark");
    document.getElementById("theme-btn").textContent = dark ? "深色模式" : "浅色模式";
  };
  renderFilters(); renderList(); renderStage(); renderInsights();
})();
</script>
</body>
</html>""" % {"title": esc_title, "payload": safe_json}

    html_bytes = doc.encode("utf-8")
    stats["htmlBytes"] = len(html_bytes)
    return html_bytes, stats
