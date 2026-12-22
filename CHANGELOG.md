# Changelog

All notable changes to **AppResearchKit** are documented in this file.

## [1.0.0] - 2026-12-22

### Added
- **Vigil EFSM Safety Guard & 3-Tier Loop Breaker** (`research/safety_guard.py`, `research/explorer.py`): deterministic paywall/StoreKit purchase interception, out-of-app escape recovery, and hash-based anti-loop exploration.
- **Offline Single-File HTML Teardown Reports** (`research/html_report.py`): zero-dependency interactive reports with SVG UI Transition Graphs (UTG), chapter timelines, light/dark toggle, and keyboard lightbox.
- **Zero-Decryption TLS SNI / DNS Network Telemetry** (`research/telemetry.py`): aligns third-party SDK/API endpoints (RevenueCat, Adapty, Firebase, AppsFlyer, PostHog, etc.) to exact onboarding & paywall frames without MITM certificates or jailbreak.
- **1-2 Star Review Pain-Point Mapping & SwiftUI DESIGN.md Export** (`research/insights.py`): links negative App Store reviews directly to captured UI chapters and exports developer-ready SwiftUI design tokens & architecture specs.
- **Optional Local VLM Slow-Path Grounding** (`research/vlm_grounding.py`): OpenAI-compatible localhost vision fallback (Ollama / LM Studio) when OCR misses icon-only buttons.
- **Local Stdio MCP Server v2.2.0** (`research/mcp_server.py`): 29 tools (23 read-only + 6 controlled write-back, zero destructive delete tools) for AI coding assistants.
- **Zero-Leak Privacy & Python 3.9 AST CI Gate** (`scripts/privacy_check.py`, `.github/workflows/ci.yml`).
