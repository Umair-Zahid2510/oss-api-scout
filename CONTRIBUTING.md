# Contributing to oss-api-scout

1. **Zero-dependency rule**: All scripts in `scripts/` must use **Python 3.9+ standard library only** (`from __future__ import annotations`, no `pip` dependencies).
2. **Test before PR**:
   ```bash
   python scripts/scan_repo.py --self-test
   python scripts/verify_candidate.py --self-test
   python scripts/test_suite.py
   python scripts/test_suite.py --live
   ```
3. **Catalog additions**: Any entry added to `references/curated_catalogs.md` must include a live `python scripts/verify_candidate.py` check confirming license, reachability, and free-tier terms.

