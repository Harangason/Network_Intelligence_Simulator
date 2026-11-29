"""Provider contract tests; these mocks are not native embedding-model evidence."""
import pytest

from backend.nis.knowledge.embedding_roles import OllamaEmbeddingRole, configured_embedding_role
from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable
from backend.nis.knowledge.transformers import LocalTransformerService
from backend.nis.knowledge.semantic_vocabulary import EngineeringSemanticVocabulary, SemanticConcept


def role():
    return OllamaEmbeddingRole(base_url='http://ai-gateway:11436/v1', model='embedding-model:fixed',
                               revision='a'*64, dimensions=3)


def test_actual_vocabulary_configuration_is_bound_to_the_embedding_space():
    a = LocalTransformerService(vocabulary=EngineeringSemanticVocabulary((SemanticConcept('one',('alpha',)),)))
    b = LocalTransformerService(vocabulary=EngineeringSemanticVocabulary((SemanticConcept('one',('beta',)),)))
    assert a.embedding_manifest() != b.embedding_manifest()


def test_embedding_role_keeps_generation_and_reranking_separate(monkeypatch):
    adapter = role()
    requests = []
    def response(path, payload=None):
        requests.append((path, payload))
        if path == '/api/tags':
            return {'models': [{'name':adapter.model_name, 'digest':'a'*64}]}
        return {'model':adapter.model_name, 'embeddings':[[3,0,4]]}
    monkeypatch.setattr(adapter, '_json', response)
    assert adapter.embed(['source data']) == [[.6,0,.8]]
    assert requests[1][1]['truncate'] is False
    assert requests[1][1]['dimensions'] == 3
    assert [item[0] for item in requests] == ['/api/tags', '/api/embed', '/api/tags']
    assert adapter.rerank('pressure', [{'object_id':'a','text':'pressure','score':1}])[0]['reranker_model'] == 'local-evidence-score-v1'


@pytest.mark.parametrize('result', [
    {'model':'other', 'embeddings':[[1,0,0]]},
    {'model':'embedding-model:fixed', 'embeddings':[[1,0]]},
    {'model':'embedding-model:fixed', 'embeddings':[[float('nan'),0,0]]},
    {'model':'embedding-model:fixed', 'embeddings':[[0,0,0]]},
])
def test_embedding_model_shape_and_revision_fail_closed(monkeypatch, result):
    adapter = role()
    monkeypatch.setattr(adapter, '_json', lambda path,payload=None:
        {'models':[{'name':adapter.model_name,'digest':'a'*64}]} if path=='/api/tags' else result)
    with pytest.raises(KnowledgeIndexUnavailable):
        adapter.embed(['untrusted source'])


def test_model_replacement_during_request_discards_result(monkeypatch):
    adapter, calls = role(), []
    def response(path, payload=None):
        calls.append(path)
        return {'models':[{'name':adapter.model_name,'digest':('b' if len(calls)>1 else 'a')*64}]} \
            if path=='/api/tags' else {'model':adapter.model_name,'embeddings':[[1,0,0]]}
    monkeypatch.setattr(adapter, '_json', response)
    with pytest.raises(KnowledgeIndexUnavailable, match='revision'):
        adapter.embed(['source'])


def test_unknown_provider_and_incomplete_opt_in_do_not_activate_another_model(monkeypatch):
    monkeypatch.setenv('NIS_EMBEDDING_PROVIDER','unknown')
    with pytest.raises(ValueError):
        configured_embedding_role()
    monkeypatch.setenv('NIS_EMBEDDING_PROVIDER','ollama')
    monkeypatch.setenv('NIS_EMBEDDING_BASE_URL','http://remote.example:11436/v1')
    with pytest.raises(ValueError):
        configured_embedding_role()


def test_source_chunking_is_complete_utf8_and_query_prefix_is_independent(monkeypatch):
    adapter = OllamaEmbeddingRole(base_url='http://ai-gateway:11436/v1', model='fixed',
        revision='a'*64, dimensions=3, context_tokens=512,
        document_prefix='search_document: ', query_prefix='search_query: ')
    sent = []
    def response(path, payload=None):
        if path == '/api/tags':
            return {'models':[{'name':'fixed','digest':'a'*64}]}
        sent.extend(payload['input'])
        assert payload['options']['num_gpu'] == 0 and payload['truncate'] is False
        return {'model':'fixed','embeddings':[[1,0,0] for _ in payload['input']]}
    monkeypatch.setattr(adapter, '_json', response)
    source = 'Stellgröße 温度 – unveränderte Originalquelle. '*100
    assert adapter.embed([source]) == [[1,0,0]]
    chunks = [item.removeprefix('search_document: ') for item in sent]
    assert ''.join(chunks) == source
    assert all(len(chunk.encode()) <= adapter.chunk_bytes for chunk in chunks)
    sent.clear()
    adapter.embed_query('Wie warm ist es?')
    assert sent == ['search_query: Wie warm ist es?']
