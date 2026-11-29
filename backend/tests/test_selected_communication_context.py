"""Selected sender view: deterministic context only, no model/runtime proof."""
from copy import deepcopy
import json
import pytest
from backend.nis.agent.orchestration.local_reasoner import _reference_selected_communication_context as view
from backend.tests.test_reference_reasoner import reasoner_with_transport, run_reference, effective_reference_context


def inputs():
    devices = [
        {'id': 'sensor', 'kind': 'SENSOR', 'owner_device_id': 'controller', 'name': 'Sensor'},
        {'id': 'actuator', 'kind': 'ACTUATOR', 'owner_device_id': 'controller', 'name': 'Actuator'},
        {'id': 'controller', 'kind': 'CONTROLLER', 'owner_device_id': None, 'name': 'Controller'},
        {'id': 'other', 'kind': 'SENSOR', 'owner_device_id': None, 'name': 'Other'},
    ]
    candidate = {'devices': devices, 'ports': [{'id': 'ps','device_id':'sensor'}, {'id':'pc','device_id':'controller'}],
        'measurements':[{'device_id':'sensor','measurement_id':'temperature'}],
        'commands':[{'device_id':'actuator','definition':{'semantic':{'meaning':'input command'}}}],
        'functions':[{'id':'f','executor_device_ids':['controller']}]}
    catalogs={'measurements':[{'id':'temperature','unit':'C'}]}
    messages=[{'id':'m1','producer_device_id':'sensor','consumer_device_ids':['controller']},
              {'id':'m2','producer_device_id':'controller','consumer_device_ids':['actuator']}]
    return candidate,catalogs,messages


def test_exact_readonly_view_preserves_unknowns_and_does_not_mutate():
    candidate, catalogs, messages = inputs()
    before=deepcopy((candidate,catalogs,messages))
    selected=view(candidate,['sensor','actuator','other','controller'],catalogs,messages)
    assert (candidate,catalogs,messages)==before
    sensor=selected['sensor']; actuator=selected['actuator']; other=selected['other']; controller=selected['controller']
    assert sensor['producer_device']==candidate['devices'][0]
    assert sensor['producer_actual_ports']==[candidate['ports'][0]] and sensor['owner_actual_ports']==[candidate['ports'][1]]
    assert sensor['functional_owner_proposal']==candidate['devices'][2]
    assert sensor['actual_sensor_measurement_choice']==candidate['measurements'][0]
    assert sensor['actual_sensor_measurement_profile']==catalogs['measurements'][0]
    assert actuator['actual_actuator_input_command']==candidate['commands'][0]
    assert actuator['existing_incoming_messages_read_only']==[messages[1]]
    assert actuator['existing_outgoing_messages_read_only']==[]
    assert other['functional_owner_proposal'] is None and other['owner_actual_ports']==[]
    assert other['actual_sensor_measurement_choice'] is None and other['actual_sensor_measurement_profile'] is None
    assert other['actual_actuator_input_command'] is None
    assert controller['actual_functions_on_this_device']==candidate['functions']
    assert controller['actual_owned_devices']==candidate['devices'][:2]
    selected['sensor']['producer_device']['name']='changed copy'
    assert candidate==before[0]


@pytest.mark.parametrize('kind',['empty','foreign','duplicate','wrong_owner','wrong_measurement','duplicate_device','duplicate_profile','duplicate_measurement','duplicate_command'])
def test_invalid_identity_or_foreign_bindings_fail_closed(kind):
    candidate,catalogs,messages=inputs(); selection=['sensor']
    if kind=='empty': selection=[]
    elif kind=='foreign': selection=['missing']
    elif kind=='duplicate': selection=['sensor','sensor']
    elif kind=='wrong_owner': candidate['devices'][0]['owner_device_id']='missing'
    elif kind=='wrong_measurement': candidate['measurements'][0]['measurement_id']='missing'
    elif kind=='duplicate_device': candidate['devices'].append(deepcopy(candidate['devices'][0]))
    elif kind=='duplicate_profile': catalogs['measurements'].append(deepcopy(catalogs['measurements'][0]))
    elif kind=='duplicate_measurement': candidate['measurements'].append(deepcopy(candidate['measurements'][0]))
    elif kind=='duplicate_command': candidate['commands'].append(deepcopy(candidate['commands'][0]))
    before=deepcopy((candidate,catalogs,messages))
    with pytest.raises(ValueError): view(candidate,selection,catalogs,messages)
    assert (candidate,catalogs,messages)==before


def test_real_mock_planning_payload_binds_selected_view_to_full_source(monkeypatch):
    captured=[]
    instance,prepared,observed=reasoner_with_transport(monkeypatch,capture=captured)
    original=deepcopy(prepared)
    result=run_reference(instance,prepared)
    communication=[]
    for payload in captured:
        context=effective_reference_context(payload['messages'])
        ids=context['producer_device_ids_for_this_stage']
        if not ids:
            assert 'selected_communication_context' not in context
            continue
        communication.append(context)
        assert context['original_source']==prepared['source_evidence']['source_text']
        assert context['selected_communication_context']==view(context['current_candidate'],ids,context['registered_catalogs'],context['known_communication'])
        selection=json.loads(payload['messages'][-1]['content'])['nis_current_selection']
        assert selection['selected_communication_context']==context['selected_communication_context']
        assert 'keine automatische Empfängerwahl' in selection['instruction']
    assert communication and prepared==original
    assert result['canonical_writes'] is False


def test_owner_read_view_uses_only_selected_open_peripherals_and_real_profile_hosts():
    from backend.nis.agent.orchestration.local_reasoner import _reference_selected_owner_context
    candidate, catalogs, messages=inputs()
    candidate['devices'][0]['owner_device_id']=None
    before=deepcopy(candidate)
    selected=_reference_selected_owner_context(candidate,['sensor'])
    assert [x['device']['id'] for x in selected['selected_peripherals']]==['sensor']
    assert selected['selected_peripherals'][0]['device']['owner_device_id'] is None
    assert [x['device']['id'] for x in selected['controller_gateway_candidates']]==['controller']
    assert selected['controller_gateway_candidates'][0]['actual_functions_on_this_device']==candidate['functions']
    assert candidate==before
    for ids in ([],['missing'],['sensor','sensor'],['controller'],['actuator']):
        with pytest.raises(ValueError): _reference_selected_owner_context(candidate,ids)
    candidate['devices'].append(deepcopy(candidate['devices'][0]))
    with pytest.raises(ValueError): _reference_selected_owner_context(candidate,['sensor'])


def test_rebased_anchor_exposes_current_owner_and_sender_views_without_source_loss():
    from backend.nis.agent.orchestration.local_reasoner import _reference_context_messages, _reference_selected_owner_context
    candidate,catalogs,messages=inputs()
    candidate['devices'][0]['owner_device_id']=None
    old={'original_source':'Originalquelle bleibt vollständig.','current_candidate':deepcopy(candidate),
         'registered_catalogs':deepcopy(catalogs),'known_communication':deepcopy(messages),
         'planning_stage':'previous','instruction':'old','output_fields_for_this_stage':[]}
    first,_,_=_reference_context_messages([],None,old,'system',131072)
    anchor=[*deepcopy(first),{'role':'assistant','content':'{"original_reply":true}'}]
    history=[*deepcopy(anchor),{'role':'user','content':'x'*125000}]
    current=deepcopy(old)
    current.update(planning_stage='selection',instruction='actual current',producer_device_ids_for_this_stage=['sensor'],
                   owner_device_ids_for_this_stage=['sensor'])
    current['current_candidate']['devices'][0]['name']='Current Sensor'
    current['current_candidate']['ports'][0]['id']='current-port'
    expected_sender=view(current['current_candidate'],['sensor'],current['registered_catalogs'],current['known_communication'])
    current['selected_communication_context']=deepcopy(expected_sender)
    before=deepcopy((old,current,history))
    wire,fallback,rebased=_reference_context_messages(history,old,current,'system',131072,anchor=(anchor,old))
    selection=json.loads(wire[-1]['content'])['nis_current_selection']
    assert rebased and wire==fallback and wire[:len(anchor)]==anchor
    assert selection['producer_device_ids_for_this_stage']==['sensor']
    assert selection['owner_device_ids_for_this_stage']==['sensor']
    assert selection['selected_communication_context']==expected_sender
    assert selection['selected_owner_context']==_reference_selected_owner_context(current['current_candidate'],['sensor'])
    assert selection['selected_communication_context']['sensor']['producer_actual_ports'][0]['id']=='current-port'
    assert selection['selected_owner_context']['selected_peripherals'][0]['device']['name']=='Current Sensor'
    assert effective_reference_context(wire)==current and current['original_source']==old['original_source']
    assert (old,current,history)==before


def test_actual_mock_owner_stage_exposes_original_devices_and_hosts_before_ports(monkeypatch):
    from backend.nis.agent.orchestration.local_reasoner import _reference_selected_owner_context
    def leave_open(candidate,context,payload,prepared):
        for row in candidate.get('devices',[]):
            if row['kind'] in {'SENSOR','ACTUATOR'}:
                row['owner_device_id']=None
    captured=[]
    instance,prepared,observed=reasoner_with_transport(monkeypatch,capture=captured,
        inventory_mutator=leave_open,derivation_mutator=leave_open)
    original=deepcopy(prepared)
    result=run_reference(instance,prepared)
    owners=[]
    for payload in captured:
        context=effective_reference_context(payload['messages'])
        identities=context.get('owner_device_ids_for_this_stage',[])
        if not identities: continue
        selection=json.loads(payload['messages'][-1]['content'])['nis_current_selection']
        assert selection['owner_device_ids_for_this_stage']==identities
        assert selection['selected_owner_context']==_reference_selected_owner_context(context['current_candidate'],identities)
        assert context['original_source']==original['source_evidence']['source_text']
        owners.append(context)
    assert owners and original==prepared and result['canonical_writes'] is False
