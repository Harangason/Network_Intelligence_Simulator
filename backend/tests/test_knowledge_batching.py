"""Equivalent exact language features and fully checked graph paths, no clocks."""
from copy import deepcopy

import pytest

from backend.nis.knowledge import EngineeringSemanticVocabulary, LocalTransformerService
from backend.nis.knowledge import HybridRetrievalService, KnowledgeDocument, LocalGraphStore
from backend.nis.knowledge.semantic_vocabulary import ENGINEERING_CONCEPTS



class ReferenceVocabulary(EngineeringSemanticVocabulary):
    """The established literal contiguous-token implementation remains the oracle."""


def test_alias_features_vectors_and_ranking_equal_literal_reference():
    texts = ['', 'unbekanntes Wort', 'Druck Temperatur', 'CAN tool FD', 'CAN FD',
        'object_id\r\nHAS_INTERFACE', 'Verbinde ECU mit Schnittstelle',
        'a a a', 'Control_SurfaceControl', 'measures motor current',
        'Bilgenüberwachung – Druck, Temperatur; ship navigation',
        *[alias for concept in ENGINEERING_CONCEPTS for alias in concept.aliases]]
    actual, reference = EngineeringSemanticVocabulary(), ReferenceVocabulary()
    for text in texts:
        assert actual.concept_weights(text) == reference.concept_weights(text)
        assert actual.lexical_features(text) == reference.lexical_features(text)
        assert actual.vector_features(text) == reference.vector_features(text)
    a = LocalTransformerService(dimensions=64, vocabulary=actual)
    b = LocalTransformerService(dimensions=64, vocabulary=reference)
    assert a.embed(texts) == b.embed(texts)
    candidates = [{'object_id': str(index), 'text': text, 'score': 0.3} for index, text in enumerate(texts[:12])]
    assert a.rerank('CAN FD Schnittstelle', candidates) == b.rerank('CAN FD Schnittstelle', candidates)


def test_default_alias_matching_does_not_rescan_every_phrase(monkeypatch):
    vocabulary = EngineeringSemanticVocabulary()
    expected = ReferenceVocabulary().concept_weights(' '.join(alias for c in ENGINEERING_CONCEPTS for alias in c.aliases))
    calls = []
    original = vocabulary._contains
    def counted(tokens, alias):
        calls.append(alias)
        return original(tokens, alias)
    monkeypatch.setattr(vocabulary, '_contains', counted)
    assert vocabulary.concept_weights(' '.join(alias for c in ENGINEERING_CONCEPTS for alias in c.aliases)) == expected
    assert not calls, 'Default matching repeatedly rescanned the same token text.'


def test_custom_vocabulary_matching_is_still_used():
    class Custom(EngineeringSemanticVocabulary):
        calls = 0
        def _contains(self, tokens, alias):
            self.calls += 1
            return False
    vocabulary = Custom()
    assert vocabulary.concept_weights('HardwareNode Interface CAN FD') == {}
    assert vocabulary.calls > 0


class RecordedGraph(LocalGraphStore):
    def __init__(self):
        super().__init__()
        self.reads = []
        self.inject_missing_path = False
    def search_entities(self, query, *, limit=20):
        return []
    def get_subgraph(self, node_ids, *, depth=1):
        self.reads.append((list(node_ids), depth))
        return super().get_subgraph(node_ids, depth=depth)
    def traverse(self, start_id, *, max_depth=2, edge_types=None):
        rows = super().traverse(start_id, max_depth=max_depth, edge_types=edge_types)
        if self.inject_missing_path and start_id == 'root' and max_depth > 0:
            rows.append({'node': deepcopy(self._nodes['orphan']), 'edge': {'id': 'forged', 'type': 'PROVIDES'},
                'distance': 2, 'path': ['root', 'absent', 'orphan'], 'edge_path': ['fake1', 'fake2']})
        return rows


def graph_service():
    graph = RecordedGraph()
    service = HybridRetrievalService(graph_store=graph, transformer=LocalTransformerService(dimensions=64))
    for name in ['root', *['leaf'+str(i) for i in range(10)], 'private', 'behind-private', 'orphan']:
        service.index(KnowledgeDocument(object_id=name, object_type='Signal', text=name+' signal',
            source_id='source', domain='private' if name == 'private' else 'public', approval_state='approved'))
    for index in range(10):
        service.add_relation('root', 'leaf'+str(index), 'PROVIDES', relation_id='edge'+str(index))
    service.add_relation('root', 'private', 'PROVIDES', relation_id='private-edge')
    service.add_relation('private', 'behind-private', 'PROVIDES', relation_id='hidden-path')
    return service, graph


@pytest.mark.parametrize('filters', [None, {'domain': 'public'}])
def test_graph_paths_are_complete_filtered_and_read_in_one_batch(filters):
    service, graph = graph_service()
    rows = service.retrieve('signal', selected_object_ids=['root'], filters=filters, graph_depth=3, limit=30)
    by_id = {row['object_id']: row for row in rows}
    for index in range(10):
        row = by_id['leaf'+str(index)]
        assert 'graph' in row['retrieval_sources']
        assert row['graph_path'] == ['root', 'leaf'+str(index)]
    if filters:
        assert 'private' not in by_id
        assert 'graph' not in by_id.get('behind-private', {}).get('retrieval_sources', [])
    assert len(graph.reads) == 2, 'Every graph path reread its nodes independently.'


def test_missing_intermediate_node_cannot_grant_graph_context():
    service, graph = graph_service()
    graph.inject_missing_path = True
    rows = service.retrieve('signal', selected_object_ids=['root'], graph_depth=3, limit=30)
    assert all(row['object_id'] != 'orphan' or 'graph' not in row['retrieval_sources'] for row in rows)
