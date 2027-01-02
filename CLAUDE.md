# Net Worth Tennis

Women's tennis ladder on LA's East Side: monthly pairings, standings by games won. Live at www.networthtennis.com. Static pages and Python functions on Vercel, database on Supabase, email through Resend. `README.md` explains the system, `RUNBOOK.md` how to run it, `CONTEXT.md` the words and decisions.

## Hard rules

**Email safety.** `EMAIL_DELIVERY_MODE` defaults to `disabled`. No test, deployment check, workflow, or operator action may use live delivery without a separate explicit approval. Never use a workflow replay or a test email as deployment verification.

**Pairings reliability (non-negotiable).** A month with no pairings, no match emails, or a green workflow that hides either is an unacceptable production incident.
- Select the scheduled action from `github.event.schedule`, never from the runner's clock. In September 2026 a clock check ran the wrong job twice, and the month had no pairings.
- A pairing run needs live delivery, a positive pairing count, and confirmed match emails equal to the created assignments. Anything else fails loudly and needs reconciliation. Other emails never prove that match emails went out.
- The only exception is an exact month in `PAUSED_PERIODS` (`api/league_calendar.py`), added on an organizer's explicit decision.

**Public information only** (owner, January 2, 2027). This repository stays public. Never commit secrets, member names, member contact details or anything personal about the owner, the organizers or members, even encrypted, and never add a backup that writes data to the repository. This covers code, documents, tests, commit messages, issues and pull requests. `.gitleaks.toml` enforces it on every pull request for keys, email addresses, phone numbers and data files; GitHub refuses a merge when that check (`scan`) fails. It cannot recognize a name: check names yourself. Use `name@example.net` and `(555) 555-5555` in tests. Secrets live in Vercel, GitHub secrets and the vault. Member data lives in Supabase.

**Member data needs sign-in** (owner, December 28, 2026). Standings, scores and profiles are for signed-in members. Contact details go only to the opponent and organizers. `tests/test_members_only.py` and the daily health check enforce this.

**Do not**
- store plain-text passwords
- add complex features without asking; keep it simple for the players
- change the ranking formula: games won, period
- pass 12 Vercel functions (now 11; CI counts files with `class handler`)
- DELETE from `players`; removal sets `is_active = false`

## Database

Agents apply migrations and data fixes themselves; never hand SQL to the owner. Project `kqhvmcbbquejzbsfkdjs`. The vault's `SUPABASE_URL` points at a different, inactive project: do not use it. Commands and applied migrations: `RUNBOOK.md`, "Database Access".

## Code map

| File | Job |
|---|---|
| `api/pairings.py`, `matching.py`, `ratings.py` | Pairing run, solver, ratings from results |
| `api/email.py`, `membership_emails.py` | Resend sender, templates, scheduled sends |
| `api/email_delivery.py`, `email_policy.py` | Delivery ledger; delivery mode and cron-protected actions |
| `api/league_calendar.py` | Month dates, paused months, one-time dates |
| `api/membership.py`, `membership_rules.py`, `membership_store.py` | Memberships, payments, opt-in |
| `api/missed_jobs.py`, `watchdog.py`, `reliability.py` | Evening backup, morning check, job locks |
| `api/system.py` | Health, issue reports, Vercel Cron entry points |
| `api/admin.py`, `auth.py`, `join.py`, `matches.py`, `players.py`, `profile.py`, `upload.py` | One endpoint each |
| `api/supabase_http.py` | Small Supabase REST client |
| `public/css/base.css` | Colors, fonts and styles every page shares |
| `public/profiles.html`, `public/profile.html` | The member list; one member |

A page's own `<style>` holds only what is special to it. CI does the full test run: `python -m pytest -q`.

## Rules in the code

**Memberships** (`api/membership_rules.py`)
- $50/year; write "$50/year", never "12 months". A year from the start date, then to the last day of that month. `memberships.expires_on` is the last active day.
- Honor system (organizers): "I paid" or the Venmo tap activates at once. Organizers check Venmo later. Always use the database functions `record_membership_payment` and `reject_membership_payment`.
- Renewal opens 45 days before the end. Emails go 31, 7 and 0 days before, and once after.
- Matches are opt-in by month (`match_participation`; no row means not playing). Pairings use only members who are active and opted in when pairings run.
- Old social accounts keep `membership_tier = 'social_butterfly'` and are never matched until they pay or an organizer sets dates. `admin` is for organizers who do not play.
- `has_paid`, `reported_paid` and `unavailable_until` are old columns the code does not read.

**Standings.** `players.total_games` and `matches_played` are the current season. `start_season(year)` archives them. A match counts in the year of its month. `is_admin` gives dashboard access and does not remove anyone from the standings.

**Scores.** Any real score from 0 to 7 per set is accepted, also when a match was cut short (owner, November 3, 2026). Inserting a match adds the games and closes the pairing by trigger. Edits and deletes go only through `admin_update_match_score` and `admin_delete_match_score`, one transaction each, with no REST fallback. To move a score to another month, delete it and enter it on the right pairing.

**Email.** Every message is claimed in `email_delivery_log` before it is sent, with one stable key per batch. `accepted` means Resend took it. `unknown` and `failed` are repaired only by reconciliation with the same key. Welcome and reset mail also needs `PUBLIC_TRANSACTIONAL_EMAILS=enabled`. The signup notice, renewal notice and monthly report go only to `ORGANIZER_EMAILS`; watchdog alerts go only to `ADMIN_EMAIL`. GitHub workflows never send alerts.

## Lessons that still bite

- A failed query looks like an empty one. Check `result.error` after every `.execute()`.
- "Nothing left to do" is not proof that something was done. Success needs a record.
- For columns that can be NULL, use `p.get('rank') or 999`, not `p.get('rank', 999)`. In JavaScript `null < 99` is true. Rank is the position in the list.
- `match_assignments` has `assigned_at`, not `created_at`. A wrong column in `.order()` once turned off the repeat-pairing check.
- In shell dates use `%-d`: `"01" = "1"` is false.
- Never stop a bulk send at the first failure. Collect the errors and continue.
- Return the same key names for the same data from every endpoint.
- Lowercase emails before you store or compare them.
- After login, set the variables and update the page. A reload can race localStorage and loop.
- Never put member names into inline `onclick` code. Use data attributes and one listener.
- Keep the maximum-weight solver. A greedy shortcut brought back repeat pairings.
- Functions stop at 60 seconds.
- Test addresses use `@example.net`; the player filter rejects `@test.`.
