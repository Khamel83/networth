# Market report, December 17, 2026: networth

## What it is

NET WORTH Tennis is a small web app for a women's tennis ladder in East Side Los Angeles. It pairs players each month, sends match emails and reminders, records scores, and ranks players by games won. It runs as Python serverless functions on Vercel with a Supabase database and Resend for email. GitHub Actions run the schedule. A Vercel cron watchdog checks that every job ran and every email was accepted.

The main design rule is reliability. A month with no pairings or no match emails is treated as an incident.

## Current state

Open issues on December 17, 2026: 2.

| Class | Count | Items |
| --- | --- | --- |
| closed | 0 | none |
| auto | 0 | none |
| direct | 2 | #91 (TODO evidence for the watchdog rollout), #87 (G2K audit findings) |
| blocked | 0 | none |

No pull requests are open. Recent work: the monthly report watchdog (PR 79), CI rules, a sentry-sdk pin after a major-version break, and weekly grouped dependency updates. The last push was December 12, 2026.

Known open risks, from the audit issue: the monthly report cron is written with a `timezone` key that GitHub ignores, so it fires in UTC; the admin update response returns every player column; the stale-run unlock has no age cutoff; the README describes a pairing mode that the hard requirement forbids.

## What similar tools and projects do

- [TopDog Sports](https://topdoglive.com/features/) creates ladder matches from past results and updates rankings after each match. Players see ratings before they challenge.
- [iTennisLadder](https://apps.apple.com/ke/app/itennisladder/id1567926586) lets players enter their own scores and shows ranking changes at once.
- [Tennis Australia League Manager](https://tennis.com.au/leagues/league-manager) feeds eligible results into UTR ratings.
- [MatchTime](https://www.matchtime.com/product/tennis-league-management) schedules leagues automatically with manual override.
- [R2sports](https://www.r2sports.com/tennis-software.asp) handles challenges and score reporting, and pushes results into a ranking system.
- Open source options are thin. One example is a small [Elo-based tennis ranking project](https://github.com/alice/tennis).

Vendor claims here come from marketing pages and are not tested. Common pattern: self-reported scores, an automatic rating, and notices by email or app. This project differs in two good ways. It avoids repeat pairings with a maximum-weight matching solver, and it treats email delivery as a verified, audited step. Few commercial tools show that level of delivery control.

## What could be done better

Ranked by value for effort.

1. **Fix the report schedule (effort: small, value: high).** Remove the ignored `timezone` key and use a UTC cron that lands in the Pacific morning. GitHub schedules are UTC only. Align README and HANDOFF.
2. **Return safe columns after admin updates (small, high).** Use the same column list for POST responses as for GET. This stops password hash and reset token fields leaving the API.
3. **Add an age cutoff to stale-run unlock (small, medium).** Unlock only runs older than a stated threshold. Today a live run could be marked failed.
4. **Make README match the hard rule (small, medium).** Pick one rule for pairing when delivery is off. The hard requirement says refuse; the README says queue.
5. **Move organizer identity to configuration (medium, medium).** Organizer emails are hardcoded in several API files. Real names remain in unused sample lists. The repo is public, so this also reduces exposure.
6. **Self-service score entry with confirmation (medium, medium).** Peer tools let players enter scores and see rank changes at once. Add an opponent confirmation step to keep data clean.
7. **Rating explanation page (small, low).** Show players why they got a pairing. Peer tools show ratings before play.

## Reuse instead of build

- **Email idempotency:** Resend already supports [idempotency keys](https://resend.com/docs/dashboard/emails/idempotency-keys) on single and batch sends. Keys last 24 hours and are at most 256 characters. The project uses stable batch keys. Because keys expire, the delivery ledger must stay the long-term source of truth. Keep it.
- **Scheduling:** Vercel Cron and GitHub schedules both exist today. Two independent paths are intentional for the watchdog. Keep them, but document UTC times in one place.
- **Rating:** The custom uncertainty-aware rating is small. A well-known Elo or Glicko library could replace it, but the league ranks by games won, so the rating only affects pairing. Low priority.
- **Whole-product alternatives:** TopDog or iTennisLadder could replace the product, but they lack the delivery audit and the league-specific pairing rules. Do not switch.
