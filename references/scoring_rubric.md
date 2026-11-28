# Scoring & Disqualification Rubric

## 1. Hard Disqualifiers (Auto-Reject)
Any single hit rejects the candidate from the verified recommendation list:
- **Credit card required** for free tier or trial activation (`"credit card required"`, unless explicitly negated e.g. `"no credit card required"`).
- **Trial expiry** (`7-day`, `14-day`, `30-day free trial`) with no permanent free tier.
- **Tiny credit teaser** (`<= 500` credits/searches/verifications per month or one-time).
- **Opaque enterprise gate** (`"contact sales"`, `"book a demo"`) with zero published free quota or open documentation.
- **Non-OSS "source-available" license** (`SSPL-1.0`, `BUSL-1.1`, `BSL-1.1`, `ELv2`) presented as open-source.
- **Dead, sunset, or abandoned**: HTTP `404`/`5xx` on target endpoint, past `Sunset` header date, yanked PyPI or deprecated npm package, GitHub repo archived, or `> 1,460` days (4 years) since last push.

## 2. Warning Flags (Allowed Only With Explicit Disclosure)
- **Endpoint lifecycle**: RFC 9745 `Deprecation` or upcoming RFC 8594 `Sunset` header present.
- **`non_commercial_only`**: Hosted free tier bans commercial use (e.g., Open-Meteo `api.open-meteo.com`). Only recommend for personal/prototyping or alongside self-hosting/paid fallback.
- **Copyleft license** (`AGPL-3.0`, `GPL-3.0`): Warn if user is building proprietary/SaaS software.
- **Stale repository**: `730–1,460` days since last push.
- **`verification_incomplete`**: Pricing page returned a bot/WAF challenge (`403`/`429`/CAPTCHA) or lacked SSR text. Report as **unverified**, never as clean.

## 3. Tie-Breaking Priority Order
When multiple candidates pass all checks:
1. **Protocol / stdlib native** (zero external APIs, e.g., DNS, RDAP, local MMDB).
2. **`Public-NoAuth`** (zero signup, zero key management, verified live endpoint).
3. **Permissive `OSS-SelfHosted`** (`MIT` / `Apache-2.0` / `BSD`, pushed within `180` days).
4. **`Free-Forever-Key`** (permanent documented quota, no card required, straightforward swap-out).

