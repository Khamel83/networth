"""
The league calendar: paused months and the monthly opt-in / pairing dates.

A month with no pairings is a production incident unless that exact month is
listed in PAUSED_PERIODS. Add a month only on an organizer's explicit decision,
and record the decision in RUNBOOK.md. Workflows read both lists from
GET /api/email so that the site, the watchdog, and GitHub Actions cannot
disagree.
"""
from datetime import date, datetime, timedelta

# Organizer decision, November 2026: no December matches; the
# league restarts with January 2027 pairings.
PAUSED_PERIODS = frozenset({'December 2026'})

# Normal month: invitation five days before the previous month ends, final
# reminder on that month's last day, pairings on the 1st.
INVITE_DAYS_BEFORE_MONTH_END = 5

# One-time dates for a single month (2027 PRD: first pairings January 4).
# Each date here also needs its own cron line in biweekly-emails.yml.
SPECIAL_CYCLES = {
    'January 2027': {
        'invite': date(2026, 12, 31),
        'final': date(2027, 1, 3),
        'pairings': date(2027, 1, 4),
    },
}


def period_label(day):
    return day.strftime('%B %Y')


def _month_start(label):
    return datetime.strptime(label, '%B %Y').date()


def is_paused_period(label):
    return label in PAUSED_PERIODS


def next_period(label):
    start = _month_start(label)
    return period_label((start + timedelta(days=32)).replace(day=1))


def cycle_dates(label):
    """{'invite', 'final', 'pairings'} dates for one month's matches."""
    if label in SPECIAL_CYCLES:
        return dict(SPECIAL_CYCLES[label])
    start = _month_start(label)
    last_day = start - timedelta(days=1)
    return {
        'invite': last_day - timedelta(days=INVITE_DAYS_BEFORE_MONTH_END),
        'final': last_day,
        'pairings': start,
    }


def open_cycle(today):
    """The month members can opt in to today.

    Opt-in closes at the end of the day before pairings. On pairing day the
    next month opens, and paused months are passed over.
    """
    label = period_label(today)
    while is_paused_period(label) or cycle_dates(label)['pairings'] <= today:
        label = next_period(label)
    return label


def special_cycles_json():
    return {
        label: {name: day.isoformat() for name, day in dates.items()}
        for label, dates in SPECIAL_CYCLES.items()
    }


# League emails are always about their own period_label month. Pairings are
# refused in pairings.py.
LEAGUE_EMAIL_ACTIONS = frozenset({
    'send_opt_in_invitation',
    'send_opt_in_reminder',
    'send_midmonth_reminders',
})


def paused_month_for_league_email(action, label):
    """Return the paused month a league email would be about, or None.

    Raises ValueError when ``label`` does not look like "November 2026".
    """
    if action not in LEAGUE_EMAIL_ACTIONS:
        return None
    month = period_label(_month_start(label))
    return month if is_paused_period(month) else None


def current_season(table):
    """The season (year) the member pages show. start_season() moves it, each January 1."""
    state = table('season_state').select('current_season').execute()
    if state.error or not state.data:
        raise RuntimeError(f'Could not read the season: {state.error}')
    return state.data[0]['current_season']


def in_season(row, season):
    """True when a match or pairing belongs to this season ("January 2027" -> 2027)."""
    return str(row.get('period_label') or '').strip().endswith(str(season))
