import asyncio
import html
import io
import ipaddress
import json
import re
import socket
import zipfile
import time
from sqlalchemy import update, or_, and_
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree
import httpx
from .database import Bot, CatalogProduct, Session, Document, Chunk, EvalRun, User, now
from .plan_catalog import get_user_plan_limits
from .rag import chunk_text, embed, evaluate, summarize_document_outline

MAX_BYTES = 10 * 1024 * 1024

_SKIP_HTML_TAGS = {'script', 'style', 'noscript', 'svg', 'template', 'iframe'}
_BLOCK_HTML_TAGS = {
    'p', 'br', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'li', 'ul', 'ol', 'section', 'article', 'header', 'footer',
    'aside', 'main', 'blockquote', 'pre', 'tr', 'dt', 'dd', 'hr',
    'figure', 'figcaption',
}
_INLINE_SPACE_TAGS = {
    'span', 'a', 'button', 'label', 'td', 'th',
    'strong', 'b', 'em', 'i', 'small', 'code', 'time',
}
_VOID_HTML_TAGS = {
    'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
    'link', 'meta', 'param', 'source', 'track', 'wbr',
}
_ZERO_WIDTH_RE = re.compile(r'[\x00\u200b\u200c\u200d\ufeff]')


def clean_extracted_text(raw_text: str, *, preserve_layout: bool = False) -> str:
    """Normalize extracted document/web text so chunks and prompts stay clean and readable."""
    text = _ZERO_WIDTH_RE.sub('', raw_text or '').replace('\xa0', ' ')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'([a-z]{2,})-\n([a-z]{2,})', r'\1\2', text)
    lines: list[str] = []
    prev_non_empty = ''
    for raw_line in text.splitlines():
        line = re.sub(r'[ \t]{3,}' if preserve_layout else r'[ \t]+', '  ' if preserve_layout else ' ', raw_line).strip()
        if not preserve_layout:
            line = re.sub(r' +([,.;:!?])', r'\1', line)
            line = re.sub(r'([(\[{]) +', r'\1', line)
        if not line:
            if lines and lines[-1] != '':
                lines.append('')
            continue
        if line == prev_non_empty and len(line) < 90:
            continue
        lines.append(line)
        prev_non_empty = line
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


class TextHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip_stack: list[str] = []
        self._in_title = False
        self.title_parts: list[str] = []
        self.meta_title = ''
        self.meta_description = ''

    def _emit_space(self) -> None:
        if self.parts and not self.parts[-1].endswith((' ', '\n', '\t')):
            self.parts.append(' ')

    def _emit_newline(self) -> None:
        if self.parts and not self.parts[-1].endswith('\n'):
            self.parts.append('\n')

    def handle_starttag(self, tag, attrs):
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or '') for k, v in attrs}
        if tag_l == 'meta':
            mkey = (attr_map.get('name') or attr_map.get('property') or '').lower()
            mval = html.unescape(attr_map.get('content') or '').strip()
            if mval:
                if not self.meta_description and mkey in ('description', 'og:description', 'twitter:description'):
                    self.meta_description = mval
                elif not self.meta_title and mkey in ('og:title', 'twitter:title'):
                    self.meta_title = mval
        if tag_l == 'title':
            self._in_title = True
            return
        if self._skip_stack:
            if tag_l == self._skip_stack[-1] and tag_l not in _VOID_HTML_TAGS:
                self._skip_stack.append(tag_l)
            return
        if (tag_l in _SKIP_HTML_TAGS or 'hidden' in attr_map) and tag_l not in _VOID_HTML_TAGS:
            self._skip_stack.append(tag_l)
            return
        if tag_l in _BLOCK_HTML_TAGS:
            self._emit_newline()
            if tag_l in ('h1', 'h2', 'h3'):
                self.parts.append('#' * int(tag_l[1]) + ' ')
            elif tag_l == 'li':
                self.parts.append('- ')
        elif tag_l in _INLINE_SPACE_TAGS:
            self._emit_space()

    def handle_startendtag(self, tag, attrs):
        tag_l = tag.lower()
        if tag_l in ('br', 'hr') and not self._skip_stack:
            self._emit_newline()

    def handle_endtag(self, tag):
        tag_l = tag.lower()
        if tag_l == 'title':
            self._in_title = False
            return
        if self._skip_stack:
            if tag_l in self._skip_stack:
                idx = len(self._skip_stack) - 1 - self._skip_stack[::-1].index(tag_l)
                del self._skip_stack[idx:]
            return
        if tag_l in _BLOCK_HTML_TAGS:
            self._emit_newline()
        elif tag_l in _INLINE_SPACE_TAGS:
            self._emit_space()

    def handle_data(self, data):
        if self._in_title:
            self.title_parts.append(html.unescape(data))
            return
        if not self._skip_stack:
            self.parts.append(html.unescape(data))


def parse_file(name, raw):
    extension = name.rsplit('.', 1)[-1].lower()
    if len(raw) > MAX_BYTES: raise ValueError('Files must be smaller than 10 MB.')
    if extension in ('txt', 'md'):
        if b'\x00' in raw: raise ValueError('The file is not a text document.')
        return clean_extracted_text(raw.decode('utf-8-sig'))
    if extension == 'pdf':
        if not raw.startswith(b'%PDF-'): raise ValueError('Invalid PDF file signature.')
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        if len(reader.pages) > 300: raise ValueError('PDFs are limited to 300 pages.')
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            text = ''
            try:
                text = page.extract_text(extraction_mode='layout') or ''
            except Exception:
                text = ''
            if not text.strip():
                text = page.extract_text() or ''
            cleaned = clean_extracted_text(text, preserve_layout=True)
            if cleaned:
                pages.append(f'[Page {idx}]\n{cleaned}')
        return '\n\n'.join(pages)
    if extension == 'docx':
        if not raw.startswith(b'PK'): raise ValueError('Invalid DOCX file signature.')
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            if sum(i.file_size for i in infos) > 40 * MAX_BYTES: raise ValueError('Expanded document is too large.')
            xml = archive.read('word/document.xml')
        tree = ElementTree.fromstring(xml)
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        raw_paragraphs = '\n'.join(''.join(t.text or '' for t in p.findall('.//w:t', ns)) for p in tree.findall('.//w:p', ns))
        return clean_extracted_text(raw_paragraphs)
    raise ValueError('Supported formats: PDF, DOCX, TXT, and Markdown.')

async def _fetch_public_bytes(url: str, allowed_types: tuple[str, ...] = ('text/html', 'text/plain')) -> tuple[bytes, str]:
    """Pin public DNS results and follow redirects safely without touching private networks."""
    from .crawler import fetch_public_bytes_safe

    raw, ctype, _ = await fetch_public_bytes_safe(url, allowed_types, max_redirects=5, timeout=20.0)
    return raw, ctype


def _html_to_text(raw_html: str) -> str:
    parser = TextHTML()
    parser.feed(raw_html)
    body = clean_extracted_text(''.join(parser.parts))
    header_bits: list[str] = []
    title = re.sub(r'\s+', ' ', ''.join(parser.title_parts) or parser.meta_title).strip()
    if title and title.lower() not in body[:300].lower():
        header_bits.append(f'# {title}')
    meta_desc = re.sub(r'\s+', ' ', parser.meta_description).strip()
    if meta_desc and meta_desc.lower() not in body[:500].lower():
        header_bits.append(meta_desc)
    if header_bits and body:
        return '\n'.join(header_bits) + '\n\n' + body
    return '\n'.join(header_bits) or body


def _resolve_public_http_url(candidate: str, base_url: str = '') -> str:
    text = str(candidate or '').strip()
    if not text:
        return ''
    if text.startswith('//') and base_url:
        scheme = urlparse(base_url).scheme or 'https'
        text = f'{scheme}:{text}'
    elif base_url and not text.startswith(('http://', 'https://', 'data:', 'javascript:')):
        text = urljoin(base_url, text)
    parsed = urlparse(text)
    if parsed.scheme in ('http', 'https') and parsed.netloc:
        return text[:500]
    return ''


def _format_price_text(raw_price, currency: str = '') -> str:
    if raw_price is None or str(raw_price).strip() == '':
        return ''
    amount_str = str(raw_price).strip()
    try:
        val = float(amount_str)
        amount_str = str(int(val)) if val.is_integer() else f'{val:.2f}'
    except ValueError:
        pass
    symbols = {'USD': '$', 'INR': '₹', 'EUR': '€', 'GBP': '£'}
    cur = str(currency or '').strip().upper()
    if cur in symbols:
        return f'{symbols[cur]}{amount_str}'[:32]
    if cur:
        return f'{cur} {amount_str}'[:32]
    return amount_str[:32]


def _pick_image_value(image_field, base_url: str) -> str:
    if isinstance(image_field, str):
        return _resolve_public_http_url(image_field, base_url)
    if isinstance(image_field, list):
        for entry in image_field:
            found = _pick_image_value(entry, base_url)
            if found:
                return found
    elif isinstance(image_field, dict):
        for key in ('url', 'src', 'contentUrl'):
            if image_field.get(key):
                return _resolve_public_http_url(str(image_field[key]), base_url)
    return ''


def _collect_ld_products(payload, items: list[dict]) -> None:
    if isinstance(payload, list):
        for entry in payload:
            _collect_ld_products(entry, items)
        return
    if not isinstance(payload, dict):
        return
    kind = payload.get('@type')
    kinds = [kind] if isinstance(kind, str) else list(kind or [])
    if any(str(k).lower().endswith('product') for k in kinds):
        items.append(payload)
    for key in ('@graph', 'itemListElement', 'mainEntity', 'item'):
        if key in payload:
            _collect_ld_products(payload[key], items)


def extract_products_from_html(raw_html: str, base_url: str, max_items: int = 4) -> list[dict]:
    """Extract up to `max_items` structured product cards (with image, price, URL) from HTML metadata."""
    products: list[dict] = []
    seen_titles: set[str] = set()

    def push_card(card: dict) -> None:
        title = re.sub(r'\s+', ' ', html.unescape(str(card.get('title') or ''))).strip()[:80]
        if not title or title.lower() in seen_titles or len(products) >= max_items:
            return
        seen_titles.add(title.lower())
        desc_raw = _html_to_text(html.unescape(str(card.get('description') or '')))
        desc = re.sub(r'\s+', ' ', desc_raw).strip()[:140]
        products.append({
            'title': title,
            'price': str(card.get('price') or '').strip()[:32],
            'badge': str(card.get('badge') or '').strip()[:24],
            'description': desc,
            'image_url': _resolve_public_http_url(card.get('image_url') or '', base_url),
            'url': _resolve_public_http_url(card.get('url') or base_url, base_url),
        })

    for match in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        raw_html,
        flags=re.I | re.S,
    ):
        blob = match.group(1).strip()
        if not blob:
            continue
        try:
            data = json.loads(blob)
        except Exception:
            continue
        found: list[dict] = []
        _collect_ld_products(data, found)
        for item in found:
            offers = item.get('offers')
            if isinstance(offers, list) and offers:
                offers = offers[0]
            price_text = ''
            badge_text = 'Featured'
            if isinstance(offers, dict):
                price_val = offers.get('price') or offers.get('lowPrice')
                currency = offers.get('priceCurrency') or ''
                price_text = _format_price_text(price_val, currency)
                avail = str(offers.get('availability') or '')
                if 'OutOfStock' in avail:
                    badge_text = 'Out of stock'
                elif 'InStock' in avail:
                    badge_text = 'Popular'
            push_card({
                'title': item.get('name'),
                'price': price_text,
                'badge': badge_text,
                'description': item.get('description') or '',
                'image_url': _pick_image_value(item.get('image'), base_url),
                'url': item.get('url') or base_url,
            })

    if len(products) < max_items:
        meta: dict[str, str] = {}
        for tag in re.finditer(r'<meta\b([^>]+)>', raw_html, flags=re.I):
            attrs = dict(re.findall(r'([a-zA-Z0-9:_-]+)\s*=\s*["\']([^"\']*)["\']', tag.group(1)))
            key = (attrs.get('property') or attrs.get('name') or '').lower()
            if key and attrs.get('content'):
                meta[key] = html.unescape(attrs['content'])
        is_product_meta = (
            'product' in meta.get('og:type', '').lower()
            or 'product:price:amount' in meta
            or 'og:price:amount' in meta
        )
        if is_product_meta and meta.get('og:title'):
            price_val = meta.get('product:price:amount') or meta.get('og:price:amount') or ''
            cur = meta.get('product:price:currency') or meta.get('og:price:currency') or ''
            push_card({
                'title': meta.get('og:title'),
                'price': _format_price_text(price_val, cur),
                'badge': 'Featured',
                'description': meta.get('og:description') or meta.get('description') or '',
                'image_url': meta.get('og:image:secure_url') or meta.get('og:image') or '',
                'url': meta.get('og:url') or base_url,
            })

    return products


async def fetch_shopify_products(store_url: str, max_items: int = 4) -> list[dict]:
    """Best-effort fetch of `/products.json` for Shopify-backed stores using SSRF-safe public fetch."""
    parsed = urlparse(store_url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return []
    origin = f'{parsed.scheme}://{parsed.netloc}'
    try:
        raw, _ = await _fetch_public_bytes(f'{origin}/products.json?limit={max_items}', ('application/json', 'text/json'))
        data = json.loads(raw.decode('utf-8', errors='replace'))
    except Exception:
        return []

    currency = str(data.get('currency') or '')
    items: list[dict] = []
    for prod in (data.get('products') or [])[:max_items]:
        if not isinstance(prod, dict):
            continue
        title = str(prod.get('title') or '').strip()[:80]
        if not title:
            continue
        variants = prod.get('variants') or []
        first_var = variants[0] if variants and isinstance(variants[0], dict) else {}
        images = prod.get('images') or []
        first_img = images[0] if images and isinstance(images[0], dict) else {}
        img_url = _resolve_public_http_url(str(first_img.get('src') or ''), origin)
        handle = str(prod.get('handle') or '').strip()
        prod_url = f'{origin}/products/{handle}' if handle else origin
        desc = re.sub(r'\s+', ' ', _html_to_text(html.unescape(str(prod.get('body_html') or '')))).strip()[:140]
        items.append({
            'title': title,
            'price': _format_price_text(first_var.get('price'), currency),
            'badge': 'Bestseller' if len(items) == 0 else 'Featured',
            'description': desc,
            'image_url': img_url,
            'url': prod_url[:500],
        })
    return items


def format_products_catalog_text(products: list[dict]) -> str:
    """Serialize extracted products into clean RAG text so answers include accurate catalog facts."""
    if not products:
        return ''
    lines = ['Extracted Product Catalog:']
    for item in products:
        price_part = f" ({item['price']})" if item.get('price') else ''
        desc_part = f": {item['description']}" if item.get('description') else ''
        url_part = f" [Link: {item['url']}]" if item.get('url') else ''
        lines.append(f"- {item['title']}{price_part}{desc_part}{url_part}")
    return '\n'.join(lines)


async def fetch_url(url):
    raw, _ = await _fetch_public_bytes(url, ('text/html', 'text/plain'))
    return _html_to_text(raw.decode('utf-8', errors='replace'))


_DEFAULT_FETCH_URL = fetch_url


async def fetch_url_with_products(url: str, *, include_products: bool = False) -> tuple[str, list[dict]]:
    """Fetch public webpage text and optionally extract product cards with image URLs."""
    if fetch_url is not _DEFAULT_FETCH_URL:
        return await fetch_url(url), []

    raw, ctype = await _fetch_public_bytes(url, ('text/html', 'text/plain'))
    raw_text = raw.decode('utf-8', errors='replace')
    cleaned_text = _html_to_text(raw_text) if 'text/html' in ctype else raw_text.strip()
    if not include_products or 'text/html' not in ctype:
        return cleaned_text, []

    products = extract_products_from_html(raw_text, url, max_items=4)
    if not products:
        products = await fetch_shopify_products(url, max_items=4)
    if products:
        catalog_text = format_products_catalog_text(products)
        if catalog_text:
            cleaned_text = f'{cleaned_text}\n\n{catalog_text}'.strip() if cleaned_text else catalog_text
    return cleaned_text, products


_DEFAULT_FETCH_URL_WITH_PRODUCTS = fetch_url_with_products

def _clean_db_str(value, limit: int | None = None) -> str:
    text = str(value or '').replace('\x00', '')
    return text[:limit] if limit is not None else text


def _clean_json_strings(obj):
    if isinstance(obj, str):
        return obj.replace('\x00', '')
    if isinstance(obj, list):
        return [_clean_json_strings(item) for item in obj]
    if isinstance(obj, dict):
        return {_clean_db_str(k): _clean_json_strings(v) for k, v in obj.items()}
    return obj


def eval_bot(db, bot_id):
    chunks = db.query(Chunk).filter_by(bot_id=bot_id).all()
    grounded, relevance, details = evaluate(chunks)
    db.add(EvalRun(bot_id=bot_id, score_faithfulness=grounded, score_relevancy=relevance, sample_size=len(details), details=details))

async def ingest(document_id):
    for attempt in range(3):
        try:
            with Session() as db:
                doc = db.get(Document, document_id)
                if not doc: return
                if attempt == 0:
                    claim = db.execute(update(Document).where(Document.id == document_id, or_(Document.status.in_(['PENDING','FAILED']),and_(Document.status == 'PROCESSING',Document.processing_at < time.time()-600))).values(status='PROCESSING',processing_at=time.time()))
                    db.commit()
                    if claim.rowcount != 1: return
                    db.refresh(doc)
                doc.status = 'PROCESSING'
                doc.error = None
                db.commit()
                bot = db.get(Bot, doc.bot_id)
                owner = db.get(User, bot.user_id) if bot else None
                limits = get_user_plan_limits(db, owner) if owner else {'crawl_pages': 5, 'catalog_products': 10}
                persona_id = ((bot.widget_config or {}).get('persona') or {}).get('persona_id', '') if bot else ''
                existing_meta = dict(doc.crawl_meta or {})
                if isinstance(existing_meta.get('map_products'), bool):
                    map_products = bool(existing_meta['map_products'])
                else:
                    map_products = persona_id in ('ecommerce', 'product')
                crawl_site = bool(existing_meta.get('crawl_site', True))
                max_crawl_pages = max(1, int(limits.get('crawl_pages') or 5))
                max_catalog_products = max(0, int(limits.get('catalog_products') if limits.get('catalog_products') is not None else 10))
                if not crawl_site:
                    max_crawl_pages = 1

                extracted_products: list[dict] = []
                crawl_result: dict | None = None
                if doc.source_type == 'url':
                    if fetch_url is not _DEFAULT_FETCH_URL or fetch_url_with_products is not _DEFAULT_FETCH_URL_WITH_PRODUCTS:
                        content, extracted_products = await fetch_url_with_products(
                            doc.source_uri,
                            include_products=map_products,
                        )
                    else:
                        from .crawler import crawl_website

                        def update_crawl_progress(progress_payload: dict):
                            try:
                                with Session() as pdb:
                                    pdoc = pdb.get(Document, document_id)
                                    if pdoc:
                                        pdoc.crawl_meta = {**dict(pdoc.crawl_meta or {}), **progress_payload, 'crawl_site': crawl_site, 'map_products': map_products}
                                        pdb.commit()
                            except Exception:
                                pass

                        crawl_result = await crawl_website(
                            doc.source_uri,
                            max_pages=max_crawl_pages,
                            map_products=map_products,
                            max_products=max_catalog_products,
                            progress_cb=update_crawl_progress,
                        )
                        content = crawl_result['text']
                        extracted_products = crawl_result['products']
                else:
                    content = doc.content
                if not content.strip():
                    if doc.source_type == 'url':
                        raise ValueError('No readable text found at this URL. The site may require JavaScript rendering or block automated access.')
                    raise ValueError('No readable text found. Scanned PDFs need OCR before upload.')
                chunks = chunk_text(content)
                chunk_cap = min(10000, max(1000, max_crawl_pages * 35))
                if len(chunks) > chunk_cap: raise ValueError(f'Document exceeds {chunk_cap} chunks.')
                chunk_rows = list(enumerate(chunks))
                if len(chunks) >= 4:
                    summary_text = await summarize_document_outline(doc.name, content, chunks)
                    if summary_text:
                        chunk_rows.append((-1, summary_text))
                from .providers import embeddings, embedding_model
                model = embedding_model()
                vectors = await embeddings([text for _, text in chunk_rows], model)
                # A source could be deleted while provider work was in flight.
                db.expire_all()
                doc = db.get(Document, document_id)
                if not doc: return
                bot = db.get(Bot, doc.bot_id)
                if map_products and doc.source_type == 'url' and bot:
                    db.query(CatalogProduct).filter_by(document_id=doc.id).delete(synchronize_session=False)
                    for item in extracted_products[:max_catalog_products]:
                        clean_title = _clean_db_str(item.get('title'), 160).strip()
                        if not clean_title:
                            continue
                        db.add(CatalogProduct(
                            bot_id=bot.id,
                            document_id=doc.id,
                            external_id=_clean_db_str(item.get('external_id'), 80),
                            title=clean_title,
                            price=_clean_db_str(item.get('price'), 32),
                            currency=_clean_db_str(item.get('currency'), 10),
                            availability=_clean_db_str(item.get('availability'), 32),
                            category=_clean_db_str(item.get('category'), 80),
                            variants=_clean_json_strings(item.get('variants') or []),
                            image_url=_clean_db_str(item.get('image_url'), 500),
                            product_url=_clean_db_str(item.get('product_url') or item.get('url'), 500),
                            description=_clean_db_str(item.get('description'), 500),
                            source_platform=_clean_db_str(item.get('source_platform') or (crawl_result or {}).get('platform') or 'website', 32),
                            created_at=now(),
                            updated_at=now(),
                        ))
                if map_products and extracted_products and bot:
                    widget_cfg = dict(bot.widget_config or {})
                    persona_cfg = dict(widget_cfg.get('persona') or {})
                    if not persona_cfg.get('showcase_cards'):
                        from .personas import normalize_persona_config

                        persona_cfg['showcase_cards'] = [
                            {
                                'title': str(p.get('title') or '')[:80],
                                'price': str(p.get('price') or '')[:32],
                                'badge': str(p.get('badge') or 'Featured')[:24],
                                'description': str(p.get('description') or '')[:140],
                                'image_url': str(p.get('image_url') or '')[:500],
                                'url': str(p.get('product_url') or p.get('url') or '')[:500],
                            }
                            for p in extracted_products[:4]
                        ]
                        widget_cfg['persona'] = normalize_persona_config(persona_cfg)
                        bot.widget_config = widget_cfg
                        if not bot.published and isinstance(bot.published_config, dict):
                            snap = dict(bot.published_config)
                            snap['widget_config'] = widget_cfg
                            bot.published_config = snap
                if crawl_result is not None:
                    crawled_pages = crawl_result.get('crawled_pages', [])
                    doc.crawl_meta = {
                        'crawl_site': crawl_site,
                        'map_products': map_products,
                        'phase': 'ready',
                        'platform': crawl_result.get('platform', 'website'),
                        'final_url': crawl_result.get('final_url', doc.source_uri),
                        'pages_crawled': crawl_result.get('pages_crawled', 1),
                        'crawl_limit': max_crawl_pages,
                        'discovered_urls': crawl_result.get('discovered_urls', 1),
                        'products_mapped': len(extracted_products) if map_products else 0,
                        'product_limit': max_catalog_products if map_products else 0,
                        'crawled_pages': crawled_pages,
                        'crawled_urls': [p['url'] for p in crawled_pages if isinstance(p, dict) and p.get('url')],
                    }
                db.query(Chunk).filter_by(document_id=doc.id).delete()
                db.add_all([Chunk(bot_id=doc.bot_id, document_id=doc.id, content=_clean_db_str(text), embedding=vector, embedding_model=model, ordinal=ordinal) for (ordinal, text), vector in zip(chunk_rows, vectors)])
                doc.content, doc.chunk_count, doc.status = _clean_db_str(content), len(chunks), 'READY'
                db.flush()
                try:
                    eval_bot(db, doc.bot_id)
                except Exception:
                    import logging
                    logging.getLogger('agentforge').warning('Smoke evaluation failed for bot %s; chunks remain indexed.', doc.bot_id)
                db.commit()
                from .workflow import record_bot_log
                record_bot_log(db,doc.bot_id,'worker',None,{'event_type':'knowledge_source','severity':'info','title':'Knowledge source indexed','details':{'document_id':doc.id,'name':doc.name,'chunks':len(chunks),'embedding_model':model}})
                import os, logging
                if os.getenv('EVAL_PROVIDER') == 'openai':
                    try:
                        from .evals import evaluate_live
                        all_chunks = db.query(Chunk).filter_by(bot_id=doc.bot_id).all()
                        grounding,relevance,details = await evaluate_live(db,doc.bot_id,all_chunks)
                        db.add(EvalRun(bot_id=doc.bot_id,score_faithfulness=grounding,score_relevancy=relevance,sample_size=len(details),details=details,method='LLM synthetic QA and judge'))
                        db.commit()
                    except Exception:
                        logging.getLogger('agentforge').warning('LLM evaluation failed; ingestion and local evaluation remain available.')
            return
        except Exception as error:
            if attempt == 2 or isinstance(error, ValueError):
                import logging
                logging.getLogger('agentforge').exception(
                    'Document ingestion failed for %s (%s): %s',
                    document_id,
                    type(error).__name__,
                    error,
                )
                if isinstance(error, ValueError):
                    err_msg = str(error)[:300]
                elif isinstance(error, httpx.TimeoutException):
                    err_msg = 'Timed out while fetching this URL. Check that the site is reachable and retry.'
                elif isinstance(error, httpx.ConnectError):
                    err_msg = 'Could not connect to this URL from the server. Check the domain and TLS/network access.'
                elif isinstance(error, httpx.HTTPStatusError):
                    err_msg = f'External service returned HTTP {error.response.status_code} during indexing.'
                else:
                    err_msg = f'Ingestion failed ({type(error).__name__}): {str(error)[:180] or "Check the URL or server logs and retry."}'
                with Session() as db:
                    doc = db.get(Document, document_id)
                    if doc:
                        bot_id,name=doc.bot_id,doc.name
                        doc.status = 'FAILED'
                        doc.error = err_msg
                        db.commit()
                        from .workflow import record_bot_log
                        record_bot_log(db,bot_id,'worker',None,{'event_type':'knowledge_source','severity':'error','title':'Knowledge source indexing failed','details':{'document_id':document_id,'name':name,'error_type':type(error).__name__,'error':err_msg}})
                return
            await asyncio.sleep(2 ** attempt)
