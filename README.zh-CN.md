# AppResearchKit（App 拆解研究工作台）

**100% 本地离线、免越狱的 iOS / macOS App 拆解与交互分析工作台 —— 自动将真机/模拟器引导流与付费墙转化为 UTG 状态流转图、零解密 SDK 网络遥测、SwiftUI `DESIGN.md` 设计规格与纯离线单文件 HTML 报告。**

[English](README.md) | [简体中文](README.zh-CN.md)

## 核心特性

- **Vigil EFSM 安全护栏与三层死循环破壁**（`research/safety_guard.py`、`research/explorer.py`）：自动探索引导页与付费墙，硬拦截 StoreKit 付款确认、防止误购、识别跳出 App 自动拉回，并用三层页面哈希防卡死。
- **13 类宏观章节与转化心理学模式识别**（`research/chapters.py`）：自动识别 `value_prop`、`quiz`、`personalizing`、`warmup`、`permission`、`paywall`、`exit_offer` 等阶段及 `trial_timeline`、`free_trial_toggle` 等高转化模式。
- **零解密 TLS SNI / DNS 遥测对齐**（`research/telemetry.py`）：无需越狱、无需安装 MITM 证书，内置 76+ 商业化、归因、分析与 AI 推理后端指纹（OpenAI / Claude / Gemini / ElevenLabs / Fal.ai / RevenueCat / Adapty / AppsFlyer / TelemetryDeck / Stripe 等），精准对齐到每一帧交互画面，并自动标出在 ATT 权限弹窗前就偷跑外联的归因 SDK。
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
