"""Optional provider adapters. The local path requires no external services."""
import base64
import json
import logging
import os
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re
import httpx
from sqlalchemy import and_, or_, text
from .rag import embed

log = logging.getLogger('agentforge')
DIMENSIONS = 256

def embedding_model():
    provider = os.getenv('EMBEDDING_PROVIDER', 'local')
    if provider == 'openai': return 'openai:' + os.getenv('EMBEDDING_MODEL', 'text-embedding-3-small')
    return 'local:feature-hash-256'

async def embeddings(texts, model=None):
    import asyncio
    model = model or embedding_model()
    if model.startswith('local:'): return [embed(t, DIMENSIONS) for t in texts]
    key = os.getenv('OPENAI_API_KEY')
    if not key: raise ValueError('OpenAI embeddings require OPENAI_API_KEY.')
    if not texts:
        return []
    cleaned = [((t or '').replace('\x00', '').strip()[:12000] or ' ') for t in texts]
    batches: list[list[str]] = []
    cur_batch: list[str] = []
    cur_chars = 0
    for item in cleaned:
        if cur_batch and (len(cur_batch) >= 32 or cur_chars + len(item) > 40000):
            batches.append(cur_batch)
            cur_batch = []
            cur_chars = 0
        cur_batch.append(item)
        cur_chars += len(item)
    if cur_batch:
        batches.append(cur_batch)

    result = []
    async with httpx.AsyncClient(timeout=60) as client:
        for batch_inputs in batches:
            for retry in range(3):
                response = await client.post(
                    'https://api.openai.com/v1/embeddings',
                    headers={'Authorization': 'Bearer ' + key},
                    json={'model': model.split(':', 1)[1], 'input': batch_inputs, 'dimensions': DIMENSIONS},
                )
                if response.status_code in (429, 500, 502, 503, 504) and retry < 2:
                    await asyncio.sleep(1.5 * (retry + 1))
                    continue
                if response.status_code >= 400:
                    err_detail = ''
                    try:
                        err_detail = str(((response.json() or {}).get('error') or {}).get('message') or '').strip()
                    except ValueError:
                        pass
                    if 400 <= response.status_code < 500 and response.status_code != 429:
                        raise ValueError(f'Embedding provider error (HTTP {response.status_code}): {err_detail or "check OPENAI_API_KEY and EMBEDDING_MODEL"}')
                    response.raise_for_status()
                batch = sorted(response.json()['data'], key=lambda row: row['index'])
                vectors = [row['embedding'] for row in batch]
                if any(len(v) != DIMENSIONS for v in vectors):
                    raise ValueError('Embedding provider returned unexpected dimensions.')
                result.extend(vectors)
                break
    return result

async def hybrid_search(db, bot_id, query, extra_queries=None):
    from .database import Chunk, engine
    from .rag import retrieve, words
    models = [row[0] for row in db.query(Chunk.embedding_model).filter_by(bot_id=bot_id).distinct().all()]
    queries = []
    for cand in [query, *(extra_queries or [])]:
        val = (cand or '').strip()
        if val and val not in queries:
            queries.append(val)
    if not queries:
        return []
    best_by_id = {}
    for model in models:
        vecs = await embeddings(queries, model)
        for q_text, query_vector in zip(queries, vecs):
            if engine.dialect.name == 'postgresql':
                # Indexed candidate retrieval using vector cosine distance and OR-based FTS keywords so extra question words never block a match.
                vector_ids = [r[0] for r in db.execute(text('SELECT id FROM chunks WHERE bot_id = :bot AND embedding_model = :model ORDER BY embedding <=> CAST(:vector AS vector) LIMIT 50'), {'bot':bot_id,'model':model,'vector':json.dumps(query_vector)})]
                content_terms = [re.sub(r"[:&|!*()'\s]+", '', t) for t in words(q_text)]
                content_terms = [t for t in content_terms if t][:8]
                keyword_ids = []
                if content_terms:
                    or_tsquery = ' | '.join(content_terms)
                    keyword_ids = [r[0] for r in db.execute(text("SELECT id FROM chunks WHERE bot_id = :bot AND embedding_model = :model AND (to_tsvector('simple', content) @@ to_tsquery('simple', :tsq) OR to_tsvector('english', content) @@ plainto_tsquery('english', :query)) LIMIT 50"), {'bot':bot_id,'model':model,'tsq':or_tsquery,'query':q_text})]
                candidates = db.query(Chunk).filter(Chunk.bot_id == bot_id, Chunk.id.in_(set(vector_ids + keyword_ids))).all()
            else:
                candidates = db.query(Chunk).filter_by(bot_id=bot_id, embedding_model=model).all()
            for hit in retrieve(q_text, candidates, limit=50, query_vector=query_vector):
                cid = hit['chunk'].id
                if cid not in best_by_id or hit['confidence'] > best_by_id[cid]['confidence']:
                    best_by_id[cid] = hit
    return sorted(best_by_id.values(), key=lambda h:h['confidence'], reverse=True)[:50]

FULL_CONTEXT_CHUNK_LIMIT = max(1, int(os.getenv('FULL_CONTEXT_CHUNK_LIMIT', '8')))

def _expand_with_neighbors(db, bot_id, selected_hits, max_chunks=10):
    """Expand top seed hits with immediate neighboring chunks in reading order without external API cost."""
    if not selected_hits:
        return []
    from .database import Chunk

    summary_hits = [h for h in selected_hits if h['chunk'].ordinal < 0]
    content_hits = [h for h in selected_hits if h['chunk'].ordinal >= 0]
    if not content_hits:
        return summary_hits[:max_chunks]

    doc_best_conf = {}
    for h in content_hits:
        did = h['chunk'].document_id
        doc_best_conf[did] = max(doc_best_conf.get(did, 0.0), h['confidence'])

    seed_hits = content_hits[:4]
    needed_by_doc = {}
    for h in seed_hits:
        c = h['chunk']
        for neighbor_ord in (c.ordinal - 1, c.ordinal + 1):
            if neighbor_ord >= 0:
                needed_by_doc.setdefault(c.document_id, {})[neighbor_ord] = max(
                    needed_by_doc.get(c.document_id, {}).get(neighbor_ord, 0.0),
                    h['confidence'] * 0.9,
                )

    neighbor_map = {}
    if needed_by_doc:
        filters = [and_(Chunk.document_id == did, Chunk.ordinal.in_(list(ords.keys()))) for did, ords in needed_by_doc.items()]
        for neighbor in db.query(Chunk).filter(Chunk.bot_id == bot_id, Chunk.ordinal >= 0, or_(*filters)).all():
            neighbor_map[(neighbor.document_id, neighbor.ordinal)] = neighbor

    by_id = {}
    for h in summary_hits:
        if len(by_id) >= max_chunks:
            break
        by_id[h['chunk'].id] = h

    for h in seed_hits:
        if len(by_id) >= max_chunks:
            break
        c = h['chunk']
        by_id.setdefault(c.id, h)
        for neighbor_ord in (c.ordinal - 1, c.ordinal + 1):
            if len(by_id) >= max_chunks:
                break
            neighbor = neighbor_map.get((c.document_id, neighbor_ord))
            if neighbor and neighbor.id not in by_id:
                conf = needed_by_doc[c.document_id].get(neighbor_ord, 0.0)
                by_id[neighbor.id] = {'chunk': neighbor, 'bm25': 0.0, 'cosine': 0.0, 'confidence': conf}

    for h in content_hits[4:]:
        if len(by_id) >= max_chunks:
            break
        by_id.setdefault(h['chunk'].id, h)

    merged = list(by_id.values())
    summaries = sorted([h for h in merged if h['chunk'].ordinal < 0], key=lambda h: h['chunk'].document_id)
    contents = sorted(
        [h for h in merged if h['chunk'].ordinal >= 0],
        key=lambda h: (-doc_best_conf.get(h['chunk'].document_id, 0.0), h['chunk'].document_id, h['chunk'].ordinal),
    )
    return (summaries + contents)[:max_chunks]

async def retrieve_bot_context(db, bot_id, query, threshold, limit=10, extra_queries=None):
    """Tiered retrieval: full ordered context for small agents, hybrid + summary + neighbors for large docs."""
    from .database import Chunk
    from .rag import WHOLE_DOC_QUERY, rerank, retrieve

    content_count = db.query(Chunk).filter(Chunk.bot_id == bot_id, Chunk.ordinal >= 0).count()
    if content_count == 0:
        return []

    queries = []
    for cand in [query, *(extra_queries or [])]:
        val = (cand or '').strip()
        if val and val not in queries:
            queries.append(val)
    primary_query = queries[1] if len(queries) > 1 and not query.isascii() else (queries[1] if len(queries) > 1 else query)
    is_whole_doc = any(WHOLE_DOC_QUERY.search(q) for q in queries)

    if content_count <= FULL_CONTEXT_CHUNK_LIMIT:
        all_chunks = (
            db.query(Chunk)
            .filter(Chunk.bot_id == bot_id, Chunk.ordinal >= 0)
            .order_by(Chunk.document_id.asc(), Chunk.ordinal.asc())
            .all()
        )
        score_by_id = {}
        models = list(dict.fromkeys(c.embedding_model for c in all_chunks))
        for model in models:
            model_chunks = [c for c in all_chunks if c.embedding_model == model]
            vecs = await embeddings(queries, model)
            for q_text, query_vector in zip(queries, vecs):
                for hit in retrieve(q_text, model_chunks, limit=len(model_chunks), query_vector=query_vector):
                    cid = hit['chunk'].id
                    if cid not in score_by_id or hit['confidence'] > score_by_id[cid]['confidence']:
                        score_by_id[cid] = hit
        scored = sorted(score_by_id.values(), key=lambda h: h['confidence'], reverse=True)
        best_confidence = max((h['confidence'] for h in scored), default=0.0)
        if best_confidence < threshold and not is_whole_doc:
            return [h for h in scored if h['confidence'] >= min(0.12, threshold)]
        ordered_hits = []
        for c in all_chunks:
            hit = dict(score_by_id.get(c.id) or {'chunk': c, 'bm25': 0.0, 'cosine': 0.0, 'confidence': 0.0})
            if is_whole_doc and best_confidence < threshold and c.id == all_chunks[0].id:
                hit['confidence'] = max(hit['confidence'], threshold)
            ordered_hits.append(hit)
        return ordered_hits

    hits = await hybrid_search(db, bot_id, query, extra_queries=extra_queries)
    raw_by_id = {h['chunk'].id: h for h in hits}
    try:
        reranked = await rerank(primary_query, hits[:24])
    except httpx.HTTPError:
        reranked = hits[:8]
    min_floor = min(0.12, threshold)
    filtered = [h for h in reranked if h['confidence'] >= min_floor]

    if is_whole_doc:
        summary_chunks = (
            db.query(Chunk)
            .filter(Chunk.bot_id == bot_id, Chunk.ordinal < 0)
            .order_by(Chunk.document_id.asc())
            .limit(4)
            .all()
        )
        if summary_chunks:
            scored_summaries = retrieve(primary_query, summary_chunks, limit=len(summary_chunks))
            existing_ids = {h['chunk'].id for h in filtered}
            max_conf = max((h['confidence'] for h in filtered), default=0.0)
            for s in scored_summaries:
                entry = raw_by_id.get(s['chunk'].id) or s
                if max_conf < threshold:
                    entry = dict(entry, confidence=max(entry['confidence'], threshold))
                if entry['chunk'].id not in existing_ids:
                    filtered.insert(0, entry)
                    existing_ids.add(entry['chunk'].id)

    confidence = max((h['confidence'] for h in filtered), default=0.0)
    if confidence < threshold:
        return filtered
    return _expand_with_neighbors(db, bot_id, filtered, max_chunks=max(limit, 10))

async def export_trace(trace_id, bot_id, input_text, output_text, metadata):
    public, secret = os.getenv('LANGFUSE_PUBLIC_KEY'), os.getenv('LANGFUSE_SECRET_KEY')
    if not public or not secret: return
    # Langfuse Cloud's legacy /api/public/ingestion endpoint has been sunset.
    # Use OTLP/HTTP JSON and the v4 ingestion header instead.
    now = datetime.now(timezone.utc)
    try: latency_ms = max(0, float(metadata.get('latency_ms') or 0))
    except (TypeError, ValueError): latency_ms = 0
    start = now - timedelta(milliseconds=latency_ms)
    trace_hex = str(trace_id).replace('-', '').lower()
    if len(trace_hex) != 32 or any(c not in '0123456789abcdef' for c in trace_hex):
        trace_hex = uuid.uuid5(uuid.NAMESPACE_URL, str(trace_id)).hex
    root_span_id = uuid.uuid4().hex[:16]

    def attr(key, value):
        if isinstance(value, bool): typed = {'boolValue': value}
        elif isinstance(value, int): typed = {'intValue': str(value)}
        elif isinstance(value, float): typed = {'doubleValue': value}
        elif isinstance(value, list): typed = {'arrayValue': {'values': [{'stringValue': str(item)} for item in value]}}
        else: typed = {'stringValue': str(value)}
        return {'key': key, 'value': typed}

    def span(span_id, name, span_start, span_end, attrs):
        result = {'traceId': trace_hex, 'spanId': span_id,
                  'name': name, 'kind': 1,
                  'startTimeUnixNano': str(int(span_start.timestamp() * 1_000_000_000)),
                  'endTimeUnixNano': str(int(span_end.timestamp() * 1_000_000_000)),
                  'attributes': [attr(key, value) for key, value in attrs.items()]}
        return result

    common = {
        'langfuse.trace.name': 'agentforge.chat',
        'langfuse.trace.tags': ['agentforge', bot_id],
        'langfuse.trace.metadata.bot_id': bot_id,
    }
    generation_attrs = {**common,
        'langfuse.observation.type': 'generation',
        'langfuse.observation.input': json.dumps(input_text, ensure_ascii=False),
        'langfuse.observation.output': json.dumps(output_text, ensure_ascii=False),
        'langfuse.observation.model.name': metadata.get('model') or 'unknown',
        'langfuse.observation.usage_details': json.dumps({'total': metadata.get('tokens', 0)}),
        'langfuse.observation.cost_details': json.dumps({'total': float(metadata.get('cost_cents') or 0) / 100}),
        'langfuse.observation.metadata.confidence': metadata.get('confidence', 0),
        'langfuse.observation.metadata.abstained': metadata.get('abstained', False),
    }
    payload = {'resourceSpans': [{'scopeSpans': [{'spans': [
        span(root_span_id, 'agentforge.chat', start, now, generation_attrs),
    ]}]}]}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.post(os.getenv('LANGFUSE_HOST','https://cloud.langfuse.com').rstrip('/')+'/api/public/otel/v1/traces', auth=(public,secret), headers={'x-langfuse-ingestion-version':'4'}, json=payload)
            response.raise_for_status()
    except httpx.HTTPError:
        log.warning('Langfuse trace export failed; local trace remains available.')

def store_raw(document_id, name, raw):
    bucket = os.getenv('S3_BUCKET')
    if not bucket: return ''
    import boto3
    client = boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL') or None)
    prefix = os.getenv('S3_KEY_PREFIX', 'documents').strip('/')
    key = '/'.join(part for part in (prefix, document_id, name) if part)
    extra = {} if os.getenv('S3_ENDPOINT_URL') else {'ServerSideEncryption':'AES256'}
    client.put_object(Bucket=bucket, Key=key, Body=raw, ContentType='application/octet-stream', **extra)
    return 's3://' + bucket + '/' + key

_LOCAL_MIME = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
}


def _local_assets_root() -> Path:
    root = Path(os.getenv('UPLOAD_DIR') or (Path(__file__).resolve().parents[2] / 'data' / 'uploads')).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _store_agent_asset(bot_id: str, folder: str, extension: str, raw: bytes, content_type: str) -> str:
    clean_ext = (extension or 'png').lstrip('.').lower()
    bucket = os.getenv('S3_BUCKET')
    if bucket:
        import boto3
        client = boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL') or None)
        key = f'agent-assets/{bot_id}/{folder}/{uuid.uuid4().hex}.{clean_ext}'
        extra = {'ContentType': content_type, 'CacheControl': 'public, max-age=3600'}
        if not os.getenv('S3_ENDPOINT_URL'):
            extra['ServerSideEncryption'] = 'AES256'
        client.put_object(Bucket=bucket, Key=key, Body=raw, **extra)
        return f's3://{bucket}/{key}'

    root = _local_assets_root()
    target_dir = (root / 'agent-assets' / bot_id / folder).resolve()
    target_dir.relative_to(root)
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f'{uuid.uuid4().hex}.{clean_ext}'
    (target_dir / filename).write_bytes(raw)
    return f'local://agent-assets/{bot_id}/{folder}/{filename}'


def _read_agent_asset(uri: str, folder: str | None = None) -> tuple[bytes, str]:
    if uri.startswith('local://agent-assets/'):
        rel = uri[len('local://'):]
        if folder and f'/{folder}/' not in rel:
            raise FileNotFoundError('Asset not found')
        root = _local_assets_root()
        target = (root / rel).resolve()
        target.relative_to(root)
        if not target.is_file():
            raise FileNotFoundError('Asset file not found')
        return target.read_bytes(), _LOCAL_MIME.get(target.suffix.lower(), 'application/octet-stream')

    bucket = os.getenv('S3_BUCKET')
    expected_prefix = f's3://{bucket}/agent-assets/'
    if not bucket or not uri.startswith(expected_prefix):
        raise FileNotFoundError('Asset object not found')
    _, _, object_path = uri.partition(f's3://{bucket}/')
    if folder and f'/{folder}/' not in object_path:
        raise FileNotFoundError('Asset object not found')
    import boto3
    response = boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL') or None).get_object(Bucket=bucket, Key=object_path)
    return response['Body'].read(), response.get('ContentType', 'application/octet-stream')


def store_widget_logo(bot_id, extension, raw, content_type):
    return _store_agent_asset(bot_id, 'logos', extension, raw, content_type)


def read_widget_logo(uri):
    return _read_agent_asset(uri, 'logos')


def store_widget_launcher_icon(bot_id, extension, raw, content_type):
    return _store_agent_asset(bot_id, 'launchers', extension, raw, content_type)


def read_widget_launcher_icon(uri):
    return _read_agent_asset(uri, 'launchers')


def store_site_logo(raw):
    bucket = os.getenv('S3_BUCKET')
    if not bucket: raise RuntimeError('S3_BUCKET is not configured')
    import boto3, uuid
    client = boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL') or None)
    key = f'site-assets/branding/{uuid.uuid4().hex}.png'
    extra = {'ContentType':'image/png','CacheControl':'public, max-age=3600'}
    if not os.getenv('S3_ENDPOINT_URL'): extra['ServerSideEncryption'] = 'AES256'
    client.put_object(Bucket=bucket,Key=key,Body=raw,**extra)
    return f's3://{bucket}/{key}'

def read_site_logo(uri):
    bucket = os.getenv('S3_BUCKET')
    if not bucket or not uri.startswith(f's3://{bucket}/site-assets/branding/'):
        raise FileNotFoundError('Site logo not found')
    import boto3
    _, _, key = uri.partition(f's3://{bucket}/')
    response = boto3.client('s3',endpoint_url=os.getenv('S3_ENDPOINT_URL') or None).get_object(Bucket=bucket,Key=key)
    return response['Body'].read(),response.get('ContentType','application/octet-stream')

def delete_widget_logo(uri):
    if uri.startswith('local://agent-assets/'):
        root = _local_assets_root()
        target = (root / uri[len('local://'):]).resolve()
        try:
            target.relative_to(root)
            if target.is_file():
                target.unlink()
        except Exception:
            pass
        return
    bucket = os.getenv('S3_BUCKET')
    if not bucket or not uri.startswith(f's3://{bucket}/agent-assets/'):
        return
    import boto3
    _, _, object_path = uri.partition(f's3://{bucket}/')
    boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL') or None).delete_object(Bucket=bucket, Key=object_path)
