"""Runs migrations/10 and 11 on a real, throwaway Postgres (Docker). Skips without it."""
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

MIGRATION = (Path(__file__).parents[1] / 'migrations' / '10_memberships_2027.sql').read_text()
MONTH_END = (Path(__file__).parents[1] / 'migrations' / '11_membership_month_end.sql').read_text()
BASE = """
CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role;
CREATE TABLE players (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), name TEXT, rank INT, total_games INT DEFAULT 0,
  matches_played INT DEFAULT 0, is_active BOOLEAN DEFAULT TRUE, membership_tier TEXT DEFAULT 'player',
  has_paid BOOLEAN DEFAULT FALSE, reported_paid BOOLEAN DEFAULT FALSE, reported_paid_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ);
CREATE TABLE matches (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), player1_id UUID, player2_id UUID,
  set1_p1 INT, set1_p2 INT, set2_p1 INT, set2_p2 INT, player1_games INT, player2_games INT,
  is_forfeit BOOLEAN DEFAULT FALSE, period_label TEXT);
CREATE TABLE match_assignments (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), player1_id UUID, player2_id UUID,
  period_label TEXT, status TEXT, match_id UUID);
CREATE FUNCTION recalculate_rankings() RETURNS void LANGUAGE sql AS $$
  UPDATE players p SET rank = r.n FROM (SELECT id, ROW_NUMBER() OVER (ORDER BY total_games DESC, name) n FROM players) r
  WHERE p.id = r.id $$;
CREATE FUNCTION update_player_games() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NEW; END $$;
CREATE TRIGGER t AFTER INSERT ON matches FOR EACH ROW EXECUTE FUNCTION update_player_games();
INSERT INTO players (id, name, total_games, matches_played, membership_tier, has_paid, reported_paid, reported_paid_at, created_at) VALUES
 ('00000000-0000-0000-0000-000000000001','ann',40,5,'player',true,false,null,'2026-01-10 05:00+00'),
 ('00000000-0000-0000-0000-000000000002','bea',30,5,'player',true,false,null,'2025-12-06 11:46+00'),
 ('00000000-0000-0000-0000-000000000003','cat',20,5,'player',true,false,null,'2025-12-06 11:46+00'),
 ('00000000-0000-0000-0000-000000000004','dee',0,0,'social_butterfly',true,false,null,'2026-06-07 20:00+00'),
 ('00000000-0000-0000-0000-000000000005','eve',0,0,'player',false,true,'2026-12-06 20:00+00','2026-12-06 20:00+00'),
 ('00000000-0000-0000-0000-000000000006','adm',0,0,'admin',true,false,null,'2025-12-07 20:00+00'),
 ('00000000-0000-0000-0000-000000000007','fay',0,0,'player',false,false,null,'2026-12-01 20:00+00'),
 ('00000000-0000-0000-0000-000000000008','gia',0,0,'player',true,false,null,'2026-06-01 20:00+00'),
 ('00000000-0000-0000-0000-000000000009','hal',0,0,'player',true,false,null,'2026-06-01 20:00+00');
"""


def pid(n):
    return f"'00000000-0000-0000-0000-00000000000{n}'"


@pytest.fixture(scope='module')
def psql():
    if not shutil.which('docker') or subprocess.run(['docker', 'info'], capture_output=True).returncode:
        pytest.skip('Docker is not available')
    name = f'networth-migration-{uuid.uuid4().hex[:8]}'
    started = subprocess.run(['docker', 'run', '--rm', '-d', '--name', name, '-e', 'POSTGRES_PASSWORD=x',
                              'postgres:16-alpine'], capture_output=True, text=True)
    if started.returncode:
        pytest.skip(f'Could not start Postgres: {started.stderr[:200]}')

    def run(sql, ok=True):
        r = subprocess.run(['docker', 'exec', '-i', name, 'psql', '-h', '127.0.0.1', '-U', 'postgres', '-qAt',
                            '-v', 'ON_ERROR_STOP=1'], input=sql, capture_output=True, text=True)
        if ok:
            assert r.returncode == 0, r.stderr
            return r.stdout.strip()
        assert r.returncode != 0
        return r.stderr
    try:
        for _ in range(60):
            if subprocess.run(['docker', 'exec', name, 'pg_isready', '-h', '127.0.0.1', '-U', 'postgres'],
                              capture_output=True).returncode == 0:
                break
            time.sleep(0.5)
        run(BASE)
        run(MIGRATION)
        yield run
    finally:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True)


def pay(psql, player, paid_on, ok=True, by='NULL', window=45):
    return psql(f"SELECT kind, status, term_start, term_end FROM record_membership_payment("
                f"{pid(player)}, '{paid_on}', 50, {window}, {by})", ok)


def dates(psql, player):
    return psql(f"SELECT start_date, expires_on FROM memberships WHERE player_id = {pid(player)}")


# Tests run in order on one database.
def test_backfill_dates_flags_and_rerun(psql):
    query = "SELECT p.name, start_date, expires_on, needs_review FROM memberships JOIN players p ON p.id = player_id ORDER BY 1"
    assert psql(query).splitlines() == [
        'ann|2026-01-09|2027-01-09|f',   # Los Angeles date, one year; month end comes in 11
        'bea|2026-01-09|2027-01-09|f', 'cat|2026-01-09|2027-01-09|f',   # loaded December 6, 2025
        'dee|||f',                       # social: joins by paying
        'eve|2026-12-06|2027-12-06|f',   # honor system: her own "I paid" counts
        'fay|||f',                       # never paid
        'gia|||t', 'hal|||t',            # another bulk load: no guessed date
    ]
    payments = "SELECT p.name, amount, confirmed_on, status, term_end FROM membership_payments JOIN players p ON p.id = player_id ORDER BY 1"
    expected = ['ann|35||verified|2027-01-09', 'bea|35||verified|2027-01-09', 'cat|35||verified|2027-01-09',
                'dee|45||verified|', 'eve|35|2026-12-06|confirmed|2027-12-06',
                'gia|35||verified|', 'hal|35||verified|']
    assert psql(payments).splitlines() == expected
    psql(f"UPDATE memberships SET needs_review = false, start_date = '2026-01-05', expires_on = '2027-01-05' WHERE player_id = {pid(2)}")
    psql(MIGRATION)
    assert psql(query).splitlines()[1] == 'bea|2026-01-05|2027-01-05|f'
    assert psql(payments).splitlines() == expected


def test_month_end_moves_every_end_date_and_its_payment(psql):
    starts = "SELECT player_id, start_date FROM memberships ORDER BY 1"
    before = psql(starts)
    for _ in range(2):               # a second run changes nothing
        psql(MONTH_END)
        assert psql("SELECT p.name, expires_on FROM memberships JOIN players p ON p.id = player_id "
                    "WHERE expires_on IS NOT NULL ORDER BY 1").splitlines() == [
            'ann|2027-01-31', 'bea|2027-01-31', 'cat|2027-01-31', 'eve|2027-12-31']
        assert psql("SELECT DISTINCT term_end FROM membership_payments WHERE term_end IS NOT NULL ORDER BY 1").splitlines() == [
            '2027-01-31', '2027-12-31']
    assert psql(starts) == before
    assert psql("SELECT month_end('2027-02-10'), month_end('2028-02-29'), month_end('2027-12-31')") == '2027-02-28|2028-02-29|2027-12-31'


def test_free_weeks_end_with_the_month(psql):
    # The year was up January 9: she can still renew January 20 and loses nothing
    sql = ("BEGIN; SELECT term_start, term_end FROM record_membership_payment(%s, '%s', 50, 45, NULL); ROLLBACK;")
    assert psql(sql % (pid(3), '2027-01-20')) == '2027-01-31|2028-01-31'
    assert psql(sql % (pid(3), '2027-01-31')) == '2027-01-31|2028-01-31'
    assert psql(sql % (pid(3), '2027-02-01')) == '2027-02-01|2028-02-29'


def test_active_member_is_extended_from_the_expiration_date_once(psql):
    assert pay(psql, 1, '2027-01-02') == 'renewed|confirmed|2027-01-31|2028-01-31'
    assert dates(psql, 1) == '2026-01-09|2028-01-31'
    assert 'renewal not due' in pay(psql, 1, '2027-01-02', ok=False)   # double click
    assert psql(f"SELECT count(*) FROM membership_payments WHERE player_id = {pid(1)}") == '2'


def test_expiration_day_still_extends(psql):
    assert pay(psql, 2, '2027-01-31') == 'renewed|confirmed|2027-01-31|2028-01-31'


def test_lapsed_member_starts_a_new_term_on_the_payment_date(psql):
    assert pay(psql, 5, '2028-03-01') == 'renewed|confirmed|2028-03-01|2029-03-31'
    assert dates(psql, 5) == '2028-03-01|2029-03-31'


def test_member_with_unknown_dates_can_renew(psql):
    assert pay(psql, 8, '2027-01-02') == 'renewed|confirmed|2027-01-02|2028-01-31'
    assert psql(f"SELECT needs_review FROM memberships WHERE player_id = {pid(8)}") == 'f'


def test_social_member_is_only_converted_by_paying(psql):
    tier = f"SELECT membership_tier FROM players WHERE id = {pid(4)}"
    assert psql(tier) == 'social_butterfly'
    pay(psql, 4, '2027-01-02')
    assert psql(tier) == 'player'


def test_organizer_records_and_rejects(psql):
    assert pay(psql, 7, '2027-01-02', by="'org'") == 'new|verified|2027-01-02|2028-01-31'
    last = f"SELECT id FROM membership_payments WHERE player_id = {pid(7)} ORDER BY created_at DESC LIMIT 1"
    assert psql(f"SELECT status FROM reject_membership_payment(({last}), 'org')") == 'rejected'
    assert dates(psql, 7) == '|'
    assert 'payment not found' in psql(f"SELECT reject_membership_payment(({last}), 'org')", ok=False)
    assert pay(psql, 7, '2027-01-03') == 'new|confirmed|2027-01-03|2028-01-31'
    psql(f"UPDATE memberships SET expires_on = '2028-02-01' WHERE player_id = {pid(7)}")
    assert 'dates changed since' in psql(f"SELECT reject_membership_payment(({last}), 'org')", ok=False)


def test_participation_closes_when_pairings_exist(psql):
    call = "SELECT set_participation(%s, 'January 2027', %s, 'email')"
    assert psql(call % (pid(1), 'true')) == 't'
    assert psql(call % (pid(1), 'false')) == 't'
    assert psql('SELECT opted_in, count(*) FROM match_participation GROUP BY 1') == 'f|1'
    psql(f"INSERT INTO match_assignments (player1_id, player2_id, period_label) VALUES ({pid(3)}, {pid(5)}, 'January 2027')")
    assert psql(call % (pid(1), 'true')) == 'f'
    assert psql('SELECT opted_in, count(*) FROM match_participation GROUP BY 1') == 'f|1'


def test_new_season_resets_totals_and_keeps_history(psql):
    totals = "SELECT name, total_games, matches_played FROM players WHERE name IN ('ann','bea') ORDER BY 1"

    def play(period, g1, g2):
        psql(f"INSERT INTO matches (player1_id, player2_id, set1_p1, set1_p2, set2_p1, set2_p2, player1_games, player2_games, period_label) "
             f"VALUES ({pid(1)}, {pid(2)}, 6, 4, {g1 - 6}, {g2 - 4}, {g1}, {g2}, '{period}')")
    play('November 2026', 12, 7)
    assert psql(totals).splitlines() == ['ann|52|6', 'bea|37|6']
    play('January 2027', 12, 5)      # entered before the season switch
    assert psql(totals).splitlines() == ['ann|52|6', 'bea|37|6']

    assert psql('SELECT start_season(2027)') == 't'
    assert psql(totals).splitlines() == ['ann|12|1', 'bea|5|1']
    assert psql('SELECT start_season(2027)') == 'f'
    assert psql('SELECT start_season(2026)') == 'f'
    assert psql(totals).splitlines() == ['ann|12|1', 'bea|5|1']
    assert psql('SELECT count(*) FROM matches') == '2'

    # A late 2026 score, an edit, and a delete all land in the right season
    archived = f"SELECT total_games, matches_played FROM season_standings WHERE season = 2026 AND player_id = {pid(1)}"
    assert psql(archived) == '52|6'
    november = psql("SELECT id FROM matches WHERE period_label = 'November 2026'")
    psql(f"SELECT admin_update_match_score('{november}', 6, 4, 4, 6)")
    assert psql(archived) == '50|6'
    psql(f"SELECT admin_delete_match_score('{november}')")
    assert psql(archived) == '40|5'
    january = psql("SELECT id FROM matches WHERE period_label = 'January 2027'")
    psql(f"SELECT admin_update_match_score('{january}', 6, 0, 6, 0)")
    assert psql(totals).splitlines() == ['ann|12|1', 'bea|0|1']


def test_renewal_does_not_touch_performance_data(psql):
    before = psql(f"SELECT total_games, matches_played FROM players WHERE id = {pid(1)}")
    assert pay(psql, 1, '2027-12-20').startswith('renewed')
    assert psql(f"SELECT total_games, matches_played FROM players WHERE id = {pid(1)}") == before


def test_public_roles_cannot_read_or_call(psql):
    assert 'permission denied' in psql("SET ROLE anon; SELECT * FROM memberships", ok=False)
    assert 'permission denied' in psql("SET ROLE anon; SELECT start_season(2030)", ok=False)
