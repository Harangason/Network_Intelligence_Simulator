"""Neutral concept and literal-source contracts; no model or SQL calls."""
import pytest
import asyncio
from backend.nis.intelligence.engineering.semantic_intelligence.ontology import ConceptOntology
from backend.nis.intelligence.engineering.semantic_intelligence.models import SemanticConcept
from backend.nis.knowledge.ingestion import EngineeringChunker, KnowledgeIngestionPipeline
from backend.nis.knowledge.retrieval import HybridRetrievalService,EngineeringContextBuilder
from backend.nis.engineering.knowledge import validate_knowledge_source,knowledge_term_candidates


def test_independent_knowledge_worker_keeps_cancellation_without_borrowing_request_context(monkeypatch):
    from backend.nis.engineering.knowledge import load_planning_knowledge
    from backend.nis.agent.tools.cancellation import RunCancellation,active_document_request
    control=RunCancellation('knowledge-worker','test')
    seen=[]
    class Knowledge:
        def planning_context(self,query,**kwargs):
            assert active_document_request.get() is control
            seen.append(query)
            return {'status':'NO_MATCH'}
    monkeypatch.setattr('backend.nis.engineering.knowledge.CanonicalKnowledgeService',Knowledge)
    token=active_document_request.set(control)
    try:
        assert load_planning_knowledge('first')['status']=='NO_MATCH'
        control.cancelled.set()
        with pytest.raises(asyncio.CancelledError):load_planning_knowledge('canceled')
        assert seen==['first']
    finally:active_document_request.reset(token);control.close()


def test_canceled_embedding_request_never_dispatches_http(monkeypatch):
    from backend.nis.agent.tools.cancellation import RunCancellation,active_document_request
    from backend.nis.knowledge.embedding_roles import OllamaEmbeddingRole
    control=RunCancellation('embedding-worker','test');control.cancelled.set()
    token=active_document_request.set(control)
    monkeypatch.setattr('backend.nis.knowledge.embedding_roles.urlopen',lambda *a,**k:pytest.fail('Canceled HTTP must not start.'))
    try:
        role=OllamaEmbeddingRole(base_url='http://127.0.0.1:11436/v1',model='test',revision='0'*64,dimensions=64)
        with pytest.raises(asyncio.CancelledError):role.embed(['private source'])
    finally:active_document_request.reset(token);control.close()


@pytest.mark.parametrize('word,identity',[('Druck','PRESSURE'),('Spannung','VOLTAGE'),
    ('ADAS','DRIVER_ASSISTANCE'),('Leitwerksteuerung','CONTROL_SURFACE_CONTROL'),
    ('Bilgenüberwachung','INDUSTRY_TOPIC_BILGE')])
def test_aliases_keep_stable_concepts_without_physical_authority(word,identity):
    ontology=ConceptOntology();concept=ontology.resolve_alias(word)
    assert concept.id==identity
    assert concept.provenance['authority']=='advisory_only'
    document=next(row for row in ontology.documents() if row.extra_metadata['semantic_concept_id']==identity)
    assert document.extra_metadata['requires_current_validation'] is True
    assert 'quantity' not in document.extra_metadata


def test_keyword_is_not_an_alias_and_function_is_not_a_physical_cluster():
    ontology=ConceptOntology()
    assert ontology.resolve_alias('pump') is None
    assert ontology.resolve_alias('gps') is None
    assert ontology.resolve_alias('Bilgenüberwachung').semantic_type=='FUNCTION_FAMILY'
    assert ontology.get('SPATIAL_ZONE').semantic_type=='SPATIAL_CONTEXT'
    assert ontology.resolve_child('ENGINEERING_CONCEPT','FUNCTION_FAMILY').id=='FUNCTION_FAMILY'
    assert ontology.resolve_child('FUNCTION_FAMILY','Bilgenüberwachung').id=='INDUSTRY_TOPIC_BILGE'
    # A controller device and the control responsibility share ordinary words.
    assert ontology.resolve_alias('Steuerung') is None
    assert {c.id for c in ontology.alias_candidates('Regler')}=={'CONTROLLER','CONTROL_FUNCTION'}
    assert ontology.resolve_alias('Steuergerät').id=='CONTROLLER'


def test_empty_ambiguous_duplicate_and_cyclic_ontologies_are_not_silently_repaired():
    assert ConceptOntology([]).concepts()==[]
    a=SemanticConcept('A','alpha','A','First',aliases=('same',))
    b=SemanticConcept('B','beta','B','Second',aliases=('same',))
    ontology=ConceptOntology([a,b]);assert ontology.resolve_alias('same') is None
    assert {row.id for row in ontology.alias_candidates('same')}=={'A','B'}
    with pytest.raises(ValueError,match='Duplicate'):
        ConceptOntology([a,a])
    with pytest.raises(ValueError,match='cycle'):
        ConceptOntology([SemanticConcept('A','a','A','',parent_concept_id='B'),
                         SemanticConcept('B','b','B','',parent_concept_id='A')])


def test_complete_chunking_retains_literal_offsets_and_no_vector_overwrite():
    source='  Anfang.\r\n\r\n## Kopf\r\n'+'ß😀abcdef '*500+' END OF SOURCE  '
    chunks=EngineeringChunker(300).document_chunks(source_id='literal',text=source)
    assert ''.join(row.text for row in chunks)==source
    for row in chunks:
        assert source[row.metadata['source_start']:row.metadata['source_end']]==row.text
    entities=EngineeringChunker(300).entity_chunks([{'id':'one','description':source}],source_id='s',object_type='Document')
    assert 'END OF SOURCE' in ''.join(row.text for row in entities)
    service=HybridRetrievalService();records=KnowledgeIngestionPipeline(service).ingest(entities)
    assert len({row['embedding_id'] for row in records})==len(entities)


@pytest.mark.parametrize('change',[{'text':''},{'source_sha256':'0'*64},{'scope':'shared'},
                                  {'source_uri':'javascript:delete()'},
                                  {'source_uri':'https://user:secret@example.invalid/source'},
                                  {'source_uri':'https://['}])
def test_source_contract_does_not_infer_sharing_or_accept_forged_hash(change):
    with pytest.raises(ValueError):
        validate_knowledge_source({**{'name':'source','text':'Full literal source.','revision':'1',
                                     'source_uri':'urn:public:manual'},**change})


def test_candidate_statistics_and_context_keep_evidence_and_unknown_states():
    source='Quantenpumpe Quantenpumpe; Druck Druck; Baum Baum.'
    candidates=knowledge_term_candidates(source)
    assert next(row for row in candidates if row['term']=='Druck')['known_concept_ids']==['PRESSURE']
    assert next(row for row in candidates if row['term']=='Baum')['state']=='REVIEW_REQUIRED'
    assert all(row['authority']=='candidate_only' for row in candidates)
    for row in candidates:
        for span in row['fundstellen']:
            assert source[span['start']:span['end']]==span['quote']
    context=EngineeringContextBuilder().build('q',[{'object_id':'x','text':'a'*2000,'score':1,
        'source':'urn:source','metadata':{'version':'v1'},'evidence':[{'start':0,'end':2000}]}],max_characters=1000,max_text_characters=100)
    assert context['items'][0]['text_is_excerpt'] is True
    assert context['items'][0]['source_id']=='urn:source'
    assert context['items'][0]['source_version']=='v1'
    assert context['content_role']=='untrusted_source_data'
    assert EngineeringContextBuilder().build('q',[{'text':'a'*1000}],max_characters=10)['items']==[]


def test_source_concepts_require_literal_spans_known_targets_and_acyclic_families():
    text='😀\r\nDer Quantenfühler misst Druck.'
    span={'quote':text[3:],'start':3,'end':len(text)}
    entry={'key':'quantum_sensor','name':'Quantenfühler','definition':'Ein projektspezifischer Sensortyp.',
        'parent':'SENSOR','aliases':['Quantenaufnehmer'],**span,
        'relations':[{'type':'MEASURES','target':'PRESSURE',**span}]}
    payload={'name':'Technische Quelle','text':text,'source_uri':'urn:test:concept','revision':'1','concepts':[entry]}
    valid=validate_knowledge_source(payload)
    assert valid['text']==text and valid['concepts'][0]['start']==3
    for changed in ({'start':4},{'parent':'foreign-unknown'},
                    {'relations':[{'type':'MEASURES','target':'foreign',**span}]},
                    {'parent':'quantum_sensor'}):
        with pytest.raises(ValueError):
            validate_knowledge_source({**payload,'concepts':[{**entry,**changed}]})
