# Operations Runbook

This document covers routine operations and what to do when things go wrong. Designed for the league to run independently without a developer.

---

## Pausing a Month

Organizers decided that December 2026 has no matches. `PAUSED_PERIODS` in `api/league_calendar.py` holds the paused months, and the site, the watchdog and the workflows all read it. Nothing is sent or paired for a paused month: the workflow skips the job, and the site refuses it if a run arrives anyway. The site does not announce a pause; organizers do.

To pause another month, add its exact label on an organizer's explicit decision and record it in `CONTEXT.md`. Any other month without pairings is an incident.

January 2027 has its own dates (`SPECIAL_CYCLES`): invitation December 31, last call January 3, pairings January 4. Each has its own cron in `biweekly-emails.yml`. The December report to organizers is skipped.

## Odd Number of Players

Natalie or Ashley sits out and gets an email. Whoever sat out last plays next time. The system reads this from saved pairings: a month where only one of them was paired counts as the other one sitting out. Months where both or neither played change nothing. Ashley sat out November 2026, so Natalie is next.

---

## Undo the 2027 Release

Revert the merge of PR #107. The new tables do no harm, and scores stay correct because `players.total_games` keeps the current season. Do not re-run migration 10 after migration 11: it restores the older payment function.

---

## What Runs Automatically (Autopilot)

These processes run without any human intervention:

| Schedule | What Happens | System |
|----------|--------------|--------|
| Five days before month end, 9am PST | Opt-in invitation for next month | GitHub Actions |
| Last day of month, 9am PST | Final reminder to active members who did not answer | GitHub Actions |
| Daily, 9 AM PST / 10 AM PDT | Last-day renewal emails; new season in January | Vercel Cron |
| Daily, between 4 and 5 PM PST / 5 and 6 PM PDT | All other renewal emails (31 days, 7 days, ended). In the afternoon on purpose: Resend's free plan allows 100 emails per UTC day and refuses the rest, so these do not share a limit with the morning invitations or match emails. | Vercel Cron |
| 1st of month, 9am PT | Pairings generated + match emails sent | GitHub Actions |
| 1st of month, 1pm PDT / noon PST | Read-only post-generation pairing check | GitHub Actions |
| 15th of month, 9am PT | Mid-month reminder emails sent | GitHub Actions |
| 2nd of month, 17:17 UTC (9:17 AM PST / 10:17 AM PDT) | Last month's report emailed to Natalie + Ashley | GitHub Actions (`monthly-report.yml`) |
| Daily, between 6 and 7 PM PST / 7 and 8 PM PDT | **Evening backup**: runs any league job above that GitHub did not run, and finishes unsent emails (see "When GitHub Is Late") | Vercel Cron |
| Daily | Read-only health check; fails if current-month pairings are missing after the 1st | GitHub Actions |
| Daily, 8 AM PST / 9 AM PDT | Watchdog checks job and email records. On days 3–9 it can recover a missed organizer report before it alerts the owner. It also retries an overdue league job first. | Vercel Cron |
| Every 5 days | Supabase keep-alive ping (free tier pauses after 7 idle days), and scheduled workflows re-enabled to prevent GitHub's 60-day shutoff | GitHub Actions |
| On player signup / re-join | Notice emailed to Natalie + Ashley; welcome email to the player only if `PUBLIC_TRANSACTIONAL_EMAILS=enabled` (on since January 2, 2027) | Automatic |
| On renewal ("I paid", or a payment an organizer enters) | Notice emailed to Natalie + Ashley. After "I paid", the member also gets a confirmation | Automatic |
| On "Forgot password" | Reset link to the member, at most one every 5 minutes | Automatic |
| On match score submitted | Games added to both players, pairing marked complete | Automatic (database triggers) |

### When GitHub Is Late

GitHub does not promise a start time. It delays jobs, most of all at the start of an hour, and can drop them ([GitHub documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)). Here, 3 to 7 hours late is usual and 21 hours has happened. So GitHub is the first try, not the only one:

1. **GitHub Actions** starts the job at 9:23 AM PST (minute 23, away from the start of the hour).
2. **The evening backup** (`api/missed_jobs.py`, Vercel Cron) runs the same job the same day if the database has no record of it. It also finishes emails that failed or have no answer from Resend.
3. **The morning watchdog** retries an overdue job, then emails the owner about anything still wrong.

| What can go wrong | What happens |
|---|---|
| GitHub is late or never starts | The backup runs the job that evening. If GitHub starts later, the database lock refuses the second run and nothing is sent twice. |
| A run stops halfway | Its lock expires after 15 minutes and the next run takes over. |
| Pairings saved, match emails not sent | The backup emails those saved pairings. It does not make new ones. |
| Resend refuses or does not answer | The backup retries with the same key, so Resend cannot send a second copy. Resend keeps a key for 24 hours; after 23 hours the watchdog reports it and nothing is resent. |
| Too few members opted in | No pairings. The run is red and the watchdog reports it. |
| The last call is missed for the whole day | It is not sent, because opt-in is closed. The watchdog reports it. |

The backup tries an invitation until the day before the last call, a last call only on its own day, pairings for 7 days and the mid-month reminder for 4 days. It skips paused months and does nothing unless delivery is `live`. Pairings are never made without the database lock, and a `dry_run` does not take the lock.

A workflow run is green only if every email is confirmed or the month is paused.

Request budget: one backup call a day (30 a month) against Vercel Hobby's limit of one run a day for each cron. A normal day makes no Resend request. A missed job makes at most two requests to this site and sends only the emails GitHub did not send, within Resend's 100 a day and 3,000 a month.

---

## Admin Dashboard Operations

**Location:** `https://www.networthtennis.com/admin`

Signups are active immediately; there is no approval step. Natalie and Ashley get an email for each signup.

### Memberships and Payments

A member who checks "I paid" on `/join`, or taps the Venmo button on the dashboard to renew, is active at once. No approval is needed. A tap does not prove that they paid: someone can back out of Venmo and still be renewed.

1. **Members**, filter **Payment not verified**: compare with Venmo
2. Click **Edit**, then **Verify**, or **Not received** (the membership goes back to its earlier dates)
3. A member paid but did not renew on the site: enter the day in **Paid on** and click **Record a $50 Payment**
4. Wrong or missing dates (filter **Needs review**): set **Start date** and **Last day**, then **Save Dates**. The last day is saved as the end of that month

### Enter or Fix a Score

1. In **Pairings & Scores**, pick the month
2. Click **Enter score** on the pairing (or **+ Record a match** for an extra match)
3. For an existing score, click **Edit**; both players' game totals are corrected automatically
4. Admins may record a match that ended early or a forfeit as-is (0–7 per set)

### Change Who Plays This Month

Members opt in or withdraw themselves until the day before pairings. If someone asks you: **Members**, **Edit**, tick or clear **Opted in**.

### Edit Player Info

1. Find the player, click **Edit**
2. Update name, email, phone, or availability
3. Click **Save Changes**

### Remove / Restore a Player

1. Find the player, click **Remove** (soft delete: RLS blocks real deletes)
2. They disappear from rankings, the directory, pairings, and emails
3. To undo: open **Removed Members** (collapsed at the bottom) and click **Restore**
4. If a removed person signs up again with the same email, their account is reactivated

### Monthly Report

- **Monthly Report** section: pick a month, then **Download CSV** or **Print**
- The same report is emailed to Natalie + Ashley on the 2nd for the previous month, with the member list attached as CSV

---

## Manual Triggers (Use Only If Needed)

The evening backup and the watchdog retry missed jobs, so wait for them first. If a job still fails, trigger the workflow manually from GitHub Actions.

### Via GitHub Actions (Recommended)

1. Go to your GitHub repository
2. Click **Actions** tab
3. Click **Tennis League Emails** workflow
4. Click **Run workflow**
5. Select the action:
   - `opt_in_invitation` - Send the opt-in invitation for the open month
   - `opt_in_reminder` - Send the final opt-in reminder
   - `generate_pairings` - Generate pairings + send match emails
   - `mid_month_reminder` - Send mid-month reminder
6. Click **Run workflow**

The watchdog can submit the previous month's report on days 3–9 Pacific time when the report has no job or delivery records. The normal report endpoint holds the database lock, and the watchdog checks for two accepted records with provider IDs. If a delivery record already exists, review it before any manual resend. Recovery starts with the January 2027 calendar window and does not send the November 2026 report. Paused report months remain excluded.

A recovery adds zero Resend requests in a normal month. A missed report uses one batch request for two messages, with one retry on rate limit. The maximum is two added API requests per hour and per month, and two emails against Resend's [free allowance of 100 per day and 3,000 per month](https://resend.com/pricing). The recovery queries at most one job row and the delivery records for one report period per watchdog invocation. It adds no provider listing calls.

To request a monthly report: **Actions > Monthly League Report > Run workflow**, optionally entering a month like `August 2026`. This sends real email to Natalie and Ashley; a month that already went out is not sent twice.

### Read-only API checks (safe, no emails sent)
```bash
curl https://www.networthtennis.com/api/system
curl https://www.networthtennis.com/api/email
curl https://www.networthtennis.com/api/pairings
```

---

## If You Get a Watchdog Email

The email says what's wrong in plain words. It repeats daily until fixed.
- "... never ran": GitHub, the evening backup and this morning's retry all failed. Open GitHub > Actions, find the workflow, check it is enabled, and run it manually (see Manual Triggers above).
- "did not finish cleanly" / emails "unknown" or "failed": the evening backup retries within 23 hours. If the email repeats, check the recipients in Resend before you run the workflow again, because an email with no answer may have arrived.
- "no pairings this month": run **Tennis League Emails > generate_pairings** manually.
- No all-clear on the 3rd: the watchdog itself isn't running; check Vercel > Project > Settings > Cron Jobs and that `ADMIN_EMAIL` and `CRON_SECRET` are set.

## Maintenance Checklist

Small league, light touch. Nothing here is monthly.

**Once a year (pick a date, e.g. January):**
- Renew the domain (`networthtennis.com`) at the registrar; set auto-renew if possible
- Confirm the Resend domain is still verified (Resend > Domains) and the API key works (`GET /api/email` shows `ready`)
- Glance at GitHub > Actions: the daily health check and "Tennis League Emails" runs should be green
- Export `players` and `matches` to CSV from Supabase (Table Editor > Export) and store it somewhere private
- Rotate `CRON_SECRET` if anyone who had it has left (update Vercel and GitHub together)

**If the repo sits untouched for ~2 months:** GitHub turns off scheduled workflows on public repositories after 60 days without activity. The evening backup still runs the league jobs and the watchdog emails you; fix it with Actions tab > pick the workflow > **Enable workflow**, then run it manually.

**Keep the repository public** (owner, December 28, 2026: public for now). Making it private without the steps in TODO M-10 (tried September 2026) moves the workflows onto GitHub's paid minutes; on this account every job then failed instantly without starting. The code holds no secrets.

**When membership renews:** nothing to do. Each member renews on their own date.

---

## Troubleshooting

### Emails Not Sending

**Check 1: Is the email system configured?**
```
Visit: https://www.networthtennis.com/api/email
Expected: {"status": "ready"}
```

`ready` proves only that a key is present, not that Resend accepts it. To test the key, send nothing and run `GET https://api.resend.com/domains` with the value from Vercel (`site_env RESEND_API_KEY`, see "Database Access"). 200 is good. 400 "API key is invalid" means that somebody deleted the key at Resend.

If it says "not_configured", `RESEND_API_KEY` is missing in Vercel.
1. Go to Vercel dashboard > Your project > Settings > Environment Variables
2. Check that `RESEND_API_KEY` exists and has a value

**Check 2: Is delivery switched on?**
The same `GET /api/email` response shows `delivery_mode`. It must be `live` to send. `disabled` and `dry_run` never contact Resend (by design). Welcome and password-reset emails also need `PUBLIC_TRANSACTIONAL_EMAILS=enabled`.

**Check 3: Are GitHub Actions running?**
If scheduled runs stopped entirely, GitHub may have disabled them after 60 days of repo inactivity: Actions tab > pick the workflow > **Enable workflow**.
1. Go to GitHub repo > Actions tab
2. Check if recent workflow runs succeeded
3. If failing, check the error messages

### Website Not Loading

**Check 1: Is Vercel up?**
- Visit [vercel.com/status](https://www.vercel-status.com/)

**Check 2: Is the domain configured?**
- Try visiting the `.vercel.app` URL directly
- If that works but custom domain doesn't, check DNS settings

**Check 3: Are environment variables set?**
- Vercel dashboard > Settings > Environment Variables
- Required: `SUPABASE_URL`, `SUPABASE_ANON_KEY`

### Database Issues

**"Supabase connection failed"**

1. Log into [supabase.com](https://supabase.com)
2. Check your project status
3. If paused (free tier pauses after 7 days inactivity):
   - Click **Restore** to wake it up
   - Takes 1-2 minutes

**Check database is working:**
```
Visit: https://www.networthtennis.com/api/system
Expected: {"status": "healthy"}
```

### Players Can't Log In

- Verify the player email exists in `players`
- Ask player to use password reset flow (`/reset-password`)
- Confirm password reset email delivery via Resend dashboard if needed

---

## Emergency Contacts

| Issue | Who to Contact |
|-------|----------------|
| Website down | Developer (Khamel) |
| Database issues | Developer |
| Resend key/access issues | Account owner (Ashley) |
| Monthly report / signup and renewal notice recipients | Change `ORGANIZER_EMAILS` in `api/email.py` (developer) |
| Domain renewal | Account owner |
| Player disputes | League admins (Ashley/Natalie) |

---

## Environment Variables Reference

These are set in Vercel and should NOT be changed unless necessary:

| Variable | Purpose | Where to Find |
|----------|---------|---------------|
| `SUPABASE_URL` | Database connection | Supabase > Settings > API |
| `SUPABASE_ANON_KEY` | Public key (deny-all RLS) | Supabase > Settings > API |
| `SUPABASE_SERVICE_ROLE_KEY` | Server-side database access | Supabase > Settings > API |
| `EMAIL_DELIVERY_MODE` | `live` to send email | Set by the owner |
| `PUBLIC_TRANSACTIONAL_EMAILS` | `enabled` for welcome/reset mail | Set by the owner |
| `RESEND_API_KEY` | Email sending | Same value as `Dec28_API` in Resend and the 1Password item "Resend API key: Dec28_API" (since January 2, 2027). Do not delete it. After a change, redeploy |
| `SITE_URL` | Link generation | `https://www.networthtennis.com` |
| `CRON_SECRET` | Protect scheduled endpoints | Must match GitHub + Vercel |

---

## Backups

### Database Backups

What Supabase backs up depends on the plan; check Supabase > Database > Backups. Do not rely on it alone.

To export data (do this at least yearly):
1. Supabase dashboard > Table Editor
2. Select table (`players`, `matches`, `match_assignments`)
3. Click **Export** > CSV and keep it somewhere private (not in this repo)

---

## Reliability-Specific Recovery

### Reconcile month state (safe repair path)
Use when you suspect assignment status drift or month consistency issues.

Authenticated POST:
```bash
curl -X POST https://www.networthtennis.com/api/system \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <CRON_SECRET>" \
  -d '{"action":"reconcile_month","dry_run":true}'
```

Then run with `dry_run:false` only if dry run looks correct.

### Critical Secrets Checklist

These must exist and be consistent:
- Vercel: `CRON_SECRET`, `SITE_URL=https://www.networthtennis.com`
- GitHub Actions: `CRON_SECRET`, `SITE_URL=https://www.networthtennis.com`

If secrets mismatch, scheduled jobs will fail by design.

### Pairing repeat policy (operator expectation)

- The monthly pairing engine prioritizes non-repeat pairings.
- It uses the general-graph maximum-weight solver, not a size-based greedy fallback; the supported target is 2–100 players.
- If repeat pairs appear, treat that as a bug and investigate immediately (do not assume expected behavior).

## Hand the Site to a New Owner

The site keeps running during all of these steps. Official pages read January 2, 2027. The domain already belongs to an organizer (Squarespace), so it does not move. The new owner needs free accounts at GitHub, Vercel, Supabase and Resend.

1. **Database.** The new owner makes a Supabase organization and invites the old owner to it. The old owner then uses Project settings > General > Transfer project. Data, address and keys stay the same ([docs](https://supabase.com/docs/guides/platform/project-transfer)).
2. **Code.** GitHub > Settings > Transfer. The new owner accepts within one day. Secrets move with it ([docs](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository)). While it is public, every workflow already runs on GitHub's own machines (`ubuntu-latest`), so nothing changes. Only `gitleaks.yml` has a second setting, `oci-ci`, for a private repository. That machine belongs to the old owner: remove this setting in any case.
3. **Site.** The old owner makes a [transfer request](https://vercel.com/docs/rest-api/projects/create-project-transfer-request) and sends the link; it works for 24 hours. Settings, domain and daily jobs move with it. The new owner connects the GitHub repository again and pushes one change to prove a deploy.
4. **Email.** The new owner adds `networthtennis.com` in their Resend account, [claims it](https://resend.com/docs/dashboard/domains/claim), adds the DNS records at Squarespace, makes a key and puts it in `RESEND_API_KEY` in Vercel, then redeploys. Do this step on a day with no league email: sending stops between the claim and the redeploy.
5. **Alerts.** Set `ADMIN_EMAIL` in Vercel to the new owner.
6. **Close the door.** New `CRON_SECRET` (the same value in Vercel and GitHub; old opt-in links stop working, so do it right after pairings) and new Supabase keys. Remove the old owner from GitHub, Supabase and Squarespace. The automatic reviewer and merger stop; the new owner merges by hand.

---

## Database Access (agents do this; never ask the owner to)

Agents apply Supabase migrations and data fixes themselves. Do not hand SQL to the owner.

- **Project ref:** `kqhvmcbbquejzbsfkdjs` (project "Net Worth"). It is the host of the production `SUPABASE_URL`.
- **Trap:** the vault's `SUPABASE_URL` and `SUPABASE_PROJECT_REF` (`services.env`) point at a different, inactive project (`oneshot-web`, `rkhvyldjbtwvtpwcbipj`). Do not use them. The vault `VERCEL_TOKEN` is invalid; use the Vercel connector (project `prj_6XtuizJD5SBBJRigXYAdyynaCAJs`, team `team_a4K2ERnkMFkgQDlfDQXYOF1z`) to read the real `SUPABASE_URL` if this ever changes.
- **Read-only checks** (tested January 2, 2027). The site's own database key is in Vercel. Use it only to read, and never print it:
  ```bash
  V="https://api.vercel.com"; P=prj_6XtuizJD5SBBJRigXYAdyynaCAJs; T=teamId=team_a4K2ERnkMFkgQDlfDQXYOF1z
  VT="$(secrets get VERCEL_API_TOKEN)"
  site_env() {  # value of one Vercel setting of the site
    local id; id="$(curl -s -H "Authorization: Bearer $VT" "$V/v10/projects/$P/env?$T" | jq -r --arg k "$1" '.envs[]|select(.key==$k)|.id')"
    curl -s -H "Authorization: Bearer $VT" "$V/v1/projects/$P/env/$id?$T" | jq -r .value
  }
  DB="$(site_env SUPABASE_URL)"; KEY="$(site_env SUPABASE_SERVICE_ROLE_KEY)"
  curl -s -H "apikey: $KEY" -H "Authorization: Bearer $KEY" \
    "$DB/rest/v1/email_delivery_log?select=action,period_label,delivery_status&period_label=eq.January%202027"
  ```
- **Migrations and SQL** need a Supabase account token. The old one (`SUPABASE_ACCESS_TOKEN`) was ended on January 1, 2027, because it had leaked; it answers 401. Before the next migration, get a new one from the owner with `~/code/infra/scripts/ask-secret` (TODO M-18). Never print it.
- **Run SQL** (no psql or Supabase CLI needed). Build the JSON with Python so quoting is safe, then:
  `curl -X POST https://api.supabase.com/v1/projects/kqhvmcbbquejzbsfkdjs/database/query -H "Authorization: Bearer $(secrets get SUPABASE_ACCESS_TOKEN)" -H "Content-Type: application/json" --data '{"query": "<sql>"}'`
  It returns `[]` with HTTP 201 for DDL. Use `begin; ...; commit;` for data fixes so they are all or nothing.
- **Verify after DDL:** `select proname from pg_proc where proname = '<function>'`.
- **Move a score to another month:** inside one transaction run `select admin_delete_match_score('<match id>')`, then insert the match in the right month (the insert trigger credits games and closes the pairing).
- **Applied in production:** migrations 02 to 11. Last: 09 `close_anon_read` (December 23, 2026), 10 `memberships_2027` (December 25), 11 `membership_month_end` (December 27). A new migration gets the next number and a line here.
