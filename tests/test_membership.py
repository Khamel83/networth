"""Rules, calendar, member endpoint, renewal emails and admin actions. No network."""
import csv
import io
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api import league_calendar as cal          # noqa: E402
from api import membership_rules as rules       # noqa: E402
from api import membership_store as store       # noqa: E402

SECRET = 'test-cron-secret'


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv('CRON_SECRET', SECRET)
    monkeypatch.setenv('EMAIL_DELIVERY_MODE', 'disabled')


class DB:
    """In-memory stand-in for the Supabase client: filters, order, write."""
    def __init__(self, **tables):
        self.tables = tables
        self.errors = {}

    def __call__(self, name):
        return Query(self, name)


class Query:
    def __init__(self, db, name):
        self.db, self.name, self.filters, self.values, self.sort = db, name, [], None, None

    def select(self, *_): return self
    def limit(self, *_): return self
    def returning(self, *_): return self
    def eq(self, col, val): self.filters.append(lambda r: r.get(col) == val); return self
    def gte(self, col, val): return self
    def in_(self, col, vals): self.filters.append(lambda r: r.get(col) in vals); return self
    def order(self, col, desc=False, **_): self.sort = (col, desc); return self
    def update(self, values): self.values = values; return self

    def insert(self, row):
        self.db.tables.setdefault(self.name, []).append(row)
        return SimpleNamespace(data=[row], error=None, execute=lambda: None)

    def execute(self):
        if self.name in self.db.errors:
            return SimpleNamespace(data=[], error=self.db.errors[self.name])
        rows = [r for r in self.db.tables.get(self.name, []) if all(f(r) for f in self.filters)]
        if self.values is not None:
            for r in rows:
                r.update(self.values)
        if self.sort:
            rows = sorted(rows, key=lambda r: str(r.get(self.sort[0]) or ''), reverse=self.sort[1])
        return SimpleNamespace(data=rows, error=None)


def player(pid, **over):
    return {'id': pid, 'name': pid.title(), 'email': f'{pid}@example.net', 'phone': '323', 'is_active': True,
            'membership_tier': 'player', 'created_at': '2026-01-10T18:00:00+00:00', 'rank': 1, 'total_games': 9, **over}


def term(pid, expires, **over):
    return {'player_id': pid, 'start_date': '2026-01-10', 'expires_on': expires, 'needs_review': False,
            'review_reason': None, **over}


# ------------------------------------------------------------ rules + calendar
def test_january_2027_dates_and_normal_months():
    assert cal.cycle_dates('January 2027') == {
        'invite': date(2026, 12, 31), 'final': date(2027, 1, 3), 'pairings': date(2027, 1, 4)}
    assert cal.cycle_dates('February 2027') == {
        'invite': date(2027, 1, 26), 'final': date(2027, 1, 31), 'pairings': date(2027, 2, 1)}
    assert cal.cycle_dates('March 2027')['invite'] == date(2027, 2, 23)


@pytest.mark.parametrize('today, period', [
    (date(2026, 12, 23), 'January 2027'), (date(2027, 1, 3), 'January 2027'),
    (date(2027, 1, 4), 'February 2027'), (date(2027, 1, 31), 'February 2027'),
    (date(2027, 2, 1), 'March 2027'),
])
def test_open_cycle_closes_the_day_before_pairings(today, period):
    assert cal.open_cycle(today) == period


@pytest.mark.parametrize('days, stage', [
    (32, None), (31, '31'), (20, '31'), (7, '7'), (3, '7'), (0, '0'), (-1, 'expired'), (-7, 'expired'), (-8, None),
])
def test_renewal_stage_by_days_left(days, stage):
    today = date(2027, 6, 1)
    assert rules.renewal_notice(term('a', str(today + timedelta(days=days))), today) == stage


def test_every_term_runs_to_the_end_of_its_month():
    assert rules.term_end(date(2026, 1, 9)) == date(2027, 1, 31)
    assert rules.term_end(date(2027, 1, 31)) == date(2028, 1, 31)
    assert rules.term_end(date(2027, 2, 3)) == date(2028, 2, 29)
    assert rules.term_end(date(2028, 2, 29)) == date(2029, 2, 28)
    assert rules.term_end(date(2026, 12, 6)) == date(2027, 12, 31)


def test_january_members_in_the_2027_launch():
    m = {'start_date': '2026-01-09', 'expires_on': '2027-01-31'}
    # Renew is open before the founders' announcement, and the first email is December 31
    assert rules.membership_view(m, None, date(2026, 12, 27))['can_renew'] is True
    assert [rules.renewal_notice(m, day) for day in (
        date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 24), date(2027, 1, 31), date(2027, 2, 1),
    )] == [None, '31', '7', '0', 'expired']
    # The free weeks belong to the year that is ending
    free_weeks = rules.membership_view(m, None, date(2027, 1, 20))
    assert free_weeks['status'] == 'active' and free_weeks['start_date'] == '2026-01-09'
    renewed = rules.membership_view({**m, 'expires_on': '2028-01-31'}, None, date(2027, 2, 1))
    assert renewed['start_date'] == '2027-01-31' and renewed['can_renew'] is False


def test_no_renewal_mail_before_the_announcement_or_for_unknown_dates():
    before = rules.RENEWAL_EMAILS_START - timedelta(days=1)
    assert rules.renewal_notice(term('a', '2027-01-09'), before) is None
    assert rules.renewal_notice(term('a', None, needs_review=True), date(2027, 6, 1)) is None
    assert rules.renewal_notice(None, date(2027, 6, 1)) is None


def test_opt_in_token_is_bound_to_member_and_month():
    token = rules.opt_in_token('a', 'January 2027')
    assert rules.valid_opt_in_token('a', 'January 2027', token)
    assert not rules.valid_opt_in_token('b', 'January 2027', token)
    assert not rules.valid_opt_in_token('a', 'February 2027', token)
    for bad in (None, '', 'x', 5, 'é'):
        assert not rules.valid_opt_in_token('a', 'January 2027', bad)


def test_opt_in_token_fails_closed_without_the_secret(monkeypatch):
    token = rules.opt_in_token('a', 'January 2027')
    monkeypatch.delenv('CRON_SECRET')
    with pytest.raises(RuntimeError):
        rules.valid_opt_in_token('a', 'January 2027', token)


# ------------------------------------------------------------ report
def test_report_has_every_column_and_both_active_and_expired():
    db = DB(
        players=[player('amy'), player('bea', name='=HYPERLINK("x")'), player('cat'),
                 player('org', membership_tier='admin')],
        memberships=[term('amy', '2027-12-01'), term('bea', '2027-01-01'), term('cat', None, needs_review=True)],
        membership_payments=[{'id': 'p', 'player_id': 'amy', 'status': 'verified', 'confirmed_on': '2026-12-01',
                              'kind': 'renewed', 'amount': 50, 'created_at': '2026-12-01'}],
        match_participation=[{'player_id': 'amy', 'period_label': 'March 2027', 'opted_in': True}],
    )
    report, error = store.build_membership_report(db, date(2027, 2, 10))
    assert error is None
    assert report['upcoming'] == 'March 2027'
    by = {m['id']: m for m in report['members']}
    assert set(by) == {'amy', 'bea', 'cat'}
    assert by['amy']['status'] == 'active' and by['amy']['payment_verified'] and by['amy']['opted_in_next']
    assert by['bea']['status'] == 'expired' and by['cat']['status'] == 'review'
    rows = list(csv.reader(io.StringIO(report['csv'])))
    assert len(rows) == 4 and len({len(r) for r in rows}) == 1
    assert not any(cell.startswith('=') for row in rows for cell in row)


@pytest.mark.parametrize('broken', ['players', 'memberships', 'membership_payments', 'match_participation'])
def test_report_never_hides_a_failed_query(broken):
    db = DB(players=[player('amy')])
    db.errors[broken] = 'HTTP 500'
    report, error = store.build_membership_report(db, date(2027, 2, 10))
    assert report is None and error


# ------------------------------------------------------------ member endpoint
def call(db, body=None, rpc=None, today=date(2027, 1, 2), email='amy@example.net'):
    import api.membership as membership
    h = membership.handler(Mock(), None, None)
    h.send_response, h.send_header, h.end_headers, h.wfile = Mock(), Mock(), Mock(), io.BytesIO()
    raw = json.dumps(body or {}).encode()
    h.rfile = io.BytesIO(raw)
    h.headers = {'Authorization': 'Bearer s', 'Content-Length': str(len(raw))}
    with patch('api.supabase_http.table', db), patch('api.supabase_http.rpc', rpc or Mock()), \
            patch('api.auth.verify_session', return_value=email), \
            patch.object(membership, 'league_today', return_value=today), \
            patch.object(store, 'league_today', return_value=today):
        h.do_GET() if body is None else h.do_POST()
    return h.send_response.call_args[0][0], json.loads(h.wfile.getvalue())


def saved(value=True):
    return Mock(return_value=SimpleNamespace(data=[value], error=None))


def link(pid='amy', period='January 2027'):
    return {'member': pid, 'period': period, 'token': rules.opt_in_token(pid, period)}


def test_dashboard_shows_membership_and_default_not_participating():
    status, data = call(DB(players=[player('amy')], memberships=[term('amy', '2027-01-20')]))
    assert status == 200
    assert data['membership']['status'] == 'active'
    assert data['participation'] == {'period': 'January 2027', 'opted_in': False, 'closes_on': '2027-01-03',
                                     'pairings_on': '2027-01-04', 'membership_covers': True}


def test_email_link_opts_in_without_a_login_and_can_withdraw():
    db, rpc = DB(players=[player('amy')], memberships=[term('amy', '2027-06-01')]), saved()
    status, data = call(db, {'action': 'opt_in', **link()}, rpc, email=None)
    assert status == 200 and data['participation']['opted_in'] is True
    assert rpc.call_args[0] == ('set_participation', {
        'p_player_id': 'amy', 'p_period': 'January 2027', 'p_opted_in': True, 'p_source': 'email'})
    status, data = call(db, {'action': 'opt_out', **link()}, rpc, email=None)
    assert status == 200 and data['participation']['opted_in'] is False


def test_bad_link_changes_nothing():
    rpc = saved()
    status, _ = call(DB(players=[player('amy'), player('bea')]),
                     {'action': 'opt_in', **link('amy'), 'member': 'bea'}, rpc, email=None)
    assert status == 403
    rpc.assert_not_called()


def test_expired_or_unknown_members_cannot_opt_in():
    for memberships in ([term('amy', '2027-01-01')], [term('amy', None, needs_review=True)], []):
        rpc = saved()
        status, _ = call(DB(players=[player('amy')], memberships=memberships), {'action': 'opt_in'}, rpc)
        assert status == 403
        rpc.assert_not_called()


def test_opt_in_closes_with_pairings():
    db, rpc = DB(players=[player('amy')], memberships=[term('amy', '2027-06-01')]), saved()
    status, _ = call(db, {'action': 'opt_in', **link()}, rpc, today=date(2027, 1, 4), email=None)
    assert status == 409
    rpc.assert_not_called()
    status, _ = call(db, {'action': 'opt_in', **link()}, saved(False), email=None)   # pairings already exist
    assert status == 409


def test_i_paid_activates_without_an_organizer():
    payment = {'id': 'p', 'kind': 'renewed', 'term_end': '2028-01-20'}
    rpc = saved(payment)
    db = DB(players=[player('amy')], memberships=[term('amy', '2028-01-20')])
    with patch('api.email.send_email', return_value={'sent': True}) as send:
        status, data = call(db, {'action': 'confirm_payment'}, rpc)
    assert status == 200 and data['membership']['status'] == 'active' and data['confirmation_email_sent'] is True
    name, params = rpc.call_args[0]
    assert name == 'record_membership_payment' and params['p_recorded_by'] is None and params['p_amount'] == 50
    (to, _, html), (notice_to, notice_subject, notice_html) = (c[0] for c in send.call_args_list)
    assert to == 'amy@example.net' and 'January 20, 2028' in html
    from api.email import ORGANIZER_EMAILS
    assert notice_to == list(ORGANIZER_EMAILS) and notice_subject.startswith('Renewed: ')
    assert 'January 20, 2028' in notice_html and 'amy@example.net' in notice_html and 'I paid' in notice_html


def test_renewal_still_counts_when_the_organizer_notice_fails():
    db = DB(players=[player('amy')], memberships=[term('amy', '2028-01-20')])
    with patch('api.email.send_email', side_effect=[{'sent': True}, RuntimeError('resend down')]):
        status, data = call(db, {'action': 'confirm_payment'}, saved({'id': 'p', 'kind': 'renewed', 'term_end': '2028-01-20'}))
    assert status == 200 and data['confirmation_email_sent'] is True


def test_organizer_notice_escapes_names_and_says_when_it_is_a_first_membership():
    from api.membership_emails import organizer_renewal_message
    message = organizer_renewal_message(['o@example.net'], {'name': '<img src=x>'}, {'kind': 'new', 'term_end': '2028-01-31'})
    assert '<img src=x' not in message['html'] and message['subject'].startswith('New membership: ')


def test_i_paid_twice_changes_nothing_and_sends_nothing():
    rpc = Mock(return_value=SimpleNamespace(data=[], error='HTTP 400: {"message":"renewal not due"}'))
    with patch('api.email.send_email') as send:
        status, _ = call(DB(players=[player('amy')]), {'action': 'confirm_payment'}, rpc)
    assert status == 409
    send.assert_not_called()


def test_member_endpoint_needs_a_session():
    assert call(DB(), None, email=None)[0] == 401
    assert call(DB(), {'action': 'confirm_payment'}, email=None)[0] == 401


def test_former_social_member_starts_with_a_payment():
    old_fee = {'id': 'p', 'player_id': 'amy', 'status': 'verified', 'kind': 'migrated', 'term_end': None, 'amount': 45}
    db = DB(players=[player('amy', membership_tier='social_butterfly')], memberships=[term('amy', None)],
            membership_payments=[old_fee])
    m = call(db)[1]['membership']
    assert m['status'] == 'pending' and m['can_renew'] is True and m['payment_verified'] is False


# ------------------------------------------------------------ emails
def test_invitations_go_only_to_active_members_who_have_not_answered():
    from api.membership_emails import opt_in_recipients
    db = DB(
        players=[player('amy'), player('bea'), player('cat'), player('dot'), player('eve'),
                 player('soc', membership_tier='social_butterfly')],
        memberships=[term('amy', '2027-06-01'), term('bea', '2027-06-01'), term('cat', '2027-06-01'),
                     term('dot', '2027-01-01'), term('eve', None, needs_review=True), term('soc', '2027-06-01')],
        match_participation=[{'player_id': 'bea', 'period_label': 'January 2027', 'opted_in': True},
                             {'player_id': 'cat', 'period_label': 'January 2027', 'opted_in': False}],
    )
    people, error = opt_in_recipients(db, 'January 2027', date(2027, 1, 3))
    assert error is None and [p['id'] for p in people] == ['amy']


def test_opt_in_email_has_a_personal_working_link_and_escapes_the_name():
    from html import unescape
    from urllib.parse import parse_qs, urlparse
    import re
    from api.membership_emails import opt_in_message
    message = opt_in_message('send_opt_in_invitation', player('amy', name='<b>A</b>'), 'January 2027')
    assert message['to'] == ['amy@example.net'] and '<b>A</b>' not in message['html']
    query = parse_qs(urlparse(unescape(re.search(r'href="([^"]*/opt-in[^"]*)"', message['html'])[1])).query)
    assert rules.valid_opt_in_token(query['m'][0], query['p'][0], query['t'][0])
    assert '11:59 PM on <strong>January 3</strong>' in message['html']


def test_member_messages_give_dates_without_the_day_of_the_week():
    import calendar
    from pathlib import Path
    from api import membership_emails as em
    amy = player('amy')
    messages = [em.opt_in_message(action, amy, 'January 2027')
                for action in ('send_opt_in_invitation', 'send_opt_in_reminder')]
    messages += [em.renewal_message(amy, stage, '2027-01-09') for stage in ('31', '7', '0', 'expired')]
    messages.append(em.renewal_confirmation_message(amy, '2027-01-09'))
    for message in messages:
        assert not [day for day in calendar.day_name if day in message['subject'] + message['html']]
    for page in ('opt-in', 'dashboard'):
        assert "weekday: 'long'" not in Path(f'public/{page}.html').read_text()


def test_renewal_notices_are_sent_once_and_failed_ones_are_retried():
    from api.membership_emails import RENEWAL_ACTION, renewal_recipients
    today = date(2027, 6, 1)
    db = DB(players=[player(p) for p in ('amy', 'bea', 'cat', 'dot')],
            memberships=[term(p, '2027-06-08') for p in ('amy', 'bea', 'cat')] + [term('dot', '2028-01-01')],
            email_delivery_log=[
                {'action': RENEWAL_ACTION, 'message_key': f'{RENEWAL_ACTION}:2027-05-31:7|2027-06-08|amy', 'delivery_status': 'accepted'},
                {'action': RENEWAL_ACTION, 'message_key': f'{RENEWAL_ACTION}:2027-05-31:7|2027-06-08|bea', 'delivery_status': 'failed'},
                {'action': RENEWAL_ACTION, 'message_key': f'{RENEWAL_ACTION}:2027-05-09:31|2027-06-08|cat', 'delivery_status': 'accepted'},
            ])
    due, error = renewal_recipients(db, today)
    assert error is None
    assert [(p['id'], stage) for _, p, stage, _ in due] == [('bea', '7'), ('cat', '7')]


def test_uncertain_batches_rebuild_the_exact_same_emails():
    from api import membership_emails as em
    amy, db = player('amy'), DB(players=[player('amy')])
    rows = [{'message_key': 'send_opt_in_reminder:January 2027:amy', 'recipient_emails': [amy['email']]}]
    assert em.rebuild_messages(db, 'send_opt_in_reminder', 'January 2027', rows)[0] == [
        em.opt_in_message('send_opt_in_reminder', amy, 'January 2027')]
    rows = [{'message_key': f'{em.RENEWAL_ACTION}:2027-01-02:7|2027-01-09|amy', 'recipient_emails': [amy['email']]}]
    assert em.rebuild_messages(db, em.RENEWAL_ACTION, '2027-01-02', rows)[0] == [
        em.renewal_message(amy, '7', '2027-01-09')]


def run_daily(db, rpc, today, lock=('run', None), afternoon=False):
    from api import membership_emails as em
    with patch('api.reliability.try_start_run', return_value=lock), \
            patch('api.reliability.update_run') as update, patch('api.email.append_event', create=True), \
            patch('api.supabase_http.table', db):
        return em.run_daily(db, rpc, today, afternoon=afternoon), update


def test_daily_job_starts_the_season_and_sends_nothing_when_delivery_is_off():
    rpc = saved(True)
    db = DB(players=[player('amy')], memberships=[term('amy', '2027-01-09')])
    with patch('resend.Batch.send', side_effect=AssertionError('provider called')):
        (result, error), update = run_daily(db, rpc, date(2027, 1, 2), afternoon=True)
    assert error is None
    assert rpc.call_args[0] == ('start_season', {'p_season': 2027})
    assert result['due'] == 1 and result['sent'] == 0
    assert update.call_args[0][1] == 'succeeded'


def test_only_last_day_notices_go_out_in_the_morning():
    """Resend allows 100 emails per UTC day; the afternoon run is after its reset."""
    from api import membership_emails as em
    db = DB(players=[player('amy'), player('bea'), player('cat'), player('dee')],
            memberships=[term('amy', '2027-01-31'), term('bea', '2027-02-07'),
                         term('cat', '2027-03-03'), term('dee', '2027-01-30')])
    sent = {}
    for afternoon in (False, True):
        with patch('api.email._deliver_scheduled_batches', return_value={
                'success': True, 'outcome': 'accepted', 'sent': 0, 'reconciliation_required': False, 'errors': []}) as deliver:
            (_, error), _ = run_daily(db, saved(), date(2027, 1, 31), afternoon=afternoon)
        assert error is None
        sent[deliver.call_args[0][1]] = {m['logical_id'].split('|')[0] for m in deliver.call_args[0][3]}
    # Different labels, so the two runs never reuse a provider key. The
    # afternoon also catches a last-day notice that the morning run missed.
    assert sent == {'2027-01-31': {'0'}, '2027-01-31-pm': {'0', '7', '31', 'expired'}}
    rows = [{'message_key': f'{em.RENEWAL_ACTION}:2027-01-31-pm:7|2027-02-07|bea', 'recipient_emails': ['b@example.net']}]
    assert em.rebuild_messages(db, em.RENEWAL_ACTION, '2027-01-31-pm', rows)[1] is None


def test_daily_job_fails_loudly():
    rpc = Mock(return_value=SimpleNamespace(data=[], error='HTTP 500'))
    (result, error), update = run_daily(DB(), rpc, date(2027, 1, 2))
    assert result is None and 'season' in error
    assert update.call_args[0][1] == 'failed_terminal'
    (result, error), _ = run_daily(DB(), saved(), date(2027, 1, 2), lock=(None, None))
    assert result is None and error


def test_daily_job_needs_the_cron_secret():
    import api.system as system
    h = system.handler(Mock(), None, None)
    h.send_response, h.send_header, h.end_headers, h.wfile = Mock(), Mock(), Mock(), io.BytesIO()
    h.path, h.headers = '/api/system?action=membership_daily', {'Authorization': 'Bearer wrong'}
    with patch('api.membership_emails.run_daily', side_effect=AssertionError('ran')):
        h.do_GET()
    assert h.send_response.call_args[0][0] == 401


def test_report_attachment_is_sent_per_message_with_stable_keys():
    from api.email import send_attachment_emails
    messages = [{'to': ['a@example.net'], 'attachments': [{}]}, {'to': ['b@example.net'], 'attachments': [{}]}]
    with patch.dict(os.environ, {'EMAIL_DELIVERY_MODE': 'live', 'RESEND_API_KEY': 'x'}), \
            patch('api.email._time.sleep'), \
            patch('resend.Emails.send', side_effect=[{'id': '1'}, {'id': '2'}]) as send:
        result = send_attachment_emails(messages, idempotency_key='k')
    assert result['success'] and result['sent'] == 2
    assert [c[0][1]['idempotency_key'] for c in send.call_args_list] == ['k:0', 'k:1']
    with patch('resend.Emails.send', side_effect=AssertionError('provider called')):
        assert send_attachment_emails(messages)['sent'] == 0


# ------------------------------------------------------------ admin
def admin(db, body, rpc=None):
    import api.admin as api_admin
    h = api_admin.handler(Mock(), None, None)
    h.send_response, h.send_header, h.end_headers, h.wfile = Mock(), Mock(), Mock(), io.BytesIO()
    with patch('api.supabase_http.table', db), patch('api.supabase_http.rpc', rpc or Mock()):
        h._membership_action(body.pop('action'), 'amy', body, 'org@example.net')
    return h.send_response.call_args[0][0], json.loads(h.wfile.getvalue())


def test_payment_entered_by_an_organizer_also_sends_the_notice():
    with patch('api.email.send_email', return_value={'sent': True}) as send:
        status, _ = admin(DB(players=[player('amy')]), {'action': 'record_payment'},
                          saved({'id': 'p', 'kind': 'renewed', 'term_end': '2028-01-31'}))
    assert status == 200 and send.call_count == 1
    assert 'org@example.net' in send.call_args[0][2] and 'amy@example.net' in send.call_args[0][2]


def test_admin_dates_clear_the_review_flag():
    db = DB(players=[player('amy', membership_tier='social_butterfly')],
            memberships=[term('amy', None, needs_review=True, review_reason='?')])
    assert admin(db, {'action': 'set_membership_dates', 'start_date': '2026-01-09', 'expires_on': '2027-01-09'})[0] == 200
    row = db.tables['memberships'][0]
    assert row['expires_on'] == '2027-01-31' and row['needs_review'] is False and row['review_reason'] is None
    assert db.tables['players'][0]['membership_tier'] == 'player'
    for start, end in (('2027-01-09', '2026-01-09'), ('nope', '2027-01-09'), ('', '')):
        assert admin(db, {'action': 'set_membership_dates', 'start_date': start, 'expires_on': end})[0] == 400


def test_admin_verifies_only_that_members_payment():
    pay = {'id': 'p', 'player_id': 'amy', 'status': 'confirmed', 'confirmed_on': '2027-01-02'}
    db = DB(membership_payments=[pay, {**pay, 'id': 'q', 'player_id': 'bea'}])
    assert admin(db, {'action': 'verify_payment', 'payment_id': 'p'})[0] == 200
    assert pay['status'] == 'verified' and pay['verified_by'] == 'org@example.net'
    assert admin(db, {'action': 'unverify_payment', 'payment_id': 'p'})[0] == 200
    assert pay['status'] == 'confirmed' and pay['verified_at'] is None
    assert admin(db, {'action': 'verify_payment', 'payment_id': 'q'})[0] == 404
