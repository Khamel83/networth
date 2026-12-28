## 2027 memberships (December 23, 2026)

- [x] M-1 Build on branch `feat/2027-memberships` (not pushed, not deployed). Evidence: all test files pass one by one; full January run on a throwaway database with the production structure and recorded mail.
- [x] M-2 January 2027 held on the live site: PR #102, merged December 24, 2026. The old December 27 and 31 emails and the January 1 pairings do not run. This branch removes the hold (H-1).
- [ ] M-3 Release approved by Ashley (through the owner), December 25, 2026, 4:04 PM PT. Live: https://github.com/Khamel83/networth/pull/107, migration 10 applied; live site checked December 25, 4:16 PM PT. Announcement sent December 28, 2026 (owner). Next: check the December 31 invitations and renewal emails, the January 3 reminder and the January 4 pairings (match emails must equal pairings).
- [x] M-8 $50/year wording and month-end memberships (Ashley, December 27, 2026). Live: https://github.com/Khamel83/networth/pull/113; migration 11 applied December 27, 2026, 7:08 PM PT: 30 members now end January 31, 2027, none lost a day. The organizers' announcement needs the revised wording (M-3).
- [ ] M-9 Resend's free plan allows 100 emails per UTC day (resets 4 PM PST) and does not queue the rest. December 31 plans up to 82 (52 invitations + 30 renewals). Decided December 27, 2026 (owner): send some before 4 PM and some after. Morning: league emails and last-day renewals. After the reset: all other renewals. Live December 27, 2026, 9:49 PM PT: https://github.com/Khamel83/networth/pull/116. At about 80 members, move to an email provider with a higher daily limit (owner). Check on December 31: renewals accepted after 4 PM PT.
- [ ] M-10 Make this repository private (owner, December 27, 2026: agreed, not urgent). When: after the January 4 pairings are verified. Before the switch: move every workflow from `ubuntu-latest` to `oci-ci` (hosted minutes are used up, so scheduled emails and pairings would not start), and replace Vercel's Git deploys (the Hobby plan blocks private-repo commits by anyone but the owner, and our merges are by bots). Then update the public-repo rules in `CLAUDE.md` and `RUNBOOK.md` and the visibility in the infra catalog. Since December 28, 2026 the evening backup (M-13) runs league jobs even if private-repo workflows do not start; still move them first.
- [x] M-11 Resend Forge is active for `networthtennis.com` (owner, December 28, 2026). Resend shows the domain and all five records `verified` at 3:21 PM PT. New in Squarespace DNS: CNAME `mail` -> `send.forge.rmta.net`; `@` MX -> `receive.forge.rmta.net` (was `inbound-smtp.us-east-1.amazonaws.com`). The old sending records (`send` MX and TXT, `resend._domainkey`) stay. Full-access key: 1Password vault Infra, item `Resend API key: Dec28_API`. No way back for sending: Resend does not move a domain off Forge, and removing the CNAME does not do it; the old engine stays as automatic fallback (https://resend.com/docs/forge).
- [x] M-12 First email after the Forge switch, December 28, 2026, 3:23 PM PT (one test to the owner, owner-approved): `delivered` in Resend, in the Gmail inbox, SPF and DKIM pass. It still travelled through Amazon SES, Resend's old path. This is expected: Resend moves sending to Forge gradually (https://resend.com/docs/forge). Keep the old `send` and `resend._domainkey` records.
- [ ] M-13 No silent misses (owner, December 28, 2026): evening backup on Vercel Cron, locks that expire, no green run without a record, match emails recovered after a crash. Tests: `tests/test_missed_jobs.py`. Next: after the merge, check that Vercel lists the `league_backup` cron, then check with M-3 that December 31, January 3 and January 4 each ran once.
- [x] M-4 Decided December 23, 2026 (owner): the 11 members loaded on December 6, 2025 started January 9, 2026; the 2 social members join at $50; the announcement goes out December 30, so automatic emails start December 31; Ashley and Natalie pay and expire like everyone else.
- [x] M-5 Signup fix released: PR #101, merged December 24, 2026.
- [x] M-6 Decided December 23, 2026 (owner): no further action after migration 09.
- [x] M-7 Support page now describes password login (on the 2027 branch).

## 2027 draft review (December 24, 2026)

- [x] D-2 Ashley's changes of December 25, 2026: her wording in the member emails, dates without the day of the week, and the tap on the dashboard's Venmo button as the renewal (owner). Her announcement text is in reply row `ff966a7d-76db-4536-a84a-35588d9788a2`.
- [x] D-1 The temporary draft page, its API, workflow and test are removed in the 2027 release.

## Organizer report reliability

- [x] Roll out the independent watchdog recovery for missed reports and verify the live deployment. The November 2026 report stays excluded from automatic recovery. Source merged in https://github.com/Khamel83/networth/pull/79 (merge `872b44d`). Evidence read December 17, 2026: the Vercel commit status for `872b44d` is `success` (December 3, 2026, 9:27 AM PT), and a read-only `GET https://www.networthtennis.com/api/email` returned `delivery_mode: live` and `paused_periods: ["December 2026"]`.
- [ ] After the first eligible natural recovery, verify both organizer delivery records and one hour of Resend request analytics. The first eligible report covers January 2027.

## November 2026 organizer report

- [x] Check the December 3 watchdog alert. GitHub shows no December 2 report run, and production shows no job or email record for the November report. See [handoff](HANDOFF.md#november-organizer-report-missed-its-december-2-schedule--december-3-2026). Omar requested no send.

## December 2026 league pause (November 2, 2026)

- [x] Production `GET /api/email` returns `paused_periods: ["December 2026"]`. Evidence: PR #43, merge `5a4e6a7`, checked November 2, 2026.
- [x] November 27: confirm the scheduled run skips with a notice and sends nothing. Done: [run 46087532252](https://github.com/Khamel83/networth/actions/runs/46087532252) (November 28, 00:22 UTC) skipped the run-automation job, and production has no league email or pairing record for December. Checked December 28, 2026.
- [x] Before November 27: merge and deploy the second pause check. The site refuses paused-month league emails and reconciles of them, the gate fails if the paused list is missing, and tests run the real gate script for each pause date. Done: PR [#66](https://github.com/Khamel83/networth/pull/66), merge `7ee5e39`. Evidence read from the GitHub API at about 19:40 UTC on November 25, 2026: Vercel commit status `success` at 19:25:09 UTC ([deployment](https://vercel.com/khamel83s-projects/networth/7xAYxtAyGYyuXcvckALNn5VT4zrS)); all seven `Automated Tests` jobs `success` in [run 45684824483](https://github.com/Khamel83/networth/actions/runs/45684824483) on `7ee5e39`.
- [x] After the November 27 scheduled run (17:00 UTC, often hours late): confirm its job summary says "League paused for December 2026; skipped monthly_availability" (the raw gate log shows the notice "December 2026 is paused; skipping monthly_availability.") and that the run-automation job did not run, so no email went out. Done: the run-automation job was skipped in that run and in the November 30 run ([46598734458](https://github.com/Khamel83/networth/actions/runs/46598734458)). Checked December 28, 2026.
- [ ] January 4, 2027 (January 1 if the 2027 release does not ship): confirm January pairings and match-email counts match, and that scheduled workflows stayed on. GitHub's 60-day shutoff was the risk the keep-alive now addresses. If the count is odd, confirm Natalie sat out and got the skip email, and that Ashley is next.
- [x] Vault `NETWORTH_CRON_SECRET` holds the production value, read from Vercel and accepted by production (November 2, 2026). Vercel and GitHub values unchanged. The older shared `CRON_SECRET` in `services.env` is not this project's: use the new key.

## Public repo exposure (November 2, 2026)

- [x] Rewrite `master` history to remove member data and exposed values. Done and force-pushed November 2, 2026; final file tree unchanged.
- [x] Gmail app password deleted (owner reported Ashley's confirmation, November 2, 2026).
- [x] GitHub secret scanning and push protection enabled; the one alert, a dead Resend key, is resolved as revoked.
- [x] GitHub Support purge request submitted November 2, 2026, from khamel83@gmail.com. Confirmation page shown; purge not yet confirmed. Old commits keep opening by exact hash until Support acts. No further work is planned: the owner accepts what remains.

## Agent tooling cleanup (November 15, 2026)

- [x] Remove ONE_SHOT skill copies, agent scaffold and the ONE_SHOT contract from `AGENTS.md` (branch `chore/remove-oneshot`; no app code changed).

## Parked

- Rolling annual memberships: no longer parked, see "2027 memberships".

## Join signup follow-up (October 15, 2026)

- [x] Add a return-after-Venmo note to `/join`. Evidence: PR #37, merge `02472f0`, live page checked.
- [x] Owner retested signup (owner, November 2, 2026).
- [x] Natalie's test signup handled (owner, November 2, 2026). Jessica and Mae need no follow-up.

## PR29 acceptance repair

- [x] Accept final-head source review and successful required checks for PR29. Evidence: https://github.com/Khamel83/networth/pull/29 (merge1d9a65781a046a04f9d8d37b8d225b7dc4d66aa3; final-head PASS and required checks succeeded).
  Annual domain/Resend/CSV/renewal follow-ups remain outside the managed block.
  The prior run passed198 API tests, then failed optional Codecov TLS upload;
  coverage transport is now advisory without weakening pytest.

<!-- janitor:begin:todo -->
- [x] PR #28 follow-up. Merged as `ef79caf5`; November 2026 scheduled pairings ran with 17 of 17 match emails accepted (run `41349485297`).
<!-- janitor:end:todo -->

## Owner follow-ups (outside the janitor block)

- [x] Repo stays public; `keep-alive.yml` re-enables schedules every 5 days, and the watchdog emails if GitHub disables them anyway (fix: Actions > Enable workflow)
- [ ] Yearly: domain renewal, Resend domain check, CSV export of players/matches
