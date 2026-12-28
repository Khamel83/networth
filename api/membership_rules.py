"""
2027 membership rules: price, term, status, reminders, opt-in links, report.

Settings an organizer may change are at the top. No HTTP and no database here,
so every rule can be tested with plain dates. Utility module: no handler.
"""
import csv
import hashlib
import hmac
import io
import os
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

# ------------------------------------------------------------------- settings
MEMBERSHIP_PRICE = 50
VENMO_HANDLE = 'NCOFFEN'
# Every membership ends on the last day of a month, so 31 days before is the day
# before that month starts (December 31 for January) or a little earlier.
RENEWAL_REMINDER_DAYS = (31, 7, 0)   # days before the expiration date
RENEWAL_WINDOW_DAYS = 45             # how early "Renew" opens; also stops double renewals
EXPIRED_NOTICE_WINDOW_DAYS = 7       # send the "expired" email at most this late
# No automatic renewal email before this day: the founders' own announcement
# goes out first (2027 PRD, section 8). It matches the first opt-in invitation.
RENEWAL_EMAILS_START = date(2026, 12, 31)

LEAGUE_TZ = ZoneInfo('America/Los_Angeles')
SITE = 'https://www.networthtennis.com'


def league_today(now=None):
    """Today's date in Los Angeles. Vercel runs in UTC."""
    return (now or datetime.now(LEAGUE_TZ)).astimezone(LEAGUE_TZ).date()


def as_date(value):
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def add_year(day):
    """Same day next year (Feb 29 -> Feb 28), matching Postgres."""
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def month_end(day):
    """Last day of that month, matching month_end() in migration 11."""
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def term_end(start):
    """A year, then to the end of that month: January 9, 2026 -> January 31, 2027."""
    return month_end(add_year(start))


def long_date(day):
    day = as_date(day)
    return f"{day.strftime('%B')} {day.day}, {day.year}" if day else ''


def venmo_url():
    """Venmo with the amount and note filled in (same link as public/join.html)."""
    query = urlencode({
        'txn': 'pay', 'amount': f'{MEMBERSHIP_PRICE:.2f}', 'note': 'Net Worth Tennis membership',
    }, quote_via=quote)
    return f'https://venmo.com/u/{VENMO_HANDLE.lower()}?{query}'


# --------------------------------------------------------------------- status
def is_active_on(membership, day):
    """Active from the start date through the expiration date, both included."""
    expires = as_date((membership or {}).get('expires_on'))
    return bool(expires and expires >= day)


def membership_status(membership, today):
    """'active' | 'expired' | 'pending' (no "I paid" yet) | 'review' (paid
    before 2027, but the dates are unknown and an organizer must set them)."""
    membership = membership or {}
    if is_active_on(membership, today):
        return 'active'
    if as_date(membership.get('expires_on')):
        return 'expired'
    return 'review' if membership.get('needs_review') else 'pending'


def current_term_start(membership, today):
    """Start of the term that contains today, after any early renewals."""
    start = as_date((membership or {}).get('start_date'))
    expires = as_date((membership or {}).get('expires_on'))
    if not start or not expires:
        return None
    while term_end(start) <= today and term_end(start) < expires:
        start = term_end(start)
    return start


def membership_view(membership, payment, today):
    """The one shape every endpoint returns for a membership.

    ``payment`` is the member's latest payment that was not rejected, or None.
    """
    membership, payment = membership or {}, payment or {}
    expires = as_date(membership.get('expires_on'))
    days_left = (expires - today).days if expires else None
    start = current_term_start(membership, today)
    confirmed, verified = payment.get('confirmed_on'), payment.get('verified_at')
    return {
        'status': membership_status(membership, today),
        'start_date': start.isoformat() if start else None,
        'expires_on': expires.isoformat() if expires else None,
        'days_left': days_left,
        'can_renew': days_left is None or days_left <= RENEWAL_WINDOW_DAYS,
        'needs_review': bool(membership.get('needs_review')),
        'payment_id': payment.get('id'),
        'payment_kind': payment.get('kind'),
        'payment_confirmed_on': str(confirmed)[:10] if confirmed else None,
        'payment_verified': payment.get('status') == 'verified',
        'payment_verified_on': str(verified)[:10] if verified else None,
        'price': MEMBERSHIP_PRICE,
        'venmo_url': venmo_url(),
    }


def is_league_player(player):
    """A real playing account: not removed, not a legacy social or admin account."""
    return bool(player.get('is_active')) and player.get('membership_tier') == 'player'


# ------------------------------------------------------------ renewal reminders
def renewal_notice(membership, today):
    """The one notice this member should have had by today, or None.

    Returns '31', '7', '0' or 'expired'. A missed day is caught up by the next
    run, and the ledger key (stage + expiration date) stops a second copy. A
    renewal moves the expiration date, so the old reminders simply stop.
    """
    expires = as_date((membership or {}).get('expires_on'))
    if not expires or today < RENEWAL_EMAILS_START:
        return None
    days_left = (expires - today).days
    if days_left < 0:
        return 'expired' if -days_left <= EXPIRED_NOTICE_WINDOW_DAYS else None
    due = [days for days in RENEWAL_REMINDER_DAYS if days_left <= days]
    return str(min(due)) if due else None


# --------------------------------------------------------------- opt-in links
def opt_in_token(player_id, period_label):
    """Signature for one member and one month. It can only change that opt-in.

    Derived from CRON_SECRET under its own label, so there is no extra secret
    to manage and a token never reveals or doubles as the secret itself.
    """
    secret = os.environ.get('CRON_SECRET', '').strip()
    if not secret:
        raise RuntimeError('CRON_SECRET not configured')
    message = f'networth-opt-in-v1|{player_id}|{period_label}'.encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def valid_opt_in_token(player_id, period_label, token):
    return hmac.compare_digest(opt_in_token(player_id, period_label).encode(), str(token or '').encode())


def opt_in_url(player_id, period_label):
    query = urlencode({'m': player_id, 'p': period_label, 't': opt_in_token(player_id, period_label)})
    return f'{SITE}/opt-in?{query}'


# --------------------------------------------------------------------- report
STATUS_LABELS = {
    'active': 'Active', 'expired': 'Expired',
    'pending': 'Pending payment confirmation', 'review': 'Dates need review',
}


def report_columns(this_month, upcoming):
    return (
        ('name', 'Member name'),
        ('email', 'Email address'),
        ('phone', 'Phone number'),
        ('joined_on', 'Original join date'),
        ('start_date', 'Current membership start date'),
        ('expires_on', 'Membership expiration date'),
        ('status_label', 'Membership status'),
        ('payment_confirmed', 'Payment confirmation ("I paid")'),
        ('payment_confirmed_on', 'Payment confirmation date'),
        ('payment_verified', 'Administrator verification'),
        ('opted_in_now', f'Opted in: {this_month}'),
        ('opted_in_next', f'Opted in: {upcoming}'),
        ('season_rank', 'Current annual standing'),
        ('season_games', 'Games won this season'),
    )


def report_csv(columns, rows):
    """CSV text that is safe to open in Excel (no cell can become a formula)."""
    def cell(value):
        if isinstance(value, bool):
            return 'Yes' if value else 'No'
        text = '' if value is None else str(value)
        return f"'{text}" if text.lstrip()[:1] in ('=', '+', '-', '@') or text[:1] in ('\t', '\r') else text
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([label for _, label in columns])
    for row in rows:
        writer.writerow([cell(row.get(key)) for key, _ in columns])
    return out.getvalue()
