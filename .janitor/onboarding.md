# Project Status
Active web app with ~200 events logged and no active blockers. However, technical debt is accumulating: test gaps, code smells in core modules, stale documentation, and knowledge concentration risk require attention.

# Active Blockers
None detected (0 blockers in event log).

# Recent Activity
Most recent work focused on pairings: `tests/test_pairings.py` was edited, and `api/pairings.py` has the highest session count (31 sessions). The CI workflow `.github/workflows/biweekly-emails.yml` also saw significant activity (12 sessions). No recent decisions, blockers, or discoveries were recorded.

# Attention Items
- **Test gap**: `api/supabase_http.py` (12 dependencies) has no test coverage – critical risk.
- **Knowledge risk**: Sole contributor ("Test User") for `.github/workflows/daily-health-check.yml` (12 edits), `api/system.py` (9 edits), and `.github/workflows/tests.yml` (7 edits) – bus factor high.
- **Code smells**: `api/email.py` (940 lines), `api/pairings.py` (939 lines), `tests/test_api.py` (687 lines); fat functions: `do_POST` in email.py (327 lines), pairings.py (319 lines), auth.py (211 lines).
- **Documentation staleness**: 5 files stale for 152 days (`.beads/README.md`, `.beads/config.yaml`, `.beads/metadata.json`, `.github/workflows/backup.yml`, `.sops.yaml`). 42 of 48 documents are orphaned.

# Recommended Next Steps
1. **Write tests for `api/supabase_http.py`** – it has the highest dependency count (12) and zero coverage.
2. **Refactor large files**: split `api/email.py` and `api/pairings.py` (each ~940 lines) and extract their `do_POST` methods (327 and 319 lines) into smaller functions.
3. **Reduce knowledge bus factor**: document or pair on `.github/workflows/daily-health-check.yml`, `api/system.py`, and `.github/workflows/tests.yml`.
4. **Refresh stale documentation** – start with the 5/5 outdated files in `.beads/` and `.sops.yaml`.
5. **Clean up orphaned documentation** (42 orphaned files in `.claude/` and other directories).