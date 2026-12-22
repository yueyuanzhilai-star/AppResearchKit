"""两层 Chapters 章节引擎 + 22 种转化/增长/留存模式识别 + 漏斗量化画像（100% 本地离线确定性规则）。

功能分层：
1. 宏观连续时间段章节（Chapters）：把单次流程自动聚合成具备起止时间与业务含义的阶段章节（16 类）；
2. 微观转化与增长留存模式（Patterns）：识别试用时间轴、试用开关、退出折扣挽留、裂变分享、打卡/取消挽留等 22 种模式；
3. 漏斗量化画像（Funnel）：计算引导步数、问卷题数、首墙出现位置与时间、Hard/Soft 付费墙形态及增长/留存钩子；
4. 人工编辑支持：支持对章节改名、改类型、拆分新章、合并上一章及恢复自动重算。
"""
import copy
import re

from . import monetization

# 16 类宏观章节（按典型冷启动 -> 转化 -> 核心体验 -> 增长留存 -> 设置顺序排列）
CHAPTER_TYPES = [
    {"id": "splash", "name": "启动页", "color": "neutral", "phase": "cold"},
    {"id": "value_prop", "name": "价值引导", "color": "indigo", "phase": "cold"},
    {"id": "quiz", "name": "问卷诊断", "color": "violet", "phase": "cold"},
    {"id": "personalizing", "name": "定制生成", "color": "cyan", "phase": "cold"},
    {"id": "warmup", "name": "转化预热", "color": "amber", "phase": "cold"},
    {"id": "permission", "name": "系统权限", "color": "sky", "phase": "cold"},
    {"id": "signup", "name": "注册登录", "color": "slate", "phase": "cold"},
    {"id": "paywall", "name": "付费墙", "color": "rose", "phase": "monetize"},
    {"id": "exit_offer", "name": "退出挽留", "color": "orange", "phase": "monetize"},
    {"id": "post_purchase", "name": "订阅后欢迎", "color": "emerald", "phase": "post"},
    {"id": "home", "name": "首页主界面", "color": "teal", "phase": "core"},
    {"id": "feature", "name": "核心功能", "color": "blue", "phase": "core"},
    {"id": "growth_loop", "name": "裂变分享", "color": "fuchsia", "phase": "growth"},
    {"id": "retention", "name": "留存促活", "color": "lime", "phase": "retention"},
    {"id": "cancel_flow", "name": "取消挽留", "color": "red", "phase": "retention"},
    {"id": "settings", "name": "设置与账户", "color": "zinc", "phase": "other"},
]
CHAPTER_TYPE_MAP = {c["id"]: c for c in CHAPTER_TYPES}

# 22 种高转化心理、变现、裂变增长与留存模式
PATTERNS = [
    {"id": "hard_paywall", "name": "硬付费墙", "group": "monetize", "desc": "引导后未提供明显跳过入口，直接拦截要求试用或付费"},
    {"id": "soft_paywall", "name": "软付费墙", "group": "monetize", "desc": "提供关闭/免费继续入口，或进入首页后在功能点触发"},
    {"id": "trial_timeline", "name": "试用时间轴", "group": "monetize", "desc": "展示「今天 0 元 → 到期提醒 → 正式扣费」降低试用意愿阻力"},
    {"id": "free_trial_toggle", "name": "免费试用开关", "group": "monetize", "desc": "通过独立 Switch 开关引导用户确认开启免费试用"},
    {"id": "exit_discount", "name": "退出挽留折扣", "group": "monetize", "desc": "关闭或跳过首墙后立刻弹出限时降价或专属折扣"},
    {"id": "multi_tier_anchor", "name": "多档价格锚点", "group": "monetize", "desc": "并排展示多档付费周期，通过高周付或立省标签衬托年付"},
    {"id": "weekly_trap", "name": "高频周付定锚", "group": "monetize", "desc": "使用周付高客单价档位作为价格锚点"},
    {"id": "lifetime_anchor", "name": "终身买断锚点", "group": "monetize", "desc": "提供一次性买断选项作为价格锚点或高客单收割"},
    {"id": "quiz_funnel", "name": "多步问卷漏斗", "group": "onboarding", "desc": "连续 2 步以上目标/习惯问答以提升用户沉没成本与个性化预期"},
    {"id": "fake_loading", "name": "定制生成加载", "group": "onboarding", "desc": "用进度百分比或「正在为您定制方案」强化专属归因感"},
    {"id": "rating_warmup", "name": "求好评预热", "group": "onboarding", "desc": "用高分背书或软引导页抬高 App Store 五星好评转化率"},
    {"id": "notif_warmup", "name": "通知权限预热", "group": "onboarding", "desc": "在系统通知弹窗前先用自有页面说明通知价值，减少拒绝率"},
    {"id": "commit_ritual", "name": "承诺仪式", "group": "onboarding", "desc": "通过长按按钮、手写签名或目标宣誓增强行为承诺"},
    {"id": "before_after", "name": "前后对比/背书", "group": "onboarding", "desc": "用前后成效对比或百万用户评价建立信任"},
    {"id": "referral_reward", "name": "邀请裂变奖励", "group": "growth", "desc": "邀请好友双方得免费时长/积分/阶梯礼"},
    {"id": "share_card", "name": "成果分享传播", "group": "growth", "desc": "生成报告卡/战绩海报并引导分享至社媒"},
    {"id": "widget_hook", "name": "桌面/锁屏组件占屏", "group": "growth", "desc": "引导将 Widget 添加到主屏或锁屏提升高频入口"},
    {"id": "streak_habit", "name": "连续打卡/连胜护盾", "group": "retention", "desc": "连续打卡天数、连胜冻结保护或每日目标机制"},
    {"id": "cancel_save_offer", "name": "取消订阅挽留优惠", "group": "retention", "desc": "在取消订阅流程中通过折扣或暂停订阅挽留用户"},
    {"id": "winback_offer", "name": "流失回流特惠", "group": "retention", "desc": "面向过期或回归老用户的限时重订折扣"},
    {"id": "daily_reminder", "name": "每日习惯提醒", "group": "retention", "desc": "让用户自定义每日提醒时间点以建立使用习惯"},
    {"id": "post_sub_welcome", "name": "订阅后欢迎引导", "group": "post", "desc": "开通试用或解锁 Pro 后的专属欢迎页与权益引导"},
]
PATTERN_MAP = {p["id"]: p for p in PATTERNS}

_COLD_TYPES = {"splash", "value_prop", "quiz", "personalizing", "warmup", "permission", "signup"}

_PRICE_RE = re.compile(
    r"((?:[$＄¥￥€£]|us\$|rmb|usd|hk\$|nt\$)\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:元|円|rmb|usd))",
    re.I,
)
POST_SUB_WELCOME_WORDS = (
    "welcome to pro", "welcome to plus", "welcome to premium", "thank you for subscribing",
    "you're all set", "you are all set", "membership active", "pro unlocked",
    "premium unlocked", "subscription active",
    "解锁成功", "解鎖成功", "欢迎成为", "歡迎成為", "欢迎加入", "歡迎加入",
    "已解锁全部", "已解鎖全部", "已开通会员", "已開通會員", "已开通", "已開通",
    "尽情体验", "盡情體驗", "尊享会员", "尊享权益", "尊享會員", "尊享權益",
)
_PCT_RE = re.compile(r"\b\d{1,3}\s*%")
_DISMISS_LABELS = {
    "×", "✕", "✖", "x", "close", "skip", "dismiss", "cancel", "later", "not now",
    "no thanks", "maybe later", "关闭", "關閉", "跳过", "跳過", "暂不", "暫不", "取消", "以后再说", "稍后",
}

_TAG_TO_CHAPTER = {
    "splash": "splash",
    "onboarding": "value_prop",
    "quiz": "quiz",
    "permission": "permission",
    "signup": "signup",
    "paywall": "paywall",
    "offer": "exit_offer",
    "home": "home",
    "feature": "feature",
    "settings": "settings",
    "growth": "growth_loop",
    "retention": "retention",
    "other": "value_prop",
}


_QUIZ_QUESTION_WORDS = (
    # 英文
    "what brings", "what is your", "what's your", "main goal", "your goal", "choose your",
    "select your", "how often", "how old", "your age", "tell us", "which option",
    "which one", "how would you", "what language", "which model", "which car",
    # 简/繁中文
    "请选择", "請選擇", "你的目标", "您的目标", "您的目標", "选择你的", "選擇你的",
    "了解你", "想要什么", "想要什麼", "偏好", "最常", "哪项", "哪項",
    # 日文
    "どんな", "どの", "選んで", "選択", "目的は", "サポートが必要", "翻訳したい",
    "どのくらい", "教えてください", "興味", "職業", "年齢", "性別",
    # 韩文
    "어떤", "선택", "무엇을", "목표", "얼마나", "알려주세요", "관심",
    # 西文
    "¿qué", "elige", "selecciona", "cuál", "objetivo", "frecuencia",
)


def is_quiz_text(raw_text):
    """判定一段 OCR 文案是否符合多语问卷诊断页特征（排除显式付费/价格页）。"""
    t = (raw_text or "").strip().lower()
    if not t:
        return False
    if _PRICE_RE.search(t):
        return False
    if _contains_any(t, (
        "subscribe", "free trial", "restore purchase", "auto-renew",
        "订阅", "訂閱", "免费试用", "免費試用", "恢復購買", "恢复购买",
        "無料トライアル", "購入を復元",
    )):
        return False
    has_q = ("?" in t or "？" in t or "¿" in t)
    has_kw = _contains_any(t, _QUIZ_QUESTION_WORDS)
    if has_q and has_kw:
        return True
    # 无问号时要求至少命中两个强选择/问卷词，防止普通欢迎页误判
    kw_hits = sum(1 for k in _QUIZ_QUESTION_WORDS if k in t)
    return kw_hits >= 2


def _contains_any(text_lower, keywords):
    return any(k in text_lower for k in keywords)


def _detect_frame_patterns(raw_text, chapter_type_hint=""):
    """基于单帧 OCR 文案检测微观转化套路标签。"""
    t = (raw_text or "").lower()
    if not t:
        return []
    found = []

    def add(pid):
        if pid not in found:
            found.append(pid)

    prices = _PRICE_RE.findall(t)
    has_price = len(prices) > 0

    # 试用期可视化时间轴
    if _contains_any(t, (
        "how your free trial works", "how trial works", "trial timeline",
        "no payment due now", "won't be charged", "cancel anytime before",
        "今天 0", "今日 0", "免费开始", "免費開始", "试用时间", "試用時間",
        "扣费前", "扣費前", "到期前提醒", "取消提醒", "自动续费前",
    )) or (
        _contains_any(t, ("today", "今天", "今日"))
        and _contains_any(t, ("day 2", "day 3", "day 5", "day 7", "in 2 days", "in 3 days", "reminder", "提醒", "billing", "扣费", "扣費", "charged"))
    ):
        add("trial_timeline")

    # 免费试用切换开关
    if _contains_any(t, (
        "free trial enabled", "enable free trial", "not sure yet", "want a free trial",
        "turn on free trial", "free trial available",
        "开启免费试用", "開啟免費試用", "试用开关", "試用開關", "不确定", "不確定？",
    )):
        add("free_trial_toggle")

    # 退出挽留 / 限时折扣
    if _contains_any(t, (
        "special offer", "one-time offer", "one time offer", "limited offer", "limited-time offer",
        "exclusive offer", "last chance", "gift for you", "claim your discount", "wait!",
        "限时优惠", "限時優惠", "限时特惠", "限時特惠", "专属优惠", "專屬優惠",
        "仅此一次", "僅此一次", "挽留", "立减", "立減", "最后机会", "最後機會",
    )) or (("% off" in t or "%off" in t or "折" in t) and (has_price or _contains_any(t, ("trial", "pro", "vip", "试用", "試用", "订阅", "訂閱")))):
        add("exit_discount")

    # 周付价格定锚
    if has_price and _contains_any(t, (
        "/week", "/wk", "per week", "weekly", "/周", "/週", "周付", "週付", "包周", "包週", "每周", "每週",
    )):
        add("weekly_trap")

    # 多档位价格锚点
    cycle_hits = sum(1 for k in (
        "weekly", "monthly", "yearly", "annual", "lifetime",
        "/周", "/週", "/月", "/年", "包周", "包月", "包年", "买断", "買斷", "终身", "終身",
    ) if k in t)
    if len(prices) >= 2 or cycle_hits >= 2 or (has_price and _contains_any(t, (
        "most popular", "best value", "save ", "立省", "最划算", "最受欢迎", "最受歡迎", "推荐方案", "推薦方案",
    ))):
        add("multi_tier_anchor")

    # 终身买断锚点
    if _contains_any(t, (
        "lifetime", "one-time payment", "one time payment", "pay once", "forever access",
        "终身", "終身", "永久买断", "永久買斷", "一次性付费", "一次性付費",
    )) and (has_price or _contains_any(t, ("pro", "vip", "premium", "unlock", "会员", "會員", "解锁", "解鎖"))):
        add("lifetime_anchor")

    # 定制生成加载页
    is_paywall_like = chapter_type_hint in ("paywall", "exit_offer")
    if not is_paywall_like and (
        _contains_any(t, (
            "customizing your", "personalizing your", "creating your plan", "building your plan",
            "preparing your", "analyzing your", "calculating", "setting up your",
            "正在为您定制", "正在為您定制", "正在生成", "生成专属", "生成專屬",
            "为您匹配", "為您匹配", "方案准备中", "方案準備中",
        ))
        or (_PCT_RE.search(t) and _contains_any(t, (
            "plan", "profile", "analyz", "custom", "loading", "generat", "prepar",
            "方案", "分析", "定制", "完成", "加载", "生成",
        )))
    ):
        add("fake_loading")

    # 求好评预热页
    if _contains_any(t, (
        "rate us", "give us a review", "leave a review", "5 stars", "5-star", "five stars",
        "help us grow", "loving the app", "tap to rate", "your rating helps",
        "给我们评分", "給我們評分", "五星好评", "五星好評", "点亮五星", "求好评", "求好評",
        "好评支持", "好評支持", "喜欢我们", "喜歡我們",
    )):
        add("rating_warmup")

    # 通知权限软预热页（排除系统弹窗自身）
    is_sys_perm = _contains_any(t, (
        "would like to send you notifications", "would like to access",
        "ask app not to track", "don't allow", "allow tracking",
        "想给您发送通知", "想給您傳送通知", "想访问您的", "想取用您的", "允许", "允許", "不允许", "不允許",
    ))
    if not is_sys_perm and _contains_any(t, (
        "turn on notifications", "enable notifications", "stay on track", "daily reminder",
        "never miss", "remind you", "push notification",
        "开启通知", "開啟通知", "开启提醒", "開啟提醒", "每日提醒", "推送通知", "不错过", "不錯過",
    )):
        add("notif_warmup")

    # 长按 / 签名承诺仪式
    if _contains_any(t, (
        "press and hold", "tap and hold", "hold to commit", "i commit", "make a pledge",
        "make a promise", "your signature", "sign here", "commit to",
        "长按", "長按", "我承诺", "我承諾", "手写签名", "手寫簽名", "立下承诺", "立下承諾",
    )):
        add("commit_ritual")

    # 前后对比 / 社会证明
    if _contains_any(t, (
        "before & after", "before and after", "trusted by", "million users", "happy users",
        "verified reviews", "app of the day", "join over", "success stories",
        "前后对比", "前後對比", "效果对比", "效果對比", "用户好评", "用戶好評",
        "万人选择", "萬人選擇", "全球用户", "全球用戶",
    )):
        add("before_after")

    # 邀请裂变奖励
    if _contains_any(t, (
        "invite friends", "invite a friend", "refer a friend", "referral", "give a week",
        "get 1 week free", "get a free month", "share your link", "earn rewards",
        "邀请好友", "邀請好友", "推荐好友", "推薦好友", "分享给好友", "分享給好友",
        "双方各得", "雙方各得", "免费领会员", "免費領會員",
    )):
        add("referral_reward")

    # 成果分享传播
    if _contains_any(t, (
        "share your result", "share your score", "share to instagram", "share to tiktok",
        "share story", "share card", "post to",
        "分享海报", "分享海報", "生成海报", "生成海報", "晒一晒", "炫耀一下",
        "分享战绩", "分享戰績", "分享报告", "分享報告",
    )):
        add("share_card")

    # 桌面/锁屏小组件占屏
    if _contains_any(t, (
        "add widget", "home screen widget", "lock screen widget", "add to home screen", "install widget",
        "添加小组件", "添加小組件", "桌面组件", "桌面組件", "锁屏组件", "鎖屏組件", "主屏幕小组件",
    )):
        add("widget_hook")

    # 连续打卡 / 连胜护盾
    if _contains_any(t, (
        "day streak", "streak freeze", "streak saver", "keep your streak", "current streak", "daily streak",
        "连续打卡", "連續打卡", "连胜", "連勝", "打卡天数", "打卡天數", "连击保护", "連擊保護",
    )):
        add("streak_habit")

    # 取消订阅挽留优惠
    if _contains_any(t, (
        "before you go", "pause subscription", "pause your plan", "stay and save",
        "keep your pro", "keep your premium", "don't lose your",
        "cancel subscription", "cancel my subscription", "reason for cancelling",
        "what were you hoping to find", "pricing is too expensive",
        "取消订阅", "取消訂閱", "暂停订阅", "暫停訂閱", "挽留优惠", "挽留優惠",
        "保留会员", "保留會員", "确定取消", "確定取消",
    )):
        add("cancel_save_offer")

    # 流失回流特惠
    if _contains_any(t, (
        "welcome back", "we miss you", "come back", "reactivate", "renew now", "resubscribe",
        "欢迎回来", "歡迎回來", "好久不见", "好久不見", "回归特惠", "回歸特惠",
        "重新订阅", "重新訂閱", "续费特惠", "續費特惠",
    )):
        add("winback_offer")

    # 每日习惯提醒设定（排除系统权限框）
    if not is_sys_perm and _contains_any(t, (
        "set a reminder", "set reminder", "remind me at", "best time to", "daily check-in",
        "reminder time", "when should we remind",
        "设置提醒时间", "設定提醒時間", "每天几点", "每天幾點", "习惯提醒", "習慣提醒", "定时提醒", "定時提醒",
    )):
        add("daily_reminder")

    # 订阅后欢迎页（与 post_paywall 共用单一词表）
    if _contains_any(t, POST_SUB_WELCOME_WORDS):
        add("post_sub_welcome")

    return found


def _infer_frame_initial(frame, idx, sub_state):
    """第一轮：结合显式 checkpoint、已有 tags 与 OCR 文案提取每帧初始章节类型及单帧模式。"""
    raw = (frame.get("ocrText") or "").strip()
    t = raw.lower()
    tags = list(frame.get("tags") or [])
    manual_tags = bool(frame.get("manualTags"))

    cp = frame.get("checkpoint") if isinstance(frame.get("checkpoint"), dict) else None
    cp_ch = (cp.get("chapterType") or "").strip() if cp else ""
    has_cp_ch = cp_ch in CHAPTER_TYPE_MAP

    # 优先尊重采集时一键打点的节点章节类型，其次尊重用户手动调整过的框架级核心标签
    ch = cp_ch if has_cp_ch else None
    if ch is None and manual_tags and tags:
        for tg in ("paywall", "offer", "permission", "signup", "quiz", "growth", "retention", "settings", "home", "splash", "feature", "onboarding"):
            if tg in tags:
                ch = _TAG_TO_CHAPTER.get(tg, "value_prop")
                break

    if ch is None:
        if "paywall" in tags:
            ch = "paywall"
        elif "offer" in tags:
            ch = "exit_offer"
        elif "permission" in tags:
            ch = "permission"
        elif "signup" in tags:
            ch = "signup"
        elif "quiz" in tags:
            ch = "quiz"
        elif "growth" in tags:
            ch = "growth_loop"
        elif "retention" in tags:
            ch = "retention"
        elif "settings" in tags:
            ch = "settings"
        elif "home" in tags:
            ch = "home"
        elif "splash" in tags:
            ch = "splash"
        elif "onboarding" in tags:
            ch = "value_prop"
        elif "feature" in tags:
            ch = "feature"
        else:
            ch = "splash" if (idx == 1 and len(raw) <= 28) else ("value_prop" if raw else "feature")

    pats = _detect_frame_patterns(raw, chapter_type_hint=ch)

    # 尊重显式 checkpoint 与用户手动标记的核心类型；对宽泛 onboarding(value_prop) 或未手标帧继续细化
    if not has_cp_ch and (not manual_tags or ch == "value_prop"):
        if "post_sub_welcome" in pats and sub_state in ("trial", "paid"):
            ch = "post_purchase"
        elif "cancel_save_offer" in pats or ("winback_offer" in pats and ch != "paywall"):
            ch = "cancel_flow"
        elif ch not in ("paywall", "exit_offer", "permission", "signup", "home", "settings") and any(
            p in pats for p in ("trial_timeline", "free_trial_toggle", "weekly_trap", "multi_tier_anchor", "lifetime_anchor")
        ):
            ch = "exit_offer" if "exit_discount" in pats else "paywall"
        elif ch not in ("paywall", "exit_offer", "permission", "signup", "home", "settings") and "exit_discount" in pats:
            ch = "exit_offer"
        elif "referral_reward" in pats or "share_card" in pats:
            ch = "growth_loop"
        elif ch not in ("paywall", "exit_offer", "permission", "signup", "home"):
            if "streak_habit" in pats or "widget_hook" in pats or "daily_reminder" in pats:
                ch = "retention"
            elif ch != "settings":
                if "fake_loading" in pats:
                    ch = "personalizing"
                elif "rating_warmup" in pats or "commit_ritual" in pats or "notif_warmup" in pats:
                    ch = "warmup"
                elif "before_after" in pats:
                    ch = "value_prop"
                elif is_quiz_text(raw):
                    ch = "quiz"

    # 若单帧同时含强付费词 + 折扣词，保持 paywall/exit_offer 供第二轮时序判断
    if not has_cp_ch and ch == "exit_offer" and not manual_tags and "paywall" in tags and "exit_discount" not in pats:
        ch = "paywall"

    return ch, pats


def _has_home_workspace_cues(raw_text):
    t = (raw_text or "").lower()
    hits = sum(1 for k in (
        "首页", "首頁", "主页", "主頁", "发现", "發現", "history", "历史", "歷史",
        "settings", "设置", "設定", "library", "explore", "today", "chat", "我的", "profile",
        "语音翻译", "語音翻譯", "拍照翻译", "拍照翻譯", "输入文字", "輸入文字",
    ) if k in t)
    return hits >= 2


def _has_soft_skip_cue(frame):
    t = (frame.get("ocrText") or "").lower()
    na_lbl = ((frame.get("nextAction") or {}).get("label") or "").strip().lower()
    if na_lbl in _DISMISS_LABELS:
        return True
    return _contains_any(t, (
        "skip", "maybe later", "not now", "continue for free", "continue with ads",
        "limited version", "use free version", "no, thanks", "no thanks",
        "跳过", "跳過", "暂不", "暫不", "先免费体验", "先免費體驗", "继续免费", "繼續免費", "免费版", "免費版",
    ))


def _ocr_snippet(raw_text, max_len=38):
    """提取章内代表性一行短标题，便于章卡展示摘要。"""
    for ln in (raw_text or "").splitlines():
        s = re.sub(r"\s+", " ", ln).strip()
        if len(s) >= 2:
            return s[:max_len] + ("…" if len(s) > max_len else "")
    return ""


def _build_default_chapter_title(ch_type, first_pw_idx, first_home_idx, start_pos):
    meta = CHAPTER_TYPE_MAP.get(ch_type)
    base = meta["name"] if meta else ch_type
    if ch_type == "paywall":
        if first_home_idx is None or start_pos < first_home_idx:
            return "引导首墙" if start_pos == first_pw_idx else "引导复触达付费墙"
        return "功能锁点付费墙"
    if ch_type == "exit_offer":
        return "退出挽留优惠"
    return base


def _compute_funnel(vis, chapters, frame_types, frame_pats, sub_state):
    """根据整理后的可见帧与章节计算漏斗量化画像、传播全局套路到对应帧/章并汇总套路列表。"""
    quiz_steps = sum(1 for ct in frame_types if ct == "quiz")
    first_home_pos = next((i for i, ct in enumerate(frame_types) if ct == "home"), None)
    first_pw_pos = next((i for i, ct in enumerate(frame_types) if ct in ("paywall", "exit_offer")), None)

    paywall_chapters = [c for c in chapters if c["type"] == "paywall"]
    paywall_count = len(paywall_chapters)
    has_exit_offer = any(c["type"] == "exit_offer" for c in chapters)

    # 统计真正意义上的引导步数（首墙或首页之前的冷启动页面）
    if first_pw_pos is not None and first_home_pos is not None:
        cutoff = min(first_pw_pos, first_home_pos)
    elif first_pw_pos is not None:
        cutoff = first_pw_pos
    elif first_home_pos is not None:
        cutoff = first_home_pos
    else:
        cutoff = len(vis)

    onboarding_steps = sum(1 for ct in frame_types[:cutoff] if ct in _COLD_TYPES)

    # 判断 Hard / Soft / Freemium 付费墙模式
    paywall_model = "unknown"
    paywall_model_label = "未见付费墙"
    if first_pw_pos is not None:
        pw_frame = vis[first_pw_pos]
        reached_home_after_pw = any(ct in ("home", "feature") for ct in frame_types[first_pw_pos + 1:])
        skip_cue = _has_soft_skip_cue(pw_frame) or (has_exit_offer and any(
            _has_soft_skip_cue(vis[j]) for j, ct in enumerate(frame_types) if ct == "exit_offer"
        ))
        if first_home_pos is not None and first_pw_pos > first_home_pos:
            paywall_model = "soft"
            paywall_model_label = "功能后置墙"
        elif reached_home_after_pw or skip_cue:
            paywall_model = "soft"
            paywall_model_label = "软付费墙"
        else:
            paywall_model = "hard"
            paywall_model_label = "硬付费墙"
    elif first_home_pos is not None:
        paywall_model = "freemium"
        paywall_model_label = "免费/延后付费"

    # 把会话级宏观模式回填到对应帧（确保截图库筛选与点击漏斗胶囊跳转均能命中）
    for i, ct in enumerate(frame_types):
        p_list = frame_pats[i]
        if ct == "quiz" and quiz_steps >= 2 and "quiz_funnel" not in p_list:
            p_list.append("quiz_funnel")
        if ct == "exit_offer" and "exit_discount" not in p_list:
            p_list.append("exit_discount")
        if ct == "paywall" or (i == first_pw_pos and first_pw_pos is not None):
            pw_pat = "hard_paywall" if paywall_model == "hard" else ("soft_paywall" if paywall_model == "soft" else "")
            if pw_pat and pw_pat not in p_list:
                p_list.append(pw_pat)

    # 同步刷新各章节与全局模式列表（按 PATTERNS 顺序排列）
    order_idx = {p["id"]: i for i, p in enumerate(PATTERNS)}
    pos_by_idx = {f["idx"]: pos for pos, f in enumerate(vis)}
    for ch in chapters:
        c_pats = []
        for fid in (ch.get("frameIdxs") or []):
            pos = pos_by_idx.get(fid)
            if pos is None:
                continue
            for pid in frame_pats[pos]:
                if pid not in c_pats:
                    c_pats.append(pid)
        c_pats.sort(key=lambda pid: order_idx.get(pid, 999))
        ch["patterns"] = c_pats

    all_pats = []
    for p_list in frame_pats:
        for pid in p_list:
            if pid not in all_pats:
                all_pats.append(pid)
    all_pats.sort(key=lambda pid: order_idx.get(pid, 999))

    growth_pats = [pid for pid in all_pats if (PATTERN_MAP.get(pid) or {}).get("group") == "growth"]
    retention_pats = [pid for pid in all_pats if (PATTERN_MAP.get(pid) or {}).get("group") == "retention"]
    has_growth_loop = any(c["type"] == "growth_loop" for c in chapters) or bool(growth_pats)
    has_retention_hook = any(c["type"] in ("retention", "cancel_flow") for c in chapters) or bool(retention_pats)

    return {
        "totalFrames": len(vis),
        "chapterCount": len(chapters),
        "onboardingSteps": onboarding_steps,
        "quizSteps": quiz_steps,
        "paywallCount": paywall_count,
        "hasExitOffer": has_exit_offer,
        "firstPaywallStep": (first_pw_pos + 1) if first_pw_pos is not None else None,
        "firstPaywallTime": round(float(vis[first_pw_pos].get("t") or 0.0), 1) if first_pw_pos is not None else None,
        "paywallModel": paywall_model,
        "paywallModelLabel": paywall_model_label,
        "patterns": all_pats,
        "growthPatterns": growth_pats,
        "retentionPatterns": retention_pats,
        "hasGrowthLoop": has_growth_loop,
        "hasRetentionHook": has_retention_hook,
    }


def _empty_funnel():
    return {
        "totalFrames": 0, "chapterCount": 0, "onboardingSteps": 0, "quizSteps": 0,
        "paywallCount": 0, "hasExitOffer": False, "firstPaywallStep": None,
        "firstPaywallTime": None, "paywallModel": "unknown", "paywallModelLabel": "未采集",
        "patterns": [], "growthPatterns": [], "retentionPatterns": [],
        "hasGrowthLoop": False, "hasRetentionHook": False,
        "placements": [], "paywallAnatomyCount": 0,
    }


def _recompute_chapters_stats(vis, chapters, frame_types, frame_pats, sess_duration=None):
    """根据当前 chapters 列表重算起止时间、步数、摘要与帧级 chapterType 映射。"""
    by_idx = {f["idx"]: pos for pos, f in enumerate(vis)}
    # 为防止越界，先确保按 vis 顺序重整每个章节关联到的可见帧
    idx_to_ch = {}
    out_chapters = []
    n = 0
    for ch in chapters:
        valid_idxs = [fid for fid in (ch.get("frameIdxs") or []) if fid in by_idx]
        if not valid_idxs:
            continue
        valid_idxs.sort(key=lambda fid: by_idx[fid])
        n += 1
        ctype = ch.get("type") if ch.get("type") in CHAPTER_TYPE_MAP else "feature"
        t_start = float(vis[by_idx[valid_idxs[0]]].get("t") or 0.0)
        last_f = vis[by_idx[valid_idxs[-1]]]
        t_end = last_f.get("tEnd")
        if t_end is None:
            last_pos = by_idx[valid_idxs[-1]]
            if last_pos + 1 < len(vis):
                t_end = float(vis[last_pos + 1].get("t") or t_start)
            else:
                t_end = max(t_start + 1.2, float(sess_duration or 0.0))
        t_end = round(max(t_start + 0.3, float(t_end)), 1)
        t_start = round(t_start, 1)

        ch_pats = []
        summary = ""
        for fid in valid_idxs:
            p = by_idx[fid]
            frame_types[p] = ctype
            for pat in frame_pats[p]:
                if pat not in ch_pats:
                    ch_pats.append(pat)
            if not summary:
                summary = _ocr_snippet(vis[p].get("ocrText") or "")

        cid = "ch_%02d" % n
        meta = CHAPTER_TYPE_MAP.get(ctype) or {}
        title = (ch.get("title") or "").strip() or ch.get("autoTitle") or meta.get("name") or ctype
        new_ch = {
            "id": cid,
            "type": ctype,
            "title": title,
            "autoTitle": ch.get("autoTitle") or meta.get("name") or title,
            "frameIdxs": valid_idxs,
            "count": len(valid_idxs),
            "tStart": t_start,
            "tEnd": t_end,
            "duration": round(max(0.0, t_end - t_start), 1),
            "patterns": ch_pats,
            "summary": summary,
            "manual": bool(ch.get("manual")),
        }
        out_chapters.append(new_ch)
        for fid in valid_idxs:
            idx_to_ch[fid] = new_ch
    return out_chapters, idx_to_ch


def analyze_session(sess, force_auto=False):
    """对单条 session 运行两层章节分析与漏斗画像计算，原位更新并同步返回 sess。"""
    if not sess:
        return sess
    frames = sess.get("frames") or []
    vis = [f for f in frames if not f.get("hidden")]
    sub_state = (sess.get("subState") or "").strip().lower()

    if not vis:
        sess["chapters"] = []
        sess["funnel"] = _empty_funnel()
        return sess

    # Pass 1：单帧信号提取
    frame_types = []
    frame_pats = []
    for pos, f in enumerate(vis, 1):
        ch, pats = _infer_frame_initial(f, pos, sub_state)
        frame_types.append(ch)
        frame_pats.append(pats)

    # Pass 2：时序上下文精炼（跨帧状态机修正）
    first_home_pos = next((i for i, ct in enumerate(frame_types) if ct == "home"), None)

    for i in range(len(vis)):
        ct = frame_types[i]
        pats = frame_pats[i]
        manual_tags = bool(vis[i].get("manualTags"))
        cp_obj = vis[i].get("checkpoint") if isinstance(vis[i].get("checkpoint"), dict) else None
        has_cp_ch = bool(cp_obj and (cp_obj.get("chapterType") or "").strip() in CHAPTER_TYPE_MAP)
        if has_cp_ch:
            continue

        # (a) 付费墙后紧接的退出挽留判断
        if ct == "paywall" and i > 0:
            prev_near_pw = any(frame_types[j] in ("paywall", "exit_offer") for j in range(max(0, i - 2), i))
            prev_na = ((vis[i - 1].get("nextAction") or {}).get("label") or "").strip().lower()
            if prev_near_pw and ("exit_discount" in pats or prev_na in _DISMISS_LABELS or "offer" in (vis[i].get("tags") or [])):
                frame_types[i] = "exit_offer"
                if "exit_discount" not in pats:
                    pats.append("exit_discount")
                continue

        # (b) 通知/相机权限弹窗前的自有预热说明页
        if not manual_tags and ct not in ("permission", "paywall", "exit_offer", "home", "settings"):
            raw_l = (vis[i].get("ocrText") or "").lower()
            next_is_perm = (i + 1 < len(vis)) and (frame_types[i + 1] == "permission")
            if next_is_perm and _contains_any(raw_l, ("notification", "remind", "camera", "microphone", "通知", "提醒", "相机", "相機", "麦克风", "麥克風")):
                frame_types[i] = "warmup"
                if _contains_any(raw_l, ("notification", "remind", "通知", "提醒")) and "notif_warmup" not in pats:
                    pats.append("notif_warmup")
                continue

        # (c) 未进首页前且非 Pro 状态时，避免误将价值引导页面判成核心功能
        if not manual_tags and ct == "feature" and sub_state not in ("trial", "paid"):
            if first_home_pos is None or i < first_home_pos:
                if not _has_home_workspace_cues(vis[i].get("ocrText") or ""):
                    if "fake_loading" in pats:
                        frame_types[i] = "personalizing"
                    elif any(k in pats for k in ("rating_warmup", "commit_ritual", "notif_warmup")):
                        frame_types[i] = "warmup"
                    else:
                        frame_types[i] = "value_prop"

        # (d) 刚付完费/试用状态紧接的订阅后欢迎引导
        if sub_state in ("trial", "paid") and i <= 1 and "post_sub_welcome" in pats and frame_types[i] not in ("paywall", "settings"):
            frame_types[i] = "post_purchase"
        elif i > 0 and frame_types[i - 1] in ("paywall", "exit_offer") and "post_sub_welcome" in pats:
            frame_types[i] = "post_purchase"

    # (e) 单帧夹心平滑：夹在两帧同型 quiz/value_prop 之间的短过渡帧自动归并，防止切碎章节
    if len(vis) >= 3:
        smoothed = list(frame_types)
        for i in range(1, len(vis) - 1):
            cp_obj = vis[i].get("checkpoint") if isinstance(vis[i].get("checkpoint"), dict) else None
            if vis[i].get("manualTags") or (cp_obj and (cp_obj.get("chapterType") or "").strip() in CHAPTER_TYPE_MAP):
                continue
            prev_t, cur_t, next_t = smoothed[i - 1], smoothed[i], smoothed[i + 1]
            if prev_t == next_t and prev_t in ("quiz", "value_prop") and cur_t in ("value_prop", "feature", "splash"):
                if len((vis[i].get("ocrText") or "").strip()) < 90:
                    smoothed[i] = prev_t
        frame_types = smoothed

    # Pass 3：构建或对齐连续时间段章节
    first_home_pos = next((i for i, ct in enumerate(frame_types) if ct == "home"), None)
    first_pw_pos = next((i for i, ct in enumerate(frame_types) if ct in ("paywall", "exit_offer")), None)

    manual_ok = False
    if sess.get("manualChapters") and not force_auto and sess.get("chapters"):
        # 尊重用户手调边界，只剔除已删帧并把新采未分配帧归入合适章节
        existing = []
        assigned = set()
        vis_idxs = {f["idx"] for f in vis}
        for ch in sess["chapters"]:
            kept = [fid for fid in (ch.get("frameIdxs") or []) if fid in vis_idxs]
            if kept:
                c_copy = dict(ch)
                c_copy["frameIdxs"] = kept
                existing.append(c_copy)
                assigned.update(kept)
        if existing:
            unassigned = [f for f in vis if f["idx"] not in assigned]
            if unassigned:
                # 简单顺延归入末章，保留手调体系不被意外打乱
                existing[-1]["frameIdxs"].extend([f["idx"] for f in unassigned])
            chapters, idx_to_ch = _recompute_chapters_stats(vis, existing, frame_types, frame_pats, sess.get("videoDuration"))
            manual_ok = True
    if not manual_ok:
        if force_auto:
            sess["manualChapters"] = False
        raw_groups = []
        for pos, f in enumerate(vis):
            ct = frame_types[pos]
            if raw_groups and raw_groups[-1]["type"] == ct:
                raw_groups[-1]["frameIdxs"].append(f["idx"])
            else:
                auto_title = _build_default_chapter_title(ct, first_pw_pos, first_home_pos, pos)
                raw_groups.append({
                    "type": ct,
                    "title": auto_title,
                    "autoTitle": auto_title,
                    "frameIdxs": [f["idx"]],
                    "manual": False,
                })
        chapters, idx_to_ch = _recompute_chapters_stats(vis, raw_groups, frame_types, frame_pats, sess.get("videoDuration"))

    sess["chapters"] = chapters
    sess["funnel"] = _compute_funnel(vis, chapters, frame_types, frame_pats, sub_state)

    # 把章节元信息及完整模式清单写回帧对象，方便列表、截图筛选与灯箱随取随用
    order_idx = {p["id"]: i for i, p in enumerate(PATTERNS)}
    for pos, f in enumerate(vis):
        ch = idx_to_ch.get(f["idx"])
        f["chapterType"] = ch["type"] if ch else frame_types[pos]
        f["chapterTitle"] = ch["title"] if ch else (CHAPTER_TYPE_MAP.get(frame_types[pos], {}).get("name") or "")
        f["chapterId"] = ch["id"] if ch else ""
        pats_sorted = sorted(dict.fromkeys(frame_pats[pos]), key=lambda pid: order_idx.get(pid, 999))
        f["patterns"] = pats_sorted

    # 推断 7 类变现 Placement 并提取 Paywall 版式骨架
    placements_seen = []
    anatomy_count = 0
    for pos, f in enumerate(vis):
        pl = monetization.infer_frame_placement(f, pos + 1, len(vis), vis[:pos], session_meta=sess)
        if pl:
            f["placement"] = pl
            if pl not in placements_seen:
                placements_seen.append(pl)
        elif not f.get("manualPlacement"):
            f["placement"] = ""
        ana = monetization.extract_paywall_anatomy(f)
        if ana:
            f["paywallAnatomy"] = ana
            anatomy_count += 1
        elif "paywallAnatomy" in f:
            f.pop("paywallAnatomy", None)

    sess["funnel"]["placements"] = placements_seen
    sess["funnel"]["paywallAnatomyCount"] = anatomy_count
    return sess


def update_chapter(sess, cid, patch):
    """手动修改某章节名称或类型，保持手调标记并重算指标。"""
    analyze_session(sess)
    target = next((c for c in (sess.get("chapters") or []) if c.get("id") == cid), None)
    if not target:
        return None
    if "title" in patch:
        new_t = (patch.get("title") or "").strip()
        if new_t:
            target["title"] = new_t
    if "type" in patch and patch["type"] in CHAPTER_TYPE_MAP:
        new_type = patch["type"]
        old_auto = target.get("autoTitle") or ""
        target["type"] = new_type
        new_default = CHAPTER_TYPE_MAP[new_type]["name"]
        target["autoTitle"] = new_default
        # 若标题仍等于旧的自动标题，随新类型一起切换，避免名实不符
        if "title" not in patch and target.get("title") in (old_auto, ""):
            target["title"] = new_default
    target["manual"] = True
    sess["manualChapters"] = True
    return analyze_session(sess)


def split_chapter(sess, frame_idx):
    """以指定 frame_idx 为起点，将该帧及其后连续成员拆分为独立新章。"""
    analyze_session(sess)
    chapters = list(sess.get("chapters") or [])
    new_list = []
    did_split = False
    for ch in chapters:
        fids = list(ch.get("frameIdxs") or [])
        if frame_idx in fids:
            pos = fids.index(frame_idx)
            if pos == 0:
                raise RuntimeError("该页面已是本章第一页，无法再作为拆分起点")
            first_part = dict(ch)
            first_part["frameIdxs"] = fids[:pos]
            first_part["manual"] = True
            second_type = ch["type"]
            second_part = {
                "type": second_type,
                "title": (CHAPTER_TYPE_MAP.get(second_type, {}).get("name") or ch.get("title") or "新章节") + " (2)",
                "autoTitle": ch.get("autoTitle") or ch.get("title"),
                "frameIdxs": fids[pos:],
                "manual": True,
            }
            new_list.extend([first_part, second_part])
            did_split = True
        else:
            new_list.append(ch)
    if not did_split:
        raise RuntimeError("未在当前可见章节中找到该页面")
    sess["chapters"] = new_list
    sess["manualChapters"] = True
    return analyze_session(sess)


def merge_chapter_with_prev(sess, cid):
    """将指定章节并入上一章节（第 1 章不可合并）。"""
    analyze_session(sess)
    chapters = [dict(c) for c in (sess.get("chapters") or [])]
    idx = next((i for i, c in enumerate(chapters) if c.get("id") == cid), None)
    if idx is None:
        raise RuntimeError("找不到指定章节")
    if idx == 0:
        raise RuntimeError("第 1 章之前没有可合并的章节")
    prev = chapters[idx - 1]
    prev["frameIdxs"] = list(prev.get("frameIdxs") or []) + list(chapters[idx].get("frameIdxs") or [])
    prev["manual"] = True
    chapters.pop(idx)
    sess["chapters"] = chapters
    sess["manualChapters"] = True
    return analyze_session(sess)


def reset_chapters(sess):
    """放弃手调边界，按当前 OCR 与标签重新自动切分 Chapters。"""
    return analyze_session(sess, force_auto=True)


def aggregate_app_funnel(sessions):
    """为一个 App 的全部会话聚合主漏斗指标、所有命中转化模式与章节类型列表。"""
    if not sessions:
        return {
            "funnel": _empty_funnel(),
            "patterns": [],
            "chapterTypes": [],
        }

    analyzed = []
    all_pats = []
    all_ctypes = []
    for raw_s in sessions:
        s = copy.deepcopy(raw_s)
        analyze_session(s)
        f = s.get("funnel") or {}
        if f.get("totalFrames", 0) > 0:
            analyzed.append(s)
        for pid in f.get("patterns") or []:
            if pid not in all_pats:
                all_pats.append(pid)
        for ch in s.get("chapters") or []:
            if ch["type"] not in all_ctypes:
                all_ctypes.append(ch["type"])

    if not analyzed:
        return {
            "funnel": _empty_funnel(),
            "patterns": [],
            "chapterTypes": [],
        }

    # 选择最具代表性的核心流程作为主漏斗画像：优先未订阅态、含付费墙、且步数最多的会话
    def _score(s):
        fn = s.get("funnel") or {}
        return (
            1 if (s.get("subState") or "").strip().lower() in ("", "free") else 0,
            1 if fn.get("paywallCount", 0) > 0 else 0,
            fn.get("totalFrames", 0),
        )

    primary = max(analyzed, key=_score)
    order_idx = {p["id"]: i for i, p in enumerate(PATTERNS)}
    all_pats.sort(key=lambda pid: order_idx.get(pid, 999))
    ct_order = {c["id"]: i for i, c in enumerate(CHAPTER_TYPES)}
    all_ctypes.sort(key=lambda cid: ct_order.get(cid, 999))

    growth_pats = [pid for pid in all_pats if (PATTERN_MAP.get(pid) or {}).get("group") == "growth"]
    retention_pats = [pid for pid in all_pats if (PATTERN_MAP.get(pid) or {}).get("group") == "retention"]
    primary_funnel = dict(primary.get("funnel") or {})
    all_placements = []
    for s in analyzed:
        for pl in ((s.get("funnel") or {}).get("placements") or []):
            if pl not in all_placements:
                all_placements.append(pl)
    primary_funnel["patterns"] = all_pats
    primary_funnel["growthPatterns"] = growth_pats
    primary_funnel["retentionPatterns"] = retention_pats
    primary_funnel["hasGrowthLoop"] = ("growth_loop" in all_ctypes) or bool(growth_pats)
    primary_funnel["hasRetentionHook"] = ("retention" in all_ctypes or "cancel_flow" in all_ctypes) or bool(retention_pats)
    primary_funnel["placements"] = all_placements
    return {
        "funnel": primary_funnel,
        "patterns": all_pats,
        "chapterTypes": all_ctypes,
    }


def diff_sessions(raw_a, raw_b):
    """纵向对比同款 App 下的两个流程（版本、地区或未订阅/试用态），返回指标 Delta 与套路差异。"""
    s_a = copy.deepcopy(raw_a or {})
    s_b = copy.deepcopy(raw_b or {})
    analyze_session(s_a)
    analyze_session(s_b)

    fn_a = s_a.get("funnel") or {}
    fn_b = s_b.get("funnel") or {}

    def _brief(s, fn):
        return {
            "id": s.get("id") or "",
            "name": s.get("name") or "",
            "createdAt": s.get("createdAt") or "",
            "subState": s.get("subState") or "",
            "source": s.get("source") or "",
            "deviceName": s.get("deviceName") or "",
            "webUrl": s.get("webUrl") or "",
            "funnel": fn,
            "chapters": [{
                "id": c.get("id"),
                "type": c.get("type"),
                "title": c.get("title"),
                "count": c.get("count"),
                "tStart": c.get("tStart"),
                "tEnd": c.get("tEnd"),
                "duration": c.get("duration"),
                "patterns": c.get("patterns") or [],
            } for c in (s.get("chapters") or [])],
        }

    def _delta(key):
        va = fn_a.get(key)
        vb = fn_b.get(key)
        if va is None or vb is None:
            return None
        return int(vb) - int(va)

    pats_a = list(fn_a.get("patterns") or [])
    pats_b = list(fn_b.get("patterns") or [])
    set_a, set_b = set(pats_a), set(pats_b)
    order_idx = {p["id"]: i for i, p in enumerate(PATTERNS)}

    ct_order = {c["id"]: i for i, c in enumerate(CHAPTER_TYPES)}
    ctypes_a = sorted({c.get("type") for c in (s_a.get("chapters") or []) if c.get("type")}, key=lambda x: ct_order.get(x, 999))
    ctypes_b = sorted({c.get("type") for c in (s_b.get("chapters") or []) if c.get("type")}, key=lambda x: ct_order.get(x, 999))
    ct_sa, ct_sb = set(ctypes_a), set(ctypes_b)

    return {
        "sessionA": _brief(s_a, fn_a),
        "sessionB": _brief(s_b, fn_b),
        "deltas": {
            "totalFrames": _delta("totalFrames"),
            "chapterCount": _delta("chapterCount"),
            "onboardingSteps": _delta("onboardingSteps"),
            "quizSteps": _delta("quizSteps"),
            "paywallCount": _delta("paywallCount"),
            "firstPaywallStep": _delta("firstPaywallStep"),
        },
        "patternsDiff": {
            "added": sorted([p for p in pats_b if p not in set_a], key=lambda x: order_idx.get(x, 999)),
            "removed": sorted([p for p in pats_a if p not in set_b], key=lambda x: order_idx.get(x, 999)),
            "common": sorted([p for p in pats_a if p in set_b], key=lambda x: order_idx.get(x, 999)),
        },
        "chapterTypesDiff": {
            "added": [c for c in ctypes_b if c not in ct_sa],
            "removed": [c for c in ctypes_a if c not in ct_sb],
            "common": [c for c in ctypes_a if c in ct_sb],
        },
    }
