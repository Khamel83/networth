# Rolling annual memberships

Status: replaced. On December 23, 2026 the owner asked to build Ashley's 2027 requirements on branch `feat/2027-memberships`. Rules are in `CLAUDE.md` (Memberships). They differ from the notes below: join dates are backdated.

## The idea

Each member gets 12 months from when they pay, instead of everyone renewing in January. Members get reminders before their anniversary. A January recruitment push and the two Grand Slam watch parties stay.

## What Ashley needs to consider

- What a lapsed member keeps and loses: WhatsApp, watch parties and clinics. The site lists WhatsApp as a paid benefit of both tiers.
- What the reminders say, how early they start, and how much leeway someone gets.
- How to present the 2027 reset, and whether late-2026 payers get credit so nobody feels they paid twice.
- How a lapsed member comes back.
- How recruitment and renewals fit together in January.

## What is settled

- Organizers record one thing per member: the payment date. They can keep it wherever they like.
- 2027 is the fresh start. No backdating to join dates, and nothing gets cleared.
- Social Butterflies expire when their paid period ends, like Players.
- January stays as it is until the design is agreed.

## Build notes

- Turn each payment date into an expiry date, for both tiers. Keep expiry separate from Remove and Pause.
- Send reminders in Ashley's wording, after separate approval for live sending.
- Add expired and expiring members to the monthly report. WhatsApp cleanup stays manual.
- Stop matching lapsed Players and stop their "are you playing?" emails, with the agreed leeway.
- Today's Paid box has no date, and the runbook says to clear it each year. Retire that step when this ships.

Keep member data out of this file: the repo is public.
