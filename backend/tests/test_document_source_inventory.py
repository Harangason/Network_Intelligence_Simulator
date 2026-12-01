import bisect
import pytest
from backend.nis.agent.orchestration import project_intake as mod


def units(text, prefix=''):
    return mod.document_component_sources(mod.document_source_references(text), scope_prefix=prefix)


def proposal(source, role, kind='INSTANCE', quantity=1, prefix=''):
    rows=mod.document_source_references(source)
    found=mod.document_component_sources(rows, scope_prefix=prefix)
    unit=next(u for u in found if u.get('inventory_role')==role)
    value={'summary':'Inventar', 'proposed_task':'Originalquelle','assumptions':[],'open_questions':[],
        'components':{unit['source_ref']:{'kind':kind, 'role':role, 'quantity':quantity}},'technologies':[]}
    if kind == 'CATEGORY': value['open_questions']=['Welche konkrete Anzahl ist belegt?']
    resolved=mod.resolve_document_references(value,rows,scope_prefix=prefix)
    return mod.validate_document_interpretation(resolved,source,scope_prefix=prefix)


@pytest.mark.parametrize(('heading','member','role'), [('Sensoren:', 'Lichtschranke', 'SENSOR'), ('Aktoren', 'Statusleuchte', 'ACTUATOR')])
def test_ambiguous_named_member_can_be_reviewable_source_bound_instance_or_category(heading,member,role):
    source=heading+'\n- '+member+'\n'
    row=next(row for row in units(source) if member in row['text'])
    assert row['policy'] is None and row['inventory_role']==role
    result=proposal(source,role)
    assert result['components'][0]['source_quote']=='- '+member
    assert result['components'][0]['source_context']==[heading]
    assert result['components'][0]['quantity']==1
    assert proposal(source,role,'CATEGORY',None)['components'][0]['kind']=='CATEGORY'


def test_plain_caption_context_is_semantic_and_keeps_numbered_rows_data():
    text = '# System A\nSensoren:\n- Temperatursensor\nSensoren: 0\n'
    offsets, contexts = mod.document_source_contexts(text)
    at = text.index('- Temperatur')
    context = contexts[bisect.bisect_right(offsets, at)-1]
    assert context == ['System A', 'Sensoren:']
    assert mod.document_system_scope(context) == ['System A']
    assert mod.document_source_scope(context) == ['System A']
    assert mod.document_component_policy('Sensoren: 0')['kind'] == 'REQUIREMENT'


def test_window_prefix_uses_exact_same_original_context():
    source='# System A\nSensoren:\n- Temperatursensor\n- Lichtschranke\n'
    cut=source.index('- Lichtschranke'); full=units(source); window=units(source[cut:], source[:cut])
    expected=next(row for row in full if 'Lichtschranke' in row['text'])
    actual=next(row for row in window if 'Lichtschranke' in row['text'])
    assert actual['source_context']==expected['source_context']==['System A', 'Sensoren:']
    assert actual['inventory_role']==expected['inventory_role']=='SENSOR'
    assert proposal(source[cut:],'SENSOR',prefix=source[:cut])['components'][0]['quantity']==1


def test_singular_unknown_can_remain_open_category():
    source='# System A\nSensoren:\n- Temperatur\n'
    item=next(row for row in units(source) if 'Temperatur' in row['text'])
    assert item['policy'] is None and item['inventory_role']=='SENSOR'
    assert proposal(source,'SENSOR','CATEGORY',None)['components'][0]['kind']=='CATEGORY'


@pytest.mark.parametrize('line', ['- Temperatursensoren', '- optionaler Temperatursensor', '- Temperatursensor oder Drucksensor', '- CAN', '- v2.0'])
def test_non_single_or_transport_rows_not_inventory_proposal_options(line):
    found=units('Sensoren:\n'+line+'\n')
    assert not any(row.get('inventory_role') for row in found)


def test_example_section_evidence_intent_does_not_claim_installation():
    found=units('# Beispiele\n2 Sensoren\n')
    item=next(row for row in found if '2 Sensoren' in row['text'])
    assert item['source_intent']=='ILLUSTRATION'
    assert item['policy']['kind'] != 'INSTANCE'


def test_wrong_role_and_quantity_are_rejected():
    source='Sensoren:\n- Lichtschranke\n'
    rows=mod.document_source_references(source);unit=next(u for u in mod.document_component_sources(rows) if u.get('inventory_role'))
    for role,qty in [('ACTUATOR',1),('SENSOR',2)]:
        value={'summary':'Inventar','proposed_task':'Quelle','assumptions':[],'open_questions':[],
          'components':{unit['source_ref']:{'kind':'INSTANCE','role':role,'quantity':qty}},'technologies':[]}
        with pytest.raises(ValueError):
            mod.validate_document_interpretation(mod.resolve_document_references(value,rows),source)


def test_two_named_systems_keep_own_context_and_unit_offsets():
    text='# Anlage A\nSensoren:\n- Temperatursensor\n# Anlage B\nSensoren:\n- Temperatursensor\n'
    found=[row for row in units(text) if row['policy'] and row['policy']['kind']=='INSTANCE']
    assert len(found)==2
    assert found[0]['source_context']==['Anlage A','Sensoren:']
    assert found[1]['source_context']==['Anlage B','Sensoren:']
    assert found[0]['source_ref'] != found[1]['source_ref']


def test_private_schema_preserves_two_source_bound_choices():
    source='Sensoren:\n- Lichtschranke\n'
    rows=mod.document_source_references(source)
    row=next(u for u in mod.document_component_sources(rows) if u.get('inventory_role'))
    wire=mod.document_output_schema(source,mod.DocumentInterpretation.model_json_schema())
    encoded=mod.document_model_output_schema(wire,rows)
    choices=encoded['properties']['components']['properties'][row['source_ref']]['anyOf']
    assert {(c['properties']['kind']['enum'][0], c['properties']['role']['enum'][0]) for c in choices}=={('INSTANCE','SENSOR'),('CATEGORY','SENSOR')}
    instance=next(c for c in choices if c['properties']['kind']['enum']==['INSTANCE'])
    assert instance['properties']['quantity']['enum']==[1]
    category=next(c for c in choices if c['properties']['kind']['enum']==['CATEGORY'])
    assert category['properties']['quantity']=={'type':'null'}


def test_example_instance_cannot_be_authorized_by_fake_inventory_role():
    source='# Beispiele\nSensoren:\n- Lichtschranke\n'
    value={'summary':'Inventar','proposed_task':'Quelle','assumptions':[],'open_questions':[],
        'components':[{'name':'Lichtschranke','source_quote':'- Lichtschranke','source_context':['Beispiele','Sensoren:'],
                       'kind':'INSTANCE','role':'SENSOR','quantity':1}],'technologies':[]}
    with pytest.raises(ValueError):
        mod.validate_document_interpretation(value,source)


def test_all_inventory_members_required_in_schema_and_final_coverage():
    source='Sensoren:\n- Temperatursensor\n- Lichtschranke\n- Drucksensor\n'
    rows=mod.document_source_references(source); found=mod.document_component_sources(rows)
    members=[row for row in found if row.get('inventory_role')]
    assert len(members)==3 and all(row['required'] for row in members)
    required=mod.document_component_grounding(rows)['required_components']
    assert all(row['source_ref'] in required for row in members)
    wire=mod.document_output_schema(source,mod.DocumentInterpretation.model_json_schema())
    schema=mod.document_model_output_schema(wire,rows)
    assert all(row['source_ref'] in schema['properties']['components']['required'] for row in members)
    claims={row['source_ref']:{'kind':'INSTANCE','role':'SENSOR','quantity':1} for row in members[:2]}
    payload={'summary':'Inventar','proposed_task':'Quelle','assumptions':[],'open_questions':[],
             'components':claims,'technologies':[]}
    with pytest.raises(ValueError,match='Wesentliche getrennte Quellenangabe fehlt'):
        mod.validate_document_interpretation(mod.resolve_document_references(payload,rows),source)


@pytest.mark.parametrize('source', ['Sensoren:\n', 'Sensoren:\n- CAN\n'])
def test_empty_or_unresolvable_inventory_caption_is_retained_open(source):
    found=units(source)
    caption=next(row for row in found if row['text']=='Sensoren:')
    assert caption['required']
    assert caption['policy']=={'kind':'CATEGORY','role':'SENSOR','quantity':None}


def test_explicit_zero_is_data_not_numbered_section():
    source='0 Gateways\n1 Controller\n'
    offsets, contexts=mod.document_source_contexts(source)
    for pos in (0, source.index('1 Controller')):
        context=contexts[bisect.bisect_right(offsets,pos)-1]
        assert mod.document_source_scope(context)==[]
        assert mod.document_system_scope(context)==[]
