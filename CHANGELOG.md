# Changelog

All notable changes to **AppResearchKit** are documented in this file.

## [1.2.0] - 2026-12-22

### Added
- **App Store Guideline 3.1.2 Paywall Compliance & Dark-Pattern Audit** (`research/monetization.py`): 100% offline 6-rule audit (`audit_paywall_compliance_312`) benchmarked against 2026 App Store Review enforcement — flags Free-Trial Toggle paywalls (`3.1.2`), missing Restore Purchases / Terms / Privacy links (`3.1.2(c)`), missing post-trial renewal disclosure (`3.1.2(c)`), fake countdown/urgency dark patterns (`2.3.2 / 3.1.2(a)`), annual-price weekly/monthly masking (`3.1.2(c) / 2.3.1`), and incentivized 5-star review copy (`3.2.2(x)`).
- **HTML Report & SwiftUI `DESIGN.md` Integration** (`research/html_report.py`, `research/insights.py`): automatically renders the 0–100 risk score and per-guideline findings inside standalone offline HTML reports and exported `DESIGN.md` specs.
- **Regression Tests** (`tests/test_p37_paywall_312_audit.py`): verifies compliant paywalls, 2026 dark-pattern triggers, HTML/`DESIGN.md` output, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

## [1.1.0] - 2026-12-22

### Added
- **Zero-Decryption AI & LLM Backend SNI Detection** (`research/telemetry.py`): expanded SDK fingerprint catalog from 45 to 76 endpoints across 5 categories, adding `ai_backend` detection for OpenAI, Anthropic Claude, Google Gemini, DeepSeek, Groq, ElevenLabs, Fal.ai, Replicate, OpenRouter, Perplexity, Mistral, Together, Fireworks, and xAI — plus Stripe, Paddle Web2App, TelemetryDeck, Datadog, Snap Ads, Unity Ads, and ConfigCat.
- **Pre-Permission Tracker Audit** (`research/telemetry.py`, `research/html_report.py`, `research/insights.py`): automatically flags third-party attribution/ad SDKs that fire before the ATT `permission` prompt (or on `splash` / `value_prop` step 1) and surfaces both the AI inference stack and early tracker warnings in offline HTML reports and SwiftUI `DESIGN.md` exports.
- **Regression Tests** (`tests/test_p36_ai_sni_and_tracker_audit.py`): verifies AI SNI matching, pre-permission tracker alignment, HTML/`DESIGN.md` rendering, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

### Fixed
- **GitHub Actions CI Matrix** (`.github/workflows/ci.yml`): upgraded to `actions/checkout@v5`, `actions/setup-python@v6` (Node.js 24 native), and Python `["3.11", "3.12", "3.13"]` on Ubuntu 26.04 while keeping `scripts/privacy_check.py` Python 3.9 AST verification on every commit.

## [1.0.0] - 2026-12-22

### Added
- **Vigil EFSM Safety Guard & 3-Tier Loop Breaker** (`research/safety_guard.py`, `research/explorer.py`): deterministic paywall/StoreKit purchase interception, out-of-app escape recovery, and hash-based anti-loop exploration.
- **Offline Single-File HTML Teardown Reports** (`research/html_report.py`): zero-dependency interactive reports with SVG UI Transition Graphs (UTG), chapter timelines, light/dark toggle, and keyboard lightbox.
- **Zero-Decryption TLS SNI / DNS Network Telemetry** (`research/telemetry.py`): aligns third-party SDK/API endpoints (RevenueCat, Adapty, Firebase, AppsFlyer, PostHog, etc.) to exact onboarding & paywall frames without MITM certificates or jailbreak.
- **1-2 Star Review Pain-Point Mapping & SwiftUI DESIGN.md Export** (`research/insights.py`): links negative App Store reviews directly to captured UI chapters and exports developer-ready SwiftUI design tokens & architecture specs.
- **Optional Local VLM Slow-Path Grounding** (`research/vlm_grounding.py`): OpenAI-compatible localhost vision fallback (Ollama / LM Studio) when OCR misses icon-only buttons.
- **Local Stdio MCP Server v2.2.0** (`research/mcp_server.py`): 29 tools (23 read-only + 6 controlled write-back, zero destructive delete tools) for AI coding assistants.
- **Zero-Leak Privacy & Python 3.9 AST CI Gate** (`scripts/privacy_check.py`, `.github/workflows/ci.yml`).
