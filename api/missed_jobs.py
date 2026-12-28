"""
Backup for the scheduled league jobs. Runs on Vercel Cron, not GitHub Actions.

GitHub can start a scheduled job many hours late or drop it. Each evening, and
again before the morning watchdog, this looks for the evidence of every league
job that is due. If a job left none, it calls the same endpoint GitHub calls;
if emails were left unfinished, it finishes them under their original keys. The
database lock and the delivery ledger stop a second copy.

Requests: none on a normal day, at most two to this site for each missed job.
Utility module: no Vercel handler, called from api/system.py.
"""
from datetime import timedelta

from api.league_calendar import cycle_dates, is_paused_period, next_period, period_label
from api.reliability import is_stale_run

_PAIRINGS_DAYS = 6
_MIDMONTH_DAYS = 3
# Resend forgets an idempotency key after 24 hours. Later than this, a retry
# could send a second copy, so it is left for the watchdog to report.
_RETRY_WITHIN = timedelta(hours=23)


def due_jobs(today):
    """[(action, period, due date)] that are due and still useful on `today`."""
    this_month = period_label(today)
    jobs = []
    for period in (this_month, next_period(this_month)):
        if is_paused_period(period):
            continue
        dates = cycle_dates(period)
        if dates['invite'] <= today < dates['final']:
            jobs.append(('send_opt_in_invitation', period, dates['invite']))
        if today == dates['final']:
            jobs.append(('send_opt_in_reminder', period, dates['final']))
        if dates['pairings'] <= today <= dates['pairings'] + timedelta(days=_PAIRINGS_DAYS):
            jobs.append(('generate_pairings', period, dates['pairings']))
    fifteenth = today.replace(day=15)
    if not is_paused_period(this_month) and fifteenth <= today <= fifteenth + timedelta(days=_MIDMONTH_DAYS):
        jobs.append(('send_midmonth_reminders', this_month, fifteenth))
    return jobs


def _read(query):
    result = query.execute()
    if result.error:
        raise RuntimeError(f'Database read failed: {result.error}')
    return result.data or []


def _next_step(table, action, period, now):
    """'run' (no trace of the job), 'finish' (it started but did not end), or None."""
    runs = _read(table('automation_runs').select('status,started_at')
                 .eq('action', action).eq('period_label', period))
    if any(r['status'] == 'running' and not is_stale_run(r.get('started_at'), now) for r in runs):
        return None   # working right now
    recorded = any(r['status'] in ('succeeded', 'repaired') for r in runs)

    emails = _read(table('email_delivery_log').select('message_key,delivery_status,created_at')
                   .eq('action', action).eq('period_label', period))
    unfinished = [e for e in emails if e['delivery_status'] != 'accepted']
    cutoff = (now - _RETRY_WITHIN).isoformat()
    if any((e.get('created_at') or '') < cutoff for e in unfinished):
        return None   # too old to retry safely; the watchdog reports it
    started = bool(emails)

    if action == 'generate_pairings':
        pairs = _read(table('match_assignments').select('id,status').eq('period_label', period))
        keys = {e['message_key'] for e in emails}
        unfinished += [p for p in pairs if p['status'] == 'pending' and f"{action}:{period}:{p['id']}" not in keys]
        started = started or bool(pairs)

    if unfinished or (started and not recorded):
        return 'finish'
    return None if recorded else 'run'


def run_missed_jobs(table, now, today, submit, overdue_only=False):
    """Start or finish each due job that has no evidence. Returns what it did.

    `submit(path, body)` posts to this site and returns the HTTP status.
    `overdue_only` leaves today's jobs to GitHub (the morning check).
    """
    done = []
    for action, period, due in due_jobs(today):
        if overdue_only and due == today:
            continue
        step = 'check'
        try:
            step = _next_step(table, action, period, now)
            if step == 'run':
                path = '/api/pairings' if action == 'generate_pairings' else '/api/email'
                body = {'period_label': period}
                if action != 'generate_pairings':
                    body['action'] = action
                done.append({'job': action, 'period': period, 'step': 'run', 'http': submit(path, body)})
                step = _next_step(table, action, period, now)
            if step == 'finish':
                done.append({'job': action, 'period': period, 'step': 'finish', 'http': submit('/api/email', {
                    'action': 'reconcile_email_delivery', 'email_action': action, 'period_label': period,
                })})
        except Exception as exc:
            print(f"Backup for {action} {period} failed at {step}: {type(exc).__name__}: {exc}")
            done.append({'job': action, 'period': period, 'step': 'error', 'http': None})
    return done
