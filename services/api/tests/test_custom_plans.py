import hashlib
import hmac
import json

from services.api.database import Bot, CustomPlan, CustomPlanRequest, Session, User


def _make_admin(monkeypatch, owner):
    me = owner.get("/api/v1/auth/me").json()
    monkeypatch.setenv("ADMIN_USER_ID", me["id"])
    return me


def test_contact_admin_request_and_admin_razorpay_custom_plan_flow(client, owner, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "whsec_test_secret")

    admin = _make_admin(monkeypatch, owner)

    # Register a second user who will request and subscribe to a custom plan
    r_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "custom.user@example.com", "name": "Custom User", "password": "secure-password-123"},
    )
    assert r_reg.status_code == 201
    target_user = r_reg.json()

    # Logged-in user submits /contact-admin request
    req_res = client.post(
        "/api/v1/custom-plan-requests",
        json={
            "name": "Custom User",
            "email": "custom.user@example.com",
            "phone": "+91 98765 43210",
            "company": "Acme Corp",
            "message": "Need 4 agents and Telegram + Slack only",
            "desired_bots": 4,
            "desired_documents": 40,
            "desired_tokens": 2500000,
            "desired_integrations": ["telegram", "slack"],
            "desired_features": ["workflows", "api_keys", "analytics"],
            "source": "plans_page",
        },
    )
    assert req_res.status_code == 201
    req_data = req_res.json()["request"]
    assert req_data["user_id"] == target_user["id"]
    assert req_data["phone"] == "+91 98765 43210"
    assert req_data["status"] == "pending"

    # Log back in as admin to view requests & configure custom Razorpay plan
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "secure-password-123"}).status_code == 200
    assert admin["id"] == client.get("/api/v1/auth/me").json()["id"]

    list_res = client.get("/api/v1/admin/custom-plan-requests")
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["unread"] >= 1
    assert any(item["email"] == "custom.user@example.com" and item["phone"] == "+91 98765 43210" for item in body["items"])

    created_razorpay_plans = []

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("HTTP error")

    def fake_post(url, **kwargs):
        if url == "https://api.razorpay.com/v1/plans":
            created_razorpay_plans.append(kwargs["json"])
            return FakeResponse(200, {"id": f"plan_custom_{len(created_razorpay_plans)}"})
        if url == "https://api.razorpay.com/v1/subscriptions":
            return FakeResponse(
                200,
                {
                    "id": "sub_custom_123",
                    "short_url": "https://rzp.io/i/custom123",
                    "status": "created",
                    "plan_id": "plan_custom_1",
                },
            )
        raise AssertionError(f"Unexpected POST URL: {url}")

    def fake_get(url, **kwargs):
        if url == "https://api.razorpay.com/v1/subscriptions/sub_custom_123":
            return FakeResponse(
                200,
                {
                    "id": "sub_custom_123",
                    "status": "active",
                    "plan_id": "plan_custom_1",
                    "paid_count": 1,
                    "short_url": "https://rzp.io/i/custom123",
                    "notes": {"user_id": target_user["id"], "plan": "custom"},
                },
            )
        raise AssertionError(f"Unexpected GET URL: {url}")

    monkeypatch.setattr("services.api.admin.httpx.post", fake_post)
    monkeypatch.setattr("services.api.billing.httpx.post", fake_post)
    monkeypatch.setattr("services.api.billing.httpx.get", fake_get)

    setup_res = client.put(
        f"/api/v1/admin/users/{target_user['id']}/custom-plan",
        json={
            "name": "Acme Custom",
            "amount": 2499,
            "currency": "INR",
            "interval": "month",
            "interval_count": 1,
            "bots": 2,
            "documents": 20,
            "tokens": 2500000,
            "integrations": ["telegram"],
            "features": ["analytics"],
            "notes": "Custom monthly pricing for Acme",
            "request_id": req_data["id"],
        },
    )
    assert setup_res.status_code == 200
    cp = setup_res.json()["custom_plan"]
    assert cp["razorpay_plan_id"] == "plan_custom_1"
    assert cp["amount"] == 2499
    assert cp["integrations"] == ["telegram"]
    assert cp["features"] == ["analytics"]
    assert created_razorpay_plans[0]["item"]["amount"] == 249900

    # Updating only limits/features when price is unchanged reuses the existing Razorpay plan ID
    setup_res_2 = client.put(
        f"/api/v1/admin/users/{target_user['id']}/custom-plan",
        json={
            "name": "Acme Custom",
            "amount": 2499,
            "currency": "INR",
            "interval": "month",
            "interval_count": 1,
            "bots": 2,
            "documents": 25,
            "tokens": 2500000,
            "integrations": ["telegram"],
            "features": ["analytics"],
            "notes": "Custom monthly pricing for Acme",
        },
    )
    assert setup_res_2.status_code == 200
    assert len(created_razorpay_plans) == 1

    # Switch to target user and verify offer + checkout + enforcement
    assert client.post("/api/v1/auth/login", json={"email": "custom.user@example.com", "password": "secure-password-123"}).status_code == 200
    usage = client.get("/api/v1/account/usage").json()
    assert usage["custom_plan"]["name"] == "Acme Custom"
    assert usage["custom_plan"]["status"] == "ready"
    assert usage["custom_request"]["status"] == "configured"

    checkout_res = client.post("/api/v1/billing/checkout", json={"plan": "custom"})
    assert checkout_res.status_code == 200
    assert checkout_res.json()["url"] == "https://rzp.io/i/custom123"

    status_res = client.post("/api/v1/billing/status", json={})
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "active"
    assert status_res.json()["plan"] == "custom"

    usage_after = client.get("/api/v1/account/usage").json()
    assert usage_after["plan"] == "custom"
    assert usage_after["limits"] == {
        "bots": 2,
        "documents": 25,
        "tokens": 2500000,
        "crawl_pages": 100,
        "catalog_products": 500,
    }
    assert usage_after["subscription_tokens"] == 2500000
    assert usage_after["allowed_integrations"] == ["telegram"]
    assert usage_after["allowed_features"] == ["analytics"]
    assert usage_after["custom_request"]["status"] == "active"

    # Enforce custom bot limit (2) and custom feature/channel access
    b1 = client.post("/api/v1/bots", json={"name": "Bot 1"})
    b2 = client.post("/api/v1/bots", json={"name": "Bot 2"})
    b3 = client.post("/api/v1/bots", json={"name": "Bot 3"})
    assert b1.status_code == 201
    assert b2.status_code == 201
    assert b3.status_code == 403

    bot_id = b1.json()["id"]
    # Analytics enabled, workflow & api_keys & version_history & lead_inbox & slack disabled
    assert client.get(f"/api/v1/bots/{bot_id}/analytics/summary").status_code == 200
    assert client.put(f"/api/v1/bots/{bot_id}/workflow", json={"graph": {"nodes": [], "edges": []}}).status_code == 403
    assert client.post("/api/v1/account/keys", json={"name": "Blocked key"}).status_code == 403
    assert client.get(f"/api/v1/bots/{bot_id}/versions").status_code == 403
    assert client.get(f"/api/v1/bots/{bot_id}/leads").status_code == 403
    assert client.post(
        f"/api/v1/bots/{bot_id}/channels/slack",
        json={"bot_token": "xoxb-1234567890-1234567890-abcdef", "signing_secret": "secret-1234567890"},
    ).status_code == 403


def test_logged_in_paid_user_upgrade_to_custom_plan_and_webhook(client, owner, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "whsec_test_secret")

    me = _make_admin(monkeypatch, owner)
    with Session() as db:
        u = db.get(User, me["id"])
        u.plan = "pro"
        u.billing_provider = "razorpay"
        u.razorpay_subscription_id = "sub_pro_old"
        db.add(
            CustomPlan(
                user_id=u.id,
                name="Pro Custom Upgrade",
                amount=4999,
                currency="INR",
                interval="month",
                interval_count=1,
                bots=15,
                documents=200,
                tokens=12000000,
                integrations=["telegram", "slack", "whatsapp"],
                features=["workflows", "api_keys", "version_history", "analytics", "lead_inbox", "custom_branding"],
                razorpay_plan_id="plan_custom_upgrade",
                status="ready",
            )
        )
        db.commit()

    cancelled_subs = []

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    def fake_get(url, **kwargs):
        if url == "https://api.razorpay.com/v1/subscriptions/sub_pro_old":
            return FakeResponse(200, {"id": "sub_pro_old", "status": "active", "plan_id": "plan_pro", "paid_count": 1})
        if url == "https://api.razorpay.com/v1/subscriptions/sub_custom_new":
            return FakeResponse(
                200,
                {
                    "id": "sub_custom_new",
                    "status": "active",
                    "plan_id": "plan_custom_upgrade",
                    "paid_count": 1,
                    "short_url": "https://rzp.io/i/custom-new",
                    "notes": {"user_id": me["id"], "plan": "custom", "replaces_subscription_id": "sub_pro_old"},
                },
            )
        raise AssertionError(f"Unexpected GET URL: {url}")

    def fake_patch(url, **kwargs):
        # Simulate Razorpay rejecting in-place PATCH (common for UPI/mandate plans when amount changes)
        return FakeResponse(400, {"error": {"description": "Plan change not supported"}})

    def fake_post(url, **kwargs):
        if url == "https://api.razorpay.com/v1/subscriptions":
            return FakeResponse(200, {"id": "sub_custom_new", "short_url": "https://rzp.io/i/custom-new", "status": "created"})
        if url == "https://api.razorpay.com/v1/subscriptions/sub_pro_old/cancel":
            cancelled_subs.append(url)
            return FakeResponse(200, {"id": "sub_pro_old", "status": "cancelled"})
        raise AssertionError(f"Unexpected POST URL: {url}")

    monkeypatch.setattr("services.api.billing.httpx.get", fake_get)
    monkeypatch.setattr("services.api.billing.httpx.patch", fake_patch)
    monkeypatch.setattr("services.api.billing.httpx.post", fake_post)

    res = owner.post("/api/v1/billing/checkout", json={"plan": "custom"})
    assert res.status_code == 200
    assert res.json()["url"] == "https://rzp.io/i/custom-new"

    status_res = owner.post("/api/v1/billing/status", json={})
    assert status_res.status_code == 200
    assert status_res.json()["plan"] == "custom"
    assert cancelled_subs == ["https://api.razorpay.com/v1/subscriptions/sub_pro_old/cancel"]

    # Verify webhook renewal refills custom tokens
    with Session() as db:
        u = db.get(User, me["id"])
        u.subscription_tokens = 100
        db.commit()

    payload = json.dumps(
        {
            "event": "subscription.charged",
            "payload": {
                "subscription": {"entity": {"id": "sub_custom_new", "plan_id": "plan_custom_upgrade", "notes": {"plan": "custom"}}},
                "payment": {"entity": {"id": "pay_custom_1", "status": "captured", "amount": 499900, "currency": "INR"}},
            },
        }
    ).encode()
    sig = hmac.new(b"whsec_test_secret", payload, hashlib.sha256).hexdigest()
    wh = client.post(
        "/api/v1/webhooks/razorpay",
        content=payload,
        headers={"x-razorpay-signature": sig, "x-razorpay-event-id": "evt_custom_1", "content-type": "application/json"},
    )
    assert wh.status_code == 200
    with Session() as db:
        u = db.get(User, me["id"])
        assert u.plan == "custom"
        assert u.subscription_tokens == 12000000
