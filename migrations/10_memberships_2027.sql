-- 2027 model: rolling 12-month memberships, monthly opt-in, annual standings.
--
-- Additive: the code that was live before this migration keeps working after it.
-- Apply BEFORE deploying the 2027 code. Safe to re-run.
-- Tables are server-side only (RLS on, no policies: only the service role reads them).

-- ---------------------------------------------------------------- memberships
-- One row per member. No row, or no dates, means the member has never had a
-- confirmed term. A lapsed membership keeps its row, and nothing else about
-- the member changes.
CREATE TABLE IF NOT EXISTS public.memberships (
    player_id UUID PRIMARY KEY REFERENCES public.players(id) ON DELETE CASCADE,
    start_date DATE,
    expires_on DATE,               -- last day the membership is active
    needs_review BOOLEAN NOT NULL DEFAULT FALSE,
    review_reason TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT membership_dates_paired CHECK ((start_date IS NULL) = (expires_on IS NULL)),
    CONSTRAINT membership_dates_ordered CHECK (expires_on > start_date)
);

-- ---------------------------------------------------------- membership_payments
-- Every payment, each tied to the term it paid for. Honor system: a member's own
-- "I paid" ('confirmed') activates the term. An organizer may later mark it
-- 'verified' against Venmo, or 'rejected' if the money never came.
CREATE TABLE IF NOT EXISTS public.membership_payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    player_id UUID NOT NULL REFERENCES public.players(id) ON DELETE CASCADE,
    amount INTEGER NOT NULL,       -- whole dollars
    confirmed_on DATE,             -- day the member checked "I paid"; NULL if only an organizer recorded it
    status TEXT NOT NULL CHECK (status IN ('confirmed', 'verified', 'rejected')),
    kind TEXT NOT NULL CHECK (kind IN ('new', 'renewed', 'migrated')),
    term_start DATE,
    term_end DATE,
    previous_start DATE,           -- membership dates before this payment, to undo it
    previous_end DATE,
    verified_by TEXT,
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_payments_player ON public.membership_payments (player_id, created_at DESC);

-- --------------------------------------------------------- match_participation
-- Opt-in for one month. No row means "not playing", so every month starts at no.
CREATE TABLE IF NOT EXISTS public.match_participation (
    player_id UUID NOT NULL REFERENCES public.players(id) ON DELETE CASCADE,
    period_label VARCHAR(50) NOT NULL,
    opted_in BOOLEAN NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('email', 'dashboard', 'admin')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (player_id, period_label)
);

-- ------------------------------------------------------------ annual standings
-- players.total_games / matches_played stay the CURRENT season's numbers, so
-- every page that reads them keeps working. Other seasons live here. Match
-- rows are never touched: ratings and repeat checks keep the full history.
CREATE TABLE IF NOT EXISTS public.season_state (
    only_row BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (only_row),
    current_season INTEGER NOT NULL
);
INSERT INTO public.season_state (current_season) VALUES (2026) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS public.season_standings (
    season INTEGER NOT NULL,
    player_id UUID NOT NULL REFERENCES public.players(id) ON DELETE CASCADE,
    total_games INTEGER NOT NULL DEFAULT 0,
    matches_played INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (season, player_id)
);

ALTER TABLE public.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.membership_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.match_participation ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.season_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.season_standings ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.memberships, public.membership_payments, public.match_participation,
    public.season_state, public.season_standings FROM anon, authenticated;
GRANT ALL ON public.memberships, public.membership_payments, public.match_participation,
    public.season_state, public.season_standings TO service_role;

-- "January 2027" -> 2027. Labels without a year count toward the current season.
CREATE OR REPLACE FUNCTION public.season_of(p_period TEXT) RETURNS INTEGER
LANGUAGE sql STABLE SET search_path = public AS $$
    SELECT COALESCE(substring(p_period FROM '(\d{4})\s*$')::INTEGER,
                    (SELECT current_season FROM season_state));
$$;

-- The single place that adds or removes games for one player in one season.
CREATE OR REPLACE FUNCTION public.credit_season(
    p_player UUID, p_season INTEGER, p_games INTEGER, p_matches INTEGER
) RETURNS VOID LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    v_current INTEGER;
BEGIN
    -- FOR SHARE: a credit cannot straddle a season change
    SELECT current_season INTO v_current FROM season_state FOR SHARE;
    IF p_season = v_current THEN
        UPDATE players SET
            total_games = GREATEST(COALESCE(total_games, 0) + p_games, 0),
            matches_played = GREATEST(COALESCE(matches_played, 0) + p_matches, 0),
            updated_at = NOW()
        WHERE id = p_player;
    ELSE
        INSERT INTO season_standings AS s (season, player_id, total_games, matches_played)
        VALUES (p_season, p_player, GREATEST(p_games, 0), GREATEST(p_matches, 0))
        ON CONFLICT (season, player_id) DO UPDATE SET
            total_games = GREATEST(s.total_games + p_games, 0),
            matches_played = GREATEST(s.matches_played + p_matches, 0);
    END IF;
END;
$$;

-- Move to a new season: archive the current totals, then load the new season's
-- (normally zero). Returns false when that season already started. Never goes back.
CREATE OR REPLACE FUNCTION public.start_season(p_season INTEGER) RETURNS BOOLEAN
LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    v_current INTEGER;
BEGIN
    SELECT current_season INTO v_current FROM season_state FOR UPDATE;
    IF p_season <= v_current THEN
        RETURN FALSE;
    END IF;
    INSERT INTO season_standings (season, player_id, total_games, matches_played)
    SELECT v_current, id, COALESCE(total_games, 0), COALESCE(matches_played, 0) FROM players
    ON CONFLICT (season, player_id) DO UPDATE SET
        total_games = EXCLUDED.total_games, matches_played = EXCLUDED.matches_played;
    UPDATE players p SET
        total_games = COALESCE((SELECT s.total_games FROM season_standings s
                                WHERE s.season = p_season AND s.player_id = p.id), 0),
        matches_played = COALESCE((SELECT s.matches_played FROM season_standings s
                                   WHERE s.season = p_season AND s.player_id = p.id), 0);
    DELETE FROM season_standings WHERE season = p_season;
    UPDATE season_state SET current_season = p_season;
    PERFORM recalculate_rankings();
    RETURN TRUE;
END;
$$;

-- Same behavior as before for the current season; other seasons no longer leak
-- into it (a November 2026 score entered in January 2027 counts for 2026).
CREATE OR REPLACE FUNCTION public.update_player_games() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path = public AS $$
BEGIN
    PERFORM credit_season(NEW.player1_id, season_of(NEW.period_label), NEW.player1_games, 1);
    PERFORM credit_season(NEW.player2_id, season_of(NEW.period_label), NEW.player2_games, 1);
    PERFORM recalculate_rankings();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.admin_update_match_score(
    p_match_id UUID, p_set1_p1 INT, p_set1_p2 INT, p_set2_p1 INT, p_set2_p2 INT
) RETURNS matches LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    old_row matches;
    new_row matches;
    old_p1 INT;
    old_p2 INT;
    new_p1 INT := p_set1_p1 + p_set2_p1;
    new_p2 INT := p_set1_p2 + p_set2_p2;
BEGIN
    IF LEAST(p_set1_p1, p_set1_p2, p_set2_p1, p_set2_p2) < 0
       OR GREATEST(p_set1_p1, p_set1_p2, p_set2_p1, p_set2_p2) > 7
       OR (p_set1_p1 + p_set1_p2 + p_set2_p1 + p_set2_p2) = 0 THEN
        RAISE EXCEPTION 'invalid set scores' USING ERRCODE = '22023';
    END IF;

    SELECT * INTO old_row FROM matches WHERE id = p_match_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'match not found' USING ERRCODE = 'P0002';
    END IF;

    IF old_row.is_forfeit THEN
        old_p1 := 6; old_p2 := 0;
    ELSE
        old_p1 := COALESCE(old_row.player1_games, 0);
        old_p2 := COALESCE(old_row.player2_games, 0);
    END IF;

    UPDATE matches SET
        set1_p1 = p_set1_p1, set1_p2 = p_set1_p2,
        set2_p1 = p_set2_p1, set2_p2 = p_set2_p2,
        player1_games = new_p1, player2_games = new_p2,
        is_forfeit = FALSE
    WHERE id = p_match_id
    RETURNING * INTO new_row;

    PERFORM credit_season(old_row.player1_id, season_of(old_row.period_label), new_p1 - old_p1, 0);
    PERFORM credit_season(old_row.player2_id, season_of(old_row.period_label), new_p2 - old_p2, 0);
    PERFORM recalculate_rankings();
    RETURN new_row;
END;
$$;

CREATE OR REPLACE FUNCTION public.admin_delete_match_score(p_match_id UUID) RETURNS matches
LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    old_row matches;
    old_p1 INT;
    old_p2 INT;
BEGIN
    SELECT * INTO old_row FROM matches WHERE id = p_match_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'match not found' USING ERRCODE = 'P0002';
    END IF;

    IF old_row.is_forfeit THEN
        old_p1 := 6; old_p2 := 0;
    ELSE
        old_p1 := COALESCE(old_row.player1_games, 0);
        old_p2 := COALESCE(old_row.player2_games, 0);
    END IF;

    PERFORM credit_season(old_row.player1_id, season_of(old_row.period_label), -old_p1, -1);
    PERFORM credit_season(old_row.player2_id, season_of(old_row.period_label), -old_p2, -1);

    -- Reopen the pairing that this match closed
    UPDATE match_assignments
    SET status = 'pending', match_id = NULL
    WHERE match_id = old_row.id
       OR (period_label = old_row.period_label
           AND status = 'completed'
           AND LEAST(player1_id, player2_id) = LEAST(old_row.player1_id, old_row.player2_id)
           AND GREATEST(player1_id, player2_id) = GREATEST(old_row.player1_id, old_row.player2_id));

    DELETE FROM matches WHERE id = p_match_id;

    PERFORM recalculate_rankings();
    RETURN old_row;
END;
$$;

-- Record a payment and start or extend the membership, in one locked transaction:
--   active on the payment date -> 12 months added to the expiration date
--   lapsed, or never a member   -> a new 12-month term from the payment date
-- p_recorded_by is NULL when the member checks "I paid", or the organizer's email.
-- A member who is not within p_window_days of expiring gets 'renewal not due', so
-- a double click or a retry cannot buy a second year.
CREATE OR REPLACE FUNCTION public.record_membership_payment(
    p_player_id UUID, p_paid_on DATE, p_amount INTEGER, p_window_days INTEGER, p_recorded_by TEXT
) RETURNS membership_payments LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    m memberships;
    v_payment membership_payments;
    v_start DATE := p_paid_on;
    v_end DATE := (p_paid_on + INTERVAL '12 months')::DATE;
    v_first BOOLEAN;
BEGIN
    INSERT INTO memberships (player_id) VALUES (p_player_id) ON CONFLICT DO NOTHING;
    SELECT * INTO m FROM memberships WHERE player_id = p_player_id FOR UPDATE;

    IF m.expires_on > p_paid_on + p_window_days THEN
        RAISE EXCEPTION 'renewal not due' USING ERRCODE = 'P0003';
    END IF;
    IF m.expires_on >= p_paid_on THEN
        v_start := m.expires_on;
        v_end := (m.expires_on + INTERVAL '12 months')::DATE;
    END IF;
    -- A member with unknown dates paid before, so this is a renewal
    v_first := m.expires_on IS NULL AND NOT m.needs_review;

    INSERT INTO membership_payments (player_id, amount, confirmed_on, status, kind,
        term_start, term_end, previous_start, previous_end, verified_by, verified_at)
    VALUES (p_player_id, p_amount, CASE WHEN p_recorded_by IS NULL THEN p_paid_on END,
        CASE WHEN p_recorded_by IS NULL THEN 'confirmed' ELSE 'verified' END,
        CASE WHEN v_first THEN 'new' ELSE 'renewed' END,
        v_start, v_end, m.start_date, m.expires_on,
        p_recorded_by, CASE WHEN p_recorded_by IS NOT NULL THEN NOW() END)
    RETURNING * INTO v_payment;

    -- An early renewal keeps the running term's start until that term ends
    UPDATE memberships SET
        start_date = CASE WHEN m.expires_on >= p_paid_on THEN m.start_date ELSE v_start END,
        expires_on = v_end, needs_review = FALSE, review_reason = NULL, updated_at = NOW()
    WHERE player_id = p_player_id;

    -- Paying the single 2027 fee is what makes a former social member a player
    UPDATE players SET membership_tier = 'player'
    WHERE id = p_player_id AND membership_tier = 'social_butterfly';

    RETURN v_payment;
END;
$$;

-- The money never came: keep the record as 'rejected' and put the dates back.
-- Only while the membership still ends where this payment put it; after a later
-- payment or a manual date change, an organizer sets the dates by hand.
CREATE OR REPLACE FUNCTION public.reject_membership_payment(p_payment_id UUID, p_recorded_by TEXT)
RETURNS membership_payments LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    v_payment membership_payments;
    v_player UUID;
BEGIN
    SELECT player_id INTO v_player FROM membership_payments WHERE id = p_payment_id;
    PERFORM 1 FROM memberships WHERE player_id = v_player FOR UPDATE;
    SELECT * INTO v_payment FROM membership_payments WHERE id = p_payment_id AND status <> 'rejected' FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'payment not found' USING ERRCODE = 'P0002';
    END IF;
    UPDATE memberships SET start_date = v_payment.previous_start, expires_on = v_payment.previous_end, updated_at = NOW()
    WHERE player_id = v_player AND expires_on = v_payment.term_end;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'membership dates changed since' USING ERRCODE = 'P0004';
    END IF;
    UPDATE membership_payments SET status = 'rejected', verified_by = p_recorded_by, verified_at = NOW()
    WHERE id = p_payment_id RETURNING * INTO v_payment;
    RETURN v_payment;
END;
$$;

-- Save one member's answer for one month. Returns false, and changes nothing,
-- once that month's pairings exist.
CREATE OR REPLACE FUNCTION public.set_participation(
    p_player_id UUID, p_period TEXT, p_opted_in BOOLEAN, p_source TEXT
) RETURNS BOOLEAN LANGUAGE plpgsql SET search_path = public AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM match_assignments WHERE period_label = p_period) THEN
        RETURN FALSE;
    END IF;
    INSERT INTO match_participation (player_id, period_label, opted_in, source)
    VALUES (p_player_id, p_period, p_opted_in, p_source)
    ON CONFLICT (player_id, period_label) DO UPDATE SET
        opted_in = EXCLUDED.opted_in, source = EXCLUDED.source, updated_at = NOW();
    RETURN TRUE;
END;
$$;

REVOKE ALL ON FUNCTION public.set_participation(UUID, TEXT, BOOLEAN, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.set_participation(UUID, TEXT, BOOLEAN, TEXT) TO service_role;
REVOKE ALL ON FUNCTION public.season_of(TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.credit_season(UUID, INTEGER, INTEGER, INTEGER) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.start_season(INTEGER) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.admin_update_match_score(UUID, INT, INT, INT, INT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.admin_delete_match_score(UUID) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.record_membership_payment(UUID, DATE, INTEGER, INTEGER, TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.reject_membership_payment(UUID, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.season_of(TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.credit_season(UUID, INTEGER, INTEGER, INTEGER) TO service_role;
GRANT EXECUTE ON FUNCTION public.start_season(INTEGER) TO service_role;
GRANT EXECUTE ON FUNCTION public.admin_update_match_score(UUID, INT, INT, INT, INT) TO service_role;
GRANT EXECUTE ON FUNCTION public.admin_delete_match_score(UUID) TO service_role;
GRANT EXECUTE ON FUNCTION public.record_membership_payment(UUID, DATE, INTEGER, INTEGER, TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.reject_membership_payment(UUID, TEXT) TO service_role;

-- ------------------------------------------------------------- existing members
-- Paid members (marked paid by an organizer, or their own "I paid") get 12 full
-- months from the day they joined. Exceptions (organizer decisions, Dec 23, 2026):
--   * the accounts bulk-loaded on December 6, 2025 started on January 9, 2026,
--     the day public signup opened. Any other bulk load (identical created_at)
--     is flagged for review with no dates;
--   * social-tier members are not converted. They get no dates and start a
--     membership when they pay the 2027 price.
-- Unpaid members get a row without dates. Admin-tier accounts do not play.
-- ON CONFLICT DO NOTHING: a re-run never overwrites an organizer's correction.
WITH roster AS (
    SELECT id, membership_tier, COALESCE(has_paid, FALSE) OR COALESCE(reported_paid, FALSE) AS paid,
           (created_at AT TIME ZONE 'America/Los_Angeles')::DATE AS created_on,
           COUNT(*) OVER (PARTITION BY created_at) > 1 AS bulk_loaded
    FROM public.players
    WHERE membership_tier IS DISTINCT FROM 'admin'
), decided AS (
    SELECT id, joined, dated, CASE
        WHEN dated AND joined IS NULL THEN 'Real start date unknown'
    END AS reason
    FROM (SELECT id, paid AND membership_tier IS DISTINCT FROM 'social_butterfly' AS dated,
                 CASE WHEN NOT bulk_loaded THEN created_on
                      WHEN created_on = DATE '2025-12-06' THEN DATE '2026-01-09' END AS joined
          FROM roster) r
)
INSERT INTO public.memberships (player_id, start_date, expires_on, needs_review, review_reason)
SELECT id,
       CASE WHEN dated THEN joined END,
       CASE WHEN dated THEN (joined + INTERVAL '12 months')::DATE END,
       reason IS NOT NULL, reason
FROM decided
ON CONFLICT (player_id) DO NOTHING;

-- Keep the pre-2027 payment on record, tied to that first term
INSERT INTO public.membership_payments
    (player_id, amount, confirmed_on, status, kind, term_start, term_end, verified_by)
SELECT p.id, CASE WHEN p.membership_tier = 'social_butterfly' THEN 45 ELSE 35 END,
       CASE WHEN p.reported_paid THEN (p.reported_paid_at AT TIME ZONE 'America/Los_Angeles')::DATE END,
       CASE WHEN p.has_paid THEN 'verified' ELSE 'confirmed' END, 'migrated', m.start_date, m.expires_on,
       CASE WHEN p.has_paid THEN 'before 2027' END
FROM public.players p JOIN public.memberships m ON m.player_id = p.id
WHERE (COALESCE(p.has_paid, FALSE) OR COALESCE(p.reported_paid, FALSE))
  AND NOT EXISTS (SELECT 1 FROM public.membership_payments mp WHERE mp.player_id = p.id);
