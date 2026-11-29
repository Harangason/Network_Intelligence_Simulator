"""Explicit native-model acceptance; the full offline gate reports this as skipped.

Run separately via run-isolated-tests.py with NIS_NATIVE_EMBEDDING_TEST=1.
The authored corpus is independent of the user's example projects.
"""
import json
import os
from pathlib import Path

import pytest

from backend.nis.engineering.knowledge import CanonicalKnowledgeService
from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.knowledge.embedding_roles import OllamaEmbeddingRole
from backend.nis.knowledge.postgres import fingerprint
from backend.nis.knowledge.transformers import LocalTransformerService

pytestmark = pytest.mark.skipif(os.environ.get('NIS_NATIVE_EMBEDDING_TEST') != '1',
                              reason='Explicit native embedding window required; offline gate does not load models.')

DOCUMENTS = (
    ('laboratory', 'Laboratory pH probe measures acidity in a liquid vessel.'),
    ('industrial', 'A programmable logic controller reads factory inputs and drives production outputs.'),
    ('medical', 'An infusion pump delivers a controlled drug dose to the patient.'),
    ('building', 'A room controller regulates ventilation using carbon dioxide and occupancy measurements.'),
    ('robot', 'Robot joint encoders report angular position to the arm servo controller.'),
    ('maritime', 'A bilge sensor detects accumulated water inside the hull and activates a drainage pump.'),
    ('aerospace', 'The flight controller estimates orientation from inertial sensors and stabilizes the drone.'),
    ('rail', 'An axle bearing monitor detects overheating and vibration in a railway bogie.'),
)
QUERIES = (
    ('laboratory', 'Which instrument reports how acidic the tank contents are?'),
    ('industrial', 'Automatisierungsrechner fuer die Produktionsanlage'),
    ('medical', 'Controlled administration of medicine to a sick person'),
    ('building', 'Regulate indoor air quality when people occupy the room'),
    ('robot', 'Rotational feedback for manipulator joints'),
    ('maritime', 'Remove flood water from the bottom of a boat'),
    ('aerospace', 'Keep a quadcopter attitude stable from gyroscope measurements'),
    ('rail', 'Train wheel bearing fault detection'),
)


def native_role():
    return OllamaEmbeddingRole(base_url='http://127.0.0.1:11436/v1', model='nomic-embed-text:latest',
        revision='0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f', dimensions=768,
        document_prefix='search_document: ', query_prefix='search_query: ', num_gpu=0, context_tokens=2048)


def test_native_semantic_retrieval_persistence_and_model_comparison():
    ids = {}
    with get_connection() as connection:
        for domain, text in DOCUMENTS:
            ids[domain] = str(connection.execute(
                "INSERT INTO engineering_hardware_nodes(project_id,name,description,domain) "
                "VALUES(%s,%s,%s,%s) RETURNING id", (current_project_id(), domain, text, domain)).fetchone()['id'])
    evidence = {'kind':'ISOLATED_SQL_PLUS_NATIVE_EMBEDDING_MODEL', 'corpus_sha256':fingerprint([DOCUMENTS, QUERIES]),
                'learned':[], 'hash_baseline':[]}
    for label, transformer in [('learned', native_role()), ('hash_baseline', LocalTransformerService())]:
        service = CanonicalKnowledgeService(transformer=transformer)
        for expected, query in QUERIES:
            response = service.search(query, limit=3)
            items = response['items']
            evidence[label].append({'expected':expected, 'correct':bool(items and items[0]['object_id']==ids[expected]),
                                    'top_ids':[item['object_id'] for item in items]})
        evidence[label+'_space'] = service.build().vectors.space
        if label == 'learned':
            for query in ('Write a recipe for lemon cake', 'What is the opening time of the bakery?'):
                assert service.search(query)['items'] == []
            reloaded = native_role()
            def forbidden_document_reembedding(texts):
                pytest.fail('Reload must reuse the persisted native document embeddings.')
            reloaded.embed = forbidden_document_reembedding
            assert CanonicalKnowledgeService(transformer=reloaded).search(QUERIES[0][1])['items']
            evidence['profile'] = transformer.embedding_manifest()
    output = os.environ.get('NIS_EMBEDDING_EVIDENCE_REPORT')
    if output:
        Path(output).write_text(json.dumps(evidence,indent=2)+'\n', encoding='utf8')
    assert sum(item['correct'] for item in evidence['learned']) == len(QUERIES), evidence
    assert sum(item['correct'] for item in evidence['learned']) >= sum(item['correct'] for item in evidence['hash_baseline'])
