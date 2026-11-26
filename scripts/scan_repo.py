#!/usr/bin/env python3
"""Deterministic, zero-dependency repository profiler for oss-api-scout."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    "__pycache__",
    ".next",
    ".nuxt",
    "target",
    "vendor",
}

ENV_TEMPLATE_NAMES = {".env.example", ".env.sample", ".env.template"}

FRAMEWORK_MAP = {
    "fastapi": "fastapi",
    "flask": "flask",
    "django": "django",
    "litestar": "litestar",
    "next": "nextjs",
    "react": "react",
    "vue": "vue",
    "svelte": "svelte",
    "express": "express",
    "fastify": "fastify",
    "hono": "hono",
    "@nestjs/core": "nestjs",
    "github.com/gin-gonic/gin": "gin",
    "github.com/labstack/echo": "echo",
    "github.com/gofiber/fiber": "fiber",
    "axum": "axum",
    "actix-web": "actix-web",
    "laravel/framework": "laravel",
    "symfony/framework-bundle": "symfony",
}

HTTP_CLIENT_MAP = {
    "httpx": "httpx",
    "requests": "requests",
    "aiohttp": "aiohttp",
    "urllib3": "urllib3",
    "axios": "axios",
    "ky": "ky",
    "got": "got",
    "undici": "undici",
    "ofetch": "ofetch",
    "node-fetch": "node-fetch",
    "reqwest": "reqwest",
    "github.com/go-resty/resty": "resty",
    "guzzlehttp/guzzle": "guzzle",
}

PAID_SERVICES = {
    "stripe": "stripe",
    "twilio": "twilio",
    "sendgrid": "sendgrid",
    "@sendgrid/mail": "sendgrid",
    "mailgun": "mailgun",
    "resend": "resend",
    "postmark": "postmark",
    "hunter": "hunter",
    "zerobounce": "zerobounce",
    "clearbit": "clearbit",
    "apollo": "apollo",
    "@googlemaps/google-maps-services-js": "google_maps",
    "googlemaps": "google_maps",
    "mapbox": "mapbox",
    "@mapbox/mapbox-sdk": "mapbox",
    "algoliasearch": "algolia",
    "auth0": "auth0",
    "@clerk/nextjs": "clerk",
    "scrapingbee": "scrapingbee",
    "zenrows": "zenrows",
    "firecrawl": "firecrawl",
    "@mendable/firecrawl-js": "firecrawl",
    "apify-client": "apify",
    "google-search-results": "serpapi",
    "serpapi": "serpapi",
    "openai": "openai",
    "anthropic": "anthropic",
    "@anthropic-ai/sdk": "anthropic",
}

ENV_PAID_PREFIXES = {
    "STRIPE_": "stripe",
    "TWILIO_": "twilio",
    "SENDGRID_": "sendgrid",
    "MAILGUN_": "mailgun",
    "RESEND_": "resend",
    "POSTMARK_": "postmark",
    "HUNTER_": "hunter",
    "ZEROBOUNCE_": "zerobounce",
    "CLEARBIT_": "clearbit",
    "APOLLO_": "apollo",
    "GOOGLE_MAPS_": "google_maps",
    "MAPBOX_": "mapbox",
    "ALGOLIA_": "algolia",
    "AUTH0_": "auth0",
    "CLERK_": "clerk",
    "SCRAPINGBEE_": "scrapingbee",
    "ZENROWS_": "zenrows",
    "FIRECRAWL_": "firecrawl",
    "APIFY_": "apify",
    "SERPAPI_": "serpapi",
    "OPENAI_": "openai",
    "ANTHROPIC_": "anthropic",
}

BACKEND_FRAMEWORKS = {
    "fastapi", "flask", "django", "litestar", "express", "fastify",
    "hono", "nestjs", "gin", "echo", "fiber", "axum", "actix-web",
    "laravel", "symfony",
}

LOCKFILE_MANAGERS = {
    "uv.lock": "uv",
    "poetry.lock": "poetry",
    "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "yarn",
    "package-lock.json": "npm",
    "bun.lockb": "bun",
    "bun.lock": "bun",
}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _parse_pyproject(text: str) -> list[str]:
    # ponytail: lightweight TOML parser fallback for Python 3.9/3.10; uses stdlib tomllib when available.
    deps: list[str] = []
    try:
        import tomllib  # type: ignore[attr-defined]
        data = tomllib.loads(text)
        project = data.get("project", {})
        for raw in project.get("dependencies", []):
            deps.append(raw)
        for group in project.get("optional-dependencies", {}).values():
            deps.extend(group)
        poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
        deps.extend(poetry.keys())
        return deps
    except ImportError:
        pass
    except Exception:
        return []

    in_deps = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("dependencies") and "[" in stripped:
            in_deps = True
        if in_deps:
            deps.extend(re.findall(r'"([A-Za-z0-9_.\-]+)', stripped))
            if "]" in stripped:
                in_deps = False
        elif stripped.startswith("[tool.poetry.dependencies]"):
            in_deps = True
        elif stripped.startswith("[") and in_deps:
            in_deps = False
    return deps


def _normalize_pkg(raw: str) -> str:
    name = re.split(r"[<>=!~;\[\s@]+", raw.strip(), maxsplit=1)[0]
    return name.lower()


def _record_dep(pkg: str, source: str, frameworks: set[str], http_clients: set[str], paid: list[dict[str, str]]) -> None:
    if pkg in FRAMEWORK_MAP:
        frameworks.add(FRAMEWORK_MAP[pkg])
    if pkg in HTTP_CLIENT_MAP:
        http_clients.add(HTTP_CLIENT_MAP[pkg])
    if pkg in PAID_SERVICES:
        paid.append({"service": PAID_SERVICES[pkg], "source": source})


def scan_repo(root_path: Path) -> dict:
    """Profile languages, frameworks, HTTP clients, paid SDKs, and runtime constraints."""
    root = root_path.resolve()
    languages: set[str] = set()
    frameworks: set[str] = set()
    package_managers: set[str] = set()
    http_clients: set[str] = set()
    paid: list[dict[str, str]] = []
    env_keys: set[str] = set()
    docker = False
    serverless = False

    # ponytail: single-pass depth-4 walk; increase depth if monorepo nests manifests deeper.
    for dirpath, dirnames, filenames in os.walk(root):
        rel = Path(dirpath).relative_to(root)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if len(rel.parts) >= 4:
            dirnames[:] = []

        cur = Path(dirpath)
        for fname in filenames:
            fpath = cur / fname
            lower = fname.lower()

            if fname in LOCKFILE_MANAGERS:
                package_managers.add(LOCKFILE_MANAGERS[fname])
            if lower in {"dockerfile", "compose.yml", "compose.yaml"} or lower.startswith("docker-compose"):
                docker = True
            if lower in {
                "serverless.yml", "serverless.yaml", "vercel.json",
                "netlify.toml", "samconfig.toml", "wrangler.toml",
                "wrangler.json", "wrangler.jsonc",
            }:
                serverless = True
            if lower == "tsconfig.json":
                languages.add("typescript")

            if fname == "package.json":
                languages.add("javascript")
                package_managers.add("npm")
                try:
                    data = json.loads(_read_text(fpath) or "{}")
                except json.JSONDecodeError:
                    data = {}
                for section in ("dependencies", "devDependencies", "peerDependencies"):
                    for dep in (data.get(section) or {}).keys():
                        dep_l = dep.lower()
                        if dep_l == "typescript":
                            languages.add("typescript")
                        _record_dep(dep_l, fname, frameworks, http_clients, paid)

            elif fname == "pyproject.toml":
                languages.add("python")
                package_managers.add("pyproject")
                for raw in _parse_pyproject(_read_text(fpath)):
                    pkg = _normalize_pkg(raw)
                    if pkg:
                        _record_dep(pkg, fname, frameworks, http_clients, paid)

            elif lower.startswith("requirements") and lower.endswith(".txt"):
                languages.add("python")
                package_managers.add("pip")
                for line in _read_text(fpath).splitlines():
                    clean = line.split("#", 1)[0].strip()
                    if clean and not clean.startswith("-"):
                        pkg = _normalize_pkg(clean)
                        if pkg:
                            _record_dep(pkg, fname, frameworks, http_clients, paid)

            elif fname == "go.mod":
                languages.add("go")
                package_managers.add("go")
                for line in _read_text(fpath).splitlines():
                    cleaned = line.strip()
                    if cleaned.startswith("require "):
                        cleaned = cleaned[len("require "):].strip()
                    parts = cleaned.split()
                    if parts and "/" in parts[0] and not parts[0].startswith(("module", "go", "//")):
                        mod = parts[0].lower()
                        for key in list(FRAMEWORK_MAP) + list(HTTP_CLIENT_MAP):
                            if mod.startswith(key):
                                _record_dep(key, fname, frameworks, http_clients, paid)

            elif fname == "Cargo.toml":
                languages.add("rust")
                package_managers.add("cargo")
                for key in re.findall(r'^([A-Za-z0-9_\-]+)\s*=', _read_text(fpath), re.M):
                    _record_dep(key.lower(), fname, frameworks, http_clients, paid)

            elif fname == "composer.json":
                languages.add("php")
                package_managers.add("composer")
                try:
                    data = json.loads(_read_text(fpath) or "{}")
                except json.JSONDecodeError:
                    data = {}
                for section in ("require", "require-dev"):
                    for dep in (data.get(section) or {}).keys():
                        _record_dep(dep.lower(), fname, frameworks, http_clients, paid)

            elif lower in ENV_TEMPLATE_NAMES:
                # Security boundary: read only example templates and strip everything after '='.
                for line in _read_text(fpath).splitlines():
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#") or "=" not in stripped:
                        continue
                    key = stripped.split("=", 1)[0].removeprefix("export ").strip()
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                        env_keys.add(key)
                        for prefix, svc in ENV_PAID_PREFIXES.items():
                            if key.upper().startswith(prefix):
                                paid.append({"service": svc, "source": f"{fname}:{key}"})

    if not http_clients:
        if "python" in languages:
            http_clients.add("urllib.request (stdlib)")
        if "javascript" in languages or "typescript" in languages:
            http_clients.add("fetch (built-in)")
        if "go" in languages:
            http_clients.add("net/http (stdlib)")

    dedup_paid: list[dict[str, str]] = []
    seen_paid: set[tuple[str, str]] = set()
    for item in paid:
        pair = (item["service"], item["source"])
        if pair not in seen_paid:
            seen_paid.add(pair)
            dedup_paid.append(item)

    frontend_only = bool(
        (frameworks & {"react", "vue", "svelte"})
        and not (frameworks & BACKEND_FRAMEWORKS)
        and not (languages & {"python", "go", "rust", "php"})
    )

    return {
        "root": str(root),
        "languages": sorted(languages),
        "frameworks": sorted(frameworks),
        "package_managers": sorted(package_managers),
        "http_clients": sorted(http_clients),
        "paid_services_detected": dedup_paid,
        "env_keys_expected": sorted(env_keys),
        "runtime": {
            "docker": docker,
            "serverless": serverless,
            "frontend_only": frontend_only,
        },
    }


def _self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "pyproject.toml").write_text(
            '[project]\ndependencies = ["fastapi>=0.110", "httpx", "stripe"]\n',
            encoding="utf-8",
        )
        (root / "uv.lock").write_text("", encoding="utf-8")
        (root / "package.json").write_text(
            json.dumps({"dependencies": {"next": "15.0.0", "axios": "^1.7.0"}}),
            encoding="utf-8",
        )
        (root / "Dockerfile").write_text("FROM python:3.12-slim\n", encoding="utf-8")
        (root / ".env").write_text("LEAKED_KEY=top_secret_val\n", encoding="utf-8")
        (root / ".env.example").write_text(
            "HUNTER_API_KEY=real_looking_secret_123\nDATABASE_URL=postgres://localhost/db\n",
            encoding="utf-8",
        )

        result = scan_repo(root)
        dumped = json.dumps(result)
        assert "python" in result["languages"] and "javascript" in result["languages"], result
        assert "fastapi" in result["frameworks"] and "nextjs" in result["frameworks"], result
        assert "httpx" in result["http_clients"] and "axios" in result["http_clients"], result
        assert result["runtime"]["docker"] is True and result["runtime"]["frontend_only"] is False, result
        assert "HUNTER_API_KEY" in result["env_keys_expected"], result
        assert any(p["service"] == "hunter" for p in result["paid_services_detected"]), result
        assert any(p["service"] == "stripe" for p in result["paid_services_detected"]), result
        assert "LEAKED_KEY" not in dumped, "Secret .env file must never be read"
        assert "top_secret_val" not in dumped and "real_looking_secret_123" not in dumped, "Values leaked"

    # Second synthetic check: single-line go.mod + compose.yaml + wrangler.toml, and React-only frontend.
    with tempfile.TemporaryDirectory() as tmp2:
        r2 = Path(tmp2)
        (r2 / "go.mod").write_text("module ex\ngo 1.22\nrequire github.com/gin-gonic/gin v1.10.0\n", encoding="utf-8")
        (r2 / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
        (r2 / "wrangler.toml").write_text('name = "worker"\n', encoding="utf-8")
        res2 = scan_repo(r2)
        assert "gin" in res2["frameworks"] and res2["runtime"]["docker"] and res2["runtime"]["serverless"], res2

    with tempfile.TemporaryDirectory() as tmp3:
        r3 = Path(tmp3)
        (r3 / "package.json").write_text(json.dumps({"dependencies": {"react": "19.0.0"}}), encoding="utf-8")
        res3 = scan_repo(r3)
        assert res3["runtime"]["frontend_only"] is True and "fetch (built-in)" in res3["http_clients"], res3
    print("scan_repo self-test: OK")


def main() -> int:
    parser = argparse.ArgumentParser(description="Profile repository stack and integrations.")
    parser.add_argument("path", nargs="?", default=".", help="Workspace root to scan")
    parser.add_argument("--self-test", action="store_true", help="Run offline assertions")
    args = parser.parse_args()

    if args.self_test:
        _self_test()
        return 0

    target = Path(args.path)
    if not target.exists():
        print(json.dumps({"error": f"Path not found: {target}"}))
        return 1

    print(json.dumps(scan_repo(target), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

