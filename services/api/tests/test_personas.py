import json
import pytest
from services.api.database import Session, User


@pytest.fixture(autouse=True)
def local_offline_env(monkeypatch):
    for key in ('OPENAI_API_KEY', 'COHERE_API_KEY', 'ANTHROPIC_API_KEY', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY', 'S3_BUCKET'):
        monkeypatch.delenv(key, raising=False)


def sse_events(response):
    return [(frame.split('\n')[0][7:], json.loads(frame.split('data: ')[1])) for frame in response.text.strip().split('\n\n') if frame.strip()]


def test_list_and_provision_all_six_personas(owner):
    catalog = owner.get('/api/v1/personas')
    assert catalog.status_code == 200
    ids = [p['id'] for p in catalog.json()['personas']]
    assert ids == ['shop', 'ecommerce', 'product', 'company', 'individual', 'educator']

    # Provision company persona on Free plan.
    res = owner.post('/api/v1/bots/from-persona', json={'persona_id': 'company', 'name': 'Northstar Agency'})
    assert res.status_code == 201, res.text
    bot = res.json()
    assert bot['name'] == 'Northstar Agency'
    assert bot['documents'] == 1
    assert bot['widget_config']['chat_template_id'] == 'sales-assistant'
    assert bot['widget_config']['persona']['persona_id'] == 'company'
    assert len(bot['widget_config']['persona']['starter_prompts']) == 3

    wf = owner.get(f"/api/v1/bots/{bot['id']}/workflow").json()
    assert wf['enabled'] is True
    assert any(n['type'] == 'capture' for n in wf['graph']['nodes'])

    # Second bot hits Free plan 1-agent limit.
    second = owner.post('/api/v1/bots/from-persona', json={'persona_id': 'shop'})
    assert second.status_code == 403

    # Upgrade to Pro to verify remaining personas can also be provisioned cleanly.
    with Session() as db:
        user = db.query(User).filter_by(email='owner@example.com').first()
        user.plan = 'pro'
        db.commit()

    for pid in ('shop', 'ecommerce', 'product', 'individual', 'educator'):
        created = owner.post('/api/v1/bots/from-persona', json={'persona_id': pid})
        assert created.status_code == 201, created.text
        data = created.json()
        assert data['widget_config']['persona']['persona_id'] == pid
        assert data['documents'] == 1


def test_persona_widget_config_sanitization(owner):
    res = owner.post('/api/v1/bots/from-persona', json={'persona_id': 'ecommerce'})
    assert res.status_code == 201
    bot = res.json()

    patch = owner.patch(
        f"/api/v1/bots/{bot['id']}",
        json={
            'widget_config': {
                **bot['widget_config'],
                'persona': {
                    'persona_id': 'ecommerce',
                    'whatsapp_number': '+91 98765-43210;drop',
                    'proactive_nudge': True,
                    'proactive_message': 'Welcome! Need help?',
                    'showcase_cards': [
                        {'title': 'Glow Serum', 'price': '$34', 'badge': 'Top', 'url': 'javascript:alert(1)'},
                        {'title': 'Night Cream', 'price': '$28', 'badge': 'New', 'url': 'https://store.example.com/cream'},
                    ],
                    'portfolio_card': {
                        'enabled': True,
                        'headline': 'Ask my resume',
                        'skills': ['Python', 'FastAPI'],
                        'cta_url': 'javascript:evil()',
                    },
                },
            }
        },
    )
    assert patch.status_code == 200
    persona = patch.json()['widget_config']['persona']
    assert persona['whatsapp_number'] == '+91 98765-43210'
    assert persona['showcase_cards'][0]['url'] == ''
    assert persona['showcase_cards'][1]['url'] == 'https://store.example.com/cream'
    assert persona['portfolio_card']['cta_url'] == ''


def test_openapi_importer_and_ssrf_rejection(owner, bot):
    bad = owner.post(f"/api/v1/bots/{bot['id']}/workflow/import-openapi", json={'spec_url': 'http://127.0.0.1/openapi.json'})
    assert bad.status_code == 422

    spec = {
        'openapi': '3.0.0',
        'servers': [{'url': 'https://api.example.com/v1'}],
        'paths': {
            '/orders/{order_id}': {
                'get': {
                    'summary': 'Lookup order status',
                    'parameters': [{'name': 'include_items', 'in': 'query'}],
                }
            },
            '/leads': {
                'post': {
                    'summary': 'Create CRM lead',
                    'requestBody': {
                        'content': {
                            'application/json': {
                                'schema': {'properties': {'email': {'type': 'string'}, 'name': {'type': 'string'}}}
                            }
                        }
                    },
                }
            },
        },
    }
    ok = owner.post(f"/api/v1/bots/{bot['id']}/workflow/import-openapi", json={'spec_json': json.dumps(spec)})
    assert ok.status_code == 200
    endpoints = ok.json()['endpoints']
    assert len(endpoints) == 2
    assert endpoints[0]['method'] == 'GET'
    assert endpoints[0]['url'] == 'https://api.example.com/v1/orders/{{order_id}}?include_items={{include_items}}'
    assert endpoints[1]['method'] == 'POST'
    assert endpoints[1]['body'] == {'email': '{{email}}', 'name': '{{name}}'}


def test_lead_capture_inbox_roi_summary_and_page_context(owner):
    created = owner.post('/api/v1/bots/from-persona', json={'persona_id': 'company', 'name': 'Acme Consulting'})
    assert created.status_code == 201
    bot = created.json()
    key = bot['public_key']

    # Start lead capture flow + pass page_context.
    r1 = owner.post(
        f'/api/v1/chat/{key}',
        json={'message': 'I want a quote', 'visitor_id': 'vis-lead-001', 'page_context': {'page': '/pricing', 'plan': 'growth'}},
    )
    assert r1.status_code == 200
    ev1 = sse_events(r1)
    conv_id = ev1[0][1]['conversation_id']
    assert 'name' in ''.join(d['text'] for k, d in ev1 if k == 'token').lower()

    r2 = owner.post(f'/api/v1/chat/{key}', json={'message': 'Aarav', 'visitor_id': 'vis-lead-001', 'conversation_id': conv_id})
    assert r2.status_code == 200
    r3 = owner.post(f'/api/v1/chat/{key}', json={'message': 'aarav@acme.example', 'visitor_id': 'vis-lead-001', 'conversation_id': conv_id})
    assert r3.status_code == 200
    r4 = owner.post(f'/api/v1/chat/{key}', json={'message': 'Need an AI support bot', 'visitor_id': 'vis-lead-001', 'conversation_id': conv_id})
    assert r4.status_code == 200
    final_answer = ''.join(d['text'] for k, d in sse_events(r4) if k == 'token')
    assert 'Aarav' in final_answer and 'aarav@acme.example' in final_answer

    leads = owner.get(f"/api/v1/bots/{bot['id']}/leads")
    assert leads.status_code == 200
    assert leads.json()['total'] == 1
    lead = leads.json()['items'][0]
    assert lead['name'] == 'Aarav'
    assert lead['email'] == 'aarav@acme.example'
    assert lead['fields']['page'] == '/pricing'
    assert lead['fields']['user_plan'] == 'growth'

    roi = owner.get(f"/api/v1/bots/{bot['id']}/roi-summary")
    assert roi.status_code == 200
    roi_data = roi.json()
    assert roi_data['leads_captured'] == 1
    assert roi_data['conversations'] == 1
    assert roi_data['estimated_hours_saved'] > 0


def test_persona_with_custom_url_skips_dummy_cards_and_derives_brand(owner, monkeypatch):
    async def fake_fetch_url(url: str) -> str:
        assert url == 'https://www.femisafe.in/'
        return (
            '# Period Care & Hygiene\n'
            'Femisafe offers biodegradable menstrual cups, organic sanitary pads, and intimate washes.\n'
            'Free shipping is available on orders above Rs 499 across India.'
        )

    monkeypatch.setattr('services.api.ingestion.fetch_url', fake_fetch_url)
    res = owner.post('/api/v1/bots/from-persona', json={'persona_id': 'ecommerce', 'source_url': 'https://www.femisafe.in/'})
    assert res.status_code == 201, res.text
    bot = res.json()
    assert bot['name'] == 'Femisafe Assistant'
    assert bot['widget_config']['persona']['showcase_cards'] == []
    docs = owner.get(f"/api/v1/bots/{bot['id']}/documents").json()
    assert docs[0]['status'] == 'READY'
    assert docs[0]['name'] == 'www.femisafe.in'


def test_ecommerce_product_image_sanitization_and_html_extraction(owner, monkeypatch):
    from services.api.ingestion import extract_products_from_html
    from services.api.personas import normalize_persona_config

    sample_html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Product",
          "name": "Organic Cotton Pads Pack",
          "image": ["//cdn.femisafe.example/pads.jpg"],
          "description": "Soft biodegradable pads with rash-free top sheet.",
          "url": "/products/organic-pads",
          "offers": {"@type": "Offer", "price": "299.00", "priceCurrency": "INR", "availability": "https://schema.org/InStock"}
        }
        </script>
      </head>
      <body><h1>Femisafe Store</h1><p>Natural hygiene products.</p></body>
    </html>
    """
    extracted = extract_products_from_html(sample_html, 'https://www.femisafe.example/')
    assert len(extracted) == 1
    assert extracted[0]['title'] == 'Organic Cotton Pads Pack'
    assert extracted[0]['price'] == '₹299'
    assert extracted[0]['image_url'] == 'https://cdn.femisafe.example/pads.jpg'
    assert extracted[0]['url'] == 'https://www.femisafe.example/products/organic-pads'
    assert extracted[0]['badge'] == 'Popular'

    cleaned = normalize_persona_config({
        'persona_id': 'ecommerce',
        'showcase_cards': [
            {**extracted[0]},
            {'title': 'Bad Image Card', 'price': '$10', 'image_url': 'javascript:alert(1)', 'url': 'https://ok.example/item'},
        ],
    })
    assert cleaned['showcase_cards'][0]['image_url'] == 'https://cdn.femisafe.example/pads.jpg'
    assert cleaned['showcase_cards'][1]['image_url'] == ''

    async def fake_fetch_bundle(url: str, *, include_products: bool = False):
        assert include_products is True
        return ('Femisafe store essentials\nExtracted Product Catalog:\n- Organic Cotton Pads Pack (₹299)', extracted)

    monkeypatch.setattr('services.api.ingestion.fetch_url_with_products', fake_fetch_bundle)
    res = owner.post('/api/v1/bots/from-persona', json={'persona_id': 'ecommerce', 'source_url': 'https://www.femisafe.example/'})
    assert res.status_code == 201, res.text
    bot_data = owner.get(f"/api/v1/bots/{res.json()['id']}").json()
    cards = bot_data['widget_config']['persona']['showcase_cards']
    assert len(cards) == 1
    assert cards[0]['image_url'] == 'https://cdn.femisafe.example/pads.jpg'


def test_clean_html_extraction_and_role_aware_starter_questions():
    from services.api.ingestion import _html_to_text, clean_extracted_text
    from services.api.sandbox import extract_starter_questions

    messy_html = """
    <html>
      <head>
        <title>Adarsh — Full-Stack & AI Engineer</title>
        <meta name="description" content="Portfolio showcasing open source AI tools and consulting work." />
        <style>.hidden{display:none}</style>
      </head>
      <body>
        <svg><text>IgnoredIconText</text></svg>
        <section>
          <h1>Featured Projects</h1>
          <div><span>Available</span><span>for</span><span>select</span><span>consulting</span><span>work.</span>
          <a href="#contact">Got</a><button>something</button><span>worth</span><span>building?</span></div>
          <p>Built open source retrieval pipelines and billing APIs.</p>
        </section>
      </body>
    </html>
    """
    extracted = _html_to_text(messy_html)
    assert 'IgnoredIconText' not in extracted
    assert 'Available for select consulting work.' in extracted
    assert 'Got something worth building?' in extracted
    assert '# Adarsh — Full-Stack & AI Engineer' in extracted

    # Glued tokens and non-shop "open" words must not leak into Individual starter questions.
    garbled = (
        "Availableforselectconsultingwork&high-impactprojects.Gotsomethingworthbuilding?\n"
        "Open source projects built with Python and FastAPI.\n"
        "Experienced full-stack engineer."
    )
    prompts = extract_starter_questions(garbled, 'individual')
    assert len(prompts) == 3
    assert all('Availableforselect' not in p for p in prompts)
    assert all('timings and how do I book' not in p for p in prompts)
    assert 'What is your background and work experience?' in prompts

    cleaned_file_text = clean_extracted_text("High-\nimpact\u200b work\r\nHeader\nHeader\n\n\nNext line.")
    assert cleaned_file_text == "Highimpact work\nHeader\n\nNext line."
