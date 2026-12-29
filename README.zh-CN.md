# AppResearchKit（App 拆解研究工作台）

**100% 本地离线、免越狱的 iOS / macOS App 拆解与交互分析工作台 —— 自动将真机/模拟器引导流与付费墙转化为 UTG 状态流转图、零解密 SDK 网络遥测、SwiftUI `DESIGN.md` 设计规格与纯离线单文件 HTML 报告。**

[English](README.md) | [简体中文](README.zh-CN.md)

## 核心特性

- **Vigil EFSM 安全护栏与三层死循环破壁**（`research/safety_guard.py`、`research/explorer.py`）：自动探索引导页与付费墙，硬拦截 StoreKit 付款确认、防止误购、识别跳出 App 自动拉回，并用三层页面哈希防卡死。
- **13 类宏观章节与转化心理学模式识别**（`research/chapters.py`）：自动识别 `value_prop`、`quiz`、`personalizing`、`warmup`、`permission`、`paywall`、`exit_offer` 等阶段及 `trial_timeline`、`free_trial_toggle` 等高转化模式。
- **零解密 TLS SNI / DNS 遥测对齐**（`research/telemetry.py`）：无需越狱、无需安装 MITM 证书，内置 76+ 商业化、归因、分析与 AI 推理后端指纹（OpenAI / Claude / Gemini / ElevenLabs / Fal.ai / RevenueCat / Adapty / AppsFlyer / TelemetryDeck / Stripe 等），精准对齐到每一帧交互画面，并自动标出在 ATT 权限弹窗前就偷跑外联的归因 SDK。
- **离线 App Store 3.1.2 付费墙合规与暗黑模式审计**（`research/monetization.py`）：100% 本地离线对抓取到的竞品付费墙执行 6 项 App Review 规则检查与 0–100 风险评分（免费试用开关误导 `3.1.2`、缺失恢复购买/条款/隐私链接 `3.1.2(c)`、缺失试用后续费披露、虚假倒计时施压 `2.3.2`、年付按周/月均价遮蔽 `3.1.2(c) / 2.3.1`、诱导五星好评 `3.2.2(x)`），同步输出至单文件离线 HTML 报告与 `DESIGN.md`。
- **首启摩擦度与 Time-to-Value 评分 + Mermaid UTG 一键导出**（`research/insights.py`、`research/html_report.py`）：自动量化新用户触达首次核心价值前需跨越的步数与阻力墙（未见价值先强制登录、未预热直弹系统权限、长问卷链、前置硬付费墙，输出 0–100 摩擦分），并生成可直接粘贴到 GitHub / Notion / Cursor 的 Mermaid `flowchart LR` 流程图，同步嵌入 `DESIGN.md` 与离线 HTML 报告。
- **离线 Apple HIG 与 WCAG 2.1 AA 无障碍审计**（`research/design_guard.py`）：对标 App Store 无障碍营养标签，对采集界面执行 5 项离线检查与 0–100 评分（`44×44pt` 最小触控热区、VoiceOver 控件标签覆盖、WCAG `4.5:1` 文字对比度、`11pt` 最小可读字号、灵动岛/底部安全区遮挡），同步输出至离线 HTML 报告与 `DESIGN.md`。
- **W3C Design Tokens（DTCG 2025.10）与 CSS 变量导出**（`research/design_guard.py`、`research/html_report.py`）：将提取的色板、复合排版与间距圆角导出为标准 W3C DTCG JSON（支持 Figma Tokens Studio、Style Dictionary 与 Tailwind v4 `:root` 变量），并内置可选的 Apple 4.3 安全色相旋转（`>= 60°`），同步嵌入 `DESIGN.md` 与离线 HTML 报告（一键复制）。
- **离线双会话拆解 Diff 引擎**（`research/teardown_engine.py`）：类似竞品 App 的 `git diff` —— 100% 本地对比两次拆解会话（同一竞品跨版本，或竞品 A vs B），一键输出首启阻力墙增减、零解密 SDK 与 AI 模型后端切换、3.1.2 付费墙风险分增减、Apple HIG 无障碍分与明暗主色变化，并生成可直接贴进 GitHub PR / Notion 的 Markdown Diff 报告。
- **零解密 `PrivacyInfo.xcprivacy` 追踪域名核验与生成器**（`research/telemetry.py`、`research/html_report.py`）：将运行期真实观测到的归因/广告 SNI 域名与现有 `PrivacyInfo.xcprivacy` 比对，自动抓出漏报的 `NSPrivacyTrackingDomains`、`NSPrivacyTracking` 布尔冲突与 AI 第三方数据授权提醒，并支持 100% 离线生成标准苹果 XML plist 骨架。
- **订阅定价心理学与全球 PPP 购买力溢价审计**（`research/pricing.py`）：100% 本地量化周付年化锚点倍数（`>=4×` / `>=6×`）、月付诱饵档、终身买断 LTV 回本风险，并对比 13 个主流 App Store 市场与当地 PPP 购买力平价，自动标出“按美元硬换算”溢价超 35% 的市场及心理定价建议。
- **1–2 星差评痛点映射与 SwiftUI `DESIGN.md` 导出**（`research/insights.py`）：把真实商店差评映射到具体 UI 章节，一键生成可供 AI 编程助手直接消费的 `DESIGN.md` 设计与架构规格书。
- **纯离线单文件 HTML 拆解报告**（`research/html_report.py`）：零外部 CDN 依赖，内置交互式 SVG UTG 状态流转图、深浅色切换与灯箱预览。
- **可选本地 VLM 慢路径视觉定位**（`research/vlm_grounding.py`）：仅在本地 OCR 漏检纯图标按钮时，调用本机 Ollama / LM Studio 视觉模型兜底。
- **本地 MCP Server v2.2.0**（`research/mcp_server.py`）：提供 29 个工具（23 只读 + 6 受控写回，0 个 `delete_*` 破坏性工具），支持 Claude Desktop / Cursor 等 MCP 客户端直接检索拆解库。

## 快速开始

```bash
git clone <YOUR_REPO_URL>
cd AppResearchKit
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 启动本地 Web 工作台（localhost:8765）
./appr serve

# 启动本地 Stdio MCP Server（v2.2.0，29 个工具）
./appr mcp
```

## 测试与隐私门禁

```bash
python3 scripts/privacy_check.py
python3 -m unittest discover -s tests -p "test_p*.py"
```

## 开源与安全边界

- 所有采集数据默认保存在本地 `data/`（已加入 `.gitignore`），零云端上传。
- 绝不包含任何 DRM 绕过、IPA 砸壳或二进制逆向功能，仅分析可见 UI、OCR 与标准 TLS SNI/DNS 元数据。

## License

MIT
