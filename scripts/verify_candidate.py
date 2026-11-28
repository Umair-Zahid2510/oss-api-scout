#!/usr/bin/env python3
"""Live anti-paywall, endpoint reachability, and GitHub health gatekeeper."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import email.utils
import gzip
import html as html_lib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

MAX_HTML_BYTES = 524_288  # 512 KB covers large SSR pricing pages (e.g. 216 KB Hunter.io)
REQUEST_TIMEOUT = 10
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

NON_OSS_LICENSES = {
    "SSPL-1.0", "BUSL-1.1", "BSL-1.1", "ELV2",
    "FSL-1.1", "FSL-1.1-APACHE-2.0", "FSL-1.1-MIT", "RSALV2",
}
COPYLEFT_PREFIXES = ("AGPL", "GPL")

BILLING_WIDGET_RE = re.compile(
    r"<stripe-pricing-table|cdn\.paddle\.com|lemonsqueezy\.com/js",
    re.IGNORECASE,
)
CHALLENGE_TITLE_RE = re.compile(
    r"<title[^>]*>\s*(?:just a moment\.{0,3}|attention required|access denied|security check)",
    re.IGNORECASE,
)
CHALLENGE_BODY_RE = re.compile(
    r"cf-browser-verification|challenges\.cloudflare\.com/turnstile|"
    r"g-recaptcha|hcaptcha\.com/1/api\.js|enable javascript and cookies to continue",
    re.IGNORECASE,
)

BLOCK_STRIP_RE = re.compile(
    r"<!--.*?-->|<(script|style|svg|noscript)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
TAG_RE = re.compile(r"<[^>]+>")
EURO_THOUSANDS_RE = re.compile(
    r"\b(\d{1,3}(?:\.\d{3})+)(?=\s*(?:api\s+)?(?:calls?|requests?|credits?|queries|lookups?|searches|emails?)\b)",
    re.IGNORECASE,
)

CARD_REQUIRED_RE = re.compile(
    r"(?<!no\s)(?<!no\s\s)(?<!without\s)(?<!never\s)(?<!not\s)(?<!zero\s)"
    r"\b(?:credit|debit)?\s*card\s+(?:is\s+)?required\b",
    re.IGNORECASE,
)
NEGATED_CARD_RE = re.compile(
    r"\b(?:no|without|never|zero|not\s+any)\s+(?:a\s+)?(?:credit|debit)?\s*card\s+(?:is\s+)?required\b",
    re.IGNORECASE,
)
TRIAL_TRAP_RE = re.compile(
    r"\b(?:\d{1,2}[-\s]*day\s+(?:free\s+)?trial|free\s+\d{1,2}[-\s]*day\s+trial|"
    r"start\s+(?:your\s+)?free\s+trial|free\s+trial|free\s+while\s+testing|for\s+testing\s+only)\b",
    re.IGNORECASE,
)
NEGATED_TRIAL_RE = re.compile(
    r"\b(?:no|not\s+a|without\s+a|never\s+a)\s+free\s+trial\b",
    re.IGNORECASE,
)
FREE_TIER_SIGNAL_RE = re.compile(
    r"\b(?:free\s+(?:plan|tier|forever|account|access|edition)|open[-\s]?access|forever\s+free|always\s+free|start\s+for\s+free)\b"
    r"|[$€£]0(?:\.00)?\s*(?:/\s*|\s*per\s*)(?:mo|month|yr|year)",
    re.IGNORECASE,
)
TINY_CREDITS_PATTERNS = (
    re.compile(
        r"(?<![$€£.,\d])\b(\d[\d,]*)\s*(?:free\s+)?(?:credits?|searches|verifications|lookups)\s*(?:/|per\s+)(?:mo|month)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bcredits?\b[^.\n]{0,40}?(?<![$€£.,\d])\b(\d[\d,]*)\s*/\s*(?:mo|month)\b",
        re.IGNORECASE,
    ),
    re.compile(r"(?<![$€£.,\d])\b(\d[\d,]*)\s+free\s+credits?\b", re.IGNORECASE),
)
SALES_WALL_RE = re.compile(
    r"\b(?:contact\s+sales|book\s+a\s+demo|talk\s+to\s+sales|request\s+pricing)\b",
    re.IGNORECASE,
)
NON_COMMERCIAL_RE = re.compile(
    r"\b(?:for\s+non[-\s]?commercial\s+use|non[-\s]?commercial\s+use\s+only|not\s+for\s+commercial\s+use)\b",
    re.IGNORECASE,
)
NO_AUTH_RE = re.compile(
    r"\b(?:no\s+api\s+key(?:\s+required)?|no\s+auth(?:entication)?(?:\s+required)?|without\s+an?\s+api\s+key|open[-\s]?access)\b",
    re.IGNORECASE,
)
API_KEY_RE = re.compile(
    r"(?<!no\s)(?<!without\s)\b(?:api\s+key\s+required|get\s+(?:a|your)\s+free\s+api\s+key|requires\s+an?\s+api\s+key)\b",
    re.IGNORECASE,
)
PAID_PRICE_RE = re.compile(r"(?:[$€£]\s?\d+(?:[.,]\d+)?\s*(?:/\s*|\s*per\s*)(?:mo|month|year))", re.IGNORECASE)
RATE_LIMIT_RE = re.compile(
    r"\b\d[\d,]*\s*(?:api\s+)?(?:calls?|requests?|credits?|queries|lookups?|searches)\s*(?:/\s*|per\s+)"
    r"(?:sec(?:ond)?|min(?:ute)?|hr|hour|day|mo(?:nth)?|year)\b",
    re.IGNORECASE,
)


def _decode_body(raw: bytes, encoding: str) -> str:
    enc = (encoding or "").lower()
    try:
        if "gzip" in enc:
            raw = gzip.decompress(raw)
        elif "deflate" in enc:
            raw = zlib.decompress(raw)
    except Exception:
        pass
    return raw.decode("utf-8", errors="ignore")


def _http_fetch(url: str, method: str = "GET", headers: dict[str, str] | None = None, max_bytes: int = MAX_HTML_BYTES) -> dict:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate",
    }
    if headers:
        req_headers.update(headers)

    req = urllib.request.Request(url, method=method, headers=req_headers)
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            raw = b"" if method == "HEAD" else resp.read(max_bytes)
            elapsed_ms = int((time.monotonic() - start) * 1000)
            return {
                "ok": True,
                "status": resp.status,
                "final_url": resp.geturl(),
                "latency_ms": elapsed_ms,
                "headers": {k.lower(): v for k, v in resp.headers.items()},
                "body": _decode_body(raw, resp.headers.get("Content-Encoding", "")),
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        raw = exc.read(max_bytes) if exc.fp else b""
        return {
            "ok": False,
            "status": exc.code,
            "final_url": exc.geturl(),
            "latency_ms": elapsed_ms,
            "headers": {k.lower(): v for k, v in (exc.headers or {}).items()},
            "body": _decode_body(raw, (exc.headers or {}).get("Content-Encoding", "")),
            "error": f"HTTP {exc.code}",
        }
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return {
            "ok": False,
            "status": None,
            "final_url": url,
            "latency_ms": elapsed_ms,
            "headers": {},
            "body": "",
            "error": str(exc),
        }


def extract_visible_text(raw_html: str) -> tuple[str, bool]:
    """Strip scripts/styles/tags cleanly and normalize European thousands-dots."""
    has_billing_widget = bool(BILLING_WIDGET_RE.search(raw_html))
    stripped = BLOCK_STRIP_RE.sub(" ", raw_html)
    # Replace tags with spaces so hidden/visible toggle spans don't mash tokens together.
    text = TAG_RE.sub(" ", stripped)
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"([$€£])\s+(\d)", r"\1\2", text)
    text = EURO_THOUSANDS_RE.sub(lambda m: m.group(1).replace(".", ""), text)
    return text, has_billing_widget


def check_bot_challenge(status: int | None, raw_html: str, visible_text: str) -> bool:
    """Detect active Cloudflare/WAF/CAPTCHA gates without misflagging passive telemetry."""
    if CHALLENGE_TITLE_RE.search(raw_html):
        return True
    if status in (401, 403, 429, 503) and (len(visible_text) < 2000 or CHALLENGE_BODY_RE.search(raw_html)):
        return True
    if len(visible_text) < 600 and CHALLENGE_BODY_RE.search(raw_html):
        return True
    return False


def analyze_pricing_text(raw_html: str, status: int | None = 200) -> dict:
    """Scan pricing/docs HTML for paywall traps, quotas, and non-commercial clauses."""
    # ponytail: parses SSR HTML only; SPAs loading pricing purely via XHR require a browser check.
    visible_text, has_billing_widget = extract_visible_text(raw_html)
    if check_bot_challenge(status, raw_html, visible_text):
        return {
            "verification_incomplete": True,
            "incomplete_reason": "bot_or_waf_challenge",
            "disqualify_reasons": [],
            "warnings": ["pricing_page_blocked_by_waf"],
            "rate_limit_snippets": [],
            "no_auth_signals": False,
            "api_key_required": False,
            "paid_tiers_present": has_billing_widget,
            "non_commercial_only": False,
        }

    disqualify_reasons: list[str] = []
    warnings: list[str] = []

    no_auth = bool(NO_AUTH_RE.search(visible_text))
    api_key_req = bool(API_KEY_RE.search(visible_text))
    has_free_tier = bool(FREE_TIER_SIGNAL_RE.search(visible_text))
    paid_tiers = has_billing_widget or bool(PAID_PRICE_RE.search(visible_text))
    non_commercial = bool(NON_COMMERCIAL_RE.search(visible_text))

    if CARD_REQUIRED_RE.search(visible_text) and not NEGATED_CARD_RE.search(visible_text):
        disqualify_reasons.append("credit_card_required")

    if TRIAL_TRAP_RE.search(visible_text) and not (NEGATED_TRIAL_RE.search(visible_text) and has_free_tier):
        disqualify_reasons.append("free_trial_trap")

    credit_counts: list[int] = []
    for pat in TINY_CREDITS_PATTERNS:
        for match in pat.findall(visible_text):
            try:
                val = int(match.replace(",", ""))
                if val > 0:
                    credit_counts.append(val)
            except ValueError:
                continue
    if credit_counts and min(credit_counts) <= 500:
        disqualify_reasons.append(f"tiny_credit_cap:{min(credit_counts)}")

    rate_snippets: list[str] = []
    for m in RATE_LIMIT_RE.findall(visible_text):
        clean = re.sub(r"\s+", " ", m).strip()
        if clean not in rate_snippets:
            rate_snippets.append(clean)
        if len(rate_snippets) >= 6:
            break

    if paid_tiers and not no_auth and not has_free_tier and not disqualify_reasons:
        disqualify_reasons.append("paid_only_no_free_tier")

    if non_commercial:
        warnings.append("non_commercial_only")

    if SALES_WALL_RE.search(visible_text) and not rate_snippets and not no_auth and not has_free_tier:
        disqualify_reasons.append("enterprise_sales_wall")

    if status and status >= 400:
        disqualify_reasons.append(f"pricing_http_{status}")

    if (
        not disqualify_reasons
        and not paid_tiers
        and not no_auth
        and not api_key_req
        and not has_free_tier
        and not rate_snippets
        and len(visible_text) < 400
    ):
        return {
            "verification_incomplete": True,
            "incomplete_reason": "empty_or_client_rendered_page",
            "disqualify_reasons": [],
            "warnings": ["pricing_signals_missing_csr_likely"],
            "rate_limit_snippets": [],
            "no_auth_signals": False,
            "api_key_required": False,
            "has_free_tier": False,
            "paid_tiers_present": False,
            "non_commercial_only": False,
        }

    return {
        "verification_incomplete": False,
        "incomplete_reason": None,
        "disqualify_reasons": sorted(set(disqualify_reasons)),
        "warnings": sorted(set(warnings)),
        "rate_limit_snippets": rate_snippets,
        "no_auth_signals": no_auth,
        "api_key_required": api_key_req,
        "has_free_tier": has_free_tier,
        "paid_tiers_present": paid_tiers,
        "non_commercial_only": non_commercial,
    }


def _inspect_license_text(text: str) -> tuple[str, list[str], list[str]]:
    """Classify raw LICENSE text when GitHub returns NOASSERTION."""
    low = text.lower()
    if "enterprise edition" in low and ("business source license" in low or "elastic license" in low):
        if "mit" in low or "apache license" in low:
            return "MIT (Open-Core + EE)", [], ["open_core_ee_license"]
    if "server side public license" in low:
        return "SSPL-1.0", ["non_oss_license:SSPL-1.0"], []
    if "functional source license" in low:
        return "FSL-1.1", ["non_oss_license:FSL-1.1"], []
    if "business source license" in low:
        return "BUSL-1.1", ["non_oss_license:BUSL-1.1"], []
    if "elastic license" in low:
        return "ELv2", ["non_oss_license:ELv2"], []
    if "redis source available license" in low:
        return "RSALv2", ["non_oss_license:RSALv2"], []
    if "gnu affero general public license" in low:
        return "AGPL-3.0", [], ["copyleft_license:AGPL-3.0"]
    if "gnu general public license" in low:
        return "GPL-3.0", [], ["copyleft_license:GPL-3.0"]
    if "apache license" in low and "version 2.0" in low:
        return "Apache-2.0", [], []
    if "permission is hereby granted, free of charge" in low or "mit license" in low:
        return "MIT", [], []
    if "redistribution and use in source and binary forms" in low:
        return "BSD-3-Clause", [], []
    return "NOASSERTION", [], ["license_unverified"]


def analyze_github_payload(payload: dict) -> dict:
    """Evaluate GitHub repo metadata dict for license, activity, and archival status."""
    disqualify_reasons: list[str] = []
    warnings: list[str] = []

    archived = bool(payload.get("archived"))
    if archived:
        disqualify_reasons.append("repo_archived")

    desc = payload.get("description") or ""
    if re.search(r"\b(?:deprecated|unmaintained|no longer maintained|obsolete)\b", desc, re.IGNORECASE):
        disqualify_reasons.append("repo_deprecated")

    license_info = payload.get("license") or {}
    spdx = license_info.get("spdx_id") or "NONE"
    spdx_u = spdx.upper()
    if spdx_u in NON_OSS_LICENSES:
        disqualify_reasons.append(f"non_oss_license:{spdx}")
    elif any(spdx_u.startswith(p) for p in COPYLEFT_PREFIXES):
        warnings.append(f"copyleft_license:{spdx}")
    elif spdx_u in {"NONE", "NOASSERTION"}:
        warnings.append("license_unverified")

    days_since_push = None
    pushed_at = payload.get("pushed_at")
    if pushed_at:
        try:
            pushed_dt = dt.datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
            days_since_push = max(0, (dt.datetime.now(dt.timezone.utc) - pushed_dt).days)
            if days_since_push > 1460:
                disqualify_reasons.append(f"abandoned_repo:{days_since_push}d")
            elif days_since_push > 730:
                warnings.append(f"stale_repo:{days_since_push}d")
        except ValueError:
            pass

    return {
        "repo": payload.get("full_name"),
        "stars": payload.get("stargazers_count"),
        "license": spdx,
        "archived": archived,
        "days_since_push": days_since_push,
        "language": payload.get("language"),
        "disqualify_reasons": disqualify_reasons,
        "warnings": warnings,
    }


def _fetch_raw_license(repo_slug: str, headers: dict[str, str]) -> str | None:
    lic_resp = _http_fetch(f"https://api.github.com/repos/{repo_slug}/license", headers=headers, max_bytes=131_072)
    if lic_resp["ok"] and lic_resp["body"]:
        try:
            encoded = json.loads(lic_resp["body"]).get("content", "")
            if encoded:
                return base64.b64decode(encoded).decode("utf-8", errors="ignore")
        except Exception:
            pass
    for candidate in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
        raw_resp = _http_fetch(f"https://raw.githubusercontent.com/{repo_slug}/HEAD/{candidate}", max_bytes=131_072)
        if raw_resp["ok"] and raw_resp["body"]:
            return raw_resp["body"]
    return None


def check_github_repo(repo_slug: str) -> dict:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    resp = _http_fetch(f"https://api.github.com/repos/{repo_slug}", headers=headers, max_bytes=262_144)
    if resp["ok"] and resp["body"]:
        try:
            result = analyze_github_payload(json.loads(resp["body"]))
            if result.get("license") in {"NONE", "NOASSERTION"}:
                raw_lic = _fetch_raw_license(repo_slug, headers)
                if raw_lic:
                    spdx, extra_disq, extra_warn = _inspect_license_text(raw_lic)
                    result["license"] = spdx
                    result["warnings"] = [w for w in result["warnings"] if w != "license_unverified"]
                    result["disqualify_reasons"] = sorted(set(result["disqualify_reasons"] + extra_disq))
                    result["warnings"] = sorted(set(result["warnings"] + extra_warn))
            return result
        except json.JSONDecodeError:
            pass

    if resp["status"] == 404:
        return {"repo": repo_slug, "disqualify_reasons": ["repo_not_found"], "warnings": []}

    # Fallback on GitHub API 403 rate limit: check public HTML page.
    html_resp = _http_fetch(f"https://github.com/{repo_slug}", max_bytes=262_144)
    if html_resp["status"] == 404:
        return {"repo": repo_slug, "disqualify_reasons": ["repo_not_found"], "warnings": []}
    if not html_resp["ok"]:
        return {"repo": repo_slug, "disqualify_reasons": [], "warnings": ["github_api_rate_limited"]}

    archived = "This repository has been archived by the owner" in html_resp["body"]
    lic_match = re.search(r"([A-Z0-9.\-]+)\s+license", html_resp["body"])
    spdx = lic_match.group(1).upper() if lic_match else "UNVERIFIED"
    reasons = ["repo_archived"] if archived else []
    return {
        "repo": repo_slug,
        "license": spdx,
        "archived": archived,
        "disqualify_reasons": reasons,
        "warnings": ["github_api_rate_limited_html_fallback"],
    }


def _parse_http_or_unix_date(raw: str) -> dt.datetime | None:
    s = raw.strip()
    if s.startswith("@") and s[1:].isdigit():
        return dt.datetime.fromtimestamp(int(s[1:]), tz=dt.timezone.utc)
    try:
        parsed = email.utils.parsedate_to_datetime(s)
        return parsed.replace(tzinfo=dt.timezone.utc) if parsed.tzinfo is None else parsed.astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def analyze_endpoint_headers(headers: dict[str, str], now: dt.datetime | None = None) -> tuple[dict, list[str], list[str]]:
    """Detect RFC 9745 Deprecation, RFC 8594 Sunset, and migration Link headers."""
    now_dt = now or dt.datetime.now(dt.timezone.utc)
    dep_headers: dict[str, str] = {}
    disqualify: list[str] = []
    warnings: list[str] = []

    if "deprecation" in headers:
        dep_headers["deprecation"] = headers["deprecation"]
        warnings.append("endpoint_deprecated")

    if "sunset" in headers:
        raw_sunset = headers["sunset"]
        dep_headers["sunset"] = raw_sunset
        sunset_dt = _parse_http_or_unix_date(raw_sunset)
        if sunset_dt is not None and sunset_dt <= now_dt:
            disqualify.append(f"endpoint_sunset_passed:{raw_sunset}")
        else:
            warnings.append(f"endpoint_sunset_scheduled:{raw_sunset}")

    link = headers.get("link", "")
    if 'rel="deprecation"' in link or 'rel="sunset"' in link:
        dep_headers["link"] = link

    return dep_headers, disqualify, warnings


def check_endpoint(url: str) -> dict:
    resp = _http_fetch(url, method="HEAD", max_bytes=4096)
    if resp["status"] in (400, 405, 501) or not resp["ok"]:
        resp = _http_fetch(url, method="GET", headers={"Range": "bytes=0-32767"}, max_bytes=32_768)

    rl_headers = {
        k: v for k, v in resp["headers"].items()
        if "ratelimit" in k or k == "retry-after"
    }
    dep_headers, dep_disq, warnings = analyze_endpoint_headers(resp["headers"])
    disqualify = list(dep_disq)
    if resp["status"] is None or resp["status"] >= 400:
        disqualify.append(f"endpoint_unreachable:{resp['status'] or resp['error']}")

    return {
        "url": url,
        "final_url": resp["final_url"],
        "status": resp["status"],
        "latency_ms": resp["latency_ms"],
        "rate_limit_headers": rl_headers,
        "deprecation_headers": dep_headers,
        "disqualify_reasons": disqualify,
        "warnings": warnings,
    }


def analyze_package_payload(ecosystem: str, name: str, payload: dict) -> dict:
    """Inspect PyPI or npm registry JSON metadata for yanked/deprecated packages."""
    disqualify: list[str] = []
    warnings: list[str] = []
    version = None
    runtime_req = None

    if ecosystem == "pypi":
        info = payload.get("info") or {}
        version = info.get("version")
        runtime_req = info.get("requires_python")
        if info.get("yanked"):
            disqualify.append(f"pypi_package_yanked:{name}")
    elif ecosystem == "npm":
        version = payload.get("version")
        engines = payload.get("engines") or {}
        runtime_req = engines.get("node")
        if payload.get("deprecated"):
            disqualify.append(f"npm_package_deprecated:{name}")

    return {
        "ecosystem": ecosystem,
        "name": name,
        "version": version,
        "runtime_requirement": runtime_req,
        "disqualify_reasons": disqualify,
        "warnings": warnings,
    }


def check_package(ecosystem: str, name: str) -> dict:
    pkg = name.strip()
    if ecosystem == "pypi":
        url = f"https://pypi.org/pypi/{urllib.parse.quote(pkg, safe='')}/json"
    elif ecosystem == "npm":
        url = f"https://registry.npmjs.org/{urllib.parse.quote(pkg, safe='@/')}/latest"
    else:
        raise ValueError(f"Unsupported package ecosystem: {ecosystem}")

    resp = _http_fetch(url, method="GET", headers={"Accept": "application/json"}, max_bytes=131_072)
    if not resp["ok"]:
        return {
            "ecosystem": ecosystem,
            "name": pkg,
            "status": resp["status"],
            "disqualify_reasons": [f"{ecosystem}_package_unreachable:{resp['status'] or resp['error']}"],
            "warnings": [],
        }
    try:
        payload = json.loads(resp["body"])
    except json.JSONDecodeError:
        return {
            "ecosystem": ecosystem,
            "name": pkg,
            "status": resp["status"],
            "disqualify_reasons": [],
            "warnings": [f"{ecosystem}_metadata_parse_error"],
        }
    out = analyze_package_payload(ecosystem, pkg, payload)
    out["status"] = resp["status"]
    return out


def probe_specs(url: str) -> list[str]:
    """Probe common OpenAPI / Swagger / llms.txt discovery paths on the endpoint origin."""
    parsed = urllib.parse.urlparse(url)
    if not (parsed.scheme and parsed.netloc):
        return []
    origin = f"{parsed.scheme}://{parsed.netloc}"
    found: list[str] = []
    for path in ("/openapi.json", "/swagger.json", "/llms.txt"):
        candidate = origin + path
        resp = _http_fetch(candidate, method="HEAD", max_bytes=2048)
        if resp["status"] in (400, 405, 501):
            resp = _http_fetch(candidate, method="GET", headers={"Range": "bytes=0-1023"}, max_bytes=2048)
        if resp["status"] is not None and 200 <= resp["status"] < 300:
            found.append(candidate)
    return found


def _parse_github_slug(value: str | None) -> str | None:
    if not value:
        return None
    if "github.com/" in value:
        path = urllib.parse.urlparse(value).path.strip("/").split("/")
        if len(path) >= 2:
            return f"{path[0]}/{path[1].removesuffix('.git')}"
    if re.fullmatch(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", value.strip()):
        return value.strip()
    return None


def classify_candidate(
    endpoint: dict | None,
    pricing: dict | None,
    github: dict | None,
    package: dict | None = None,
) -> dict:
    """Combine endpoint, pricing, GitHub, and package signals into final Truth Taxonomy verdict."""
    disqualify: list[str] = []
    warnings: list[str] = []
    incomplete = bool(pricing and pricing.get("verification_incomplete"))

    for block in (endpoint, pricing, github, package):
        if block:
            disqualify.extend(block.get("disqualify_reasons", []))
            warnings.extend(block.get("warnings", []))

    disqualify = sorted(set(disqualify))
    warnings = sorted(set(warnings))
    disqualified = bool(disqualify)

    if disqualified:
        tier = "REJECTED"
    elif incomplete:
        tier = "UNVERIFIED"
    elif (github or package) and not endpoint and not pricing:
        tier = "OSS-SelfHosted"
    elif pricing:
        if pricing.get("no_auth_signals") and not pricing.get("api_key_required"):
            tier = "Public-NoAuth"
        elif pricing.get("api_key_required") or (
            pricing.get("paid_tiers_present") and pricing.get("has_free_tier") and not endpoint
        ):
            tier = "Free-Forever-Key"
        elif endpoint:
            tier = "Public-NoAuth"
        elif github or package:
            tier = "OSS-SelfHosted"
        elif pricing.get("has_free_tier") or pricing.get("rate_limit_snippets"):
            tier = "Free-Forever-Key"
        else:
            incomplete = True
            warnings = sorted(set(warnings + ["insufficient_verification_signals"]))
            tier = "UNVERIFIED"
    elif endpoint:
        tier = "Public-NoAuth"
    else:
        tier = "UNVERIFIED"

    return {
        "disqualified": disqualified,
        "verification_incomplete": incomplete,
        "suggested_tier": tier,
        "disqualify_reasons": disqualify,
        "warnings": warnings,
        "endpoint": endpoint,
        "pricing": pricing,
        "github": github,
        "package": package,
    }


def verify_candidate(
    url: str | None = None,
    pricing_url: str | None = None,
    github: str | None = None,
    pypi: str | None = None,
    npm: str | None = None,
    spec: bool = False,
) -> dict:
    slug = _parse_github_slug(github) or _parse_github_slug(url)
    ep_url = None if (url and _parse_github_slug(url) == slug and "api." not in url) else url

    ep_res = check_endpoint(ep_url) if ep_url else None
    if ep_res and spec and ep_url and not ep_res["disqualify_reasons"]:
        ep_res["spec_urls"] = probe_specs(ep_url)

    pr_res = None
    if pricing_url:
        p_resp = _http_fetch(pricing_url, method="GET", max_bytes=MAX_HTML_BYTES)
        pr_res = analyze_pricing_text(p_resp["body"], status=p_resp["status"])
        pr_res["url"] = pricing_url
        pr_res["status"] = p_resp["status"]
    gh_res = check_github_repo(slug) if slug else None
    pkg_res = check_package("pypi", pypi) if pypi else (check_package("npm", npm) if npm else None)

    return classify_candidate(ep_res, pr_res, gh_res, pkg_res)


def _self_test() -> None:
    # 1. Hunter-style >200KB SSR page with JSON-LD "0.00" bait, negated card, and 50 credits/month trap.
    padding = "<!-- pad -->" * 16_000  # ~192 KB padding before pricing table
    hunter_html = f"""
    <html><head>
      <script type="application/ld+json">{{"@type":"SoftwareApplication","offers":{{"price":"0.00"}}}}</script>
    </head><body>
      {padding}
      <div>Free — The easiest way to try</div>
      <div>No credit card required</div>
      <div>$49<span>$34</span> /month</div>
      <div>50 credits per month</div>
      <div>Credits — 50 /month vs 2,000 /month</div>
      <script>window.__CF$cv$params={{r:'abc'}};</script>
    </body></html>
    """
    hunter = analyze_pricing_text(hunter_html, status=200)
    verdict_h = classify_candidate(None, hunter, None)
    assert verdict_h["disqualified"] is True, verdict_h
    assert verdict_h["verification_incomplete"] is False, verdict_h
    assert "tiny_credit_cap:50" in verdict_h["disqualify_reasons"], verdict_h
    assert "credit_card_required" not in verdict_h["disqualify_reasons"], verdict_h
    assert verdict_h["suggested_tier"] == "REJECTED", verdict_h

    # 2. Open-Meteo-style HTML: European dot-thousands, <stripe-pricing-table>, non-commercial clause.
    om_html = """
    <html><body>
      <h1>Free / Open-Access</h1>
      <p>No API key required. The free API is for non-commercial use.</p>
      <table><tr><td>10.000 calls / day</td><td>300.000 calls / month</td></tr></table>
      <stripe-pricing-table pricing-table-id="prctbl_123"></stripe-pricing-table>
    </body></html>
    """
    om = analyze_pricing_text(om_html, status=200)
    verdict_om = classify_candidate({"url": "https://api.open-meteo.com", "status": 200, "disqualify_reasons": []}, om, None)
    assert verdict_om["disqualified"] is False, verdict_om
    assert "non_commercial_only" in verdict_om["warnings"], verdict_om
    assert om["paid_tiers_present"] is True, om
    assert "10000 calls / day" in om["rate_limit_snippets"], om
    assert verdict_om["suggested_tier"] == "Public-NoAuth", verdict_om

    # 3. Credit card + 14-day trial trap.
    trial_html = "<html><body><p>Credit card required to start your 14-day free trial.</p></body></html>"
    trial = analyze_pricing_text(trial_html, status=200)
    assert "credit_card_required" in trial["disqualify_reasons"], trial
    assert "free_trial_trap" in trial["disqualify_reasons"], trial

    # 4. Cloudflare active 403 challenge wall -> UNVERIFIED, never falsely clean.
    cf_html = "<html><head><title>Just a moment...</title></head><body><div id='cf-browser-verification'>Enable JavaScript and cookies to continue</div></body></html>"
    cf = analyze_pricing_text(cf_html, status=403)
    verdict_cf = classify_candidate(None, cf, None)
    assert verdict_cf["verification_incomplete"] is True, verdict_cf
    assert verdict_cf["suggested_tier"] == "UNVERIFIED", verdict_cf

    # 5. GitHub payloads: active MIT vs 5-year-old dormant vs AGPL vs SSPL.
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1800)).strftime("%Y-%m-%dT%H:%M:%SZ")
    gh_mit = analyze_github_payload({"full_name": "a/b", "license": {"spdx_id": "MIT"}, "pushed_at": now_iso})
    assert not gh_mit["disqualify_reasons"] and not gh_mit["warnings"], gh_mit
    gh_old = analyze_github_payload({"full_name": "a/old", "license": {"spdx_id": "MIT"}, "pushed_at": old_iso})
    assert any(r.startswith("abandoned_repo:") for r in gh_old["disqualify_reasons"]), gh_old
    gh_agpl = analyze_github_payload({"full_name": "a/agpl", "license": {"spdx_id": "AGPL-3.0-only"}, "pushed_at": now_iso})
    assert not gh_agpl["disqualify_reasons"] and "copyleft_license:AGPL-3.0-only" in gh_agpl["warnings"], gh_agpl
    gh_sspl = analyze_github_payload({"full_name": "a/sspl", "license": {"spdx_id": "SSPL-1.0"}, "pushed_at": now_iso})
    assert "non_oss_license:SSPL-1.0" in gh_sspl["disqualify_reasons"], gh_sspl

    print("verify_candidate self-test: OK")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify API/OSS candidates for paywalls, liveness, and health.")
    parser.add_argument("positional_url", nargs="?", help="Optional endpoint or GitHub repo URL")
    parser.add_argument("--url", help="API endpoint or docs URL to probe")
    parser.add_argument("--pricing-url", help="Pricing page URL to scan for paywall traps")
    parser.add_argument("--github", help="GitHub owner/repo or URL")
    parser.add_argument("--pypi", help="PyPI package name to check for yanked status & Python requirement")
    parser.add_argument("--npm", help="npm package name to check for deprecation & Node engine requirement")
    parser.add_argument("--spec", action="store_true", help="Probe /openapi.json, /swagger.json, and /llms.txt on endpoint origin")
    parser.add_argument("--self-test", action="store_true", help="Run offline assertions")
    args = parser.parse_args()

    if args.self_test:
        _self_test()
        return 0

    target_url = args.url or args.positional_url
    if not (target_url or args.pricing_url or args.github or args.pypi or args.npm):
        parser.error("Provide at least one of --url, --pricing-url, --github, --pypi, --npm, or --self-test")

    result = verify_candidate(
        url=target_url,
        pricing_url=args.pricing_url,
        github=args.github,
        pypi=args.pypi,
        npm=args.npm,
        spec=args.spec,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
