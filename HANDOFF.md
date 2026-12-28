## 2027 memberships released — December 25, 2026

Ashley approved on December 25, 2026, 4:04 PM PT, through the owner. The release has $50/year memberships (since December 27 they run to the end of the month, see CONTEXT.md), one-tap Venmo renewal, monthly opt-in, renewal emails, annual standings, admin tools and the CSV report. It removes the January hold and the temporary draft page.

Production: migration 09 (December 23) and migration 10 (December 25; 54 members: 52 with dates, the 2 social members without, none to review). Rehearsed first in a rolled-back transaction. No email was sent and no workflow was run by hand.

December 27, 2026: $50/year wording and month-end memberships are live (PR #113, migration 11). 30 members end January 31, 2027; their first renewal email is December 31. Do not re-run migration 10.

Renewal emails are split since December 27 (PR #116): last-day notices at 9 AM PST, all others between 4 and 5 PM PST, after Resend's 100-a-day limit resets. On December 31 expect the invitations in the morning and 30 renewals after 4 PM.

The organizers sent their announcement on December 28, 2026 (owner's report). Read from production that day, about 2:50 PM PT: 52 active memberships, 28 of them ending January 31, 2 renewals paid through the dashboard, 4 members in for January.

Late invitation: the gate skipped the December 31 invitation if GitHub started it after midnight PT (the December 1 runs started about 21 hours late). An invitation now uses the day its cron was due. The final reminder still skips when late, because opt-in has closed by then; the watchdog reports it.

Next checks: December 31, automatic invitations and renewal emails. January 3, final reminder. January 4, pairings: match emails must equal pairings. The watchdog emails the owner if one of these does not run. To go back: RUNBOOK, "2027 Memberships: Release Order".

## Organizer report recovery — December 3, 2026

The report workflow runs at 17:17 UTC on the 2nd (9:17 AM PST, 10:17 AM PDT); GitHub schedules ignore a `timezone` key, so it was removed (December 18, 2026). The Vercel watchdog can submit a report on days 3–9 if there is no job or delivery record. Both paths use the same database lock and report endpoint. The watchdog checks that Resend accepted both emails. It leaves partial or uncertain delivery for review. Automatic recovery excludes November 2026 and skips reports for paused months.

Source branch `fix/monthly-report-watchdog`. The targeted watchdog test file passed with fake delivery, including 60 invocations in one simulated hour and one batch request. No workflow was dispatched and no email was sent. Verify the PR checks and trusted review, then confirm the Vercel deployment and read-only site status. For the next natural report, use `gh run list -w monthly-report.yml --event schedule`. If recovery runs, verify both accepted delivery records and one hour of Resend request analytics. Reused `.worktrees/claude` for isolation. Keep the worktree for future tasks.

## November organizer report missed its December 2 schedule — December 3, 2026

GitHub shows Monthly League Report as active. Its [keep-alive run](https://github.com/Khamel83/networth/actions/runs/46860804676) confirmed the enable call at 2:24 AM PT on December 2, before the 9:00 AM PT schedule. At 9:00 AM PT on December 3, the report workflow API showed zero runs since December 2. The production database had zero `automation_runs` rows and zero `email_delivery_log` rows for `send_monthly_report` and `November 2026`. The site's read-only email status returned live delivery and listed December as the only paused period. GitHub gave no reason for the missing start.

Omar requested a diagnosis only, with no email. No workflow was dispatched. Nothing is in flight. To check for a late run, use `gh run list -w monthly-report.yml --event schedule`.

## November 27 run sends nothing to the league — November 25, 2026
Request: the owner said the November 27 run must send nothing to the league. That run asks members about December, which is paused. The existing workflow gate already skips it; I ran the real gate script locally with fake dates and it skips November 27, November 30, December 1 and December 15, and still runs December 27, December 31 and January 1. Gaps found: the gate treated a site reply without the paused list as "nothing paused" and would have emailed, the site itself had no refusal, and the date math had never run on the current `ubuntu-latest` image. Source (branch `claude/project-thread-mrfoyt`): the gate now fails when the list is missing; `POST /api/email` answers `outcome: paused` with nothing sent for availability emails about a paused month and mid-month reminders in one, and for a `reconcile_email_delivery` of any of those (a reconcile resends the original email); `tests/test_workflows.py` runs the gate script for each pause date, and `tests/test_paused_month_guard.py` covers the site check; a contract test feeds the gate's own output into the site check (277 tests pass). No email was sent and no workflow was dispatched. Merged as PR [#66](https://github.com/Khamel83/networth/pull/66) (`7ee5e39`) by `khamel-oci-pr-reviewer[bot]` at 19:24:03 UTC, after its [pass review](https://github.com/Khamel83/networth/pull/66#pullrequestreview-6063642384) (19:23:11 UTC) on commit `9e891c0`, the PR head when merged. Read from the GitHub API at about 19:40 UTC: the Vercel commit status for `7ee5e39` is `success` (19:25:09 UTC, [deployment](https://vercel.com/khamel83s-projects/networth/7xAYxtAyGYyuXcvckALNn5VT4zrS)), and all seven jobs of [`Automated Tests` run 45684824483](https://github.com/Khamel83/networth/actions/runs/45684824483) on `7ee5e39` succeeded. The live site was not read from the cloud session (its proxy refuses the domain). Not yet: the November 27 scheduled run's skip notice. Next check: after the run (scheduled 17:00 UTC, often hours late), its job summary should say "League paused for December 2026; skipped monthly_availability" and its raw gate log should show the notice "December 2026 is paused; skipping monthly_availability."
## ONE_SHOT cleanup — November 15, 2026
Branch `chore/remove-oneshot` removes the archived ONE_SHOT skill copies, `.claude/agents` scaffold, `/vision` command, the ONE_SHOT v14 contract in `AGENTS.md` and two heartbeat comments in `CLAUDE.md`. The pairings reliability rule and janitor-managed blocks stay. No app code changed.
## Admin can delete a score — November 3, 2026
Request: an organizer entered a score in November that belongs in October and could only edit it. Source: `delete_score` admin action and a Delete Score button in the Edit Score window (commit `20441fc`); tests pass (225). Deployed: Vercel status success, live `/admin` serves the button. Database: `migrations/08_admin_delete_match_score.sql` applied to project `kqhvmcbbquejzbsfkdjs` and the function confirmed in `pg_proc`. Data fix done in one transaction: the Aliya Kamalova / Annie Pham 7-5, 5-1 score moved from November 2026 to October 2026; their totals are unchanged (18 games / 2 matches and 32 / 3) and the October pairing is completed. Also fixed: a "match not found" database error was reported as a missing migration (503) on edit; now 404. Not yet observed: an admin clicking Delete Score in the browser. How to reach the database for migrations is in `RUNBOOK.md` and `CLAUDE.md`; the vault's default Supabase ref is the wrong project.
## Early-ended scores accepted — November 3, 2026
Cause: a member could not log 7-5, 5-1 because the court reservation ended. Players were rejected for any set not finished 6-0 to 6-4, 7-5 or 6-6 (`api/ratings.py`), while admins could enter it. Owner decision: any real score is accepted; only a number outside 0-7 or a blank 0-0, 0-0 is rejected. An unfinished set saves, counts in the standings and ratings, and shows the player a friendly notice. The dashboard also warns while typing. Source: tests pass (222), no pairing, email or ranking-formula change. Deployed: commit `8cb6f6e` on `master`; the Vercel status for that commit is success, CI `Automated Tests` passed, `GET /api/system` reports healthy, and production `/dashboard` serves the new unfinished-set hint. Not yet observed: a real member submitting an early-ended score (I did not submit a test score, because it would write a real match). Next check: when a member next logs a cut-short match, confirm it saves and shows the notice. The October score for that pair was not entered by me; Ashley is logging it from `/admin`.

## Dashboard fixes and private copy — November 2, 2026
The dashboard now links admins to `/admin` and names the opponent in the score boxes (PR #60). A cleaner private copy is in `Khamel83/networth2`; it is not deployed and is not connected to this site or its database. Other fixes wait for a swap decision, not before the January 1 check.
## December 2026 league pause — November 2, 2026

November automation evidence: the October 31 final reminder reported 51 accepted. Run `41349485297` on November 1 created 17 pairings with 17 match emails accepted, and run `41360828765` read back 17 assignments, each with a match email ID.

Decision: organizers want no December matches and a restart in January. `PAUSED_PERIODS` in `api/league_calendar.py` holds December 2026; `RUNBOOK.md` has the date table. Source: PR [#43](https://github.com/Khamel83/networth/pull/43), merge `5a4e6a7`. Runtime: production `GET /api/email` returned the paused month on November 2, 2026. Downstream effect is unverified: no scheduled run has skipped yet. Next check: the November 27 run. No email was sent and no workflow was dispatched.

Organizer skip: an organizer who sits out now gets an email. The turn now passes back and forth instead of following the calendar month (owner decision, November 2, 2026). It starts from Ashley sitting out November 2026, so Natalie is next, in January 2027 if the count is odd. A month where only one organizer was paired counts as the other sitting out, even after a voluntary pause. Source and tests only until the first odd month after this change; no email was sent.

Stale records closed the same day: PRs #28, #29 and #39 are merged, issues #34 and #35 are closed, and scheduled November pairings matched 17 emails to 17 assignments.

Public repo cleanup, November 2, 2026: the owner asked for history to be scrubbed. `master` was rewritten with `git-filter-repo` and force-pushed; the file tree stayed identical. Removed: member spreadsheet and data files, databases, `.env.vercel`, `docs/sessions`, committed virtualenv and bytecode. Redacted everywhere: 84 emails, 42 phones, 22 full names, 3 credentials. Correction, December 18, 2026: the redaction covered history, not every current file. The two organizer emails remain in `api/pairings.py` and `api/email.py` (live code), and `serve.py` local-dev samples hold sample names. The unused sample rosters in `api/players.py` and `api/matches.py` were deleted in PR #96. Moving the organizer emails to an env var needs an owner-set variable first (issue #87). Commit hashes in older notes predate the rewrite and no longer match `master`. GitHub still serves old commits by hash and through `refs/pull/*` until Support purges them; a request was submitted November 2, 2026. The pre-scrub backup is `~/archive/git-bundles/networth-pre-history-scrub-20261102.bundle`, and it contains the removed data. Any other clone, including the OCI janitor's, must re-clone and must not push old history back.

Vault: use `secrets get NETWORTH_CRON_SECRET` for this project. The shared `CRON_SECRET` gets 401 from production. Vercel still lists an unused `SMTP_PASSWORD`, for the Gmail app password reported deleted.

Cleanup, November 2, 2026, at the owner's request: local `master` was reset to origin, and all 6 local `auto-wip` branches and 37 remote branches were deleted. Everything, including the 3 unpublished janitor commits, is in `~/archive/git-bundles/networth-all-branches-20261102.bundle` on the Mac mini, with a ref list beside it. The janitor cron has been disabled since July 2026.

## Join page Venmo return note — October 15, 2026

Source: PR [#37](https://github.com/Khamel83/networth/pull/37) merged as `02472f0`. It adds a line under the
`/join` paid checkbox that tells members to come back after Venmo and tap **Join Now**.
Runtime: Vercel production deployment for `02472f0` succeeded, and the live `/join` page contains the note (checked October 15, 2026).
No email, workflow, or player-record action was taken. The owner asked that no emails be sent.
The owner retested signup and handled Natalie's test signup (November 2, 2026). Jessica and Mae need no follow-up (owner, November 2, 2026).
Temporary worktree `.worktrees/venmo-return-note` was removed after the merge.

## Paused-month checks — November 25, 2026

The owner-provided session handoff calls for observing both the November 27 `monthly_availability` skip and the November 30 `final_availability` skip. The guard tests above use simulated dates; they do not prove either scheduled run skipped or that no mail was sent. Check the natural workflow records after each run. Do not dispatch the workflow or send a test email.
