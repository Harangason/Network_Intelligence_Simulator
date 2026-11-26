"""Exercise the real frontend specification adapter and backend HMI contract."""
import json
from pathlib import Path

from backend.nis.agent.tools.wizard_generation import extract_specification
from backend.nis.engineering.communication.wizard_communication import communication_plan
from backend.nis.engineering.communication.device_communication import actuator_command_template, complete_new_actuator_messages
from backend.nis.engineering.communication.wizard_communication import attach_new_message_contracts, contract_findings


def test_named_actuator_command_defaults_preserve_explicit_custom_encoding():
    default = actuator_command_template({'name': 'TelematikSchaltausgang', 'device_type': 'ActuatorController'})
    assert default['length_bits'] == 1
    assert default['data']['enum_values'] == {'CLOSE': 0, 'OPEN': 1}
    position = actuator_command_template({'name': 'TelematikStellglied', 'device_type': 'ActuatorController'})
    assert position['length_bits'] == 10 and position['factor'] == 0.1
    custom = {'source': 'wizard-generic-actuator-v1', 'length_bits': 8, 'data': {'enum_values': {'OPEN': 23}}}
    assert actuator_command_template({'name': 'TelematikSchaltausgang', 'device_type': 'ActuatorController',
                                     'identity': {'actuator_command_template': custom}})['data'] == custom['data']


def test_real_wizard_adapter_separates_disabled_hmi_outputs_before_contract_resolution():
    clusters = [{"network_id": "ethernet", "network_label": "Ethernet", "bus_name": "Anzeige",
                 "controllers": [{"ecu": name, "sensors": [], "actuators": []}
                                 for name in ("Konnektivitaet", "Infotainment", "Kombiinstrument")],
                 "hmi_routes": [
                     {"source": "Konnektivitaet", "target": "Infotainment",
                      "signals": ["BluetoothVerbindungen", "KonnektivitaetStatus", "WLANSignalstaerke"],
                      "excluded_signals": ["InternetDatenrate"]},
                     {"source": "Konnektivitaet", "target": "Kombiinstrument",
                      "signals": ["BluetoothVerbindungen", "KonnektivitaetStatus", "WLANSignalstaerke", "InternetDatenrate"],
                      "excluded_signals": []},
                 ]}]
    prompt = ('- Generierungsmodus: EXAMPLE_PROJECT\nIndustrie: Automotive\n'
              'Controller: Konnektivitaet\nController: Infotainment\nController: Kombiinstrument\n'
              '- Geräteanschlüsse: {"Konnektivitaet":"Ethernet","Infotainment":"Ethernet","Kombiinstrument":"Ethernet"}\n'
              '- Systemcluster-Graph: ' + json.dumps(clusters))
    spec = extract_specification(prompt)
    graph = {kind: {} for kind in ('HardwareNode', 'Function', 'Interface', 'Message', 'Signal')}
    for chain in spec['chains']:
        owner, interface, message = chain['hardware_name'], chain['interface_name'], chain['message_name']
        graph['HardwareNode'][owner] = {'name': owner, 'device_type': chain['device_type']}
        graph['Interface'][interface] = {'hardware_node_id': owner}
        graph['Message'][message] = {'name': message, 'interface_id': interface, 'dlc': chain['dlc'], 'configuration': {}}
        graph['Signal'][chain['signal_name']] = {'name': chain['signal_name'], 'message_id': message}
    before = json.dumps(graph, sort_keys=True)
    plan = communication_plan(prompt, graph)
    signals_by_message = {key: {signal['name'] for signal in graph['Signal'].values() if signal['message_id'] == key}
                          for key in graph['Message']}
    forwarded = {target: set().union(*(signals_by_message[key] for key, config in plan.items()
                                     if target in config['transport_unit']['consumer_refs']))
                 for target in ('Infotainment', 'Kombiinstrument')}
    assert 'InternetDatenrate' not in forwarded['Infotainment']
    assert 'InternetDatenrate' in forwarded['Kombiinstrument']
    assert {'BluetoothVerbindungen', 'KonnektivitaetStatus', 'WLANSignalstaerke'} <= forwarded['Infotainment']
    assert json.dumps(graph, sort_keys=True) == before




def test_original_small_cli_prompt_runs_status_partition_through_completion_and_strict_guard():
    prompt = (Path(__file__).parent / 'fixtures' / 'hmi_original_small_start_prompt.txt').read_text(encoding='utf-8')
    spec = extract_specification(prompt)
    motor = [chain for chain in spec['chains'] if chain['hardware_name'] == 'Motorsteuerung']
    assert len(motor) == 5
    role_names = {chain.get('configuration', {}).get('generation_role'): chain['signal_name'] for chain in motor}
    assert set(role_names) == {'STATUS', 'HEALTH', 'QUALITY', 'ALIVECOUNTER', 'MODE'}

    names = {chain['hardware_name'] for chain in spec['chains']} | {'Anzeige'}
    node_refs = {name: '$node-' + str(index) for index, name in enumerate(sorted(names))}
    changes = [{'object_type': 'HardwareNode', 'local_ref': ref[1:], 'data': {
        'name': name, 'device_type': 'ECU', 'device_class': 4 if name == 'Motorsteuerung' else 2}}
        for name, ref in node_refs.items()]
    interfaces = {}
    messages = {}
    for chain in motor:
        interface_key = (chain['hardware_name'], chain['interface_name'])
        interfaces.setdefault(interface_key, '$if-' + str(len(interfaces)))
        message_key = (interface_key, chain['message_name'])
        messages.setdefault(message_key, '$msg-' + str(len(messages)))
    changes.extend({'object_type': 'Interface', 'local_ref': ref[1:], 'data': {
        'name': key[1], 'hardware_node_id': node_refs[key[0]], 'interface_type': 'CAN_FD'}}
        for key, ref in interfaces.items())
    for (interface_key, message_name), ref in messages.items():
        changes.append({'object_type': 'Message', 'local_ref': ref[1:], 'data': {
            'name': message_name, 'interface_id': interfaces[interface_key], 'direction': 'tx',
            'dlc': next(chain['dlc'] for chain in motor if chain['message_name'] == message_name),
            'configuration': {'transport_unit': {'producer_ref': node_refs[interface_key[0]]}}}})
    for chain in motor:
        message_ref = messages[((chain['hardware_name'], chain['interface_name']), chain['message_name'])]
        changes.append({'object_type': 'Signal', 'local_ref': 'sig-' + str(len(changes)), 'data': {
            'name': chain['signal_name'], 'display_name': chain['signal_display_name'],
            'message_id': message_ref, 'start_bit': chain['start_bit'], 'length_bits': chain['length_bits'],
            'data_type': chain['data_type'], 'factor': chain['factor'], 'unit': chain['unit'],
            'min_value': chain['min_value'], 'max_value': chain['max_value'],
            'semantic': chain['semantic'], 'data': chain['data'], 'configuration': chain['configuration']}})

    empty = {kind: [] for kind in ('HardwareNode', 'Function', 'Interface', 'HardwareNetworkInterface', 'Message', 'Signal')}
    complete_new_actuator_messages(changes, empty, prompt=prompt)
    status_signals = [change for change in changes if change['object_type'] == 'Signal'
                      and change['data']['name'] == 'MotorsteuerungStatus']
    assert len(status_signals) == 1
    status_message_ref = status_signals[0]['data']['message_id']
    status_message = next(change['data'] for change in changes if change['object_type'] == 'Message'
                          and '$' + change['local_ref'] == status_message_ref)
    assert status_message['name'] == 'Motorsteuerung'
    attach_new_message_contracts(prompt, changes, empty)
    output = next(change['data'] for change in changes if change['object_type'] == 'Message'
                  and change['data']['name'] == 'Motorsteuerung Teil 2')
    assert status_message['configuration']['hmi_routing_selection'][0]['enabled'] is False
    assert output['configuration']['hmi_routing_selection'][0]['enabled'] is True
    on_signal_names = {change['data']['name'] for change in changes if change['object_type'] == 'Signal'
                       and change['data']['message_id'] == '$' + next(change['local_ref'] for change in changes
                           if change['object_type'] == 'Message' and change['data']['name'] == 'Motorsteuerung Teil 2')}
    assert {role_names[role] for role in ('HEALTH', 'QUALITY', 'ALIVECOUNTER', 'MODE')} <= on_signal_names
    graph = {kind: {} for kind in empty}
    for change in changes:
        if change['object_type'] in graph:
            graph[change['object_type']]['$' + change['local_ref']] = {**change['data'], 'id': '$' + change['local_ref']}
    assert contract_findings(graph) == []
