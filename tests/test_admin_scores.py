"""Admin score entry/correction, monthly report, and player score-save failures."""
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch


class FakeResult(SimpleNamespace):
    def execute(self):
        return self


class FakeDB:
    """Tiny in-memory stand-in for api.supabase_http.table()."""

    def __init__(self, tables, fail_insert=None, empty_insert=(), before_update=None):
        self.tables = tables
        self.fail_insert = fail_insert or {}
        self.empty_insert = set(empty_insert)
        # Hook run before an UPDATE executes, to simulate a concurrent edit
        self.before_update = before_update

    def __call__(self, name):
        return FakeTable(self, name)


class FakeTable:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.filters, self.op, self.payload = [], 'select', None
        self.select_error = None

    def select(self, columns='*'):
        return self

    def update(self, data):
        self.op, self.payload = 'update', data
        return self

    def insert(self, data):
        if self.name in self.db.fail_insert:
            return FakeResult(data=[], error=self.db.fail_insert[self.name])
        if self.name in self.db.empty_insert:
            return FakeResult(data=[], error=None)
        row = {'id': f"{self.name}-{len(self.db.tables[self.name]) + 1}", **data}
        self.db.tables[self.name].append(row)
        # Mirror the update_player_games() INSERT trigger
        if self.name == 'matches':
            for pid, games in ((row['player1_id'], row['player1_games']), (row['player2_id'], row['player2_games'])):
                for p in self.db.tables['players']:
                    if p['id'] == pid:
                        p['total_games'] += games
                        p['matches_played'] += 1
        return FakeResult(data=[row], error=None)

    def eq(self, col, val):
        self.filters.append((col, val))
        return self

    def returning(self):
        return self

    def or_(self, *_args):
        return self

    def neq(self, *_args):
        return self

    def order(self, *_args, **_kwargs):
        return self

    def single(self):
        return self

    def execute(self):
        if self.select_error:
            return FakeResult(data=[], error=self.select_error)
        if self.op == 'update' and self.db.before_update:
            self.db.before_update(self.name, self.db.tables, self.filters)
        rows = [r for r in self.db.tables[self.name]
                if all(str(r.get(c)) == str(v) for c, v in self.filters)]
        if self.op == 'update':
            for r in rows:
                r.update(self.payload)
        return SimpleNamespace(data=rows, error=None)


def seed():
    return {
        'players': [
            {'id': 'a', 'name': 'Alik', 'email': 'a@example.net', 'phone': '', 'total_games': 10,
             'matches_played': 1, 'is_active': True, 'membership_tier': 'player', 'has_paid': True},
            {'id': 'c', 'name': 'Christina', 'email': 'c@example.net', 'phone': '', 'total_games': 4,
             'matches_played': 1, 'is_active': True, 'membership_tier': 'player', 'has_paid': False},
        ],
        'match_assignments': [
            {'id': 'as1', 'player1_id': 'a', 'player2_id': 'c', 'period_label': 'August 2026',
             'status': 'pending', 'match_id': None},
        ],
        'matches': [],
        'season_state': [{'current_season': 2026}],
    }


def make_handler(module, method, body=None, path='/api/admin'):
    handler = module.handler(Mock(), None, None)
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.wfile = io.BytesIO()
    handler.path = path
    raw = json.dumps(body or {}).encode()
    handler.rfile = io.BytesIO(raw)
    handler.headers = {'Authorization': 'Bearer tok', 'Content-Length': str(len(raw))}
    # Pin "today" so month-range checks don't depend on when tests run
    from datetime import datetime
    import api.matches as matches_module
    real_validate = matches_module.validate_player_period
    with patch.object(matches_module, 'validate_player_period',
                      lambda period, today=None: real_validate(period, datetime(2026, 9, 25))):
        getattr(handler, method)()
    return handler.send_response.call_args[0][0], json.loads(handler.wfile.getvalue())


NO_RPC = FakeResult(data=[], error='HTTP 404: {"code":"PGRST202","message":"Could not find the function"}')


def call_admin(db, method, body=None, path='/api/admin', rpc_result=NO_RPC):
    import api.admin as admin
    with patch('api.supabase_http.table', db), \
            patch('api.supabase_http.rpc', return_value=rpc_result) as rpc_mock, \
            patch('api.auth.verify_session', return_value='admin@example.net'), \
            patch.object(admin, 'verify_admin', return_value=True):
        call_admin.rpc_calls = rpc_mock
        return make_handler(admin, method, body, path)


def test_admin_records_unfinished_match_and_closes_pairing():
    db = FakeDB(seed())
    status, data = call_admin(db, 'do_POST', {
        'action': 'record_score', 'player1_id': 'a', 'player2_id': 'c',
        'period_label': 'August 2026', 'set1_p1': 6, 'set1_p2': 3, 'set2_p1': 2, 'set2_p2': 3,
    })
    assert status == 200, data
    assert db.tables['matches'][0]['player1_games'] == 8
    assert db.tables['match_assignments'][0]['status'] == 'completed'
    assert db.tables['match_assignments'][0]['match_id'] == db.tables['matches'][0]['id']
    assert db.tables['players'][0]['total_games'] == 18
    assert db.tables['players'][1]['total_games'] == 10


def test_admin_rejects_blank_or_out_of_range_scores():
    db = FakeDB(seed())
    base = {'action': 'record_score', 'player1_id': 'a', 'player2_id': 'c', 'period_label': 'August 2026'}
    status, _ = call_admin(db, 'do_POST', {**base, 'set1_p1': 0, 'set1_p2': 0, 'set2_p1': 0, 'set2_p2': 0})
    assert status == 400
    status, _ = call_admin(db, 'do_POST', {**base, 'set1_p1': 9, 'set1_p2': 0, 'set2_p1': 6, 'set2_p2': 0})
    assert status == 400
    assert db.tables['matches'] == []


def test_admin_duplicate_score_returns_409_not_success():
    db = FakeDB(seed(), fail_insert={'matches': 'HTTP 409: duplicate key value violates idx_unique_match_per_period'})
    status, data = call_admin(db, 'do_POST', {
        'action': 'record_score', 'player1_id': 'a', 'player2_id': 'c',
        'period_label': 'August 2026', 'set1_p1': 6, 'set1_p2': 3, 'set2_p1': 6, 'set2_p2': 3,
    })
    assert status == 409
    assert data['success'] is False
    assert db.tables['match_assignments'][0]['status'] == 'pending'


def test_pairings_include_scores_and_report_lists_unreported():
    tables = seed()
    db = FakeDB(tables)
    status, data = call_admin(db, 'do_GET', path='/api/admin?action=report&period=August%202026')
    assert status == 200, data
    assert data['summary']['unreported'] == 1
    assert data['standings'] == []
    assert [p['name'] for p in data['season_standings']] == ['Alik', 'Christina']

    call_admin(db, 'do_POST', {
        'action': 'record_score', 'player1_id': 'c', 'player2_id': 'a',
        'period_label': 'August 2026', 'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 6,
    })
    status, data = call_admin(db, 'do_GET', path='/api/admin?action=pairings&period=August%202026')
    assert status == 200
    assert data['pairings'][0]['match']['player1_id'] == 'c'
    assert data['extra_matches'] == []

    # Month standings count only that month's games, not cumulative totals
    status, data = call_admin(db, 'do_GET', path='/api/admin?action=report&period=August%202026')
    assert [(p['name'], p['total_games']) for p in data['standings']] == [('Christina', 12), ('Alik', 10)]
    status, data = call_admin(db, 'do_GET', path='/api/admin?action=report&period=July%202026')
    assert data['standings'] == []


def test_player_score_insert_failure_is_not_reported_as_success():
    import api.matches as matches
    tables = seed()
    tables['players'][0]['is_admin'] = False
    db = FakeDB(tables, fail_insert={'matches': 'HTTP 403: permission denied'})
    with patch('api.supabase_http.table', db), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_POST', {
            'assignment_id': 'as1', 'player1_id': 'a', 'player2_id': 'c',
            'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 3, 'period_label': 'August 2026',
        }, path='/api/matches')
    assert status == 500
    assert data['success'] is False
    # The pairing must stay open so the player can try again
    assert tables['match_assignments'][0]['status'] == 'pending'


def _seed_with_match():
    tables = seed()
    tables['matches'].append({
        'id': 'm1', 'player1_id': 'a', 'player2_id': 'c', 'period_label': 'August 2026',
        'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 4,
        'player1_games': 12, 'player2_games': 8, 'is_forfeit': False,
    })
    return tables


def test_empty_insert_result_is_not_a_saved_score():
    db = FakeDB(seed(), empty_insert={'matches'})
    status, data = call_admin(db, 'do_POST', {
        'action': 'record_score', 'player1_id': 'a', 'player2_id': 'c',
        'period_label': 'August 2026', 'set1_p1': 6, 'set1_p2': 3, 'set2_p1': 6, 'set2_p2': 3,
    })
    assert status == 500 and data['success'] is False
    assert db.tables['match_assignments'][0]['status'] == 'pending'

    import api.matches as matches
    with patch('api.supabase_http.table', db), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_POST', {
            'assignment_id': 'as1', 'player1_id': 'a', 'player2_id': 'c',
            'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 3, 'period_label': 'August 2026',
        }, path='/api/matches')
    assert status == 500
    assert db.tables['match_assignments'][0]['status'] == 'pending'


PAYMENT = {'id': 'pay1', 'kind': 'new', 'term_start': '2027-01-05', 'term_end': '2028-01-05'}


def _join(db, body, rpc=None):
    import api.join as join
    rpc = rpc or Mock(return_value=FakeResult(data=[PAYMENT], error=None))
    _join.rpc = rpc
    with patch('api.supabase_http.table', db), \
            patch('api.supabase_http.rpc', rpc), \
            patch('api.email_policy.public_transactional_email_enabled', return_value=False):
        return make_handler(join, 'do_POST', body, path='/api/join')


JOIN_BODY = {
    'name': 'Rosa Lee', 'email': 'rosa7@example.net', 'phone': '(555) 555-5555', 'password': 'secret1',
    'membership_tier': 'social_butterfly', 'avail_weekday_early': True, 'reported_paid': True,
}


def test_join_starts_the_membership_from_i_paid():
    tables = seed()
    status, data = _join(FakeDB(tables), JOIN_BODY)
    assert status == 200, data
    assert data['membership_active'] is True and data['membership_expires_on'] == '2028-01-05'
    rosa = tables['players'][-1]
    assert rosa['membership_tier'] == 'player'      # the old tier from a stale page is ignored
    name, params = _join.rpc.call_args[0]
    assert name == 'record_membership_payment'
    assert params['p_player_id'] == rosa['id'] and params['p_amount'] == 50 and params['p_recorded_by'] is None


def test_join_requires_i_paid():
    for answer in (False, None, 'true'):
        tables = seed()
        status, data = _join(FakeDB(tables), {**JOIN_BODY, 'reported_paid': answer})
        assert status == 400 and 'I paid' in data['error']
        assert len(tables['players']) == 2


def test_join_survives_a_failed_membership_start():
    tables = seed()
    failed = Mock(return_value=FakeResult(data=[], error='HTTP 500: down'))
    status, data = _join(FakeDB(tables), JOIN_BODY, rpc=failed)
    assert status == 200 and data['membership_active'] is False
    assert len(tables['players']) == 3


def test_removed_member_can_rejoin():
    tables = seed()
    tables['players'].append({'id': 'r', 'name': 'Rosa Lee', 'email': 'rosa7@example.net',
                              'is_active': False, 'total_games': 41, 'matches_played': 5})
    status, data = _join(FakeDB(tables), JOIN_BODY)
    assert status == 200, data
    assert tables['players'][-1]['is_active'] is True
    assert tables['players'][-1]['total_games'] == 41   # history is kept


def test_signup_never_reopens_an_admin_account():
    tables = seed()
    tables['players'].append({'id': 'r', 'name': 'Old Admin', 'email': 'rosa7@example.net', 'password_hash': 'old',
                              'is_active': False, 'is_admin': True, 'total_games': 0, 'matches_played': 0})
    status, _ = _join(FakeDB(tables), JOIN_BODY)
    assert status == 400
    assert tables['players'][-1]['is_active'] is False
    assert tables['players'][-1]['password_hash'] == 'old'


def test_admin_rejects_assignment_for_other_players():
    tables = seed()
    tables['players'].append({'id': 'z', 'name': 'Zoe', 'email': 'z@example.net', 'total_games': 0,
                              'matches_played': 0, 'is_active': True, 'membership_tier': 'player'})
    db = FakeDB(tables)
    status, data = call_admin(db, 'do_POST', {
        'action': 'record_score', 'assignment_id': 'as1', 'player1_id': 'a', 'player2_id': 'z',
        'period_label': 'August 2026', 'set1_p1': 6, 'set1_p2': 3, 'set2_p1': 6, 'set2_p2': 3,
    })
    assert status == 400, data
    assert tables['matches'] == []  # nothing written
    assert tables['match_assignments'][0]['status'] == 'pending'


def test_retry_after_half_finished_save_closes_the_pairing():
    # Match saved earlier, but the pairing update failed and it stayed pending
    tables = _seed_with_match()
    db = FakeDB(tables, fail_insert={'matches': 'HTTP 409: duplicate key value violates idx_unique_match_per_period'})
    import api.matches as matches
    with patch('api.supabase_http.table', db), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_POST', {
            'assignment_id': 'as1', 'player1_id': 'a', 'player2_id': 'c',
            'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 4, 'period_label': 'August 2026',
        }, path='/api/matches')
    assert status == 409
    assert data['pairing_closed'] is True
    assert tables['match_assignments'][0]['status'] == 'completed'
    assert tables['match_assignments'][0]['match_id'] == 'm1'


def test_player_sees_error_when_pairing_close_fails():
    tables = seed()

    def pairing_vanishes(name, tbls, _filters):
        if name == 'match_assignments':
            tbls['match_assignments'].clear()

    db = FakeDB(tables, before_update=pairing_vanishes)
    import api.matches as matches
    with patch('api.supabase_http.table', db), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_POST', {
            'assignment_id': 'as1', 'player1_id': 'a', 'player2_id': 'c',
            'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 3, 'period_label': 'August 2026',
        }, path='/api/matches')
    assert status == 500
    assert data['score_saved'] is True


def test_update_score_uses_atomic_database_function_when_installed():
    tables = _seed_with_match()
    db = FakeDB(tables)
    updated = {**tables['matches'][0], 'set1_p1': 4, 'set1_p2': 6, 'player1_games': 10, 'player2_games': 10}
    status, data = call_admin(db, 'do_POST', {
        'action': 'update_score', 'match_id': 'm1', 'set1_p1': 4, 'set1_p2': 6, 'set2_p1': 6, 'set2_p2': 4,
    }, rpc_result=FakeResult(data=[updated], error=None))
    assert status == 200, data
    name, params = call_admin.rpc_calls.call_args[0]
    assert name == 'admin_update_match_score'
    assert params == {'p_match_id': 'm1', 'p_set1_p1': 4, 'p_set1_p2': 6, 'p_set2_p1': 6, 'p_set2_p2': 4}
    # The database did the work; the REST fallback must not also adjust totals
    assert tables['players'][0]['total_games'] == 10
    assert tables['matches'][0]['player1_games'] == 12


def test_update_score_database_error_changes_nothing():
    tables = _seed_with_match()
    status, _ = call_admin(FakeDB(tables), 'do_POST', {
        'action': 'update_score', 'match_id': 'm1', 'set1_p1': 4, 'set1_p2': 6, 'set2_p1': 6, 'set2_p2': 4,
    }, rpc_result=FakeResult(data=[], error='HTTP 500: deadlock detected'))
    assert status == 500
    assert tables['players'][0]['total_games'] == 10
    assert tables['matches'][0]['player1_games'] == 12


def test_update_score_without_migration_changes_nothing():
    # No non-atomic fallback: until migration 06 is applied, edits are refused
    tables = _seed_with_match()
    status, data = call_admin(FakeDB(tables), 'do_POST', {
        'action': 'update_score', 'match_id': 'm1', 'set1_p1': 4, 'set1_p2': 6, 'set2_p1': 6, 'set2_p2': 4,
    })
    assert status == 503
    assert '06_admin_update_match_score' in data['error']
    assert tables['players'][0]['total_games'] == 10
    assert tables['players'][1]['total_games'] == 4
    assert tables['matches'][0]['player1_games'] == 12


def test_delete_score_calls_atomic_database_function():
    tables = _seed_with_match()
    deleted = tables['matches'][0]
    status, data = call_admin(FakeDB(tables), 'do_POST', {
        'action': 'delete_score', 'match_id': 'm1',
    }, rpc_result=FakeResult(data=[deleted], error=None))
    assert status == 200, data
    name, params = call_admin.rpc_calls.call_args[0]
    assert name == 'admin_delete_match_score'
    assert params == {'p_match_id': 'm1'}
    assert data['message'] == 'Score removed'


def test_delete_score_without_migration_changes_nothing():
    tables = _seed_with_match()
    status, data = call_admin(FakeDB(tables), 'do_POST', {'action': 'delete_score', 'match_id': 'm1'})
    assert status == 503
    assert '08_admin_delete_match_score' in data['error']
    assert len(tables['matches']) == 1
    assert tables['players'][0]['total_games'] == 10


def test_delete_score_requires_match_id_and_reports_missing_match():
    db = FakeDB(_seed_with_match())
    status, _ = call_admin(db, 'do_POST', {'action': 'delete_score'})
    assert status == 400
    status, _ = call_admin(db, 'do_POST', {'action': 'delete_score', 'match_id': 'nope'},
                           rpc_result=FakeResult(data=[], error='HTTP 404: {"code":"P0002","message":"match not found"}'))
    assert status == 404


def test_player_period_limits():
    from datetime import datetime
    from api.matches import validate_player_period
    today = datetime(2026, 9, 25)
    assert validate_player_period('September 2026', today) is None
    assert validate_player_period('March 2026', today) is None
    assert validate_player_period('February 2026', today)  # 7 months back
    assert validate_player_period('October 2026', today)   # future
    assert validate_player_period('Sept 2026', today)      # malformed
    assert validate_player_period(None, today)


def test_player_cannot_log_future_month_extra_match():
    import api.matches as matches
    tables = seed()
    db = FakeDB(tables)
    with patch('api.supabase_http.table', db), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_POST', {
            'player1_id': 'a', 'player2_id': 'c', 'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 3,
            'period_label': 'December 2099',
        }, path='/api/matches')
    assert status == 400, data
    assert tables['matches'] == []


def test_dashboard_hides_pairing_once_its_match_is_recorded():
    # Match saved but the pairing close failed: pairing still "pending"
    import api.matches as matches
    tables = _seed_with_match()
    with patch('api.supabase_http.table', FakeDB(tables)), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_GET', path='/api/matches?action=outstanding')
    assert status == 200, data
    assert data['matches'] == []

    tables['matches'].clear()
    with patch('api.supabase_http.table', FakeDB(tables)), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        status, data = make_handler(matches, 'do_GET', path='/api/matches?action=outstanding')
    assert [m['opponent_name'] for m in data['matches']] == ['Christina']


def test_member_pages_show_only_the_current_season():
    """Owner, December 28, 2026: the new season starts clean; nothing is deleted."""
    import api.matches as matches
    from api.profile import get_player_matches
    tables = seed()
    result = {'player1_id': 'a', 'player2_id': 'c', 'set1_p1': 6, 'set1_p2': 4, 'set2_p1': 6, 'set2_p2': 3,
              'player1_games': 12, 'player2_games': 7}
    tables['matches'] = [{**result, 'id': 'old', 'period_label': 'November 2026'},
                         {**result, 'id': 'new', 'period_label': 'February 2027'}]
    tables['match_assignments'].append({'id': 'as2', 'player1_id': 'a', 'player2_id': 'c',
                                        'period_label': 'March 2027', 'status': 'pending', 'match_id': None})

    def shown():
        with patch('api.supabase_http.table', FakeDB(tables)), \
                patch.object(FakeTable, 'in_', FakeTable.or_, create=True), \
                patch('api.auth.verify_session', return_value='a@example.net'):
            _, history = make_handler(matches, 'do_GET', path='/api/matches')
            _, unplayed = make_handler(matches, 'do_GET', path='/api/matches?action=outstanding')
            return (history['season'], [m['id'] for m in history['matches']],
                    [m['period_label'] for m in unplayed['matches']],
                    [m['period_label'] for m in get_player_matches('a')])

    assert shown() == (2026, ['old'], ['August 2026'], ['November 2026'])
    tables['season_state'][0]['current_season'] = 2027
    assert shown() == (2027, ['new'], ['March 2027'], ['February 2027'])
    assert len(tables['matches']) == 2


def test_score_boxes_work_for_every_member():
    """The boxes once read an organizer-only address, so members' boxes did nothing."""
    from pathlib import Path
    page = (Path(__file__).resolve().parents[1] / 'public/dashboard.html').read_text()
    grid = page.split('async function loadScoreGrid()')[1].split('async function loadMatchHistory()')[0]
    assert '/api/admin' not in grid
    assert '/api/matches?action=outstanding' in grid


def test_close_pairing_works_without_match_id_column():
    from api.matches import close_assignment
    tables = seed()

    class NoMatchIdTable(FakeTable):
        def execute(self):
            if self.op == 'update' and 'match_id' in (self.payload or {}):
                return FakeResult(data=[], error='HTTP 400: {"code":"PGRST204","message":"Could not find the \'match_id\' column"}')
            return super().execute()

    db = FakeDB(tables)
    assert close_assignment(lambda name: NoMatchIdTable(db, name), 'as1', 'm1') is None
    assert tables['match_assignments'][0]['status'] == 'completed'


# ---------- Monthly report email ----------

def _call_email(db, body, env, lock=('run-1', None)):
    import os
    import api.email as email
    with patch('api.supabase_http.table', db), \
            patch('api.email.try_start_run', return_value=lock), \
            patch('api.email.preflight', return_value=(True, {})), \
            patch('api.email.append_event'), \
            patch('api.email.update_run'), \
            patch.dict(os.environ, env, clear=False), \
            patch('api.email.send_bulk_emails', side_effect=AssertionError('provider called')) as provider:
        handler = email.handler(Mock(), None, None)
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = io.BytesIO()
        raw = json.dumps(body).encode()
        handler.rfile = io.BytesIO(raw)
        handler.headers = {'Authorization': f"Bearer {env.get('CRON_SECRET', '')}", 'Content-Length': str(len(raw))}
        handler.do_POST()
        return handler.send_response.call_args[0][0], json.loads(handler.wfile.getvalue()), provider


def test_monthly_report_goes_only_to_natalie_and_ashley():
    from api.email import MONTHLY_REPORT_RECIPIENTS
    assert MONTHLY_REPORT_RECIPIENTS == ('nmcoffen@gmail.com', 'ashleybrooke.kaufman@gmail.com')


def test_monthly_report_requires_cron_secret():
    import os
    import api.email as email
    from api.email_policy import CRON_PROTECTED_ACTIONS
    assert 'send_monthly_report' in CRON_PROTECTED_ACTIONS
    with patch.dict(os.environ, {'CRON_SECRET': 'right', 'EMAIL_DELIVERY_MODE': 'live'}), \
            patch('api.email.send_bulk_emails', side_effect=AssertionError('provider called')):
        handler = email.handler(Mock(), None, None)
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = io.BytesIO()
        raw = json.dumps({'action': 'send_monthly_report'}).encode()
        handler.rfile = io.BytesIO(raw)
        handler.headers = {'Authorization': 'Bearer wrong', 'Content-Length': str(len(raw))}
        handler.do_POST()
    assert handler.send_response.call_args[0][0] in (401, 403)


def test_monthly_report_never_contacts_provider_when_delivery_disabled():
    tables = {**seed(), 'email_delivery_log': [], 'memberships': [], 'membership_payments': [], 'match_participation': []}
    status, data, provider = _call_email(
        FakeDB(tables), {'action': 'send_monthly_report', 'period_label': 'August 2026'},
        {'CRON_SECRET': 's3cret', 'EMAIL_DELIVERY_MODE': 'disabled'})
    assert status == 200, data
    assert data['outcome'] == 'delivery_disabled'
    assert data['sent'] == 0
    provider.assert_not_called()


def test_monthly_report_only_confirms_an_existing_run_with_both_receipts():
    from api.email import MONTHLY_REPORT_RECIPIENTS
    from api.email_delivery import delivery_message_key

    period = 'August 2026'
    record = {'action': 'send_monthly_report', 'period_label': period}
    rows = [
        {**record, 'delivery_status': 'accepted', 'provider_id': f'fake-{index}',
         'message_key': delivery_message_key(record['action'], period, recipient)}
        for index, recipient in enumerate(MONTHLY_REPORT_RECIPIENTS)
    ]
    env = {'CRON_SECRET': 's3cret', 'EMAIL_DELIVERY_MODE': 'live'}
    for ledger, expected_status in [(rows[:1], 409), (rows, 200)]:
        status, data, provider = _call_email(
            FakeDB({'email_delivery_log': ledger}), record, env, lock=(None, 'Run already exists'))
        assert status == expected_status, data
        if status == 200:
            assert data['outcome'] == 'already_complete'
        provider.assert_not_called()


def test_monthly_report_refuses_to_send_without_a_run_lock():
    status, data, provider = _call_email(
        FakeDB({}), {'action': 'send_monthly_report', 'period_label': 'August 2026'},
        {'CRON_SECRET': 's3cret', 'EMAIL_DELIVERY_MODE': 'live'}, lock=(None, None))
    assert status == 503, data
    provider.assert_not_called()


def test_monthly_report_email_escapes_member_names():
    from api.email import get_monthly_report_email_html
    report = {
        'period': 'August 2026',
        'summary': {'pairings': 1, 'reported': 0, 'unreported': 1, 'extra_matches': 0},
        'pairings': [], 'extra_matches': [],
        'unreported': [{'player1_name': '<script>x</script>', 'player2_name': 'Bea'}],
        'standings': [], 'season_standings': [],
    }
    base = {'review_reason': None, 'days_left': 5, 'expires_on': '2027-02-01', 'status_label': 'Active',
            'payment_confirmed': True, 'payment_verified': False, 'payment_confirmed_on': '2027-01-05'}
    membership = {'members': [{**base, 'name': '<b>Cy</b>', 'status': 'active'},
                              {**base, 'name': 'Dot', 'status': 'expired', 'payment_verified': True}]}
    html = get_monthly_report_email_html(report, membership)
    assert '<b>Cy</b>' not in html and '1 active members, 1 expired' in html
    assert '<script>x</script>' not in html
    assert '&lt;script&gt;' in html


def test_previous_period_label_wraps_year():
    from datetime import datetime
    from api.email import previous_period_label
    assert previous_period_label(datetime(2026, 9, 2)) == 'August 2026'
    assert previous_period_label(datetime(2027, 1, 2)) == 'December 2026'


def test_monthly_report_workflow_is_separate_gated_and_fixed_recipients():
    from pathlib import Path
    import yaml
    root = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
    source = (root / 'monthly-report.yml').read_text()
    parsed = yaml.safe_load(source)
    assert parsed[True]['schedule'] == [{'cron': '17 17 2 * *'}]  # UTC only; no timezone key  # 'on' parses as True
    assert '.delivery_mode' in source
    assert "steps.delivery-mode.outputs.live == 'true'" in source
    assert 'send_monthly_report' in source
    assert 'send_admin_alert' not in source
    assert 'generate_pairings' not in source
    # the manual month input only reaches the shell through an env var
    assert 'PERIOD_INPUT: ${{ inputs.period_label }}' in source
    assert source.count('${{ inputs.period_label }}') == 1
    # the pairing workflow is untouched by the report
    assert 'send_monthly_report' not in (root / 'biweekly-emails.yml').read_text()


# ---------- New-signup notice to organizers ----------

def test_signup_notifies_only_natalie_and_ashley():
    from api.email import ORGANIZER_EMAILS
    assert ORGANIZER_EMAILS == ('nmcoffen@gmail.com', 'ashleybrooke.kaufman@gmail.com')
    tables = seed()
    with patch('api.email.send_email', return_value={'success': True, 'sent': True}) as send:
        status, data = _join(FakeDB(tables), JOIN_BODY)
    assert status == 200, data
    assert data['organizers_notified'] is True
    to, subject, html = send.call_args[0]
    assert to == ['nmcoffen@gmail.com', 'ashleybrooke.kaufman@gmail.com']
    assert 'rosa7@example.net' not in to  # never the new member's own address
    assert subject == 'New signup: Rosa Lee'
    assert 'Checked &quot;I paid&quot;' in html
    assert 'password' not in html.lower()


def test_rejoin_notice_says_rejoined():
    tables = seed()
    tables['players'].append({'id': 'r', 'name': 'Rosa Lee', 'email': 'rosa7@example.net',
                              'is_active': False, 'total_games': 0, 'matches_played': 0})
    with patch('api.email.send_email', return_value={'success': True, 'sent': True}) as send:
        status, _ = _join(FakeDB(tables), JOIN_BODY)
    assert status == 200
    assert send.call_args[0][1] == 'Re-joined: Rosa Lee'


def test_signup_succeeds_even_if_notice_fails():
    tables = seed()
    with patch('api.email.send_email', side_effect=RuntimeError('resend down')):
        status, data = _join(FakeDB(tables), JOIN_BODY)
    assert status == 200, data
    assert data['organizers_notified'] is False
    assert any(p['email'] == 'rosa7@example.net' for p in tables['players'])


def test_signup_notice_blocked_when_delivery_not_live():
    import os
    tables = seed()
    with patch.dict(os.environ, {'EMAIL_DELIVERY_MODE': 'disabled'}), \
            patch('resend.Emails.send', side_effect=AssertionError('provider called')):
        status, data = _join(FakeDB(tables), JOIN_BODY)
    assert status == 200, data
    assert data['organizers_notified'] is False


def test_signup_notice_escapes_names():
    from api.email import get_new_signup_email_html
    html = get_new_signup_email_html({'name': '<img src=x onerror=alert(1)>', 'email': 'a@b.co'})
    assert '<img src=x' not in html
    assert '&lt;img' in html


def _player_submit(db, **scores):
    import api.matches as matches
    with patch('api.supabase_http.table', db), \
            patch('api.auth.verify_session', return_value='a@example.net'):
        return make_handler(matches, 'do_POST', {
            'assignment_id': 'as1', 'player1_id': 'a', 'player2_id': 'c',
            'period_label': 'August 2026', **scores,
        }, path='/api/matches')


def test_player_can_log_a_match_cut_short_by_the_court_reservation():
    # Owner decision, November 2026: a real score is always accepted.
    tables = seed()
    tables['players'][0]['is_admin'] = False
    db = FakeDB(tables)
    status, data = _player_submit(db, set1_p1=7, set1_p2=5, set2_p1=5, set2_p2=1)
    assert status == 201 and data['success'] is True
    assert data['notice']  # friendly heads-up, not an error
    assert data['games_added'] == {'player1': 12, 'player2': 6}
    assert tables['match_assignments'][0]['status'] != 'pending'


def test_finished_match_gets_no_unfinished_notice():
    tables = seed()
    tables['players'][0]['is_admin'] = False
    status, data = _player_submit(FakeDB(tables), set1_p1=6, set1_p2=4, set2_p1=6, set2_p2=3)
    assert status == 201 and data['notice'] is None


def test_player_blank_or_impossible_scores_are_still_rejected():
    for scores in (
        dict(set1_p1=0, set1_p2=0, set2_p1=0, set2_p2=0),
        dict(set1_p1=9, set1_p2=2, set2_p1=6, set2_p2=3),
    ):
        tables = seed()
        tables['players'][0]['is_admin'] = False
        status, data = _player_submit(FakeDB(tables), **scores)
        assert status == 400 and data['success'] is False
        assert tables['match_assignments'][0]['status'] == 'pending'


def test_admin_player_update_reads_back_only_admin_columns():
    import api.admin as admin
    seen = []
    real_select = FakeTable.select

    def spy(self, columns='*'):
        if self.name == 'players':
            seen.append(columns)
        return real_select(self, columns)

    with patch.object(FakeTable, 'select', spy):
        status, body = call_admin(FakeDB(seed()), 'do_POST',
                                  {'action': 'deactivate', 'player_id': 'a'})
    assert status == 200
    assert '*' not in seen
    assert seen[-1] == admin.ADMIN_COLUMNS
    assert 'password' not in admin.ADMIN_COLUMNS and 'token' not in admin.ADMIN_COLUMNS


def test_every_action_the_pages_send_exists_in_the_admin_api():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    api = (root / 'api/admin.py').read_text()
    source = (root / 'public/admin.html').read_text()
    sent = set(re.findall(r"action: '(\w+)'", source))
    assert 'activate' in sent and 'deactivate' in sent
    assert [a for a in sorted(sent) if f"'{a}'" not in api and a != 'generate_pairings'] == []


def test_restore_makes_a_removed_member_active_again():
    tables = seed()
    tables['players'].append({'id': 'r', 'name': 'Rosa Lee', 'email': 'rosa7@example.net', 'is_active': False,
                              'total_games': 41, 'matches_played': 5})
    status, data = call_admin(FakeDB(tables), 'do_POST', {'action': 'activate', 'player_id': 'r'})
    assert status == 200, data
    assert tables['players'][-1]['is_active'] is True
