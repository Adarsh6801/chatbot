import os
from types import SimpleNamespace

import httpx
from fastapi import Response

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
for _key in ("SLACK_SUPPORT_WEBHOOK_URL", "SLACK_EVENTS_WEBHOOK_URL", "SLACK_DEPLOY_WEBHOOK_URL", "SLACK_BOT_TOKEN", "REDIS_URL"):
    os.environ[_key] = ""

from scripts.notify_deploy_slack import build_deploy_payload
from services.api import billing, main, slack, support
from services.api.database import Base, BillingAttempt, Session, User, engine


def _fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return Session()


def test_slack_noop_when_unconfigured(monkeypatch):
    for key in ("SLACK_SUPPORT_WEBHOOK_URL", "SLACK_EVENTS_WEBHOOK_URL", "SLACK_DEPLOY_WEBHOOK_URL", "SLACK_BOT_TOKEN"):
        monkeypatch.setenv(key, "")
    called = []
    monkeypatch.setattr(slack._EXECUTOR, "submit", lambda *a, **kw: called.append(a))
    assert not slack.notify_support_ticket_created(
        ticket_id="12345678-aaaa-bbbb-cccc-1234567890ab",
        subject="Help needed",
        message="Cannot upload PDF",
        user_name="Alice",
        user_email="alice@example.com",
        user_plan="pro",
    )
    assert called == []


def test_slack_routes_webhook_and_bot_token(monkeypatch):
    posts = []

    class FakeResp:
        def __init__(self, status_code=200, body=None):
            self.status_code = status_code
            self._body = body if body is not None else {"ok": True}
            self.text = str(self._body)

        def json(self):
            return self._body

    def fake_post(url, json=None, headers=None, timeout=5.0):
        posts.append((url, json, headers))
        return FakeResp()

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("SLACK_SUPPORT_WEBHOOK_URL", "https://hooks.slack.com/services/T/B/SUPPORT")
    monkeypatch.setenv("SLACK_EVENTS_WEBHOOK_URL", "")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test-token")
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "https://admin.sloty.co.in")

    assert slack.send_slack_message(
        "support",
        summary="Ticket created",
        title="New Ticket",
        body="Need help with <script>&alert</script>",
        fields=[("User", "Alice", True)],
        sync=True,
    )
    assert posts[0][0] == "https://hooks.slack.com/services/T/B/SUPPORT"
    assert "channel" not in posts[0][1]
    assert "&lt;script&gt;&amp;alert&lt;/script&gt;" in posts[0][1]["attachments"][0]["text"]

    assert slack.send_slack_message(
        "events",
        summary="User logged in",
        title="User Logged In",
        fields=[("Email", "alice@example.com", True)],
        sync=True,
    )
    assert posts[1][0] == "https://slack.com/api/chat.postMessage"
    assert posts[1][1]["channel"] == "#sloty-events"
    assert posts[1][2]["Authorization"] == "Bearer xoxb-test-token"


def test_slack_errors_are_swallowed_safely(monkeypatch):
    def broken_post(*args, **kwargs):
        raise httpx.ConnectError("network down")

    monkeypatch.setattr(httpx, "post", broken_post)
    monkeypatch.setenv("SLACK_EVENTS_WEBHOOK_URL", "https://hooks.slack.com/services/T/B/EVENTS")
    assert (
        slack.send_slack_message(
            "events",
            summary="Event",
            title="Title",
            sync=True,
        )
        is False
    )


def test_support_register_login_and_agent_hooks(monkeypatch):
    sent = []

    def fake_submit(fn, destination, payload):
        sent.append((destination, payload))

    monkeypatch.setattr(slack._EXECUTOR, "submit", fake_submit)
    monkeypatch.setenv("SLACK_SUPPORT_WEBHOOK_URL", "https://hooks.slack.com/services/support")
    monkeypatch.setenv("SLACK_EVENTS_WEBHOOK_URL", "https://hooks.slack.com/services/events")

    with _fresh_db() as db:
        req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
        reg_resp = Response()
        registered = main.register(
            main.AuthInput(email="builder@example.com", password="secure-password-123", name="Builder"),
            req,
            reg_resp,
            db,
        )
        assert registered["email"] == "builder@example.com"

        login_resp = Response()
        logged_in = main.login(
            main.AuthInput(email="builder@example.com", password="secure-password-123"),
            req,
            login_resp,
            db,
        )
        assert logged_in["email"] == "builder@example.com"

        user = db.get(User, registered["id"])
        bot = main.create_bot(main.BotInput(name="Docs Helper", description="Answers docs"), db=db, user=user)
        assert bot["name"] == "Docs Helper"

        ticket = support.create_ticket(
            support.TicketCreate(subject="Billing question", message="Can I switch plans?"),
            db=db,
            user=user,
        )
        assert ticket["subject"] == "Billing question"

        reply = support.reply_ticket(
            ticket["id"],
            support.ReplyCreate(message="Adding invoice number #42."),
            db=db,
            user=user,
        )
        assert reply["ok"] is True

    assert [item[1]["attachments"][0]["title"] for item in sent] == [
        "New User Registered",
        "User Logged In",
        "Agent Created",
        f"New Support Ticket · #{ticket['id'][:8].upper()}",
        f"Support Ticket Reply · #{ticket['id'][:8].upper()}",
    ]
    assert sent[0][0][1] == "https://hooks.slack.com/services/events"
    assert sent[1][0][1] == "https://hooks.slack.com/services/events"
    assert sent[2][0][1] == "https://hooks.slack.com/services/events"
    assert sent[3][0][1] == "https://hooks.slack.com/services/support"
    assert sent[4][0][1] == "https://hooks.slack.com/services/support"


def test_subscription_notification_formats_amount(monkeypatch):
    captured = []
    monkeypatch.setattr(slack._EXECUTOR, "submit", lambda fn, dest, payload: captured.append((dest, payload)))
    monkeypatch.setenv("SLACK_EVENTS_WEBHOOK_URL", "https://hooks.slack.com/services/events")

    assert slack.notify_subscription_event(
        event_kind="Subscription Activated",
        user_id="user-1",
        user_name="Adarsh",
        user_email="adarsh@example.com",
        plan="pro",
        provider="Razorpay",
        amount=49900,
        currency="INR",
    )
    fields = {f["title"]: f["value"] for f in captured[0][1]["attachments"][0]["fields"]}
    assert fields["Event"] == "Subscription Activated"
    assert fields["Plan"] == "Pro"
    assert fields["Provider"] == "Razorpay"
    assert fields["Amount"] == "INR 499.00"


def test_deploy_slack_payload_supports_webhook_and_bot():
    webhook_payload = build_deploy_payload(
        {
            "SLACK_DEPLOY_WEBHOOK_URL": "https://hooks.slack.com/services/deploy",
            "DEPLOY_STATUS": "started",
            "DEPLOY_TITLE": "🚀 Production deploy started",
            "DEPLOY_COLOR": "#3b82f6",
            "REPO": "Adarsh6801/chatbot",
            "BRANCH": "master",
            "SHA": "abcdef1234567890",
            "ACTOR": "Adarsh6801",
            "COMMIT_MSG": "Add Slack alerts\nmore details",
            "RUN_URL": "https://github.com/Adarsh6801/chatbot/actions/runs/1",
        }
    )
    assert "channel" not in webhook_payload
    assert "abcdef1" in webhook_payload["text"]
    assert webhook_payload["attachments"][0]["fields"][-1]["value"] == "Started"

    bot_payload = build_deploy_payload(
        {
            "SLACK_DEPLOY_WEBHOOK_URL": "",
            "SLACK_BOT_TOKEN": "xoxb-123",
            "DEPLOY_STATUS": "completed",
            "DEPLOY_TITLE": "✅ Production deploy completed",
            "DEPLOY_COLOR": "#22c55e",
            "REPO": "Adarsh6801/chatbot",
            "BRANCH": "master",
            "SHA": "abcdef1234567890",
            "ACTOR": "Adarsh6801",
            "COMMIT_MSG": "Ship it",
            "RUN_URL": "https://github.com/Adarsh6801/chatbot/actions/runs/1",
        }
    )
    assert bot_payload["channel"] == "#sloty-deploy"
    assert bot_payload["attachments"][0]["fields"][-1]["value"] == "Completed"


def test_billing_status_subscription_hooks_and_dedup(monkeypatch):
    sent = []
    monkeypatch.setattr(slack._EXECUTOR, "submit", lambda fn, dest, payload: sent.append((dest, payload)))
    monkeypatch.setenv("SLACK_EVENTS_WEBHOOK_URL", "https://hooks.slack.com/services/events")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("RAZORPAY_PRO_PLAN_ID", "plan_pro_123")

    class FakeHttpResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **kw: FakeHttpResp(
            200,
            {"id": "sub_123", "status": "active", "plan_id": "plan_pro_123", "paid_count": 1, "notes": {"plan": "pro"}},
        ),
    )

    with _fresh_db() as db:
        req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
        reg = main.register(
            main.AuthInput(email="payer@example.com", password="secure-password-123", name="Payer"),
            req,
            Response(),
            db,
        )
        user = db.get(User, reg["id"])
        user.razorpay_subscription_id = "sub_123"
        user.billing_provider = "razorpay"
        db.add(
            BillingAttempt(
                user_id=user.id,
                provider="razorpay",
                provider_reference="sub_123",
                plan="pro",
                status="pending",
            )
        )
        db.commit()

        sent.clear()
        res1 = billing.billing_status(billing.BillingStatusInput(), db=db, user=user)
        assert res1["plan"] == "pro"
        # Polling status a second time must not emit a duplicate subscription event.
        res2 = billing.billing_status(billing.BillingStatusInput(), db=db, user=user)
        assert res2["plan"] == "pro"

        # Simulate subscription cancellation status from Razorpay.
        monkeypatch.setattr(
            httpx,
            "get",
            lambda *a, **kw: FakeHttpResp(200, {"id": "sub_123", "status": "cancelled", "plan_id": "plan_pro_123"}),
        )
        res3 = billing.billing_status(billing.BillingStatusInput(), db=db, user=user)
        assert res3["status"] == "cancelled"
        assert user.plan == "free"

    assert [item[1]["attachments"][0]["title"] for item in sent] == [
        "Subscription Activated",
        "Subscription Cancelled",
    ]
