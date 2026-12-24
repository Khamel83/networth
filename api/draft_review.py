"""
Organizer review of the 2027 draft at /draft-2027 (temporary; TODO D-1).

Each reviewer has a private link. The key is in the link's #fragment, and only
its SHA-256 is stored here, so nobody else can send a review. Replies are saved
in issue_reports and never emailed. This repo is public: a GitHub issue names
the reviewer and the answer only, and the words stay in the database.
Utility module: no handler.
"""
import hashlib
import json

PAGE = '/draft-2027'
VERDICTS = ('approve', 'changes')
MAX_MESSAGE = 60000
REVIEWERS = {
    '0a81867d5a7d9a8a279e980220df357e6cad492e90e1aaa11f072725e93d15a5': 'Ashley',
    'a937be4268b6c5152918a7ecb5eab26c8559f30e72d30e6bd0d7ca805a22bc85': 'Natalie',
    '1ba11acd3a6a16be537cd0e6cd11f8ebf1053ad7b99780d9c7964bbd6af40508': 'Test',
}


def save_review(table, data):
    """Returns (HTTP status, error or None)."""
    name = REVIEWERS.get(hashlib.sha256(str(data.get('key') or '').encode()).hexdigest())
    if not name:
        return 403, "This link isn't complete. Please open the link you were sent again."
    if data.get('verdict') not in VERDICTS:
        return 400, 'Please choose Approve or Send changes.'
    edits = data.get('edits') or []
    if not isinstance(edits, list) or not all(isinstance(edit, dict) for edit in edits):
        return 400, 'The edits could not be read.'
    message = json.dumps({
        'verdict': data['verdict'],
        'notes': str(data.get('notes') or ''),
        'edits': [{key: str(edit.get(key) or '') for key in ('item', 'subject', 'text')} for edit in edits],
    }, ensure_ascii=False)
    if len(message) > MAX_MESSAGE:
        return 413, 'That is too long to save in one go. Please shorten your notes.'
    saved = table('issue_reports').insert({
        'reporter_email': 'draft-review', 'reporter_name': name, 'page_path': PAGE,
        'message': message, 'status': 'open',
    }).execute()
    if saved.error:
        print(f'Draft review not saved: {saved.error}')
        return 500, "That didn't save. Your edits are still here, so please try again."
    return 200, None


def list_reviews(table):
    """(rows, error): who answered what and when. Never the words."""
    found = table('issue_reports').select('id,reporter_name,message,created_at')\
        .eq('page_path', PAGE).eq('reporter_email', 'draft-review').execute()
    if found.error:
        return None, found.error
    return [{
        'id': row['id'], 'reviewer': row['reporter_name'], 'created_at': row['created_at'],
        'verdict': json.loads(row['message'])['verdict'],
    } for row in found.data or []], None
