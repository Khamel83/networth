"""Organizer replies from /draft-2027: private links, saved only, no email."""
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api.draft_review as review  # noqa: E402
from api.system import handler  # noqa: E402

KEY = 'a-test-key'


class Table:
    def __init__(self, rows=(), error=None):
        self.rows, self.error, self.inserted = list(rows), error, []

    def __call__(self, name):
        assert name == 'issue_reports'
        return self

    def insert(self, row):
        self.inserted.append(row)
        return self

    def select(self, *_):
        return self

    eq = select

    def execute(self):
        return Mock(error=self.error, data=self.rows)


def call(method, path='/api/system', body=None, table=None, auth=''):
    raw = json.dumps(body or {}).encode()
    h = handler(Mock(), None, None)
    h.path, h.headers, h.rfile, h.wfile = path, {'Content-Length': str(len(raw)), 'Authorization': auth}, io.BytesIO(raw), io.BytesIO()
    h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock()
    reviewers = {hashlib.sha256(KEY.encode()).hexdigest(): 'Ashley'}
    no_mail = AssertionError('a draft review must not send email')
    with patch.dict(review.REVIEWERS, reviewers), patch.dict(os.environ, {'CRON_SECRET': 'cron'}), \
            patch('api.supabase_http.table', table or Table()), \
            patch('resend.Emails.send', side_effect=no_mail), patch('resend.Batch.send', side_effect=no_mail):
        getattr(h, f'do_{method}')()
    return h.send_response.call_args[0][0], json.loads(h.wfile.getvalue())


def submit(table, **changes):
    return call('POST', body={'action': 'submit_draft_review', 'key': KEY, 'verdict': 'changes',
                              'notes': 'Pinker', 'edits': [{'item': 'Welcome', 'subject': 'Hi', 'text': 'Hello'}],
                              **changes}, table=table)


def test_reply_is_saved_under_the_link_owner():
    table = Table()
    assert submit(table)[0] == 200
    row = table.inserted[0]
    assert (row['reporter_name'], row['page_path']) == ('Ashley', '/draft-2027')
    assert json.loads(row['message']) == {
        'verdict': 'changes', 'notes': 'Pinker', 'edits': [{'item': 'Welcome', 'subject': 'Hi', 'text': 'Hello'}]}


def test_bad_replies_save_nothing():
    for status, changes in ((403, {'key': 'guess'}), (403, {'key': None}), (400, {'verdict': 'yes'}),
                            (400, {'edits': ['x']}), (413, {'notes': 'x' * review.MAX_MESSAGE})):
        table = Table()
        assert submit(table, **changes)[0] == status
        assert table.inserted == []


def test_failed_save_is_reported():
    status, data = submit(Table(error='HTTP 503'))
    assert status == 500 and data['success'] is False


def test_list_needs_the_cron_secret_and_leaves_out_the_words():
    table = Table([{'id': 'r1', 'reporter_name': 'Ashley', 'created_at': 'now',
                    'message': json.dumps({'verdict': 'approve', 'notes': 'private words', 'edits': []})}])
    path = '/api/system?action=draft_reviews'
    assert call('GET', path, table=table)[0] == 401
    status, data = call('GET', path, table=table, auth='Bearer cron')
    assert status == 200
    assert data['reviews'] == [{'id': 'r1', 'reviewer': 'Ashley', 'created_at': 'now', 'verdict': 'approve'}]


def test_page_is_unlisted_and_shows_no_real_contact_details():
    page = (ROOT / 'public' / 'draft-2027.html').read_text()
    assert 'noindex' in page
    assert re.findall(r'[\w.]+@\w+\.\w+', page) == []
    assert set(re.findall(r'\(\d{3}\) \d{3}-\d{4}', page)) <= {'(323) 555-0101', '(323) 555-0102'}


def test_workflow_can_only_write_issues():
    workflow = yaml.safe_load((ROOT / '.github' / 'workflows' / 'draft-reviews.yml').read_text())
    assert workflow['permissions'] == {'issues': 'write'}
