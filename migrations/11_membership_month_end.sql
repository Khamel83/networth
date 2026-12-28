-- $50/year, and every membership runs to the last day of its month (Ashley,
-- December 27, 2026). A member whose year is up January 9 has until January 31.
-- Apply AFTER deploying the code that opens renewal 45 days ahead. Safe to re-run,
-- but do not re-run migration 10 afterwards: it holds the older payment function.

CREATE OR REPLACE FUNCTION public.month_end(p_day DATE) RETURNS DATE
LANGUAGE sql IMMUTABLE SET search_path = public AS $$
    SELECT (date_trunc('month', p_day::TIMESTAMP) + INTERVAL '1 month - 1 day')::DATE
$$;

-- Same as migration 10, except that a term ends on the last day of its month:
--   active on the payment date -> one more year from the current end
--   lapsed, or never a member   -> a year from the payment date
CREATE OR REPLACE FUNCTION public.record_membership_payment(
    p_player_id UUID, p_paid_on DATE, p_amount INTEGER, p_window_days INTEGER, p_recorded_by TEXT
) RETURNS membership_payments LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
    m memberships;
    v_payment membership_payments;
    v_start DATE := p_paid_on;
    v_end DATE;
    v_first BOOLEAN;
BEGIN
    INSERT INTO memberships (player_id) VALUES (p_player_id) ON CONFLICT DO NOTHING;
    SELECT * INTO m FROM memberships WHERE player_id = p_player_id FOR UPDATE;

    IF m.expires_on > p_paid_on + p_window_days THEN
        RAISE EXCEPTION 'renewal not due' USING ERRCODE = 'P0003';
    END IF;
    IF m.expires_on >= p_paid_on THEN
        v_start := m.expires_on;
    END IF;
    v_end := month_end((v_start + INTERVAL '1 year')::DATE);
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

REVOKE ALL ON FUNCTION public.month_end(DATE) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.record_membership_payment(UUID, DATE, INTEGER, INTEGER, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.month_end(DATE) TO service_role;
GRANT EXECUTE ON FUNCTION public.record_membership_payment(UUID, DATE, INTEGER, INTEGER, TEXT) TO service_role;

-- Everyone's current end date, and the payment that set it, move together so
-- "Not received" can still undo that payment. Start dates do not change.
UPDATE public.memberships SET expires_on = public.month_end(expires_on), updated_at = NOW()
WHERE expires_on <> public.month_end(expires_on);
UPDATE public.membership_payments SET term_end = public.month_end(term_end), previous_end = public.month_end(previous_end)
WHERE term_end <> public.month_end(term_end) OR previous_end <> public.month_end(previous_end);
