import pytest
from backend.nis.agent.orchestration import project_intake as mod
from backend.nis.agent.tools.inventory_quantities import resolve_quantity_evidence

PROJECT='network-project-quantity-contract'


def answer(questions, selected):
    return [{'question_id':q['id'],'selected_evidence_id':selected(q)['id'],
             'override_confirmed':True,'included_member_ids':[]} for q in questions]


def test_family_selection_preserves_other_families():
    source='2 Temperatursensoren\n3 Temperatursensoren\n1 Drucksensor\n'
    data=mod.document_quantity_analysis(source,[])
    assert len(data['questions'])==1
    question=data['questions'][0]
    assert question['family'].startswith('family:')
    assert {e['quantity'] for e in question['evidence']}=={2,3}
    assert all('Druck' not in e['source_quote'] for e in question['evidence'])
    assert all('superseded_fact_ids' in choice for choice in question['choices'])
    selection=answer(data['questions'],lambda q:next(c for c in q['choices'] if c['quantity']==2))
    result=mod.validate_document_quantity_answers(source,[],data['questions'],selection,project_id=PROJECT,expected_project_id=PROJECT)
    assert result['quantity_analysis']['roles']['sensors']['quantity']==3


def test_disjoint_scopes_have_separate_questions():
    source='# Anlage A\n2 Temperatursensoren\n3 Temperatursensoren\n# Anlage B\n4 Drucksensoren\n5 Drucksensoren\n'
    data=mod.document_quantity_analysis(source,[])
    assert len(data['questions'])==2
    assert {tuple(q['scope']) for q in data['questions']}=={('Anlage A',),('Anlage B',)}
    selection=answer(data['questions'],lambda q:min(q['choices'],key=lambda x:x['quantity']))
    result=mod.validate_document_quantity_answers(source,[],data['questions'],selection,project_id=PROJECT,expected_project_id=PROJECT)
    assert result['quantity_analysis']['roles']['sensors']['quantity']==6


def row(ident,family,count,basis='EXPLICIT_QUANTITY'):
    return {'id':ident,'role':'sensors','family':family,'quantity':count,'source_context':[],
            'system_scope':[],'source_quote':ident,'source_context_full':[],'source_span':None,
            'fact_ids':['fact-'+ident],'basis':basis,'name':ident}


def test_total_against_members_is_one_scoped_group():
    evidence=[row('total','sensoren',2),*[row('member'+str(i),'@member:'+str(i),1,'REVIEWABLE_INVENTORY_MEMBER') for i in range(3)]]
    state=resolve_quantity_evidence(evidence)
    assert state['roles']['sensors']['state']=='CONFLICT'
    group=state['conflicts'][0]
    assert group['family']=='scope_total_vs_families' and group['scope']==[]
    assert set(group['evidence_ids'])=={r['id'] for r in evidence}


def test_parent_child_is_unknown_never_an_arbitrary_choice():
    a=row('a','sensoren',5);b=row('b','sensoren',2);a['source_context']=['A'];b['source_context']=['A','B']
    state=resolve_quantity_evidence([a,b])
    assert state['roles']['sensors']['state']=='UNKNOWN' and not state['conflicts']


def make_list_facts(source):
    found=mod.document_component_sources(mod.document_source_references(source))
    facts=[]
    for unit in found:
        if unit.get('inventory_role'):
            facts.append({'name':unit['text'].lstrip('- ').strip(),'kind':'INSTANCE','role':'SENSOR','quantity':1,
                'source_quote':unit['text'],'source_context':unit['source_context']})
        elif unit['policy'] and unit['policy']['kind']=='INSTANCE':
            facts.append({'name':unit['text'].strip(),'source_quote':unit['text'],'source_context':unit['source_context'],**unit['policy']})
    return facts


def test_total_two_vs_three_members_requires_exact_subset():
    source='Sensoren: 2\nSensoren:\n- Temperatursensor\n- Lichtschranke\n- Drucksensor\n'
    facts=make_list_facts(source);data=mod.document_quantity_analysis(source,facts)
    q=data['questions'][0]
    assert len(data['questions'])==1 and q['family']=='scope_total_vs_families'
    assert len(q['members'])==3
    total=next(c for c in q['choices'] if c['basis']=='EXPLICIT_QUANTITY')
    members=next(c for c in q['choices'] if c['basis']=='COUNTED_MEMBERS')
    raw={'question_id':q['id'],'selected_evidence_id':total['id'],'override_confirmed':True,
         'included_member_ids':[m['id'] for m in q['members'][:2]]}
    result=mod.validate_document_quantity_answers(source,facts,data['questions'],[raw],project_id=PROJECT,expected_project_id=PROJECT)
    assert result['quantity_analysis']['roles']['sensors']['quantity']==2
    assert len(result['superseded_quantity_fact_ids'])==1
    with pytest.raises(ValueError):
        mod.validate_document_quantity_answers(source,facts,data['questions'],[{**raw,'included_member_ids':[]}],project_id=PROJECT,expected_project_id=PROJECT)
    allmembers={**raw,'selected_evidence_id':members['id'],'included_member_ids':[m['id'] for m in q['members']]}
    result=mod.validate_document_quantity_answers(source,facts,data['questions'],[allmembers],project_id=PROJECT,expected_project_id=PROJECT)
    assert result['quantity_analysis']['roles']['sensors']['quantity']==3
    assert set(members['superseded_fact_ids']).issubset(set(result['superseded_quantity_fact_ids']))


def test_total_and_independent_families_are_unknown_not_partial_choice():
    evidence=[row('total','sensoren',2),row('temp','temperatursensoren',2),row('pressure','drucksensoren',1)]
    result=resolve_quantity_evidence(evidence)
    assert result['roles']['sensors']['state']=='UNKNOWN'
    assert not result['conflicts']


def test_total_and_conflicting_family_are_unknown():
    evidence=[row('total','sensoren',2),row('a','temperatursensoren',2),row('b','temperatursensoren',3)]
    result=resolve_quantity_evidence(evidence)
    assert result['roles']['sensors']['state']=='UNKNOWN'
    assert not result['conflicts']


def test_invalid_number_mask_preserves_offsets_and_other_integer():
    from backend.nis.agent.tools.inventory_quantities import mask_invalid_quantity_tokens, quantity_analysis
    source='25 ECUs, 19.2kbit/s, -1 Sensoren, - 1 Aktor, v2.0.1'
    masked=mask_invalid_quantity_tokens(source)
    assert len(masked)==len(source)
    assert masked[:7]==source[:7] and '- 1 Aktor' in masked
    assert '19.2' not in masked and '-1 Sensoren' not in masked and '2.0.1' not in masked
    result=quantity_analysis(source,contexts=([0],[[]]))
    assert result['roles']['ecus']['quantity']==25
    assert result['roles']['sensors']['state']=='UNKNOWN'
    assert result['roles']['actuators']['quantity']==1



def test_mixed_registered_role_units_are_kept():
    source='Projekt mit einem Raspberry-Pi, drei Temperatursensoren, zwei Aktoren'
    result=mod.document_quantity_analysis(source,[])
    assert result['roles']['ecus']['quantity']==1
    assert result['roles']['sensors']['quantity']==3
    assert result['roles']['actuators']['quantity']==2


def test_repeated_equal_claims_preserved_when_conflicting_claim_is_superseded():
    source='2 Temperatursensoren\n2 Temperatursensoren\n3 Temperatursensoren\n'
    data=mod.document_quantity_analysis(source,[]);q=data['questions'][0]
    chosen=next(c for c in q['choices'] if c['quantity']==2)
    selected=answer(data['questions'],lambda _:chosen)
    result=mod.validate_document_quantity_answers(source,[],data['questions'],selected,project_id=PROJECT,expected_project_id=PROJECT)
    assert result['quantity_analysis']['roles']['sensors']['quantity']==2
    retained=result['quantity_analysis']['roles']['sensors']['evidence_ids']
    assert len(retained)==2


from backend.nis.agent.orchestration import project_intake as intake

def components(source):
    result=[]
    for unit in intake.document_component_sources(intake.document_source_references(source)):
        policy=unit.get('policy')
        if unit.get('inventory_role') and policy is None:policy={'kind':'INSTANCE','role':unit['inventory_role'],'quantity':1}
        if policy:
            result.append({**policy,'name':unit['text'][:120],'source_quote':unit.get('source_quote',unit['text']),'source_context':unit['source_context']})
    return result

def test_typed_group_and_individual_members_in_disjoint_systems_are_additive():
    source='# Anlage A\n2 Temperatursensoren\n# Anlage B\nSensoren:\n- Lichtschranke'
    value=intake.document_quantity_analysis(source,components(source))
    assert value['roles']['sensors']['state']=='KNOWN'
    assert value['roles']['sensors']['quantity']==3
    assert value['questions']==[]

def test_protected_quantity_decision_carries_family_scope_and_selected_facts():
    source='# Anlage A\n2 Temperatursensoren\n3 Temperatursensoren\n1 Drucksensor'
    facts=components(source);analysis=intake.document_quantity_analysis(source,facts);question=analysis['questions'][0]
    chosen=next(row for row in question['choices'] if row['quantity']==2)
    checked=intake.validate_document_quantity_answers(source,facts,analysis['questions'],[{
        'question_id':question['id'],'selected_evidence_id':chosen['id'],'override_confirmed':True,'included_member_ids':[],
    }],project_id='network-project-binding',expected_project_id='network-project-binding')
    decision=checked['quantity_decisions'][0]
    assert decision['family']==question['family']
    assert decision['source_context']==['Anlage A']
    assert decision['selected_fact_ids']==chosen['fact_ids']
    assert checked['quantity_analysis']['roles']['sensors']['quantity']==3
