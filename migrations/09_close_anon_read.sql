-- Close public read access to member data (applied to production December 23, 2026).
--
-- Migration 03 added deny_anon_* policies, but they are PERMISSIVE, and Postgres
-- ORs permissive policies together. These older USING (true) policies therefore
-- still let the public anon key read every row, including contact details and
-- password hashes. The API uses the service role key, which bypasses RLS, so
-- nothing on the site needs them.
-- Safe to re-run.
-- To undo one: CREATE POLICY "Matches viewable" ON public.matches FOR SELECT USING (true);

DROP POLICY IF EXISTS "Players viewable" ON public.players;
DROP POLICY IF EXISTS "Matches viewable" ON public.matches;
DROP POLICY IF EXISTS "Assignments viewable" ON public.match_assignments;
DROP POLICY IF EXISTS "Feedback viewable" ON public.match_feedback;
