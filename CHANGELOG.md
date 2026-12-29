# Changelog

All notable changes to **AppResearchKit** are documented in this file.

## [1.8.0] - 2026-12-23

### Added
- **Subscription Pricing Psychology & Global PPP Localization Auditor** (`research/pricing.py`): 100% offline analyzer (`audit_subscription_pricing_psychology` + `render_pricing_psychology_md`) benchmarked against `appstore-ppp-pricing` and `asc-ppp-pricing` — quantifies weekly-to-annual anchor multipliers (`>=4x` / `>=6x`), monthly decoy tiers, lifetime LTV payback ratios (`<1.5x` cannibalization vs `>4x` high anchor), and flags App Store territories overpriced by `>35%` vs. local Purchasing-Power Parity (PPP) across 13 major markets (`US`, `GB`, `DE`, `FR`, `CA`, `AU`, `JP`, `KR`, `MX`, `BR`, `TR`, `ID`, `IN`) with psychological local price suggestions.
- **Regression Tests** (`tests/test_p43_pricing_psychology_ppp.py`): verifies weekly anchor traps, decoy tiers, lifetime payback bounds, multi-territory PPP overpricing detection, Markdown rendering, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

## [1.7.0] - 2026-12-23

### Added
- **Zero-Decryption `PrivacyInfo.xcprivacy` Tracking-Domain & AI-Consent Auditor** (`research/telemetry.py`, `research/html_report.py`): 100% offline runtime reconciliation (`audit_privacy_manifest_alignment`) and Apple XML plist stub generator (`render_privacy_manifest_xml`) benchmarked against `PrivacyLint` and `rn-privacy` — extracts observed attribution/ad tracking domains (`NSPrivacyTrackingDomains`) and recommended `NSPrivacyCollectedDataTypes`, flags undeclared tracking hosts, `NSPrivacyTracking` mismatches, and third-party AI consent reminders, and renders the scorecard inside standalone offline HTML reports (`#xcprivacy-box`).
- **Regression Tests** (`tests/test_p42_privacy_manifest_audit.py`): verifies undeclared tracking domain detection, XML plist round-trip validation, HTML report integration, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

## [1.6.0] - 2026-12-22

### Added
- **Offline Teardown Session Diff Engine** (`research/teardown_engine.py`): 100% offline cross-version & competitor-vs-competitor diff (`compare_teardown_sessions` + `render_teardown_diff_md`) benchmarked against `reverse-engineer-marketing` (`rem diff`) and `mobile-tester` (`report diff`) — computes exact deltas across onboarding friction & pre-value walls, zero-decryption SDK / AI inference backends & pre-ATT trackers, App Store 3.1.2 paywall risk rules, Apple HIG accessibility scores, and visual theme polarity / primary accent hex, exporting a PR-ready Markdown diff report.
- **Regression Tests** (`tests/test_p41_teardown_session_diff.py`): verifies multi-dimension session diffing, Markdown rendering, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

## [1.5.0] - 2026-12-22

### Added
- **W3C Design Tokens (DTCG 2025.10) & CSS Theme Variable Export** (`research/design_guard.py`): 100% offline exporter (`export_dtcg_tokens`, `render_css_theme_vars`) benchmarked against W3C Design Tokens Community Group (`$type` / `$value` / `$description` / `$extensions`) and Style Dictionary / Tailwind v4 pipelines — exports observed color palettes, typography composites, and spacing/radius tokens directly for Figma Tokens Studio, Style Dictionary, and Tailwind v4, with an optional `apply_43_safe_shift=True` hue rotation (`>= 60°`) for Apple Guideline 4.3 differentiation.
- **HTML Report & SwiftUI `DESIGN.md` Integration** (`research/html_report.py`, `research/insights.py`): embeds valid DTCG 2025.10 JSON inside exported `DESIGN.md` specs (Section 10) and standalone offline HTML reports (`#dtcg-box` with one-click Copy DTCG JSON button).
- **Regression Tests** (`tests/test_p40_dtcg_design_tokens.py`): verifies DTCG schema compliance, Apple 4.3 hue shifting, CSS variable rendering, `DESIGN.md` / HTML output, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

## [1.4.0] - 2026-12-22

### Added
- **Offline Apple HIG & WCAG 2.1 AA Accessibility Audit** (`research/design_guard.py`): 100% offline 5-rule auditor (`audit_accessibility_hig`) benchmarked against Apple HIG, App Store Accessibility Nutrition Labels, and `ios-swiftui-accessibility-techniques` — flags sub-`44×44pt` touch targets, unlabeled or generic-label VoiceOver controls, WCAG AA contrast violations (`< 4.5:1` / `< 3.0:1`), sub-`11pt` micro-text captions, and interactive controls clipped by top Dynamic Island or bottom Home Indicator safe areas (`0–100` score, `pass`/`warn`/`fail`).
- **HTML Report & SwiftUI `DESIGN.md` Integration** (`research/html_report.py`, `research/insights.py`): surfaces the `accessibilityAudit` scorecard and per-rule findings inside standalone offline HTML reports (`#a11y-box`) and exported `DESIGN.md` specs (Section 9).
- **Regression Tests** (`tests/test_p39_accessibility_hig_audit.py`): verifies compliant vs. 5-violation UI trees, `DESIGN.md` / HTML rendering, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

## [1.3.0] - 2026-12-22

### Added
- **Onboarding Friction & Time-to-Value (TTV) Scorer** (`research/insights.py`): 100% offline heuristic scorer (`analyze_onboarding_friction`) benchmarked against DroidBot UTG analysis and mobile onboarding CRO — quantifies `tapsToFirstValue`, `tapsToPaywall`, pre-value friction walls (`signup_wall`, `quiz_wall`, `permission_wall`, `paywall_wall`, `ad_wall`), unprimed cold system permissions, and outputs a 0–100 `frictionScore` (`low`/`medium`/`high`).
- **Copy-Paste Mermaid `flowchart LR` UTG Export** (`research/insights.py`, `research/html_report.py`): collapses consecutive same-chapter frames into clean sanitized Mermaid UTG nodes with action edge labels and semantic `classDef` colors, embedded directly in exported `DESIGN.md` specs and standalone offline HTML reports (with one-click Copy button).
- **Regression Tests** (`tests/test_p38_onboarding_friction_and_mermaid_utg.py`): verifies low-friction vs. high-friction onboarding flows, cold permission detection, Mermaid syntax sanitization, `DESIGN.md` / HTML output, and MCP v2.2.0 invariants (29 tools, 0 `delete_*`).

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
