"""The join page and the dashboard use the same single $50 membership and Venmo link."""
import html
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from api.membership_rules import MEMBERSHIP_PRICE, venmo_url  # noqa: E402

JOIN = (ROOT / 'public' / 'join.html').read_text(encoding='utf-8')
OLD_COPY = ('$35', '$45', 'Social Butterfl', 'Sit Out', 'sit out', 'Sitting Out')


def test_join_page_links_to_prefilled_venmo_payment():
    assert MEMBERSHIP_PRICE == 50
    assert venmo_url() in html.unescape(JOIN)
    assert 'Pay $50 on Venmo' in JOIN
    assert 'rel="noopener noreferrer"' in JOIN


def test_i_paid_is_required_to_join():
    assert 'id="paid-confirm" name="paid_confirm" required' in JOIN
    assert 'membership_tier' not in JOIN


def test_no_page_or_email_mentions_the_old_membership():
    files = [*(ROOT / 'public').glob('*.html'), *(ROOT / 'content').glob('*.json'),
             ROOT / 'api/email.py', ROOT / 'api/membership_emails.py']
    for path in files:
        text = path.read_text(encoding='utf-8')
        if path.name == 'email.py':   # the odd-number email tells one member they have no match
            text = text.replace("You're Sitting Out {month}", '').replace("your turn to sit out", '')
        assert not [old for old in OLD_COPY if old in text], path.name
