# To do

Finished work with its evidence, up to December 28, 2026: [the old list](https://github.com/Khamel83/networth/blob/before-cleanup-2026-12-28/TODO.md).

## Open

- [ ] M-3 Release approved by Ashley (through the owner), December 25, 2026, 4:04 PM PT. Live: https://github.com/Khamel83/networth/pull/107, migration 10 applied; live site checked December 25, 4:16 PM PT. Announcement sent December 28, 2026 (owner). December 31 checked January 2, 2027 in the database: 47 of 47 January invitations and 28 of 28 renewal emails accepted. Next: check the January 3 reminder and the January 4 pairings (match emails must equal pairings).
- [ ] M-9 Resend's free plan allows 100 emails per UTC day (resets 4 PM PST) and does not queue the rest. December 31 plans up to 82 (52 invitations + 30 renewals). Decided December 27, 2026 (owner): send some before 4 PM and some after. Morning: league emails and last-day renewals. After the reset: all other renewals. Live December 27, 2026, 9:49 PM PT: https://github.com/Khamel83/networth/pull/116. At about 80 members, move to an email provider with a higher daily limit (owner). Checked: the 28 renewals of December 31 were accepted after the reset.
- [ ] M-13 No silent misses (owner, December 28, 2026): evening backup on Vercel Cron, locks that expire, no green run without a record, match emails recovered after a crash. Tests: `tests/test_missed_jobs.py`. Live since December 28, 2026: https://github.com/Khamel83/networth/pull/123. December 31 ran once. Next: check with M-3 that January 3 and January 4 each ran once.
- [ ] January 4, 2027: if the count is odd, confirm that Natalie sat out and got the skip email, and that Ashley is next. Confirm that the scheduled workflows stayed on.
- [ ] M-18 Before the next migration: get a new Supabase account token from the owner. The old one was ended on January 1, 2027. Read-only checks do not need it (RUNBOOK, "Database Access").
- [ ] M-19 The site's Resend key was deleted by mistake on January 2, 2027, about 12:28 AM PT, in the cleanup of leaked keys. Repaired at 12:55 AM PT with the key `Dec28_API` and a redeploy of `f2b5cf8`. Resend accepts the key and the domain is verified. No scheduled league or membership email was due in between. Next: confirm the first real email after the repair (the watchdog's all-clear of January 3, 8 AM PT).
- [ ] M-20 Renewal notice to both organizers, and welcome and password-reset emails on (owner, January 2, 2027). The code limits reset emails to one per member every 5 minutes. Next: after the first real renewal, confirm that the notice was delivered to both organizers.
- [ ] M-14 Split the long `do_POST` functions in `api/email.py` and `api/pairings.py`, and remove the actions nothing calls (`check_recent_send`, `resend_match_emails`, `send`, `send_welcome`, `clear_period`). Not before the January 4 pairings are checked: these two files send the January emails.
- [ ] After the first eligible natural recovery of the monthly report, verify both organizer delivery records and one hour of Resend request analytics. The first eligible report covers January 2027.
- [ ] Yearly: domain renewal, Resend domain check, CSV export of players/matches

## Not now

- [ ] M-10 Make this repository private. Owner, December 28, 2026: public for now. If that changes, do these first: move every workflow from `ubuntu-latest` to `oci-ci` (hosted minutes are used up, so scheduled emails and pairings would not start), and replace Vercel's Git deploys (the Hobby plan blocks private-repo commits by anyone but the owner, and our merges are by bots). Then update the public-repo rules in `CLAUDE.md` and `RUNBOOK.md` and the visibility in the infra catalog.

## Done

- [x] M-16, M-17 The site moved to the 2027 season on December 28, 2026, 10:19 PM PT (owner): https://github.com/Khamel83/networth/pull/127, then `start_season(2027)`. The archived 2026 totals equal the old totals for all 55 accounts; all 90 matches are kept. The dashboard and member profiles show the current season only, and the month boxes work for every member. The daily membership job (`api/membership_emails.py`) starts each new season on January 1.
- [x] M-15 Cleanup (owner, December 28, 2026): member data behind sign-in (https://github.com/Khamel83/networth/pull/124), one shared stylesheet, unused code and files removed, documents cut. Restore point: tag `before-cleanup-2026-12-28`.
- [x] M-11, M-12 Resend Forge is active for `networthtennis.com` (December 28, 2026). Keep the old `send` and `resend._domainkey` DNS records: Resend moves sending over gradually and falls back to them. Resend does not move a domain off Forge. Full-access key: 1Password vault Infra, item `Resend API key: Dec28_API`.

<!-- janitor:begin:todo -->
- [x] PR #28 follow-up. Merged as `ef79caf5`; November 2026 scheduled pairings ran with 17 of 17 match emails accepted (run `41349485297`).
<!-- janitor:end:todo -->
