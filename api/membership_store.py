"""
Database reads and writes for memberships and monthly opt-in.

Every read returns (data, error) and callers must check error: a failed query
must never look like "nobody is a member". Utility module: no handler.
"""
from api.league_calendar import cycle_dates, next_period, open_cycle, period_label
from api.membership_rules import (
    MEMBERSHIP_PRICE, RENEWAL_WINDOW_DAYS, STATUS_LABELS,
    is_active_on, is_league_player, league_today, membership_view, report_columns, report_csv,
)

PAYMENT_COLUMNS = 'id,player_id,amount,confirmed_on,status,kind,term_start,term_end,verified_at,created_at'


def load_memberships(table):
    result = table('memberships').select('player_id,start_date,expires_on,needs_review,review_reason').execute()
    if result.error:
        return None, f'Failed to load memberships: {result.error}'
    return {row['player_id']: row for row in result.data or []}, None


def load_answers(table, period):
    """{player_id: True|False} for one month. A missing player has not answered."""
    result = table('match_participation').select('player_id,opted_in').eq('period_label', period).execute()
    if result.error:
        return None, f'Failed to load {period} opt-ins: {result.error}'
    return {row['player_id']: bool(row['opted_in']) for row in result.data or []}, None


def _latest_valid(payments):
    """Latest payment that bought a term. An old social fee (no term) does not count."""
    return next((p for p in payments if p.get('status') != 'rejected'
                 and not (p.get('kind') == 'migrated' and not p.get('term_end'))), None)


def load_member(table, player_id, today=None):
    """One member's own membership + opt-in state, for the dashboard."""
    today = today or league_today()
    period = open_cycle(today)
    membership = table('memberships').select('*').eq('player_id', player_id).execute()
    payments = table('membership_payments').select(PAYMENT_COLUMNS).eq('player_id', player_id)\
        .order('created_at', desc=True).execute()
    answer = table('match_participation').select('opted_in').eq('player_id', player_id).eq('period_label', period).execute()
    for result in (membership, payments, answer):
        if result.error:
            return None, f'Failed to load membership: {result.error}'
    row = membership.data[0] if membership.data else None
    return {
        'membership': membership_view(row, _latest_valid(payments.data or []), today),
        'participation': {
            **cycle_view(period, bool(answer.data and answer.data[0].get('opted_in'))),
            # False: the membership ends before pairings, so opting in is not enough
            'membership_covers': is_active_on(row, cycle_dates(period)['pairings']),
        },
    }, None


def cycle_view(period, opted_in):
    dates = cycle_dates(period)
    return {
        'period': period,
        'opted_in': opted_in,
        'closes_on': dates['final'].isoformat(),
        'pairings_on': dates['pairings'].isoformat(),
    }


def record_payment(rpc, player_id, recorded_by=None, paid_on=None):
    """Start or extend a membership. recorded_by=None means the member said "I paid"."""
    result = rpc('record_membership_payment', {
        'p_player_id': player_id,
        'p_paid_on': (paid_on or league_today()).isoformat(),
        'p_amount': MEMBERSHIP_PRICE,
        'p_window_days': RENEWAL_WINDOW_DAYS,
        'p_recorded_by': recorded_by,
    })
    if result.error:
        return None, str(result.error)
    data = result.data
    payment = data[0] if isinstance(data, list) and data else data
    return (payment, None) if payment else (None, 'No payment returned')


def set_participation(rpc, player_id, period, opted_in, source):
    """(saved, error). saved is False when that month's pairings already exist."""
    result = rpc('set_participation', {
        'p_player_id': player_id, 'p_period': period, 'p_opted_in': opted_in, 'p_source': source,
    })
    if result.error:
        return None, str(result.error)
    data = result.data
    return (data[0] if isinstance(data, list) and data else data) is True, None


def load_eligible_players(table, today):
    """League players whose membership is active on `today`: [(player, membership)]."""
    players = table('players').select('id,name,email,is_active,membership_tier').eq('is_active', True).execute()
    if players.error:
        return None, f'Failed to load players: {players.error}'
    memberships, error = load_memberships(table)
    if error:
        return None, error
    return [
        (player, memberships.get(player['id']))
        for player in players.data or []
        if is_league_player(player) and is_active_on(memberships.get(player['id']), today)
    ], None


def build_membership_report(table, today=None):
    """Every member who was not removed, active or expired. Used by the admin
    page, the CSV download, and the monthly email, so they always agree."""
    today = today or league_today()
    this_month, upcoming = period_label(today), open_cycle(today)
    if upcoming == this_month:       # before a late cycle's pairings (January 2027)
        upcoming = next_period(this_month)
    players = table('players').select(
        'id,name,email,phone,created_at,rank,total_games,is_active,is_admin,membership_tier'
    ).eq('is_active', True).order('name').execute()
    if players.error:
        return None, f'Failed to load members: {players.error}'
    memberships, error = load_memberships(table)
    if error:
        return None, error
    payments = table('membership_payments').select(PAYMENT_COLUMNS).order('created_at', desc=True).execute()
    if payments.error:
        return None, f'Failed to load payments: {payments.error}'
    history = {}
    for payment in payments.data or []:
        history.setdefault(payment['player_id'], []).append(payment)
    now_in, error = load_answers(table, this_month)
    if error:
        return None, error
    next_in, error = load_answers(table, upcoming)
    if error:
        return None, error

    rows = []
    for p in players.data or []:
        if p.get('membership_tier') == 'admin':
            continue
        membership = memberships.get(p['id'])
        view = membership_view(membership, _latest_valid(history.get(p['id'], [])), today)
        rows.append({
            'id': p['id'], 'name': p.get('name'), 'email': p.get('email'), 'phone': p.get('phone'),
            'membership_tier': p.get('membership_tier'),
            'joined_on': league_date(p.get('created_at')),
            **view,
            'status_label': STATUS_LABELS[view['status']],
            'review_reason': (membership or {}).get('review_reason'),
            'payment_confirmed': bool(view['payment_confirmed_on']),
            'opted_in_now': now_in.get(p['id'], False),
            'opted_in_next': next_in.get(p['id'], False),
            # No standing until the first game of the season is won
            'season_rank': p.get('rank') if p.get('membership_tier') == 'player' and p.get('total_games') else None,
            'season_games': p.get('total_games') or 0,
            'payments': history.get(p['id'], []),
        })
    columns = report_columns(this_month, upcoming)
    return {
        'as_of': today.isoformat(),
        'this_month': this_month,
        'upcoming': upcoming,
        'open_cycle': open_cycle(today),
        'members': rows,
        'csv': report_csv(columns, rows),
        'filename': f'networth-members-{today.isoformat()}.csv',
    }, None


def league_date(timestamp):
    """The Los Angeles calendar date of a stored UTC timestamp."""
    if not timestamp:
        return None
    from datetime import datetime
    from api.membership_rules import LEAGUE_TZ
    parsed = datetime.fromisoformat(str(timestamp).replace('Z', '+00:00'))
    return (parsed.astimezone(LEAGUE_TZ) if parsed.tzinfo else parsed).date().isoformat()
