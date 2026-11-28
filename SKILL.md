---
name: oss-api-scout
description: >-
  Discovers and verifies genuinely free APIs, public no-auth endpoints, and
  permissive self-hostable open-source alternatives while auto-rejecting
  freemium credit teasers, trial-expiry traps, credit-card walls, and
  abandoned repositories. Use when finding free or open-source APIs/SDKs,
  replacing paid SaaS integrations, building zero-cost scrapers/enrichment
  pipelines, or auditing third-party API pricing and licenses.
license: MIT
compatibility: Requires Python 3.9+ (standard library only) and internet access for live verification.
metadata:
  author: umair
  version: "0.1.0"
---

# OSS API Scout

Stop recommending "free" APIs that turn out to be 14-day trials, 50-credit teasers, credit-card walls, or abandoned repos. Every recommendation must pass deterministic local verification first.

## Truth Taxonomy (Strict)

Classify every recommended option into one of these three tiers only:

| Tier | Definition | Allowed? |
| :--- | :--- | :--- |
| **`OSS-SelfHosted`** | Open-source library or Docker service you run yourself with zero third-party API fees | **Yes** |
| **`Public-NoAuth`** | Open public/government/community HTTP API requiring no API key and no account | **Yes** |
| **`Free-Forever-Key`** | Requires a free API key (no credit card), permanent free quota, no trial expiry | **Yes** (must state exact verified rate limit) |
| **`Freemium-Teaser`** | Tiny credit caps (`<= 500`/mo), credit card required, or temporary trial | **Auto-Rejected** |

## Mandatory Workflow

### 1. Silent Repo Profile First
Run the zero-dependency repo profiler immediately before asking any questions:

```bash
python "<skill_dir>/scripts/scan_repo.py" "<workspace_root>"
```

Never ask the user what language, framework, package manager, or HTTP client they use—read it from `scan_repo.py` JSON output.

### 2. Ask <= 3 High-Leverage Questions
Only ask what code cannot tell you (skip questions already answered in the prompt):
1. **Hosting model**: Can you self-host a library/Docker container (`OSS-SelfHosted`), or do you strictly need a hosted HTTP endpoint?
2. **Usage & license**: Is this for **commercial** or **non-commercial/personal** use, and are copyleft licenses (`AGPL-3.0`, `GPL`) acceptable?
3. **Volume**: Roughly how many requests per day or month?

### 3. Source & Verify Every Candidate
1. **Check zero-API stdlib/protocol paths first** (e.g., DNS `MX`/`TXT` checks + RDAP for domain/email verification instead of a third-party enrichment SaaS).
2. Read [curated_catalogs.md](./references/curated_catalogs.md) for proven starting points and [scoring_rubric.md](./references/scoring_rubric.md) for disqualifiers and tie-breaking.
3. **Gatekeeper rule**: Run `verify_candidate.py` on **every** candidate before recommending it:

```bash
python "<skill_dir>/scripts/verify_candidate.py" \
  --url "<endpoint_or_docs_url>" \
  --pricing-url "<pricing_page_url>" \
  --github "<owner/repo>"
# Optional: --pypi <pkg>, --npm <pkg>, or --spec (probes /openapi.json, /swagger.json, /llms.txt)
```

- If `disqualified` is `true` -> **auto-reject** (do not recommend it as a viable free option).
- If `verification_incomplete` is `true` (e.g., `bot_or_waf_challenge`) -> state clearly that pricing verification was blocked; never claim an unread page passed.
- If `non_commercial_only` or a copyleft license appears in `warnings` -> highlight it explicitly in the comparison table.

### 4. Output Contract
Present **2–3 verified candidates** using this exact structure:
1. **Side-by-side comparison table**: `Candidate` | `Tier` | `License` | `Verified Limits & Commercial Terms` | `Repo Health` | `Trade-off`
2. **Rejected traps (1–2 lines, if applicable)**: Name any common SaaS traps checked and rejected by `verify_candidate.py`.
3. **Drop-in integration snippet**: Tailored to the repo's **detected HTTP client** from `scan_repo.py` (`httpx`, `axios`, `fetch`, etc., or language stdlib if none is installed), with explicit rate-limit/User-Agent headers where required.

