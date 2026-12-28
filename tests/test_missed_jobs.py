"""Every way a scheduled job can go wrong, run through the real endpoints.

The database is in memory with production's uniqueness rules, Resend and the
clock are fake. A month must end with one email per member or pair, or with a
watchdog problem; never with neither.
"""
import io
import itertools
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

import api.email
import api.pairings
from api.missed_jobs import due_jobs, run_missed_jobs
from api.watchdog import run_watchdog

LA = ZoneInfo('America/Los_Angeles')
JAN = 'January 2027'
INVITE, REMIND, PAIR, MID = (
    'send_opt_in_invitation', 'send_opt_in_reminder', 'generate_pairings', 'send_midmonth_reminders')
ACTIVE = ('running', 'succeeded', 'repairing', 'repaired')


class Query:
    def __init__(self, world, name, op='select', payload=None):
        self.world, self.name, self.op, self.payload = world, name, op, payload
        self.filters, self.window = [], None

    def _where(self, test):
        self.filters.append(test)
        return self

    def eq(self, c, v): return self._where(lambda r: r.get(c) == v)
    def neq(self, c, v): return self._where(lambda r: r.get(c) != v)
    def gte(self, c, v): return self._where(lambda r: str(r.get(c) or '') >= str(v))
    def in_(self, c, v): return self._where(lambda r: r.get(c) in v)
    def is_(self, c, _v): return self._where(lambda r: r.get(c) is None)
    def limit(self, *_a): return self

    def order(self, column, desc=False, nulls=None):
        self.sort = (column, desc)
        return self

    def range(self, start, end):
        self.window = (start, end + 1)
        return self

    def execute(self):
        if self.op == 'insert':
            return self.world.insert(self.name, self.payload)
        rows = [r for r in self.world.db[self.name] if all(f(r) for f in self.filters)]
        if self.op == 'update':
            for row in rows:
                row.update(self.payload)
        if getattr(self, 'sort', None):
            rows.sort(key=lambda r: str(r.get(self.sort[0]) or ''), reverse=self.sort[1])
        if self.window:
            rows = rows[slice(*self.window)]
        return SimpleNamespace(data=[dict(r) for r in rows], error=None)


class World:
    """Site, database, Resend and clock for one simulated season start."""

    def __init__(self, monkeypatch, members=8):
        self.ids = itertools.count(1)
        self.db = {name: [] for name in (
            'players', 'memberships', 'match_participation', 'match_assignments', 'matches',
            'match_feedback', 'automation_runs', 'automation_events', 'email_delivery_log', 'membership_payments')}
        for i in range(1, members + 1):
            self.db['players'].append({
                'id': f'p{i}', 'name': f'Player {i}', 'email': f'p{i}@example.net', 'is_active': True,
                'membership_tier': 'player', 'rank': i, 'avail_weekday_day': True})
            self.db['memberships'].append({'player_id': f'p{i}', 'start_date': '2026-06-01', 'expires_on': '2027-06-30'})
        self.sent, self.seen_keys, self.requests, self.provider = [], {}, [], 'ok'
        self.at(2026, 12, 28)
        world = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return world.now.astimezone(tz) if tz else world.now.replace(tzinfo=None)

        for module in ('reliability', 'email', 'email_delivery', 'membership_rules', 'membership_emails'):
            monkeypatch.setattr(f'api.{module}.datetime', Clock)
        monkeypatch.setattr('api.supabase_http.table', self.table)
        monkeypatch.setattr(api.email, 'send_bulk_emails', self.resend)
        for key, value in {'CRON_SECRET': 's', 'EMAIL_DELIVERY_MODE': 'live', 'RESEND_API_KEY': 'k',
                           'SUPABASE_URL': 'u', 'SUPABASE_ANON_KEY': 'k', 'ADMIN_EMAIL': 'owner@example.net'}.items():
            monkeypatch.setenv(key, value)

    def at(self, year, month, day, hour=18):
        self.now = datetime(year, month, day, hour, tzinfo=LA).astimezone(timezone.utc)
        return self

    def table(self, name):
        return SimpleNamespace(
            select=lambda *_a: Query(self, name),
            insert=lambda rows: Query(self, name, 'insert', rows),
            update=lambda data: Query(self, name, 'update', data))

    def insert(self, name, rows):
        rows = [dict(r) for r in (rows if isinstance(rows, list) else [rows])]
        taken = {self._unique(name, r) for r in self.db[name]} - {None}
        if any(self._unique(name, r) in taken for r in rows):
            return SimpleNamespace(data=[], error='HTTP 409: 23505 duplicate key value')
        for row in rows:
            row.setdefault('id', f'{name}-{next(self.ids):04d}')
            row.setdefault('created_at', self.now.isoformat())
        self.db[name].extend(rows)
        return SimpleNamespace(data=[dict(r) for r in rows], error=None)

    @staticmethod
    def _unique(name, row):
        if name == 'automation_runs' and row['status'] in ACTIVE:
            return row['action'], row['period_label']
        if name == 'email_delivery_log':
            return row['message_key']
        if name == 'match_assignments':
            return frozenset((row['player1_id'], row['player2_id'])), row['period_label']

    def resend(self, messages, idempotency_key=None):
        if self.provider == 'refuses':
            return {'success': False, 'outcome': 'pre_send_failure', 'errors': ['daily_quota_exceeded'], 'deliveries': []}
        if idempotency_key not in self.seen_keys:
            self.seen_keys[idempotency_key] = [{'id': f'{idempotency_key}-{i}'} for i in range(len(messages))]
            self.sent.extend((m['subject'], tuple(m['to'])) for m in messages)
        if self.provider == 'times out after sending':
            raise TimeoutError('no answer')
        return {'success': True, 'outcome': 'accepted', 'sent': len(messages), 'errors': [],
                'deliveries': self.seen_keys[idempotency_key]}

    def post(self, path, body):
        self.requests.append((path, body))
        module = api.pairings if path == '/api/pairings' else api.email
        raw = json.dumps(body).encode()
        h = module.handler.__new__(module.handler)
        h.headers = {'Content-Length': str(len(raw)), 'Authorization': 'Bearer s'}
        h.rfile, h.wfile = io.BytesIO(raw), io.BytesIO()
        h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock()
        h.do_POST()
        self.reply = json.loads(h.wfile.getvalue())
        return h.send_response.call_args[0][0]

    def github(self, action, period=JAN):
        """What the workflow does: the job, then a reconcile after a 409. True = green."""
        body = {'period_label': period} if action == PAIR else {'action': action, 'period_label': period}
        status = self.post('/api/pairings' if action == PAIR else '/api/email', body)
        if status == 409:
            self.reconcile(action, period)
            return self.reply.get('outcome') in ('accepted', 'already_complete')
        return status == 200 and (self.reply.get('outcome') or self.reply.get('delivery_outcome')) in (
            'accepted', 'already_complete')

    def reconcile(self, action, period=JAN):
        return self.post('/api/email', {
            'action': 'reconcile_email_delivery', 'email_action': action, 'period_label': period})

    def today(self):
        return self.now.astimezone(LA).date()

    def backup(self, overdue_only=False):
        return run_missed_jobs(self.table, self.now, self.today(), self.post, overdue_only=overdue_only)

    def problems(self):
        found, _ = run_watchdog(self.table, now=self.now)
        return [p for p in found if 'membership job' not in p and 'report to Natalie' not in p]

    def earlier_jobs_ran(self, action):
        for earlier, day in ((INVITE, '2026-12-31'), (REMIND, '2027-01-03')):
            if earlier == action:
                return
            self.insert('automation_runs', {'action': earlier, 'period_label': JAN, 'status': 'succeeded',
                                            'started_at': f'{day}T20:00:00+00:00'})

    def opt_in(self, *numbers, period=JAN):
        for i in numbers:
            self.db['match_participation'].append({'player_id': f'p{i}', 'period_label': period, 'opted_in': True})

    def emails(self, words):
        return [to for subject, to in self.sent if words in subject]

    def pairs(self, period=JAN):
        return [r for r in self.db['match_assignments'] if r['period_label'] == period]

    def assert_matched_once(self, *numbers):
        players = [r[k] for r in self.pairs() for k in ('player1_id', 'player2_id')]
        assert Counter(players) == Counter(f'p{i}' for i in numbers)
        assert Counter(frozenset(to) for to in self.emails("You're matched")) == Counter(
            frozenset((f"{r['player1_id']}@example.net", f"{r['player2_id']}@example.net")) for r in self.pairs())


@pytest.fixture
def world(monkeypatch):
    return World(monkeypatch)


def test_github_never_starts_anything_and_january_still_happens(world):
    for offset in range(24):                                  # December 28 to January 20
        day = datetime(2026, 12, 28) + timedelta(days=offset)
        world.at(day.year, day.month, day.day, 8).backup(overdue_only=True)
        if (day.month, day.day) == (1, 1):
            world.opt_in(1, 2, 3, 4)
        if (day.month, day.day) == (1, 5):
            assert world.problems() == []
        world.at(day.year, day.month, day.day, 18).backup()
    assert len(world.emails('Do you want to play in January')) == 8
    assert sorted(world.emails('Last call')) == [(f'p{i}@example.net',) for i in (5, 6, 7, 8)]
    world.assert_matched_once(1, 2, 3, 4)
    assert len(world.emails('Friendly reminder')) == 2
    assert world.problems() == []


def test_backup_does_nothing_when_github_did_its_job(world):
    world.at(2026, 12, 31, 12)
    assert world.github(INVITE)
    world.opt_in(1, 2, 3, 4)
    world.at(2027, 1, 3, 12)
    assert world.github(REMIND)
    world.at(2027, 1, 4, 12)
    assert world.github(PAIR)
    before = len(world.requests)
    for day in range(1, 11):
        assert world.at(2027, 1, day, 18).backup() == []
        assert world.backup(overdue_only=True) == []
    assert len(world.requests) == before
    world.assert_matched_once(1, 2, 3, 4)


@pytest.mark.parametrize('action, day', [(INVITE, (2026, 12, 31)), (REMIND, (2027, 1, 3)), (PAIR, (2027, 1, 4))])
def test_github_starting_after_the_backup_sends_nothing_twice(world, action, day):
    world.opt_in(1, 2, 3, 4)
    world.at(*day).backup()
    sent = list(world.sent)
    assert sent
    world.now += timedelta(hours=5)
    assert world.github(action)
    assert world.sent == sent


def test_run_that_died_before_making_pairings_is_started_again(world):
    world.opt_in(1, 2, 3, 4)
    world.earlier_jobs_ran(PAIR)
    world.at(2027, 1, 4, 12)
    world.insert('automation_runs', {'action': PAIR, 'period_label': JAN, 'status': 'running',
                                     'started_at': world.now.isoformat()})
    world.now += timedelta(minutes=2)
    assert not world.github(PAIR)                             # still working: never green, never doubled
    assert world.reply['outcome'] == 'run_in_progress'
    assert world.backup() == [] and world.sent == []
    world.at(2027, 1, 4, 18).backup()
    world.assert_matched_once(1, 2, 3, 4)
    assert world.at(2027, 1, 5, 8).problems() == []


def test_pairings_saved_but_never_emailed_are_emailed_not_remade(world):
    world.opt_in(1, 2, 3, 4)
    world.earlier_jobs_ran(PAIR)
    world.at(2027, 1, 4, 12)
    world.insert('automation_runs', {'action': PAIR, 'period_label': JAN, 'status': 'running',
                                     'started_at': world.now.isoformat()})
    world.insert('match_assignments', [
        {'player1_id': 'p1', 'player2_id': 'p2', 'period_label': JAN, 'status': 'pending'},
        {'player1_id': 'p3', 'player2_id': 'p4', 'period_label': JAN, 'status': 'pending'}])
    world.at(2027, 1, 4, 18).backup()
    world.assert_matched_once(1, 2, 3, 4)
    assert world.backup() == []
    assert world.at(2027, 1, 5, 8).problems() == []


@pytest.mark.parametrize('action, day', [(INVITE, (2026, 12, 31)), (REMIND, (2027, 1, 3)), (PAIR, (2027, 1, 4))])
@pytest.mark.parametrize('failure', ['refuses', 'times out after sending'])
def test_resend_failure_is_finished_in_the_evening_exactly_once(world, action, day, failure):
    world.opt_in(1, 2, 3, 4)
    world.earlier_jobs_ran(action)
    world.at(*day, 12)
    world.provider = failure
    world.github(action)
    world.provider = 'ok'
    world.at(*day, 18).backup()
    assert len(world.sent) == len(set(world.sent)) == (2 if action == PAIR else 4)
    assert {r['delivery_status'] for r in world.db['email_delivery_log']} == {'accepted'}
    assert world.backup() == []
    world.now += timedelta(hours=14)
    assert world.problems() == []


def test_an_old_unknown_email_is_reported_not_sent_again(world):
    world.opt_in(1, 2, 3, 4)
    world.at(2027, 1, 4, 12)
    world.provider = 'times out after sending'
    world.github(PAIR)
    world.at(2027, 1, 6, 8)
    assert world.backup(overdue_only=True) == []              # Resend may have forgotten the key
    assert any('match emails' in p for p in world.problems())


@pytest.mark.parametrize('action, day', [(INVITE, (2027, 1, 4)), (REMIND, (2027, 1, 4)), (PAIR, (2027, 1, 3))])
def test_job_at_the_wrong_time_is_red_and_sends_nothing(world, action, day):
    world.opt_in(1, 2, 3, 4)
    world.at(*day, 1)
    assert not world.github(action)
    assert world.reply['outcome'] == 'nothing_sent'
    assert world.sent == [] and world.pairs() == []


def test_too_few_players_is_red_and_reported(world):
    world.opt_in(1)
    assert not world.at(2027, 1, 4, 12).github(PAIR)
    world.at(2027, 1, 4, 18).backup()
    assert any('no January 2027 pairings' in p for p in world.at(2027, 1, 5, 8).problems())


def test_preview_does_not_block_the_real_run(world):
    world.opt_in(1, 2, 3, 4)
    world.at(2027, 1, 3, 12)
    assert world.post('/api/pairings', {'period_label': JAN, 'dry_run': True}) == 200
    assert world.reply['total'] == 2
    assert world.db['automation_runs'] == [] and world.pairs() == []
    assert world.at(2027, 1, 4, 12).github(PAIR)
    world.assert_matched_once(1, 2, 3, 4)


def test_no_pairings_without_the_database_lock(world, monkeypatch):
    world.opt_in(1, 2, 3, 4)
    monkeypatch.setattr(api.pairings, 'try_start_run', lambda *_a: (None, None))
    assert world.at(2027, 1, 4, 12).post('/api/pairings', {'period_label': JAN}) == 503
    assert world.pairs() == [] and world.sent == []


def test_old_pairings_are_never_emailed_again(world):
    world.insert('match_assignments', {'player1_id': 'p1', 'player2_id': 'p2',
                                       'period_label': 'October 2026', 'status': 'pending'})
    world.reconcile(PAIR, 'October 2026')
    assert world.sent == []


def test_everyone_played_is_green(world):
    assert world.at(2027, 1, 15, 12).github(MID)


@pytest.mark.parametrize('day, jobs', [
    ((2026, 12, 1), []), ((2026, 12, 15), []), ((2026, 12, 30), []),
    ((2026, 12, 31), [INVITE]), ((2027, 1, 2), [INVITE]), ((2027, 1, 3), [REMIND]),
    ((2027, 1, 4), [PAIR]), ((2027, 1, 10), [PAIR]), ((2027, 1, 11), []), ((2027, 1, 15), [MID]),
    ((2027, 1, 26), [INVITE]), ((2027, 1, 31), [REMIND]), ((2027, 2, 1), [PAIR]),
    ((2027, 2, 23), [INVITE]), ((2027, 2, 28), [REMIND]),
])
def test_what_is_due_each_day(day, jobs):
    assert [action for action, _, _ in due_jobs(datetime(*day).date())] == jobs


def test_every_day_of_2027_matches_the_github_schedule():
    """Each month gets one invitation day, one last call and one pairing day."""
    first = Counter()
    for offset in range(365):
        day = (datetime(2027, 1, 1) + timedelta(days=offset)).date()
        first.update((action, period) for action, period, due in due_jobs(day) if due == day)
    months = [datetime(2027, m, 1).strftime('%B %Y') for m in range(1, 13)]
    assert all(first[(PAIR, m)] == 1 and first[(MID, m)] == 1 and first[(REMIND, m)] == 1 for m in months)
    assert all(first[(INVITE, m)] == 1 for m in months[1:])   # January's was December 31


def test_backup_is_scheduled_before_opt_in_closes():
    from pathlib import Path
    crons = json.loads((Path(__file__).resolve().parents[1] / 'vercel.json').read_text())['crons']
    assert {'path': '/api/system?action=league_backup', 'schedule': '0 2 * * *'} in crons   # 6 PM PST, 7 PM PDT


def test_an_hour_of_repeated_calls_sends_one_batch(world):
    """Expected: one backup call a day; at most two site requests per missed job."""
    world.opt_in(1, 2, 3, 4)
    world.at(2027, 1, 4, 18)
    for _ in range(60):
        world.backup()
        world.now += timedelta(minutes=1)
    assert len(world.requests) == 1
    assert len(world.seen_keys) == 1
    assert len(world.sent) == 2


def test_backup_needs_the_secret_and_live_delivery(world, monkeypatch):
    from api.system import handler

    def call(secret):
        h = handler.__new__(handler)
        h.path, h.wfile = '/api/system?action=league_backup', io.BytesIO()
        h.headers = {'Authorization': f'Bearer {secret}'}
        h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock()
        h._submit = Mock(return_value=200)
        h.do_GET()
        return h.send_response.call_args[0][0], h._submit

    assert call('wrong')[0] == 401
    monkeypatch.setenv('EMAIL_DELIVERY_MODE', 'disabled')
    status, submit = call('s')
    assert status == 200
    submit.assert_not_called()


def test_workflow_is_green_only_for_confirmed_or_paused():
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / '.github/workflows/biweekly-emails.yml').read_text()
    cases = text[text.index('case "$OUTCOME" in'):]
    green = re.findall(r'^\s+([a-z_|]+)\)(?:(?!;;).)*?exit 0 ;;', cases[:cases.index('esac')], re.S | re.M)
    assert green == ['accepted|already_complete', 'paused']


@pytest.mark.parametrize('action, day', [(INVITE, (2026, 12, 31)), (REMIND, (2027, 1, 3)), (PAIR, (2027, 1, 4))])
@pytest.mark.parametrize('left_as', ['running', 'failed_terminal'])
def test_sent_but_not_recorded_as_done_is_closed_without_sending_again(world, action, day, left_as):
    world.opt_in(1, 2, 3, 4)
    world.earlier_jobs_ran(action)
    assert world.at(*day, 12).github(action)
    sent = list(world.sent)
    world.db['automation_runs'][-1]['status'] = left_as
    world.at(*day, 18).backup()
    assert world.sent == sent
    assert world.backup() == []
    world.now += timedelta(hours=14)
    assert world.problems() == []
