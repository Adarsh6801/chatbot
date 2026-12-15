import asyncio
import json
from urllib.parse import parse_qs, urlparse
import pytest

from services.api import crawler
from services.api.database import CatalogProduct, CustomPlan, Document, Session, User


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


def test_ssrf_redirect_blocked(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        ip = "127.0.0.1" if ("127.0.0.1" in host or "localhost" in host or "internal" in host) else "93.184.216.34"
        return [(2, 1, 6, "", (ip, int(port or 443)))]

    monkeypatch.setattr(crawler.socket, "getaddrinfo", fake_getaddrinfo)

    class FakeStreamResp:
        def __init__(self, status_code, headers):
            self.status_code = status_code
            self.headers = headers

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def raise_for_status(self):
            pass

        async def aiter_bytes(self):
            if False:
                yield b""

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, target, **kwargs):
            return FakeStreamResp(302, {"location": "http://127.0.0.1/secret"})

    monkeypatch.setattr(crawler.httpx, "AsyncClient", FakeAsyncClient)

    with pytest.raises(ValueError, match="not allowed"):
        asyncio.run(crawler.fetch_public_bytes_safe("https://public.example.com/start"))


def test_multipage_crawl_respects_plan_limits_and_product_gating(owner, monkeypatch):
    async def fake_validate(url: str):
        p = urlparse(url)
        return p.hostname or "shop.example.com", url, p.port or 443, p.scheme

    monkeypatch.setattr(crawler, "_validate_public_host", fake_validate)

    all_shopify_products = [
        {
            "id": i,
            "title": f"Product #{i}",
            "handle": f"product-{i}",
            "product_type": "Shoes",
            "vendor": "Acme",
            "body_html": f"<p>Comfortable shoe #{i}</p>",
            "variants": [
                {"title": "Default", "price": str(1000 + i * 50), "available": True}
            ],
            "images": [{"src": f"https://cdn.example.com/p{i}.jpg"}],
        }
        for i in range(1, 20)
    ]

    pages = {
        "https://shop.example.com/": (
            "<html><head><title>Example Shop</title></head><body>"
            "<h1>Welcome to Example Shop</h1>"
            "<a href='/about'>About</a><a href='/faq'>FAQ</a>"
            "<a href='/shipping'>Shipping</a><a href='/returns'>Returns</a>"
            "<a href='/contact'>Contact</a><a href='/blog'>Blog</a>"
            "<a href='/careers'>Careers</a>"
            "</body></html>",
            "text/html",
        ),
        "https://shop.example.com/robots.txt": ("Sitemap: https://shop.example.com/sitemap.xml\n", "text/plain"),
        "https://shop.example.com/sitemap.xml": (
            "<?xml version='1.0' encoding='UTF-8'?>"
            "<urlset>"
            "<url><loc>https://shop.example.com/</loc></url>"
            "<url><loc>https://shop.example.com/about</loc></url>"
            "<url><loc>https://shop.example.com/faq</loc></url>"
            "<url><loc>https://shop.example.com/shipping</loc></url>"
            "<url><loc>https://shop.example.com/returns</loc></url>"
            "<url><loc>https://shop.example.com/contact</loc></url>"
            "<url><loc>https://shop.example.com/blog</loc></url>"
            "</urlset>",
            "application/xml",
        ),
    }
    for slug in ("about", "faq", "shipping", "returns", "contact", "blog", "careers"):
        pages[f"https://shop.example.com/{slug}"] = (
            f"<html><head><title>{slug.title()}</title></head><body><h1>{slug.title()} page</h1><p>Detailed {slug} policy text for customers.</p></body></html>",
            "text/html",
        )

    async def fake_fetch(url: str, allowed_types=("text/html", "text/plain"), *, max_redirects: int = 5, timeout: float = 20.0):
        clean = url.split("#")[0]
        parsed = urlparse(clean)
        if parsed.path == "/products.json":
            qs = parse_qs(parsed.query)
            limit = int((qs.get("limit") or ["250"])[0])
            page = int((qs.get("page") or ["1"])[0])
            start = (page - 1) * limit
            payload = {"products": all_shopify_products[start : start + limit]}
            return json.dumps(payload).encode("utf-8"), "application/json", clean
        if parsed.path == "/collections.json":
            return json.dumps({"collections": [{"handle": "all-shoes", "title": "All Shoes"}]}).encode("utf-8"), "application/json", clean
        if clean not in pages:
            raise ValueError(f"Not found: {clean}")
        body, ctype = pages[clean]
        return body.encode("utf-8"), ctype, clean

    monkeypatch.setattr(crawler, "fetch_public_bytes_safe", fake_fetch)

    # 1. Free plan user creates an E-commerce persona agent -> capped at Free defaults (5 pages, 10 products)
    ecom_res = owner.post(
        "/api/v1/bots/from-persona",
        json={
            "persona_id": "ecommerce",
            "name": "Free Store Bot",
            "source_url": "https://shop.example.com/",
            "crawl_site": True,
        },
    )
    assert ecom_res.status_code == 201, ecom_res.text
    ecom_bot = ecom_res.json()

    # Check preview endpoint respects Free plan caps
    prev_res = owner.post("/api/v1/crawl/preview", json={"url": "https://shop.example.com/", "map_products": True})
    assert prev_res.status_code == 200, prev_res.text
    preview = prev_res.json()
    assert preview["platform"] == "shopify"
    assert preview["will_crawl_pages"] <= 5
    assert preview["will_map_products"] <= 10

    with Session() as db:
        url_doc = db.query(Document).filter_by(bot_id=ecom_bot["id"], source_type="url").first()
        assert url_doc is not None
        assert url_doc.crawl_meta["map_products"] is True
        doc_id = url_doc.id

    with Session() as db:
        doc = db.get(Document, doc_id)
        assert doc.status == "READY"
        assert 1 < doc.crawl_meta["pages_crawled"] <= 5
        assert doc.crawl_meta["products_mapped"] == 10
        assert db.query(CatalogProduct).filter_by(bot_id=ecom_bot["id"]).count() == 10

    # Mapped products API returns Free-capped catalog
    prods_res = owner.get(f"/api/v1/bots/{ecom_bot['id']}/products")
    assert prods_res.status_code == 200
    assert prods_res.json()["total"] == 10

    # 2. Upgrade user to Pro plan and create a Company persona (non-ecommerce):
    # Should crawl full multi-page site (up to Pro crawl_pages > 5) WITHOUT mapping products!
    with Session() as db:
        u = db.query(User).filter_by(email="owner@example.com").first()
        u.plan = "pro"
        db.commit()

    co_res = owner.post(
        "/api/v1/bots/from-persona",
        json={
            "persona_id": "company",
            "name": "Pro Company Bot",
            "source_url": "https://shop.example.com/",
            "crawl_site": True,
        },
    )
    assert co_res.status_code == 201, co_res.text
    co_bot = co_res.json()

    with Session() as db:
        co_doc = db.query(Document).filter_by(bot_id=co_bot["id"], source_type="url").first()
        assert co_doc is not None
        assert co_doc.crawl_meta["map_products"] is False
        co_doc_id = co_doc.id

    with Session() as db:
        doc = db.get(Document, co_doc_id)
        assert doc.status == "READY"
        assert doc.crawl_meta["pages_crawled"] > 5
        assert doc.crawl_meta["products_mapped"] == 0
        assert db.query(CatalogProduct).filter_by(bot_id=co_bot["id"]).count() == 0

    # Re-sync endpoint re-queues URL doc
    resync_res = owner.post(f"/api/v1/bots/{ecom_bot['id']}/documents/{doc_id}/resync")
    assert resync_res.status_code == 202
    assert resync_res.json()["status"] == "PENDING"


def test_csv_json_product_feed_import_and_admin_crawl_limits(owner, client, monkeypatch):
    me = owner.get("/api/v1/auth/me").json()
    monkeypatch.setenv("ADMIN_USER_ID", me["id"])
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_secret")

    # Admin updates Free plan crawl limits
    free_upd = client.put(
        "/api/v1/admin/plans/free",
        json={
            "name": "Free",
            "active": True,
            "bots": 1,
            "documents": 10,
            "tokens": 100000,
            "crawl_pages": 7,
            "catalog_products": 12,
            "integrations": [],
        },
    )
    assert free_upd.status_code == 200, free_upd.text
    assert free_upd.json()["plan"]["crawl_pages"] == 7
    assert free_upd.json()["plan"]["catalog_products"] == 12

    # Admin configures custom Razorpay plan with custom crawl_pages & catalog_products
    class FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    monkeypatch.setattr(
        "services.api.admin.httpx.post",
        lambda url, auth, json, timeout: FakeResp(200, {"id": "plan_custom_crawl"}),
    )

    cp_res = client.put(
        f"/api/v1/admin/users/{me['id']}/custom-plan",
        json={
            "name": "Enterprise Crawl",
            "amount": 4999,
            "currency": "INR",
            "interval": "month",
            "interval_count": 1,
            "bots": 20,
            "documents": 200,
            "tokens": 10000000,
            "crawl_pages": 400,
            "catalog_products": 3,
            "integrations": ["telegram", "slack", "whatsapp"],
            "features": ["workflows", "api_keys"],
        },
    )
    assert cp_res.status_code == 200, cp_res.text
    assert cp_res.json()["custom_plan"]["crawl_pages"] == 400
    assert cp_res.json()["custom_plan"]["catalog_products"] == 3

    # Activate custom plan for owner
    with Session() as db:
        u = db.get(User, me["id"])
        u.plan = "custom"
        cp = db.query(CustomPlan).filter_by(user_id=me["id"]).first()
        cp.status = "active"
        db.commit()

    usage = owner.get("/api/v1/account/usage").json()
    assert usage["limits"]["crawl_pages"] == 400
    assert usage["limits"]["catalog_products"] == 3

    # Create ecommerce bot and import 5 CSV products -> capped to custom catalog_products=3
    bot = owner.post("/api/v1/bots/from-persona", json={"persona_id": "ecommerce"}).json()
    csv_data = (
        "title,price,currency,url,category,stock\n"
        "Alpha Jacket,2499,INR,https://store.example/alpha,Apparel,in_stock\n"
        "Beta Sneaker,3999,INR,https://store.example/beta,Shoes,in_stock\n"
        "Gamma Cap,799,INR,https://store.example/gamma,Accessories,in_stock\n"
        "Delta Socks,299,INR,https://store.example/delta,Accessories,in_stock\n"
        "Epsilon Bag,4999,INR,https://store.example/epsilon,Bags,in_stock\n"
    )
    imp = owner.post(
        f"/api/v1/bots/{bot['id']}/products/import",
        json={"format": "csv", "content": csv_data},
    )
    assert imp.status_code == 201, imp.text
    assert imp.json()["products_imported"] == 3
    assert imp.json()["limit"] == 3

    # Search mapped products
    search_res = owner.get(f"/api/v1/bots/{bot['id']}/products?q=Beta")
    assert search_res.status_code == 200
    assert len(search_res.json()["items"]) == 1
    assert search_res.json()["items"][0]["title"] == "Beta Sneaker"


def test_crawler_prefers_ipv4_retries_403_and_preserves_text_after_hidden_void_tags(owner, monkeypatch):
    from services.api import ingestion

    # 1. Void tags with `hidden` attribute and nested hidden containers must not truncate page content
    html_sample = (
        "<html><head><title>Storefront</title></head><body>"
        "<form><input type='hidden' hidden name='csrf' value='abc'></form>"
        "<div hidden><div>Secret banner</div></div>"
        "<h1>Welcome to Storefront</h1>"
        "<p>We sell handcrafted leather bags with free shipping across India.</p>"
        "</body></html>"
    )
    extracted = ingestion._html_to_text(html_sample)
    assert "Secret banner" not in extracted
    assert "Welcome to Storefront" in extracted
    assert "handcrafted leather bags" in extracted

    # 2. DNS returning IPv6 first should prioritize IPv4, and 403 to bot UA should retry with browser UA
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [
            (10, 1, 6, "", ("2606:4700:4700::1111", int(port or 443), 0, 0)),
            (2, 1, 6, "", ("104.21.10.20", int(port or 443))),
        ]

    monkeypatch.setattr(crawler.socket, "getaddrinfo", fake_getaddrinfo)
    seen_requests = []

    class FakeStreamResp:
        def __init__(self, status_code, headers, body=b""):
            self.status_code = status_code
            self.headers = headers
            self._body = body

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def raise_for_status(self):
            if self.status_code >= 400:
                raise crawler.httpx.HTTPStatusError("err", request=None, response=None)

        async def aiter_bytes(self):
            if self._body:
                yield self._body

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, target, headers=None, **kwargs):
            ua = (headers or {}).get("User-Agent", "")
            seen_requests.append((target, ua))
            if ua.startswith("AgentForge/"):
                return FakeStreamResp(403, {"content-type": "text/html"})
            return FakeStreamResp(200, {"content-type": "text/html; charset=utf-8"}, html_sample.encode("utf-8"))

    monkeypatch.setattr(crawler.httpx, "AsyncClient", FakeAsyncClient)

    res = owner.post(
        "/api/v1/bots/from-persona",
        json={
            "persona_id": "company",
            "name": "Leather Shop Bot",
            "source_url": "https://leather.example.com/",
            "crawl_site": False,
        },
    )
    assert res.status_code == 201, res.text
    bot_id = res.json()["id"]

    # First request used IPv4 (not IPv6) and retried with browser UA after 403
    assert seen_requests[0][0].startswith("https://104.21.10.20/")
    assert seen_requests[0][1].startswith("AgentForge/")
    assert seen_requests[1][0].startswith("https://104.21.10.20/")
    assert "Mozilla/5.0" in seen_requests[1][1]

    with Session() as db:
        doc = db.query(Document).filter_by(bot_id=bot_id, source_type="url").first()
        assert doc is not None
        assert doc.status == "READY"
        assert doc.chunk_count >= 1
        assert "handcrafted leather bags" in doc.content


def test_crawler_surfaces_clear_http_error_on_blocked_url(owner, monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(2, 1, 6, "", ("93.184.216.34", int(port or 443)))]

    monkeypatch.setattr(crawler.socket, "getaddrinfo", fake_getaddrinfo)

    class FakeStreamResp:
        def __init__(self):
            self.status_code = 403
            self.headers = {"content-type": "text/html"}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aiter_bytes(self):
            if False:
                yield b""

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, target, **kwargs):
            return FakeStreamResp()

    monkeypatch.setattr(crawler.httpx, "AsyncClient", FakeAsyncClient)

    res = owner.post(
        "/api/v1/bots/from-persona",
        json={
            "persona_id": "company",
            "name": "Blocked Bot",
            "source_url": "https://blocked.example.com/",
            "crawl_site": False,
        },
    )
    assert res.status_code == 201
    bot_id = res.json()["id"]
    with Session() as db:
        doc = db.query(Document).filter_by(bot_id=bot_id, source_type="url").first()
        assert doc is not None
        assert doc.status == "FAILED"
        assert doc.chunk_count == 0
        assert "HTTP 403" in (doc.error or "")


def test_crawler_handles_huge_pages_nul_bytes_and_openai_embedding_batches(owner, monkeypatch):
    from services.api.rag import chunk_text
    from services.api import providers

    # 1. Long unbroken tokens/blocks must be split under 12000 chars so OpenAI embeddings never fail 8192-token limits
    huge_unbroken = "https://cdn.example.com/item?" + ("a=1234567890&" * 1500)
    chunks = chunk_text(huge_unbroken)
    assert len(chunks) >= 2
    assert all(len(c) <= 12000 for c in chunks)

    # 2. Multi-batch OpenAI embeddings respect char/count limits and sanitize NUL bytes
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    batch_sizes = []

    class FakeEmbedResp:
        def __init__(self, count):
            self.status_code = 200
            self._payload = {"data": [{"index": i, "embedding": [0.1] * 256} for i in range(count)]}

        def json(self):
            return self._payload

        def raise_for_status(self):
            pass

    class FakeEmbedClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            inputs = json["input"]
            assert all("\x00" not in item for item in inputs)
            batch_sizes.append(len(inputs))
            return FakeEmbedResp(len(inputs))

    monkeypatch.setattr(providers.httpx, "AsyncClient", FakeEmbedClient)
    vecs = asyncio.run(providers.embeddings(["hello\x00world"] * 40, "openai:text-embedding-3-small"))
    assert len(vecs) == 40
    assert batch_sizes == [32, 8]
