from backend.nis.engineering.communication.device_communication import communication_findings
from backend.nis.engineering.communication.device_communication import actuator_command_template
from backend.nis.engineering.communication.device_communication import EXECUTION_STATES


def test_class_two_generation_adds_status_without_function_or_replacing_measurement():
    from backend.nis.engineering.communication.device_communication import complete_new_actuator_messages
    from backend.nis.engineering.communication.device_communication import ECU_STATES
    changes = [
        {'object_type': 'HardwareNode', 'local_ref': 'node', 'data': {'name': 'Smart', 'device_type': 'SensorController', 'device_class': 2}},
        {'object_type': 'Message', 'local_ref': 'msg', 'data': {'name': 'Measurement', 'dlc': 2, 'configuration': {'transport_unit': {'producer_ref': '$node'}}}},
        {'object_type': 'Signal', 'local_ref': 'value', 'data': {'name': 'Temperature', 'message_id': '$msg', 'start_bit': 0, 'length_bits': 8}},
    ]
    complete_new_actuator_messages(changes, {'HardwareNode': [], 'Message': [], 'Signal': []})
    status = next(c['data'] for c in changes if c['data']['name'] == 'SmartStatus')
    assert status['start_bit'] == 8
    assert status['data']['enum_values'] == ECU_STATES
    assert not any(c['object_type'] == 'Function' for c in changes)


def test_function_output_keeps_controller_status_in_separate_frame():
    from backend.nis.engineering.communication.device_communication import complete_new_actuator_messages
    changes = [
        {'object_type': 'HardwareNode', 'local_ref': 'node', 'data':
            {'name': 'Elektromotorsteuerung', 'device_type': 'ECU', 'device_class': 3}},
        {'object_type': 'Message', 'local_ref': 'status', 'data': {'name': 'Controller status',
            'dlc': 1, 'configuration': {'transport_unit': {'producer_ref': '$node'}}}},
        {'object_type': 'Message', 'local_ref': 'output', 'data': {'name': 'Functional output',
            'dlc': 2, 'configuration': {'communication_contract': {'scope': 'FUNCTION_OUTPUT'},
                'transport_unit': {'producer_ref': '$node'}}}},
        {'object_type': 'Signal', 'local_ref': 'value', 'data':
            {'name': 'ElektromotorDrehmomentIst', 'message_id': '$output', 'start_bit': 0,
             'length_bits': 15, 'data_type': 'signed'}},
    ]
    complete_new_actuator_messages(changes, {'HardwareNode': [], 'Message': [], 'Signal': []})
    status = [change['data'] for change in changes if change['object_type'] == 'Signal'
              and change['data']['name'] == 'ElektromotorsteuerungStatus']
    assert len(status) == 1
    assert status[0]['message_id'] == '$status'
    output_signals = [change['data']['name'] for change in changes if change['object_type'] == 'Signal'
                      and change['data'].get('message_id') == '$output']
    assert output_signals == ['ElektromotorDrehmomentIst']


def test_unknown_actuator_does_not_receive_an_invented_command():
    assert actuator_command_template({'name': 'AirbagIgniter'}) is None
    assert actuator_command_template({'name': 'TestSchaltausgang'})['length_bits'] == 1
    assert actuator_command_template({'name': 'TestStellglied'})['max_value'] == 100
    assert EXECUTION_STATES['ACCEPTED'] != EXECUTION_STATES['COMPLETED']


def test_minimum_model_checks_class_two_status_and_class_three_function():
    graph = {'HardwareNode': {
        'smart': {'id': 'smart', 'name': 'SmartSensor', 'device_type': 'SensorController', 'device_class': 2},
        'ecu': {'id': 'ecu', 'name': 'Engine', 'device_type': 'ECU', 'device_class': 3},
        'act': {'id': 'act', 'name': 'Actuator', 'device_type': 'ActuatorController', 'device_class': 1},
        'smart_act': {'id': 'smart_act', 'name': 'SmartActuator', 'device_type': 'ActuatorController', 'device_class': 2},
    }, 'Function': {}, 'Interface': {}, 'Message': {}, 'Signal': {}}
    findings = {(f['object_id'], f['code']) for f in communication_findings(graph)}
    assert ('smart', 'DEVICE_STATUS_MISSING') in findings
    assert ('smart', 'FUNCTION_MISSING') not in findings
    assert ('ecu', 'FUNCTION_MISSING') in findings
    assert ('act', 'ACTUATOR_FEEDBACK_MISSING') not in findings
    assert ('smart_act', 'ACTUATOR_FEEDBACK_MISSING') in findings


def test_empty_command_is_reported_at_model_review():
    message = {'id': 'command', 'name': 'Command', 'configuration': {'transport_unit': {'provenance': {'generator': 'wizard-local-actuator-command'}}}}
    graph = {'Message': {'command': message}}
    assert communication_findings(graph)[0]['code'] == 'COMMAND_SIGNALS_MISSING'
    graph['Signal'] = {'signal': {'id': 'signal', 'message_id': 'command'}}
    assert communication_findings(graph) == []


def test_explicit_generated_actuator_encoding_survives_model_boundary():
    from backend.nis.engineering.communication.device_communication import complete_new_actuator_messages
    definition = {'source': 'wizard-generic-actuator-v1', 'length_bits': 10, 'data_type': 'unsigned', 'unit': '%', 'factor': 0.1, 'min_value': 0, 'max_value': 100}
    changes = [
        {'object_type': 'HardwareNode', 'local_ref': 'act', 'data': {'name': 'DrivePrimaryCommand', 'device_type': 'ActuatorController', 'identity': {'actuator_command_template': definition}}},
        {'object_type': 'Message', 'local_ref': 'command', 'data': {'name': 'Drive command', 'dlc': 1, 'configuration': {'transport_unit': {'consumer_refs': ['$act'], 'provenance': {'generator': 'wizard-local-actuator-command'}}}}},
    ]
    complete_new_actuator_messages(changes, {'HardwareNode': [], 'Message': [], 'Signal': []})
    signal = next(c['data'] for c in changes if c['object_type'] == 'Signal')
    assert signal['length_bits'] == 10 and signal['factor'] == 0.1 and signal['max_value'] == 100
    assert changes[1]['data']['dlc'] == 2
    assert actuator_command_template({'name': 'DrivePrimaryCommand'}) is None


def test_explicit_safety_actuator_encoding_generates_command_and_feedback():
    from backend.nis.engineering.communication.device_communication import complete_new_actuator_messages
    definition = {
        'source': 'wizard-safety-actuator-v1', 'length_bits': 1, 'data_type': 'unsigned',
        'unit': 'code', 'factor': 1, 'min_value': 0, 'max_value': 1,
        'semantic': {'semantic_type': 'BOOLEAN', 'meaning': 'Sicherer Stopp angefordert'},
        'data': {'enum_values': {'RUN': 0, 'SAFE_STOP': 1}, 'default_value': 'RUN'},
    }
    changes = [
        {'object_type': 'HardwareNode', 'local_ref': 'act', 'data': {
            'name': 'SafetyAktor1', 'device_type': 'ActuatorController',
            'identity': {'actuator_command_template': definition}}},
        {'object_type': 'Message', 'local_ref': 'command', 'data': {
            'name': 'Safety command', 'dlc': 1,
            'configuration': {'transport_unit': {'consumer_refs': ['$act'],
                'provenance': {'generator': 'wizard-local-actuator-command'}}}}},
        {'object_type': 'Message', 'local_ref': 'feedback', 'data': {
            'name': 'Safety feedback', 'dlc': 1,
            'configuration': {'transport_unit': {'producer_ref': '$act'}}}},
    ]
    complete_new_actuator_messages(changes, {'HardwareNode': [], 'Message': [], 'Signal': []})
    command = next(c['data'] for c in changes if c['object_type'] == 'Signal' and c['data']['message_id'] == '$command')
    feedback = next(c['data'] for c in changes if c['object_type'] == 'Signal' and c['data']['message_id'] == '$feedback')
    assert command['length_bits'] == 1 and command['data']['default_value'] == 'RUN'
    assert feedback['semantic']['semantic_type'] == 'STATE'


def _hmi_status_partition_fixture(*, status_length=4, target_b_on=False):
    import json
    from backend.nis.engineering.communication.device_communication import complete_new_actuator_messages
    node = {'id': 'ecu', 'name': 'ECU', 'device_type': 'ECU', 'device_class': 4}
    existing = {
        'HardwareNode': [node, {'id': 'hmi-a', 'name': 'HMI A', 'device_type': 'ECU'},
                         {'id': 'hmi-b', 'name': 'HMI B', 'device_type': 'ECU'}],
        'Function': [],
        'Interface': [{'id': 'status-if', 'hardware_node_id': 'ecu'}],
        'Message': [{'id': 'status-msg', 'name': 'ECU Status', 'interface_id': 'status-if', 'dlc': 1, 'configuration': {'transport_unit': {'producer_ref': 'ecu'}}}],
        'Signal': [{'id': 'status-sig', 'name': 'ECUStatus', 'message_id': 'status-msg', 'start_bit': 0,
            'length_bits': status_length, 'data_type': 'unsigned', 'factor': 1, 'unit': 'code', 'min_value': 0, 'max_value': 15,
            'semantic': {'semantic_type': 'STATE', 'meaning': 'Betriebszustand'},
            'data': {'enum_values': {'OFF': 0, 'INIT': 1, 'READY': 2, 'ACTIVE': 3, 'DEGRADED': 4, 'ERROR': 5},
                     'default_value': 'OFF', 'invalid_value': 15, 'reserved_values': list(range(6, 15))},
            'configuration': {'generation_role': 'DEVICE_STATUS'}}],
    }
    changes = [
        {'object_type': 'Interface', 'local_ref': 'out-if', 'data': {'hardware_node_id': 'ecu'}},
        {'object_type': 'Message', 'local_ref': 'out-msg', 'data': {'id': '$out-msg', 'name': 'ECU Measurements', 'interface_id': '$out-if', 'dlc': 2,
            'configuration': {'transport_unit': {'producer_ref': 'ecu', 'consumer_refs': ['hmi-a', 'hmi-b']}}}},
        {'object_type': 'Signal', 'local_ref': 'rpm', 'data': {'id': '$rpm', 'name': 'RPM', 'message_id': '$out-msg', 'start_bit': 0, 'length_bits': 8}},
    ]
    route_a = {'source': 'ECU', 'target': 'HMI A', 'signals': ['RPM'], 'excluded_signals': ['ECUStatus']}
    route_b = {'source': 'ECU', 'target': 'HMI B', 'signals': ['RPM'] + (['ECUStatus'] if target_b_on else []),
               'excluded_signals': [] if target_b_on else ['ECUStatus']}
    prompt = '- Systemcluster-Graph: ' + json.dumps([{'hmi_routes': [route_a, route_b]}])
    return complete_new_actuator_messages, changes, existing, prompt


def test_hmi_partition_skips_only_exact_separate_typed_status_and_keeps_multi_target_meaning():
    complete, changes, existing, prompt = _hmi_status_partition_fixture(target_b_on=True)
    complete(changes, existing, prompt=prompt)
    assert not any(c['object_type'] == 'Signal' and c['data'].get('name') == 'ECUStatus'
                   and c['data'].get('message_id') == '$out-msg' for c in changes)
    # HMI A explicitly excludes the separately retained status; HMI B explicitly selects it.
    from backend.nis.engineering.communication.wizard_communication import hmi_message_choice_evidence
    graph = {kind: {str(row.get('id') or '$' + row.get('local_ref', '')): row for row in rows}
             for kind, rows in existing.items()}
    for change in changes:
        if change['object_type'] in graph:
            key = str(change.get('object_id') or '$' + change['local_ref'])
            graph[change['object_type']][key] = {**graph[change['object_type']].get(key, {}), **change['data']}
    evidence = hmi_message_choice_evidence(prompt, graph)
    assert evidence[('status-msg', 'hmi-a')]['enabled'] is False
    assert evidence[('status-msg', 'hmi-b')]['enabled'] is True


def test_hmi_status_exception_fails_closed_for_wrong_encoding_and_without_prompt():
    complete, changes, existing, prompt = _hmi_status_partition_fixture(status_length=3)
    complete(changes, existing, prompt=prompt)
    assert any(c['object_type'] == 'Signal' and c['data'].get('name') == 'ECUStatus'
               and c['data'].get('message_id') == '$out-msg' for c in changes)
    complete, changes, existing, _prompt = _hmi_status_partition_fixture()
    complete(changes, existing)
    assert any(c['object_type'] == 'Signal' and c['data'].get('name') == 'ECUStatus'
               and c['data'].get('message_id') == '$out-msg' for c in changes)


def test_actual_prompt_completion_then_strict_adapter_keeps_hmi_partition():
    import json
    from backend.nis.engineering.communication.device_communication import complete_new_actuator_messages
    from backend.nis.engineering.communication.wizard_communication import attach_new_message_contracts
    complete, changes, existing, prompt = _hmi_status_partition_fixture(target_b_on=True)
    complete(changes, existing, prompt=prompt)
    existing_rows = {kind: list(rows) for kind, rows in existing.items()}
    attach_new_message_contracts(prompt, changes, existing_rows)
    output = next(c['data'] for c in changes if c['object_type'] == 'Message' and c['local_ref'] == 'out-msg')
    assert output['configuration']['communication_contract']['producer_ref'] == 'ecu'
    assert not any(c['object_type'] == 'Signal' and c['data'].get('name') == 'ECUStatus'
                   and c['data'].get('message_id') == '$out-msg' for c in changes)
