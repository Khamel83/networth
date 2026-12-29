# Net Worth Tennis Matching

This context defines the language and invariants for assigning monthly matches in a small, dynamic women's tennis league.

**November 2026 organizer report**: The December 2 schedule left no GitHub run and no production job or delivery record. The December league pause applies to December activity. Omar requested a read-only check on December 3 and asked that no email be sent. See [handoff](HANDOFF.md#november-organizer-report-missed-its-december-2-schedule--december-3-2026). The recovery change applies to future reports. It excludes the November report from automatic recovery.

## Pairing rules

**Eligible player**:
A member whose membership is active and who opted in to the month, checked when pairings run.
_Avoid_: roster member, user, account

**Hard exclusion**:
A condition that makes a pairing invalid, such as unavailable status or a player's explicit “would not play again” feedback about the other player.
_Avoid_: preference, penalty

**Fresh pairing**:
A pairing between two Players who have not previously played each other in a formal assignment or logged extra match.
_Avoid_: new match, unused pairing

**Repeat pairing**:
A pairing between two Players who have already played each other.
_Avoid_: duplicate match

**Performance similarity**:
How close two Players' observed recent match results are; it is a pairing preference, not a hard exclusion.
_Avoid_: exact skill, guaranteed competitiveness

**Rating**:
A derived estimate of a Player's competitive ability based on logged Net Worth match results, not a self-reported USTA/NTRP level.
_Avoid_: skill level, rank, certainty

**Rating uncertainty**:
The system's measure of how much confidence it has in a Player's Rating; it is highest for New players and decreases as valid results accumulate.
_Avoid_: error, inexperience

**Valid rating result**:
A completed Net Worth two-set match with a complete, valid score that is eligible to influence Ratings. The league's official ranking signal is total games won, not a separate match-win table.
_Avoid_: scheduled match, submitted form, reported attempt

**Two-set match**:
The current league match format: two recorded sets, with the score and total games won providing the result data. Optional `set3` storage fields are compatibility fields, not a required part of the current format.
_Avoid_: three-set requirement, winner-only result

**Canonical match record**:
The single authoritative record of a Player pair's completed result for a pairing period; corrections replace its score rather than create a second result.
_Avoid_: submission, attempt, duplicate result

**Rating rebuild**:
A deterministic recalculation of Ratings from the current set of Canonical match records.
_Avoid_: rating retry, rating patch

**New player**:
An Eligible player with no completed Net Worth match results available when a pairing cycle is calculated.
_Avoid_: unskilled player, unranked player

**Returning player**:
A Player with prior valid results who re-enters the eligible roster after an absence.
_Avoid_: new player, inactive player

**Admin flex**:
A league administrator who voluntarily sits out when the eligible roster is odd so the remaining Players can be paired. Natalie and Ashley take this turn back and forth, whichever months are odd.
_Avoid_: skipped player, exception player
<!-- janitor:begin:recent -->
## Recent source activity

- October 15, 2026: `/join` shows a note under the paid checkbox to return after Venmo and finish registration (PR #37, `02472f0`, deployed).

- **Independent daily watchdog** (`aab591fd`, `e9305e6f`, `94844a6b`, `e4862c38`) - A new daily watchdog was added (`aab591fd`) that emails the owner via Resend. It requires an accepted match email for every actual pairing (`e9305e6f`), catches late 27th jobs and counts each pairing once (`94844a6b`), and treats a failure as fixed only by a subsequent success (`e4862c38`). The independent watchdog notifies the owner when GitHub disables schedules after inactivity; public visibility alone does not prevent schedule shutoff (`ebf6d2ea`).
- **Atomic score corrections and dashboard self-healing** (`d90b2e30`, `539d49a7`, `03de7a81`) - Score corrections now require an atomic DB function (`539d49a7`), pausing the requirement to remove names from inline handlers. Pairings are closed atomically with match inserts, and the dashboard self-heals (`d90b2e30`). Closing pairings on older schemas no longer fails, and reminders are skipped for already-recorded scores (`03de7a81`).
- **Admin newsletter** (`ccd1f8c3`, `2f0548b8`) - The system now emails the monthly report to league administrators (`ccd1f8c3`) and notifies them when a new player signs up (`2f0548b8`).
- **Data hygiene and rejoin logic** (`44a8f093`, `0354f370`) - Player-reported months are limited and CSV formulas are neutralized to prevent injection (`44a8f093`). The "I-paid" box resets upon rejoin, with fallback only for confirmed missing columns (`0354f370`).
- **Documentation cleanup** (`4c465e14`) - No-op backup workflow was removed and documentation was brought current (`4c465e14`).

## Watch items

- **Pending verification**: Check that the Resend-based watchdog emails are arriving and correctly tracking pairings.
- **Pending verification**: Confirm admin emails (monthly report + sign-ups) are sent to both admins.
- **Pending verification**: Verify atomic score corrections work end-to-end via the DB function.
<!-- janitor:end:recent -->

## 2027 memberships — December 23, 2026

Decision: the owner asked to build Ashley's 2027 requirements in a worktree. This replaces the November 25 "No". Ashley may still change the document. Ashley's update made payment an honor system: the member's "I paid" activates the membership, and organizers check Venmo afterwards. Released December 25, 2026, after Ashley's approval. See [handoff](HANDOFF.md).

Decision, December 25, 2026 (owner, after Ashley's review): a renewal is complete when the member taps the dashboard's Venmo button. On a phone Venmo covers the site, so no step may depend on coming back. Organizers still check Venmo afterwards.

Decision, December 27, 2026 (Ashley, through the owner): the price is written "$50/year", not "$50 for 12 months". A membership runs to the last day of the month in which its year is up, so a January 9 member has until January 31 to renew. The next year starts when this one ends.

Decision, December 27, 2026 (owner): stay on Resend's free plan (100 emails per UTC day) and split the emails around its reset at 4 PM PST. When the league nears the limit (about 80 members, because an invitation is one email each), change to a provider with a higher daily limit.

Decision, December 28, 2026 (owner): standings and all member data are for signed-in members only. Nothing about members is public.

Decision, December 28, 2026 (owner): emails and pairings must survive a late or dropped GitHub job. GitHub Actions stays the first try; a Vercel evening backup sends the same approved emails if GitHub did not. See RUNBOOK, "When GitHub Is Late".

Decision, December 27, 2026 (owner): this repository goes private after the January 4, 2027 pairings are verified; not urgent. Steps: TODO M-10.

Decision, December 25, 2026 (owner): each January the public standings reset, and the skill rating used for matching does not. The rating is rebuilt from every match ever played (`api/ratings.py`), so a reset cannot change it. Checked against production data: ratings and pairs were identical before and after a reset.
