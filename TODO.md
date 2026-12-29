# To do

Finished work with its evidence, up to December 28, 2026: [the old list](https://github.com/Khamel83/networth/blob/before-cleanup-2026-12-28/TODO.md).

## Open

- [ ] M-3 Release approved by Ashley (through the owner), December 25, 2026, 4:04 PM PT. Live: https://github.com/Khamel83/networth/pull/107, migration 10 applied; live site checked December 25, 4:16 PM PT. Announcement sent December 28, 2026 (owner). Next: check the December 31 invitations and renewal emails, the January 3 reminder and the January 4 pairings (match emails must equal pairings).
- [ ] M-9 Resend's free plan allows 100 emails per UTC day (resets 4 PM PST) and does not queue the rest. December 31 plans up to 82 (52 invitations + 30 renewals). Decided December 27, 2026 (owner): send some before 4 PM and some after. Morning: league emails and last-day renewals. After the reset: all other renewals. Live December 27, 2026, 9:49 PM PT: https://github.com/Khamel83/networth/pull/116. At about 80 members, move to an email provider with a higher daily limit (owner). Check on December 31: renewals accepted after 4 PM PT.
- [ ] M-13 No silent misses (owner, December 28, 2026): evening backup on Vercel Cron, locks that expire, no green run without a record, match emails recovered after a crash. Tests: `tests/test_missed_jobs.py`. Live since December 28, 2026: https://github.com/Khamel83/networth/pull/123. Next: check with M-3 that December 31, January 3 and January 4 each ran once.
- [ ] January 4, 2027: if the count is odd, confirm that Natalie sat out and got the skip email, and that Ashley is next. Confirm that the scheduled workflows stayed on.
- [ ] M-14 Split the long `do_POST` functions in `api/email.py` and `api/pairings.py`, and remove the actions nothing calls (`check_recent_send`, `resend_match_emails`, `send`, `send_welcome`, `clear_period`). Not before the January 4 pairings are checked: these two files send the January emails.
- [ ] M-16 Move the site to the 2027 season (owner, December 28, 2026). After deploy, run `start_season(2027)`. Until it runs, `season_state` reads 2026 and member pages keep showing 2026 data. This change adds no scheduled job that advances the season, so the call must also be run each January 1 until one exists. Next: confirm that the dashboard, Match History and profiles show 2027 afterwards.
- [ ] After the first eligible natural recovery of the monthly report, verify both organizer delivery records and one hour of Resend request analytics. The first eligible report covers January 2027.
- [ ] Yearly: domain renewal, Resend domain check, CSV export of players/matches

## Not now

- [ ] M-10 Make this repository private. Owner, December 28, 2026: public for now. If that changes, do these first: move every workflow from `ubuntu-latest` to `oci-ci` (hosted minutes are used up, so scheduled emails and pairings would not start), and replace Vercel's Git deploys (the Hobby plan blocks private-repo commits by anyone but the owner, and our merges are by bots). Then update the public-repo rules in `CLAUDE.md` and `RUNBOOK.md` and the visibility in the infra catalog.

## Done

- [x] M-17 and the season filter of M-16 are merged (owner, December 28, 2026). The dashboard's month boxes, Report Score and Match History, and Match History on member profiles, show the current season only, as set by `season_state`. The month boxes now work for every member. Earlier matches stay in the database. The season switch itself is still pending: see the open M-16 item.
- [x] M-15 Cleanup (owner, December 28, 2026): member data behind sign-in (https://github.com/Khamel83/networth/pull/124), one shared stylesheet, unused code and files removed, documents cut. Restore point: tag `before-cleanup-2026-12-28`.
- [x] M-11, M-12 Resend Forge is active for `networthtennis.com` (December 28, 2026). Keep the old `send` and `resend._domainkey` DNS records: Resend moves sending over gradually and falls back to them. Resend does not move a domain off Forge. Full-access key: 1Password vault Infra, item `Resend API key: Dec28_API`.

<!-- janitor:begin:todo -->
- [x] PR #28 follow-up. Merged as `ef79caf5`; November 2026 scheduled pairings ran with 17 of 17 match emails accepted (run `41349485297`).
<!-- janitor:end:todo -->
