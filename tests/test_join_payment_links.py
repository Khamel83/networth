"""The join page and the dashboard use the same single $50 membership and Venmo link."""
import html
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from api.membership_rules import MEMBERSHIP_PRICE, venmo_url  # noqa: E402

JOIN = (ROOT / 'public' / 'join.html').read_text(encoding='utf-8')
OLD_COPY = ('12 months', '$35', '$45', 'Social Butterfl', 'Sit Out', 'sit out', 'Sitting Out')


def test_join_page_links_to_prefilled_venmo_payment():
    assert MEMBERSHIP_PRICE == 50
    assert venmo_url() in html.unescape(JOIN)
    assert 'Pay $50 on Venmo' in JOIN
    assert 'rel="noopener noreferrer"' in JOIN


def test_i_paid_is_required_to_join():
    assert 'id="paid-confirm" name="paid_confirm" required' in JOIN
    assert 'membership_tier' not in JOIN


def test_the_venmo_tap_renews_without_a_second_step():
    # On a phone Venmo covers the site and many members never come back
    dashboard = (ROOT / 'public' / 'dashboard.html').read_text(encoding='utf-8')
    assert "getElementById('renew-venmo').addEventListener('click', saveRenewal)" in dashboard
    assert "{ action: 'confirm_payment' }, { keepalive: true }" in dashboard
    assert 'Pay my $${m.price} membership and renew' in dashboard
    assert 'renew-paid' not in dashboard and 'check "I paid"' not in dashboard


def test_renewal_emails_match_the_one_tap_flow():
    from api.membership_emails import renewal_confirmation_message, renewal_message
    member = {'id': 'amy', 'name': 'Amy', 'email': 'amy@example.net'}
    for stage in ('31', '7', '0', 'expired'):
        assert 'I paid' not in renewal_message(member, stage, '2027-01-09')['html']
    # Someone who backed out of Venmo still gets the payment link
    assert venmo_url() in html.unescape(renewal_confirmation_message(member, '2028-01-09')['html'])


def test_no_page_or_email_mentions_the_old_membership():
    files = [*(ROOT / 'public').glob('*.html'), *(ROOT / 'content').glob('*.json'),
             ROOT / 'api/email.py', ROOT / 'api/membership_emails.py']
    for path in files:
        text = path.read_text(encoding='utf-8')
        if path.name == 'email.py':   # the odd-number email tells one member they have no match
            text = text.replace("You're Sitting Out {month}", '').replace("your turn to sit out", '')
        assert not [old for old in OLD_COPY if old in text], path.name
