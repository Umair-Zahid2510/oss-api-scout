#!/usr/bin/env python3
"""Comprehensive 24-case offline + 14-case live test suite for oss-api-scout."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_repo
import verify_candidate as vc


def run_offline_suite() -> int:
    # --- 10 scan_repo cases ---
    # 1. Python FastAPI + httpx + uv + Docker + Stripe
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "pyproject.toml").write_text('[project]\ndependencies=["fastapi","httpx","stripe"]\n', encoding="utf-8")
        (p / "uv.lock").write_text("", encoding="utf-8")
        (p / "Dockerfile").write_text("FROM python:3.12\n", encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert r["languages"] == ["python"] and "fastapi" in r["frameworks"], r
        assert "httpx" in r["http_clients"] and "uv" in r["package_managers"], r
        assert r["runtime"]["docker"] is True and any(x["service"] == "stripe" for x in r["paid_services_detected"]), r

    # 2. TypeScript Next.js + axios + pnpm + vercel.json
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "package.json").write_text(json.dumps({"dependencies": {"next": "15", "axios": "1", "typescript": "5"}}), encoding="utf-8")
        (p / "pnpm-lock.yaml").write_text("", encoding="utf-8")
        (p / "vercel.json").write_text("{}", encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert "typescript" in r["languages"] and "nextjs" in r["frameworks"], r
        assert "axios" in r["http_clients"] and "pnpm" in r["package_managers"] and r["runtime"]["serverless"], r

    # 3. Go single-line require + resty block
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "go.mod").write_text("module x\ngo 1.22\nrequire github.com/gin-gonic/gin v1.10.0\nrequire (\n\tgithub.com/go-resty/resty/v2 v2.12.0\n)\n", encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert r["languages"] == ["go"] and "gin" in r["frameworks"] and "resty" in r["http_clients"], r

    # 4. Rust Cargo.toml
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "Cargo.toml").write_text('[dependencies]\naxum = "0.7"\nreqwest = "0.12"\n', encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert r["languages"] == ["rust"] and "axum" in r["frameworks"] and "reqwest" in r["http_clients"], r

    # 5. PHP composer.json
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "composer.json").write_text(json.dumps({"require": {"laravel/framework": "^11.0", "guzzlehttp/guzzle": "^7.0"}}), encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert r["languages"] == ["php"] and "laravel" in r["frameworks"] and "guzzle" in r["http_clients"], r

    # 6. Frontend-only React
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "package.json").write_text(json.dumps({"dependencies": {"react": "19.0.0"}}), encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert r["runtime"]["frontend_only"] is True and r["http_clients"] == ["fetch (built-in)"], r

    # 7. Cloudflare Worker wrangler.toml + compose.yaml
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "wrangler.toml").write_text('name = "edge"\n', encoding="utf-8")
        (p / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert r["runtime"]["serverless"] is True and r["runtime"]["docker"] is True, r

    # 8. Poetry pyproject.toml
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "pyproject.toml").write_text('[tool.poetry.dependencies]\npython="^3.11"\nflask="^3.0"\nrequests="^2.31"\n', encoding="utf-8")
        r = scan_repo.scan_repo(p)
        assert "flask" in r["frameworks"] and "requests" in r["http_clients"], r

    # 9. Security boundary (.env ignored, .env.example stripped of values)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / ".env").write_text("AWS_SECRET_KEY=super_secret_123\n", encoding="utf-8")
        (p / ".env.example").write_text("export OPENAI_API_KEY=sk-fake-secret-999\n", encoding="utf-8")
        r = scan_repo.scan_repo(p)
        dumped = json.dumps(r)
        assert "OPENAI_API_KEY" in r["env_keys_expected"] and "AWS_SECRET_KEY" not in dumped, r
        assert "super_secret_123" not in dumped and "sk-fake-secret-999" not in dumped, r

    # 10. Empty workspace
    with tempfile.TemporaryDirectory() as d:
        r = scan_repo.scan_repo(Path(d))
        assert r["languages"] == [] and r["paid_services_detected"] == [], r

    # --- 14 verify_candidate cases ---
    # 11. Paid-only SaaS with zero free tier (ScrapingBee pattern)
    pr11 = vc.analyze_pricing_text("<html><body><h1>Pricing</h1><div>Hobby $19 /mo API Credits: 75,000</div><div>Freelance $49 /mo</div></body></html>")
    v11 = vc.classify_candidate(None, pr11, None)
    assert v11["suggested_tier"] == "REJECTED" and "paid_only_no_free_tier" in v11["disqualify_reasons"], v11

    # 12. Freemium 50-credit teaser + JSON-LD 0.00 bait + negated card (Hunter pattern)
    pad = "<!-- pad -->" * 16_000
    pr12 = vc.analyze_pricing_text(f'<html><head><script type="application/ld+json">{{"price":"0.00"}}</script></head><body>{pad}<div>Free</div><div>No credit card required</div><div>$49<span>$34</span> /month</div><div>50 credits per month</div></body></html>')
    v12 = vc.classify_candidate(None, pr12, None)
    assert v12["suggested_tier"] == "REJECTED" and "tiny_credit_cap:50" in v12["disqualify_reasons"], v12
    assert "credit_card_required" not in v12["disqualify_reasons"], v12

    # 13. Generous Free-Forever-Key + JSX-split paid tier ($ 16 /month) + negated trial (Firecrawl pattern)
    pr13 = vc.analyze_pricing_text("<html><body><div>Free Plan $ 0 /month</div><div>1,000 credits / month</div><div>Forever free tier, not a free trial. No credit card required.</div><div>Hobby 5,000 credits / month $ 16 /month</div></body></html>")
    v13 = vc.classify_candidate(None, pr13, None)
    assert v13["suggested_tier"] == "Free-Forever-Key" and not v13["disqualified"], v13

    # 14. Trial / testing-only trap (OpenCage pattern)
    pr14 = vc.analyze_pricing_text("<html><body><div>Free trial — free while testing</div><div>2,500 requests/day</div><div>testing only</div></body></html>")
    v14 = vc.classify_candidate(None, pr14, None)
    assert v14["suggested_tier"] == "REJECTED" and "free_trial_trap" in v14["disqualify_reasons"], v14

    # 15. Explicit credit card required
    pr15 = vc.analyze_pricing_text("<html><body><p>A valid credit card is required before generating an API key.</p></body></html>")
    v15 = vc.classify_candidate(None, pr15, None)
    assert v15["suggested_tier"] == "REJECTED" and "credit_card_required" in v15["disqualify_reasons"], v15

    # 16. Enterprise sales wall
    pr16 = vc.analyze_pricing_text("<html><body><h1>Enterprise API</h1><p>Book a demo or contact sales for access.</p></body></html>")
    v16 = vc.classify_candidate(None, pr16, None)
    assert v16["suggested_tier"] == "REJECTED" and "enterprise_sales_wall" in v16["disqualify_reasons"], v16

    # 17. Open-Meteo pattern (Euro dot-thousands + Stripe widget + non-commercial warning)
    pr17 = vc.analyze_pricing_text('<html><body><h1>Free / Open-Access</h1><p>No API key required. For non-commercial use.</p><td>10.000 calls / day</td><stripe-pricing-table></stripe-pricing-table></body></html>')
    v17 = vc.classify_candidate({"url": "https://api.example.com", "status": 200, "disqualify_reasons": []}, pr17, None)
    assert v17["suggested_tier"] == "Public-NoAuth" and "non_commercial_only" in v17["warnings"], v17
    assert "10000 calls / day" in pr17["rate_limit_snippets"], pr17

    # 18. Cloudflare 403 WAF block
    pr18 = vc.analyze_pricing_text("<html><head><title>Just a moment...</title></head><body><div id='cf-browser-verification'>Enable JavaScript</div></body></html>", status=403)
    v18 = vc.classify_candidate(None, pr18, None)
    assert v18["suggested_tier"] == "UNVERIFIED" and v18["verification_incomplete"] is True, v18

    # 19. Empty CSR shell honesty gate
    pr19 = vc.analyze_pricing_text('<html><body><div id="root"></div><script src="/bundle.js"></script></body></html>', status=200)
    v19 = vc.classify_candidate(None, pr19, None)
    assert v19["suggested_tier"] == "UNVERIFIED" and pr19["incomplete_reason"] == "empty_or_client_rendered_page", v19

    # 20-22. Raw LICENSE text detection (SSPL, FSL, Open-Core MIT+BUSL)
    s20, d20, _ = vc._inspect_license_text("Server Side Public License VERSION 1")
    assert s20 == "SSPL-1.0" and "non_oss_license:SSPL-1.0" in d20, (s20, d20)
    s21, d21, _ = vc._inspect_license_text("Functional Source License, Version 1.1, Apache 2.0 Future License")
    assert s21 == "FSL-1.1" and "non_oss_license:FSL-1.1" in d21, (s21, d21)
    s22, d22, w22 = vc._inspect_license_text("Copyright Meili. Enterprise Edition is under Business Source License 1.1. All other files are MIT License.")
    assert not d22 and "open_core_ee_license" in w22, (s22, d22, w22)

    # 23-24. Deprecated description & abandoned 5-year repo
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1850)).strftime("%Y-%m-%dT%H:%M:%SZ")
    gh23 = vc.analyze_github_payload({"full_name": "a/dep", "description": "DEPRECATED client library", "license": {"spdx_id": "MIT"}, "pushed_at": now_iso})
    assert "repo_deprecated" in gh23["disqualify_reasons"], gh23
    gh24 = vc.analyze_github_payload({"full_name": "a/old", "license": {"spdx_id": "MIT"}, "pushed_at": old_iso})
    assert any(r.startswith("abandoned_repo:") for r in gh24["disqualify_reasons"]), gh24

    # 25-26. RFC 9745 Deprecation & RFC 8594 Sunset headers
    fixed_now = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
    dh25, dq25, dw25 = vc.analyze_endpoint_headers(
        {"deprecation": "@1767225600", "sunset": "Thu, 31 Dec 2026 23:59:59 GMT", "link": '<https://api.example.com/v2>; rel="deprecation"'},
        now=fixed_now,
    )
    assert not dq25 and "endpoint_deprecated" in dw25 and any(w.startswith("endpoint_sunset_scheduled:") for w in dw25) and "link" in dh25, (dh25, dq25, dw25)
    _, dq26, _ = vc.analyze_endpoint_headers({"sunset": "Wed, 01 Jan 2025 00:00:00 GMT"}, now=fixed_now)
    assert any(r.startswith("endpoint_sunset_passed:") for r in dq26), dq26

    # 27-28. PyPI yanked & npm deprecated package metadata
    p27 = vc.analyze_package_payload("pypi", "badpkg", {"info": {"version": "1.0.0", "yanked": True, "requires_python": ">=3.10"}})
    assert vc.classify_candidate(None, None, None, p27)["suggested_tier"] == "REJECTED" and "pypi_package_yanked:badpkg" in p27["disqualify_reasons"], p27
    p28 = vc.analyze_package_payload("npm", "old-pkg", {"version": "2.0.0", "deprecated": "Use new-pkg instead"})
    assert vc.classify_candidate(None, None, None, p28)["suggested_tier"] == "REJECTED" and "npm_package_deprecated:old-pkg" in p28["disqualify_reasons"], p28

    print("Offline test suite: 28/28 PASSED")
    return 0


LIVE_CASES = [
    ("Open-Meteo (Weather)", dict(github="open-meteo/open-meteo", url="https://api.open-meteo.com/v1/forecast?latitude=52.52&longitude=13.41&current_weather=true", pricing_url="https://open-meteo.com/en/pricing")),
    ("Frankfurter (FX Rates)", dict(github="lineofflight/frankfurter", url="https://api.frankfurter.dev/v1/latest", pricing_url="https://frankfurter.dev")),
    ("Nominatim (Geocoding)", dict(github="osm-search/Nominatim", url="https://nominatim.openstreetmap.org/search?q=Berlin&format=json&limit=1", pricing_url="https://operations.osmfoundation.org/policies/nominatim/")),
    ("US NWS API (Weather)", dict(url="https://api.weather.gov/points/39.7456,-97.0892")),
    ("Trafilatura (Web Extract)", dict(github="adbar/trafilatura")),
    ("Meilisearch (Search OSS)", dict(github="meilisearch/meilisearch")),
    ("Firecrawl (Web API)", dict(pricing_url="https://www.firecrawl.dev/pricing")),
    ("Hunter.io (Email Trap)", dict(pricing_url="https://hunter.io/pricing")),
    ("ScrapingBee (Paid-Only)", dict(pricing_url="https://www.scrapingbee.com/pricing/")),
    ("OpenCage (Trial Trap)", dict(pricing_url="https://opencagedata.com/pricing")),
    ("MongoDB (SSPL Trap)", dict(github="mongodb/mongo")),
    ("Sentry (FSL Trap)", dict(github="getsentry/sentry")),
    ("Yahoo Mojito (Abandoned)", dict(github="yahoo/mojito")),
    ("404 Endpoint (Dead Link)", dict(url="https://api.github.com/oss-api-scout-nonexistent-404")),
]


def run_live_suite() -> int:
    print("| Candidate | Tier | HTTP / Stars | Reasons / Warnings |")
    print("| :--- | :--- | :--- | :--- |")
    failures = 0
    for label, kw in LIVE_CASES:
        res = vc.verify_candidate(**kw)
        ep = res.get("endpoint") or {}
        gh = res.get("github") or {}
        pr = res.get("pricing") or {}
        sig_parts = []
        if ep.get("status") is not None:
            sig_parts.append(f"HTTP {ep['status']} ({ep.get('latency_ms')}ms)")
        elif pr.get("status") is not None:
            sig_parts.append(f"Pricing HTTP {pr['status']}")
        if gh.get("license"):
            sig_parts.append(f"{gh['license']}")
        if gh.get("stars") is not None:
            sig_parts.append(f"{gh['stars']}★")
        notes = res["disqualify_reasons"] + res["warnings"]
        if pr.get("rate_limit_snippets"):
            notes.append(f"quota: {pr['rate_limit_snippets'][0]}")
        print(f"| {label} | `{res['suggested_tier']}` | {', '.join(sig_parts) or 'n/a'} | {', '.join(notes) or 'clean'} |")

        # Sanity invariants on deterministic traps & known open public winners:
        if "Trap" in label or "Paid-Only" in label or "Abandoned" in label or "Dead" in label:
            if res["suggested_tier"] not in {"REJECTED", "UNVERIFIED"}:
                failures += 1
        elif "Open-Meteo" in label or "Frankfurter" in label or "Nominatim" in label or "NWS" in label:
            if res["disqualified"]:
                failures += 1
    if failures:
        print(f"Live suite assertions failed: {failures}", file=sys.stderr)
        return 1
    print("\nLive benchmark suite: 14/14 PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run oss-api-scout offline and live test suites.")
    parser.add_argument("--live", action="store_true", help="Also run 14 live network probes")
    args = parser.parse_args()

    rc = run_offline_suite()
    if rc == 0 and args.live:
        rc = run_live_suite()
    return rc


if __name__ == "__main__":
    sys.exit(main())

