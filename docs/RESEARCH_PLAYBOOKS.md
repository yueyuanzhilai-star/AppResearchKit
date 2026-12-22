# App 拆解库 — 六大核心拆解剧本与 MCP 研究指南

> 本手册将 ScreensDesign 首页对应的 **6 大高转化分析维度**（`Paywalls` · `Onboarding` · `Pricing` · `Growth loops` · `Retention` · `One app, deep`）及 **P7 两段式 `Free → Trial` 付费后体验拆解** 映射到本地工作台功能与本地 MCP `app-research-workbench` v2.2.0（29 个工具 = 23 只读 + 6 受控写回）的标准调用范式，方便你在任意 MCP 客户端（Claude Desktop / Cursor 等）中直接开箱发起深度竞品调研。

---

## 1. Paywalls（付费墙架构与变现触发）

- **关注指标**：首墙形态（Hard / Soft / 功能后置）、首墙出现步数与耗时（`firstPaywallStep` / `firstPaywallTime`）、试用时间轴（`trial_timeline`）、免费试用开关（`free_trial_toggle`）、退出挽留折扣（`exit_discount`）。
- **网页工作台用法**：
  1. 在「应用库 -> 更多筛选」中按 `付费墙形态 (Hard/Soft)` 或具体转化套路过滤，或切换到 `Web2App 漏斗` 场景筛选；
  2. 在「截图库 -> 付费墙 / 优惠/挽留」下聚合所有高转化付费墙原图并一键收藏至灵感板 `col_paywall`，也可点开任意截图在灯箱右侧点击 **「找相似」** 离线检索同款版式/配色参考。
- **MCP 标准调用流**：
  1. `list_apps(paywall_model="hard")` 或 `list_apps(pattern="trial_timeline", sort="rpd")` 定位高变现样本；
  2. `search_screens(tag="paywall")` / `search_screens(pattern="free_trial_toggle")` 拉取具体截屏路径与 OCR 卖点文案，再配合 `find_similar_screens` 查找视觉与结构相近的付费墙参照页；
  3. 用 `read_file` 查看返回的 PNG 原图，提炼主标题钩子、按钮文案与关闭入口设计。
- **典型提问词**：
  > 「调用本地拆解库 MCP，找出所有含 `trial_timeline` 或 `free_trial_toggle` 的付费墙截图，读取图片并对比它们的首屏主卖点、价格突出方式和关闭按钮设计。」

---

## 2. Onboarding（冷启动引导与问卷漏斗）

- **关注指标**：冷启动总步数（`onboardingSteps`）、多步问卷题数（`quizSteps` / `quiz_funnel`）、定制生成加载页（`fake_loading`）、通知/好评预热（`notif_warmup` / `rating_warmup`）、承诺仪式（`commit_ritual`）、前后对比背书（`before_after`）。
- **网页工作台用法**：
  1. 在「应用库 -> 更多筛选」选择引导步数区间（`≤5 步` / `6–10 步` / `>10 步`），或在「采集台 -> 🌐 Web2App 落地页」直接用 Chrome 390×844 移动视口采集投流 Quiz 漏斗；
  2. 在「竞品对比」页面通过「冷启动漏斗节奏对比」彩色章节条横向对比各竞品，或切到 **「同 App 纵向对比 (Flow Diff)」** 对比同一应用的两个版本/Web2App 与原生流程。
- **MCP 标准调用流**：
  1. `list_apps(max_onboarding_steps=6)` 寻找短引导高转化样本，或 `list_apps(pattern="quiz_funnel")` 寻找问卷诊断样本；
  2. `get_app_chapters(bundle_id=...)` 逐章读取 `value_prop`、`quiz`、`personalizing`、`warmup`、`permission` 的步数、`pageUrl` 与点击轨迹（`nextAction`）；
  3. `diff_app_sessions(bundle_id=..., session_a=..., session_b=...)` 量化版本迭代或 Web2App vs 原生流程的步数与套路差异。
- **典型提问词**：
  > 「帮我对比 `com.example.cleaner` 和 `com.example.finance` 的 Onboarding Chapters 分段，列出各自在问卷、定制加载和权限预热阶段的步数差异。」

---

## 3. Pricing（定价锚点、周期折算与跨区策略）

- **关注指标**：周付年化溢价倍数（`weeklyToAnnualRatio`）、周付折月溢价（`weeklyToMonthlyRatio`）、年付比月付省幅（`annualVsMonthlySavePct`）、试用天数（`trialDaysOptions`）、折扣/挽留 SKU 数量（`discountSkuCount`）、终身买断回本年数（`lifetimePaybackYears`）及跨地区定价矩阵。
- **网页工作台用法**：
  1. 在单款 App 详情页右侧「Pricing 深度剖析 & SKU」面板查看等效年/月价、周付锚点与自动策略标签，并点击 **「一键抓取多区 (US/CN/JP/TW)」** 对比跨国家价格矩阵；
  2. 在「应用库」通过 `含周付定锚` / `含终身买断` / `含折扣/挽留 SKU` 筛选，或到「竞品对比」查看横排 `Pricing 策略` 行。
- **MCP 标准调用流**：
  1. `get_pricing_analysis()` 查看全库周付溢价倍数排行与各 App 定价策略摘要；
  2. `get_pricing_analysis(bundle_ids=[...])` 横向对比 2–6 款竞品的周/月/年/买断档位、折扣 SKU 与多地区快照；
  3. 结合 `get_app_reviews(bundle_id=..., pain_topic="billing")` 与 `pain_topic="price"` 交叉验证高客单定价是否引发大量扣费/差评投诉。
- **典型提问词**：
  > 「调用 `get_pricing_analysis` 对比库里所有清理和翻译类 App 的周付定锚倍数、试用天数与折扣 SKU 数量，并结合 `get_app_reviews` 分析哪些定价方案被用户吐槽最多。」

---

## 4. Growth loops（裂变分享与高频占屏增长闭环）

- **关注指标**：`growth_loop` 章节（`referral_reward` 邀请裂变奖励、`share_card` 成果分享传播、`widget_hook` 桌面/锁屏小组件占屏）以及 ASO 商店宣传图首屏卖点转化。
- **网页工作台用法**：
  1. 在「截图库 -> ASO 宣传图库」勾选「仅看前 3 张首图」或切换「全部已缓存地区（跨区对比）」，横比头部竞品在 App Store 获客漏斗第一跳的核心话术；
  2. 在「竞品对比 -> 22 项转化/增长/留存矩阵」定位「裂变增长与传播闭环」分组差异项。
- **MCP 标准调用流**：
  1. `list_store_screenshots(top_n=3, country="all")` 调取全库 App 的多地区 ASO 首图卖点；
  2. `search_screens(chapter_type="growth_loop")` 或 `search_screens(pattern="referral_reward")` / `search_screens(pattern="widget_hook")` 查找内嵌增长钩子页面。
- **典型提问词**：
  > 「调用 `list_store_screenshots(top_n=3)` 和 `search_screens(chapter_type="growth_loop")`，总结库里同类工具在商店首图获客和应用内裂变分享上的差异。」

---

## 5. Retention（留存促活与取消订阅挽回）

- **关注指标**：`retention` 章节与 `cancel_flow` 章节——连续打卡/连胜护盾（`streak_habit`）、每日习惯提醒设定（`daily_reminder`）、取消订阅挽留优惠（`cancel_save_offer`）、流失回流特惠（`winback_offer`）、订阅后欢迎引导（`post_sub_welcome`）。
- **网页工作台用法**：
  1. 采集台将流程标为 `已订阅·试用态`，专门录制「开通试用后首页引导 → 打卡/提醒设置 → 尝试取消订阅挽留页」完整留存链；
  2. 在「竞品对比」筛选「仅看差异项」检查哪些竞品落地了留存与取消挽回闭环。
- **MCP 标准调用流**：
  1. `search_screens(chapter_type="cancel_flow")` 与 `search_screens(chapter_type="retention")` 检索所有防流失与习惯养成画面；
  2. `get_app_reviews(bundle_id=..., max_rating=2)` 排查老用户留存障碍（如闪退 `bug`、账号同步 `login`、生成质量 `ai_quality`）。
- **典型提问词**：
  > 「检索库里所有 `cancel_flow` 和 `retention` 章节的画面，结合 1–2 星差评痛点，给出一套适合自研工具 App 的试用后 7 日留存与取消挽留方案。」

---

## 6. One app, deep（单款 App 纵深全案拆解）

- **关注指标**：单款 App 的「App Store 获客首图 → 多区定价与 SKU 设计 → 冷启动引导与付费墙漏斗 → 差评痛点归因 → 版本迭代与商店异动（`changeLog`）」。
- **网页工作台用法**：
  1. 在 App 详情页右侧使用 **「结构化拆解 (6 维 Teardown) / 自由笔记」** 沉淀核心假设与变现亮点，核查完整漏斗条、各流程 Chapters 与 `Web2App` 支付/外链线索，并导出 **ZIP 原图包**、**横向流程图长图 PNG** 与 **Markdown 全案报告**；
  2. 在「应用库」顶部切换到 **「发行商矩阵」** 查看同一开发者名下所有产品线，支持一键从 App Store 补录关联 App，并通过右上角菜单或 **「导入营收」** 批量更新商业估算与异动监测。
- **MCP 标准调用流**（单款全案 6 步标准组合）：
  1. `get_app_report(bundle_id=...)` 获取基本信息、`teardown` 拆解卡、漏斗概览、SKU、Pricing 剖析与 `changeLog`；
  2. `list_publishers(q=...)` 查看同发行商旗下已收录产品线与扩展潜力；
  3. `get_app_chapters(bundle_id=...)` 获取全流程章节目录、`webMeta`、`pageUrl` 与 OCR 原文；
  4. `get_pricing_analysis(bundle_id=...)` 深挖等效年价与跨地区定价差；
  5. `list_store_screenshots(bundle_id=..., country="all")` 查看该 App 跨地区 ASO 宣传图；
  6. `get_app_reviews(bundle_id=..., max_rating=3)` 补全用户负向反馈与产品机会点。
- **典型提问词**：
  > 「请对 `com.example.finance` 做一次完整的 One app, deep 纵深拆解：依次调用 `get_app_report`、`get_pricing_analysis`、`list_store_screenshots`、`get_app_chapters` 和 `get_app_reviews`，按『定位与商店获客 / Pricing 定价结构 / 流程与变现设计 / 差评痛点与切入机会』四部分输出结构化报告。」

---

## 7. P7 两段式 `Free → Trial` 闭环与防反薅 SOP

1. **第一段（未订阅态 `free`）**：采集冷启动、问卷、首墙与免费限制点；若触发硬付费墙自动暂停，立即使用采集台接力卡片（或 `./appr capture <bid> --sub-state trial --paired-session <sid>` / `./appr ingest-inbox --sub-state trial --paired-session <sid>`）切至试用态不重杀 App 续录。
2. **防反薅双保险**：点击「一键登记试用并下载 `.ics`」或调用 MCP `record_trial`（`status` 支持 `active`/`urgent`/`overdue`/`expired`/`cancelled`/`converted` 查询），随后点击「Apple 订阅管理」立即关闭自动续订（Pro 权限在试用期内仍完整保留），避免到期扣费。
3. **第二段（已订阅试用态 `trial` / 已付费 `paid`）**：专门录制购后欢迎页、主工作台首次可用路径（TTFV）、底部 Tab 架构、设置页是否收敛/隐藏升级入口，以及二次点数包（Consumables）触发点。
4. **完备度门禁、审计与对比验收**：
   - 在单 App 详情页查看「Free vs Trial 付费后解锁拆解」卡片，或在命令行执行 `./appr free-vs-trial <bundle_id>`；
   - 立项定稿前调用 `get_research_readiness(blueprint_slug=...)` 或 `./appr readiness <slug>` 检查是否存在 `HARD_PAYWALL_NO_TRIAL`、`TRIAL_CANCEL_URGENT` 等高危盲区预警；
   - MCP `v2.2.0` 保证全 23 个只读工具调用**严格零写盘**（不建锁目录），6 个白名单写工具无论成败均写入 `data/mcp_audit.jsonl`。
