"""
Tests for the pairing algorithm in api/pairings.py.
All tests are mocked — no real DB calls.
"""
from datetime import date, timedelta
from unittest.mock import patch


# ─── Helpers ─────────────────────────────────────────────────────────────────

def make_player(id, name, band='competitive', rms=7.0, email=None,
                is_active=True, tier='player', unavailable_until=None):
    """Create a minimal player dict for testing."""
    return {
        'id': id,
        'name': name,
        'email': email or f'{name.lower().replace(" ", "")}@example.net',
        'rms': rms,
        'rms_score': rms,
        'band': band,
        'band_order': {'new': 0, 'developing': 1, 'competitive': 2, 'strong': 3, 'dominant': 4}[band],
        'is_active': is_active,
        'membership_tier': tier,
        'unavailable_until': unavailable_until,
        'avail_weekday_early': False,
        'avail_weekday_day': True,
        'avail_weekday_late': False,
        'avail_weekend_early': False,
        'avail_weekend_day': True,
        'avail_weekend_late': False,
        'available_morning': False,
        'available_afternoon': True,
        'available_evening': False,
    }


def make_assignment(p1_id, p2_id, period_label='January 2026', assigned_at='2026-01-01'):
    """Create a minimal match_assignment dict for testing."""
    return {
        'player1_id': p1_id,
        'player2_id': p2_id,
        'period_label': period_label,
        'assigned_at': assigned_at,
    }


def make_match(p1_id, p2_id, s1p1=6, s1p2=4, s2p1=6, s2p2=3):
    """Create a minimal match dict for testing."""
    return {
        'player1_id': p1_id,
        'player2_id': p2_id,
        'set1_p1': s1p1, 'set1_p2': s1p2,
        'set2_p1': s2p1, 'set2_p2': s2p2,
    }


from api.pairings import (
    _load_all_match_scores,
    is_player_available,
    generate_pairings,
)


# ─── is_player_available ─────────────────────────────────────────────────────

class TestIsPlayerAvailable:
    def test_active_player_is_available(self):
        p = make_player(1, 'Alice')
        assert is_player_available(p) is True

    def test_inactive_player_is_not_available(self):
        p = make_player(1, 'Alice', is_active=False)
        assert is_player_available(p) is False

    def test_social_butterfly_is_not_available(self):
        p = make_player(1, 'Alice', tier='social_butterfly')
        assert is_player_available(p) is False

    def test_admin_email_is_not_available(self):
        with patch.dict('os.environ', {'ADMIN_EMAIL': 'admin@test.com'}):
            p = make_player(1, 'Admin', email='admin@test.com')
            assert is_player_available(p) is False

    def test_default_admin_email_is_not_available(self):
        import os
        os.environ.pop('ADMIN_EMAIL', None)
        p = make_player(1, 'Khamel', email='khamel@khamel.com')
        assert is_player_available(p) is False

    def test_old_sit_out_date_no_longer_matters(self):
        # Opting in each month replaced sitting out
        p = make_player(1, 'Alice', unavailable_until=str(date.today() + timedelta(days=30)))
        assert is_player_available(p) is True


# ─── Exhaustion Algorithm ────────────────────────────────────────────────────

class TestExhaustionAlgorithm:
    """
    Core test: previously-paired players should NOT be re-paired in Pass 1.
    """

    def test_avoids_previous_pairs(self):
        """
        6 players: A-F. A+B previously paired, C+D previously paired.
        Expected: A is NOT paired with B; C is NOT paired with D.
        """
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
            make_player(3, 'C', band='competitive', rms=7.0),
            make_player(4, 'D', band='competitive', rms=7.0),
            make_player(5, 'E', band='competitive', rms=7.0),
            make_player(6, 'F', band='competitive', rms=7.0),
        ]
        all_assignments = [
            make_assignment(1, 2, 'January 2026'),  # A+B played before
            make_assignment(3, 4, 'January 2026'),  # C+D played before
        ]

        pairings, skipped, forced_repeats = generate_pairings(
            players, [], all_assignments, []
        )

        assert len(pairings) == 3, f"Expected 3 pairings, got {len(pairings)}"
        assert len(forced_repeats) == 0, f"Expected no forced repeats, got {forced_repeats}"

        for p in pairings:
            ids = frozenset([p['player1']['id'], p['player2']['id']])
            assert ids != frozenset([1, 2]), "A+B should not be paired (they played before)"
            assert ids != frozenset([3, 4]), "C+D should not be paired (they played before)"

    def test_extra_matches_prevent_repeats(self):
        """
        Players who logged an extra match (via 'Log Extra Match') should NOT be
        re-paired, even though there's no match_assignment for them.
        Regression test for May 2026: Natalie+Katie played an extra match but
        got formally paired again because only match_assignments was checked.
        """
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
            make_player(3, 'C', band='competitive', rms=7.0),
            make_player(4, 'D', band='competitive', rms=7.0),
            make_player(5, 'E', band='competitive', rms=7.0),
            make_player(6, 'F', band='competitive', rms=7.0),
        ]
        # No formal assignments, but A+B have a logged extra match
        all_assignments = []
        all_matches = [
            make_match(1, 2),  # A+B played an extra match
        ]

        pairings, skipped, forced_repeats = generate_pairings(
            players, [], all_assignments, all_matches
        )

        assert len(pairings) == 3, f"Expected 3 pairings, got {len(pairings)}"
        assert len(forced_repeats) == 0, f"Expected no forced repeats, got {forced_repeats}"

        for p in pairings:
            ids = frozenset([p['player1']['id'], p['player2']['id']])
            assert ids != frozenset([1, 2]), "A+B should not be paired (they logged an extra match)"

    def test_all_players_get_paired(self):
        """6 fresh players with no history — all 6 should be paired."""
        players = [make_player(i, f'P{i}', band='competitive', rms=7.0) for i in range(1, 7)]

        pairings, skipped, forced_repeats = generate_pairings(players, [], [], [])

        assert len(pairings) == 3
        assert len(skipped) == 0

    def test_forced_repeat_only_when_no_other_option(self):
        """
        2 players who've played before — only option is to pair them.
        Should be logged as forced repeat.
        """
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
        ]
        all_assignments = [
            make_assignment(1, 2, 'January 2026'),  # A+B played before
        ]

        pairings, skipped, forced_repeats = generate_pairings(
            players, [], all_assignments, []
        )

        assert len(pairings) == 1, "Should still create a pairing (forced repeat)"
        assert frozenset([1, 2]) in forced_repeats, "A+B should be logged as forced repeat"

    def test_hard_blocked_pair_never_paired(self):
        """Hard-blocked pair (would_not_play_again) should never be matched even in Pass 2."""
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
        ]
        blocked_pairs = [{'player_a': 1, 'player_b': 2}]

        pairings, skipped, forced_repeats = generate_pairings(
            players, blocked_pairs, [], []
        )

        assert len(pairings) == 0, "Hard-blocked pair should never be paired"
        assert len(skipped) == 2, "Both players should be in skipped"

    def test_cross_band_pairing_when_same_band_exhausted(self):
        """
        4 players: A,B in competitive; C,D in strong.
        A+B paired before, C+D paired before.
        Should cross-band pair: A+C or A+D, and B+D or B+C.
        """
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
            make_player(3, 'C', band='strong', rms=10.0),
            make_player(4, 'D', band='strong', rms=10.0),
        ]
        all_assignments = [
            make_assignment(1, 2, 'January 2026'),  # A+B played
            make_assignment(3, 4, 'January 2026'),  # C+D played
        ]

        pairings, skipped, forced_repeats = generate_pairings(
            players, [], all_assignments, []
        )

        assert len(pairings) == 2, f"Expected 2 cross-band pairings, got {len(pairings)}"
        assert len(forced_repeats) == 0, "No forced repeats needed"
        for p in pairings:
            ids = frozenset([p['player1']['id'], p['player2']['id']])
            assert ids != frozenset([1, 2]), "A+B should not be re-paired"
            assert ids != frozenset([3, 4]), "C+D should not be re-paired"

    def test_inactive_player_excluded(self):
        """Inactive players should not be paired."""
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0, is_active=False),
            make_player(3, 'C', band='competitive', rms=7.0),
        ]

        pairings, skipped, forced_repeats = generate_pairings(players, [], [], [])

        # B is inactive, so A+C pair; B is not in pairings
        assert len(pairings) == 1
        for p in pairings:
            assert p['player1']['id'] != 2
            assert p['player2']['id'] != 2

    def test_social_butterfly_excluded(self):
        """Social Butterflies should not be paired."""
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0, tier='social_butterfly'),
            make_player(3, 'C', band='competitive', rms=7.0),
        ]

        pairings, skipped, forced_repeats = generate_pairings(players, [], [], [])

        assert len(pairings) == 1
        for p in pairings:
            assert p['player1']['id'] != 2
            assert p['player2']['id'] != 2


class TestValidationGate:
    """
    Test the validation checks in do_POST before insert/email.
    We test generate_pairings() output properties since the gate
    reads directly from its results.
    """

    def test_no_duplicate_players_in_pairings(self):
        """Each player should appear in at most one pairing."""
        players = [make_player(i, f'P{i}', band='competitive', rms=7.0) for i in range(1, 7)]

        pairings, skipped, forced_repeats = generate_pairings(players, [], [], [])

        seen = set()
        for p in pairings:
            p1_id = p['player1']['id']
            p2_id = p['player2']['id']
            assert p1_id not in seen, f"Player {p1_id} appears in multiple pairings"
            assert p2_id not in seen, f"Player {p2_id} appears in multiple pairings"
            seen.add(p1_id)
            seen.add(p2_id)

    def test_forced_repeat_tracked_correctly(self):
        """A forced repeat is in forced_repeats; a fresh pair is not."""
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
        ]
        all_assignments = [make_assignment(1, 2, 'January 2026')]

        pairings, skipped, forced_repeats = generate_pairings(
            players, [], all_assignments, []
        )

        # The only possible pairing (A+B) should be in forced_repeats
        assert frozenset([1, 2]) in forced_repeats

    def test_fresh_pair_not_in_forced_repeats(self):
        """Fresh pairings should never appear in forced_repeats."""
        players = [
            make_player(1, 'A', band='competitive', rms=7.0),
            make_player(2, 'B', band='competitive', rms=7.0),
        ]
        # No history — fresh pair
        pairings, skipped, forced_repeats = generate_pairings(players, [], [], [])

        assert len(pairings) == 1
        assert len(forced_repeats) == 0
        assert frozenset([1, 2]) not in forced_repeats

    def test_avoidable_repeat_would_fail_gate(self):
        """
        Simulate the avoidable repeat check: if A+B appear in pairings
        and are in all_time_pairs but NOT in forced_repeats, the gate should flag it.
        This tests the logic described in the gate, not the HTTP handler directly.
        """
        # Build all_time_pairs from assignments
        all_assignments = [make_assignment(1, 2, 'January 2026')]
        all_time_pairs = {}
        for m in all_assignments:
            key = frozenset([m['player1_id'], m['player2_id']])
            if key not in all_time_pairs:
                all_time_pairs[key] = m.get('period_label', '')

        # Simulate a pairing that the gate would reject:
        # A+B are in all_time_pairs but not in forced_repeats
        fake_pairing = {'player1': {'id': 1, 'name': 'A'}, 'player2': {'id': 2, 'name': 'B'}}
        forced_repeats = set()  # Empty — not tracked as forced

        def gate_check(pairings, all_time_pairs, forced_repeats):
            for p in pairings:
                key = frozenset([p['player1']['id'], p['player2']['id']])
                if key in all_time_pairs and key not in forced_repeats:
                    return False, f"Avoidable repeat: {p['player1']['name']} + {p['player2']['name']}"
            return True, None

        ok, err = gate_check([fake_pairing], all_time_pairs, forced_repeats)
        assert not ok, "Gate should reject avoidable repeat"
        assert 'Avoidable repeat' in err

    def test_gate_passes_for_forced_repeats(self):
        """
        If A+B are in all_time_pairs AND in forced_repeats, gate should allow it.
        """
        all_assignments = [make_assignment(1, 2, 'January 2026')]
        all_time_pairs = {frozenset([1, 2]): 'January 2026'}
        forced_repeats = {frozenset([1, 2])}  # Tracked as unavoidable

        fake_pairing = {'player1': {'id': 1, 'name': 'A'}, 'player2': {'id': 2, 'name': 'B'}}

        def gate_check(pairings, all_time_pairs, forced_repeats):
            for p in pairings:
                key = frozenset([p['player1']['id'], p['player2']['id']])
                if key in all_time_pairs and key not in forced_repeats:
                    return False, f"Avoidable repeat"
            return True, None

        ok, err = gate_check([fake_pairing], all_time_pairs, forced_repeats)
        assert ok, "Gate should allow forced repeat"
        assert err is None


class TestMatchHistoryPagination:
    def test_loader_reads_all_pages_without_a_500_row_ceiling(self):
        first_page = [{"id": index} for index in range(500)]
        second_page = [{"id": 500}]
        ranges = []

        class Result:
            def __init__(self, data):
                self.data = data
                self.error = None

        class Query:
            def select(self, _columns):
                return self

            def order(self, _column, desc=False):
                return self

            def range(self, start, end):
                ranges.append((start, end))
                self.page = first_page if start == 0 else second_page
                return self

            def execute(self):
                return Result(self.page)

        class FakeTable:
            def __call__(self, _name):
                return Query()

        response = _load_all_match_scores(FakeTable())

        assert response.error is None
        assert len(response.data) == 501
        assert ranges == [(0, 499), (500, 999)]


def _post_pairings(body, today=date(2027, 1, 4)):
    import io
    import json
    from unittest.mock import Mock, patch
    import api.pairings as pairings

    raw = json.dumps(body).encode()
    instance = pairings.handler(Mock(), None, None)
    instance.headers = {'Content-Length': str(len(raw))}
    instance.rfile = io.BytesIO(raw)
    instance.wfile = io.BytesIO()
    instance.send_response = Mock()
    instance.send_header = Mock()
    instance.end_headers = Mock()
    start_run = Mock(return_value=(None, 'stop here'))
    with patch.object(pairings, '_is_cron_or_verified_admin', return_value=True), \
            patch.object(pairings, 'try_start_run', start_run), \
            patch.object(pairings, 'league_today', return_value=today), \
            patch('api.supabase_http.table', Mock()):
        instance.do_POST()
    return instance.send_response.call_args[0][0], json.loads(instance.wfile.getvalue()), start_run


def test_paused_month_refuses_generation_before_any_run_starts():
    status, payload, start_run = _post_pairings({'period_label': 'December 2026'})
    assert status == 409
    assert 'paused' in payload['error']
    start_run.assert_not_called()


def test_unpaused_month_still_reaches_generation():
    status, _, start_run = _post_pairings({'period_label': 'January 2027'})
    assert status == 409
    start_run.assert_called_once()


def test_pairings_wait_until_opt_in_closes():
    status, payload, start_run = _post_pairings({'period_label': 'January 2027'}, today=date(2027, 1, 3))
    assert status == 409
    assert 'January 4' in payload['error']
    start_run.assert_not_called()


def test_only_active_opted_in_members_are_in_the_pool():
    from api.pairings import split_by_eligibility
    names = lambda group: [p['name'] for p in group]
    players = [make_player(i, n) for i, n in enumerate(('In', 'LastDay', 'Lapsed', 'NoAnswer', 'SaidNo', 'NoMembership'))]
    memberships = {0: {'expires_on': '2027-06-01'}, 1: {'expires_on': '2027-01-04'}, 2: {'expires_on': '2027-01-03'},
                   3: {'expires_on': '2027-06-01'}, 4: {'expires_on': '2027-06-01'}}
    answers = {0: True, 1: True, 2: True, 4: False, 5: True}
    pool, lapsed, not_in = split_by_eligibility(players, memberships, answers, date(2027, 1, 4))
    assert names(pool) == ['In', 'LastDay']
    assert names(lapsed) == ['Lapsed', 'NoMembership']
    assert names(not_in) == ['NoAnswer', 'SaidNo']


def _rotation_roster():
    return [
        make_player(str(i), f'Player {i}') for i in range(3)
    ] + [
        make_player('n', 'Natalie', email='nmcoffen@gmail.com'),
        make_player('a', 'Ashley', email='ashleybrooke.kaufman@gmail.com'),
    ]


def _sits_out(period, history=()):
    from api.pairings import generate_pairings
    assignments = [
        {'player1_id': first, 'player2_id': second, 'period_label': month}
        for month, first, second in history
    ]
    _, skipped, _ = generate_pairings(_rotation_roster(), [], assignments, [], period_label=period)
    return [p['name'] for p in skipped]


def test_natalie_is_next_in_january_after_ashley_sat_out_november():
    assert _sits_out('January 2027') == ['Natalie']


def test_turn_passes_back_and_forth_however_the_months_fall():
    # The old rule picked by calendar month. Odd counts in February, April and
    # June would have made the same organizer sit out all three.
    history = [('January 2027', 'a', '0')]  # Natalie sat out
    assert _sits_out('February 2027', history) == ['Ashley']
    history.append(('February 2027', 'n', '0'))  # Ashley sat out
    assert _sits_out('April 2027', history) == ['Natalie']
    history.append(('April 2027', 'a', '0'))  # Natalie sat out
    assert _sits_out('June 2027', history) == ['Ashley']


def test_even_month_where_both_played_keeps_the_turn():
    history = [
        ('January 2027', 'a', '0'),  # Natalie sat out
        ('February 2027', 'n', '0'),
        ('February 2027', 'a', '1'),  # Both played
    ]
    assert _sits_out('March 2027', history) == ['Ashley']


def test_only_months_before_this_one_count():
    history = [('January 2027', 'a', '0'), ('March 2027', 'n', '0')]
    assert _sits_out('February 2027', history) == ['Ashley']


def test_months_before_the_starting_point_are_ignored():
    assert _sits_out('January 2027', [('October 2026', 'n', '0')]) == ['Natalie']


def test_unavailable_organizer_cannot_be_chosen():
    from api.pairings import generate_pairings
    # Three players plus Ashley, plus one more to keep the count odd without Natalie.
    roster = [p for p in _rotation_roster() if p['name'] != 'Natalie'] + [make_player('x', 'Player X')]
    _, skipped, _ = generate_pairings(roster, [], [], [], period_label='January 2027')
    assert [p['name'] for p in skipped] == ['Ashley']


def _skip_notice(skipped, deliver):
    from unittest.mock import patch
    import api.pairings as pairings
    with patch.object(pairings, 'deliver_batch', deliver), \
            patch.object(pairings, 'build_delivery_rows', return_value=[{}]):
        return pairings._send_admin_skip_notices(skipped, 'November 2026', 'run-1')


def test_skipped_organizer_gets_a_notice():
    from unittest.mock import Mock
    deliver = Mock(return_value={'outcome': 'accepted'})
    ashley = make_player('a', 'Ashley Brooke Kaufman', email='ashleybrooke.kaufman@gmail.com')
    assert _skip_notice([ashley], deliver) == 'accepted'
    message = deliver.call_args[0][0][0]
    assert message['to'] == ['ashleybrooke.kaufman@gmail.com']
    assert 'sitting out November' in message['subject']
    assert 'Hey Ashley,' in message['html']
    assert 'You and Natalie take turns' in message['html']
    assert 'Natalie sits out next time' in message['html']
    assert 'other organizer' not in message['html']


def test_skip_notice_to_natalie_names_ashley():
    from unittest.mock import Mock
    deliver = Mock(return_value={'outcome': 'accepted'})
    natalie = make_player('n', 'Natalie Coffen', email='nmcoffen@gmail.com')
    _skip_notice([natalie], deliver)
    html = deliver.call_args[0][0][0]['html']
    assert 'Hey Natalie,' in html
    assert 'You and Ashley take turns' in html


def test_non_organizer_gets_no_skip_notice():
    from unittest.mock import Mock
    deliver = Mock()
    assert _skip_notice([make_player('x', 'Player X')], deliver) is None
    deliver.assert_not_called()


def test_skip_notice_failure_never_breaks_the_pairing_run():
    from unittest.mock import Mock
    deliver = Mock(side_effect=RuntimeError('provider down'))
    ashley = make_player('a', 'Ashley', email='ashleybrooke.kaufman@gmail.com')
    assert _skip_notice([ashley], deliver) == 'pre_send_failure'
