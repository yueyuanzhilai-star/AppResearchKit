# AppResearchKit

**100% local, zero-jailbreak iOS & macOS App Teardown Workbench — turn live onboarding, paywalls, and user flows into UTG maps, network SDK telemetry, SwiftUI `DESIGN.md` specs, and offline HTML reports.**

[English](README.md) | [简体中文](README.zh-CN.md)

## Why AppResearchKit?

Product managers, indie developers, and growth engineers spend hours manually taking screenshots of competitor onboarding funnels, paywalls, and pricing tiers—only to end up with a messy folder of unnamed PNGs.

**AppResearchKit** runs 100% locally on macOS (zero cloud uploads, zero paid SaaS subscriptions, zero jailbreak, zero binary decryption) to automate structured product research:

- **Vigil EFSM Safety Guard (`research/safety_guard.py`)**: Autonomous UI exploration with hard guardrails that intercept StoreKit/Touch ID purchase sheets, prevent accidental purchases, auto-recover from out-of-app escapes, and break UI loops via a 3-tier hash detector.
- **Two-Layer Onboarding & Paywall Chapters (`research/chapters.py`)**: Classifies every captured frame into 13 macro chapters (`splash`, `value_prop`, `quiz`, `personalizing`, `warmup`, `permission`, `signup`, `paywall`, `exit_offer`, `post_purchase`, `home`, `feature`, `settings`) and conversion psychology patterns (`trial_timeline`, `free_trial_toggle`, `exit_discount`, `fake_loading`, etc.).
- **Zero-Decryption TLS SNI / DNS Telemetry (`research/telemetry.py`)**: Aligns 76+ third-party SDK & AI inference endpoints (OpenAI, Anthropic, Gemini, ElevenLabs, Fal.ai, RevenueCat, Adapty, AppsFlyer, Firebase, TelemetryDeck, Stripe, etc.) to exact UI steps without MITM certificates or jailbreak — and automatically flags ad/attribution trackers firing before the ATT permission prompt.
- **Offline App Store 3.1.2 Paywall Compliance & Dark-Pattern Audit (`research/monetization.py`)**: Scores captured paywalls (0–100, `low`/`medium`/`high` risk) against 6 App Review rules — free-trial toggles (`3.1.2`), missing Restore/Terms/Privacy links (`3.1.2(c)`), missing post-trial renewal disclosures, fake countdown urgency (`2.3.2`), annual-price weekly/monthly masking (`3.1.2(c) / 2.3.1`), and incentivized 5-star review copy (`3.2.2(x)`) — surfaced directly in the offline HTML report and `DESIGN.md`.
- **Onboarding Friction & Time-to-Value Scorer + Mermaid UTG Export (`research/insights.py`, `research/html_report.py`)**: Quantifies how many taps and friction walls (forced login, cold unprimed permissions, long quizzes, hard paywalls) block a new user before reaching core value (0–100 score), and exports a copy-pasteable Mermaid `flowchart LR` UTG straight into `DESIGN.md` and offline HTML reports.
- **Offline Apple HIG & WCAG 2.1 AA Accessibility Audit (`research/design_guard.py`)**: Scores captured screens (0–100, `pass`/`warn`/`fail`) across 5 Apple HIG & Accessibility Nutrition Label checks — `44×44pt` touch targets, VoiceOver label coverage, WCAG `4.5:1` contrast, `11pt` minimum text size, and Dynamic Island / Home Indicator safe-area clipping.
- **W3C Design Tokens (DTCG 2025.10) & CSS Variable Export (`research/design_guard.py`, `research/html_report.py`)**: Exports observed palettes, typography composites, and spacing/radius scales as standard W3C DTCG JSON (plus `:root` / Tailwind v4 CSS variables and optional Apple 4.3 `>= 60°` safe hue shifting) for Figma Tokens Studio and Style Dictionary.
- **Offline Teardown Session Diff Engine (`research/teardown_engine.py`)**: Like `git diff` for competitor iOS apps — compares two captured sessions (across app versions or side-by-side competitors) across onboarding friction walls, zero-decryption SDK & AI backend swaps, App Store 3.1.2 paywall risk deltas, Apple HIG accessibility scores, and visual theme shifts, exporting a ready-to-paste Markdown diff report.
- **Zero-Decryption `PrivacyInfo.xcprivacy` Tracking-Domain Auditor & Generator (`research/telemetry.py`)**: Reconciles observed runtime attribution/ad SNI endpoints against your `PrivacyInfo.xcprivacy` XML (`NSPrivacyTracking`, `NSPrivacyTrackingDomains`, `NSPrivacyCollectedDataTypes`, plus AI consent reminders) and generates a valid Apple XML plist stub 100% offline.
- **Subscription Pricing Psychology & Global PPP Auditor (`research/pricing.py`)**: Detects aggressive weekly-to-annual anchors (`>=4x` / `>=6x`), monthly decoy tiers, lifetime LTV cannibalization, and flat-FX App Store territories overpriced by `>35%` vs. local Purchasing-Power Parity (PPP) across 13 major markets with suggested psychological local price tiers.
- **1-2 Star Review Pain-Point Mapping & SwiftUI `DESIGN.md` (`research/insights.py`)**: Maps real App Store negative reviews to the exact UI chapter where friction occurs and exports a ready-to-use `DESIGN.md` spec (color palette, typography, paywall structure, and user pain points).
- **Offline Single-File HTML Teardown Report (`research/html_report.py`)**: Exports a self-contained HTML report with an interactive SVG UI Transition Graph (UTG), chapter filter, telemetry timeline, and full-screen lightbox.
- **Optional Local VLM Slow-Path Grounding (`research/vlm_grounding.py`)**: Plugs into local OpenAI-compatible vision models (Ollama / LM Studio on localhost) when OCR misses icon-only close/skip buttons.
- **Local MCP Server v2.2.0 (`research/mcp_server.py`)**: 29 structured tools (23 read-only + 6 controlled write-back, zero destructive delete tools) so Claude Desktop, Cursor, or any MCP client can query your teardown library directly.

## Quick Start

```bash
git clone <YOUR_REPO_URL>
cd AppResearchKit
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Launch local web workbench at localhost:8765
./appr serve

# Or start the local Stdio MCP Server (29 tools, v2.2.0)
./appr mcp
```

## Run Tests & Privacy Gate

```bash
python3 scripts/privacy_check.py
python3 -m unittest discover -s tests -p "test_p*.py"
```

## Privacy & Ethical Boundaries

- **100% Local Storage**: All captured frames, videos, and session JSONs live strictly inside your local `data/` directory (gitignored by default).
- **No DRM Bypass / No Binary Decryption**: Works purely on visible UI, Apple Vision OCR, accessibility trees, and unencrypted TLS SNI / DNS metadata.
- **Zero Destructive MCP Tools**: The built-in MCP server exposes zero `delete_*` tools by design.

## License

MIT — see [LICENSE](LICENSE).
