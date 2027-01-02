"""
Vercel Serverless Function: a member's own membership and monthly opt-in.

GET  /api/membership                    my membership + opt-in (session)
POST /api/membership
  action: opt_in | opt_out              session, or a signed email link
  action: confirm_payment               session; "I paid" on /join, or the tap on the
                                        dashboard's Venmo button, starts or extends the term

A signed link (member, month, token) can only read and change that member's
answer for that one month. It never signs anyone in.
"""
from http.server import BaseHTTPRequestHandler
import json

from api.sentry_init import init_sentry
from api.league_calendar import cycle_dates, is_paused_period, open_cycle
from api.membership_rules import is_active_on, is_league_player, league_today, valid_opt_in_token
from api.membership_store import cycle_view, load_member, record_payment, set_participation
init_sentry()


def _first(result):
    return result.data[0] if result.data else None


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def _session_player(self, table):
        """The signed-in player, or None after an error reply."""
        from api.auth import verify_session
        email = verify_session(self.headers.get('Authorization', '').replace('Bearer ', '').strip())
        if not email:
            self._send_error(401, 'Invalid or expired session')
            return None
        found = table('players').select('id,name,email,phone,is_active,membership_tier').eq('email', email.lower()).execute()
        if found.error:
            print(f'Membership player lookup failed: {found.error}')
            self._send_error(500, 'Could not load your membership. Please try again.')
            return None
        player = _first(found)
        if not player or not player.get('is_active'):
            self._send_error(404, 'Player profile not found')
            return None
        return player

    def _send_state(self, table, player, message=None, **extra):
        state, error = load_member(table, player['id'])
        if error:
            print(error)
            self._send_error(500, 'Could not load your membership. Please try again.')
            return
        self._send_success({**state, **({'message': message} if message else {}), **extra})

    def do_GET(self):
        try:
            from api.supabase_http import table
            player = self._session_player(table)
            if player:
                self._send_state(table, player)
        except Exception as e:
            print(f'Membership GET error: {e}')
            self._send_error(500, 'An unexpected error occurred')

    def do_POST(self):
        try:
            from api.supabase_http import rpc, table
            length = int(self.headers.get('Content-Length', 0))
            data = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
            action = data.get('action')
            if action in ('opt_in', 'opt_out'):
                self._answer(table, rpc, data, action == 'opt_in')
            elif action == 'confirm_payment':
                self._confirm_payment(table, rpc)
            else:
                self._send_error(400, f'Unknown action: {action}')
        except Exception as e:
            print(f'Membership POST error: {e}')
            self._send_error(500, 'An unexpected error occurred')

    def _answer(self, table, rpc, data, opted_in):
        by_link = 'token' in data
        today = league_today()
        if by_link:
            player_id, period = str(data.get('member') or ''), str(data.get('period') or '')
            if not valid_opt_in_token(player_id, period, data.get('token')):
                self._send_error(403, "This link isn't valid. Sign in to your dashboard to choose instead.")
                return
            found = table('players').select('id,name,is_active,membership_tier').eq('id', player_id).execute()
            if found.error:
                print(f'Opt-in lookup failed: {found.error}')
                self._send_error(500, 'Could not save your answer. Please try again.')
                return
            player = _first(found)
            if not player or not player.get('is_active'):
                self._send_error(404, 'We could not find your membership. Please contact the organizers.')
                return
        else:
            player, period = self._session_player(table), open_cycle(today)
            if not player:
                return

        if is_paused_period(period) or cycle_dates(period)['pairings'] <= today:
            self._send_error(409, f'Opt-in for {period} has closed.')
            return
        if opted_in:
            membership = table('memberships').select('start_date,expires_on,needs_review').eq('player_id', player['id']).execute()
            if membership.error:
                print(f'Opt-in membership check failed: {membership.error}')
                self._send_error(500, 'Could not save your answer. Please try again.')
                return
            if (_first(membership) or {}).get('needs_review') and not is_active_on(_first(membership), today):
                self._send_error(403, "We're still confirming your membership dates. Please contact the organizers.")
                return
            if not is_league_player(player) or not is_active_on(_first(membership), today):
                self._send_error(403, 'Your membership is not active. Renew on your dashboard, then opt in.')
                return
        saved, error = set_participation(
            rpc, player['id'], period, opted_in, 'email' if by_link else 'dashboard')
        if error:
            print(f'Opt-in not saved: {error}')
            self._send_error(500, 'Could not save your answer. Please try again.')
            return
        if not saved:
            self._send_error(409, f'{period} pairings are already out, so this can no longer change.')
            return
        message = f"You're in for {period}!" if opted_in else f"You're not playing in {period}."
        self._send_success({
            'message': message, 'name': player.get('name'),
            'participation': cycle_view(period, opted_in),
        })

    def _confirm_payment(self, table, rpc):
        player = self._session_player(table)
        if not player:
            return
        payment, error = record_payment(rpc, player['id'])
        if error:
            if 'renewal not due' in error:
                self._send_error(409, 'Your membership is already up to date, so nothing was changed.')
                return
            print(f'Payment confirmation not saved: {error}')
            self._send_error(500, 'Could not save your payment confirmation. Please try again.')
            return
        from api.email import notify_organizers_of_renewal, send_renewal_confirmation
        email = send_renewal_confirmation(player, payment)
        notify_organizers_of_renewal(player, payment)
        self._send_state(table, player, "You're all set! Your membership is active.",
                         confirmation_email_sent=bool(email.get('sent')))

    def _send_success(self, data):
        self._reply(200, {'success': True, **data})

    def _send_error(self, status, message):
        self._reply(status, {'success': False, 'error': message})

    def _reply(self, status, payload):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())
