"""Isolated SQL regression candidates; run through scripts/run-isolated-tests.py."""
import os
from uuid import uuid4
import pytest
from psycopg.types.json import Jsonb
from backend.nis.engineering.projects.project_context import activate_project, reset_project
from backend.nis.infrastructure.persistence.db import get_connection, RequestUnit
from backend.nis.infrastructure.persistence.repository import create_object, update_object
from backend.nis.workflow.services.results_review_persistence import ResultsReviewService
from backend.nis.workflow.services.service import WorkflowConflictError, WorkflowStatusService


@pytest.fixture
def project():
    if not os.environ.get('ENGINEERING_TEST_DATABASE_URL'):
        pytest.skip('Dedicated isolated PostgreSQL required')
    project_id = 'results-review-test-' + uuid4().hex
    token = activate_project(project_id)
    try:
        WorkflowStatusService(project_id).get()
        yield project_id
    finally:
        reset_project(token)


def _snapshot(project):
    state = WorkflowStatusService(project).get()
    with get_connection() as connection:
        row = connection.execute('INSERT INTO engineering_simulation_snapshots (project_id,source_versions,configuration,status,job_id) VALUES (%s,%s,%s,%s,%s) RETURNING id',
            (project, Jsonb(state['versions']), Jsonb({}), 'COMPLETED', 'simulation-job')).fetchone()
    return str(row['id'])


def _apply(service, operation, payload, revision, key):
    return service.apply(operation=operation, payload=payload, expected_revision=revision, retry_key=key, actor='reviewer')


def test_reload_retry_conflict_scope_and_statuses(project):
    device = create_object('HardwareNode', {'name': 'ThermalSensor', 'device_type': 'SensorController', 'device_class': 1})
    snapshot = _snapshot(project)
    service = ResultsReviewService(project)
    statuses = WorkflowStatusService(project).get()['statuses']
    created = _apply(service, 'create', {'snapshot_id': snapshot}, 0, 'create-1')
    assert created['revision'] == 1
    assert _apply(service, 'create', {'snapshot_id': snapshot}, 0, 'create-1') == created
    with pytest.raises(WorkflowConflictError):
        _apply(service, 'create', {'snapshot_id': 'different'}, 0, 'create-1')
    with pytest.raises(WorkflowConflictError):
        _apply(service, 'answer', {'question_id': 'general:source', 'answer': 'CONFIRMED'}, 0, 'wrong-revision')
    record = ResultsReviewService(project).read()
    assert any(q.get('object_id') == str(device['id']) for q in record['questions'])
    assert _apply(service, 'answer', {'question_id': 'general:source', 'answer': 'UNKNOWN'}, 1, 'answer-1')['revision'] == 2
    assert ResultsReviewService(project).read()['answers']['general:source']['answer'] == 'UNKNOWN'
    assert WorkflowStatusService(project).get()['statuses'] == statuses
    token = activate_project('different-' + uuid4().hex)
    try:
        with pytest.raises(WorkflowConflictError):
            service.read()
        with pytest.raises(WorkflowConflictError):
            service.apply(operation='answer', payload={'question_id': 'general:source','answer':'CONFIRMED'}, expected_revision=2, retry_key='foreign', actor='reviewer')
    finally:
        reset_project(token)


def test_rollback_keeps_context_and_audit_atomic(project):
    snapshot = _snapshot(project)
    service = ResultsReviewService(project)
    unit = RequestUnit(project)
    try:
        _apply(service, 'create', {'snapshot_id': snapshot}, 0, 'rolled-back')
        unit.finish(False)
    finally:
        unit.close()
    assert service.read() is None
    with get_connection() as connection:
        assert connection.execute("SELECT count(*) AS n FROM engineering_workflow_events WHERE project_id=%s AND event_type='REVIEW_EVIDENCE'", (project,)).fetchone()['n'] == 0


@pytest.mark.parametrize('reason', ['EXTERNAL_CHANGE', 'CORRECTION', 'ALTERNATIVE', 'MISSING_INFORMATION', 'UNDECIDED'])
def test_change_records_canonical_before_after_versions(project, reason):
    original = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1})
    changed = update_object('HardwareNode', str(original['id']), {'name':'ThermalProbe', 'expected_version': original['version']})
    snapshot = _snapshot(project)
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id': snapshot}, 0, 'create')
    result = _apply(service, 'change', {'object_type':'HardwareNode', 'object_id':str(original['id']),
        'before_version':original['version'], 'after_version':changed['version'], 'reason':reason}, 1, 'change')
    assert result['revision'] == 2
    change = service.read()['changes'][0]
    assert change['before']['name'] == original['name'] and change['after']['name'] == changed['name']
    assert change['reason'] == reason


def test_changed_object_cannot_reuse_old_answer(project):
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1})
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id': _snapshot(project)}, 0, 'create')
    question = next(row for row in service.read()['questions'] if row.get('object_id') == str(obj['id']))
    update_object('HardwareNode', str(obj['id']), {'name':'ThermalProbe', 'expected_version':obj['version']})
    stale = next(row for row in service.read()['questions'] if row['id'] == question['id'])
    assert stale['is_outdated'] is True
    with pytest.raises(WorkflowConflictError):
        _apply(service, 'answer', {'question_id':question['id'], 'answer':'CONFIRMED'}, 1, 'stale')


def test_reclassify_retains_prior_decision(project):
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1})
    changed = update_object('HardwareNode', str(obj['id']), {'name':'ThermalProbe', 'expected_version':obj['version']})
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id': _snapshot(project)}, 0, 'create')
    _apply(service, 'change', {'object_type':'HardwareNode', 'object_id':str(obj['id']), 'before_version':obj['version'],
        'after_version':changed['version'], 'reason':'UNDECIDED'}, 1, 'change')
    _apply(service, 'reclassify', {'change_index':0, 'reason':'EXTERNAL_CHANGE'}, 2, 'reclassify')
    change = service.read()['changes'][0]
    assert change['reason'] == 'EXTERNAL_CHANGE'
    assert change['reason_history'][0]['reason'] == 'UNDECIDED'


def test_actual_object_findings_drive_risk_and_source_change_is_targeted(project):
    from hashlib import sha256
    text = 'Ein Temperatursensor misst die Temperatur.'
    digest = sha256(text.encode()).hexdigest()
    sourced = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1,
        'identity':{'source_bindings':[{'fact_id':'F1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    other = create_object('HardwareNode', {'name':'OtherSensor', 'device_type':'SensorController', 'device_class':1})
    state = WorkflowStatusService(project).get()
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project, Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
        analysis = connection.execute("INSERT INTO engineering_analysis_snapshots (project_id,analysis_type,source_versions,findings,status) VALUES (%s,'preflight',%s,%s,'WARNING') RETURNING id",
            (project, Jsonb(state['versions']), Jsonb([{'object_type':'HardwareNode','object_id':str(sourced['id']), 'severity':'ERROR','code':'SOURCE_REVIEW'}]))).fetchone()
        snapshot = connection.execute("INSERT INTO engineering_simulation_snapshots (project_id,source_versions,configuration,status,job_id,validation_snapshot_id) VALUES (%s,%s,%s,'COMPLETED','job',%s) RETURNING id",
            (project, Jsonb(state['versions']), Jsonb({}), analysis['id'])).fetchone()
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id':str(snapshot['id'])}, 0, 'create')
    questions = service.read()['questions']
    selected = next(q for q in questions if q.get('object_id') == str(sourced['id']))
    assert selected['risk'] == 'CRITICAL' and selected['freshness'] == 'CURRENT'
    assert selected['source_refs'][0]['source_sha256'] == digest
    _apply(service, 'answer', {'question_id':selected['id'], 'answer':'CONFIRMED'}, 1, 'confirm')
    with get_connection() as connection:
        connection.execute("UPDATE engineering_agent_conversations SET state=%s WHERE project_id=%s", (Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':'Geänderte Quelle'}]}}), project))
    after = service.read()['questions']
    assert next(q for q in after if q.get('object_id') == str(sourced['id']))['freshness'] == 'STALE'
    assert next(q for q in after if q.get('object_id') == str(other['id']))['freshness'] == 'UNKNOWN'
    with pytest.raises(WorkflowConflictError):
        _apply(service, 'answer', {'question_id':selected['id'], 'answer':'CONFIRMED'}, 2, 'stale-confirm')


def test_private_experience_is_reviewable_and_retry_does_not_duplicate(project):
    from hashlib import sha256
    text = 'Ein Temperatursensor misst die Temperatur.'
    digest = sha256(text.encode()).hexdigest()
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1,
        'identity':{'source_bindings':[{'fact_id':'F1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project, Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id':_snapshot(project)}, 0, 'create')
    question = next(row for row in service.read()['questions'] if row.get('object_id') == str(obj['id']))
    _apply(service, 'answer', {'question_id':question['id'], 'answer':'CONFIRMED', 'reason':'Im Kontext geprüft'}, 1, 'answer')
    first = _apply(service, 'experience', {'question_id':question['id']}, 2, 'experience')
    assert _apply(service, 'experience', {'question_id':question['id']}, 2, 'experience') == first
    with get_connection() as connection:
        proposals = connection.execute("SELECT status,provenance FROM engineering_optimization_proposals WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE'", (project,)).fetchall()
    assert len(proposals) == 1 and proposals[0]['status'] == 'PROPOSED'
    source = proposals[0]['provenance']['knowledge_source']
    assert source['scope'] == 'project_private' and source['source_uri'].startswith('urn:nis:experience:')
    assert digest in source['text'] and 'technische Validierung' in source['text']


def test_unknown_response_cannot_be_promoted_to_experience(project):
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id':_snapshot(project)}, 0, 'create')
    _apply(service, 'answer', {'question_id':'general:source','answer':'UNKNOWN'}, 1, 'unknown')
    with pytest.raises(WorkflowConflictError):
        _apply(service, 'experience', {'question_id':'general:source'}, 2, 'no-promote')


def test_results_review_http_project_scope_and_request_contract(project):
    from backend.nis.app import create_app
    client = create_app().test_client()
    snapshot = _snapshot(project)
    headers = {'X-Project-ID':project}
    body = {'operation':'create','payload':{'snapshot_id':snapshot},'expected_revision':0,'retry_key':'http-create','actor':'reviewer'}
    response = client.post('/api/engineering/workflow/results-review', headers=headers, json=body)
    assert response.status_code == 200 and response.json['project_id'] == project
    assert client.post('/api/engineering/workflow/results-review', headers=headers, json=body).json == response.json
    other = {'X-Project-ID':'results-foreign-' + uuid4().hex}
    result = client.get('/api/engineering/workflow/results-review', headers=other)
    assert result.status_code == 200 and result.json['review'] is None
    foreign = client.post('/api/engineering/workflow/results-review', headers=other, json=body)
    assert foreign.status_code in (400,409)
    invalid = client.post('/api/engineering/workflow/results-review', headers=headers, json={**body,'unexpected':'forged'})
    assert invalid.status_code == 400


@pytest.mark.parametrize('change_kind', ['answer', 'source', 'object', 'snapshot', 'analysis', 'versions'])
def test_accepted_experience_is_invalidated_at_index_and_handoff(project, change_kind):
    from hashlib import sha256
    from backend.nis.engineering.knowledge import CanonicalKnowledgeService
    from backend.nis.knowledge.transformers import LocalTransformerService
    from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable
    from backend.nis.intelligence.engineering.intelligence.repository import update_optimization_proposal
    text = 'Ein Temperatursensor misst die Temperatur.'
    digest = sha256(text.encode()).hexdigest()
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController','device_class':1,
        'identity':{'source_bindings':[{'fact_id':'F1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project, Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    service = ResultsReviewService(project)
    snapshot_id = _snapshot(project)
    state = WorkflowStatusService(project).get()
    with get_connection() as connection:
        analysis = connection.execute("INSERT INTO engineering_analysis_snapshots (project_id,analysis_type,source_versions,findings,status) VALUES (%s,'preflight',%s,%s,'WARNING') RETURNING id",
            (project,Jsonb(state['versions']),Jsonb([{'object_type':'HardwareNode','object_id':str(obj['id']),'severity':'ERROR','code':'REVIEW'}]))).fetchone()
        connection.execute('UPDATE engineering_simulation_snapshots SET validation_snapshot_id=%s WHERE project_id=%s AND id=%s',(analysis['id'],project,snapshot_id))
    _apply(service, 'create', {'snapshot_id':snapshot_id}, 0, 'create')
    question = next(row for row in service.read()['questions'] if row.get('object_id') == str(obj['id']))
    _apply(service, 'answer', {'question_id':question['id'],'answer':'CONFIRMED','reason':'Geprüft'}, 1, 'answer')
    _apply(service, 'experience', {'question_id':question['id']}, 2, 'experience')
    with get_connection() as connection:
        proposal = connection.execute("SELECT * FROM engineering_optimization_proposals WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE'", (project,)).fetchone()
    update_optimization_proposal(project, str(proposal['proposal_id']), {'status':'ACCEPTED','confirmed_review':True,
        'actor':'reviewer','reason':'Belegt','expected_updated_at':proposal['updated_at'].isoformat()})
    knowledge = CanonicalKnowledgeService(transformer=LocalTransformerService())
    old = knowledge.build()
    with get_connection() as connection:
        assert any(str(row['proposal_id']) == str(proposal['proposal_id']) for row in knowledge._source_rows(connection, project))
    if change_kind == 'answer':
        _apply(service, 'answer', {'question_id':question['id'],'answer':'INCORRECT','reason':'Neu geprüft'}, 3, 'changed-answer')
    elif change_kind == 'source':
        with get_connection() as connection:
            connection.execute("UPDATE engineering_agent_conversations SET state=%s WHERE project_id=%s",
                (Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':'Geänderte Quelle'}]}}),project))
    elif change_kind == 'object':
        update_object('HardwareNode',str(obj['id']),{'name':'ThermalProbe','expected_version':obj['version']})
    elif change_kind == 'snapshot':
        with get_connection() as connection:
            connection.execute("UPDATE engineering_simulation_snapshots SET status='FAILED' WHERE project_id=%s AND id=%s",(project,snapshot_id))
    elif change_kind == 'analysis':
        with get_connection() as connection:
            connection.execute('UPDATE engineering_simulation_snapshots SET validation_snapshot_id=NULL WHERE project_id=%s AND id=%s',(project,snapshot_id))
    else:
        with get_connection() as connection:
            connection.execute("UPDATE engineering_workflow_projects SET versions=jsonb_set(versions,'{simulation}',to_jsonb((versions->>'simulation')::int+1)) WHERE project_id=%s",(project,))
    with pytest.raises(KnowledgeIndexUnavailable):
        with old.vectors.read_scope():
            pass
    with get_connection() as connection:
        assert not any(str(row['proposal_id']) == str(proposal['proposal_id']) for row in knowledge._source_rows(connection, project))
    new = knowledge.build()
    assert new.vectors.source_epoch != old.vectors.source_epoch
    token=activate_project('foreign-' + uuid4().hex)
    try:
        with pytest.raises(KnowledgeIndexUnavailable):
            with get_connection() as connection:
                knowledge._source_rows(connection, project)
    finally:
        reset_project(token)


def test_public_knowledge_source_cannot_forge_results_experience(project):
    from backend.nis.engineering.knowledge import CanonicalKnowledgeService
    from backend.nis.knowledge.transformers import LocalTransformerService
    from backend.nis.domain.vocabulary import EngineeringValidationError
    with pytest.raises(EngineeringValidationError):
        CanonicalKnowledgeService(transformer=LocalTransformerService()).stage_source({'name':'fake','text':'fake',
            'revision':'1','source_uri':'urn:nis:experience:fake','scope':'project_private'})


def test_experience_stage_rolls_back_with_review_receipt(project):
    from hashlib import sha256
    text = 'Ein Temperatursensor misst die Temperatur.'
    digest = sha256(text.encode()).hexdigest()
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1,
        'identity':{'source_bindings':[{'fact_id':'F1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project, Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id':_snapshot(project)}, 0, 'create')
    question = next(row for row in service.read()['questions'] if row.get('object_id') == str(obj['id']))
    _apply(service, 'answer', {'question_id':question['id'],'answer':'CONFIRMED','reason':'Geprüft'}, 1, 'answer')
    unit = RequestUnit(project)
    try:
        _apply(service, 'experience', {'question_id':question['id']}, 2, 'rollback-experience')
        unit.finish(False)
    finally:
        unit.close()
    assert service.read()['revision'] == 2
    with get_connection() as connection:
        assert connection.execute("SELECT count(*) AS n FROM engineering_optimization_proposals WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE'", (project,)).fetchone()['n'] == 0
        assert connection.execute("SELECT count(*) AS n FROM engineering_workflow_events WHERE project_id=%s AND event_type='REVIEW_EVIDENCE' AND reason='experience'", (project,)).fetchone()['n'] == 0


def test_stale_pending_experience_cannot_be_accepted_but_can_be_rejected(project):
    from hashlib import sha256
    from backend.nis.domain.vocabulary import EngineeringValidationError
    from backend.nis.intelligence.engineering.intelligence.repository import update_optimization_proposal
    text='Temperatursensor misst Temperatur.'; digest=sha256(text.encode()).hexdigest()
    obj=create_object('HardwareNode',{'name':'ThermalSensor','device_type':'SensorController','device_class':1,
        'identity':{'source_bindings':[{'fact_id':'f1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project,Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    service=ResultsReviewService(project)
    _apply(service,'create',{'snapshot_id':_snapshot(project)},0,'create')
    question=next(q for q in service.read()['questions'] if q.get('object_id')==str(obj['id']))
    _apply(service,'answer',{'question_id':question['id'],'answer':'CONFIRMED'},1,'answer')
    _apply(service,'experience',{'question_id':question['id']},2,'experience')
    with get_connection() as connection:
        proposal=connection.execute("SELECT * FROM engineering_optimization_proposals WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE'",(project,)).fetchone()
    _apply(service,'answer',{'question_id':question['id'],'answer':'INCORRECT'},3,'new-answer')
    decision={'confirmed_review':True,'actor':'reviewer','reason':'Prüfung','expected_updated_at':proposal['updated_at'].isoformat()}
    with pytest.raises(EngineeringValidationError):
        update_optimization_proposal(project,str(proposal['proposal_id']),{**decision,'status':'ACCEPTED'})
    rejected=update_optimization_proposal(project,str(proposal['proposal_id']),{**decision,'status':'REJECTED'})
    assert rejected['status']=='REJECTED'


def test_forged_source_text_and_foreign_binding_cannot_be_accepted(project):
    from hashlib import sha256
    from backend.nis.domain.vocabulary import EngineeringValidationError
    from backend.nis.engineering.knowledge import validate_knowledge_source
    from backend.nis.intelligence.engineering.intelligence.repository import update_optimization_proposal
    from backend.nis.engineering.experience_binding import valid_experience_binding
    text='Temperatursensor misst Temperatur.'; digest=sha256(text.encode()).hexdigest()
    obj=create_object('HardwareNode',{'name':'ThermalSensor','device_type':'SensorController','device_class':1,
        'identity':{'source_bindings':[{'fact_id':'f1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project,Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    service=ResultsReviewService(project)
    _apply(service,'create',{'snapshot_id':_snapshot(project)},0,'create')
    question=next(q for q in service.read()['questions'] if q.get('object_id')==str(obj['id']))
    _apply(service,'answer',{'question_id':question['id'],'answer':'CONFIRMED'},1,'answer')
    _apply(service,'experience',{'question_id':question['id']},2,'experience')
    with get_connection() as connection:
        proposal=connection.execute("SELECT * FROM engineering_optimization_proposals WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE'",(project,)).fetchone()
        provenance=dict(proposal['provenance']); source=dict(provenance['knowledge_source'])
        tampered=validate_knowledge_source({k:v for k,v in {**source,'text':'Falsche technische Freigabe'}.items() if k not in ('source_sha256','contract_sha256')})
        provenance['knowledge_source']=tampered
        connection.execute('UPDATE engineering_optimization_proposals SET provenance=%s WHERE project_id=%s AND proposal_id=%s',(Jsonb(provenance),project,proposal['proposal_id']))
        assert not valid_experience_binding(connection,project,provenance['phase2_experience'],tampered)
    decision={'status':'ACCEPTED','confirmed_review':True,'actor':'reviewer','reason':'Prüfung','expected_updated_at':proposal['updated_at'].isoformat()}
    with pytest.raises(EngineeringValidationError):
        update_optimization_proposal(project,str(proposal['proposal_id']),decision)
    token=activate_project('foreign-'+uuid4().hex)
    try:
        with get_connection() as connection:
            assert not valid_experience_binding(connection,project,provenance['phase2_experience'],tampered)
    finally:
        reset_project(token)


def test_imported_knowledge_and_results_reviews_need_new_human_review(project):
    from backend.nis.engineering.knowledge import CanonicalKnowledgeService
    from backend.nis.knowledge.transformers import LocalTransformerService
    from backend.nis.intelligence.engineering.intelligence.repository import update_optimization_proposal
    from backend.nis.engineering.projects.project_bundle import ProjectBundleService
    knowledge=CanonicalKnowledgeService(transformer=LocalTransformerService())
    source=knowledge.stage_source({'name':'Quelle','text':'Belegte Quelle','revision':'1','source_uri':'urn:nis:import-test','scope':'project_private'})
    update_optimization_proposal(project,str(source['proposal_id']),{'status':'ACCEPTED','confirmed_review':True,
        'actor':'old-reviewer','reason':'Früher geprüft','expected_updated_at':source['updated_at'].isoformat()})
    with get_connection() as connection:
        connection.execute("UPDATE engineering_workflow_projects SET context=jsonb_set(context,'{results_human_review_v1}',%s,true) WHERE project_id=%s",
            (Jsonb({'revision':1,'answers':{'fake':'CONFIRMED'}}),project))
    bundle=ProjectBundleService().export(project)
    clone='results-clone-'+uuid4().hex
    ProjectBundleService().import_bundle(bundle,target_project_id=clone)
    token=activate_project(clone)
    try:
        with get_connection() as connection:
            row=connection.execute("SELECT * FROM engineering_optimization_proposals WHERE project_id=%s AND category='ENGINEERING_KNOWLEDGE'",(clone,)).fetchone()
            context=connection.execute('SELECT context FROM engineering_workflow_projects WHERE project_id=%s',(clone,)).fetchone()['context']
        assert row['status']=='PROPOSED' and row['reviewed_by'] is None and row['review_reason'] is None
        assert row['provenance']['import_review_reset']['authority']=='UNTRUSTED_IMPORT'
        assert 'results_human_review_v1' not in context
        assert context['imported_results_review_history']['authority']=='UNTRUSTED_IMPORT'
        accepted=update_optimization_proposal(clone,str(row['proposal_id']),{'status':'ACCEPTED','confirmed_review':True,
            'actor':'new-reviewer','reason':'Quelltext erneut geprüft','expected_updated_at':row['updated_at'].isoformat()})
        assert accepted['status']=='ACCEPTED'
    finally:
        reset_project(token)


@pytest.mark.parametrize('other_writer', ['snapshot', 'import'])
def test_direct_writer_and_results_review_do_not_invert_project_lock(project, monkeypatch, other_writer):
    """Two real SQL transactions; bounded waits and thread-local project scopes."""
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from threading import Barrier
    from backend.nis.workflow.services import service as workflow_module
    from backend.nis.engineering.projects import project_bundle as bundle_module
    from backend.nis.domain.vocabulary import EngineeringValidationError
    monkeypatch.setenv('ENGINEERING_PROJECT_LOCK_TIMEOUT', '4')
    snapshot=_snapshot(project)
    service=ResultsReviewService(project)
    _apply(service,'create',{'snapshot_id':snapshot},0,'create-lock-test')
    bundle=bundle_module.ProjectBundleService().export(project) if other_writer == 'import' else None
    real_get_connection=get_connection
    @contextmanager
    def bounded_connection():
        with real_get_connection() as connection:
            connection.execute("SELECT set_config('lock_timeout','4s',true)")
            yield connection
    monkeypatch.setattr(workflow_module,'get_connection',bounded_connection)
    monkeypatch.setattr(bundle_module,'get_connection',bounded_connection)
    ready=Barrier(2,timeout=8)
    def direct_writer():
        token=activate_project(project)
        try:
            ready.wait()
            if other_writer == 'snapshot':
                WorkflowStatusService(project).update_simulation_snapshot(snapshot,status='FAILED')
            else:
                bundle_module.ProjectBundleService().import_bundle(bundle,target_project_id=project)
        finally:
            reset_project(token)
    def review_writer():
        token=activate_project(project);unit=RequestUnit(project)
        try:
            ready.wait()
            try:
                ResultsReviewService(project).apply(operation='answer',payload={'question_id':'general:source','answer':'UNKNOWN'},
                    expected_revision=1,retry_key='concurrent-answer',actor='reviewer')
                unit.finish(True)
            except (WorkflowConflictError,EngineeringValidationError):
                # Either operation may legitimately invalidate the other's CAS.
                unit.finish(False)
        finally:
            unit.close();reset_project(token)
    pool=ThreadPoolExecutor(max_workers=2)
    try:
        futures=[pool.submit(direct_writer),pool.submit(review_writer)]
        for future in futures:
            future.result(timeout=20)
    finally:
        pool.shutdown(wait=True,cancel_futures=True)


def test_source_set_change_same_epoch_removes_only_ineligible_vectors(project, monkeypatch):
    from backend.nis.engineering.knowledge import CanonicalKnowledgeService
    from backend.nis.knowledge.transformers import LocalTransformerService
    from backend.nis.intelligence.engineering.intelligence.repository import update_optimization_proposal
    knowledge=CanonicalKnowledgeService(transformer=LocalTransformerService())
    def accepted(name, text):
        proposal=knowledge.stage_source({'name':name,'text':text,'revision':'1','source_uri':'urn:nis:'+name,'scope':'project_private'})
        return update_optimization_proposal(project,str(proposal['proposal_id']),{'status':'ACCEPTED','confirmed_review':True,
            'actor':'reviewer','reason':'Geprüft','expected_updated_at':proposal['updated_at'].isoformat()})
    removed=accepted('remove','Temperaturquelle'); kept=accepted('keep','Druckquelle')
    original=knowledge.build()
    with get_connection() as connection:
        count=connection.execute("SELECT count(*) AS n FROM engineering_knowledge_vectors WHERE project_id=%s AND metadata->>'proposal_id'=%s",(project,str(removed['proposal_id']))).fetchone()['n']
    assert count > 0
    source_rows=knowledge._source_rows
    monkeypatch.setattr(knowledge,'_source_rows',lambda connection, scope:[row for row in source_rows(connection,scope) if row['proposal_id'] != removed['proposal_id']])
    rebuilt=knowledge.build()
    assert rebuilt.vectors.source_epoch == original.vectors.source_epoch
    with get_connection() as connection:
        deleted=connection.execute("SELECT count(*) AS n FROM engineering_knowledge_vectors WHERE project_id=%s AND metadata->>'proposal_id'=%s",(project,str(removed['proposal_id']))).fetchone()['n']
        retained=connection.execute("SELECT count(*) AS n FROM engineering_knowledge_vectors WHERE project_id=%s AND metadata->>'proposal_id'=%s",(project,str(kept['proposal_id']))).fetchone()['n']
    assert deleted == 0 and retained > 0


def test_direct_conversation_source_write_and_request_read_do_not_invert_lock(project, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from threading import Barrier
    from backend.nis.agent.tools import conversation
    monkeypatch.setenv('ENGINEERING_PROJECT_LOCK_TIMEOUT','4')
    original=conversation.read()
    changed={**original,'engineering_draft':{'project_id':project,'sources':[{'text':'Geänderte Quelle'}]}}
    real_get=get_connection
    @contextmanager
    def bounded():
        with real_get() as connection:
            connection.execute("SELECT set_config('lock_timeout','4s',true)")
            yield connection
    monkeypatch.setattr(conversation,'get_connection',bounded)
    barrier=Barrier(2,timeout=8)
    def direct_write():
        token=activate_project(project)
        try: barrier.wait(); conversation.write(changed)
        finally: reset_project(token)
    def request_read():
        token=activate_project(project);unit=RequestUnit(project)
        try: barrier.wait(); conversation.read(); unit.finish(True)
        finally: unit.close(); reset_project(token)
    pool=ThreadPoolExecutor(max_workers=2)
    try:
        futures=[pool.submit(direct_write),pool.submit(request_read)]
        for future in futures: future.result(timeout=20)
    finally: pool.shutdown(wait=True,cancel_futures=True)


def test_first_project_ensure_and_request_row_lock_do_not_invert(monkeypatch, project):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from threading import Barrier
    from backend.nis.workflow.services import service as workflow_module
    monkeypatch.setenv('ENGINEERING_PROJECT_LOCK_TIMEOUT','4')
    fresh='results-new-'+uuid4().hex;real_get=get_connection;barrier=Barrier(2,timeout=8)
    @contextmanager
    def bounded():
        with real_get() as connection:
            connection.execute("SELECT set_config('lock_timeout','4s',true)")
            yield connection
    monkeypatch.setattr(workflow_module,'get_connection',bounded)
    def direct_get():
        token=activate_project(fresh)
        try: barrier.wait(); WorkflowStatusService(fresh).get()
        finally: reset_project(token)
    def request_lock():
        token=activate_project(fresh);unit=RequestUnit(fresh)
        try:
            barrier.wait()
            with get_connection() as connection: WorkflowStatusService(fresh)._get_locked(connection)
            unit.finish(True)
        finally: unit.close(); reset_project(token)
    pool=ThreadPoolExecutor(max_workers=2)
    try:
        futures=[pool.submit(direct_get),pool.submit(request_lock)]
        for future in futures: future.result(timeout=20)
    finally: pool.shutdown(wait=True,cancel_futures=True)


@pytest.mark.parametrize('invalidate', ['outdated', 'version'])
def test_object_and_general_answers_require_current_simulation_snapshot(project, invalidate):
    from hashlib import sha256
    text = 'Ein Temperatursensor misst die Temperatur.'
    digest = sha256(text.encode()).hexdigest()
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1,
        'identity':{'source_bindings':[{'fact_id':'F1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project, Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    snapshot = _snapshot(project)
    service = ResultsReviewService(project)
    _apply(service, 'create', {'snapshot_id':snapshot}, 0, 'create')
    prior = service.read()['questions']
    detail = next(q for q in prior if q.get('object_id') == str(obj['id']))
    general = next(q for q in prior if not q.get('object_id'))
    assert detail['freshness'] == general['freshness'] == 'CURRENT'
    with get_connection() as connection:
        if invalidate == 'outdated':
            connection.execute('UPDATE engineering_simulation_snapshots SET is_outdated=TRUE WHERE project_id=%s AND id=%s', (project, snapshot))
        else:
            connection.execute("UPDATE engineering_workflow_projects SET versions=jsonb_set(versions, '{simulation}', to_jsonb((versions->>'simulation')::int + 1)) WHERE project_id=%s", (project,))
    current = {q['id']:q for q in service.read()['questions']}
    for q in (detail, general):
        assert current[q['id']]['freshness'] == 'STALE'
        with pytest.raises(WorkflowConflictError):
            _apply(service, 'answer', {'question_id':q['id'], 'answer':'CONFIRMED'}, 1, 'stale-' + q['id'])


@pytest.mark.parametrize('revocation', ['reject', 'answer'])
def test_reviewed_experience_reaches_planning_context_then_is_revoked(project, revocation):
    """HTTP + real SQL/index; _snapshot is synthetic, not a simulation run."""
    from hashlib import sha256
    from backend.nis.app import create_app
    from backend.nis.engineering.knowledge import CanonicalKnowledgeService, assert_planning_knowledge_current
    from backend.nis.knowledge.transformers import LocalTransformerService
    from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable
    text = 'Ein Temperatursensor misst die Temperatur.'
    digest = sha256(text.encode()).hexdigest()
    marker = 'PruefmarkerLichtfaser873'
    obj = create_object('HardwareNode', {'name':'ThermalSensor', 'device_type':'SensorController', 'device_class':1,
        'identity':{'source_bindings':[{'fact_id':'F1','source_sha256':digest,'source_quote':text,'source_context':[]}]}})
    with get_connection() as connection:
        connection.execute('INSERT INTO engineering_agent_conversations (project_id,state) VALUES (%s,%s) ON CONFLICT (project_id) DO UPDATE SET state=EXCLUDED.state',
            (project, Jsonb({'engineering_draft':{'project_id':project,'sources':[{'text':text,'source_sha256':digest}]}})))
    snapshot = _snapshot(project)  # Existing test fixture creates a row, not a real simulation.
    client = create_app().test_client()
    headers = {'X-Project-ID':project}
    def post(operation, payload, revision, retry):
        response = client.post('/api/engineering/workflow/results-review', headers=headers, json={
            'operation':operation, 'payload':payload, 'expected_revision':revision, 'retry_key':retry, 'actor':'reviewer'})
        assert response.status_code == 200, response.get_data(as_text=True)
        return response.json
    knowledge = CanonicalKnowledgeService(transformer=LocalTransformerService())
    def context():
        return {**knowledge.planning_context(marker, limit=4), 'project_id':project}
    def has_experience(value):
        return any(marker in item.get('text','') and str(item.get('source_id') or '').startswith('urn:nis:experience:')
                   for item in value.get('context',{}).get('items',[]))
    assert not has_experience(context())
    post('create', {'snapshot_id':snapshot}, 0, 'create')
    review = client.get('/api/engineering/workflow/results-review', headers=headers).json['review']
    question = next(row for row in review['questions'] if row.get('object_id') == str(obj['id']))
    assert question['freshness'] == 'CURRENT'
    post('answer', {'question_id':question['id'], 'answer':'CONFIRMED', 'reason':marker}, 1, 'answer')
    post('experience', {'question_id':question['id']}, 2, 'experience')
    result = client.get('/api/engineering/knowledge/sources', headers=headers)
    assert result.status_code == 200
    matches = [row for row in result.json['items'] if row['provenance']['knowledge_source']['source_uri'].startswith('urn:nis:experience:')]
    assert len(matches) == 1 and matches[0]['status'] == 'PROPOSED'
    assert not has_experience(context())
    proposal = matches[0]
    decision = {'status':'ACCEPTED','confirmed_review':True,'actor':'reviewer','reason':'Quelle geprüft', 'expected_updated_at':proposal['updated_at']}
    response = client.patch('/api/engineering/intelligence/proposals/' + str(proposal['proposal_id']), headers=headers, json=decision)
    assert response.status_code == 200, response.get_data(as_text=True)
    accepted = response.json
    old = context()
    assert has_experience(old) and old['authority'] == 'advisory_only'
    assert_planning_knowledge_current(old)
    if revocation == 'reject':
        response = client.patch('/api/engineering/intelligence/proposals/' + str(proposal['proposal_id']), headers=headers,
            json={**decision, 'status':'REJECTED', 'expected_updated_at':accepted['updated_at']})
        assert response.status_code == 200, response.get_data(as_text=True)
    else:
        post('answer', {'question_id':question['id'], 'answer':'INCORRECT', 'reason':'Neuer Reviewstand'}, 3, 'changed-answer')
    with pytest.raises(KnowledgeIndexUnavailable):
        assert_planning_knowledge_current(old)
    assert not has_experience(context())
    token = activate_project('foreign-' + uuid4().hex)
    try:
        with pytest.raises(KnowledgeIndexUnavailable):
            assert_planning_knowledge_current(old)
    finally:
        reset_project(token)
