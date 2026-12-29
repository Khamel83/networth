"""Member data is closed to anyone who is not signed in (owner, December 28, 2026)."""
import importlib
import io
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _get(module, path, headers=None):
    handler = importlib.import_module(f'api.{module}').handler
    h = handler.__new__(handler)
    h.path, h.headers, h.wfile = path, headers or {}, io.BytesIO()
    h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock()
    table = Mock(side_effect=AssertionError('no data may be read before sign-in'))
    with patch('api.supabase_http.table', table), patch('api.auth.verify_session', return_value=None):
        h.do_GET()
    return h.send_response.call_args[0][0], json.loads(h.wfile.getvalue())


@pytest.mark.parametrize('headers', [{}, {'Authorization': 'Bearer expired'}])
@pytest.mark.parametrize('module, path', [
    ('players', '/api/players'),
    ('matches', '/api/matches'),
    ('matches', '/api/matches?action=outstanding'),
    ('matches', '/api/matches?action=outstanding&player_email=member@example.com'),
    ('profile', '/api/profile'),
    ('profile', '/api/profile?id=1'),
    ('admin', '/api/admin?action=players'),
    ('pairings', '/api/pairings'),
])
def test_signed_out_visitor_gets_nothing(module, path, headers):
    status, payload = _get(module, path, headers)
    assert status in (401, 403)
    assert payload['success'] is False
    assert set(payload) <= {'success', 'error'}


def test_every_page_sends_its_session_when_it_asks_for_member_data():
    for page in (ROOT / 'public').glob('*.html'):
        source = page.read_text()
        for call in source.split("fetch('/api/players'")[1:]:
            assert 'Authorization' in call[:200], page.name


def test_no_member_names_are_built_into_the_home_page():
    assert 'fallbackPlayers' not in (ROOT / 'public/index.html').read_text()
