"""Configure an embedding role independently from generation and reranking."""
from __future__ import annotations

import json
from math import isfinite, sqrt
from hashlib import sha256
from pathlib import Path
import os
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable
from backend.nis.knowledge.transformers import LocalTransformerService, TransformerService


class EvidenceScoreReranker:
    """Preserve admitted semantic evidence instead of replacing it with a hash model."""
    model_name = 'local-evidence-score-v1'

    def rerank(self, query, candidates, *, limit=20):
        ranked = []
        for candidate in candidates:
            semantic = float((candidate.get('score_parts') or {}).get('vector', 0.0))
            score = .7*float(candidate.get('score') or 0.0) + .3*max(0.0, semantic)
            ranked.append({**candidate, 'score':round(score,8), 'reranker_model':self.model_name})
        return sorted(ranked, key=lambda item:(-item['score'],str(item.get('object_id') or '')))[:limit]


class OllamaEmbeddingRole(TransformerService):
    """Explicit opt-in; never downloads a model or changes a generation setting."""
    def __init__(self, *, base_url, model, revision, dimensions, reranker=None,
                 document_prefix='', query_prefix='', context_tokens=2048, num_gpu=0,
                 minimum_semantic_similarity=0.5):
        endpoint = urlparse(base_url)
        if (endpoint.scheme not in {'http', 'https'} or endpoint.username or endpoint.password
                or endpoint.query or endpoint.fragment
                or endpoint.hostname not in {'localhost', '127.0.0.1', 'host.docker.internal', 'ai-gateway'}
                or endpoint.port not in {11434, 11436} or endpoint.path not in {'', '/', '/v1', '/v1/'}):
            raise ValueError('The embedding role requires an explicit local NIS/Ollama endpoint.')
        if not model or not re.fullmatch('[0-9a-f]{64}', revision) or dimensions < 1:
            raise ValueError('Embedding model, immutable revision and dimensions are mandatory.')
        self.base_url = base_url.rstrip('/').removesuffix('/v1')
        self.model_name, self.revision, self.dimensions = model, revision, dimensions
        self.reranker = reranker or EvidenceScoreReranker()
        self.classifier = LocalTransformerService()
        self.document_prefix, self.query_prefix = document_prefix, query_prefix
        self.context_tokens, self.num_gpu = int(context_tokens), int(num_gpu)
        if self.context_tokens < 512 or self.num_gpu < 0 or not 0 <= minimum_semantic_similarity <= 1:
            raise ValueError('Invalid embedding context, device or similarity configuration.')
        self.minimum_semantic_similarity = minimum_semantic_similarity
        self.chunk_bytes = self.context_tokens - 256 - max(len(document_prefix.encode()), len(query_prefix.encode()))
        if self.chunk_bytes < 128:
            raise ValueError('Embedding prefix leaves no safe source chunk budget.')

    def _json(self, path, payload=None):
        from backend.nis.agent.tools.cancellation import check_document_request
        check_document_request()
        request = Request(self.base_url + path,
                          data=json.dumps(payload).encode() if payload is not None else None,
                          headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request, timeout=60) as response:
                data = response.read(16*1024*1024 + 1)
                if len(data) > 16*1024*1024:
                    raise ValueError('Embedding response exceeds its explicit byte budget.')
                check_document_request()
                return json.loads(data)
        except Exception as error:
            raise KnowledgeIndexUnavailable('The configured embedding role is unavailable; no fallback model was selected.') from error

    def _verify_revision(self):
        records = self._json('/api/tags').get('models') or []
        if not any(self.model_name in {row.get('name'), row.get('model')}
                   and row.get('digest') == self.revision for row in records):
            raise KnowledgeIndexUnavailable('The configured embedding model revision is absent or changed.')

    def embedding_manifest(self):
        return {'role': 'embedding', 'provider': 'ollama', 'model': self.model_name,
                'revision': self.revision, 'dimensions': self.dimensions,
                'metric': 'cosine', 'normalization': 'client-l2-v1', 'implementation': 'ollama-embed-v1',
                'document_prefix': self.document_prefix, 'query_prefix': self.query_prefix,
                'context_tokens': self.context_tokens, 'num_gpu': self.num_gpu,
                'chunking': 'complete-utf8-byte-weighted-pool-v1', 'chunk_bytes': self.chunk_bytes,
                'implementation_sha256': sha256(Path(__file__).read_bytes()).hexdigest()}

    def embed(self, texts):
        return self._embed(texts, self.document_prefix)

    def embed_query(self, query):
        return self._embed([query], self.query_prefix)[0]

    def _embed(self, texts, prefix):
        if not texts:
            return []
        chunks, owners, weights = [], [], []
        for owner, text in enumerate(texts):
            remaining = str(text).encode()
            if not remaining or len(remaining) > 1024*1024:
                raise KnowledgeIndexUnavailable('Embedding sources must contain 1 to 1048576 UTF-8 bytes.')
            while remaining:
                end = min(len(remaining), self.chunk_bytes)
                while True:
                    try:
                        part = remaining[:end].decode('utf8')
                        break
                    except UnicodeDecodeError:
                        end -= 1
                chunks.append(prefix + part); owners.append(owner); weights.append(end)
                remaining = remaining[end:]
        self._verify_revision()
        vectors = []
        for start in range(0, len(chunks), 16):
            batch = chunks[start:start+16]
            result = self._json('/api/embed', {'model': self.model_name, 'input': batch,
                'truncate': False, 'dimensions': self.dimensions, 'keep_alive':'5m',
                'options': {'num_gpu':self.num_gpu, 'num_ctx':self.context_tokens}})
            rows = result.get('embeddings') or []
            if (result.get('model') != self.model_name or len(rows) != len(batch)
                    or any(len(row) != self.dimensions or not all(type(value) in {int,float} and isfinite(value)
                               for value in row) for row in rows)):
                raise KnowledgeIndexUnavailable('Embedding response does not match its model-space contract.')
            vectors.extend(rows)
        self._verify_revision()
        pooled = [[0.0]*self.dimensions for _ in texts]
        for row, owner, weight in zip(vectors, owners, weights, strict=True):
            norm = sqrt(sum(value**2 for value in row))
            if not norm:
                raise KnowledgeIndexUnavailable('The embedding provider returned an empty vector direction.')
            for index, value in enumerate(row):
                pooled[owner][index] += weight * value/norm
        normalized = []
        for row in pooled:
            norm = sqrt(sum(float(value)**2 for value in row))
            if not norm:
                raise KnowledgeIndexUnavailable('The embedding provider returned an empty vector direction.')
            normalized.append([float(value)/norm for value in row])
        return normalized

    def rerank(self, query, candidates, *, limit=20):
        return self.reranker.rerank(query, candidates, limit=limit)

    def classify(self, text, labels):
        return self.classifier.classify(text, labels)


def configured_embedding_role():
    provider = os.environ.get('NIS_EMBEDDING_PROVIDER', 'local-hash').strip()
    dimensions = int(os.environ.get('NIS_EMBEDDING_DIMENSIONS', '256'))
    if provider == 'local-hash':
        return LocalTransformerService(dimensions=dimensions)
    if provider == 'ollama':
        return OllamaEmbeddingRole(
            base_url=os.environ.get('NIS_EMBEDDING_BASE_URL', ''),
            model=os.environ.get('NIS_EMBEDDING_MODEL', ''),
            revision=os.environ.get('NIS_EMBEDDING_REVISION', ''), dimensions=dimensions,
            document_prefix=os.environ.get('NIS_EMBEDDING_DOCUMENT_PREFIX',''),
            query_prefix=os.environ.get('NIS_EMBEDDING_QUERY_PREFIX',''),
            context_tokens=int(os.environ.get('NIS_EMBEDDING_CONTEXT_TOKENS','2048')),
            num_gpu=int(os.environ.get('NIS_EMBEDDING_NUM_GPU','0')),
            minimum_semantic_similarity=float(os.environ.get('NIS_EMBEDDING_MIN_SIMILARITY','0.5')))
    raise ValueError('Unknown embedding provider; no implicit model fallback is permitted.')
