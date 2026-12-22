"""P35 可选本地 VLM Slow Path 视觉定位钩子（兼容 Mac Studio MLX / llama.cpp / Ollama，Python 3.9 兼容）。

设计原则（对齐 App Research v2 架构）：
1. 默认关闭（仅当显式配置环境变量 APP_RESEARCH_VLM_URL 或传入 endpoint_url 时启用），Fast Path 零开销；
2. 仅在 AutoExplorer 触发 Tier 2 Loop Breaker（连续无效点击或同页停滞）时按需唤醒；
3. 支持 OpenAI-compatible `/v1/chat/completions` 接口（可直接对接 GUI-Owl-1.5-4B / MAI-UI-8B / UI-TARS-1.5-7B）；
4. 所有返回坐标均做归一化与边界校验，并强制回流至 P32 SafetyGuard 24pt 危险热区护栏，绝不绕过安全拦截。
"""
import base64
import io
import json
import os
import re
import urllib.error
import urllib.request

DEFAULT_VLM_MODEL = "GUI-Owl-1.5-4B"
DEFAULT_VLM_TIMEOUT = 12.0

_JSON_BLOCK_RE = re.compile(r"\{[^{}]*\}", re.S)
_POINT_TAG_RE = re.compile(r"<point>\s*([0-9.]+)\s*[,\s]\s*([0-9.]+)\s*</point>", re.I)
_PAIR_RE = re.compile(r"[\(\[]\s*([0-9.]+)\s*,\s*([0-9.]+)\s*[\)\]]")


def vlm_status():
    """返回当前本地 VLM Slow Path 配置状态（不发起网络探测）。"""
    url = (os.environ.get("APP_RESEARCH_VLM_URL") or "").strip()
    model = (os.environ.get("APP_RESEARCH_VLM_MODEL") or DEFAULT_VLM_MODEL).strip()
    return {
        "enabled": bool(url),
        "endpoint": url,
        "model": model,
    }


def _normalize_xy(raw_x, raw_y, img_size=None):
    """将 0..1 归一化坐标、0..1000 千分比坐标或像素坐标统一转换为 (x, y) in [0, 1]。"""
    try:
        x = float(raw_x)
        y = float(raw_y)
    except (TypeError, ValueError):
        return None
    if x < 0.0 or y < 0.0:
        return None

    if x <= 1.0 and y <= 1.0:
        nx, ny = x, y
    elif img_size and img_size[0] > 0 and img_size[1] > 0 and (x > 1000.0 or y > 1000.0 or (x <= img_size[0] and y <= img_size[1] and max(img_size) > 1000)):
        nx = x / float(img_size[0])
        ny = y / float(img_size[1])
    elif x <= 1000.0 and y <= 1000.0:
        nx = x / 1000.0
        ny = y / 1000.0
    elif img_size and img_size[0] > 0 and img_size[1] > 0:
        nx = x / float(img_size[0])
        ny = y / float(img_size[1])
    else:
        return None

    # 排除越界与顶部系统状态栏/交通灯区域 (y < 0.04)
    if not (0.01 <= nx <= 0.99 and 0.04 <= ny <= 0.98):
        return None
    return round(nx, 3), round(ny, 3)


def parse_vlm_point(text, img_size=None):
    """从 VLM 文本回复中稳健提取点击坐标与标签，返回 {"x", "y", "label"} 或 None。"""
    s = (text or "").strip()
    if not s:
        return None

    # 1. 优先解析 JSON 对象
    for m in _JSON_BLOCK_RE.finditer(s):
        try:
            obj = json.loads(m.group(0))
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("x") is not None and obj.get("y") is not None:
            norm = _normalize_xy(obj["x"], obj["y"], img_size=img_size)
            if norm:
                return {
                    "x": norm[0],
                    "y": norm[1],
                    "label": str(obj.get("label") or obj.get("reason") or "VLM 视觉定位")[:60],
                }

    # 2. 解析 <point>x y</point>（UI-TARS / Qwen-VL 常用格式）
    pm = _POINT_TAG_RE.search(s)
    if pm:
        norm = _normalize_xy(pm.group(1), pm.group(2), img_size=img_size)
        if norm:
            return {"x": norm[0], "y": norm[1], "label": "VLM 视觉定位"}

    # 3. 解析 (x, y) 或 [x, y]
    pr = _PAIR_RE.search(s)
    if pr:
        norm = _normalize_xy(pr.group(1), pr.group(2), img_size=img_size)
        if norm:
            return {"x": norm[0], "y": norm[1], "label": "VLM 视觉定位"}

    return None


def _encode_img_jpeg_b64(img, max_height=768):
    if img is None:
        return "", (0, 0)
    rgb = img.convert("RGB")
    w, h = rgb.size
    if h > max_height and h > 0:
        nw = max(160, int(round(w * (max_height / float(h)))))
        rgb = rgb.resize((nw, max_height))
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("ascii"), rgb.size


def build_vlm_grounding_fn(endpoint_url=None, model=None, timeout=None, api_key=None):
    """构造适配 AutoExplorer Tier 2 Loop Breaker 的本地 VLM Grounding 回调；未配置端点时返回 None。"""
    url = (endpoint_url if endpoint_url is not None else os.environ.get("APP_RESEARCH_VLM_URL", "")).strip()
    if not url:
        return None
    if not url.endswith("/chat/completions"):
        url = url.rstrip("/") + "/v1/chat/completions"
    mdl = (model or os.environ.get("APP_RESEARCH_VLM_MODEL") or DEFAULT_VLM_MODEL).strip()
    try:
        to_sec = float(timeout if timeout is not None else os.environ.get("APP_RESEARCH_VLM_TIMEOUT", DEFAULT_VLM_TIMEOUT))
    except (TypeError, ValueError):
        to_sec = DEFAULT_VLM_TIMEOUT
    key = (api_key if api_key is not None else os.environ.get("APP_RESEARCH_VLM_API_KEY", "")).strip()

    def _ground(img=None, ocr_text="", ocr_boxes=None, tags=None, page_key=""):
        if img is None:
            return None
        b64, sent_size = _encode_img_jpeg_b64(img)
        if not b64:
            return None
        tag_str = ", ".join(tags or []) or "unknown"
        prompt = (
            "You are a mobile UI grounding assistant for safe app exploration. "
            "Page tags: [%s]. Find ONE safe non-purchase button to advance or dismiss overlays "
            "(such as Close/Skip/Next/Tab/Back). NEVER select Purchase/Subscribe/Pay/Delete/Logout. "
            'Respond ONLY with JSON: {"x": 0.0-1.0, "y": 0.0-1.0, "label": "short label"}.'
        ) % tag_str
        body = {
            "model": mdl,
            "temperature": 0.0,
            "max_tokens": 96,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
                    ],
                }
            ],
        }
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=to_sec) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            content = (
                (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
            )
            pt = parse_vlm_point(content, img_size=sent_size)
            if not pt:
                return None
            pt["reason"] = "Tier 2 Loop Breaker：本地 VLM (%s) 视觉脱困定位" % mdl
            return pt
        except (urllib.error.URLError, ValueError, KeyError, OSError):
            return None

    return _ground
