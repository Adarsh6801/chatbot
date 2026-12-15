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


def test_edited_plan_amount_does_not_reuse_stale_pending_razorpay_subscription(client, owner, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "whsec_test_secret")

    _make_admin(monkeypatch, owner)

    created_plans = []
    created_subs = []
    cancelled_subs = []
    sub_state = {
        "sub_pro_old": {
            "id": "sub_pro_old",
            "status": "created",
            "plan_id": "plan_pro_old",
            "short_url": "https://rzp.io/i/pro-old",
            "created_at": 100,
            "notes": {"plan": "pro"},
        }
    }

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
            idx = len(created_plans) + 1
            plan_id = "plan_pro_old" if idx == 1 else "plan_pro_new"
            created_plans.append((plan_id, kwargs["json"]))
            return FakeResponse(200, {"id": plan_id})
        if url == "https://api.razorpay.com/v1/subscriptions":
            body = kwargs["json"]
            sub_id = "sub_pro_old" if body["plan_id"] == "plan_pro_old" else "sub_pro_new"
            short_url = "https://rzp.io/i/pro-old" if sub_id == "sub_pro_old" else "https://rzp.io/i/pro-new"
            sub_state[sub_id] = {
                "id": sub_id,
                "status": "created",
                "plan_id": body["plan_id"],
                "short_url": short_url,
                "created_at": 100 if sub_id == "sub_pro_old" else 200,
                "notes": body.get("notes") or {},
            }
            created_subs.append((sub_id, body["plan_id"]))
            return FakeResponse(200, {"id": sub_id, "short_url": short_url, "status": "created", "plan_id": body["plan_id"]})
        if url.endswith("/cancel"):
            cancelled_subs.append(url)
            return FakeResponse(200, {"status": "cancelled"})
        raise AssertionError(f"Unexpected POST URL: {url}")

    def fake_get(url, **kwargs):
        if url == "https://api.razorpay.com/v1/subscriptions":
            return FakeResponse(200, {"items": list(sub_state.values())})
        for sub_id, payload in sub_state.items():
            if url == f"https://api.razorpay.com/v1/subscriptions/{sub_id}":
                return FakeResponse(200, payload)
        raise AssertionError(f"Unexpected GET URL: {url}")

    monkeypatch.setattr("services.api.admin.httpx.post", fake_post)
    monkeypatch.setattr("services.api.billing.httpx.post", fake_post)
    monkeypatch.setattr("services.api.billing.httpx.get", fake_get)

    # 1. Admin creates initial Pro Razorpay plan (999 INR) and enables Razorpay gateway
    r1 = owner.post(
        "/api/v1/admin/plans/provider/razorpay",
        json={"slug": "pro", "name": "Pro", "amount": 999, "currency": "INR", "interval": "month", "interval_count": 1, "bots": 10, "documents": 100, "tokens": 10000000},
    )
    assert r1.status_code == 201
    assert owner.put("/api/v1/admin/settings/payment-provider", json={"provider": "razorpay"}).status_code == 200

    # 2. Customer registers and starts checkout (leaves pending sub_pro_old with old amount)
    assert client.post("/api/v1/auth/register", json={"email": "buyer@example.com", "name": "Buyer", "password": "secure-password-123"}).status_code == 201
    c1 = client.post("/api/v1/billing/checkout", json={"plan": "pro"})
    assert c1.status_code == 200
    assert c1.json()["subscription_id"] == "sub_pro_old"
    assert c1.json()["url"] == "https://rzp.io/i/pro-old"

    # 3. Admin logs in, edits Pro amount from 999 to 1499 (creates new Razorpay plan plan_pro_new)
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "secure-password-123"}).status_code == 200
    r2 = owner.post(
        "/api/v1/admin/plans/provider/razorpay",
        json={"slug": "pro", "name": "Pro", "amount": 1499, "currency": "INR", "interval": "month", "interval_count": 1, "bots": 10, "documents": 100, "tokens": 10000000},
    )
    assert r2.status_code == 201
    assert r2.json()["plan"]["razorpay_plan_id"] == "plan_pro_new"

    # 4. Customer logs back in, sees new amount listed, and subscribes -> must NOT reuse sub_pro_old!
    assert client.post("/api/v1/auth/login", json={"email": "buyer@example.com", "password": "secure-password-123"}).status_code == 200
    usage = client.get("/api/v1/account/usage").json()
    pro_listed = next(p for p in usage["plans"] if p["slug"] == "pro")
    assert pro_listed["razorpay_amount"] == 1499

    c2 = client.post("/api/v1/billing/checkout", json={"plan": "pro"})
    assert c2.status_code == 200
    assert c2.json()["subscription_id"] == "sub_pro_new"
    assert c2.json()["url"] == "https://rzp.io/i/pro-new"
    assert c2.json().get("reused") is not True
    assert ("sub_pro_new", "plan_pro_new") in created_subs
    assert "https://api.razorpay.com/v1/subscriptions/sub_pro_old/cancel" in cancelled_subs


def test_edited_custom_plan_and_polling_replacement_subscription(client, owner, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "whsec_test_secret")

    _make_admin(monkeypatch, owner)
    reg = client.post("/api/v1/auth/register", json={"email": "vip@example.com", "name": "VIP", "password": "secure-password-123"})
    assert reg.status_code == 201
    vip_id = reg.json()["id"]

    plan_counter = {"n": 0}
    sub_counter = {"n": 0}
    sub_state = {}
    cancelled_subs = []

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    def fake_post(url, **kwargs):
        if url == "https://api.razorpay.com/v1/plans":
            plan_counter["n"] += 1
            return FakeResponse(200, {"id": f"plan_vip_{plan_counter['n']}"})
        if url == "https://api.razorpay.com/v1/subscriptions":
            sub_counter["n"] += 1
            sub_id = f"sub_vip_{sub_counter['n']}"
            body = kwargs["json"]
            short_url = f"https://rzp.io/i/{sub_id}"
            sub_state[sub_id] = {
                "id": sub_id,
                "status": "created",
                "plan_id": body["plan_id"],
                "short_url": short_url,
                "created_at": 100 * sub_counter["n"],
                "notes": body.get("notes") or {},
            }
            return FakeResponse(200, {"id": sub_id, "short_url": short_url, "status": "created", "plan_id": body["plan_id"]})
        if url.endswith("/cancel"):
            cancelled_subs.append(url)
            return FakeResponse(200, {"status": "cancelled"})
        raise AssertionError(f"Unexpected POST URL: {url}")

    def fake_get(url, **kwargs):
        if url == "https://api.razorpay.com/v1/subscriptions":
            return FakeResponse(200, {"items": list(sub_state.values())})
        for sub_id, payload in sub_state.items():
            if url == f"https://api.razorpay.com/v1/subscriptions/{sub_id}":
                return FakeResponse(200, payload)
        raise AssertionError(f"Unexpected GET URL: {url}")

    def fake_patch(url, **kwargs):
        return FakeResponse(400, {"error": {"description": "Plan change not supported"}})

    monkeypatch.setattr("services.api.admin.httpx.post", fake_post)
    monkeypatch.setattr("services.api.billing.httpx.post", fake_post)
    monkeypatch.setattr("services.api.billing.httpx.get", fake_get)
    monkeypatch.setattr("services.api.billing.httpx.patch", fake_patch)

    # Admin creates custom plan v1 (3000 INR) -> VIP starts checkout (leaves sub_vip_1 created)
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "secure-password-123"}).status_code == 200
    assert client.put(
        f"/api/v1/admin/users/{vip_id}/custom-plan",
        json={"name": "VIP Custom", "amount": 3000, "currency": "INR", "interval": "month", "interval_count": 1, "bots": 5, "documents": 50, "tokens": 5000000},
    ).status_code == 200

    assert client.post("/api/v1/auth/login", json={"email": "vip@example.com", "password": "secure-password-123"}).status_code == 200
    c1 = client.post("/api/v1/billing/checkout", json={"plan": "custom"})
    assert c1.status_code == 200 and c1.json()["subscription_id"] == "sub_vip_1"

    # Admin edits custom plan amount to 1999 INR (creates plan_vip_2)
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "secure-password-123"}).status_code == 200
    assert client.put(
        f"/api/v1/admin/users/{vip_id}/custom-plan",
        json={"name": "VIP Custom", "amount": 1999, "currency": "INR", "interval": "month", "interval_count": 1, "bots": 5, "documents": 50, "tokens": 5000000},
    ).status_code == 200

    # VIP subscribes again -> must create sub_vip_2 (plan_vip_2), NOT reuse sub_vip_1 (plan_vip_1)
    assert client.post("/api/v1/auth/login", json={"email": "vip@example.com", "password": "secure-password-123"}).status_code == 200
    c2 = client.post("/api/v1/billing/checkout", json={"plan": "custom"})
    assert c2.status_code == 200
    assert c2.json()["subscription_id"] == "sub_vip_2"
    assert c2.json()["url"] == "https://rzp.io/i/sub_vip_2"
    assert sub_state["sub_vip_2"]["plan_id"] == "plan_vip_2"

    # Simulate sub_vip_2 becoming active, then admin editing custom plan AGAIN to 2499 INR (plan_vip_3)
    sub_state["sub_vip_2"]["status"] = "active"
    sub_state["sub_vip_2"]["paid_count"] = 1
    assert client.post("/api/v1/billing/status", json={}).json()["status"] == "active"

    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "secure-password-123"}).status_code == 200
    assert client.put(
        f"/api/v1/admin/users/{vip_id}/custom-plan",
        json={"name": "VIP Custom", "amount": 2499, "currency": "INR", "interval": "month", "interval_count": 1, "bots": 5, "documents": 50, "tokens": 5000000},
    ).status_code == 200

    assert client.post("/api/v1/auth/login", json={"email": "vip@example.com", "password": "secure-password-123"}).status_code == 200
    c3 = client.post("/api/v1/billing/checkout", json={"plan": "custom"})
    assert c3.status_code == 200
    assert c3.json()["subscription_id"] == "sub_vip_3"

    # Polling status while sub_vip_3 is still 'created' must NOT revert user back to active sub_vip_2!
    poll = client.post("/api/v1/billing/status", json={})
    assert poll.status_code == 200
    assert poll.json()["status"] == "created"
    assert poll.json()["plan_id"] == "plan_vip_3"

    # Once sub_vip_3 becomes active, sub_vip_2 is cancelled
    sub_state["sub_vip_3"]["status"] = "active"
    sub_state["sub_vip_3"]["paid_count"] = 1
    final_status = client.post("/api/v1/billing/status", json={})
    assert final_status.status_code == 200
    assert final_status.json()["status"] == "active"
    assert final_status.json()["plan_id"] == "plan_vip_3"
    assert "https://api.razorpay.com/v1/subscriptions/sub_vip_2/cancel" in cancelled_subs
