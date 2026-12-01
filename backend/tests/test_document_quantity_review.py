"""Source-bound quantity review, project authority and final inventory constraints."""
from copy import deepcopy
import hashlib
import json
import pytest
from backend.nis.agent.orchestration import project_intake as intake


PROJECT='network-project-quantity-review'


def facts(source):
    units=intake.document_component_sources(intake.document_source_references(source))
    result=[]
    for unit in units:
        policy=unit['policy']
        if policy is None and unit.get('inventory_role'):
            policy={'kind':'INSTANCE','role':unit['inventory_role'],'quantity':1}
        if policy:
            result.append({**policy,'name':unit['text'][:120],
                           'source_quote':unit.get('source_quote',unit['text']),
                           'source_context':unit['source_context']})
    return result


def envelope(source,components,analysis,answers):
    value={'source_text':source,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
           'source_chars':len(source),'source_name':'Source','facts':components,'technologies':[],
           'questions':[],'answers':[],'devices':[],'excluded_questions':[],'project_id':PROJECT,
           'quantity_questions':analysis['questions'],'quantity_answers':answers}
    return source+'\n- Dokument-Geräte: '+json.dumps(value,ensure_ascii=False)


def choice(question,quantity,included=()):
    selected=next(row for row in question['choices'] if row['quantity']==quantity and row['basis']=='EXPLICIT_QUANTITY')
    return {'question_id':question['id'],'selected_evidence_id':selected['id'],
            'override_confirmed':True,'included_member_ids':list(included)}


def test_known_absence_unknown_and_separate_compute_family_are_source_bound():
    source='ECUs: 0\nRaspberry Pi: 1\nGateways: 0'
    value=intake.document_quantity_analysis(source,facts(source))
    assert value['roles']['sensors']=={'state':'UNKNOWN','quantity':None,'evidence_ids':[]}
    assert value['roles']['gateways']['state']=='KNOWN' and value['roles']['gateways']['quantity']==0
    assert value['roles']['ecus']['state']=='KNOWN' and value['roles']['ecus']['quantity']==1
    for row in value['evidence']:
        if row['source_span'] is not None:
            assert source[slice(*row['source_span'])]==row['source_quote']


@pytest.mark.parametrize('provided_project',[None,'network-project-other'])
def test_current_known_total_cannot_gain_authority_without_current_project(provided_project):
    source='2 Sensoren';components=facts(source)
    analysis=intake.document_quantity_analysis(source,components)
    prompt=envelope(source,components,analysis,[])
    raw=json.loads(prompt.split('- Dokument-Geräte: ',1)[1])
    raw['project_id']=provided_project
    with pytest.raises(ValueError,match='Projekt'):
        intake.reviewed_document_evidence(source+'\n- Dokument-Geräte: '+json.dumps(raw),expected_project_id=PROJECT)
    checked=intake.reviewed_document_evidence(prompt,expected_project_id=PROJECT)
    assert checked['quantity_analysis']['roles']['sensors']['quantity']==2


def test_legacy_facts_keep_source_validation_without_new_unbound_total_authority():
    source='2 Sensoren';components=facts(source)
    analysis=intake.document_quantity_analysis(source,components)
    raw=json.loads(envelope(source,components,analysis,[]).split('- Dokument-Geräte: ',1)[1])
    for key in ['project_id','quantity_questions','quantity_answers']:raw.pop(key)
    checked=intake.reviewed_document_evidence(source+'\n- Dokument-Geräte: '+json.dumps(raw),expected_project_id=PROJECT)
    assert checked['quantity_analysis']['roles']['sensors']['state']=='UNKNOWN'
    assert checked['effective_components']==components


def test_examples_never_authorize_inventory_totals():
    source='# Beispiele\n2 Sensoren'
    value=intake.document_quantity_analysis(source,facts(source))
    assert value['roles']['sensors']['state']=='UNKNOWN'
    assert value['roles']['sensors']['evidence_ids']==[]


def test_independent_systems_keep_their_source_counts_and_hierarchy_stays_unknown():
    source='# Werk A\n2 Sensoren\n# Werk B\n3 Sensoren'
    value=intake.document_quantity_analysis(source,facts(source))
    assert value['roles']['sensors']['quantity']==5
    assert {tuple(row['source_context_full']) for row in value['evidence']}=={('Werk A',),('Werk B',)}
    source='# Anlage\n5 Sensoren\n## Raum A\n2 Sensoren\n## Raum B\n3 Sensoren'
    value=intake.document_quantity_analysis(source,facts(source))
    assert value['roles']['sensors']['state']=='UNKNOWN'
    assert value['questions'][0]['kind']=='QUANTITY_SCOPE_UNKNOWN'


def test_repeated_same_scope_count_needs_explicit_review_and_preserves_every_original():
    source='Sensoren: 2\nSensoren: 3'
    components=facts(source)
    before=deepcopy(components)
    analysis=intake.document_quantity_analysis(source,components)
    assert analysis['roles']['sensors']['state']=='CONFLICT'
    assert {row['source_quote'] for row in analysis['evidence']}=={'Sensoren: 2','Sensoren: 3'}
    with pytest.raises(ValueError,match='Gerätemengen|Gerätemenge'):
        intake.reviewed_document_evidence(envelope(source,components,analysis,[]),expected_project_id=PROJECT)
    answers=[choice(analysis['questions'][0],2)]
    result=intake.reviewed_document_evidence(envelope(source,components,analysis,answers),expected_project_id=PROJECT)
    assert components==before and result['components']==before
    assert [row['quantity'] for row in result['effective_components']]==[2]
    assert result['quantity_analysis']['roles']['sensors']['quantity']==2
    assert result['quantity_decisions'][0]['override_confirmed'] is True


def test_stale_question_foreign_project_unknown_selection_and_duplicate_answer_fail_closed():
    source='2 Sensoren\n3 Sensoren';components=facts(source)
    analysis=intake.document_quantity_analysis(source,components);answer=choice(analysis['questions'][0],2)
    call=lambda questions,answers,project=PROJECT:intake.validate_document_quantity_answers(
        source,components,questions,answers,project_id=project,expected_project_id=PROJECT)
    altered=deepcopy(analysis['questions']);altered[0]['choices'][0]['quantity']=999
    with pytest.raises(ValueError):call(altered,[answer])
    with pytest.raises(ValueError):call(analysis['questions'],[answer],'network-project-other')
    with pytest.raises(ValueError):call(analysis['questions'],[{**answer,'selected_evidence_id':'forged'}])
    with pytest.raises(ValueError):call(analysis['questions'],[answer,answer])
    with pytest.raises(ValueError):call(analysis['questions'],[{**answer,'override_confirmed':False}])


def test_list_members_have_source_counts_and_conflicting_total_needs_explicit_membership():
    source='Sensoren: 2\nSensoren:\n- Temperatursensor\n- Luftfeuchtigkeitssensor\n- Lichtschranke'
    components=facts(source);analysis=intake.document_quantity_analysis(source,components)
    assert analysis['roles']['sensors']['state']=='CONFLICT'
    question=analysis['questions'][0];members=question['members'];assert len(members)==3
    with pytest.raises(ValueError,match='Listenmitglieder'):
        intake.validate_document_quantity_answers(source,components,analysis['questions'],
            [choice(question,2,[row['id'] for row in members])],project_id=PROJECT,expected_project_id=PROJECT)
    result=intake.validate_document_quantity_answers(source,components,analysis['questions'],
        [choice(question,2,[row['id'] for row in members[:2]])],project_id=PROJECT,expected_project_id=PROJECT)
    assert result['quantity_analysis']['roles']['sensors']['quantity']==2
    assert len(result['effective_components'])==3  # total plus the two retained member facts


def test_final_count_gate_distinguishes_partial_inventory_and_known_zero():
    devices={'one':{'kind':'SENSOR','quantity':1}}
    evidence={'quantity_analysis':{'roles':{'sensors':{'state':'KNOWN','quantity':2}}}}
    assert intake._validate_source_device_quantities(devices,evidence,complete=False)==[]
    assert intake._validate_source_device_quantities(devices,evidence,complete=True)[0]['code']=='SOURCE_DEVICE_QUANTITY_CONFLICT'
    evidence['quantity_analysis']['roles']['sensors']['quantity']=0
    assert intake._validate_source_device_quantities(devices,evidence,complete=False)
    evidence['quantity_analysis']['roles']['sensors']={'state':'UNKNOWN','quantity':None}
    assert intake._validate_source_device_quantities(devices,evidence,complete=True)==[]
