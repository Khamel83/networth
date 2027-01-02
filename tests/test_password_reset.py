"""The public "forgot password" form: one email per member every 5 minutes."""
import io
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import api.auth as auth
from tests.test_admin_scores import FakeDB


def DB(players):
    return FakeDB({'players': players})


def player(pid, **extra):
    return {'id': pid, 'name': pid.title(), 'email': f'{pid}@example.net', 'is_active': True, **extra}


def request_reset(db, email='amy@example.net', sent=True):
    h = auth.handler(Mock(), None, None)
    h.send_response, h.send_header, h.end_headers, h.wfile = Mock(), Mock(), Mock(), io.BytesIO()
    raw = json.dumps({'action': 'request_password_reset', 'email': email}).encode()
    h.rfile, h.headers = io.BytesIO(raw), {'Content-Length': str(len(raw))}
    with patch('api.supabase_http.table', db), \
            patch('api.email_policy.public_transactional_email_enabled', return_value=True), \
            patch('api.email.send_email', return_value={'sent': sent}) as send:
        h.do_POST()
    return h.send_response.call_args[0][0], json.loads(h.wfile.getvalue()), send


def expires_in(minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def test_reset_email_goes_to_the_member_with_a_link():
    status, _, send = request_reset(DB(players=[player('amy')]))
    assert status == 200
    to, _, html = send.call_args[0]
    assert to == 'amy@example.net' and '/reset-password?token=' in html


def test_second_request_within_five_minutes_sends_nothing():
    status, _, send = request_reset(DB(players=[player('amy', password_reset_expires=expires_in(58))]))
    assert status == 200
    send.assert_not_called()
    assert request_reset(DB(players=[player('amy', password_reset_expires=expires_in(50))]))[2].called


def test_reply_does_not_say_who_has_an_account():
    known = request_reset(DB(players=[player('amy')]))[1]
    unknown = request_reset(DB(players=[player('amy')]), email='nobody@example.net')[1]
    assert known['message'] == unknown['message']
