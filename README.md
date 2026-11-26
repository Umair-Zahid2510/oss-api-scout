<p align="center">
  <img src="assets/logo.png" alt="oss-api-scout logo" width="140" />
</p>

<h1 align="center">oss-api-scout</h1>

<p align="center">
  <strong>Stop letting AI coding agents recommend 14-day trials, 50-credit teasers, source-available traps, and credit-card walls as "free APIs."</strong>
</p>

<p align="center">
  <img src="https://github.com/Umair-Zahid2510/oss-api-scout/actions/workflows/ci.yml/badge.svg" alt="CI" />
  <img src="https://img.shields.io/badge/license-MIT-10B981" alt="MIT License" />
  <img src="https://img.shields.io/badge/python-3.9%2B%20stdlib%20only-06B6D4" alt="Python 3.9+ Stdlib Only" />
  <img src="https://img.shields.io/badge/Agent%20Skills-spec%20compliant-0F172A" alt="Agent Skills Spec" />
</p>

---

`oss-api-scout` is a cross-agent open-source skill package (`SKILL.md` + zero-dependency Python stdlib scripts + curated catalogs) compatible with **Antigravity, Claude Code, Cursor, Codex, Gemini CLI**, and 70+ Agent Skills clients.

Instead of trusting LLM training memory, the skill forces the agent to profile your repository silently (`scan_repo.py`) and run a deterministic live verifier (`verify_candidate.py`) on every candidate before recommending anything.

<p align="center">
  <img src="assets/demo.svg" alt="oss-api-scout terminal demo" width="780" />
</p>

---

## How It Helps (Real Developer Workflow)

Suppose you ask your coding agent: *"Add domain enrichment and weather lookups to this FastAPI service using free APIs."*

- **Without `oss-api-scout`:** A vanilla agent often recommends Hunter (`50 credits/month`), OpenCage (`"free while testing"` trial), ScrapingBee (`$19/mo` with zero free tier), or MongoDB/Sentry as `"open source"`, and writes `requests` boilerplate even though your repo uses `httpx`.
- **With `oss-api-scout`:**
  1. `scan_repo.py` detects `python`, `fastapi`, `httpx`, `uv`, `Dockerfile`, and any paid SDKs/keys in `<20ms`—never reading `.env` secrets.
  2. `verify_candidate.py` probes live endpoints, pricing pages, and GitHub repositories, rejecting paywall/license traps deterministically and surfacing `non_commercial_only`, `AGPL-3.0`, or Open-Core EE caveats.
  3. The agent outputs 2–3 verified candidates with exact quotas and drop-in `httpx` code ready to paste.

---

## Truth Taxonomy

Every candidate is classified into one of three allowed tiers—or auto-rejected:

| Tier | Definition | Allowed? |
| :--- | :--- | :--- |
| **`OSS-SelfHosted`** | Open-source library or Docker service you run yourself with zero third-party API fees | **Yes** |
| **`Public-NoAuth`** | Open public/government/community HTTP API requiring no API key and no account | **Yes** |
| **`Free-Forever-Key`** | Requires a free API key (no credit card), permanent free quota, no trial expiry | **Yes** (must state exact rate limit) |
| **`Freemium-Teaser`** | Tiny credit caps (`<= 500`/mo), credit card required, or temporary trial | **Auto-Rejected** |

---

## Proof of Working (Live & Offline Verification)

Run `python scripts/test_suite.py` (24 offline edge-case tests) and `python scripts/test_suite.py --live` (14 live probes against real APIs, pricing pages, and GitHub repos).

Observed output from `python scripts/test_suite.py --live` (`24/24` offline + `14/14` live passed):

| Candidate | Tier | HTTP / Stars | Reasons / Warnings |
| :--- | :--- | :--- | :--- |
| Open-Meteo (Weather) | `Public-NoAuth` | HTTP 200 (594ms), AGPL-3.0, 6730★ | `copyleft_license:AGPL-3.0`, `non_commercial_only`, quota: `600 calls / min` |
| Frankfurter (FX Rates) | `Public-NoAuth` | HTTP 200 (421ms), MIT, 2144★ | clean |
| Nominatim (Geocoding) | `Public-NoAuth` | HTTP 200 (422ms), GPL-3.0, 4579★ | `copyleft_license:GPL-3.0`, quota: `1 request per second` |
| US NWS API (Weather) | `Public-NoAuth` | HTTP 200 (781ms) | clean |
| Trafilatura (Web Extract) | `OSS-SelfHosted` | Apache-2.0, 7182★ | clean |
| Meilisearch (Search OSS) | `OSS-SelfHosted` | MIT (Open-Core + EE), 60019★ | `open_core_ee_license` |
| Firecrawl (Web API) | `Free-Forever-Key` | Pricing HTTP 200 | quota: `100,000 credits/month` |
| Hunter.io (Email Trap) | `REJECTED` | Pricing HTTP 200 | `tiny_credit_cap:50`, quota: `50 credits per month` |
| ScrapingBee (Paid-Only) | `REJECTED` | Pricing HTTP 200 | `paid_only_no_free_tier` |
| OpenCage (Trial Trap) | `REJECTED` | Pricing HTTP 200 | `free_trial_trap`, quota: `2,500 requests/day` |
| MongoDB (SSPL Trap) | `REJECTED` | SSPL-1.0, 28715★ | `non_oss_license:SSPL-1.0` |
| Sentry (FSL Trap) | `REJECTED` | FSL-1.1, 45888★ | `non_oss_license:FSL-1.1` |
| Yahoo Mojito (Abandoned) | `REJECTED` | BSD-3-Clause, 1556★ | `abandoned_repo:3648d`, `repo_archived` |
| 404 Endpoint (Dead Link) | `REJECTED` | HTTP 404 (280ms) | `endpoint_unreachable:404` |

### Hardened Against Real-World HTML & GitHub Traps

- **512 KB `gzip`/`deflate` HTML reader**: Handles large SSR pricing pages (`216 KB` Hunter.io, `830 KB` Firecrawl) without truncating pricing tables.
- **JSON-LD `"0.00"` bait immunity**: Strips `<script type="application/ld+json">` before scanning so freemium pages advertising Schema.org `$0.00` don't fool the detector.
- **European dot-thousands & JSX-split currencies**: Normalizes `10.000 calls / day` -> `10000 calls / day` and `$ 16 /month` -> `$16 /month`.
- **Shadow-DOM billing widgets & WAF honesty**: Flags `<stripe-pricing-table>` widgets and `non-commercial use` clauses; returns `UNVERIFIED` on `403`/Cloudflare challenges or empty CSR shells instead of false-passing unreadable pages.
- **Deep `NOASSERTION` GitHub license inspection**: Falls back to raw `LICENSE` files when GitHub's SPDX detector returns `NOASSERTION`, catching `SSPL-1.0` (MongoDB), `FSL-1.1` (Sentry), and Open-Core MIT + Enterprise Edition splits (Meilisearch).

---

## Architecture

```text
oss-api-scout/
├── SKILL.md                   # Agent Skills spec workflow & strict Truth Taxonomy
├── LICENSE                    # MIT
├── CONTRIBUTING.md            # Zero-dependency & live-verification rules
├── install.sh                 # Zero-Node POSIX installer (.agents / .claude / global)
├── install.ps1                # Zero-Node Windows PowerShell installer
├── assets/
│   └── logo.png               # Skill emblem
├── .github/workflows/
│   └── ci.yml                 # Python 3.9 / 3.11 / 3.12 CI matrix
├── scripts/
│   ├── scan_repo.py           # Fast stdlib repo profiler (stack, HTTP client, .env.example)
│   ├── verify_candidate.py    # Live endpoint probe, GitHub health & anti-paywall scanner
│   └── test_suite.py          # 24-case offline + 14-case live test harness
└── references/
    ├── curated_catalogs.md    # Domain-indexed OSS & public no-auth starting points
    └── scoring_rubric.md      # Hard disqualifiers, warning flags & tie-breaking order
```

---

## Install

### Option 1: Universal `skills` CLI (Node.js 22.20+)

```bash
# Project-local install (Antigravity, Cursor, Codex, Claude Code, etc.)
npx skills add Umair-Zahid2510/oss-api-scout

# Global install across detected agents
npx skills add Umair-Zahid2510/oss-api-scout -g -y
```

### Option 2: Zero-Node Installer Scripts

```bash
# Project-local (.agents/skills/oss-api-scout)
./install.sh

# Claude Code (.claude/skills/oss-api-scout) or all global dirs
./install.sh --claude
./install.sh --global
```

```powershell
# Windows PowerShell
.\install.ps1           # .agents\skills\oss-api-scout
.\install.ps1 -Claude   # .claude\skills\oss-api-scout
.\install.ps1 -Global   # ~/.gemini/config/skills, ~/.claude/skills, ~/.agents/skills
```

### Option 3: Direct `git clone`

```bash
git clone https://github.com/Umair-Zahid2510/oss-api-scout.git .agents/skills/oss-api-scout
# or for global Claude Code:
git clone https://github.com/Umair-Zahid2510/oss-api-scout.git ~/.claude/skills/oss-api-scout
```

---

## Standalone CLI Reference

```bash
# Built-in script self-tests & full offline suite
python scripts/scan_repo.py --self-test
python scripts/verify_candidate.py --self-test
python scripts/test_suite.py

# Live 14-target network benchmark
python scripts/test_suite.py --live

# Profile any repository
python scripts/scan_repo.py /path/to/repo

# Audit a single API endpoint, pricing page, or GitHub repo
python scripts/verify_candidate.py \
  --github open-meteo/open-meteo \
  --url "https://api.open-meteo.com/v1/forecast?latitude=52.52&longitude=13.41&current_weather=true" \
  --pricing-url "https://open-meteo.com/en/pricing"
```
