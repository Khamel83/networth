"""
Vercel Serverless Function: Players API
The standings and member list. Members only (owner, December 28, 2026).
"""
from http.server import BaseHTTPRequestHandler
import json
import os

# Initialize Sentry for error tracking
from api.sentry_init import init_sentry
init_sentry()


STANDINGS_FIELDS = (
    'id', 'name', 'skill_level', 'rank', 'total_games',
    'matches_played', 'trend', 'membership_tier', 'avatar_url', 'rms_band',
)


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def do_GET(self):
        try:
            from api.auth import signed_in_email
            from api.supabase_http import table

            if not signed_in_email(self):
                self.send_response(401)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"success": False, "error": "Please log in"}).encode())
                return

            # Filter out admin from player lists
            # Order by total_games descending with NULLS LAST (so 0-game players rank at bottom)
            # Explicit column list — never return password_hash or reset tokens
            SAFE_COLUMNS = ','.join(STANDINGS_FIELDS)
            admin_email = os.environ.get('ADMIN_EMAIL', 'khamel@khamel.com')
            result = table('players').select(SAFE_COLUMNS).eq('is_active', True).neq('email', admin_email).order('total_games', desc=True, nulls='last').execute()

            if result.error:
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps({
                    "success": False,
                    "error": f"Failed to load players: {result.error}"
                }).encode())
                return

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            players = [
                {field: player.get(field) for field in STANDINGS_FIELDS}
                for player in (result.data or [])
            ]
            self.wfile.write(json.dumps({
                "success": True,
                "players": players,
                "source": "supabase"
            }).encode())

        except Exception as e:
            print(f"Players error: {e}")
            self.send_response(500)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({
                "success": False,
                "error": "An unexpected error occurred"
            }).encode())
