import asyncio
import json
import pytest

from services.api import multilingual, rag
from services.api.database import CustomPlan, Document, Flag, Session, User
from services.api.ingestion import ingest


@pytest.fixture(autouse=True)
def local_offline_env(monkeypatch):
    for key in (
        "OPENAI_API_KEY",
        "COHERE_API_KEY",
        "ANTHROPIC_API_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "S3_BUCKET",
    ):
        monkeypatch.delenv(key, raising=False)


def _sse_frames(response):
    frames = []
    for block in response.text.strip().split("\n\n"):
        if not block.strip():
            continue
        lines = block.splitlines()
        kind = lines[0].replace("event: ", "").strip()
        payload = json.loads(lines[1].replace("data: ", "", 1))
        frames.append((kind, payload))
    return frames


def test_all_seven_languages_native_and_romanized_detection_and_tokenization():
    # Unicode Indic tokens keep combining vowel signs intact
    assert "आदर्श" in rag.words("आदर्श कौन है")
    assert "ആരാണ്" in rag.words("ആരാണ് ആദർശ്")
    assert "ஆதர்ஷ்" in rag.words("ஆதர்ஷ் யார்")

    native_samples = [
        ("hi", "आदर्श कौन है?"),
        ("bn", "আদর্শ কে?"),
        ("te", "ఆదర్శ్ ఎవరు?"),
        ("ta", "ஆதர்ஷ் யார்?"),
        ("ur", "آدرش کون ہے؟"),
        ("ml", "ആരാണ് ആദർശ്?"),
        ("kn", "ಆದರ್ಶ್ ಯಾರು?"),
    ]
    for code, sample in native_samples:
        lang, style = multilingual.detect_script_language(sample)
        assert lang == code
        assert style == "native"

    romanized_samples = [
        ("ml", "aaran Adarsh?"),
        ("hi", "Adarsh kaun hai?"),
        ("bn", "Adarsh ke kothay?"),
        ("te", "Adarsh evaru ekkada undi?"),
        ("ta", "Adarsh yaar enga irukku?"),
        ("ur", "Adarsh ki qeemat bataiye shukriya"),
        ("kn", "Adarsh yaaru elli ide?"),
    ]
    for code, sample in romanized_samples:
        detected, conf = multilingual.detect_romanized_language(sample)
        assert detected == code
        assert conf > 0
        translated = multilingual.translate_query_offline(sample, detected)
        assert "Adarsh" in translated
        assert any(w in translated.lower() for w in ("who", "where", "price"))


def test_admin_plan_gating_for_multilingual_across_free_provider_and_custom(owner, client, monkeypatch):
    me = owner.get("/api/v1/auth/me").json()
    monkeypatch.setenv("ADMIN_USER_ID", me["id"])
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_secret")

    bot = owner.post("/api/v1/bots", json={"name": "Polyglot Test Bot"}).json()

    # 1. Free plan by default does NOT include 'multilingual' -> enabling returns 403
    usage = owner.get("/api/v1/account/usage").json()
    assert "multilingual" not in usage["allowed_features"]
    denied = owner.patch(
        f"/api/v1/bots/{bot['id']}",
        json={
            "widget_config": {
                **bot["widget_config"],
                "language_config": {"enabled": True, "languages": ["en", "ml", "hi"], "allow_romanized": True, "romanized_reply_mode": "match"},
            }
        },
    )
    assert denied.status_code == 403

    # 2. Admin grants 'multilingual' to Free plan -> now Free user can enable it
    free_grant = client.put(
        "/api/v1/admin/plans/free",
        json={
            "name": "Free",
            "active": True,
            "bots": 1,
            "documents": 10,
            "tokens": 100000,
            "integrations": [],
            "features": ["workflows", "analytics", "multilingual"],
        },
    )
    assert free_grant.status_code == 200
    assert "multilingual" in free_grant.json()["plan"]["features"]
    assert "multilingual" in owner.get("/api/v1/account/usage").json()["allowed_features"]

    allowed_patch = owner.patch(
        f"/api/v1/bots/{bot['id']}",
        json={
            "widget_config": {
                **bot["widget_config"],
                "language_config": {"enabled": True, "languages": ["en", "hi", "bn", "te", "ta", "ur", "ml", "kn"], "allow_romanized": True, "romanized_reply_mode": "match"},
            }
        },
    )
    assert allowed_patch.status_code == 200
    assert allowed_patch.json()["widget_config"]["language_config"]["enabled"] is True

    # 3. Admin toggles 'multilingual' on a Razorpay provider plan via PATCH /features
    class FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    monkeypatch.setattr("services.api.admin.httpx.post", lambda url, auth, json, timeout: FakeResp(200, {"id": "plan_starter_ml"}))
    created = client.post(
        "/api/v1/admin/plans/provider/razorpay",
        json={
            "slug": "starter",
            "name": "Starter",
            "amount": 499,
            "currency": "INR",
            "bots": 2,
            "documents": 25,
            "tokens": 1000000,
            "features": ["workflows", "analytics"],
        },
    )
    assert created.status_code == 201
    assert "multilingual" not in created.json()["plan"]["features"]

    toggled = client.patch("/api/v1/admin/plans/starter/features", json={"features": ["workflows", "analytics", "multilingual"]})
    assert toggled.status_code == 200
    assert "multilingual" in toggled.json()["plan"]["features"]

    public_plans = client.get("/api/v1/billing/plans").json()["plans"]
    starter_pub = next(p for p in public_plans if p["slug"] == "starter")
    assert "multilingual" in starter_pub["features"]

    # 4. Custom plan without multilingual disables it at runtime even if bot config had enabled=True
    cp_res = client.put(
        f"/api/v1/admin/users/{me['id']}/custom-plan",
        json={
            "name": "English Only Custom",
            "amount": 999,
            "currency": "INR",
            "bots": 5,
            "documents": 20,
            "tokens": 1000000,
            "integrations": [],
            "features": ["workflows"],
        },
    )
    assert cp_res.status_code == 200
    with Session() as db:
        u = db.get(User, me["id"])
        u.plan = "custom"
        cp = db.query(CustomPlan).filter_by(user_id=me["id"]).first()
        cp.status = "active"
        db.commit()

    owner.patch(f"/api/v1/bots/{bot['id']}", json={"published": True})
    pub_cfg = client.get(f"/api/v1/public/bots/{bot['slug']}").json()["widget_config"]
    assert pub_cfg["language_config"]["enabled"] is False


def test_multilingual_manglish_and_all_languages_end_to_end_chat(owner, monkeypatch):
    with Session() as db:
        u = db.query(User).filter_by(email="owner@example.com").first()
        u.plan = "pro"
        db.commit()

    bot = owner.post("/api/v1/bots", json={"name": "Adarsh Helper", "description": "Answers questions about Adarsh and pricing."}).json()
    doc_res = owner.post(
        f"/api/v1/bots/{bot['id']}/documents",
        json={
            "name": "Founder Bio",
            "content": "Adarsh is the founder and lead AI architect of Northstar Platform. Starter plan costs 499 INR per month.",
        },
    )
    assert doc_res.status_code == 202
    with Session() as db:
        doc = db.query(Document).filter_by(bot_id=bot["id"]).first()
        doc_id = doc.id
    # Ensure indexed synchronously
    asyncio.run(ingest(doc_id))

    enable_res = owner.patch(
        f"/api/v1/bots/{bot['id']}",
        json={
            "published": True,
            "widget_config": {
                **bot["widget_config"],
                "language_config": {
                    "enabled": True,
                    "languages": ["en", "hi", "bn", "te", "ta", "ur", "ml", "kn"],
                    "allow_romanized": True,
                    "romanized_reply_mode": "match",
                },
            },
        },
    )
    assert enable_res.status_code == 200

    # 1. Manglish ("aaran Adarsh") AND native Malayalam ("ആരാണ് ആദർശ്") both retrieve Adarsh doc offline!
    r_native_ml = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "ആരാണ് ആദർശ്", "visitor_id": "visitor_ml_native1"},
    )
    assert r_native_ml.status_code == 200
    ml_native_frames = _sse_frames(r_native_ml)
    ml_native_ans = "".join(p["text"] for k, p in ml_native_frames if k == "token")
    assert dict(ml_native_frames)["meta"]["detected_language"] == "ml"
    assert dict(ml_native_frames)["done"]["abstained"] is False
    assert "Adarsh" in ml_native_ans

    r_manglish = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "aaran Adarsh", "visitor_id": "visitor_ml_12345"},
    )
    assert r_manglish.status_code == 200
    frames = _sse_frames(r_manglish)
    meta = dict(frames)["meta"]
    done = dict(frames)["done"]
    answer_text = "".join(p["text"] for k, p in frames if k == "token")
    assert meta["detected_language"] == "ml"
    assert meta["reply_script"] == "romanized"
    assert done["abstained"] is False
    assert "Adarsh" in answer_text

    # 2. Urdu native RTL identity question returns Urdu RTL reply
    r_urdu = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "آپ کون ہیں؟", "visitor_id": "visitor_ur_12345"},
    )
    assert r_urdu.status_code == 200
    ur_frames = _sse_frames(r_urdu)
    ur_meta = dict(ur_frames)["meta"]
    ur_ans = "".join(p["text"] for k, p in ur_frames if k == "token")
    assert ur_meta["detected_language"] == "ur"
    assert ur_meta["is_rtl"] is True
    assert "Adarsh Helper" in ur_ans

    # 3. Unknown question in Tamil returns Tamil abstention (not English)
    r_tamil = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "மார்ஸ் கிரகத்தில் வானிலை எப்படி உள்ளது?", "visitor_id": "visitor_ta_12345"},
    )
    assert r_tamil.status_code == 200
    ta_frames = _sse_frames(r_tamil)
    ta_ans = "".join(p["text"] for k, p in ta_frames if k == "token")
    assert dict(ta_frames)["done"]["abstained"] is True
    assert "பதில் தெரியவில்லை" in ta_ans

    # 4. Cross-lingual live answer with mocked OpenAI does NOT trigger false hallucination flag
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-offline")

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            class Resp:
                status_code = 200

                def raise_for_status(self):
                    pass

                def json(self):
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "language": "ml",
                                            "script_style": "romanized",
                                            "english_query": "Who is Adarsh?",
                                            "native_query": "ആരാണ് ആദർശ്?",
                                            "intent": "knowledge_query",
                                        }
                                    )
                                }
                            }
                        ]
                    }

            return Resp()

        def stream(self, method, url, **kwargs):
            class StreamResp:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return False

                def raise_for_status(self):
                    pass

                async def aiter_lines(self):
                    chunk = {
                        "model": "gpt-4o-mini",
                        "choices": [{"delta": {"content": "Adarsh Northstar Platform-inte founder aanu [1]."}}],
                    }
                    yield "data: " + json.dumps(chunk)
                    usage = {"model": "gpt-4o-mini", "usage": {"prompt_tokens": 20, "completion_tokens": 12, "total_tokens": 32}}
                    yield "data: " + json.dumps(usage)
                    yield "data: [DONE]"

            return StreamResp()

    monkeypatch.setattr(multilingual.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(rag.httpx, "AsyncClient", FakeAsyncClient)

    r_live = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "aaran Adarsh", "visitor_id": "visitor_ml_live1"},
    )
    assert r_live.status_code == 200
    live_frames = _sse_frames(r_live)
    live_ans = "".join(p["text"] for k, p in live_frames if k == "token")
    assert "founder aanu [1]" in live_ans

    with Session() as db:
        flags = db.query(Flag).filter_by(bot_id=bot["id"], reason="possible_hallucination").all()
        assert len(flags) == 0


def test_language_switch_and_greetings_across_all_languages(owner, monkeypatch):
    with Session() as db:
        u = db.query(User).filter_by(email="owner@example.com").first()
        u.plan = "pro"
        db.commit()

    bot = owner.post("/api/v1/bots", json={"name": "Northstar Concierge"}).json()
    owner.post(
        f"/api/v1/bots/{bot['id']}/documents",
        json={"name": "Bio", "content": "Adarsh is the founder of Northstar and builds AI chatbots."},
    )
    with Session() as db:
        doc = db.query(Document).filter_by(bot_id=bot["id"]).first()
        doc_id = doc.id
    asyncio.run(ingest(doc_id))

    owner.patch(
        f"/api/v1/bots/{bot['id']}",
        json={
            "published": True,
            "widget_config": {
                **bot["widget_config"],
                "language_config": {
                    "enabled": True,
                    "languages": ["en", "hi", "bn", "te", "ta", "ur", "ml", "kn"],
                    "allow_romanized": True,
                    "romanized_reply_mode": "match",
                },
            },
        },
    )

    # 1. Greeting ("namaskaram") replies warmly in Malayalam without abstaining
    greet = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "namaskaram", "visitor_id": "visitor_switch_1"},
    )
    assert greet.status_code == 200
    g_frames = _sse_frames(greet)
    g_ans = "".join(p["text"] for k, p in g_frames if k == "token")
    assert dict(g_frames)["done"]["abstained"] is False
    assert "Northstar Concierge" in g_ans

    # 2. First turn asks language switch with no topic yet -> prompts in Malayalam (never "I don't know")
    fresh_switch = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "malayalathil parayu", "visitor_id": "visitor_switch_fresh"},
    )
    assert fresh_switch.status_code == 200
    fs_frames = _sse_frames(fresh_switch)
    fs_ans = "".join(p["text"] for k, p in fs_frames if k == "token")
    assert dict(fs_frames)["done"]["abstained"] is False
    assert "തീർച്ചയായും" in fs_ans

    # 3. Ask in English/Manglish, then follow up with "malayalathil parayu" -> reuses topic & does NOT abstain!
    turn1 = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "Who is Adarsh?", "visitor_id": "visitor_switch_2"},
    )
    assert turn1.status_code == 200
    t1_frames = _sse_frames(turn1)
    conv_id = dict(t1_frames)["meta"]["conversation_id"]
    assert dict(t1_frames)["done"]["abstained"] is False

    turn2 = owner.post(
        f"/api/v1/chat/{bot['public_key']}",
        json={"message": "malayalathil parayu", "visitor_id": "visitor_switch_2", "conversation_id": conv_id},
    )
    assert turn2.status_code == 200
    t2_frames = _sse_frames(turn2)
    t2_meta = dict(t2_frames)["meta"]
    t2_ans = "".join(p["text"] for k, p in t2_frames if k == "token")
    assert t2_meta["reply_language"] == "ml"
    assert t2_meta["reply_script"] == "native"
    assert dict(t2_frames)["done"]["abstained"] is False
    assert "Adarsh" in t2_ans

    # 4. Verify language switch detector works for all 7 languages + English
    for phrase, expected_lang in (
        ("hindi mein batao", "hi"),
        ("bangla te bolun", "bn"),
        ("telugu lo cheppandi", "te"),
        ("tamil la sollunga", "ta"),
        ("urdu mein bataiye", "ur"),
        ("kannada dalli heli", "kn"),
        ("in english please", "en"),
    ):
        lang, _script, sw_only = multilingual.detect_language_switch_request(phrase)
        assert lang == expected_lang and sw_only is True

