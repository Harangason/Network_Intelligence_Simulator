from backend.nis.agent.orchestration import project_intake as mod


def facts_for(source):
    units=mod.document_component_sources(mod.document_source_references(source));facts=[]
    for unit in units:
        text=unit['text'].strip()
        if unit.get('inventory_role'):
            kind='CATEGORY' if 'Lichtschranke' in text else 'INSTANCE'
            facts.append({'name':text.lstrip('- ').strip(),'kind':kind,'role':'SENSOR',
                'quantity':None if kind=='CATEGORY' else 1,'source_quote':text,
                'source_context':unit['source_context']})
        elif unit['policy'] and unit['policy']['kind']=='INSTANCE':
            facts.append({'name':text,'source_quote':text,'source_context':unit['source_context'],**unit['policy']})
    return facts


def test_two_instances_and_one_category_stay_unknown_without_extra_quantity_question():
    source='Sensoren:\n- Temperatursensor\n- Drucksensor\n- Lichtschranke\n'; facts=facts_for(source)
    data=mod.document_quantity_analysis(source,facts)
    state=data['roles']['sensors']
    assert state['state']=='UNKNOWN' and state['quantity'] is None
    assert state['unknown_reason']=='UNQUANTIFIED_CATEGORY'
    assert not data['questions']
    checked=mod.validate_document_quantity_answers(source,facts,[],[],project_id='network-project-quantity-contract',expected_project_id='network-project-quantity-contract')
    assert checked['quantity_analysis']['roles']['sensors']['state']=='UNKNOWN'
    assert len(checked['effective_components'])==3


def test_same_scope_source_total_covers_category_without_forced_count():
    source='Sensoren: 3\nSensoren:\n- Temperatursensor\n- Drucksensor\n- Lichtschranke\n';facts=facts_for(source)
    data=mod.document_quantity_analysis(source,facts)
    assert data['roles']['sensors']['state']=='KNOWN' and data['roles']['sensors']['quantity']==3
    assert not data['questions']


def test_total_in_other_scope_does_not_cover_category():
    source='# A\nSensoren: 3\n# B\nSensoren:\n- Temperatursensor\n- Drucksensor\n- Lichtschranke\n';facts=facts_for(source)
    data=mod.document_quantity_analysis(source,facts)
    assert data['roles']['sensors']['state']=='UNKNOWN'


def test_real_conflict_not_erased_by_category():
    source='Sensoren: 2\nSensoren: 3\nSensoren:\n- Lichtschranke\n';facts=facts_for(source)
    data=mod.document_quantity_analysis(source,facts)
    assert data['roles']['sensors']['state']=='CONFLICT'
    assert any(q['kind']=='QUANTITY_CONFLICT' for q in data['questions'])
