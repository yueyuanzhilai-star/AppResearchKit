"""UX 动效与交互反推引擎（100% 本地离线，Python 3.9 兼容）。

基于已有 ocrBoxes 归一化坐标框与录屏帧时序，提取：
1. 去重交互路由状态机（逻辑状态节点 + 有向转移边 + Mermaid stateDiagram-v2）
2. 多语 Quiz 诊断问卷决策树（题干、选项聚类、单/多选、选中路径反推）
3. 双层微帧延迟测算（L1 帧级毫秒计算 + L2 原视频 5fps 局部窗口精测关闭按钮延迟与假加载时长）
"""
import copy
import json
import os
import re
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageFilter, ImageStat

from . import capture, chapters, store

_STATUS_BAR_RE = re.compile(r"^(\d{1,2}:\d{2}|100%?|\d{1,2}%|5g|4g|lte|wifi|wi-fi|•+)$", re.I)
_CLOSE_TOKENS = {
    "×", "✕", "✖", "x", "close", "skip", "dismiss", "later", "not now", "no thanks",
    "maybe later", "跳过", "跳過", "关闭", "關閉", "暂不", "暫不", "閉じる", "スキップ",
    "닫기", "건너뛰기", "cerrar", "omitir",
}
_CTA_WORDS = (
    "continue", "next", "get started", "start", "try", "subscribe", "unlock", "claim",
    "agree", "allow", "confirm", "done", "finish", "proceed",
    "继续", "繼續", "下一步", "开始", "開始", "立即", "免费试用", "免費試用", "确认", "確認",
    "続ける", "次へ", "始める", "無料で試す", "계속", "다음", "시작", "continuar", "siguiente",
)
_MULTI_SELECT_WORDS = (
    "select all", "multiple", "choose all", "all that apply",
    "多选", "多選", "可多选", "可多選", "複数", "すべて選択", "복수", "varios",
)
_FAKE_LOAD_PCT_RE = re.compile(r"\b\d{1,3}\s*%")


def _norm_boxes(frame):
    """返回标准化坐标框列表，按从上到下、从左到右排序。"""
    raw = (frame or {}).get("ocrBoxes") or []
    out = []
    for b in raw:
        if not isinstance(b, dict):
            continue
        txt = str(b.get("t") if b.get("t") is not None else (b.get("text") or "")).strip()
        if not txt:
            continue
        try:
            x = float(b.get("x") or 0.0)
            y = float(b.get("y") or 0.0)
            w = float(b.get("w") or 0.0)
            h = float(b.get("h") or 0.0)
        except (TypeError, ValueError):
            continue
        out.append({"t": txt, "x": x, "y": y, "w": w, "h": h})
    if out:
        out.sort(key=lambda item: (round(item["y"], 2), round(item["x"], 2)))
        return out
    lines = [ln.strip() for ln in ((frame or {}).get("ocrText") or "").splitlines() if ln.strip()]
    n = len(lines)
    for i, ln in enumerate(lines):
        y = round(0.10 + 0.80 * (i / float(max(1, n - 1))) if n > 1 else 0.50, 3)
        out.append({"t": ln, "x": 0.5, "y": y, "w": 0.6, "h": 0.035, "_synthetic": True})
    return out


def _is_close_box(box, y_limit=0.22):
    """判断单个坐标框是否属于顶部关闭/跳过热区。"""
    if not box or box.get("y", 1.0) > y_limit:
        return False
    tl = re.sub(r"\s+", " ", (box.get("t") or "")).strip().lower()
    if tl in _CLOSE_TOKENS:
        return True
    if len(tl) <= 2 and tl in ("x", "×", "✕", "✖", "+"):
        return True
    if len(tl) <= 14 and any(k in tl for k in ("skip", "close", "スキップ", "閉じる", "跳过", "跳過", "关闭", "關閉")):
        # 右上角或左上角小按钮
        if box.get("x", 0.5) <= 0.35 or box.get("x", 0.5) >= 0.65:
            return True
    return False


def _detect_close_in_frame(frame):
    """检测帧顶部是否存在显式关闭/跳过文案及其所在角落。"""
    for b in _norm_boxes(frame):
        if _is_close_box(b, y_limit=0.22):
            x = float(b.get("x") or 0.5)
            corner = "top-left" if x < 0.35 else ("top-right" if x > 0.65 else "top-center")
            return True, corner, (b.get("t") or "").strip()
    return False, "none", ""


def _meaningful_tokens(frame, app_name=""):
    """提取过滤状态栏与顶部 App 名称干扰后的文案 token 集合。"""
    app_l = (app_name or "").strip().lower()
    toks = set()
    for b in _norm_boxes(frame):
        txt = (b.get("t") or "").strip()
        tl = txt.lower()
        if not tl or _STATUS_BAR_RE.match(tl):
            continue
        if b.get("y", 0.5) < 0.06 and app_l and (tl in app_l or app_l in tl):
            continue
        # 剥离百分比以防止假加载读数变化把同一页面拆碎
        tl_clean = _FAKE_LOAD_PCT_RE.sub("", tl).strip()
        if not tl_clean:
            continue
        # 既保留整行（去空白）也保留切分 token，兼顾中日韩无空格文本与英文分词
        toks.add(re.sub(r"\s+", "", tl_clean)[:24])
        for w in re.findall(r"[a-z0-9]{2,}|[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]{2,}", tl_clean):
            toks.add(w)
    return toks


def _token_jaccard(sa, sb):
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / float(union) if union else 0.0


def _same_logical_screen(prev_f, cur_f, prev_toks, cur_toks):
    """判定两连续帧是否属于同一逻辑页面（加载微帧、关闭按钮淡入或轻度动效）。"""
    ct_a = prev_f.get("chapterType") or ""
    ct_b = cur_f.get("chapterType") or ""
    if ct_a != ct_b:
        return False

    # 连续定制加载页直接归并为同一逻辑加载态
    if ct_a == "personalizing" or (
        "fake_loading" in (prev_f.get("patterns") or [])
        and "fake_loading" in (cur_f.get("patterns") or [])
    ):
        return True

    # 不同变现触发位不合并
    if (prev_f.get("placement") or "") != (cur_f.get("placement") or ""):
        return False

    jac = _token_jaccard(prev_toks, cur_toks)
    if jac >= 0.72:
        return True

    # 子集包含（例如上一帧动画刚起只有标题，下一帧文案/关闭按钮全部出来）
    dt = float(cur_f.get("t") or 0.0) - float(prev_f.get("t") or 0.0)
    if prev_toks and cur_toks:
        overlap_min = len(prev_toks & cur_toks) / float(min(len(prev_toks), len(cur_toks)))
        if overlap_min >= 0.80 and dt <= 2.2:
            return True

    # 极短过渡空白/仅顶部标题微帧（间隔 < 1.2s）
    if dt < 1.2 and (len(prev_toks) <= 2 or len(cur_toks) <= 2):
        return True

    return False


def _short_label(raw_text, fallback="Step"):
    for ln in (raw_text or "").splitlines():
        s = re.sub(r"\s+", " ", ln).strip()
        if len(s) >= 2 and not _STATUS_BAR_RE.match(s.lower()):
            return s[:30] + ("…" if len(s) > 30 else "")
    return fallback


def _sanitize_mmd_text(txt, max_len=34):
    s = re.sub(r"[\r\n\"`:;{}\[\]<>|]+", " ", str(txt or ""))
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_len:
        s = s[:max_len - 1].rstrip() + "…"
    return s or "Step"


def _pick_box_by_region(frame, y_min, y_max, prefer_cta=False):
    cands = []
    for b in _norm_boxes(frame):
        txt = (b.get("t") or "").strip()
        tl = txt.lower()
        if not txt or _STATUS_BAR_RE.match(tl) or _is_close_box(b, y_limit=0.25):
            continue
        if y_min <= b["y"] <= y_max:
            score = b["w"] * 2.0 + b["h"] * 4.0
            if prefer_cta and any(k in tl for k in _CTA_WORDS):
                score += 5.0
            cands.append((score, b))
    if not cands:
        return None
    cands.sort(key=lambda it: it[0], reverse=True)
    return cands[0][1]


def extract_session_state_machine(sess, app=None):
    """提取去重逻辑状态节点、交互有向边与 Mermaid stateDiagram-v2。"""
    if not sess:
        return {
            "nodeCount": 0,
            "rawFrameCount": 0,
            "onboardingNodeCount": 0,
            "quizNodeCount": 0,
            "nodes": [],
            "edges": [],
            "mermaid": "stateDiagram-v2\n    [*] --> Empty: NoFrames\n",
        }

    s_work = copy.deepcopy(sess)
    if not s_work.get("chapters"):
        chapters.analyze_session(s_work)

    vis = [f for f in (s_work.get("frames") or []) if not f.get("hidden")]
    if not vis:
        return {
            "nodeCount": 0,
            "rawFrameCount": 0,
            "onboardingNodeCount": 0,
            "quizNodeCount": 0,
            "nodes": [],
            "edges": [],
            "mermaid": "stateDiagram-v2\n    [*] --> Empty: NoFrames\n",
        }

    app_name = (app or {}).get("name") or ""
    groups = []
    prev_toks = set()
    for pos, f in enumerate(vis):
        cur_toks = _meaningful_tokens(f, app_name=app_name)
        if groups and _same_logical_screen(vis[pos - 1], f, prev_toks, cur_toks):
            groups[-1]["frames"].append(f)
        else:
            groups.append({"frames": [f]})
        prev_toks = cur_toks

    nodes = []
    cold_types = {"splash", "value_prop", "quiz", "personalizing", "warmup", "permission", "signup"}
    type_counts = {}
    for idx_n, g in enumerate(groups, 1):
        flist = g["frames"]
        first_f = flist[0]
        last_f = flist[-1]
        # 选取文本最丰富的一帧作为代表帧
        rep_f = max(flist, key=lambda x: len((x.get("ocrText") or "").strip()))
        ct = rep_f.get("chapterType") or first_f.get("chapterType") or "value_prop"
        type_counts[ct] = type_counts.get(ct, 0) + 1
        state_id = "S%02d_%s" % (idx_n, re.sub(r"[^A-Za-z0-9_]", "_", ct))

        t_start = float(first_f.get("t") or 0.0)
        t_end = last_f.get("tEnd")
        if t_end is None:
            t_end = float(last_f.get("t") or t_start) + 1.0
        t_end = max(t_start + 0.2, float(t_end))

        pats = []
        has_close = False
        close_corner = "none"
        placement = ""
        for fr in flist:
            for p in (fr.get("patterns") or []):
                if p not in pats:
                    pats.append(p)
            if not placement and fr.get("placement"):
                placement = fr.get("placement")
            hc, cc, _ = _detect_close_in_frame(fr)
            if hc and not has_close:
                has_close = True
                close_corner = cc

        ch_name = (chapters.CHAPTER_TYPE_MAP.get(ct) or {}).get("name") or ct
        snippet = _short_label(rep_f.get("ocrText") or "", fallback=ch_name)
        nodes.append({
            "id": state_id,
            "stateId": state_id,
            "seq": idx_n,
            "chapterType": ct,
            "chapterName": ch_name,
            "label": "%s · %s" % (ch_name, snippet),
            "frameIdxs": [fr["idx"] for fr in flist],
            "repFrameIdx": rep_f["idx"],
            "tStart": round(t_start, 2),
            "tEnd": round(t_end, 2),
            "dwellSec": round(max(0.0, t_end - t_start), 2),
            "placement": placement,
            "patterns": pats,
            "sampleText": (rep_f.get("ocrText") or "")[:240],
            "hasCloseButton": has_close,
            "closeCorner": close_corner,
            "_lastFrame": last_f,
            "_repFrame": rep_f,
        })

    # 构建相邻节点有向转移边
    edges = []
    for i in range(len(nodes) - 1):
        src = nodes[i]
        dst = nodes[i + 1]
        last_f = src["_lastFrame"]
        rep_f = src["_repFrame"]
        na = last_f.get("nextAction") or rep_f.get("nextAction") or {}

        action_type = "cta_tap"
        trigger_text = ""
        tap_point = None
        confidence = "inferred"

        if na and (na.get("label") or na.get("x") is not None):
            trigger_text = (na.get("label") or na.get("type") or "Tap").strip()[:32]
            if na.get("x") is not None and na.get("y") is not None:
                try:
                    tap_point = {"x": round(float(na["x"]), 3), "y": round(float(na["y"]), 3)}
                except (TypeError, ValueError):
                    tap_point = None
            confidence = "recorded"
            tl_na = trigger_text.lower()
            is_purchase_tap = any(k in tl_na for k in (
                "subscribe", "free trial", "start trial", "start free", "unlock", "upgrade", "buy", "purchase", "claim",
                "订阅", "訂閱", "试用", "試用", "开通", "開通", "解锁", "解鎖", "购买", "購買",
            ))
            if tl_na in _CLOSE_TOKENS:
                action_type = "dismiss_close"
            elif src["chapterType"] in ("paywall", "exit_offer"):
                if dst["chapterType"] == "post_purchase" or is_purchase_tap:
                    action_type = "purchase_cta"
                else:
                    action_type = "dismiss_close"
            elif src["chapterType"] == "quiz":
                action_type = "option_select"
            elif dst["chapterType"] == "permission":
                action_type = "system_prompt"
        else:
            if src["chapterType"] in ("paywall", "exit_offer") and dst["chapterType"] in (
                "exit_offer", "home", "feature", "value_prop", "settings"
            ):
                action_type = "dismiss_close"
                for fr in (last_f, rep_f):
                    hc, _, ctxt = _detect_close_in_frame(fr)
                    if hc:
                        trigger_text = ctxt or "Close"
                        break
                if not trigger_text:
                    trigger_text = "Dismiss / Skip"
            elif src["chapterType"] == "quiz":
                action_type = "option_select"
                opt_box = _pick_box_by_region(rep_f, 0.24, 0.80, prefer_cta=False)
                if opt_box:
                    trigger_text = opt_box["t"][:28]
                    tap_point = {"x": round(opt_box["x"], 3), "y": round(opt_box["y"], 3)}
                else:
                    trigger_text = "Select Option"
            elif src["chapterType"] == "personalizing":
                action_type = "auto_advance"
                trigger_text = "Auto Complete (%.1fs)" % src["dwellSec"]
            elif dst["chapterType"] == "permission":
                action_type = "system_prompt"
                cta_box = _pick_box_by_region(rep_f, 0.68, 0.96, prefer_cta=True)
                trigger_text = (cta_box["t"][:28] if cta_box else "Prompt Permission")
                if cta_box:
                    tap_point = {"x": round(cta_box["x"], 3), "y": round(cta_box["y"], 3)}
            else:
                action_type = "cta_tap"
                cta_box = _pick_box_by_region(rep_f, 0.68, 0.96, prefer_cta=True)
                if cta_box:
                    trigger_text = cta_box["t"][:28]
                    tap_point = {"x": round(cta_box["x"], 3), "y": round(cta_box["y"], 3)}
                else:
                    trigger_text = "Next"

        edges.append({
            "from": src["id"],
            "to": dst["id"],
            "actionType": action_type,
            "triggerText": trigger_text or action_type,
            "tapPoint": tap_point,
            "dwellSec": src["dwellSec"],
            "confidence": confidence,
        })

    # 统计去重后的有效冷启动与问卷节点数
    first_stop = next(
        (i for i, n in enumerate(nodes) if n["chapterType"] in ("paywall", "exit_offer", "home")),
        len(nodes),
    )
    ob_node_count = sum(1 for n in nodes[:first_stop] if n["chapterType"] in cold_types)
    quiz_node_count = sum(1 for n in nodes if n["chapterType"] == "quiz")

    # 清理内部临时字段，并生成合法 Mermaid stateDiagram-v2
    clean_nodes = []
    mmd_lines = [
        "%% " + ("Clean-Room UX Interactive State Machine (%d logical states from %d raw frames)" % (len(nodes), len(vis))),
        "stateDiagram-v2",
    ]
    for n in nodes:
        n_clean = {k: v for k, v in n.items() if not k.startswith("_")}
        clean_nodes.append(n_clean)
        mmd_lines.append('    state "%s (%.1fs)" as %s' % (_sanitize_mmd_text(n["label"], 36), n["dwellSec"], n["id"]))
    mmd_lines.append("    [*] --> %s: Launch" % clean_nodes[0]["id"])
    for e in edges:
        mmd_lines.append("    %s --> %s: %s (%s)" % (
            e["from"],
            e["to"],
            _sanitize_mmd_text(e["triggerText"], 28),
            e["actionType"],
        ))
    mmd_lines.append("    %s --> [*]" % clean_nodes[-1]["id"])

    return {
        "nodeCount": len(clean_nodes),
        "rawFrameCount": len(vis),
        "onboardingNodeCount": ob_node_count,
        "quizNodeCount": quiz_node_count,
        "nodes": clean_nodes,
        "edges": edges,
        "mermaid": "\n".join(mmd_lines) + "\n",
    }


def extract_quiz_tree(sess):
    """从 Quiz 诊断问卷帧中基于 ocrBoxes 空间聚类抽取结构化题干、选项与决策分支。"""
    if not sess:
        return {"questionCount": 0, "questions": [], "branches": []}
    s_work = copy.deepcopy(sess)
    if not s_work.get("chapters"):
        chapters.analyze_session(s_work)

    vis = [f for f in (s_work.get("frames") or []) if not f.get("hidden")]
    if not vis:
        return {"questionCount": 0, "questions": [], "branches": []}

    raw_q_frames = []
    for pos, f in enumerate(vis):
        ct = f.get("chapterType") or ""
        txt = f.get("ocrText") or ""
        if ct == "quiz" or (ct not in ("paywall", "exit_offer", "home", "settings") and chapters.is_quiz_text(txt)):
            raw_q_frames.append((pos, f))

    if not raw_q_frames:
        return {"questionCount": 0, "questions": [], "branches": []}

    # 对同一题干的连拍微帧去重，保留文字最全帧
    dedup_q = []
    prev_toks = set()
    for pos, f in raw_q_frames:
        toks = _meaningful_tokens(f)
        if dedup_q and _token_jaccard(prev_toks, toks) >= 0.72:
            if len((f.get("ocrText") or "").strip()) > len((dedup_q[-1][1].get("ocrText") or "").strip()):
                dedup_q[-1] = (pos, f)
        else:
            dedup_q.append((pos, f))
        prev_toks = toks

    questions = []
    for q_idx, (pos, f) in enumerate(dedup_q, 1):
        boxes = _norm_boxes(f)
        skippable, _, _ = _detect_close_in_frame(f)

        # 1. 题干区：顶部 y <= 0.34 内非状态栏、非关闭，遇到间距断开或问句已收口后留给选项区
        q_boxes = []
        has_q_mark = False
        for b in boxes:
            tl = b["t"].strip().lower()
            if _STATUS_BAR_RE.match(tl) or _is_close_box(b, y_limit=0.22):
                continue
            if b["y"] > 0.34:
                break
            # 忽略极顶部极小 App 标题（通常 y < 0.055）
            if b["y"] < 0.055 and len(b["t"]) <= 24 and ("?" not in tl and "？" not in tl):
                continue
            # 若已有题干问句行，且与当前框间距明显拉开（> 0.07）且当前框非副标题说明，则判定进入选项区
            if q_boxes and has_q_mark and (b["y"] - q_boxes[-1]["y"] > 0.07) and ("?" not in tl and "？" not in tl):
                if len(b["t"].strip()) <= 26:
                    break
            q_boxes.append(b)
            if "?" in tl or "？" in tl or "¿" in tl:
                has_q_mark = True
            if len(q_boxes) >= 3:
                break
        question_text = " ".join(b["t"].strip() for b in q_boxes).strip()
        if not question_text:
            question_text = _short_label(f.get("ocrText") or "", fallback="Question %d" % q_idx)

        # 2. 底部 CTA 按钮
        cta_box = _pick_box_by_region(f, 0.78, 0.96, prefer_cta=True)
        cta_text = cta_box["t"].strip() if cta_box else ""
        cta_key = (round(cta_box["x"], 3), round(cta_box["y"], 3), cta_text.lower()) if cta_box else None

        # 3. 中部选项聚类（y in 0.24..0.82，排除题干与底部 CTA）
        q_set = {id(b) for b in q_boxes}
        options = []
        seen_opt = set()
        for b in boxes:
            b_key = (round(b["x"], 3), round(b["y"], 3), b["t"].strip().lower())
            if id(b) in q_set or (cta_key and b_key == cta_key):
                continue
            txt = b["t"].strip()
            tl = txt.lower()
            if not txt or _STATUS_BAR_RE.match(tl) or _is_close_box(b, y_limit=0.24):
                continue
            if 0.22 <= b["y"] <= 0.82 and 1 <= len(txt) <= 64:
                if any(k in tl for k in ("skip", "スキップ", "跳过")):
                    continue
                norm_o = tl
                if norm_o not in seen_opt:
                    seen_opt.add(norm_o)
                    options.append({
                        "text": txt,
                        "x": round(b["x"], 3),
                        "y": round(b["y"], 3),
                        "w": round(b["w"], 3),
                        "h": round(b["h"], 3),
                    })
            if len(options) >= 8:
                break

        full_l = (f.get("ocrText") or "").lower()
        sel_mode = "multi" if any(k in full_l for k in _MULTI_SELECT_WORDS) else "single"

        # 4. 选中项反推（优先 nextAction 点击位置，其次对比下一帧差分文本）
        selected_opt = ""
        na = f.get("nextAction") or {}
        if na.get("x") is not None and na.get("y") is not None and options:
            try:
                tx, ty = float(na["x"]), float(na["y"])
                nearest = min(options, key=lambda o: (o["x"] - tx) ** 2 + (o["y"] - ty) ** 2)
                if (nearest["x"] - tx) ** 2 + (nearest["y"] - ty) ** 2 <= 0.08:
                    selected_opt = nearest["text"]
            except (TypeError, ValueError):
                pass
        if not selected_opt and na.get("label"):
            nl = na["label"].strip().lower()
            hit = next((o["text"] for o in options if o["text"].lower() == nl), "")
            if hit:
                selected_opt = hit
        if not selected_opt and pos + 1 < len(vis):
            next_l = (vis[pos + 1].get("ocrText") or "").lower()
            for o in options:
                ol = o["text"].lower()
                if len(ol) >= 3 and ol in next_l and ol not in question_text.lower():
                    selected_opt = o["text"]
                    break

        questions.append({
            "step": q_idx,
            "id": "Q%d" % q_idx,
            "frameIdx": f["idx"],
            "t": round(float(f.get("t") or 0.0), 2),
            "question": question_text,
            "selectionMode": sel_mode,
            "options": options,
            "selectedOption": selected_opt,
            "skippable": skippable,
            "ctaText": cta_text,
        })

    branches = []
    for i in range(len(questions)):
        src = questions[i]
        if i + 1 < len(questions):
            dst_id = questions[i + 1]["id"]
        else:
            # 寻找问卷之后的第一个非 quiz 节点
            last_pos = dedup_q[-1][0]
            next_f = vis[last_pos + 1] if last_pos + 1 < len(vis) else None
            dst_id = ((next_f.get("chapterType") or "next").title() if next_f else "End")
        branches.append({
            "from": src["id"],
            "to": dst_id,
            "condition": src["selectedOption"] or ("any_of_%d_options" % len(src["options"])) if src["options"] else "continue",
        })

    return {
        "questionCount": len(questions),
        "questions": questions,
        "branches": branches,
    }


def _corner_crop_metrics(img, corner):
    """提取左/右上角关闭热区图像用于基线帧对比（72x72 小尺寸以提升速度）。"""
    w, h = img.size
    y0, y1 = int(h * 0.02), int(h * 0.19)
    if corner == "top-left":
        x0, x1 = int(w * 0.01), int(w * 0.24)
    else:
        x0, x1 = int(w * 0.76), int(w * 0.99)
    crop = img.crop((max(0, x0), max(0, y0), max(x0 + 8, x1), max(y0 + 8, y1))).convert("L")
    return crop.resize((64, 64))


def _edge_energy(gray_crop):
    edges = gray_crop.filter(ImageFilter.FIND_EDGES)
    return float(ImageStat.Stat(edges).mean[0])


def _probe_video_close_delay(video_path, win_start, win_end, t_enter):
    """调用 media_helper frames-range 以 5fps 局部抽帧，结合角区像素突变+OCR 精测关闭按钮延迟。"""
    if not video_path or not os.path.isfile(video_path) or not os.path.isfile(capture.HELPER_BIN):
        return None
    tmp_dir = tempfile.mkdtemp(prefix="appr_micro_")
    try:
        cmd = [
            capture.HELPER_BIN, "frames-range",
            video_path, tmp_dir,
            "%.2f" % max(0.0, win_start),
            "%.2f" % max(win_start + 0.5, win_end),
            "5.0",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if res.returncode != 0:
            return None
        meta = json.loads((res.stdout or "{}").strip() or "{}")
        files = meta.get("files") or []
        if len(files) < 2:
            return None

        # 取最接近 t_enter（但不晚于 t_enter+0.15s）的那帧作为页面入场基准（避免过渡前上一页残留）
        loaded = []
        for item in files:
            fp = os.path.join(tmp_dir, item.get("file") or "")
            if not os.path.isfile(fp):
                continue
            t_val = float(item.get("t") or 0.0)
            with Image.open(fp) as im:
                tl_c = _corner_crop_metrics(im, "top-left")
                tr_c = _corner_crop_metrics(im, "top-right")
            loaded.append({"fp": fp, "t": t_val, "tl": tl_c, "tr": tr_c})
        if len(loaded) < 2:
            return None

        # 找到页面稳定后的入场基线帧（优先 t >= t_enter - 0.1）
        base_idx = 0
        for idx_l, row in enumerate(loaded):
            if row["t"] >= t_enter - 0.1:
                base_idx = idx_l
                break
        base_row = loaded[base_idx]
        base_tl_edge = _edge_energy(base_row["tl"])
        base_tr_edge = _edge_energy(base_row["tr"])

        # 先检查入场基准帧是否已带显式文字关闭按钮（快速跳过全套角区差分）
        ocr_base = capture.run_ocr_boxes(base_row["fp"])
        for b in capture.compact_ocr_boxes(ocr_base.get("boxes")):
            if _is_close_box(b, y_limit=0.22):
                x = float(b.get("x") or 0.5)
                corner = "top-left" if x < 0.35 else ("top-right" if x > 0.65 else "top-center")
                return {
                    "closeDelaySec": 0.0,
                    "corner": corner,
                    "closeText": b.get("t") or "",
                    "method": "video_5fps",
                    "appearedAt": round(base_row["t"], 2),
                }

        # 扫描基准之后帧，定位角区边缘能量抬升或像素差异明显跃迁的首次出现时刻
        for row in loaded[base_idx + 1:]:
            if row["t"] < t_enter + 0.15:
                continue
            diff_tl = float(ImageStat.Stat(ImageChops.difference(base_row["tl"], row["tl"])).mean[0])
            diff_tr = float(ImageStat.Stat(ImageChops.difference(base_row["tr"], row["tr"])).mean[0])
            edge_tl = _edge_energy(row["tl"]) - base_tl_edge
            edge_tr = _edge_energy(row["tr"]) - base_tr_edge

            hit_corner = ""
            if (diff_tl >= 5.5 and edge_tl >= 1.5) or diff_tl >= 10.0:
                hit_corner = "top-left"
            elif (diff_tr >= 5.5 and edge_tr >= 1.5) or diff_tr >= 10.0:
                hit_corner = "top-right"

            if hit_corner:
                # 对首跳变帧跑一次局部 OCR 核验文案（纯图形 × 则依赖角区边缘跃迁）
                ocr_hit = capture.run_ocr_boxes(row["fp"])
                ctxt = ""
                for b in capture.compact_ocr_boxes(ocr_hit.get("boxes")):
                    if _is_close_box(b, y_limit=0.22):
                        ctxt = b.get("t") or ""
                        x = float(b.get("x") or 0.5)
                        hit_corner = "top-left" if x < 0.35 else ("top-right" if x > 0.65 else hit_corner)
                        break
                delay = round(max(0.0, row["t"] - t_enter), 2)
                return {
                    "closeDelaySec": delay,
                    "corner": hit_corner,
                    "closeText": ctxt or "(graphic icon)",
                    "method": "video_5fps",
                    "appearedAt": round(row["t"], 2),
                }

        # 兜底检查末帧 OCR（慢速淡入导致相邻 diff 平滑分散的情况）
        tail = loaded[-1]
        ocr_tail = capture.run_ocr_boxes(tail["fp"])
        for b in capture.compact_ocr_boxes(ocr_tail.get("boxes")):
            if _is_close_box(b, y_limit=0.22):
                x = float(b.get("x") or 0.5)
                corner = "top-left" if x < 0.35 else ("top-right" if x > 0.65 else "top-center")
                return {
                    "closeDelaySec": round(max(0.0, tail["t"] - t_enter), 2),
                    "corner": corner,
                    "closeText": b.get("t") or "",
                    "method": "video_5fps",
                    "appearedAt": round(tail["t"], 2),
                }
        return None
    except Exception:
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def measure_session_micro_timings(bid, sess, use_video=False, persist=False, state_machine=None):
    """测算关闭/跳过按钮延迟与假加载/定制动效时长（L1 帧级即时 + L2 可选原视频 5fps 精测）。"""
    if not sess:
        return {
            "closeDelays": [],
            "fakeLoadings": [],
            "summary": {"maxCloseDelaySec": None, "avgCloseDelaySec": None, "totalFakeLoadingSec": 0.0, "measuredSource": "frames"},
        }

    s_work = copy.deepcopy(sess)
    if not s_work.get("chapters"):
        chapters.analyze_session(s_work)

    sm = state_machine if state_machine is not None else extract_session_state_machine(s_work)
    nodes = sm.get("nodes") or []
    vis = [f for f in (s_work.get("frames") or []) if not f.get("hidden")]
    by_idx = {f["idx"]: f for f in vis}

    # 1. L1 帧级计算假加载时长
    fake_loadings = []
    for n in nodes:
        if n["chapterType"] == "personalizing" or "fake_loading" in (n.get("patterns") or []):
            fake_loadings.append({
                "nodeId": n["id"],
                "frameIdxs": n["frameIdxs"],
                "tStart": n["tStart"],
                "tEnd": n["tEnd"],
                "durationSec": round(float(n["dwellSec"]), 2),
                "label": n["label"],
            })

    # 2. L1 帧级计算关闭/跳过按钮延迟
    close_delays = []
    target_nodes = []
    for n in nodes:
        if n["chapterType"] in ("paywall", "exit_offer") or n.get("hasCloseButton"):
            target_nodes.append(n)

    for n in target_nodes:
        t_enter = float(n["tStart"])
        first_close_t = None
        close_corner = "none"
        close_text = ""
        for fid in n["frameIdxs"]:
            fr = by_idx.get(fid)
            if not fr:
                continue
            hc, cc, ctxt = _detect_close_in_frame(fr)
            if hc:
                first_close_t = float(fr.get("t") or t_enter)
                close_corner = cc
                close_text = ctxt
                break
        if first_close_t is not None:
            delay = round(max(0.0, first_close_t - t_enter), 2)
            close_delays.append({
                "nodeId": n["id"],
                "chapterType": n["chapterType"],
                "placement": n.get("placement") or "",
                "tEnter": round(t_enter, 2),
                "appearedAt": round(first_close_t, 2),
                "closeDelaySec": delay,
                "corner": close_corner,
                "closeText": close_text,
                "method": "frames",
            })

    # 3. L2 原视频 5fps 局部精测（仅当 use_video=True 且原视频存在）
    measured_source = "frames"
    vid_rel = sess.get("videoFile") or ""
    vid_abs = os.path.join(store.sessions_dir(bid), sess["id"], vid_rel) if (bid and sess.get("id") and vid_rel) else ""
    vid_mtime = os.path.getmtime(vid_abs) if (vid_abs and os.path.isfile(vid_abs)) else None
    sess_fp = "%d:%s" % (len(vis), ",".join(str(f.get("idx")) for f in vis[:40]))

    cached = sess.get("uxMetrics") or {}
    cache_hit = (
        cached.get("version") == "p6.2"
        and cached.get("closeDelays") is not None
        and vid_mtime is not None
        and cached.get("videoMtime") == vid_mtime
        and cached.get("sessFp") == sess_fp
    )
    if cache_hit:
        close_delays = cached["closeDelays"]
        measured_source = cached.get("measuredSource") or "video_5fps_cached"
    elif use_video and vid_mtime is not None:
        # 优先选取 paywall / exit_offer 或已检出迟现按钮的冷启动节点（最多 3 个以控耗时）
        cand_nodes = sorted(
            target_nodes,
            key=lambda x: (0 if x["chapterType"] in ("paywall", "exit_offer") else 1, x["tStart"]),
        )[:3]
        if cand_nodes:
            by_nid = {c["nodeId"]: c for c in close_delays}
            for n in cand_nodes:
                t_enter = float(n["tStart"])
                # 若当前节点内总跨度大于 1s 才具有延迟探测价值，或为显式 paywall
                win_end = min(float(n["tEnd"]) + 0.5, t_enter + 6.0)
                if win_end - t_enter < 0.6:
                    win_end = t_enter + 4.5
                res_v = _probe_video_close_delay(vid_abs, max(0.0, t_enter - 0.4), win_end, t_enter)
                if res_v:
                    measured_source = "video_5fps"
                    rec = {
                        "nodeId": n["id"],
                        "chapterType": n["chapterType"],
                        "placement": n.get("placement") or "",
                        "tEnter": round(t_enter, 2),
                        "appearedAt": res_v["appearedAt"],
                        "closeDelaySec": res_v["closeDelaySec"],
                        "corner": res_v["corner"],
                        "closeText": res_v["closeText"],
                        "method": "video_5fps",
                    }
                    by_nid[n["id"]] = rec
            close_delays = sorted(by_nid.values(), key=lambda x: x["tEnter"])

    delays_vals = [float(x["closeDelaySec"]) for x in close_delays]
    total_fake = round(sum(float(x["durationSec"]) for x in fake_loadings), 2)
    summary = {
        "maxCloseDelaySec": round(max(delays_vals), 2) if delays_vals else None,
        "avgCloseDelaySec": round(sum(delays_vals) / float(len(delays_vals)), 2) if delays_vals else None,
        "totalFakeLoadingSec": total_fake,
        "fakeLoadingCount": len(fake_loadings),
        "closeDetectedCount": len(close_delays),
        "measuredSource": measured_source,
    }

    if persist and bid and sess.get("id") and use_video and vid_mtime is not None and measured_source == "video_5fps" and not cache_hit:
        store.update_session(bid, sess["id"], {
            "uxMetrics": {
                "version": "p6.2",
                "videoMtime": vid_mtime,
                "sessFp": sess_fp,
                "measuredSource": measured_source,
                "closeDelays": close_delays,
                "fakeLoadings": fake_loadings,
                "summary": summary,
            }
        })

    return {
        "closeDelays": close_delays,
        "fakeLoadings": fake_loadings,
        "summary": summary,
    }


def analyze_session_ux(bid, sess, deep_video=False, persist=False):
    """一站式分析单条流程的交互状态机、Quiz 决策树与微帧延迟指标。"""
    app = store.get_app(bid) if bid else None
    s_work = copy.deepcopy(sess or {})
    chapters.analyze_session(s_work)
    sm = extract_session_state_machine(s_work, app=app)
    qt = extract_quiz_tree(s_work)
    mt = measure_session_micro_timings(bid, s_work, use_video=bool(deep_video), persist=bool(persist), state_machine=sm)
    return {
        "bundleId": bid or "",
        "sessionId": s_work.get("id") or "",
        "sessionName": s_work.get("name") or "",
        "subState": store.normalize_sub_state(s_work.get("subState"), ""),
        "pairedSessionId": s_work.get("pairedSessionId") or "",
        "stateMachine": sm,
        "quizTree": qt,
        "microTimings": mt,
    }


def aggregate_app_ux(bid):
    """聚合整款 App 所有流程的去重引导节点中位数（仅未订阅冷启动态）、关闭延迟与假加载中位数。"""
    sessions = store.list_sessions(bid)
    if not sessions:
        return {
            "sessionCount": 0,
            "medianOnboardingNodes": 0,
            "medianQuizNodes": 0,
            "medianCloseDelaySec": None,
            "maxCloseDelaySec": None,
            "medianFakeLoadingSec": 0.0,
        }

    free_ob_list = []
    free_qz_list = []
    all_ob_list = []
    all_qz_list = []
    delay_list = []
    fake_list = []
    app = store.get_app(bid)
    for raw_s in sessions:
        s = copy.deepcopy(raw_s)
        chapters.analyze_session(s)
        sm = extract_session_state_machine(s, app=app)
        ob_n = int(sm.get("onboardingNodeCount") or 0)
        qz_n = int(sm.get("quizNodeCount") or 0)
        all_ob_list.append(ob_n)
        all_qz_list.append(qz_n)
        if store.normalize_sub_state(s.get("subState"), "free") == "free":
            free_ob_list.append(ob_n)
            free_qz_list.append(qz_n)
        mt = measure_session_micro_timings(bid, s, use_video=False, state_machine=sm)
        summ = mt.get("summary") or {}
        if summ.get("maxCloseDelaySec") is not None:
            delay_list.append(float(summ["maxCloseDelaySec"]))
        if summ.get("totalFakeLoadingSec"):
            fake_list.append(float(summ["totalFakeLoadingSec"]))

    ob_list = free_ob_list if free_ob_list else all_ob_list
    qz_list = free_qz_list if free_qz_list else all_qz_list

    def _med(vals, default=0):
        if not vals:
            return default
        s_vals = sorted(vals)
        return s_vals[len(s_vals) // 2]

    return {
        "sessionCount": len(sessions),
        "medianOnboardingNodes": _med(ob_list, 0),
        "medianQuizNodes": _med(qz_list, 0),
        "medianCloseDelaySec": round(_med(delay_list, None), 2) if delay_list else None,
        "maxCloseDelaySec": round(max(delay_list), 2) if delay_list else None,
        "medianFakeLoadingSec": round(_med(fake_list, 0.0), 2),
    }
