# LLM Overview — networth
- **Repository Visibility:** Public (free access)
- **Repository URL:** [https://github.com/Khamel83/networth](https://github.com/Khamel83/networth) (External LLMs can view full source code and history at this URL)
- **Assigned Tier:** standard
- **Update Cadence:** Auto-updated (daily cron)

## What This Repo Is
East Side LA women's tennis ladder with monthly pairings, automated reminders, and games-won ranking.

## Why It Exists
This repo exists to package the project's main workflow into a reusable code or operations surface.

## Source of Truth
- Canonical files are repo-local docs such as README, AGENTS, CLAUDE, and docs/ when present.
- This overview is generated from local evidence and should be treated as a compressed briefing, not the sole authority.
- Highest-signal local docs discovered: `README.md`, `CLAUDE.md`, `AGENTS.md`, `LLM-OVERVIEW.md`

## Current State
*Status: 🟢 active from local git history*

**Active work:**
- f9bdf61 chore: bootstrap LLM-OVERVIEW files 2026-05-10
- 0cd652b fix: clear_period clears email_log FK + automation_runs lock before deleting
- 64d5c70 feat: add dry_run mode to pairings API for human preview before sending
- 6f7be7f feat: add clear_period action to pairings API for admin rematch
- 7360903 fix: check matches table for repeat prevention, not just match_assignments
- b6c4ded fix: handle 409 in health-check recovery loop

**Known issues:**
- No known issue found in recent commit subjects or local TODO/BLOCKERS docs.

**Recent changes (7 days):**
- `722a4bf Merge remote-tracking branch 'origin/master'`
- `c63dd36 chore: untrack vendored venv directory`

## Architecture Surface
- Stack marker: Vercel deployment
- Top-level entry: `AGENTS.md`
- Top-level entry: `api/`
- Top-level entry: `BUGFIX-match-history-unknown.md`
- Top-level entry: `BUGFIX-once-and-for-all.md`
- Top-level entry: `CLAUDE.md`
- Top-level entry: `content/`
- Top-level entry: `CONTENT_LOCATIONS.md`

## Key Commands
- `git status --short`
- `git log --oneline -5`

## Interfaces and Dependencies
- **Runs on:** Not declared in local repo evidence.
- **Calls out to:** See repo docs and config files.
- **Called by:** Not declared in local repo evidence.
- **Env vars required:** `ADMIN_EMAIL`, `CRON_SECRET`, `SITE_URL`, `SMTP_PASSWORD`, `SUPABASE_ANON_KEY`, `SUPABASE_URL`

## Important Docs
| File | What It Does |
|---|---|
| `README.md` | Local project documentation |
| `CLAUDE.md` | Local project documentation |
| `AGENTS.md` | Local project documentation |
| `docs/LLM-OVERVIEW.md` | Local project documentation |

## Critical Rules
- Preserve repo-local instructions in `AGENTS.md`, `CLAUDE.md`, or README when present.
- Do not infer behavior from the repository name alone; verify against local docs and source.

## Open Questions / What To Critique
- Are the architecture boundaries obvious from the current docs and top-level structure?
- Are the key commands and entry points sufficient for a new contributor or another model to get traction quickly?
- Are there missing interface, API, job, or service surfaces that should be named explicitly here?

## What To Change Next
- Tighten any vague architecture or dependency descriptions that still require repo spelunking.
- Promote the most important missing operational or API docs into explicit source-of-truth files.

## Gotchas
- Tiering changes depth, not section shape.
- This file is a briefing artifact, not the only source of truth.

## Generation Notes
- Generated from local evidence only: git history, top-level structure, candidate docs, and env examples.
- Some descriptions are inference; verify against source-of-truth docs before making exact claims.
