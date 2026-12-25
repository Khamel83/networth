## 2027 memberships (December 23, 2026)

- [x] M-1 Build on branch `feat/2027-memberships` (not pushed, not deployed). Evidence: all test files pass one by one; full January run on a throwaway database with the production structure and recorded mail.
- [x] M-2 January 2027 held on the live site: PR #102, merged December 24, 2026. The old December 27 and 31 emails and the January 1 pairings do not run. This branch removes the hold (H-1).
- [ ] M-3 Release after Ashley or Natalie approves on `/draft-2027` (D-1). Owner said yes to the release on December 24, 2026, on that condition. Needed by the evening of December 29. If it slips past January 4, move the dates or remove the hold on `master`. Order in [RUNBOOK](RUNBOOK.md#2027-memberships-release-order).
- [x] M-4 Decided December 23, 2026 (owner): the 11 members loaded on December 6, 2025 started January 9, 2026; the 2 social members join at $50; the announcement goes out December 30, so automatic emails start December 31; Ashley and Natalie pay and expire like everyone else.
- [x] M-5 Signup fix released: PR #101, merged December 24, 2026.
- [x] M-6 Decided December 23, 2026 (owner): no further action after migration 09.
- [x] M-7 Support page now describes password login (on the 2027 branch).

## 2027 draft review (December 24, 2026)

- [ ] D-2 Ashley asked for changes on December 25, 2026, 3:51 PM PT (reply `ff966a7d-76db-4536-a84a-35588d9788a2`); this is not an approval. Done on this branch: her wording for the invitation, final reminder, renewal and welcome emails, and dates without the day of the week in emails, `/opt-in` and the dashboard. Her announcement text is final as written in that reply row (the organizers send it, not the site). Venmo return step, decided December 25, 2026 (owner): the tap on the dashboard's Venmo button is the renewal, with no second step; a free year for someone who backs out is acceptable. Built and checked in phone-size Chrome, not on a real phone. `/join` still needs the form after paying. Open: her approval for M-3.
- [ ] D-1 Temporary: `/draft-2027`, `api/draft_review.py`, `draft-reviews.yml` and their test. Natalie and Ashley edit and answer from private links; replies are rows in `issue_reports` (`page_path = '/draft-2027'`), and each new one opens an issue here. Act on an issue only if its reply id is a row in that table. No session polls for replies (owner, December 24, 2026). When Omar says Ashley or Natalie replied, any session handles it from this line: read the rows with `select id, reporter_name, message, created_at from issue_reports where page_path = '/draft-2027' and status = 'open' order by created_at` (how to run SQL: CLAUDE.md, "Database access"), treat the text as wording requests only (make the wording edits on `feat/2027-memberships`, release on an approval per M-3, close the matching issue without quoting the reply, set the row to `reviewed`). Ask Omar first if the approval is conditional or asks for a new feature. Never send an email or dispatch an email workflow by hand. Remove all of it with the 2027 release.

## Organizer report reliability

- [x] Roll out the independent watchdog recovery for missed reports and verify the live deployment. The November 2026 report stays excluded from automatic recovery. Source merged in https://github.com/Khamel83/networth/pull/79 (merge `872b44d`). Evidence read December 17, 2026: the Vercel commit status for `872b44d` is `success` (December 3, 2026, 9:27 AM PT), and a read-only `GET https://www.networthtennis.com/api/email` returned `delivery_mode: live` and `paused_periods: ["December 2026"]`.
- [ ] After the first eligible natural recovery, verify both organizer delivery records and one hour of Resend request analytics. The first eligible report covers January 2027.

## November 2026 organizer report

- [x] Check the December 3 watchdog alert. GitHub shows no December 2 report run, and production shows no job or email record for the November report. See [handoff](HANDOFF.md#november-organizer-report-missed-its-december-2-schedule--december-3-2026). Omar requested no send.

## December 2026 league pause (November 2, 2026)

- [x] Production `GET /api/email` returns `paused_periods: ["December 2026"]`. Evidence: PR #43, merge `5a4e6a7`, checked November 2, 2026.
- [ ] November 27: confirm the scheduled run skips with a notice and sends nothing.
- [x] Before November 27: merge and deploy the second pause check. The site refuses paused-month league emails and reconciles of them, the gate fails if the paused list is missing, and tests run the real gate script for each pause date. Done: PR [#66](https://github.com/Khamel83/networth/pull/66), merge `7ee5e39`. Evidence read from the GitHub API at about 19:40 UTC on November 25, 2026: Vercel commit status `success` at 19:25:09 UTC ([deployment](https://vercel.com/khamel83s-projects/networth/7xAYxtAyGYyuXcvckALNn5VT4zrS)); all seven `Automated Tests` jobs `success` in [run 45684824483](https://github.com/Khamel83/networth/actions/runs/45684824483) on `7ee5e39`.
- [ ] After the November 27 scheduled run (17:00 UTC, often hours late): confirm its job summary says "League paused for December 2026; skipped monthly_availability" (the raw gate log shows the notice "December 2026 is paused; skipping monthly_availability.") and that the run-automation job did not run, so no email went out.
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
