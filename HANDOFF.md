# Handoff

Current state only. History before December 28, 2026: [the old handoff](https://github.com/Khamel83/networth/blob/before-cleanup-2026-12-28/HANDOFF.md).

## State on December 28, 2026

- **2027 memberships are live** (PRs #107, #113, #116; migrations 09, 10, 11). Do not re-run migration 10: it restores an older function. The organizers sent their announcement on December 28. That afternoon: 52 active memberships, 28 ending January 31, 2 renewed, 4 in for January.
- **Late or dropped GitHub jobs are covered** (PR #123): an evening backup, locks that expire, and no green run without a record. From April to November 2026 all 129 pairings have an accepted match email.
- **Member data needs sign-in** (PR #124). Checked live at 4:01 PM PT: `/api/players` and `/api/matches` answer 401 to a signed-out visitor.
- **Cleanup**: one shared stylesheet, unused code and files removed, documents cut. All 30 page views (15 states, phone and desktop) matched their old version pixel for pixel. To go back: tag `before-cleanup-2026-12-28`.

## Next checks

| When | What | How |
|---|---|---|
| January 3, 8 AM PT | The watchdog's all-clear: first email with the new Resend key (TODO M-19) | Resend's email list |
| January 3 | Last call to members with no answer | `email_delivery_log`, `automation_runs` |
| January 4 | January pairings; match emails equal pairings. If the count is odd, Natalie sits out and gets the notice | `email_delivery_log`, `automation_runs`, `match_assignments` |
| January 5 | Then split the two long email functions (TODO M-14) | |

The watchdog emails the owner if one of these does not run. To undo the 2027 release: RUNBOOK, "Undo the 2027 Release".

## Good to know

- The site sends with the Resend key `Dec28_API` (since January 2, 2027). The key lives in Vercel, so a search of the machines does not find its use.
- `secrets get NETWORTH_CRON_SECRET` is this project's cron secret. The shared `CRON_SECRET` gets 401.
- `Khamel83/networth2` is a private copy from November 2026. It is not deployed and has no 2027 memberships. This repository is the one in use.
- History was rewritten on November 2, 2026. Commit hashes in older notes do not match. A clone from before that date must not push.
- Archives on the Mac mini, in `~/archive/git-bundles/`: `networth-pre-history-scrub-20261102.bundle` (has private data) and `networth-all-branches-20261102.bundle`.
- Two organizer emails are still in `api/email.py` and `api/pairings.py` (issue #87).
