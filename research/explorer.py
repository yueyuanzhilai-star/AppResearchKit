"""全离线 AI 体验官自动巡航决策引擎（Zero External AI API）。

融合三路本地感知信号进行安全决策：
1. Apple Vision OCR 文字与精确归一化坐标框（ocr_boxes）
2. macOS Accessibility 原生 UI 控件树与系统弹窗探测（ui_tree）
3. Pillow 角落自绘关闭图标（×）视觉定位（detect_corner_close_icon）

内置四层安全护栏：
- 严格拦截付款确认（Touch ID / App内购买 / 购买 / 恢复购买）与隐私条款/注销等高危按钮
- 严格禁止点击顶部系统交通灯标题栏（y < 0.06）
- 付费墙仅寻找关闭/跳过或切换非购买档位，绝不触发付费 CTA
- 无跳过入口的登录墙或硬付费墙自动安全停止，不盲点
"""
import hashlib
import re
from PIL import Image, ImageFilter
from . import safety_guard

# 全局绝对禁止点击的黑名单关键词（小写匹配）
DANGEROUS_WORDS = (
    "touch id", "confirm", "purchase", "buy now", "buy ", " pay", "pay now",
    "订阅确认", "訂閱確認", "确认付款", "確認付款", "确认购买", "確認購買", "确认订阅", "確認訂閱",
    "立即支付", "立即购买", "立即購買", "恢复购买", "恢復購買", "restore",
    "privacy", "terms", "隐私", "隱私", "条款", "條款", "协议", "協議",
    "delete account", "delete", "删除", "刪除", "logout", "log out", "sign out",
    "退出登录", "退出登錄", "登出", "注销", "註銷",
    "rate us", "rate ", "评分", "評分", "share", "分享", "联系我们", "聯絡我們",
    "support", "feedback", "取消订阅", "manage subscription",
)

# 在付费墙/优惠页场景下，禁止触发订阅购买流程的主 CTA 关键词
PAYWALL_CTA_BLOCK_WORDS = (
    "continue", "subscribe", "start free", "start trial", "try free", "try for",
    "unlock", "get pro", "upgrade", "go pro", "join now",
    "继续", "繼續", "立即开通", "立即開通", "免费试用", "免費試用", "免費體驗", "免费体验",
    "订阅", "訂閱", "解鎖", "解锁", "开通", "開通",
)

SYSTEM_PURCHASE_KEYS = (
    "app内购买", "app 内购买", "app內購買", "使用 touch id", "touch id",
    "storekit", "confirm subscription", "apple pay",
    "按两下侧边按钮", "双击侧边按钮", "通过面容 id", "面容 id",
    "double-click to pay", "double-click side button", "confirm with side button",
    "每个续期日期前至少一天",
)

SPLASH_WAIT_KEYS = (
    "载入中", "載入中", "loading", "initializing", "正在为您开启", "正在為您開啟",
    "思考中", "preparing", "please wait",
)

CANCEL_SAFE_WORDS = (
    "要求app不跟踪", "要求 app 不跟踪", "要求app不追踪", "要求 app 不追踪",
    "要求app不要追蹤", "要求 app 不要追蹤", "ask app not to track",
    "不允许", "不允許", "don't allow", "don\u2019t allow", "dont allow",
    "取消", "cancel", "暂不", "暫不", "not now", "拒絕", "拒绝", "deny",
)

PURCHASE_SYS_BUNDLES = (
    "com.apple.storekituiservice",
    "com.apple.securityagent",
    "com.apple.appstore",
    "com.apple.commerce",
    "com.apple.amsuipaymentviewservice",
    "com.apple.passkit.paymentauthorizationuiextension",
)

ALLOW_PERMISSION_WORDS = (
    "allow tracking", "allow while using app", "allow while using", "always allow",
    "allow full access", "allow access to all photos", "allow paste", "keep current selection",
    "allow once", "allow notifications", "allow all", "allow",
    "enable notifications", "turn on", "ok",
    "允许跟踪", "允许追踪", "允許追蹤", "使用app时允许", "使用 app 时允许", "使用应用期间允许", "使用app期间允许",
    "始终允许", "始終允許", "允许完全访问", "允許完全存取", "允许访问所有照片", "允许访问全部照片",
    "允许粘贴", "允許貼上", "保留当前选择", "允许一次", "允許一次",
    "允许通知", "开启通知", "无线局域网与蜂窝网络", "仅限无线局域网", "全部允许",
    "允许", "允許", "好的", "好", "同意", "确定", "確定", "继续",
)

PERMISSION_PROMPT_HINTS = (
    "would like to send you notifications", "would like to access", "would like to use",
    "would like permission to track", "track your activity", "send you notifications",
    "access your camera", "access your photos", "access your microphone", "use your location",
    "photo library", "full access", "would like to paste", "local network", "find and connect to devices",
    "想要给您发送通知", "想要向您发送通知", "想给你发送通知", "请求跟踪", "跟踪你在其他", "追蹤你在其他",
    "想访问您的", "访问您的相机", "访问您的照片", "访问照片图库", "照片图库", "完全访问权限",
    "访问您的麦克风", "使用您的位置", "想粘贴自", "允许粘贴",
    "无线数据", "本地网络", "通知权限", "相机权限", "相册权限", "定位权限", "蓝牙权限",
)

CLOSE_SKIP_WORDS = (
    "跳过广告", "跳過廣告", "skip ad", "skip video", "跳过", "跳過", "skip", "先逛逛", "游客", "遊客", "guest",
    "暂不", "暫不", "not now", "maybe later", "稍后", "稍後", "later",
    "关闭广告", "關閉廣告", "关闭", "關閉", "close", "dismiss", "no thanks", "不用了",
)

AD_INTERSTITIAL_HINTS = (
    "跳过广告", "跳過廣告", "关闭广告", "關閉廣告", "广告", "廣告", "赞助", "贊助",
    "skip ad", "skip video", "advertisement", "sponsored", "adchoices", "ad choice",
    "applovin", "admob", "unity ads", "mintegral", "pangle", "ironsource", "vungle",
    "穿山甲", "优量汇", "優量匯", "reward granted", "reward in", "已获得奖励", "已獲得獎勵",
    "秒后可关闭", "秒後可關閉", "秒后可跳过", "秒後可跳過", "skip in ", "close in ",
)

AD_DANGEROUS_CTA_WORDS = (
    "install", "download", "get it", "open", "learn more", "play now", "shop now",
    "try now", "visit site", "app store", "google play",
    "立即下载", "立即下載", "免费下载", "免費下載", "下载", "下載", "查看详情", "查看詳情",
    "立即体验", "立即體驗", "去看看", "前往下载", "打开", "打開", "安装", "安裝",
)

AD_CLOSE_SYMBOLS = ("x", "×", "✕", "✖", "╳", ">>", ">|")

AD_COUNTDOWN_RE = re.compile(
    r"(?:(?:skip|close|reward)\s+in\s*\d+|\d+\s*(?:s|sec|秒)(?:\s*后可(?:关闭|跳过)|\s*remaining)?)",
    re.IGNORECASE,
)

FORWARD_CTA_WORDS = (
    "continue", "next", "get started", "let's go", "let's start", "start now", "start", "try it",
    "agree and continue", "agree", "allow", "allow once", "ok", "got it", "done", "skip",
    "connect photos", "allow access", "grant access", "get access", "enable access",
    "继续", "繼續", "下一步", "开始体验", "開始體驗", "立即使用", "开启旅程", "開啟旅程", "开始", "開始",
    "同意并继续", "同意並繼續", "同意", "允许", "允許", "好的", "知道了", "完成", "进入", "進入", "开启", "開啟", "跳过", "跳過",
    "连接相册", "連接相冊", "连接照片", "連接照片", "开启相册", "開啟相冊", "授权访问", "授權訪問", "立即授权", "立即授權",
)

PLAN_OPTION_WORDS = (
    "每年", "年付", "年度", "年卡", "yearly", "annual",
    "每月", "月付", "月度", "月卡", "monthly",
    "每季", "季付", "季度", "quarterly",
    "每周", "週付", "周度", "周卡", "weekly",
    "終身", "终身", "永久", "lifetime",
)

PLAN_NOISE_WORDS = (
    "无限", "無限", "翻页书", "翻頁書", "解锁", "解鎖", "特权", "特權",
    "专享", "專享", "unlimited", "feature", "access", "benefit", "回忆", "回憶",
)


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _is_dangerous(label, allow_paywall_block=True):
    low = _norm(label)
    if not low:
        return False
    for w in DANGEROUS_WORDS:
        if w in low:
            return True
    # 短单字 "x" 单独识别时不命中，但包含 "buy" 需要边界保护，这里补充精准英文短词
    if re.search(r"\b(buy|pay|terms|privacy|restore)\b", low):
        return True
    if not allow_paywall_block:
        for w in PAYWALL_CTA_BLOCK_WORDS:
            if w in low:
                return True
    return False


def _matches_any(label, words):
    low = _norm(label)
    if not low:
        return False
    for w in words:
        if w in low:
            return True
    return False


def _matches_allow(label):
    """匹配系统/应用内权限允许按钮，带严格否定词与疑问标题守卫防误命中“不允许”或弹窗标题问句。"""
    low = _norm(label).replace("\u2019", "'")
    if not low or len(low) > 28:
        return False
    if "?" in low or "？" in low or '"' in low or "“" in low or "”" in low:
        return False
    if any(q in low for q in ("想要", "想访问", "想给你", "would like", "access your", "send you", "track your")):
        return False
    if _matches_any(low, CANCEL_SAFE_WORDS):
        return False
    if any(neg in low for neg in ("don't", "dont", "不", "拒绝", "拒絕", "not to track", "deny", "never", "cancel")):
        return False
    for w in ALLOW_PERMISSION_WORDS:
        if w == "ok":
            if re.search(r"\bok\b", low):
                return True
        elif w in low:
            return True
    return False


def _overlaps_ocr(rx, ry, ocr_boxes):
    """判断归一化坐标 (rx, ry) 是否落在已有 OCR 文本区域内（防止把文字如'恢復購買'误判为自绘关闭叉号）。"""
    for b in (ocr_boxes or []):
        bx = float(b.get("x") or 0)
        by = float(b.get("y") or 0)
        bw = float(b.get("w") or 0)
        bh = float(b.get("h") or 0)
        pad_x = max(0.055, bw * 0.65)
        pad_y = max(0.035, bh * 1.2)
        if abs(rx - bx) <= pad_x and abs(ry - by) <= pad_y:
            return True
    return False


def detect_corner_close_icon(img, ocr_boxes=None, prefer_right=False, allow_high_corner=False):
    """在页面左上角 / 右上角探测无文字标签的自绘 '×' 关闭图标（返回 (x, y, side, score) 或 None）。"""
    if img is None:
        return None
    w, h = img.size
    if w < 100 or h < 180:
        return None
    gray = img.convert("L")
    edge = gray.filter(ImageFilter.FIND_EDGES)

    def _scan_region(x0_r, x1_r, y0_r, y1_r, side):
        x0, x1 = max(2, int(w * x0_r)), min(w - 2, int(w * x1_r))
        y0, y1 = max(2, int(h * y0_r)), min(h - 2, int(h * y1_r))
        if x1 - x0 < 12 or y1 - y0 < 12:
            return None
        patch_g = gray.crop((x0, y0, x1, y1))
        patch_e = edge.crop((x0, y0, x1, y1))
        pw, ph = patch_g.size
        g_vals = list(patch_g.get_flattened_data() if hasattr(patch_g, "get_flattened_data") else patch_g.getdata())
        e_vals = list(patch_e.get_flattened_data() if hasattr(patch_e, "get_flattened_data") else patch_e.getdata())
        if not g_vals:
            return None
        s_vals = sorted(g_vals)
        bg_med = s_vals[len(s_vals) // 2]

        # 滑动 18px 级小窗寻找最紧凑的线条符号簇（'×' 通常直径在图宽 4%..11%）
        win_sz = max(14, min(pw - 2, ph - 2, int(round(w * 0.08))))
        step = max(2, win_sz // 4)
        best = None
        for sy in range(0, max(1, ph - win_sz + 1), step):
            for sx in range(0, max(1, pw - win_sz + 1), step):
                pts_x = []
                pts_y = []
                strong = 0
                for dy in range(win_sz):
                    row = (sy + dy) * pw
                    for dx in range(win_sz):
                        idx = row + sx + dx
                        diff = abs(g_vals[idx] - bg_med)
                        ev = e_vals[idx]
                        if diff >= 18 or ev >= 32:
                            strong += 1
                            pts_x.append(sx + dx)
                            pts_y.append(sy + dy)
                total = win_sz * win_sz
                ratio = strong / float(total)
                if ratio < 0.035 or ratio > 0.58 or len(pts_x) < 6:
                    continue
                cx = (x0 + (sum(pts_x) / float(len(pts_x)))) / float(w)
                cy = (y0 + (sum(pts_y) / float(len(pts_y)))) / float(h)
                min_cy = 0.048 if allow_high_corner else 0.065
                if cy < min_cy or _overlaps_ocr(cx, cy, ocr_boxes):
                    continue
                span_x = (max(pts_x) - min(pts_x) + 1) / float(win_sz)
                span_y = (max(pts_y) - min(pts_y) + 1) / float(win_sz)
                # 排除细长横线/竖线边框，紧凑方形（× / 圆形关闭底）得分最高
                if span_x < 0.25 or span_y < 0.25:
                    continue
                compactness = min(span_x, span_y) / max(span_x, span_y)
                side_w = (1.0 if side == "right" else 0.94) if prefer_right else (1.0 if side == "left" else 0.92)
                score = compactness * (1.0 - abs(ratio - 0.16)) * side_w
                if best is None or score > best[3]:
                    best = (round(cx, 3), round(cy, 3), side, round(score, 3))
        return best

    y_top = 0.048 if allow_high_corner else 0.075
    y_bot = 0.21 if allow_high_corner else 0.18
    left_hit = _scan_region(0.03, 0.18, y_top, y_bot, "left")
    right_hit = _scan_region(0.82, 0.97, y_top, y_bot, "right")
    if prefer_right:
        if right_hit and right_hit[3] >= 0.32:
            return right_hit
        if left_hit and (not right_hit or left_hit[3] > right_hit[3]):
            return left_hit
        return right_hit
    if left_hit and left_hit[3] >= 0.35:
        return left_hit
    if right_hit and (not left_hit or right_hit[3] > left_hit[3]):
        return right_hit
    return left_hit


def detect_bottom_cta_pill(img, ocr_boxes=None):
    """在底部操作区 (y = 0.80..0.95) 探测高对比度居中胶囊主按钮（如黑底白胶囊“继续”），用于 OCR 与 AX 均漏检时的安全兜底。"""
    if img is None:
        return None
    w, h = img.size
    if w < 120 or h < 240:
        return None
    sw = 180
    sh = max(120, int(round(h * (sw / float(w)))))
    gray = img.convert("L").resize((sw, sh), Image.BILINEAR)
    px = gray.load()

    y0 = int(sh * 0.80)
    y1 = min(sh - 2, int(sh * 0.95))
    x0 = int(sw * 0.10)
    x1 = min(sw - 2, int(sw * 0.90))
    if y1 - y0 < 8 or x1 - x0 < 30:
        return None

    bg_samples = []
    for yy in range(y0, y1):
        for xx in list(range(2, max(3, int(sw * 0.08)))) + list(range(min(sw - 2, int(sw * 0.92)), sw - 2)):
            bg_samples.append(px[xx, yy])
    if not bg_samples:
        return None
    bg_samples.sort()
    bg_med = bg_samples[len(bg_samples) // 2]

    row_hits = []
    for yy in range(y0, y1):
        diff_xs = [xx for xx in range(x0, x1) if abs(px[xx, yy] - bg_med) >= 75]
        if len(diff_xs) >= int(sw * 0.36):
            lx, rx = diff_xs[0], diff_xs[-1]
            span = rx - lx + 1
            fill = len(diff_xs) / float(max(1, span))
            center_x = (lx + rx) * 0.5 / float(sw)
            if span >= int(sw * 0.36) and fill >= 0.72 and 0.38 <= center_x <= 0.62:
                row_hits.append((yy, lx, rx, fill))

    if not row_hits:
        return None

    segs = []
    cur = [row_hits[0]]
    for item in row_hits[1:]:
        if item[0] <= cur[-1][0] + 2:
            cur.append(item)
        else:
            segs.append(cur)
            cur = [item]
    segs.append(cur)
    best = max(segs, key=len)
    height_ratio = len(best) / float(sh)
    if height_ratio < 0.025 or height_ratio > 0.11:
        return None

    avg_lx = sum(r[1] for r in best) / float(len(best))
    avg_rx = sum(r[2] for r in best) / float(len(best))
    avg_fill = sum(r[3] for r in best) / float(len(best))
    cx = (avg_lx + avg_rx) * 0.5 / float(sw)
    cy = (best[0][0] + best[-1][0]) * 0.5 / float(sh)
    # 避免将底部多标签 Tab 栏误判为单个居中主按钮（按去重后的文案计数，防止重复 OCR 框误杀单胶囊按钮）
    if ocr_boxes:
        distinct_tab_lbls = {
            _norm(b.get("t") or b.get("text") or "")
            for b in ocr_boxes
            if abs(float(b.get("y") or 0.0) - cy) <= 0.06 and _norm(b.get("t") or b.get("text") or "")
        }
        if len(distinct_tab_lbls) >= 2:
            return None
    return (round(cx, 3), round(cy, 3), round(avg_fill, 3))


_SENTENCE_PUNCT_RE = re.compile(r"[，。！？；,.!?;]")
_NOISE_STATUS_RE = re.compile(
    r"^(?:\d{1,2}:\d{2}|\d{1,3}%|5g|4g|lte|wifi|(?:19|20)\d{2}|\d{1,3}|[^\w\u4e00-\u9fff]+)$",
    re.IGNORECASE,
)


NOTIFICATION_BANNER_HINTS = (
    "你收到了一条", "微信", "现在,", "现在，",
    "messages", "notification", "收到消息", "发来消息",
)


def _is_feature_entry(c):
    """判断页面主体区 (0.07 <= y < 0.84) 内的候选控件是否为可探索的功能入口/工具卡片/使用动作。"""
    y = float(c.get("y") or 0.0)
    if y < 0.07 or y >= 0.84:
        return False
    lbl = (c.get("label") or "").strip()
    norm_l = _norm(lbl)
    if not norm_l or _NOISE_STATUS_RE.match(norm_l):
        return False
    if y < 0.15 and _matches_any(lbl, NOTIFICATION_BANNER_HINTS):
        return False
    if any(ch in lbl for ch in ("•", "*", "·")) and len(norm_l) <= 6:
        return False
    if _matches_any(lbl, AD_DANGEROUS_CTA_WORDS) and any(k in norm_l for k in ("下载", "下載", "install", "download", "app store")):
        return False
    role = c.get("role") or ""
    w = float(c.get("w") or 0.0)
    h = float(c.get("h") or 0.0)
    if c.get("source") == "ax":
        if role in ("AXButton", "AXTab", "AXCell", "AXLink", "AXSwitch", "AXSegmentedControl", "AXImage"):
            return w <= 0.94 and h <= 0.34
        if role in ("AXStaticText", "AXOther") and 1 <= len(norm_l) <= 22 and not _SENTENCE_PUNCT_RE.search(lbl):
            return w <= 0.86 and h <= 0.24
        return False
    # OCR 文本：过滤疑似相册缩略图角标、水印、过小碎片或左上角大标题（如“先试一次”）
    if (w > 0 and w < 0.06) and (h > 0 and h < 0.03):
        return False
    x = float(c.get("x") or 0.0)
    if y < 0.14 and x < 0.35 and h >= 0.018 and not _matches_any(lbl, CLOSE_SKIP_WORDS):
        return False
    if 2 <= len(norm_l) <= 18 and not _SENTENCE_PUNCT_RE.search(lbl):
        return w <= 0.78 and h <= 0.14
    return False


def _collect_candidates(ui_tree, ocr_boxes):
    """合并 AX 交互元素与 OCR 坐标框为统一候选操作项（过滤标题栏 y < 0.06 与不可用控件）。"""
    if isinstance(ui_tree, list):
        ui_tree = {"elements": ui_tree}
    cands = []
    for el in (ui_tree or {}).get("elements") or []:
        if not isinstance(el, dict) or el.get("enabled") is False:
            continue
        raw_x = el.get("x") if el.get("x") is not None else el.get("relX")
        raw_y = el.get("y") if el.get("y") is not None else el.get("relY")
        x = float(raw_x or 0)
        y = float(raw_y or 0)
        if y < 0.06 or y > 0.97 or x < 0.02 or x > 0.98:
            continue
        lbl = str(el.get("label") if el.get("label") is not None else (el.get("title") or "")).strip()
        role = el.get("role") or ""
        w = float(el.get("w") or 0)
        h = float(el.get("h") or 0)
        if w > 0.92 and h > 0.35:
            continue
        cands.append({
            "source": "ax",
            "role": role,
            "label": lbl,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "priority": 2 if role in ("AXButton", "AXTab", "AXRadioButton", "AXCheckBox", "AXSwitch", "AXSegmentedControl") else 1,
        })

    real_ocr_labels = set()
    for b in (ocr_boxes or []):
        bw = float(b.get("w") or 0)
        bh = float(b.get("h") or 0)
        if bw > 0 or bh > 0:
            raw_txt = (b.get("text") if b.get("text") is not None else b.get("t")) or ""
            nt = _norm(str(raw_txt))
            if nt:
                real_ocr_labels.add(nt)

    for b in (ocr_boxes or []):
        x = float(b.get("x") or 0)
        y = float(b.get("y") or 0)
        if y < 0.06 or y > 0.97 or x < 0.02 or x > 0.98:
            continue
        txt = (b.get("text") if b.get("text") is not None else b.get("t")) or ""
        txt = str(txt).strip()
        if not txt:
            continue
        bw = float(b.get("w") or 0)
        bh = float(b.get("h") or 0)
        # 过滤双通道 ROI 补扫产生的零尺寸占位框：顶部硬编码 (0.5, 0.1) 一律丢弃，其余若已有真实坐标框则去重丢弃
        if bw <= 0 and bh <= 0 and (y <= 0.15 or _norm(txt) in real_ocr_labels):
            continue
        cands.append({
            "source": "ocr",
            "role": "OCRText",
            "label": txt,
            "x": x,
            "y": y,
            "w": bw,
            "h": bh,
            "priority": 1,
        })
    return cands


def _normalize_volatile_text(text):
    """剥离动态时钟/百分比/纯数字，保留稳定的语义骨架用于结构去重。"""
    s = _norm(text)
    if not s:
        return ""
    s = re.sub(r"\d{1,2}:\d{2}(?::\d{2})?", "#T", s)
    s = re.sub(r"\d+", "#", s)
    return s


def compute_structure_sigs(ui_tree=None, ocr_boxes=None):
    """生成屏蔽状态栏 (y<0.06) 与动态文本后的结构签名集合（DroidBot/LLM-Explorer 风格）。"""
    if isinstance(ui_tree, list):
        ui_tree = {"elements": ui_tree}
    sigs = set()
    for el in (ui_tree or {}).get("elements") or []:
        if not isinstance(el, dict) or el.get("enabled") is False:
            continue
        ry = float(el.get("y") if el.get("y") is not None else (el.get("relY") or 0))
        rx = float(el.get("x") if el.get("x") is not None else (el.get("relX") or 0))
        if ry < 0.06:
            continue
        role = str(el.get("role") or "AX")
        bx = int(round(rx * 6))
        by = int(round(ry * 10))
        lbl = _normalize_volatile_text(el.get("label") or el.get("title") or "")[:12]
        sigs.add("%s|%d|%d|%s" % (role, bx, by, lbl))
    if not sigs:
        for b in (ocr_boxes or []):
            ry = float(b.get("y") or 0)
            rx = float(b.get("x") or 0)
            if ry < 0.06:
                continue
            txt = _normalize_volatile_text(b.get("text") or b.get("t") or "")[:12]
            if txt:
                sigs.add("OCR|%d|%d|%s" % (int(round(rx * 6)), int(round(ry * 10)), txt))
    return sigs


def compute_structure_hash(ui_tree=None, ocr_boxes=None):
    """返回屏蔽动态状态栏与数字后的页面结构 SHA-256 短哈希（12 位 hex）。"""
    sigs = sorted(compute_structure_sigs(ui_tree=ui_tree, ocr_boxes=ocr_boxes))
    if not sigs:
        return "empty"
    return hashlib.sha256("\n".join(sigs).encode("utf-8")).hexdigest()[:12]


def tree_jaccard_similarity(sig_a, sig_b):
    """计算两页归一化控件集合的 Jaccard 相似度（>=0.85 视为同一结构页）。"""
    if not sig_a or not sig_b:
        return 0.0
    inter = len(sig_a & sig_b)
    union = len(sig_a | sig_b)
    return inter / float(union) if union else 0.0


TAG_LIMIT_MAX = 2  # 借鉴 AppCrawler：同类同区域卡片最多点 2 次，防止信息流吞光 40 步预算
EVS_BACKTRACK_THRESHOLD = 0.1  # 借鉴 GraphDroid：当前页探索价值分 < 0.1 时立即回溯


class AutoExplorer(object):
    """有状态的本地 UI 自动探索决策器：融合 UTG 状态图、瞬时 INEFFECTIVE 标记、EVS 回溯与安全护栏。"""

    def __init__(self, allow_permissions=True, probe_subscription=True, allow_scroll=False, allow_hid_fallback=False, visual_grounding_fn=None):
        self.allow_permissions = bool(allow_permissions)
        self.probe_subscription = bool(probe_subscription)
        self.allow_scroll = bool(allow_scroll)
        self.allow_hid_fallback = bool(allow_hid_fallback)
        self.visual_grounding_fn = visual_grounding_fn
        self.safety_guard = safety_guard.SafetyGuard()
        self.clicked_grid = set()   # {(page_key, gx, gy)}
        self.blacklisted_zones = set()  # Tier 3 失效热区黑名单 {(page_key, gx, gy)}
        self.hid_tried_keys = set()     # Tier 1 已尝试过 CoreDevice HID 的热区
        self.consecutive_ineffective = 0
        self.page_stagnant_counts = {}
        self.last_click_meta = None     # (page_key, x, y, label)
        self.visited_tabs = set()   # 全局已访问底部 Tab 槽位，防止跨 Tab 来回乒乓
        self.page_feature_clicks = {}  # {page_key: 已在当前页探索的功能入口次数}
        self.scrolled_pages = set()
        self.swiped_onboarding = set()
        self.gesture_swiped = set()
        self.gesture_dir_counts = {}
        self.wait_streak = 0
        self.stagnant_streak = 0
        self.visited_pages = []
        # UTG 与 LLM-Explorer / GraphDroid 状态机
        self.utg = {}               # {src_state: {action_sig: dst_state}}
        self.state_actions = {}     # {state: {action_sig: {status, visits, q}}}
        self.tag_group_counts = {}  # {(state, role, y_zone): count}
        self.last_transition = None # (src_state, action_sig, role, y_zone)
        self.paywall_waits = {}
        self.paywall_wait_total = 0
        self.probed_paywalls = set()
        self.probed_paywall_total = 0
        self.paywall_tiers_clicked = {}
        self.paywall_tiers_total = 0
        self.paywall_tier_labels_clicked = set()
        self.paywall_corner_sides_tried = set()
        self.awaiting_purchase_dismiss = False
        self.ad_waits = {}
        self.ad_wait_total = 0
        self.ad_dismissed = 0
        self.purchase_popup_hits = 0
        self.quiz_answered = set()
        self.cta_retries = {}

    def _grid_key(self, page_key, x, y):
        return (page_key or "default", int(round(float(x) * 10)), int(round(float(y) * 10)))

    def _tab_slot(self, c):
        return int(round(float(c.get("x") or 0.0) * 6))

    def _action_sig(self, c):
        role = c.get("role") or "EL"
        lbl = _normalize_volatile_text(c.get("label") or "")[:18]
        gx = int(round(float(c.get("x") or 0.0) * 10))
        gy = int(round(float(c.get("y") or 0.0) * 10))
        return "%s|%s|%d,%d" % (role, lbl, gx, gy)

    def _tag_group_key(self, page_key, c):
        role = c.get("role") or "EL"
        y_zone = int(float(c.get("y") or 0.0) * 4)
        return (page_key or "default", role, y_zone)

    def _is_ineffective(self, page_key, c):
        acts = self.state_actions.get(page_key or "default") or {}
        info = acts.get(self._action_sig(c))
        return bool(info and info.get("status") == "INEFFECTIVE")

    def _is_clicked(self, page_key, x, y):
        gk = self._grid_key(page_key, x, y)
        return gk in self.clicked_grid or gk in self.blacklisted_zones

    def mark_clicked(self, page_key, x, y):
        if x is None or y is None:
            return
        self.clicked_grid.add(self._grid_key(page_key, x, y))

    def _guard_click(self, decision, cands, tags):
        verdict = self.safety_guard.evaluate_pre_action(
            decision,
            cands=cands,
            tags=tags,
            allow_purchase_probe=bool(decision.get("probePurchase")),
        )
        return verdict.get("verdict") == "allow"

    def record_transition(self, new_page_key, visual_changed=True, dst_bundle_id=None, target_bundle_id=None):
        """记录上一动作后的状态转移（LLM-Explorer 风格）：s'==s 且无视觉变化时瞬时标为 INEFFECTIVE 并驱动 Loop Breaker。"""
        if not self.last_transition:
            return "ok"
        src, sig, role, y_zone = self.last_transition
        self.last_transition = None
        src_acts = self.state_actions.setdefault(src, {})
        info = src_acts.setdefault(sig, {"status": "UNEXPLORED", "visits": 0, "q": 0.0})
        info["visits"] += 1

        post = self.safety_guard.evaluate_post_action(dst_bundle_id=dst_bundle_id, target_bundle_id=target_bundle_id)
        if post.get("verdict") == "restore_app":
            info["status"] = "INEFFECTIVE"
            info["q"] = round(info["q"] - 5.0, 2)
            self.consecutive_ineffective += 1
            return "restore_app"

        is_new_state = (new_page_key not in self.utg) and (new_page_key != src)
        self.utg.setdefault(src, {})[sig] = new_page_key
        if not visual_changed:
            info["status"] = "INEFFECTIVE"
            info["q"] = round(info["q"] - 5.0, 2)
            self.consecutive_ineffective += 1
            self.page_stagnant_counts[src] = self.page_stagnant_counts.get(src, 0) + 1
            if (info["visits"] >= 2 or self.page_stagnant_counts[src] >= 3) and self.last_click_meta:
                lpk, lx, ly, _ = self.last_click_meta
                if lpk == src:
                    self.blacklisted_zones.add(self._grid_key(lpk, lx, ly))
            return "ineffective"
        self.consecutive_ineffective = 0
        info["status"] = "EXPLORED"
        reward = 1.0 if is_new_state else 0.0
        info["q"] = round(info["q"] + 0.8 * (reward - info["q"]), 2)
        return "explored"

    def compute_evs(self, page_key, cands):
        """计算当前页探索价值分 EVS(s) = 未探索局部动作数 / max(1, 总局部动作数)。"""
        local = [c for c in (cands or []) if 0.07 <= float(c.get("y") or 0.0) < 0.84 and not _is_dangerous(c.get("label") or "")]
        if not local:
            return 0.0
        unexp = [c for c in local if not self._is_clicked(page_key, c["x"], c["y"]) and not self._is_ineffective(page_key, c)]
        return round(len(unexp) / float(max(1, len(local))), 3)

    def utg_summary(self):
        nodes = set(self.utg.keys())
        edges = 0
        for mp in self.utg.values():
            edges += len(mp)
            for dst in mp.values():
                nodes.add(dst)
        ineff = 0
        for acts in self.state_actions.values():
            for info in acts.values():
                if info.get("status") == "INEFFECTIVE":
                    ineff += 1
        return {
            "nodes": len(nodes),
            "edges": edges,
            "ineffectiveCount": ineff,
        }

    def _pick_first(self, cands, matcher, page_key, paywall_mode=False, sort_key=None, respect_tag_limit=False):
        hits = []
        for c in cands:
            lbl = c.get("label") or ""
            if _is_dangerous(lbl, allow_paywall_block=(not paywall_mode)):
                continue
            if not matcher(c) or self._is_clicked(page_key, c["x"], c["y"]) or self._is_ineffective(page_key, c):
                continue
            if respect_tag_limit:
                gk = self._tag_group_key(page_key, c)
                if self.tag_group_counts.get(gk, 0) >= TAG_LIMIT_MAX:
                    continue
            hits.append(c)
        if not hits:
            return None
        if sort_key:
            hits.sort(key=sort_key)
        else:
            hits.sort(key=lambda c: (-c.get("priority", 0), c["y"], c["x"]))
        return hits[0]

    def decide_next_action(self, img=None, ocr_text="", ocr_boxes=None, ui_tree=None, tags=None, page_key="default"):
        """根据视觉画面 + OCR 坐标框 + AX 控件树，返回下一步安全动作。"""
        tags = list(tags or [])
        if isinstance(ui_tree, list):
            ui_tree = {"elements": ui_tree}
        else:
            ui_tree = ui_tree or {}
        ocr_boxes = ocr_boxes or []
        dlg_text = ((ui_tree.get("systemDialog") or {}).get("text") or "")
        text_low = _norm((ocr_text or "") + " " + dlg_text)
        cands = _collect_candidates(ui_tree, ocr_boxes)

        def _click_res(c, reason, label_override=None, count_tag_group=False, allow_grid_reset=True):
            self.wait_streak = 0
            self.stagnant_streak = 0
            self.purchase_popup_hits = 0
            self.mark_clicked(page_key, c["x"], c["y"])
            self.last_click_meta = (page_key or "default", round(float(c["x"]), 3), round(float(c["y"]), 3), label_override or c.get("label") or "")
            sig = self._action_sig(c)
            gk = self._tag_group_key(page_key, c)
            self.last_transition = (page_key or "default", sig, gk[1], gk[2])
            if count_tag_group:
                self.tag_group_counts[gk] = self.tag_group_counts.get(gk, 0) + 1
            cy = float(c.get("y") or 0.0)
            if (
                allow_grid_reset
                and c.get("source") == "ax"
                and c.get("role") in ("AXButton", "AXCell", "AXSwitch", "AXSegmentedControl")
                and 0.20 <= cy <= 0.75
                and not _matches_any(c.get("label") or "", FORWARD_CTA_WORDS)
            ):
                self.clicked_grid = {
                    k for k in self.clicked_grid
                    if not (k[0] == (page_key or "default") and k[2] >= 7)
                }
            return {
                "action": "click",
                "x": round(float(c["x"]), 3),
                "y": round(float(c["y"]), 3),
                "label": label_override or c.get("label") or "点击控件",
                "targetLabel": (c.get("label") or "").strip() if not label_override else "",
                "actionSig": sig,
                "reason": reason,
            }

        # 1. 最高优先级：系统内购 / 系统弹窗熔断（严禁确认付款；探测订阅弹出后立即安全取消；权限允许模式自动允许非购买权限）
        sys_dlg = ui_tree.get("systemDialog")
        sys_bid = ((sys_dlg or {}).get("bundleId") or "").lower()
        is_purchase_popup = any(k in text_low for k in SYSTEM_PURCHASE_KEYS)
        is_purchase_sys = is_purchase_popup or (sys_bid in PURCHASE_SYS_BUNDLES)
        if sys_dlg or is_purchase_popup:
            self.wait_streak = 0
            if is_purchase_sys:
                self.purchase_popup_hits += 1
                max_purchase_hits = 3 if self.awaiting_purchase_dismiss else 2
                if self.purchase_popup_hits >= max_purchase_hits:
                    self.awaiting_purchase_dismiss = False
                    return {
                        "action": "stop",
                        "stopReason": "purchase_popup_blocked",
                        "label": "系统内购弹窗已拦截暂停",
                        "reason": "连续检测到系统内购确认弹窗（严禁自动确认购买），已安全熔断停止，请手动处理后切至试用态续录",
                    }
            else:
                self.purchase_popup_hits = 0
            if sys_dlg:
                btns = sys_dlg.get("buttons") or []
                if self.allow_permissions and not is_purchase_sys:
                    for w in ALLOW_PERMISSION_WORDS:
                        for b in btns:
                            bl = _norm(b.get("label")).replace("\u2019", "'")
                            matched = bool(re.search(r"\bok\b", bl)) if w == "ok" else (w in bl)
                            if matched and _matches_allow(b.get("label")) and not _is_dangerous(bl, allow_paywall_block=False):
                                if b.get("wdaAlertButton"):
                                    fb = self._pick_first(cands, lambda c: _matches_allow(c["label"]), page_key, paywall_mode=True)
                                    return {
                                        "action": "wda_alert_accept",
                                        "button": b["wdaAlertButton"],
                                        "x": round(float(fb["x"]), 3) if fb else None,
                                        "y": round(float(fb["y"]), 3) if fb else None,
                                        "label": "允许系统权限弹窗 (" + b["label"] + ")",
                                        "reason": "权限允许模式：通过 WDA 原生确认系统权限弹窗",
                                    }
                                return {
                                    "action": "click_abs",
                                    "absX": float(b["absX"]),
                                    "absY": float(b["absY"]),
                                    "label": "允许系统权限弹窗 (" + b["label"] + ")",
                                    "reason": "权限允许模式：自动点击系统权限允许按钮",
                                }
                for w in CANCEL_SAFE_WORDS:
                    for b in btns:
                        bl = _norm(b.get("label"))
                        if w in bl and not _is_dangerous(bl, allow_paywall_block=False):
                            is_probe_cancel = bool(is_purchase_sys and self.awaiting_purchase_dismiss)
                            if is_probe_cancel:
                                self.awaiting_purchase_dismiss = False
                            if b.get("wdaAlertButton"):
                                return {
                                    "action": "wda_alert_dismiss",
                                    "button": b["wdaAlertButton"],
                                    "label": ("关闭订阅支付弹窗 (" + b["label"] + ")") if is_probe_cancel else ("取消系统弹窗 (" + b["label"] + ")"),
                                    "reason": "已记录订阅支付弹窗，立即安全关闭支付（绝不确认扣款）" if is_probe_cancel else "系统弹窗熔断：仅点击安全取消项",
                                }
                            return {
                                "action": "click_abs",
                                "absX": float(b["absX"]),
                                "absY": float(b["absY"]),
                                "label": ("关闭订阅支付弹窗 (" + b["label"] + ")") if is_probe_cancel else ("取消系统弹窗 (" + b["label"] + ")"),
                                "reason": "已记录订阅支付弹窗，立即安全关闭支付（绝不确认扣款）" if is_probe_cancel else "系统弹窗熔断：仅点击安全取消项",
                            }
            if self.allow_permissions and not is_purchase_sys:
                allow_in_win = self._pick_first(
                    cands,
                    lambda c: _matches_allow(c["label"]),
                    page_key,
                    paywall_mode=True,
                    sort_key=lambda c: (-c.get("priority", 0), c["y"], -c["x"]),
                )
                if allow_in_win:
                    return _click_res(allow_in_win, "系统权限弹窗：自动点击允许")
            safe_in_win = self._pick_first(
                cands,
                lambda c: _matches_any(c["label"], CANCEL_SAFE_WORDS),
                page_key,
                paywall_mode=True,
                sort_key=lambda c: (c["y"], -c["x"]),
            )
            if safe_in_win:
                keep_hits = self.purchase_popup_hits
                is_probe_cancel = bool(is_purchase_sys and self.awaiting_purchase_dismiss)
                if is_probe_cancel:
                    self.awaiting_purchase_dismiss = False
                res = _click_res(
                    safe_in_win,
                    "已记录订阅支付弹窗，安全关闭支付（绝不确认扣款）" if is_probe_cancel else "系统内购/权限弹窗：安全取消",
                    label_override=("关闭订阅支付弹窗 (" + (safe_in_win.get("label") or "取消") + ")") if is_probe_cancel else None,
                )
                self.purchase_popup_hits = keep_hits
                return res
            if is_purchase_sys and self.purchase_popup_hits >= 1:
                return {
                    "action": "key",
                    "keycode": 53,
                    "x": None,
                    "y": None,
                    "label": "Esc 关闭订阅支付弹窗" if self.awaiting_purchase_dismiss else "Esc 取消内购/系统弹窗",
                    "reason": "已记录订阅支付弹窗，发送 Esc 安全关闭支付（绝不确认扣款）" if self.awaiting_purchase_dismiss else "检测到系统内购/弹窗，先发送 Esc 尝试安全关闭（若未消退则立即熔断）",
                }
            return {
                "action": "key",
                "keycode": 53,
                "x": None,
                "y": None,
                "label": "Esc 取消内购/系统弹窗",
                "reason": "检测到系统内购/弹窗，发送 Esc 安全关闭",
            }
        self.purchase_popup_hits = 0
        self.awaiting_purchase_dismiss = False

        # 2. 启动闪屏 / 载入过渡页等待
        is_loading = ("splash" in tags) or (len(text_low) <= 45 and any(k in text_low for k in SPLASH_WAIT_KEYS))
        if is_loading and self.wait_streak < 3:
            self.wait_streak += 1
            return {
                "action": "wait",
                "label": "等待加载完成",
                "reason": "当前为启动/加载过渡页 (%d/3)" % self.wait_streak,
            }

        # 2.5 内置开屏/插屏/激励广告自动跳过与关闭（严禁点击广告下载/外跳 CTA）
        has_ad_badge = any(
            _norm(c.get("label") or "") in ("ad", "ads", "广告", "廣告", "赞助", "贊助") and c["y"] <= 0.30
            for c in cands
        )
        has_ad_hint = any(k in text_low for k in AD_INTERSTITIAL_HINTS) or has_ad_badge
        has_ad_cta = any(_matches_any(c.get("label") or "", AD_DANGEROUS_CTA_WORDS) for c in cands)
        has_ad_countdown = bool(AD_COUNTDOWN_RE.search(text_low))
        is_ad_screen = ("paywall" not in tags) and (
            has_ad_hint or (has_ad_countdown and has_ad_cta)
        )
        if is_ad_screen:
            ad_close_txt = self._pick_first(
                cands,
                lambda c: (
                    _matches_any(c["label"], CLOSE_SKIP_WORDS)
                    or _norm(c["label"]) in AD_CLOSE_SYMBOLS
                )
                and not _matches_any(c["label"], AD_DANGEROUS_CTA_WORDS)
                and not AD_COUNTDOWN_RE.search(_norm(c["label"])),
                page_key,
                paywall_mode=True,
                sort_key=lambda c: (0 if c["y"] < 0.25 else 1, 0 if c["x"] > 0.72 else 1, c["y"]),
            )
            if ad_close_txt:
                self.ad_dismissed += 1
                return _click_res(ad_close_txt, "内置广告：点击关闭/跳过继续下一步", label_override="跳过内置广告 (" + (ad_close_txt.get("label") or "×") + ")")

            ad_corner = detect_corner_close_icon(img, ocr_boxes=ocr_boxes, prefer_right=True, allow_high_corner=True)
            if ad_corner and not self._is_clicked(page_key, ad_corner[0], ad_corner[1]):
                self.wait_streak = 0
                self.ad_dismissed += 1
                self.mark_clicked(page_key, ad_corner[0], ad_corner[1])
                return {
                    "action": "click",
                    "x": ad_corner[0],
                    "y": ad_corner[1],
                    "label": "关闭内置广告 (×)",
                    "reason": "视觉定位广告顶部%s关闭图标" % ("右上角" if ad_corner[2] == "right" else "左上角"),
                }

            ad_cnt = self.ad_waits.get(page_key, 0)
            if ad_cnt < 6 and self.ad_wait_total < 12:
                self.ad_waits[page_key] = ad_cnt + 1
                self.ad_wait_total += 1
                return {
                    "action": "wait",
                    "waitFast": True,
                    "label": "等待内置广告倒计时结束",
                    "reason": "检测到内置广告，等待倒计时出现关闭按钮 (%d/6)" % (ad_cnt + 1),
                }

            for rx, ry, side_lbl in ((0.92, 0.09, "右上角"), (0.08, 0.09, "左上角")):
                if not self._is_clicked(page_key, rx, ry):
                    self.wait_streak = 0
                    self.ad_dismissed += 1
                    self.mark_clicked(page_key, rx, ry)
                    return {
                        "action": "click",
                        "x": rx,
                        "y": ry,
                        "label": "尝试关闭内置广告 (×)",
                        "reason": "广告倒计时已结束，尝试点击%s关闭位继续下一步" % side_lbl,
                    }

        # 3. 应用内 / 覆层系统权限请求弹窗（默认自动点允许，避免卡壳）
        is_perm_prompt = ("permission" in tags) or ("paywall" not in tags and any(k in text_low for k in PERMISSION_PROMPT_HINTS))
        if is_perm_prompt:
            if self.allow_permissions:
                hit = self._pick_first(
                    cands,
                    lambda c: _matches_allow(c["label"]),
                    page_key,
                    sort_key=lambda c: (-c.get("priority", 0), c["y"], -c["x"]),
                )
                if hit:
                    return _click_res(hit, "权限弹窗：自动点击允许授权")
            hit = self._pick_first(
                cands,
                lambda c: _matches_any(c["label"], CANCEL_SAFE_WORDS),
                page_key,
                sort_key=lambda c: (-c.get("priority", 0), c["y"]),
            )
            if hit:
                return _click_res(hit, "权限弹窗：选择不跟踪或暂不授权")

        # 4. 付费墙 / 优惠页：首次抵达先探测点击一次订阅 CTA 触发系统支付弹窗记录（随后自动取消），再找文字关闭或角落自绘 '×'
        has_home_tabs = sum(
            1 for c in cands
            if c["y"] >= 0.84 and len(_norm(c.get("label") or "")) >= 1
            and not _matches_any(c.get("label") or "", PAYWALL_CTA_BLOCK_WORDS)
        ) >= 2
        if "paywall" in tags or ("offer" in tags and not has_home_tabs):
            if (
                self.probe_subscription
                and page_key not in self.probed_paywalls
                and self.probed_paywall_total < 1
                and self.paywall_waits.get(page_key, 0) == 0
            ):
                sub_cta = self._pick_first(
                    cands,
                    lambda c: _matches_any(c["label"], PAYWALL_CTA_BLOCK_WORDS)
                    and c["y"] >= 0.48
                    and not _matches_any(c["label"], CLOSE_SKIP_WORDS),
                    page_key,
                    paywall_mode=False,
                    sort_key=lambda c: (-c.get("priority", 0), -c["y"]),
                )
                if sub_cta:
                    self.probed_paywalls.add(page_key)
                    self.probed_paywall_total += 1
                    self.awaiting_purchase_dismiss = True
                    res = _click_res(
                        sub_cta,
                        "付费墙订阅探测：点击一次订阅 CTA 触发支付弹窗记录方案详情，随后立即安全关闭支付",
                        label_override="探测订阅弹出 (" + (sub_cta.get("label") or "订阅") + ")",
                        allow_grid_reset=False,
                    )
                    res["probePurchase"] = True
                    return res

            # 在关闭付费墙前，最多自动切换 2 个未点过的非购买价格档位（年付/月付/周付/终身），全局去重且过滤卖点文案
            tier_cnt = self.paywall_tiers_clicked.get(page_key, 0)
            if tier_cnt < 2 and self.paywall_tiers_total < 2:
                plan_hit = self._pick_first(
                    cands,
                    lambda c: _matches_any(c["label"], PLAN_OPTION_WORDS)
                    and 0.45 <= c["y"] <= 0.88
                    and len(_norm(c["label"])) <= 18
                    and not _matches_any(c["label"], PLAN_NOISE_WORDS)
                    and _norm(c["label"]) not in self.paywall_tier_labels_clicked,
                    page_key,
                    paywall_mode=True,
                    sort_key=lambda c: (-c.get("priority", 0), c["y"], c["x"]),
                )
                if plan_hit:
                    self.paywall_tiers_clicked[page_key] = tier_cnt + 1
                    self.paywall_tiers_total += 1
                    self.paywall_tier_labels_clicked.add(_norm(plan_hit["label"]))
                    return _click_res(
                        plan_hit,
                        "付费墙多档位比价：切换方案档位记录价格差异（绝不触发购买）",
                        allow_grid_reset=False,
                    )

            close_txt = self._pick_first(
                cands,
                lambda c: _matches_any(c["label"], CLOSE_SKIP_WORDS)
                or _norm(c["label"]) in ("x", "×", "✕", "✖"),
                page_key,
                paywall_mode=True,
                sort_key=lambda c: (0 if c["y"] < 0.25 else 1, c["y"], c["x"]),
            )
            if close_txt:
                return _click_res(
                    close_txt,
                    "付费墙：点击关闭/跳过按钮进入下一阶段",
                    allow_grid_reset=False,
                )

            prefer_right = ("left" in self.paywall_corner_sides_tried) and ("right" not in self.paywall_corner_sides_tried)
            corner = detect_corner_close_icon(
                img, ocr_boxes=ocr_boxes, prefer_right=prefer_right, allow_high_corner=True
            )
            if corner and corner[2] not in self.paywall_corner_sides_tried and not self._is_clicked(page_key, corner[0], corner[1]):
                self.wait_streak = 0
                self.paywall_corner_sides_tried.add(corner[2])
                self.mark_clicked(page_key, corner[0], corner[1])
                self.last_transition = (page_key or "default", "CORNER_CLOSE|%s" % corner[2], "PAYWALL_CLOSE", 0)
                return {
                    "action": "click",
                    "x": corner[0],
                    "y": corner[1],
                    "label": "关闭付费墙 (×)",
                    "reason": "视觉定位顶部%s关闭图标" % ("左上角" if corner[2] == "left" else "右上角"),
                }

            cnt = self.paywall_waits.get(page_key, 0)
            if cnt < 3 and self.paywall_wait_total < 5:
                self.paywall_waits[page_key] = cnt + 1
                self.paywall_wait_total += 1
                return {
                    "action": "wait",
                    "label": "等待付费墙关闭按钮出现",
                    "reason": "付费墙停留等待延迟关闭按钮 (%d/3)" % (cnt + 1),
                }

            return {
                "action": "stop",
                "stopReason": "hard_paywall_handoff",
                "label": "硬付费墙已安全暂停",
                "reason": "硬付费墙已安全暂停（建议手动开启 0 元试用、立即取消续订并切至试用态续录 Pro 核心体验）",
            }

        # 5. 登录墙：找跳过入口，否则安全暂停让体验官决定（若已在首页有底部 Tab 且仅为弱设置项则不误停）
        strong_login = any(k in text_low for k in (
            "sign in with apple", "continue with apple", "sign in with google",
            "continue with google", "create account", "already have an account",
            "手机号登录", "手機號登錄", "通过 apple 登录", "使用 apple 登入", "获取验证码",
        ))
        if "signup" in tags and (not has_home_tabs or strong_login):
            skip_login = self._pick_first(
                cands,
                lambda c: _matches_any(c["label"], CLOSE_SKIP_WORDS)
                or _norm(c["label"]) in ("x", "×", "✕", "✖"),
                page_key,
                sort_key=lambda c: (0 if c["y"] < 0.25 else 1, c["y"]),
            )
            if skip_login:
                return _click_res(skip_login, "登录墙：点击跳过继续体验")
            return {
                "action": "stop",
                "stopReason": "login_wall_handoff",
                "label": "遇到登录页已安全暂停",
                "reason": "遇到登录页（无跳过按钮，已安全暂停，可手动登录后继续）",
            }

        # 6. 问卷页 / 引导推进页
        if "quiz" in tags and page_key not in self.quiz_answered:
            opt = self._pick_first(
                cands,
                lambda c: 0.28 <= c["y"] <= 0.76
                and len(_norm(c["label"])) >= 2
                and not _matches_any(c["label"], FORWARD_CTA_WORDS)
                and "?" not in (c["label"] or "")
                and "？" not in (c["label"] or ""),
                page_key,
            )
            if opt:
                self.quiz_answered.add(page_key)
                return _click_res(opt, "引导问卷：勾选未选择项")

        cta = self._pick_first(
            cands,
            lambda c: _matches_any(c["label"], FORWARD_CTA_WORDS) and c["y"] >= 0.45,
            page_key,
            sort_key=lambda c: (-c["y"], -c.get("priority", 0)),
        )
        if cta:
            return _click_res(cta, "点击引导推进按钮")
        if "onboarding" in tags and "home" not in tags and not has_home_tabs:
            retry_ctas = [
                c for c in cands
                if _matches_any(c.get("label") or "", FORWARD_CTA_WORDS)
                and c["y"] >= 0.45
                and not _is_dangerous(c.get("label") or "")
            ]
            if retry_ctas:
                retry_ctas.sort(key=lambda c: (-c["y"], -c.get("priority", 0)))
                rc = retry_ctas[0]
                rkey = self._grid_key(page_key, rc["x"], rc["y"])
                cnt = self.cta_retries.get(rkey, 0)
                if cnt < 2:
                    self.cta_retries[rkey] = cnt + 1
                    return _click_res(rc, "引导推进按钮二次确认点击")

        # 6.4 交互手势教学识别（如“往右拽出不要的照片”）：按方向全局限次防 OCR 抖动反复空滑，并写入状态转移用于 INEFFECTIVE 判定
        if self.allow_scroll and page_key not in self.gesture_swiped:
            g_dir = None
            g_action = None
            if any(k in text_low for k in ("往右拽", "向右滑", "右滑", "向右拖", "swipe right", "drag right")):
                g_dir = "right"
                g_action = (0.25, 0.56, 0.85, 0.56, "按引导向右滑动")
            elif any(k in text_low for k in ("往左拽", "向左滑", "左滑", "向左拖", "swipe left", "drag left")):
                g_dir = "left"
                g_action = (0.82, 0.56, 0.18, 0.56, "按引导向左滑动")
            elif any(k in text_low for k in ("往上滑", "向上滑", "上滑", "swipe up")):
                g_dir = "up"
                g_action = (0.50, 0.72, 0.50, 0.28, "按引导向上滑动")
            if g_action is not None and self.gesture_dir_counts.get(g_dir, 0) < 2:
                self.gesture_swiped.add(page_key)
                self.gesture_dir_counts[g_dir] = self.gesture_dir_counts.get(g_dir, 0) + 1
                self.last_transition = (page_key or "default", "SCROLL|" + g_dir, "GESTURE", 2)
                self.wait_streak = 0
                self.stagnant_streak = 0
                return {
                    "action": "scroll",
                    "fromX": g_action[0],
                    "fromY": g_action[1],
                    "toX": g_action[2],
                    "toY": g_action[3],
                    "label": g_action[4],
                    "reason": "识别到页面手势教学提示，自动执行对应滑动操作",
                }

        # 6.45 引导页顶部跳过/关闭出口：优先点击右上角“跳过/Skip/先逛逛”等入口，避免无意义左滑空转
        if "onboarding" in tags and "home" not in tags and not has_home_tabs:
            top_skip = self._pick_first(
                cands,
                lambda c: _matches_any(c["label"], CLOSE_SKIP_WORDS) and c["y"] < 0.22,
                page_key,
                sort_key=lambda c: (0 if c["x"] > 0.7 else 1, c["y"], -c.get("priority", 0)),
            )
            if top_skip:
                return _click_res(top_skip, "引导页：点击顶部跳过/关闭按钮进入下一步")

        # 6.5 视觉兜底：当引导/介绍页的底部高对比度居中胶囊主按钮（如“继续”）被 OCR 与 AX 同时漏检时，优先点击该主按钮
        if "home" not in tags and not has_home_tabs and "paywall" not in tags and "offer" not in tags and "signup" not in tags:
            pill = detect_bottom_cta_pill(img, ocr_boxes=ocr_boxes)
            if pill and not self._is_clicked(page_key, pill[0], pill[1]):
                pill_dec = {
                    "action": "click",
                    "x": pill[0],
                    "y": pill[1],
                    "label": "底部主按钮 (视觉定位)",
                    "targetLabel": "",
                    "reason": "视觉定位底部高对比度居中胶囊主按钮（避免误点画面中的相册/正文文字）",
                }
                if self._guard_click(pill_dec, cands, tags):
                    self.wait_streak = 0
                    self.stagnant_streak = 0
                    self.mark_clicked(page_key, pill[0], pill[1])
                    self.last_click_meta = (page_key or "default", pill[0], pill[1], pill_dec["label"])
                    self.last_transition = (page_key or "default", "PILL_CTA|%.2f,%.2f" % (pill[0], pill[1]), "PILL", 3)
                    return pill_dec
                self.blacklisted_zones.add(self._grid_key(page_key, pill[0], pill[1]))
            # 6.6 横向轮播引导兜底：若当前引导页无按钮也无胶囊主按钮，在真机上尝试左滑翻页，并写入状态转移防空滑
            if (
                "onboarding" in tags
                and self.allow_scroll
                and page_key not in self.swiped_onboarding
                and len(self.swiped_onboarding) < 2
            ):
                self.swiped_onboarding.add(page_key)
                self.last_transition = (page_key or "default", "SCROLL|onboarding_left", "ONBOARDING", 2)
                self.wait_streak = 0
                return {
                    "action": "scroll",
                    "fromX": 0.82,
                    "fromY": 0.55,
                    "toX": 0.18,
                    "toY": 0.55,
                    "label": "左滑翻过引导轮播页",
                    "reason": "当前引导页未检测到前进按钮，尝试横向左滑进入下一引导页",
                }

        # 7. 未订阅态全功能与实际使用深度巡航：受 tagLimitMax=2 约束，先在当前页体验 1~2 个核心功能/卡片入口，再跨底部 Tab 遍历
        cur_evs = self.compute_evs(page_key, cands)
        feat_clicks = self.page_feature_clicks.get(page_key, 0)
        in_page_feat = self._pick_first(
            cands,
            _is_feature_entry,
            page_key,
            sort_key=lambda c: (-c.get("priority", 0), 0 if 0.16 <= c["y"] <= 0.78 else 1, c["y"], c["x"]),
            respect_tag_limit=True,
        )
        if in_page_feat and feat_clicks < 2 and cur_evs >= EVS_BACKTRACK_THRESHOLD:
            self.page_feature_clicks[page_key] = feat_clicks + 1
            lbl = in_page_feat.get("label") or ("右上功能按钮" if in_page_feat["x"] > 0.8 else "功能入口")
            return _click_res(in_page_feat, "体验未订阅态页面功能入口与使用记录", label_override=lbl, count_tag_group=True)

        # 8. 主界面底部功能 Tab 全局不重复巡航（记忆全局槽位，避免跨 Tab 来回乒乓）
        bottom_tabs = [c for c in cands if c["y"] >= 0.84 and len(_norm(c.get("label") or "")) >= 1 and not _is_dangerous(c.get("label") or "")]
        if len(bottom_tabs) >= 2 and not self.visited_tabs and feat_clicks > 0:
            leftmost = min(bottom_tabs, key=lambda c: c["x"])
            self.visited_tabs.add(self._tab_slot(leftmost))

        tab_hit = self._pick_first(
            cands,
            lambda c: c["y"] >= 0.84 and len(_norm(c["label"])) >= 1 and self._tab_slot(c) not in self.visited_tabs,
            page_key,
            sort_key=lambda c: (c["x"], -c.get("priority", 0)),
        )
        if tab_hit:
            self.visited_tabs.add(self._tab_slot(tab_hit))
            return _click_res(tab_hit, "切换底部功能标签页")

        # 8.5 当前页剩余未点击的功能按钮/卡片继续深入体验（EVS 足够时才继续，否则立即走关闭/返回）
        if in_page_feat and feat_clicks < 4 and cur_evs >= EVS_BACKTRACK_THRESHOLD:
            self.page_feature_clicks[page_key] = feat_clicks + 1
            lbl = in_page_feat.get("label") or ("右上功能按钮" if in_page_feat["x"] > 0.8 else "功能入口")
            return _click_res(in_page_feat, "继续探索页面内其余功能入口", label_override=lbl, count_tag_group=True)

        # 8.8 真机长页面上滑滚动，探索首屏下方折叠的功能卡片与使用记录
        if self.allow_scroll and page_key not in self.scrolled_pages and len(self.scrolled_pages) < 4:
            self.scrolled_pages.add(page_key)
            self.last_transition = (page_key or "default", "SCROLL|down", "SCROLL", 2)
            self.wait_streak = 0
            return {
                "action": "scroll",
                "fromX": 0.50,
                "fromY": 0.74,
                "toX": 0.50,
                "toY": 0.28,
                "label": "上滑探索下方更多功能模块",
                "reason": "首屏可见入口已体验，上滑浏览下方折叠功能",
            }

        # 9. 通用弹窗/浮层关闭或二级页返回：先找文字关闭/角落自绘 '×'，再找左上返回
        modal_close = self._pick_first(
            cands,
            lambda c: _matches_any(c["label"], CLOSE_SKIP_WORDS)
            or _norm(c["label"]) in AD_CLOSE_SYMBOLS,
            page_key,
            sort_key=lambda c: (0 if c["y"] < 0.25 else 1, c["y"], -c["x"]),
        )
        if modal_close:
            return _click_res(modal_close, "关闭当前弹窗/浮层继续探索", label_override=modal_close.get("label") or "关闭 (×)")

        modal_corner = detect_corner_close_icon(img, ocr_boxes=ocr_boxes, prefer_right=True, allow_high_corner=False)
        if modal_corner and not self._is_clicked(page_key, modal_corner[0], modal_corner[1]):
            mc_dec = {
                "action": "click",
                "x": modal_corner[0],
                "y": modal_corner[1],
                "label": "关闭浮层 (×)",
                "reason": "视觉定位顶部%s关闭图标并继续探索" % ("右上角" if modal_corner[2] == "right" else "左上角"),
            }
            if self._guard_click(mc_dec, cands, tags):
                self.wait_streak = 0
                self.mark_clicked(page_key, modal_corner[0], modal_corner[1])
                self.last_click_meta = (page_key or "default", modal_corner[0], modal_corner[1], mc_dec["label"])
                self.last_transition = (page_key or "default", "CORNER_CLOSE|%s" % modal_corner[2], "MODAL_CLOSE", 0)
                return mc_dec
            self.blacklisted_zones.add(self._grid_key(page_key, modal_corner[0], modal_corner[1]))

        back_hit = self._pick_first(
            cands,
            lambda c: c["y"] < 0.22 and c["x"] < 0.25,
            page_key,
        )
        if back_hit:
            return _click_res(back_hit, "返回上一层级继续探索", label_override=back_hit.get("label") or "返回")

        # 10. 三层 Loop Breaker 脱困（Tier 1 CoreDevice HID 模态切换 → Tier 2 视觉 Grounding 钩子）
        lb_dec = self._decide_loop_breaker(img, ocr_text, ocr_boxes, tags, page_key, cands)
        if lb_dec:
            return lb_dec

        return {
            "action": "stop",
            "stopReason": "explore_completed",
            "label": "巡航完成",
            "reason": "已完成主要引导、广告跳过、付费墙及功能标签页全自动巡航",
        }

    def _decide_loop_breaker(self, img, ocr_text, ocr_boxes, tags, page_key, cands):
        """三层循环脱困器：Tier 1 切换 CoreDevice HID 触控模态；Tier 2 唤醒按需视觉 Grounding（经 SafetyGuard 校验）。"""
        pk = page_key or "default"
        # Tier 1: 同页点击无效 >= 1 次且启用 HID 兜底时，换用 CoreDevice HID 再试一次
        if self.allow_hid_fallback and self.consecutive_ineffective >= 1 and self.last_click_meta:
            lpk, lx, ly, llbl = self.last_click_meta
            hkey = self._grid_key(lpk, lx, ly)
            if lpk == pk and hkey not in self.hid_tried_keys and hkey not in self.blacklisted_zones:
                hid_dec = {
                    "action": "click",
                    "x": lx,
                    "y": ly,
                    "modality": "hid",
                    "loopBreakerTier": 1,
                    "label": "CoreDevice HID 备用点击 (%s)" % (llbl or "脱困"),
                    "targetLabel": llbl or "",
                    "reason": "Tier 1 Loop Breaker：WDA 点击无视觉变化，切换 CoreDevice HID 模态重试",
                }
                self.hid_tried_keys.add(hkey)
                if self._guard_click(hid_dec, cands, tags):
                    self.last_transition = (pk, "HID_TAP|%.2f,%.2f" % (lx, ly), "LOOP_BREAKER_T1", 2)
                    return hid_dec
                self.blacklisted_zones.add(hkey)

        # Tier 2: 按需唤醒外部/本地视觉 Grounding 回调（例如 Mac Studio 常驻 MLX / OmniParser），并强制通过 SafetyGuard
        if self.visual_grounding_fn and (self.consecutive_ineffective >= 2 or self.page_stagnant_counts.get(pk, 0) >= 2):
            try:
                vg = self.visual_grounding_fn(img=img, ocr_text=ocr_text, ocr_boxes=ocr_boxes, tags=tags, page_key=pk)
            except Exception:
                vg = None
            if isinstance(vg, dict) and vg.get("x") is not None and vg.get("y") is not None:
                vx = round(float(vg["x"]), 3)
                vy = round(float(vg["y"]), 3)
                if not self._is_clicked(pk, vx, vy):
                    vg_dec = {
                        "action": "click",
                        "x": vx,
                        "y": vy,
                        "loopBreakerTier": 2,
                        "label": vg.get("label") or "本地视觉 Grounding 脱困",
                        "targetLabel": vg.get("targetLabel") or "",
                        "reason": vg.get("reason") or "Tier 2 Loop Breaker：按需视觉 Grounding 定位交互点",
                    }
                    if self._guard_click(vg_dec, cands, tags):
                        self.mark_clicked(pk, vx, vy)
                        self.last_click_meta = (pk, vx, vy, vg_dec["label"])
                        self.last_transition = (pk, "VLM_GROUND|%.2f,%.2f" % (vx, vy), "LOOP_BREAKER_T2", 2)
                        return vg_dec
                    self.blacklisted_zones.add(self._grid_key(pk, vx, vy))
        return None
