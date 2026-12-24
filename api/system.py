"""
Vercel Serverless Function: System Utilities
Consolidated endpoint for health check and issue reporting.
Uses Supabase REST API (no Python supabase client).

Routes:
  GET  /api/system              → Health check
  POST /api/system              → Report issue (action: report_issue)
"""
from http.server import BaseHTTPRequestHandler
import json
import os
from datetime import datetime, timedelta, timezone

# Initialize Sentry for error tracking
from api.sentry_init import init_sentry
from api.reliability import preflight, try_start_run, append_event, update_run
from api.email_policy import delivery_mode, require_cron_secret
init_sentry()

# A run counts as stale only after it has been 'running' this long. Serverless
# functions end well before this, so an older 'running' row is orphaned.
STALE_RUN_AFTER = timedelta(minutes=15)


def _is_stale_run(started_at, now):
    """True only when started_at parses and is older than STALE_RUN_AFTER.

    A missing or unreadable timestamp is never stale: leave that lock alone.
    """
    if not started_at:
        return False
    try:
        started = datetime.fromisoformat(str(started_at).replace('Z', '+00:00'))
    except ValueError:
        return False
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return now - started > STALE_RUN_AFTER


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def do_GET(self):
        """Health check endpoint (or the daily watchdog when ?action=watchdog)"""
        from urllib.parse import parse_qs, urlparse
        action = parse_qs(urlparse(getattr(self, 'path', '') or '').query).get('action', [''])[0]
        if action == 'watchdog':
            return self._run_watchdog()
        if action == 'membership_daily':
            return self._run_membership_daily()
        if action == 'draft_reviews':
            return self._list_draft_reviews()

        db_status = "not_configured"
        supabase_available = False

        try:
            from api.supabase_http import table

            if os.environ.get('SUPABASE_URL') and os.environ.get('SUPABASE_ANON_KEY'):
                supabase_available = True
                try:
                    table('players').select('id').limit(1).execute()
                    db_status = "connected"
                except Exception:
                    db_status = "error"
        except Exception:
            db_status = "init_error"

        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps({
            "status": "healthy",
            "service": "networth-tennis",
            "version": "2.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "database": {
                "supabase_configured": bool(os.environ.get('SUPABASE_URL')),
                "supabase_available": supabase_available,
                "status": db_status
            },
            "environment": os.environ.get('VERCEL_ENV', 'development')
        }).encode())

    def _submit_monthly_report(self, period):
        import httpx

        response = httpx.post(
            'https://www.networthtennis.com/api/email',
            headers={'Authorization': self.headers['Authorization']},
            json={'action': 'send_monthly_report', 'period_label': period},
            timeout=25,
        )
        print(f"Monthly report recovery for {period}: HTTP {response.status_code}")

    def _run_membership_daily(self):
        """Daily Vercel Cron: season change and renewal emails (vercel.json)."""
        if not require_cron_secret(self):
            return
        from api.membership_emails import run_daily
        from api.membership_rules import league_today
        from api.supabase_http import rpc, table
        result, error = run_daily(table, rpc, league_today())
        self.send_response(500 if error else 200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'success': not error, **(result or {'error': error})}).encode())

    def _run_watchdog(self):
        """Daily independent check, triggered by Vercel Cron (see vercel.json).

        Vercel sends `Authorization: Bearer $CRON_SECRET` automatically.
        Emails ADMIN_EMAIL through Resend when anything is wrong, plus an
        all-clear on the 3rd of each month. Owner-approved alert path.
        """
        from api.email_policy import require_cron_secret
        if not require_cron_secret(self):
            return
        try:
            from api.supabase_http import table
            from api.watchdog import recover_missing_monthly_report, run_watchdog, watchdog_email_html
            now = datetime.now(timezone.utc)
            try:
                recovery_period = recover_missing_monthly_report(table, now, self._submit_monthly_report)
            except Exception as exc:
                print(f"Monthly report recovery check failed: {type(exc).__name__}")
                recovery_period = None
            problems, summary = run_watchdog(table, now=now)
            if recovery_period:
                summary['monthly_report_recovery_period'] = recovery_period
        except Exception as e:
            print(f"Watchdog crashed: {e}")
            problems, summary, now = [f"The watchdog itself crashed: {e}"], {}, datetime.now(timezone.utc)
            from api.watchdog import watchdog_email_html

        should_email = bool(problems) or now.day == 3
        email_result = None
        if should_email:
            admin_email = os.environ.get('ADMIN_EMAIL', '').strip()
            if not admin_email:
                print("Watchdog: ADMIN_EMAIL not configured; cannot send alert")
                email_result = {'sent': False, 'error': 'ADMIN_EMAIL not configured'}
            else:
                from api.email import send_email
                subject = (f"Net Worth: {len(problems)} problem(s) need attention" if problems
                           else "Net Worth: monthly all-clear")
                email_result = send_email(admin_email, subject, watchdog_email_html(problems, summary))
                if not email_result.get('sent'):
                    print(f"Watchdog alert not sent: {email_result}")

        # If an alert was due but didn't go out, fail the request so Vercel's
        # cron log shows a failure instead of a quiet success
        alert_failed = should_email and not (email_result and email_result.get('sent'))
        self.send_response(500 if alert_failed else 200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({
            'success': not alert_failed,
            'problems': problems,
            'summary': summary,
            'emailed': bool(email_result and email_result.get('sent')),
        }).encode())

    def do_POST(self):
        """Handle POST requests - currently only report_issue"""
        self._run_id = None
        self._run_action = None
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length).decode('utf-8')
            data = json.loads(body) if body else {}

            action = data.get('action', 'report_issue')
            self._run_action = action

            if action == 'report_issue':
                self._handle_report_issue(data)
            elif action == 'submit_draft_review':
                self._handle_draft_review(data)
            elif action == 'reconcile_month':
                self._handle_reconcile_month(data)
            elif action == 'check_email_connectivity':
                self._handle_check_email_connectivity()
            elif action == 'unlock_stale_runs':
                self._handle_unlock_stale_runs(data)
            else:
                self._send_error(400, f"Unknown action: {action}")

        except Exception as e:
            print(f"System error: {e}")
            self._send_error(500, "An unexpected error occurred")

    def _handle_report_issue(self, data):
        """Handle issue report submission"""
        reporter_email = data.get('reporter_email', 'Anonymous')
        reporter_name = data.get('reporter_name', '')
        page_path = data.get('page_path', 'Unknown')
        message = data.get('message', '')

        if not message:
            self._send_error(400, "Missing 'message' field")
            return

        from api.supabase_http import table

        result = table('issue_reports').insert({
            'reporter_email': reporter_email,
            'reporter_name': reporter_name,
            'page_path': page_path,
            'message': message,
            'status': 'open',
        }).execute()
        if result.error:
            self._send_error(500, 'Failed to queue issue report')
            return

        self._send_success({
            'message': 'Issue report queued',
            'queued': True,
            'delivery_mode': delivery_mode(),
            'id': result.data[0].get('id') if result.data else None,
        })

    def _handle_draft_review(self, data):
        """An organizer's answer from /draft-2027. Saved only; nothing is emailed."""
        from api.draft_review import save_review
        from api.supabase_http import table

        status, error = save_review(table, data)
        if error:
            self._send_error(status, error)
        else:
            self._send_success({'message': 'Review saved'})

    def _list_draft_reviews(self):
        """Read by .github/workflows/draft-reviews.yml."""
        from api.draft_review import list_reviews
        from api.supabase_http import table

        if not require_cron_secret(self):
            return
        try:
            reviews, error = list_reviews(table)
        except Exception as exc:
            print(f'Draft review list failed: {exc}')
            reviews, error = None, 'unreadable row'
        if error:
            self._send_error(500, 'Could not read the draft reviews')
        else:
            self._send_success({'reviews': reviews})

    def _handle_reconcile_month(self, data):
        """Reconcile known data drift for a given month."""
        from api.supabase_http import table

        cron_secret = os.environ.get('CRON_SECRET', '')
        if not cron_secret:
            self._send_error(500, "CRON_SECRET not configured")
            return
        auth = self.headers.get('Authorization', '').replace('Bearer ', '')
        if auth != cron_secret:
            self._send_error(401, "Unauthorized")
            return

        period_label = data.get('period_label', datetime.now().strftime('%B %Y'))
        dry_run = bool(data.get('dry_run', False))

        run_id, lock_error = try_start_run('reconcile_month', period_label, {
            'source': 'api/system',
            'dry_run': dry_run,
        })
        self._run_id = run_id
        if lock_error:
            self._send_error(409, lock_error)
            return

        ok, details = preflight(
            required_env=['SUPABASE_URL', 'SUPABASE_ANON_KEY'],
            check_db=True
        )
        if not ok:
            append_event(run_id, 'preflight', 'error', 'Preflight failed', details)
            self._send_error(500, f"Preflight failed: {details}")
            return

        append_event(run_id, 'preflight', 'info', 'Preflight passed', details)

        repairs = []
        issues = []

        matches_result = table('matches').select('id, assignment_id, player1_id, player2_id, period_label').eq('period_label', period_label).execute()
        if matches_result.error:
            self._send_error(500, f"Failed to load matches: {matches_result.error}")
            return

        assignments_result = table('match_assignments').select('id, player1_id, player2_id, period_label, status, match_id').eq('period_label', period_label).execute()
        if assignments_result.error:
            self._send_error(500, f"Failed to load assignments: {assignments_result.error}")
            return

        assignments = assignments_result.data or []
        assignment_by_id = {a.get('id'): a for a in assignments}
        assignment_by_pair = {}
        for a in assignments:
            key = frozenset([a.get('player1_id'), a.get('player2_id')])
            assignment_by_pair[key] = a

        for m in matches_result.data or []:
            assignment = None
            assignment_id = m.get('assignment_id')
            if assignment_id:
                assignment = assignment_by_id.get(assignment_id)
            if not assignment:
                key = frozenset([m.get('player1_id'), m.get('player2_id')])
                assignment = assignment_by_pair.get(key)

            if not assignment:
                issues.append({
                    'match_id': m.get('id'),
                    'issue': 'no_matching_assignment',
                })
                continue

            needs_status = assignment.get('status') != 'completed'
            needs_match = assignment.get('match_id') != m.get('id')
            if not needs_status and not needs_match:
                continue

            update_payload = {}
            if needs_status:
                update_payload['status'] = 'completed'
            if needs_match:
                update_payload['match_id'] = m.get('id')

            if not dry_run:
                update_result = table('match_assignments').update(update_payload).eq('id', assignment.get('id')).execute()
                if update_result.error:
                    issues.append({
                        'assignment_id': assignment.get('id'),
                        'issue': f"update_failed: {update_result.error}",
                    })
                    continue

            repairs.append({
                'assignment_id': assignment.get('id'),
                'match_id': m.get('id'),
                'changes': update_payload,
            })

        status = 'succeeded' if not issues else 'failed_terminal'
        summary = {
            'period_label': period_label,
            'dry_run': dry_run,
            'repairs_applied': len(repairs),
            'remaining_issues': len(issues),
        }
        if issues:
            append_event(run_id, 'reconcile', 'warning', 'Reconcile completed with issues', {
                'issues': issues[:20],
                'repairs_preview': repairs[:20],
            })
        else:
            append_event(run_id, 'reconcile', 'info', 'Reconcile completed cleanly', summary)

        update_run(run_id, status, summary=summary, error={'issues': issues} if issues else None)
        if issues:
            self._send_error(500, f"Reconcile completed with {len(issues)} unresolved issue(s)")
            return
        self._send_success({
            'period_label': period_label,
            'dry_run': dry_run,
            'repairs_applied': repairs,
            'remaining_issues': issues,
            'status': status,
        })

    def _handle_check_email_connectivity(self):
        """Validate Resend API key by making a read-only API call"""
        if not require_cron_secret(self):
            return

        if delivery_mode() != 'live':
            self._send_success({
                'email_service': 'not_checked',
                'provider': 'resend',
                'delivery_mode': delivery_mode(),
                'outcome': 'delivery_disabled',
            })
            return

        import resend

        api_key = os.environ.get('RESEND_API_KEY')
        if not api_key:
            self._send_error(500, "RESEND_API_KEY not configured")
            return

        resend.api_key = api_key
        try:
            resend.ApiKeys.list()
            self._send_success({"email_service": "connected", "provider": "resend"})
        except resend.exceptions.AuthenticationError as e:
            self._send_error(500, f"Resend authentication failed: {str(e)}")
        except Exception as e:
            self._send_error(500, f"Resend connectivity check failed: {str(e)}")

    def _handle_unlock_stale_runs(self, data):
        """Mark stale 'running' automation_runs as failed so locks can be retried.

        Only rows running longer than STALE_RUN_AFTER are touched."""
        from api.supabase_http import table

        cron_secret = os.environ.get('CRON_SECRET', '')
        if not cron_secret:
            self._send_error(500, "CRON_SECRET not configured")
            return
        auth = self.headers.get('Authorization', '').replace('Bearer ', '')
        if auth != cron_secret:
            self._send_error(401, "Unauthorized")
            return

        # optional: only unlock a specific automation action. Not 'action': that key
        # is the request's own action ('unlock_stale_runs') and matched no run.
        action_filter = data.get('run_action')
        period_filter = data.get('period_label')  # optional: only a specific period

        q = table('automation_runs').select('id, action, period_label, started_at').in_('status', ['running'])
        if action_filter:
            q = q.eq('action', action_filter)
        if period_filter:
            q = q.eq('period_label', period_filter)

        result = q.execute()
        if result.error:
            self._send_error(500, f"Failed to query stale runs: {result.error}")
            return

        unlocked = []
        now = datetime.now(timezone.utc)
        for row in (result.data or []):
            if not _is_stale_run(row.get('started_at'), now):
                continue
            upd = table('automation_runs').update({
                'status': 'failed_terminal',
                'ended_at': datetime.now(timezone.utc).isoformat(),
                'error_json': {'reason': 'manually unlocked via admin action'},
            }).eq('id', row['id']).execute()
            if not upd.error:
                unlocked.append({'id': row['id'], 'action': row['action'], 'period_label': row['period_label']})

        self._send_success({'unlocked': unlocked, 'count': len(unlocked)})

    def _send_success(self, data):
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        payload = {"success": True, **data}
        run_id = getattr(self, '_run_id', None)
        if run_id:
            payload['run_id'] = run_id
        self.wfile.write(json.dumps(payload).encode())

    def _send_error(self, status, message):
        run_id = getattr(self, '_run_id', None)
        if run_id:
            append_event(run_id, 'error', 'error', message, {'status': status, 'action': getattr(self, '_run_action', None)})
            update_run(run_id, 'failed_terminal', error={'status': status, 'message': message})
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        payload = {"success": False, "error": message}
        if run_id:
            payload['run_id'] = run_id
        self.wfile.write(json.dumps(payload).encode())
