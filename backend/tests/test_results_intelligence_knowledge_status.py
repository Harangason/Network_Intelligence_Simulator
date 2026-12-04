"""Pure candidate tests: unavailable knowledge must not appear as no matches."""
from backend.nis.intelligence.engineering.intelligence.service import IntelligenceService


def test_knowledge_unavailable_is_reported_as_unavailable(monkeypatch):
    from backend.nis.intelligence.engineering.intelligence import service as module
    class Unavailable:
        def search(self,*args,**kwargs):
            raise RuntimeError('private error detail must not be surfaced')
    monkeypatch.setattr(module, 'CanonicalKnowledgeService', Unavailable)
    items,status=IntelligenceService._rag_insights_with_status([{'problem':'temperature'}])
    assert items == [] and status['status']=='UNAVAILABLE'
    assert status['error_kind']=='RuntimeError' and 'private error detail' not in str(status)


def test_knowledge_source_and_index_are_retained(monkeypatch):
    from backend.nis.intelligence.engineering.intelligence import service as module
    class Ready:
        def search(self,*args,**kwargs):
            return {'items':[{'object_id':'x','object_type':'Document','text':'source text','source':'urn:nis:one','evidence':[]}],
                    'index':{'space':'model-space','generation':4}}
    monkeypatch.setattr(module, 'CanonicalKnowledgeService', Ready)
    items,status=IntelligenceService._rag_insights_with_status([{'problem':'temperature'}])
    assert items[0]['source_id']=='urn:nis:one'
    assert status=={'status':'READY','source':'CanonicalKnowledgeService','index_space':'model-space','index_generation':4}


def test_positive_experience_is_requested_for_named_project_without_issues(monkeypatch):
    from backend.nis.intelligence.engineering.intelligence import service as module
    calls=[]
    class Ready:
        def search(self,query,**kwargs):
            calls.append((query,kwargs))
            return {'items':[{'object_id':'reviewed-experience','object_type':'Document',
                'text':'Belegte fachliche Bestätigung der Bilgenüberwachung.','source':'urn:nis:experience:one'}],
                'index':{'space':'model-space','generation':5}}
    monkeypatch.setattr(module,'CanonicalKnowledgeService',Ready)
    items,status=IntelligenceService._rag_insights_with_status([],context_query='Bilgenüberwachung')
    assert items[0]['source_id']=='urn:nis:experience:one' and status['status']=='READY'
    assert calls==[('Bilgenüberwachung',{'selected_object_ids':[],'limit':8})]
    assert IntelligenceService._rag_insights_with_status([])[1]['status']=='NOT_REQUESTED'
    assert len(calls)==1
