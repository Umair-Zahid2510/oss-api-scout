# Curated Open-Source & Public API Catalogs

Always pass any selected candidate through `scripts/verify_candidate.py` before recommending it—hosted endpoints change policies and GitHub repos go stale.

## Domain Quick Index

### Geocoding & Maps
| Candidate | Expected Tier | License / Terms | Known Caveats |
| :--- | :--- | :--- | :--- |
| **Nominatim** (`osm-search/Nominatim`) | `Public-NoAuth` / `OSS-SelfHosted` | GPL-2.0+ (ODbL data) | Public endpoint (`nominatim.openstreetmap.org`) caps at **1 req/sec**, requires custom `User-Agent`, no bulk/heavy commercial scraping; self-host for scale |
| **Photon** (`komoot/photon`) | `Public-NoAuth` / `OSS-SelfHosted` | Apache-2.0 | Built on OSM + OpenSearch/Elasticsearch; public demo endpoint is best-effort |
| **MapLibre GL** (`maplibre/maplibre-gl-js`) | `OSS-SelfHosted` | BSD-3-Clause | Client rendering library; pair with OpenFreeMap or self-hosted Protomaps (`pmtiles`) |
| **OpenRouteService** (`GIScience/openrouteservice`) | `OSS-SelfHosted` / `Free-Forever-Key` | MIT / GPL-3.0 | Hosted tier requires free key with daily quotas; self-host via Docker |

### Weather & Geo-IP
| Candidate | Expected Tier | License / Terms | Known Caveats |
| :--- | :--- | :--- | :--- |
| **Open-Meteo** (`open-meteo/open-meteo`) | `Public-NoAuth` / `OSS-SelfHosted` | Server `AGPL-3.0-only`, Data `CC BY 4.0` | Hosted `api.open-meteo.com` is **non-commercial only** (`10,000 calls/day`, `600/min`); commercial workloads must buy a plan or self-host |
| **NWS / NOAA API** (`api.weather.gov`) | `Public-NoAuth` | US Public Domain | US coverage only; requires `User-Agent` header |
| **GeoJS** (`geojs.io`) | `Public-NoAuth` | Free public service | Check live reachability; no SLA for high-volume prod |
| **DB-IP Lite / MaxMind GeoLite2** | `OSS-SelfHosted` | CC BY 4.0 (DB-IP Lite) | Local MMDB lookup beats any HTTP Geo-IP API for latency and zero rate limits |

### Domain, Email & Company Enrichment
| Candidate | Expected Tier | License / Terms | Known Caveats |
| :--- | :--- | :--- | :--- |
| **Protocol-native DNS + RDAP** (`iana.org/rdap`) | `Public-NoAuth` | Open IETF standards | Verify domain MX/SPF/DMARC and WHOIS/RDAP ownership directly without SaaS keys |
| **Reacher / Check-If-Email-Exists** (`reacherhq/check-if-email-exists`) | `OSS-SelfHosted` | AGPL-3.0 | Self-hosted SMTP/MX verifier (outbound port 25 required for SMTP probe) |
| **SEC EDGAR** (`data.sec.gov`) | `Public-NoAuth` | US Public Domain | Public US filings JSON; requires descriptive `User-Agent` and `<= 10 req/sec` |
| **GLEIF LEI API** (`api.gleif.org`) | `Public-NoAuth` | CC0 | Global Legal Entity Identifier lookup; verify current rate limits |

### Web Scraping & Content Extraction
| Candidate | Expected Tier | License / Terms | Known Caveats |
| :--- | :--- | :--- | :--- |
| **Trafilatura** (`adbar/trafilatura`) | `OSS-SelfHosted` | Apache-2.0 | Pure Python local main-text/metadata extractor—zero API cost |
| **Crawlee** (`apify/crawlee`) | `OSS-SelfHosted` | Apache-2.0 | Local Node.js/Python crawler framework; runs standalone without Apify Cloud |
| **Playwright** (`microsoft/playwright`) | `OSS-SelfHosted` | Apache-2.0 | Local headless browser for JS-heavy pages |

### Finance, FX & Reference Data
| Candidate | Expected Tier | License / Terms | Known Caveats |
| :--- | :--- | :--- | :--- |
| **Frankfurter** (`lineofflight/frankfurter`) | `Public-NoAuth` / `OSS-SelfHosted` | MIT | Daily ECB FX rates (`api.frankfurter.dev/v1/latest`), no key required, trivial to self-host |
| **REST Countries** (`apilayer/restcountries` / `restcountries.com`) | `Public-NoAuth` | MPL-2.0 | Country metadata; self-host or cache locally |
| **FRED API** (`fred.stlouisfed.org`) | `Free-Forever-Key` | US Gov / Free key | Requires free API key; check current rate limits |

### Search, Auth, Notifications & Media
| Candidate | Expected Tier | License / Terms | Known Caveats |
| :--- | :--- | :--- | :--- |
| **Meilisearch** (`meilisearch/meilisearch`) | `OSS-SelfHosted` | MIT | Single binary / Docker full-text & vector search |
| **Typesense** (`typesense/typesense`) | `OSS-SelfHosted` | GPL-3.0 | Fast typo-tolerant search; note GPL-3.0 for distribution |
| **PocketBase** (`pocketbase/pocketbase`) | `OSS-SelfHosted` | MIT | Single-file Go binary (SQLite + auth + realtime + files) |
| **ntfy** (`binwiederhier/ntfy`) | `Public-NoAuth` / `OSS-SelfHosted` | Apache-2.0 / GPL-2.0 | Simple HTTP PUT/POST push notifications |
| **whisper.cpp** (`ggml-org/whisper.cpp`) | `OSS-SelfHosted` | MIT | Local speech-to-text with zero per-minute transcription fees |

## Meta-Indexes (Verify Every Entry!)
Catalog lists frequently contain dead links or services that silently turned into paid teasers:
- `public-apis/public-apis` (community public API index — verify auth & liveness)
- `awesome-selfhosted/awesome-selfhosted` (self-hostable software — verify license & last commit)
- `ripienaar/free-for-dev` (developer SaaS free tiers — heavy `Freemium-Teaser` risk; always run `verify_candidate.py`)

