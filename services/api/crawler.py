"""SSRF-safe multi-page website crawler, sitemap reader, and e-commerce product catalog mapper."""
from __future__ import annotations

import asyncio
import html
import ipaddress
import json
import re
import socket
from collections import deque
from html.parser import HTMLParser
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from xml.etree import ElementTree

import httpx

MAX_BYTES = 10 * 1024 * 1024
_REDIRECT_CODES = {301, 302, 303, 307, 308}

_SKIP_EXTENSIONS = (
    '.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.ico', '.avif',
    '.css', '.js', '.mjs', '.map', '.woff', '.woff2', '.ttf', '.eot',
    '.pdf', '.zip', '.tar', '.gz', '.mp4', '.mp3', '.webm', '.avi', '.mov',
    '.xml', '.rss', '.atom',
)
_SKIP_PATH_PARTS = (
    '/cart', '/checkout', '/account', '/login', '/signin', '/signup',
    '/register', '/logout', '/wp-admin', '/wp-login', '/admin', '/cdn-cgi/',
    '/wishlist', '/search',
)
_NOISE_QUERY_KEYS = {
    'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content',
    'fbclid', 'gclid', 'mc_cid', 'mc_eid', 'ref', 'srsltid', 'variant',
    'currency', 'country', 'preview_theme_id',
}
_PRIORITY_KEYWORDS = (
    'product', 'collection', 'shop', 'store', 'catalog', 'pricing', 'plan',
    'feature', 'service', 'about', 'faq', 'help', 'doc', 'guide',
    'shipping', 'return', 'refund', 'policy', 'contact', 'support',
)


_VOID_AND_BROWSER_UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
)
_DEFAULT_BOT_UA = 'AgentForge/1.0 (+https://sloty.ai)'


def _parse_and_validate_url(url: str) -> tuple[Any, str, int]:
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Enter a public HTTP or HTTPS URL.')
    if parsed.port not in (None, 80, 443):
        raise ValueError('Only standard HTTP and HTTPS ports are allowed.')
    host = parsed.hostname.encode('idna').decode()
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    return parsed, host, port


async def _resolve_public_targets(url: str) -> tuple[str, list[str], int, str]:
    parsed, host, port = _parse_and_validate_url(url)
    try:
        addresses = await asyncio.to_thread(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f'Could not resolve website domain "{host}". Check the URL and try again.') from exc
    raw_ips = [item[4][0].split('%', 1)[0] for item in addresses]
    if not raw_ips or any(not ipaddress.ip_address(ip).is_global for ip in raw_ips):
        raise ValueError('Private, loopback, and reserved network URLs are not allowed.')
    # Prefer IPv4 before IPv6 because many Docker/EC2 hosts lack outbound IPv6 routing.
    ipv4 = list(dict.fromkeys(ip for ip in raw_ips if ':' not in ip))
    ipv6 = list(dict.fromkeys(ip for ip in raw_ips if ':' in ip))
    ordered_ips = ipv4 + ipv6
    path = parsed.path or '/'
    suffix = f'{path}' + ('?' + parsed.query if parsed.query else '')
    targets = [f"{parsed.scheme}://{f'[{ip}]' if ':' in ip else ip}{suffix}" for ip in ordered_ips]
    return host, targets, port, parsed.scheme


async def _validate_public_host(url: str) -> tuple[str, str, int, str]:
    host, targets, port, scheme = await _resolve_public_targets(url)
    return host, targets[0], port, scheme


_DEFAULT_VALIDATE_PUBLIC_HOST = _validate_public_host


def _effective_allowed_types(allowed_types: tuple[str, ...]) -> tuple[str, ...]:
    if 'text/html' in allowed_types and 'application/xhtml+xml' not in allowed_types:
        return (*allowed_types, 'application/xhtml+xml')
    return allowed_types


async def fetch_public_bytes_safe(
    url: str,
    allowed_types: tuple[str, ...] = ('text/html', 'text/plain'),
    *,
    max_redirects: int = 5,
    timeout: float = 20.0,
) -> tuple[bytes, str, str]:
    """Fetch a public HTTP/HTTPS resource while validating DNS/IP safety on every redirect hop."""
    current_url = url.strip()
    effective_types = _effective_allowed_types(allowed_types)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        for _ in range(max_redirects + 1):
            if _validate_public_host is _DEFAULT_VALIDATE_PUBLIC_HOST:
                host, targets, _, _ = await _resolve_public_targets(current_url)
            else:
                host, target, _, _ = await _validate_public_host(current_url)
                targets = [target]

            redirect_location = ''
            last_connect_err: Exception | None = None
            for target in targets:
                for ua in (_DEFAULT_BOT_UA, _VOID_AND_BROWSER_UA):
                    headers = {
                        'Host': host,
                        'User-Agent': ua,
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8' if 'text/html' in effective_types else 'application/json,text/plain,*/*;q=0.8',
                        'Accept-Language': 'en-US,en;q=0.9',
                    }
                    try:
                        async with client.stream(
                            'GET',
                            target,
                            headers=headers,
                            extensions={'sni_hostname': host},
                        ) as response:
                            if response.status_code in _REDIRECT_CODES:
                                redirect_location = (response.headers.get('location') or '').strip()
                                if not redirect_location:
                                    raise ValueError('Redirect response had no target location.')
                                break
                            if response.status_code in (403, 406) and ua == _DEFAULT_BOT_UA:
                                continue
                            if response.status_code == 403:
                                raise ValueError(f'Website "{host}" blocked automated crawling (HTTP 403).')
                            if response.status_code == 404:
                                raise ValueError(f'Page not found at "{current_url}" (HTTP 404).')
                            if 400 <= response.status_code < 500:
                                raise ValueError(f'Website "{host}" returned HTTP {response.status_code}.')
                            response.raise_for_status()
                            ctype = response.headers.get('content-type', '').lower()
                            if effective_types and not any(kind in ctype for kind in effective_types):
                                raise ValueError('The URL returned an unsupported content type.')
                            raw = bytearray()
                            async for block in response.aiter_bytes():
                                raw.extend(block)
                                if len(raw) > MAX_BYTES:
                                    raise ValueError('Website content exceeds 10 MB.')
                            return bytes(raw), ctype, current_url
                    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                        last_connect_err = exc
                        break
                if redirect_location:
                    break
            else:
                if last_connect_err is not None:
                    raise last_connect_err
            if redirect_location:
                current_url = urljoin(current_url, redirect_location)
                continue
            if last_connect_err is not None:
                raise last_connect_err
    raise ValueError('Too many redirects while fetching this URL.')


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        if tag.lower() != 'a':
            return
        for k, v in attrs:
            if k.lower() == 'href' and v:
                self.links.append(v.strip())


def _canonical_host(netloc: str) -> str:
    host = netloc.lower().split(':')[0]
    return host[4:] if host.startswith('www.') else host


def normalize_crawl_url(candidate: str, base_url: str, allowed_root_host: str) -> str:
    text = str(candidate or '').strip()
    if not text or text.startswith(('mailto:', 'tel:', 'javascript:', 'data:', '#')):
        return ''
    joined = urljoin(base_url, text)
    parsed = urlparse(joined)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return ''
    if _canonical_host(parsed.netloc) != allowed_root_host:
        return ''
    path = parsed.path or '/'
    lower_path = path.lower()
    if any(lower_path.endswith(ext) for ext in _SKIP_EXTENSIONS):
        return ''
    if any(part in lower_path for part in _SKIP_PATH_PARTS):
        return ''
    if path != '/' and path.endswith('/'):
        path = path.rstrip('/')
    kept_query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False) if k.lower() not in _NOISE_QUERY_KEYS]
    query = urlencode(kept_query)
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, '', query, ''))


def url_priority_score(url: str) -> tuple[int, int, str]:
    parsed = urlparse(url)
    path = (parsed.path or '/').lower()
    if path == '/':
        return (0, 0, url)
    hits = sum(1 for kw in _PRIORITY_KEYWORDS if kw in path)
    depth = len([seg for seg in path.split('/') if seg])
    return (1 if hits else 2, depth - min(hits, 2), url)


def _extract_links_from_html(raw_html: str, page_url: str, allowed_root_host: str) -> list[str]:
    parser = _LinkParser()
    try:
        parser.feed(raw_html)
    except Exception:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for href in parser.links:
        norm = normalize_crawl_url(href, page_url, allowed_root_host)
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


async def _fetch_robots_and_sitemaps(origin: str, allowed_root_host: str, max_urls: int = 400) -> tuple[list[str], list[str]]:
    """Read robots.txt Disallow rules and discover URLs from sitemap.xml (with up to 4 child sitemaps)."""
    disallowed: list[str] = []
    sitemap_urls: list[str] = []
    try:
        raw_robots, _, _ = await fetch_public_bytes_safe(f'{origin}/robots.txt', ('text/plain', 'text/html'), max_redirects=3, timeout=8.0)
        in_wildcard = False
        for line in raw_robots.decode('utf-8', errors='replace').splitlines():
            clean = line.split('#', 1)[0].strip()
            if not clean or ':' not in clean:
                continue
            key, val = clean.split(':', 1)
            k_low = key.strip().lower()
            v_str = val.strip()
            if k_low == 'user-agent':
                in_wildcard = v_str == '*'
            elif k_low == 'disallow' and in_wildcard and v_str:
                disallowed.append(v_str)
            elif k_low == 'sitemap' and v_str.startswith(('http://', 'https://')):
                sitemap_urls.append(v_str)
    except Exception:
        pass

    if not sitemap_urls:
        sitemap_urls = [f'{origin}/sitemap.xml']

    discovered: list[str] = []
    seen: set[str] = set()
    queue = deque(sitemap_urls[:4])
    visited_sitemaps: set[str] = set()

    while queue and len(visited_sitemaps) < 5 and len(discovered) < max_urls:
        sm_url = queue.popleft()
        if sm_url in visited_sitemaps:
            continue
        visited_sitemaps.add(sm_url)
        try:
            raw_xml, _, _ = await fetch_public_bytes_safe(sm_url, ('xml', 'text/plain', 'text/html'), max_redirects=3, timeout=10.0)
            root = ElementTree.fromstring(raw_xml)
        except Exception:
            continue
        tag_low = root.tag.lower()
        if tag_low.endswith('sitemapindex'):
            child_locs: list[str] = []
            for elem in root.iter():
                if elem.tag.lower().endswith('loc') and elem.text:
                    loc = elem.text.strip()
                    if loc.startswith(('http://', 'https://')):
                        child_locs.append(loc)
            # Prioritize product and page sitemaps first
            child_locs.sort(key=lambda u: (0 if 'product' in u.lower() else 1 if 'page' in u.lower() or 'collection' in u.lower() else 2, u))
            for child in child_locs[:4]:
                if child not in visited_sitemaps:
                    queue.append(child)
        else:
            for elem in root.iter():
                if elem.tag.lower().endswith('loc') and elem.text:
                    norm = normalize_crawl_url(elem.text.strip(), origin, allowed_root_host)
                    if norm and norm not in seen and not _is_disallowed(norm, disallowed):
                        seen.add(norm)
                        discovered.append(norm)
                        if len(discovered) >= max_urls:
                            break
    return discovered, disallowed


def _is_disallowed(url: str, disallowed_prefixes: list[str]) -> bool:
    if not disallowed_prefixes:
        return False
    path = urlparse(url).path or '/'
    return any(prefix and path.startswith(prefix) for prefix in disallowed_prefixes)


async def fetch_shopify_catalog(origin: str, max_items: int = 250) -> tuple[list[dict], bool]:
    """Paginate Shopify `/products.json` and `/collections.json` up to `max_items` products."""
    if max_items <= 0:
        return [], False
    collections_by_handle: dict[str, str] = {}
    try:
        raw_cols, _, _ = await fetch_public_bytes_safe(f'{origin}/collections.json?limit=250', ('application/json', 'text/json'), max_redirects=3, timeout=10.0)
        col_data = json.loads(raw_cols.decode('utf-8', errors='replace'))
        for col in col_data.get('collections') or []:
            if isinstance(col, dict) and col.get('handle') and col.get('title'):
                collections_by_handle[str(col['handle'])] = str(col['title']).strip()
    except Exception:
        pass

    from .ingestion import _format_price_text, _html_to_text, _resolve_public_http_url

    items: list[dict] = []
    detected = False
    page = 1
    while len(items) < max_items and page <= 12:
        batch_limit = min(250, max_items - len(items))
        try:
            raw, _, _ = await fetch_public_bytes_safe(
                f'{origin}/products.json?limit={batch_limit}&page={page}',
                ('application/json', 'text/json'),
                max_redirects=3,
                timeout=12.0,
            )
            data = json.loads(raw.decode('utf-8', errors='replace'))
        except Exception:
            break
        prods = data.get('products')
        if not isinstance(prods, list):
            break
        detected = True
        if not prods:
            break
        currency = str(data.get('currency') or '')
        for prod in prods:
            if not isinstance(prod, dict) or len(items) >= max_items:
                continue
            title = str(prod.get('title') or '').strip()[:120]
            if not title:
                continue
            raw_variants = prod.get('variants') or []
            variants_list: list[dict] = []
            any_available = False
            first_price = ''
            for var in raw_variants[:15]:
                if not isinstance(var, dict):
                    continue
                v_price = _format_price_text(var.get('price'), currency)
                if not first_price and v_price:
                    first_price = v_price
                v_avail = var.get('available')
                if v_avail is True or v_avail is None:
                    any_available = True
                variants_list.append({
                    'title': str(var.get('title') or 'Default')[:80],
                    'price': v_price,
                    'sku': str(var.get('sku') or '')[:60],
                    'available': bool(v_avail) if v_avail is not None else True,
                })
            images = prod.get('images') or []
            first_img = images[0] if images and isinstance(images[0], dict) else {}
            img_url = _resolve_public_http_url(str(first_img.get('src') or ''), origin)
            handle = str(prod.get('handle') or '').strip()
            prod_url = f'{origin}/products/{handle}' if handle else origin
            desc = re.sub(r'\s+', ' ', _html_to_text(html.unescape(str(prod.get('body_html') or '')))).strip()[:240]
            category = str(prod.get('product_type') or '').strip()[:80]
            items.append({
                'external_id': str(prod.get('id') or handle or '')[:80],
                'title': title,
                'price': first_price,
                'currency': currency.upper()[:10],
                'availability': 'InStock' if any_available else 'OutOfStock',
                'badge': 'In Stock' if any_available else 'Out of stock',
                'category': category,
                'variants': variants_list,
                'image_url': img_url,
                'url': prod_url[:500],
                'product_url': prod_url[:500],
                'description': desc,
                'source_platform': 'shopify',
            })
        if len(prods) < batch_limit:
            break
        page += 1
    return items, detected


async def fetch_woocommerce_catalog(origin: str, max_items: int = 250) -> tuple[list[dict], bool]:
    """Paginate WooCommerce public Store API `/wp-json/wc/store/v1/products` up to `max_items`."""
    if max_items <= 0:
        return [], False
    from .ingestion import _format_price_text, _html_to_text, _resolve_public_http_url

    items: list[dict] = []
    detected = False
    page = 1
    while len(items) < max_items and page <= 12:
        per_page = min(100, max_items - len(items))
        try:
            raw, _, _ = await fetch_public_bytes_safe(
                f'{origin}/wp-json/wc/store/v1/products?per_page={per_page}&page={page}',
                ('application/json', 'text/json'),
                max_redirects=3,
                timeout=12.0,
            )
            prods = json.loads(raw.decode('utf-8', errors='replace'))
        except Exception:
            break
        if not isinstance(prods, list):
            break
        detected = True
        if not prods:
            break
        for prod in prods:
            if not isinstance(prod, dict) or len(items) >= max_items:
                continue
            title = html.unescape(str(prod.get('name') or '')).strip()[:120]
            if not title:
                continue
            prices = prod.get('prices') or {}
            currency = str(prices.get('currency_code') or '')
            minor_unit = int(prices.get('currency_minor_unit') if prices.get('currency_minor_unit') is not None else 2)
            raw_price = prices.get('price') or prices.get('sale_price') or prices.get('regular_price')
            price_text = ''
            if raw_price is not None and str(raw_price).strip() != '':
                try:
                    numeric = float(raw_price) / (10 ** minor_unit)
                    price_text = _format_price_text(numeric, currency)
                except ValueError:
                    price_text = _format_price_text(raw_price, currency)
            in_stock = prod.get('is_in_stock')
            availability = 'InStock' if in_stock is not False else 'OutOfStock'
            cats = [str(c.get('name') or '').strip() for c in (prod.get('categories') or []) if isinstance(c, dict) and c.get('name')]
            images = prod.get('images') or []
            first_img = images[0] if images and isinstance(images[0], dict) else {}
            img_url = _resolve_public_http_url(str(first_img.get('src') or ''), origin)
            prod_url = _resolve_public_http_url(str(prod.get('permalink') or origin), origin)
            desc = re.sub(r'\s+', ' ', _html_to_text(html.unescape(str(prod.get('short_description') or prod.get('description') or '')))).strip()[:240]
            items.append({
                'external_id': str(prod.get('id') or '')[:80],
                'title': title,
                'price': price_text,
                'currency': currency.upper()[:10],
                'availability': availability,
                'badge': 'In Stock' if availability == 'InStock' else 'Out of stock',
                'category': ', '.join(cats[:3])[:80],
                'variants': [],
                'image_url': img_url,
                'url': prod_url[:500],
                'product_url': prod_url[:500],
                'description': desc,
                'source_platform': 'woocommerce',
            })
        if len(prods) < per_page:
            break
        page += 1
    return items, detected


def extract_products_from_html_rich(raw_html: str, base_url: str, max_items: int = 100) -> list[dict]:
    """Extract structured products (JSON-LD & OpenGraph) from HTML without the 4-item widget cap."""
    from .ingestion import _collect_ld_products, _format_price_text, _html_to_text, _pick_image_value, _resolve_public_http_url

    products: list[dict] = []
    seen_keys: set[str] = set()

    def push(card: dict) -> None:
        title = re.sub(r'\s+', ' ', html.unescape(str(card.get('title') or ''))).strip()[:120]
        if not title or len(products) >= max_items:
            return
        prod_url = _resolve_public_http_url(card.get('url') or base_url, base_url)
        dedupe_key = (prod_url or title).lower()
        if dedupe_key in seen_keys:
            return
        seen_keys.add(dedupe_key)
        desc_raw = _html_to_text(html.unescape(str(card.get('description') or '')))
        desc = re.sub(r'\s+', ' ', desc_raw).strip()[:240]
        avail = str(card.get('availability') or 'InStock')
        products.append({
            'external_id': str(card.get('external_id') or '')[:80],
            'title': title,
            'price': str(card.get('price') or '').strip()[:32],
            'currency': str(card.get('currency') or '').strip().upper()[:10],
            'availability': avail,
            'badge': 'Out of stock' if avail == 'OutOfStock' else 'In Stock',
            'category': str(card.get('category') or '').strip()[:80],
            'variants': card.get('variants') or [],
            'image_url': _resolve_public_http_url(card.get('image_url') or '', base_url),
            'url': prod_url,
            'product_url': prod_url,
            'description': desc,
            'source_platform': 'ecommerce_html',
        })

    for match in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', raw_html, flags=re.I | re.S):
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
            offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
            first_offer = offer_list[0] if offer_list and isinstance(offer_list[0], dict) else {}
            price_val = first_offer.get('price') or first_offer.get('lowPrice')
            currency = str(first_offer.get('priceCurrency') or '')
            price_text = _format_price_text(price_val, currency)
            avail_raw = str(first_offer.get('availability') or '')
            availability = 'OutOfStock' if 'OutOfStock' in avail_raw else 'InStock'
            variants_list = []
            if len(offer_list) > 1:
                for off in offer_list[:15]:
                    if not isinstance(off, dict):
                        continue
                    variants_list.append({
                        'title': str(off.get('name') or off.get('sku') or 'Option')[:80],
                        'price': _format_price_text(off.get('price') or off.get('lowPrice'), off.get('priceCurrency') or currency),
                        'sku': str(off.get('sku') or '')[:60],
                        'available': 'OutOfStock' not in str(off.get('availability') or ''),
                    })
            category = ''
            if isinstance(item.get('category'), str):
                category = item['category']
            elif isinstance(item.get('brand'), dict):
                category = str(item['brand'].get('name') or '')
            push({
                'external_id': str(item.get('sku') or item.get('productID') or ''),
                'title': item.get('name'),
                'price': price_text,
                'currency': currency,
                'availability': availability,
                'category': category,
                'variants': variants_list,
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
            push({
                'title': meta.get('og:title'),
                'price': _format_price_text(price_val, cur),
                'currency': cur,
                'availability': 'InStock',
                'description': meta.get('og:description') or meta.get('description') or '',
                'image_url': meta.get('og:image:secure_url') or meta.get('og:image') or '',
                'url': meta.get('og:url') or base_url,
            })
    return products


def format_rich_products_catalog_text(products: list[dict]) -> str:
    """Serialize all mapped products cleanly so RAG answers know price, availability, variants, and links."""
    if not products:
        return ''
    lines = [f'Mapped Product Catalog ({len(products)} products):']
    for item in products:
        parts = [f"- {item['title']}"]
        if item.get('price'):
            parts.append(f"Price: {item['price']}")
        if item.get('availability'):
            parts.append(f"Status: {'In stock' if item['availability'] == 'InStock' else 'Out of stock'}")
        if item.get('category'):
            parts.append(f"Category: {item['category']}")
        variants = item.get('variants') or []
        if variants:
            var_names = ', '.join(str(v.get('title') or '') for v in variants[:6] if v.get('title') and v.get('title') != 'Default Title')
            if var_names:
                parts.append(f"Options: {var_names}")
        if item.get('description'):
            parts.append(item['description'])
        if item.get('product_url') or item.get('url'):
            parts.append(f"[Link: {item.get('product_url') or item.get('url')}]")
        lines.append(' | '.join(parts))
    return '\n'.join(lines)


async def preview_website_crawl(
    url: str,
    *,
    max_pages: int = 25,
    max_products: int = 100,
    map_products: bool = False,
) -> dict[str, Any]:
    """Quick live scan of a website URL to preview discovered pages, store platform, and sample products."""
    raw, ctype, final_url = await fetch_public_bytes_safe(url, ('text/html', 'text/plain'), max_redirects=5, timeout=15.0)
    parsed = urlparse(final_url)
    origin = f'{parsed.scheme}://{parsed.netloc}'
    root_host = _canonical_host(parsed.netloc)

    from .ingestion import _html_to_text

    raw_text = raw.decode('utf-8', errors='replace')
    entry_title = final_url
    title_match = re.search(r'<title[^>]*>(.*?)</title>', raw_text, flags=re.I | re.S)
    if title_match:
        entry_title = re.sub(r'\s+', ' ', html.unescape(title_match.group(1))).strip()[:140] or final_url

    sitemap_urls, disallowed = await _fetch_robots_and_sitemaps(origin, root_host, max_urls=300)
    entry_links = _extract_links_from_html(raw_text, final_url, root_host) if 'text/html' in ctype else []
    merged: list[str] = []
    seen: set[str] = set()
    for candidate in [normalize_crawl_url(final_url, origin, root_host) or final_url, *sitemap_urls, *entry_links]:
        if candidate and candidate not in seen and not _is_disallowed(candidate, disallowed):
            seen.add(candidate)
            merged.append(candidate)
    merged.sort(key=url_priority_score)

    platform = 'website'
    sample_products: list[dict] = []
    estimated_products = 0

    if map_products and 'text/html' in ctype:
        shopify_items, is_shopify = await fetch_shopify_catalog(origin, max_items=min(20, max(4, max_products)))
        if is_shopify:
            platform = 'shopify'
            sample_products = shopify_items[:4]
            product_sitemap_hits = sum(1 for u in merged if '/products/' in u.lower())
            estimated_products = max(len(shopify_items), product_sitemap_hits)
        else:
            woo_items, is_woo = await fetch_woocommerce_catalog(origin, max_items=min(20, max(4, max_products)))
            if is_woo:
                platform = 'woocommerce'
                sample_products = woo_items[:4]
                estimated_products = max(len(woo_items), sum(1 for u in merged if '/product/' in u.lower()))
            else:
                html_items = extract_products_from_html_rich(raw_text, final_url, max_items=min(20, max(4, max_products)))
                if html_items or any('/product' in u.lower() or '/shop' in u.lower() for u in merged):
                    platform = 'ecommerce_html'
                sample_products = html_items[:4]
                estimated_products = max(len(html_items), sum(1 for u in merged if '/product' in u.lower()))

    return {
        'final_url': final_url,
        'title': entry_title,
        'platform': platform,
        'discovered_pages_count': len(merged),
        'will_crawl_pages': min(len(merged), max_pages),
        'sample_pages': merged[:15],
        'estimated_products_count': estimated_products,
        'will_map_products': min(estimated_products, max_products) if map_products else 0,
        'sample_products': sample_products,
        'text_preview': (_html_to_text(raw_text) if 'text/html' in ctype else raw_text)[:400],
    }


async def crawl_website(
    url: str,
    *,
    max_pages: int = 25,
    map_products: bool = False,
    max_products: int = 100,
    max_duration_sec: float = 35.0,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Crawl up to `max_pages` same-origin pages and (if `map_products`) map up to `max_products` products."""
    import time
    from .ingestion import _html_to_text

    started_at = time.monotonic()
    max_pages = max(1, int(max_pages))
    max_products = max(0, int(max_products))

    raw, ctype, final_url = await fetch_public_bytes_safe(url, ('text/html', 'text/plain'), max_redirects=5, timeout=20.0)
    parsed = urlparse(final_url)
    origin = f'{parsed.scheme}://{parsed.netloc}'
    root_host = _canonical_host(parsed.netloc)

    def extract_title(html_str: str, fallback: str) -> str:
        m = re.search(r'<title[^>]*>(.*?)</title>', html_str, flags=re.I | re.S)
        if m:
            t = re.sub(r'\s+', ' ', html.unescape(m.group(1))).strip()[:140]
            if t:
                return t
        return fallback

    crawled_pages: list[dict[str, Any]] = []
    page_sections: list[str] = []
    products_by_key: dict[str, dict] = {}
    platform = 'website'

    def add_products(items: list[dict]):
        for item in items:
            if len(products_by_key) >= max_products:
                break
            key = str(item.get('product_url') or item.get('url') or item.get('title') or '').lower()
            if key and key not in products_by_key:
                products_by_key[key] = item

    entry_raw = raw.decode('utf-8', errors='replace')
    entry_text = _html_to_text(entry_raw) if 'text/html' in ctype else entry_raw.strip()
    entry_title = extract_title(entry_raw, final_url) if 'text/html' in ctype else final_url
    entry_norm = normalize_crawl_url(final_url, origin, root_host) or final_url

    crawled_pages.append({'url': entry_norm, 'title': entry_title, 'chars': len(entry_text)})
    if entry_text:
        page_sections.append(f'=== Page: {entry_title} ({entry_norm}) ===\n{entry_text}')

    # Fast e-commerce API catalog extraction first when product mapping is requested
    if map_products and max_products > 0 and 'text/html' in ctype:
        shopify_items, is_shopify = await fetch_shopify_catalog(origin, max_items=max_products)
        if is_shopify:
            platform = 'shopify'
            add_products(shopify_items)
        else:
            woo_items, is_woo = await fetch_woocommerce_catalog(origin, max_items=max_products)
            if is_woo:
                platform = 'woocommerce'
                add_products(woo_items)
        html_items = extract_products_from_html_rich(entry_raw, final_url, max_items=max_products)
        if html_items:
            if platform == 'website':
                platform = 'ecommerce_html'
            add_products(html_items)

    sitemap_urls, disallowed = await _fetch_robots_and_sitemaps(origin, root_host, max_urls=max(200, max_pages * 5))
    visited: set[str] = {entry_norm}
    candidates: list[str] = []
    seen_candidates: set[str] = {entry_norm}

    def enqueue_urls(urls_list: list[str]):
        for u in urls_list:
            if u not in seen_candidates and not _is_disallowed(u, disallowed):
                seen_candidates.add(u)
                candidates.append(u)

    enqueue_urls(sitemap_urls)
    if 'text/html' in ctype:
        enqueue_urls(_extract_links_from_html(entry_raw, final_url, root_host))
    candidates.sort(key=url_priority_score)

    if progress_cb:
        progress_cb({
            'phase': 'crawling',
            'platform': platform,
            'pages_crawled': len(crawled_pages),
            'crawl_limit': max_pages,
            'discovered_urls': len(seen_candidates),
            'products_mapped': len(products_by_key),
            'product_limit': max_products if map_products else 0,
        })

    # Crawl remaining discovered URLs in polite concurrent batches of 4
    while candidates and len(crawled_pages) < max_pages and (time.monotonic() - started_at) < max_duration_sec:
        remaining = max_pages - len(crawled_pages)
        batch = []
        while candidates and len(batch) < min(4, remaining):
            nxt = candidates.pop(0)
            if nxt not in visited:
                visited.add(nxt)
                batch.append(nxt)
        if not batch:
            break

        async def fetch_one(target_url: str):
            try:
                b_raw, b_ctype, b_final = await fetch_public_bytes_safe(target_url, ('text/html', 'text/plain'), max_redirects=3, timeout=12.0)
                return target_url, b_raw, b_ctype, b_final
            except Exception:
                return target_url, None, '', target_url

        results = await asyncio.gather(*(fetch_one(u) for u in batch))
        for _, b_raw, b_ctype, b_final in results:
            if not b_raw:
                continue
            b_str = b_raw.decode('utf-8', errors='replace')
            b_text = _html_to_text(b_str) if 'text/html' in b_ctype else b_str.strip()
            b_title = extract_title(b_str, b_final) if 'text/html' in b_ctype else b_final
            if b_text and len(b_text) >= 40:
                crawled_pages.append({'url': b_final, 'title': b_title, 'chars': len(b_text)})
                page_sections.append(f'=== Page: {b_title} ({b_final}) ===\n{b_text}')
            if 'text/html' in b_ctype and len(crawled_pages) + len(candidates) < max_pages * 3:
                new_links = _extract_links_from_html(b_str, b_final, root_host)
                enqueue_urls(new_links)
                candidates.sort(key=url_priority_score)
            if map_products and 'text/html' in b_ctype and len(products_by_key) < max_products:
                page_products = extract_products_from_html_rich(b_str, b_final, max_items=max_products - len(products_by_key))
                if page_products:
                    if platform == 'website':
                        platform = 'ecommerce_html'
                    add_products(page_products)

        if progress_cb:
            progress_cb({
                'phase': 'crawling',
                'platform': platform,
                'pages_crawled': len(crawled_pages),
                'crawl_limit': max_pages,
                'discovered_urls': len(seen_candidates),
                'products_mapped': len(products_by_key),
                'product_limit': max_products if map_products else 0,
            })

    mapped_products = list(products_by_key.values())[:max_products]
    if map_products and mapped_products:
        catalog_text = format_rich_products_catalog_text(mapped_products)
        if catalog_text:
            page_sections.append(catalog_text)

    combined_text = '\n\n'.join(section for section in page_sections if section).strip()
    return {
        'final_url': final_url,
        'title': entry_title,
        'platform': platform,
        'text': combined_text,
        'products': mapped_products,
        'crawled_pages': crawled_pages[:100],
        'pages_crawled': len(crawled_pages),
        'discovered_urls': len(seen_candidates),
    }
