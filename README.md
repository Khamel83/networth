# Net Worth Tennis

The website and autopilot of a women's tennis ladder on LA's East Side: https://www.networthtennis.com

## What it does

1. A member joins, pays $50 a year by Venmo, and is active at once.
2. Each month members get an email and say whether they want to play.
3. The site pairs the members who said yes and emails each pair.
4. The players set up their own match and enter the score.
5. Standings count games won. They restart each January.

Two organizers run the league from `/admin`: members, payments, pairings, scores and a monthly report. Nobody has to start anything by hand.

## How it is built

```
public/      static pages; shared styles in css/base.css
api/         Python functions on Vercel (at most 12)
migrations/  database changes, in order; supabase-final-setup.sql is the base
.github/     scheduled jobs and tests
```

- **Vercel** serves the pages and the functions, and deploys each merge to `master`.
- **Supabase** holds members, matches and email records. Only the server can read it.
- **Resend** sends the email.
- Members sign in with email and password. Standings, scores and profiles need a sign-in.

## What runs by itself

GitHub Actions starts each league job. GitHub can be late or skip one, so an evening backup on Vercel runs what is missing, and a morning watchdog checks the records and emails the owner if something is wrong. The schedule and the failure table are in [RUNBOOK.md](RUNBOOK.md).

## How pairings are made

Two people who asked not to play each other are never paired. After that the solver pairs as many members as possible, then avoids repeat pairings, then prefers similar results. If the count is odd, one organizer sits out, in turns. The reasons are in [docs/adr](docs/adr).

## Set up

`.env.example` lists every setting. Email is off unless `EMAIL_DELIVERY_MODE=live`.

```bash
pip install -r requirements.txt -r requirements-ci.txt
python3 -m pytest -q                    # never touches the network
python3 -m http.server -d public 8000   # pages only; /dashboard.html?test and /profiles.html?preview=1 show sample data
```

## Safe checks

These only read:

```bash
curl https://www.networthtennis.com/api/system   # site and database
curl https://www.networthtennis.com/api/email    # delivery mode, paused months, next dates
```

## Documents

| File | For |
|---|---|
| [RUNBOOK.md](RUNBOOK.md) | Running the league and fixing problems |
| [CLAUDE.md](CLAUDE.md), [AGENTS.md](AGENTS.md) | Rules for coding agents |
| [CONTEXT.md](CONTEXT.md) | Words and decisions |
| [TODO.md](TODO.md), [HANDOFF.md](HANDOFF.md) | Open work and current state |
