"""
Membership and opt-in emails: the messages, who gets them, and the daily job.

Scheduled messages go through the delivery ledger in api/email.py. Each one can
be rebuilt from its ledger row (member id + period, or stage), so an uncertain
send can be reconciled. Utility module: no handler.
"""
from datetime import datetime, timedelta, timezone
from html import escape

from api.league_calendar import cycle_dates
from api.membership_rules import (
    MEMBERSHIP_PRICE, SITE, as_date, long_date, opt_in_url, renewal_notice, venmo_url,
)

RENEWAL_ACTION = 'send_renewal_notices'
DAILY_ACTION = 'membership_daily'


def _page(heading, name, body, button=None, url=None):
    from api.email import get_email_styles
    action = f"""
                <p style="text-align: center; margin: 30px 0;">
                    <a href="{escape(url)}" class="button">{button}</a>
                </p>""" if button else ''
    return f"""
    <!DOCTYPE html>
    <html>
    <head>{get_email_styles()}</head>
    <body>
        <div class="container">
            <div class="header">
                <h1>{heading}</h1>
            </div>
            <div class="content">
                <p>Hi {escape(name or 'there')},</p>
{body.replace('%BUTTON%', action)}
                <p class="signature">Net Worth Girlies</p>
            </div>
            <div class="footer">
                <p>Net Worth Tennis - East Side LA Women's Tennis League</p>
            </div>
        </div>
    </body>
    </html>
    """


def _message(to, subject, html):
    from api.email import REPLY_TO_EMAIL, SENDER_EMAIL
    return {'from': SENDER_EMAIL, 'to': [to], 'subject': subject, 'html': html, 'reply_to': REPLY_TO_EMAIL}


def opt_in_message(action, player, period):
    """Personal invitation ('send_opt_in_invitation') or final reminder."""
    dates = cycle_dates(period)
    # Dates only, never the day of the week (Ashley, December 25, 2026)
    closes = f"{dates['final'].strftime('%B')} {dates['final'].day}"
    if action == 'send_opt_in_reminder':
        heading, subject = 'Last Call!', f'Last call: want to play in {period}?'
        lead = f"<p>We haven't heard from you yet. Would you like a match in <strong>{period}</strong>?</p>"
        deadline = "Please click if you are in. We're sending matches tomorrow."
    else:
        heading, subject = f'Play in {period}?', f'Do you want to play in {period}?'
        lead = f"<p>Would you like a match in <strong>{period}</strong>? Tap the button and you're in.</p>"
        deadline = f'Please decide by 11:59 PM on <strong>{closes}</strong>. We send out matches the next day.'
    body = f"""                {lead}
%BUTTON%
                <p>{deadline}</p>
                <p>Not playing? You don't need to do anything. You stay a member, and we'll ask again next month.</p>
                <p>Changed your mind? You can opt in or withdraw on <a href="{SITE}/dashboard">your dashboard</a> until then.</p>"""
    return _message(player['email'], subject,
                    _page(heading, player.get('name'), body, "I'm in!", opt_in_url(player['id'], period)))


def renewal_message(player, stage, expires_on):
    """Renewal reminder ('31', '7', '0') or 'expired' notice."""
    day = long_date(expires_on)
    renew = f"""                <p>Membership is <strong>${MEMBERSHIP_PRICE}/year</strong>. Renew on your dashboard: tap the button to pay on Venmo, and you're renewed.</p>
%BUTTON%"""
    if stage == 'expired':
        heading, subject = 'Your Membership Has Ended', 'Your Net Worth Tennis membership has ended'
        body = f"""                <p>Your membership ended on <strong>{day}</strong>, so you won't be matched for now.</p>
{renew}
                <p>Your profile and match history are safe. When you renew, your new year starts that day, and you can opt in to matches again.</p>"""
    else:
        ends = 'ends today' if stage == '0' else 'ends soon'
        closing = ("Renew today and your next year starts when this one ends. Can't wait to play!" if stage == '0'
                   else "Renew early and you don't lose any time: your next year starts when this one ends. We hope to see you on the court!")
        heading, subject = 'Time to Renew', f'Your Net Worth Tennis membership {ends}'
        body = f"""                <p>Your membership runs through <strong>{day}</strong>{' (today)' if stage == '0' else ''}, so {'today is the last day' if stage == '0' else 'you have until then'} to renew.</p>
{renew}
                <p>{closing}</p>"""
    return _message(player['email'], subject,
                    _page(heading, player.get('name'), body, 'Renew My Membership', f'{SITE}/dashboard'))


def renewal_confirmation_message(player, expires_on, first=False):
    body = f"""                <p>Thank you! Your membership is active through <strong>{long_date(expires_on)}</strong>.</p>
                <p>Didn't finish on Venmo? <a href="{escape(venmo_url())}">Pay ${MEMBERSHIP_PRICE} here</a>.</p>
                <p>To play, opt in each month. We'll email you a button before every month starts, or you can use your dashboard.</p>
%BUTTON%"""
    heading, subject = (("You're In!", "You're in! Net Worth Tennis membership") if first
                        else ("You're Renewed!", "You're renewed! Net Worth Tennis membership"))
    return _message(player['email'], subject,
                    _page(heading, player.get('name'), body, 'Visit Your Dashboard', f'{SITE}/dashboard'))


def organizer_renewal_message(recipients, player, payment, recorded_by=None):
    """Heads-up to the organizers that a member renewed (or started a membership)."""
    first = payment.get('kind') == 'new'
    name = (player.get('name') or 'Someone').strip()
    how = (f'Entered by an organizer ({recorded_by})' if recorded_by
           else f'Confirmed "I paid" (${MEMBERSHIP_PRICE}). Please check Venmo')
    rows = ''.join(
        f'<tr><td style="padding:6px 10px;color:#999;white-space:nowrap;">{label}</td>'
        f'<td style="padding:6px 10px;">{escape(str(value))}</td></tr>'
        for label, value in (
            ('Name', name), ('Email', player.get('email') or '-'), ('Phone', player.get('phone') or '-'),
            ('Payment', how), ('Active through', long_date(payment.get('term_end'))),
        ))
    body = f"""                <p><strong>{escape(name)}</strong> just {'started a membership' if first else 'renewed'}.</p>
                <table style="width:100%;border-collapse:collapse;font-size:14px;">{rows}</table>
%BUTTON%"""
    message = _message(None, f"{'New membership' if first else 'Renewed'}: {name}"[:150],
                       _page('New Membership!' if first else 'Renewed!', 'Natalie and Ashley', body,
                             'Open the admin page', f'{SITE}/admin'))
    return {**message, 'to': list(recipients)}


# ------------------------------------------------------------------ recipients
def opt_in_recipients(table, period, today):
    """Active members who have not answered for this month (yes or no)."""
    from api.membership_store import load_answers, load_eligible_players
    eligible, error = load_eligible_players(table, today)
    if error:
        return None, error
    answers, error = load_answers(table, period)
    if error:
        return None, error
    return [player for player, _ in eligible if player['id'] not in answers and player.get('email')], None


def renewal_logical_id(stage, expires_on, player_id):
    return f'{stage}|{expires_on}|{player_id}'


def renewal_recipients(table, today):
    """[(logical_id, player, stage, expires_on)] still owed a notice today."""
    from api.membership_rules import is_league_player
    from api.membership_store import load_memberships
    players = table('players').select('id,name,email,is_active,membership_tier').eq('is_active', True).execute()
    if players.error:
        return None, f'Failed to load players: {players.error}'
    memberships, error = load_memberships(table)
    if error:
        return None, error
    # Anything already claimed under the same stage and expiration date is done.
    # A row that failed was never accepted, so it is tried again.
    since = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    ledger = table('email_delivery_log').select('message_key,delivery_status')\
        .eq('action', RENEWAL_ACTION).gte('created_at', since).execute()
    if ledger.error:
        return None, f'Failed to load sent renewal notices: {ledger.error}'
    done = {
        row['message_key'].split(':', 2)[2]
        for row in ledger.data or [] if row.get('delivery_status') != 'failed'
    }
    due = []
    for player in players.data or []:
        membership = memberships.get(player['id'])
        stage = renewal_notice(membership, today) if is_league_player(player) and player.get('email') else None
        if not stage:
            continue
        expires_on = as_date(membership['expires_on']).isoformat()
        logical_id = renewal_logical_id(stage, expires_on, player['id'])
        if logical_id not in done:
            due.append((logical_id, player, stage, expires_on))
    return due, None


# ------------------------------------------------------------------- reconcile
def rebuild_messages(table, action, period, rows):
    """The original messages for ledger rows, in the order given, or an error."""
    prefix = f'{action}:{period}:'
    ids = [str(row.get('message_key', ''))[len(prefix):] for row in rows]
    parsed = [logical.split('|') if action == RENEWAL_ACTION else [logical] for logical in ids]
    if any(len(parts) != (3 if action == RENEWAL_ACTION else 1) or not parts[-1] for parts in parsed):
        return None, 'Delivery row has an invalid message key'
    found = table('players').select('id,name').in_('id', sorted({parts[-1] for parts in parsed})).execute()
    if found.error:
        return None, f'Failed to load members: {found.error}'
    names = {player['id']: player.get('name') for player in found.data or []}
    messages = []
    for row, parts in zip(rows, parsed):
        if parts[-1] not in names or not row.get('recipient_emails'):
            return None, 'A member in this batch no longer exists'
        player = {'id': parts[-1], 'name': names[parts[-1]], 'email': row['recipient_emails'][0]}
        messages.append(renewal_message(player, parts[0], parts[1]) if action == RENEWAL_ACTION
                        else opt_in_message(action, player, period))
    return messages, None


# ------------------------------------------------------------------- daily job
def daily_label(day, afternoon=False):
    """Names one run. The two runs of a day must never share a delivery key."""
    return day.isoformat() + ('-pm' if afternoon else '')


def run_daily(table, rpc, today, afternoon=False):
    """Start the new season on time, then send the renewal notices due today.

    Resend's free plan allows 100 emails per UTC day, and that day ends at
    4 PM PST. The morning run sends only the last-day notices. The afternoon
    run, after the limit resets, sends everything still due, so the 31-day,
    7-day and expired notices never share a limit with that morning's
    invitations or match emails.

    Returns (result, error). Each run happens once a day behind a database
    lock; a missed run is caught up by the next one.
    """
    from api.email import _deliver_scheduled_batches
    from api.reliability import try_start_run, update_run

    label = daily_label(today, afternoon)
    run_id, lock_error = try_start_run(DAILY_ACTION, label, {'source': 'api/system'})
    if lock_error:
        return ({'outcome': 'already_complete', 'sent': 0}, None) if 'already exists' in lock_error else (None, lock_error)
    if not run_id:
        return None, 'Could not get the database lock; nothing was sent'

    def fail(message):
        update_run(run_id, 'failed_terminal', error={'message': message})
        return None, message

    try:
        season = rpc('start_season', {'p_season': today.year})
        if season.error:
            return fail(f'Could not check the season: {season.error}')
        due, error = renewal_recipients(table, today)
        if error:
            return fail(error)
        if not afternoon:
            due = [item for item in due if item[2] == '0']
        delivery = _deliver_scheduled_batches(
            RENEWAL_ACTION, label, 'renewal_notice',
            [{'logical_id': key, 'recipient_emails': [player['email']]} for key, player, _, _ in due],
            [renewal_message(player, stage, expires_on) for _, player, stage, expires_on in due],
            run_id=run_id,
        )
        if not delivery['success']:
            return fail(f"Renewal emails failed: {(delivery['errors'] or ['unknown error'])[0]}")
        result = {
            'season_started': season.data == [True],
            'due': len(due),
            'outcome': delivery['outcome'],
            'sent': delivery['sent'],
            'would_send': delivery.get('would_send', 0),
            'reconciliation_required': delivery['reconciliation_required'],
        }
        update_run(run_id, 'succeeded', summary=result)
        return result, None
    except Exception as exc:
        print(f'Membership daily job failed: {exc}')
        return fail(f'Unexpected error: {type(exc).__name__}')
