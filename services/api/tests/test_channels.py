import hashlib
import hmac
import json
import time
from unittest.mock import patch

import pytest

from services.api.database import Session, User


@pytest.fixture(autouse=True)
def local_offline_env(monkeypatch):
    for key in (
        'OPENAI_API_KEY',
        'COHERE_API_KEY',
        'ANTHROPIC_API_KEY',
        'LANGFUSE_PUBLIC_KEY',
        'LANGFUSE_SECRET_KEY',
        'REDIS_URL',
        'S3_BUCKET',
        'ADMIN_USER_ID',
    ):
        monkeypatch.delenv(key, raising=False)


class _MockResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {'ok': True}
        self.headers = {'content-type': 'application/json'}

    def json(self):
        return self._payload


def _enable_admin(owner_client, monkeypatch):
    me = owner_client.get('/api/v1/auth/me').json()
    monkeypatch.setenv('ADMIN_USER_ID', me['id'])
    return me['id']


def _upgrade_to_pro(user_id):
    with Session() as db:
        user = db.get(User, user_id)
        user.plan = 'pro'
        user.subscription_tokens = 1000000
        db.commit()


def test_integration_docs_seeded_and_admin_editable(owner, monkeypatch):
    _enable_admin(owner, monkeypatch)

    public_index = owner.get('/api/v1/public/docs').json()
    slugs = [p['slug'] for cat in public_index['categories'] for p in cat['pages']]
    assert 'connect-telegram-bot' in slugs
    assert 'connect-slack-workspace' in slugs
    assert 'connect-whatsapp-business' in slugs

    tg_doc = owner.get('/api/v1/public/docs/connect-telegram-bot').json()
    assert '@BotFather' in tg_doc['content']

    # Admin can inspect and update the integration documentation page.
    admin_docs = owner.get('/api/v1/admin/documentation').json()
    page = next(
        p
        for cat in admin_docs['categories']
        for p in cat['pages']
        if p['slug'] == 'connect-telegram-bot'
    )
    updated = owner.put(
        f"/api/v1/admin/documentation/pages/{page['id']}",
        json={
            'category_id': page['category_id'],
            'title': 'Connect Telegram Bot (Updated)',
            'slug': 'connect-telegram-bot',
            'summary': page['summary'],
            'content': 'Updated step-by-step Telegram setup instructions.',
            'status': 'published',
            'position': page['position'],
        },
    )
    assert updated.status_code == 200
    assert owner.get('/api/v1/public/docs/connect-telegram-bot').json()['title'] == 'Connect Telegram Bot (Updated)'


def test_plan_integration_gating_and_admin_toggles(owner, bot, monkeypatch):
    user_id = _enable_admin(owner, monkeypatch)

    # Free user starts with zero allowed external app integrations.
    usage = owner.get('/api/v1/account/usage').json()
    assert usage['plan'] == 'free'
    assert usage['allowed_integrations'] == []

    blocked_tg = owner.post(
        f"/api/v1/bots/{bot['id']}/channels/telegram",
        json={'bot_token': '123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11'},
    )
    assert blocked_tg.status_code == 403

    blocked_slack = owner.post(
        f"/api/v1/bots/{bot['id']}/channels/slack",
        json={'bot_token': 'xoxb-1234567890-1234567890-abcdef', 'signing_secret': 'secret-1234567890'},
    )
    assert blocked_slack.status_code == 403

    # Admin can choose integrations per plan (e.g., enable whatsapp on pro, or enable telegram on free).
    res_pro = owner.patch(
        '/api/v1/admin/plans/pro/integrations',
        json={'integrations': ['telegram', 'slack', 'whatsapp']},
    )
    assert res_pro.status_code == 200
    assert res_pro.json()['plan']['integrations'] == ['telegram', 'slack', 'whatsapp']

    plans_pub = owner.get('/api/v1/billing/plans').json()
    pro_pub = next(p for p in plans_pub['plans'] if p['slug'] == 'pro')
    assert pro_pub['integrations'] == ['telegram', 'slack', 'whatsapp']

    # Admin can explicitly enable telegram on the Free plan too.
    free_plan = owner.get('/api/v1/admin/plans/free').json()['plan']
    res_free = owner.put(
        '/api/v1/admin/plans/free',
        json={
            'name': free_plan['name'],
            'active': True,
            'bots': free_plan['bots'],
            'documents': free_plan['documents'],
            'tokens': free_plan['tokens'],
            'integrations': ['telegram'],
        },
    )
    assert res_free.status_code == 200
    assert owner.get('/api/v1/account/usage').json()['allowed_integrations'] == ['telegram']

    # Reset free back to [] and switch user to Pro.
    owner.put(
        '/api/v1/admin/plans/free',
        json={
            'name': free_plan['name'],
            'active': True,
            'bots': free_plan['bots'],
            'documents': free_plan['documents'],
            'tokens': free_plan['tokens'],
            'integrations': [],
        },
    )
    _upgrade_to_pro(user_id)
    assert owner.get('/api/v1/account/usage').json()['allowed_integrations'] == ['telegram', 'slack', 'whatsapp']


def test_telegram_connect_webhook_reply_and_handoff(owner, bot, monkeypatch):
    user_id = _enable_admin(owner, monkeypatch)
    _upgrade_to_pro(user_id)

    doc = owner.post(
        f"/api/v1/bots/{bot['id']}/documents",
        json={'name': 'Shop Hours', 'content': 'Opening hours: We are open Monday through Saturday from 9 AM to 8 PM.'},
    )
    assert doc.status_code == 202

    sent_messages = []
    webhook_calls = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            if url.endswith('/getMe'):
                return _MockResponse(200, {'ok': True, 'result': {'id': 98765, 'username': 'sloty_demo_bot', 'first_name': 'Sloty Demo'}})
            return _MockResponse(404, {'ok': False})

        async def post(self, url, **kwargs):
            if url.endswith('/setWebhook'):
                webhook_calls.append(kwargs.get('json'))
                return _MockResponse(200, {'ok': True, 'result': True})
            if url.endswith('/sendMessage'):
                sent_messages.append(kwargs.get('json'))
                return _MockResponse(200, {'ok': True, 'result': {'message_id': len(sent_messages)}})
            if url.endswith('/deleteWebhook'):
                return _MockResponse(200, {'ok': True})
            return _MockResponse(200, {'ok': True})

    with patch('services.api.channels.httpx.AsyncClient', FakeAsyncClient):
        connected = owner.post(
            f"/api/v1/bots/{bot['id']}/channels/telegram",
            json={
                'bot_token': '987654321:AAFakeTelegramBotTokenForUnitTesting',
                'public_base_url': 'https://api.example.com',
                'alert_chat_id': '555001',
            },
        )
        assert connected.status_code == 201
        payload = connected.json()
        assert payload['webhook_registered'] is True
        conn = payload['connection']
        assert conn['display_name'] == '@sloty_demo_bot'
        assert len(webhook_calls) == 1
        secret = webhook_calls[0]['secret_token']

        # Wrong secret header is rejected.
        bad = owner.post(
            f"/api/v1/channels/telegram/{conn['id']}/webhook",
            headers={'X-Telegram-Bot-Api-Secret-Token': 'wrong-secret'},
            json={'update_id': 1, 'message': {'chat': {'id': 777}, 'from': {'id': 777, 'first_name': 'Maya'}, 'text': 'What are your hours?'}},
        )
        assert bad.status_code == 403

        # Valid inbound message executes RAG and replies back to Telegram.
        good = owner.post(
            f"/api/v1/channels/telegram/{conn['id']}/webhook",
            headers={'X-Telegram-Bot-Api-Secret-Token': secret},
            json={'update_id': 1001, 'message': {'chat': {'id': 777}, 'from': {'id': 777, 'first_name': 'Maya'}, 'text': 'What are your opening hours?'}},
        )
        assert good.status_code == 200
        assert len(sent_messages) == 1
        assert sent_messages[0]['chat_id'] == '777'
        assert '9 AM' in sent_messages[0]['text']

        # Duplicate update_id is ignored safely.
        dup = owner.post(
            f"/api/v1/channels/telegram/{conn['id']}/webhook",
            headers={'X-Telegram-Bot-Api-Secret-Token': secret},
            json={'update_id': 1001, 'message': {'chat': {'id': 777}, 'from': {'id': 777, 'first_name': 'Maya'}, 'text': 'What are your opening hours?'}},
        )
        assert dup.json().get('duplicate') is True
        assert len(sent_messages) == 1

        # Unanswered question also sends a Flag alert to the owner's alert_chat_id.
        gap = owner.post(
            f"/api/v1/channels/telegram/{conn['id']}/webhook",
            headers={'X-Telegram-Bot-Api-Secret-Token': secret},
            json={'update_id': 10015, 'message': {'chat': {'id': 777}, 'from': {'id': 777, 'first_name': 'Maya'}, 'text': 'Do you offer space delivery to Mars?'}},
        )
        assert gap.status_code == 200
        assert len(sent_messages) == 3
        assert sent_messages[1]['chat_id'] == '777'
        assert sent_messages[2]['chat_id'] == '555001'
        assert 'Unanswered question flagged' in sent_messages[2]['text']

        # Verify conversation appears with telegram channel and supports Human Handoff + reply.
        convs = owner.get(f"/api/v1/bots/{bot['id']}/conversations").json()
        tg_conv = convs['items'][0]
        assert tg_conv['channel'] == 'telegram'
        assert tg_conv['handoff_active'] is False

        handoff = owner.patch(
            f"/api/v1/bots/{bot['id']}/conversations/{tg_conv['id']}/handoff",
            json={'active': True},
        )
        assert handoff.status_code == 200
        assert handoff.json()['handoff_active'] is True

        # Inbound message while handoff is active should NOT trigger an AI auto-reply.
        paused_msg = owner.post(
            f"/api/v1/channels/telegram/{conn['id']}/webhook",
            headers={'X-Telegram-Bot-Api-Secret-Token': secret},
            json={'update_id': 1002, 'message': {'chat': {'id': 777}, 'from': {'id': 777, 'first_name': 'Maya'}, 'text': 'Are you open Sunday?'}},
        )
        assert paused_msg.status_code == 200
        assert len(sent_messages) == 3

        # Owner sends a human reply from Dashboard -> delivered to Telegram.
        human_reply = owner.post(
            f"/api/v1/bots/{bot['id']}/conversations/{tg_conv['id']}/reply",
            json={'message': 'Hi Maya, a team member here — we are closed Sundays!'},
        )
        assert human_reply.status_code == 200
        assert human_reply.json()['delivered'] is True
        assert len(sent_messages) == 4
        assert 'closed Sundays' in sent_messages[3]['text']


def test_slack_connect_signature_and_threaded_reply(owner, bot, monkeypatch):
    user_id = _enable_admin(owner, monkeypatch)
    _upgrade_to_pro(user_id)

    doc = owner.post(
        f"/api/v1/bots/{bot['id']}/documents",
        json={'name': 'Refund Policy', 'content': 'All subscriptions include a 14-day full refund guarantee.'},
    )
    assert doc.status_code == 202

    slack_posts = []
    signing_secret = 'slack-signing-secret-123456'

    class FakeSlackAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            if url.endswith('/auth.test'):
                return _MockResponse(200, {'ok': True, 'team_id': 'T12345', 'team': 'Acme Corp', 'user_id': 'U_BOT_99', 'user': 'sloty'})
            if url.endswith('/chat.postMessage'):
                slack_posts.append(kwargs.get('json'))
                return _MockResponse(200, {'ok': True, 'ts': '1700000001.000100'})
            return _MockResponse(200, {'ok': True})

    def sign(body_bytes: bytes, ts: str) -> str:
        base = b'v0:' + ts.encode('utf-8') + b':' + body_bytes
        return 'v0=' + hmac.new(signing_secret.encode('utf-8'), base, hashlib.sha256).hexdigest()

    with patch('services.api.channels.httpx.AsyncClient', FakeSlackAsyncClient):
        connected = owner.post(
            f"/api/v1/bots/{bot['id']}/channels/slack",
            json={
                'bot_token': 'xoxb-123456-789012-slackbottoken',
                'signing_secret': signing_secret,
                'alert_channel': '#leads',
            },
        )
        assert connected.status_code == 201
        conn = connected.json()['connection']
        assert conn['external_account_id'] == 'T12345'

        # URL verification challenge succeeds with valid Slack signature.
        ts = str(int(time.time()))
        challenge_body = json.dumps({'type': 'url_verification', 'team_id': 'T12345', 'challenge': 'abc-challenge'}).encode('utf-8')
        verify_res = owner.post(
            '/api/v1/channels/slack/events',
            content=challenge_body,
            headers={'Content-Type': 'application/json', 'X-Slack-Request-Timestamp': ts, 'X-Slack-Signature': sign(challenge_body, ts)},
        )
        assert verify_res.status_code == 200
        assert verify_res.json() == {'challenge': 'abc-challenge'}

        # Invalid signature is rejected.
        bad_sig = owner.post(
            '/api/v1/channels/slack/events',
            content=challenge_body,
            headers={'Content-Type': 'application/json', 'X-Slack-Request-Timestamp': ts, 'X-Slack-Signature': 'v0=invalid'},
        )
        assert bad_sig.status_code == 403

        # Bot's own message event is ignored (prevents reply loops).
        bot_ev_body = json.dumps({
            'type': 'event_callback',
            'team_id': 'T12345',
            'event_id': 'EvBotSelf',
            'event': {'type': 'app_mention', 'user': 'U_BOT_99', 'bot_id': 'B123', 'channel': 'C111', 'ts': '1700000000.1', 'text': '<@U_BOT_99> hello'},
        }).encode('utf-8')
        bot_ev = owner.post(
            '/api/v1/channels/slack/events',
            content=bot_ev_body,
            headers={'Content-Type': 'application/json', 'X-Slack-Request-Timestamp': ts, 'X-Slack-Signature': sign(bot_ev_body, ts)},
        )
        assert bot_ev.json().get('ignored') == 'bot_message'
        assert len(slack_posts) == 0

        # Real human @mention triggers grounded reply in thread.
        mention_body = json.dumps({
            'type': 'event_callback',
            'team_id': 'T12345',
            'event_id': 'EvReal1',
            'event': {'type': 'app_mention', 'user': 'U_HUMAN_1', 'channel': 'C111', 'ts': '1700000010.2', 'text': '<@U_BOT_99> What is your refund policy?'},
        }).encode('utf-8')
        mention = owner.post(
            '/api/v1/channels/slack/events',
            content=mention_body,
            headers={'Content-Type': 'application/json', 'X-Slack-Request-Timestamp': ts, 'X-Slack-Signature': sign(mention_body, ts)},
        )
        assert mention.status_code == 200
        assert len(slack_posts) == 1
        assert slack_posts[0]['channel'] == 'C111'
        assert slack_posts[0]['thread_ts'] == '1700000010.2'
        assert '14-day' in slack_posts[0]['text']
