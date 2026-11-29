"""Minimum communication contracts shared by project review and agent validation."""
from backend.nis.domain.device_classification import DeviceClassificationRegistry

ECU_STATES = {'OFF': 0, 'INIT': 1, 'READY': 2, 'ACTIVE': 3, 'DEGRADED': 4, 'ERROR': 5}
EXECUTION_STATES = {'IDLE': 0, 'ACCEPTED': 1, 'EXECUTING': 2, 'COMPLETED': 3, 'FAILED': 4}

# Domain principles are shared; schema-only planning has no MCP tool dispatcher.
FUNCTIONAL_DEVICE_DESIGN_RULES = (
    ' Fachliche Gerätekette für jede Branche: Sensor-Messdaten -> zugeordnete Verarbeitung -> '
    'eigenes Verarbeitungsergebnis -> bestätigter Empfänger -> expliziter Aktorbefehl -> '
    'Ausführungsrückmeldung. Hardwareklasse, Bus, Gateway und Status ersetzen keine dieser '
    'Rollen. Bei Altmodellen fehlende Verträge als Reviewbedarf behandeln; weder Rohcodes noch '
    'Nutzlasten oder Empfänger still umschreiben. Alle deklarierten Sensoreingänge müssen '
    'Messdaten liefern, nicht nur Status oder Aktorrückmeldung. Kamera-Bilddaten und '
    'verarbeitete Objektdaten sind getrennte Ausgänge; ein skalarer Abstand beweist keine '
    'Objekterkennung. Fehlende Messgröße, Besitz, Stellbefehl, Algorithmus, '
    'Nutzdatencodierung, Empfänger und Zeit-/Koordinatenbezug gezielt klären. Keine '
    'Modellarbeit außerhalb NIS delegieren. Vorschläge technisch validieren, regulär zur '
    'menschlichen Freigabe vorlegen und erst danach übernehmen. Routing, physische Wege, '
    'Capacity und Preflight erneut prüfen; Simulation nur auf aktuellem freigegebenem Snapshot '
    'starten. Ein Entwurf beweist weder echte Erkennung noch reale Aktorwirkung oder '
    'Funktionsfristen.'
)

FUNCTIONAL_DEVICE_REASONING_RULES = (
    FUNCTIONAL_DEVICE_DESIGN_RULES
    + ' '
    + (
        'Bei Sensoren, Aktoren, Kamera-/Radarverarbeitung oder fehlenden Objektdaten zuerst '
        'validate_device_communication mit include_legacy=true auf dem aktuellen Projekt aufrufen. '
    )
    + (
        'Für fehlende Rollen canonical IDs mit search_model/inspect_object auflösen und Änderungen '
        'mit den vorhandenen create_objects_via_proposal/update_object_via_proposal-Funktionen '
        'vorschlagen. '
    )
)


def _functional_value(signal):
    return (signal.get('configuration') or {}).get('generation_role') not in {
        'STATUS', 'HEALTH', 'MODE', 'QUALITY', 'ALIVECOUNTER', 'DEVICE_STATUS', 'EXECUTION_FEEDBACK', 'FEEDBACK'
    } and (signal.get('semantic') or {}).get('meaning') not in {'Betriebszustand', 'Diagnosezustand'}


def complete_new_controller_status(changes, *, status_technology=None, status_cycle_ms=None):
    """Give newly proposed controllers the same status contract as the wizard.

    Used by the function and camera generators. Existing hardware and its
    reviewed communications remain outside this completion step.
    """
    created = [c for c in changes if c.get('action', 'CREATE') == 'CREATE']
    for node in [c for c in created if c['object_type'] == 'HardwareNode']:
        data = node['data']
        profile = DeviceClassificationRegistry().resolve_profile(
            name=data['name'], device_type=data['device_type'], device_class=data.get('device_class'))
        if not profile.requires_status_model:
            continue
        node_ref = '$' + node['local_ref']
        function = next((c for c in created if c['object_type'] == 'Function'
                         and c['data'].get('hardware_node_id') == node_ref), None)
        if function is None:
            continue  # The ordinary validator reports the missing function.
        function_ref = '$' + function['local_ref']
        logical = next((c for c in created if c['object_type'] == 'Interface'
                        and c['data'].get('function_id') == function_ref), None)
        base = node['local_ref'] + '-status'
        if logical is None:
            if not status_technology:
                raise ValueError('Statusanschluss für ' + data['name'] + ' ist nicht festgelegt.')
            logical = {'object_type': 'Interface', 'local_ref': base + '-logical', 'data': {
                'name': data['name'] + ' Status', 'function_id': function_ref, 'interface_type': status_technology}}
            changes.append(logical)
        if status_cycle_ms is None or not 0 < float(status_cycle_ms) <= 3600000:
            raise ValueError('Statuszyklus für ' + data['name'] + ' ist nicht festgelegt oder ungültig.')
        technology = logical['data']['interface_type']
        physical = next((c for c in created if c['object_type'] == 'HardwareNetworkInterface'
                         and c['data'].get('hardware_node_id') == node_ref
                         and c['data'].get('technology') == technology), None)
        if physical is None:
            physical = {'object_type': 'HardwareNetworkInterface', 'local_ref': base + '-port', 'data': {
                'name': data['name'] + ' Status', 'hardware_node_id': node_ref,
                'technology': technology, 'channel_index': 1}}
            changes.append(physical)
        changes.append({'object_type': 'Message', 'local_ref': base + '-message', 'data': {
            'name': data['name'] + ' Status', 'interface_id': '$' + logical['local_ref'],
            'hardware_interface_id': '$' + physical['local_ref'], 'direction': 'tx', 'cycle_ms': status_cycle_ms, 'dlc': 1,
            'configuration': {'generation_role': 'DEVICE_STATUS', 'requires_hardware_adaptation': True,
                              'transport_unit': {'producer_ref': node_ref}}}})
    complete_new_actuator_messages(changes, {kind: [] for kind in
        ('HardwareNode', 'Function', 'Interface', 'HardwareNetworkInterface', 'Message', 'Signal')})


def actuator_command_template(node):
    """Explicit generic simulator roles only; never guess arbitrary device commands."""
    explicit = (node.get('identity') or {}).get('actuator_command_template')
    if (node.get('device_type') == 'ActuatorController' and isinstance(explicit, dict)
            and explicit.get('source') in {'wizard-generic-actuator-v1', 'wizard-safety-actuator-v1'}):
        return {key: value for key, value in explicit.items() if key in
                ('length_bits', 'data_type', 'unit', 'factor', 'min_value', 'max_value', 'semantic', 'data')}
    name = str(node.get('name') or '')
    if name.endswith(('Schaltausgang', 'SchaltausgangActuator')):
        return {'length_bits': 1, 'data_type': 'unsigned', 'unit': 'code', 'factor': 1,
                'min_value': 0, 'max_value': 1, 'semantic': {'semantic_type': 'BOOLEAN', 'meaning': 'Angeforderter Schaltzustand'},
                'data': {'enum_values': {'CLOSE': 0, 'OPEN': 1}, 'default_value': 'CLOSE'}}
    if name.endswith(('Stellglied', 'StellgliedActuator')):
        return {'length_bits': 10, 'data_type': 'unsigned', 'unit': '%', 'factor': 0.1,
                'min_value': 0, 'max_value': 100, 'semantic': {'semantic_type': 'NUMERIC', 'meaning': 'Angeforderte relative Stellposition'},
                'data': {'minimum': 0, 'maximum': 100, 'resolution': 0.1}}
    return None


def _canonical_status_payload(signal, producer_id):
    config = signal.get('configuration') or {}
    semantic = signal.get('semantic') or {}
    data = signal.get('data') or {}
    enums = data.get('enum_values') or {}
    invalid_plural = _status_code_set(data, 'invalid_values', 'invalid_value')
    reserved_plural = _status_code_set(data, 'reserved_values', 'reserved_value')
    if ('invalid_values' in data and 'invalid_value' in data
            and _status_code_set(data, 'invalid_values', 'invalid_value') != _status_code_set({'invalid_value': data['invalid_value']}, 'invalid_values', 'invalid_value')):
        return False
    if ('reserved_values' in data and 'reserved_value' in data
            and _status_code_set(data, 'reserved_values', 'reserved_value') != _status_code_set({'reserved_value': data['reserved_value']}, 'reserved_values', 'reserved_value')):
        return False
    return (config.get('generation_role') in {'STATUS', 'DEVICE_STATUS'}
        and semantic.get('semantic_type') == 'STATE'
        and signal.get('length_bits') == 4 and signal.get('data_type') == 'unsigned'
        and signal.get('factor') == 1 and signal.get('unit') == 'code'
        and signal.get('min_value') == 0 and signal.get('max_value') == 15
        and enums == ECU_STATES and data.get('default_value') == 'OFF'
        and invalid_plural == {15}
        and reserved_plural == set(range(6, 15))
        and signal.get('start_bit') == 0
        and bool(producer_id))


def _status_code_set(data, plural, singular):
    values = data.get(plural, data.get(singular, []))
    if values is None:
        return set()
    if not isinstance(values, (list, tuple, set)):
        values = [values]
    return set(values)


def _confirmed_hmi_status_partition(candidate, message_ref, transport, owner, graph, evidence):
    """Require exact selected-payload/OFF-status proof for this producer and target."""
    producer = str(transport.get('producer_ref') or '')
    selected_targets = [item for (mid, _), item in evidence.items()
        if mid == message_ref and item['producer_id'] == producer and item['selected_signal_ids'] and not item.get('ambiguous')]
    if not selected_targets:
        return False
    name = str(candidate['name']).casefold()
    status_by_message = {}
    for sid, signal in graph.get('Signal', {}).items():
        if str(signal.get('name', '')).casefold() != name:
            continue
        mid = str(signal.get('message_id') or '')
        message = graph.get('Message', {}).get(mid)
        if not message:
            continue
        interface = graph.get('Interface', {}).get(str(message.get('interface_id')), {})
        function = graph.get('Function', {}).get(str(interface.get('function_id')), {})
        signal_producer = str(interface.get('hardware_node_id') or function.get('hardware_node_id') or '')
        if signal_producer != producer or not _canonical_status_payload(signal, producer):
            continue
        status_by_message.setdefault(mid, set()).add(str(sid))
    for current_proof in selected_targets:
        target = current_proof['target_id']
        # Only an explicit OFF selection for this exact target can suppress this target's companion.
        if name not in current_proof['deselected_aliases']:
            continue
        separate = []
        for (mid, proof_target), proof in evidence.items():
            if proof_target != target or proof['producer_id'] != producer or mid == message_ref or proof.get('ambiguous'):
                continue
            exact = status_by_message.get(mid, set()) & proof['deselected_signal_ids']
            if exact:
                separate.extend((mid, sid) for sid in exact)
        if len(set(separate)) == 1:
            return True
    return False

def complete_new_actuator_messages(changes, existing, command_definitions=None, *, prompt=None):
    """Complete new generic simulation templates; existing definitions are immutable here."""
    graph = {kind: {str(row['id']): row for row in rows} for kind, rows in existing.items()}
    for change in changes:
        if change.get('action', 'CREATE') == 'CREATE' and change['object_type'] in graph:
            key = '$' + change['local_ref']
            graph[change['object_type']][key] = {**change['data'], 'id': key}
    from backend.nis.engineering.communication.wizard_communication import hmi_message_choice_evidence
    hmi_evidence = hmi_message_choice_evidence(prompt, graph) if prompt else {}
    for change in list(changes):
        if change['object_type'] != 'Message' or change.get('action', 'CREATE') != 'CREATE':
            continue
        message = change['data']
        ref = '$' + change['local_ref']
        transport = (message.get('configuration') or {}).get('transport_unit') or {}
        command = (transport.get('provenance') or {}).get('generator') == 'wizard-local-actuator-command'
        owner = graph['HardwareNode'].get(str(transport.get('producer_ref')), {})
        current = [s for s in graph['Signal'].values() if str(s.get('message_id')) == ref]
        offset = max((int(s.get('start_bit') or 0) + int(s.get('length_bits') or 0) for s in current), default=0)
        candidates = []
        if command and not current:
            for target in transport.get('consumer_refs') or []:
                actuator = graph['HardwareNode'].get(str(target), {})
                template = (command_definitions or {}).get(actuator.get('name')) or actuator_command_template(actuator)
                if template:
                    candidates.append({'name': actuator['name'] + 'Sollwert', **template})
        elif owner.get('device_type') == 'ActuatorController' and actuator_command_template(owner):
            candidates.append({'name': owner['name'] + 'Ausfuehrung', 'length_bits': 3, 'data_type': 'unsigned',
                'factor': 1, 'unit': 'code', 'min_value': 0, 'max_value': 4,
                'semantic': {'semantic_type': 'STATE', 'meaning': 'Ausführung des angeforderten Befehls'},
                'data': {'enum_values': EXECUTION_STATES, 'default_value': 'IDLE', 'invalid_values': [7], 'reserved_values': [5, 6]}})
        # A function output is independently selectable by its consumers.
        # Packing device status into that frame would silently couple two
        # different meanings and make a partial TX/RX choice impossible.
        function_output = ((message.get('configuration') or {}).get('communication_contract') or {}).get('scope') == 'FUNCTION_OUTPUT'
        if not command and not function_output and int(owner.get('device_class') or 0) >= 2 and not any(str(s.get('name', '')).endswith(('Status', 'State')) for s in current):
            status_candidate = {'name': owner['name'] + 'Status', 'length_bits': 4, 'data_type': 'unsigned',
                'factor': 1, 'unit': 'code', 'min_value': 0, 'max_value': 15,
                'semantic': {'semantic_type': 'STATE', 'meaning': 'Betriebszustand'},
                'data': {'enum_values': ECU_STATES, 'default_value': 'OFF', 'invalid_values': [15], 'reserved_values': list(range(6, 15))}}
            if not _confirmed_hmi_status_partition(status_candidate, ref, transport, owner, graph, hmi_evidence):
                candidates.append(status_candidate)
        for candidate in candidates:
            if any(s.get('name') == candidate['name'] for s in current):
                continue
            changes.append({'object_type': 'Signal', 'local_ref': f'communication-{len(changes)}', 'data': {
                **candidate, 'message_id': ref, 'start_bit': offset, 'byte_order': 'little_endian', 'offset_value': 0,
                'configuration': {'generation_role': 'DEVICE_STATUS' if candidate['name'].endswith('Status') else 'COMMAND' if command else 'EXECUTION_FEEDBACK',
                    'template': 'canonical-device-status-v1' if candidate['name'].endswith('Status') else 'generic-simulation-actuator-v1', 'requires_hardware_adaptation': True}}})
            offset += candidate['length_bits']
        if candidates:
            from backend.nis.engineering.signals.message_packing import valid_payload_bytes
            required = max(int(message.get('dlc') or 0), (offset + 7) // 8)
            message['dlc'] = valid_payload_bytes(str((message.get('configuration') or {}).get('technology_binding', {}).get('technology_id') or 'CAN_FD'), required)
            if message['dlc'] is None:
                raise ValueError(f"{message['name']}: Befehl und Rückmeldung müssen in passende Nachrichten aufgeteilt werden.")
            transport['payload_size'] = message['dlc']


def attach_functional_device_contracts(changes, chains, hardware_refs, *, enabled=True):
    """Persist draft functional requirements on new canonical nodes only.

    Resolve producer/input identities after all devices exist. Imported or
    previously reviewed model objects are never silently rewritten here.
    """
    if not enabled:
        return
    functional_producers = {}
    signals_by_message = {}
    for change in changes:
        if change.get('action', 'CREATE') == 'CREATE' and change['object_type'] == 'Signal' and _functional_value(change['data']):
            signals_by_message.setdefault(change['data'].get('message_id'), []).append(change['data'])
    for change in changes:
        if change.get('action', 'CREATE') != 'CREATE' or change['object_type'] != 'Message':
            continue
        message = change['data']
        config = message.get('configuration') or {}
        transport = config.get('transport_unit') or {}
        if (config.get('communication_contract') or {}).get('scope') != 'FUNCTION_OUTPUT' or message.get('direction') == 'rx':
            continue
        if not signals_by_message.get('$' + change['local_ref']):
            continue
        for receiver in transport.get('consumer_refs') or []:
            if transport.get('producer_ref') and str(receiver) != str(transport['producer_ref']):
                functional_producers.setdefault(str(receiver), set()).add(str(transport['producer_ref']))
    for change in changes:
        if change.get('action', 'CREATE') != 'CREATE' or change['object_type'] != 'HardwareNode':
            continue
        node = change['data']
        candidates = [c for c in chains if c['hardware_name'] == node['name']]
        contracts = [(c.get('configuration') or {}).get('functional_device_contract') for c in candidates]
        contract = next((c for c in contracts if isinstance(c, dict) and c.get('role') == 'PERCEPTION'), None)
        contract = contract or next((c for c in contracts if isinstance(c, dict)), None)
        incoming_outputs = functional_producers.get('$' + change['local_ref'], set())
        if incoming_outputs and node['device_type'] not in {'SensorController', 'ActuatorController', 'Gateway'}:
            contract = contract or {'version': 1, 'role': 'PROCESSOR', 'evidence': 'confirmed_function_output_reception_processing_logic_requires_review'}
        if node['device_type'] == 'ActuatorController':
            contract = {'version': 1, 'role': 'ACTUATOR', 'evidence': 'wizard_draft_requires_review'}
        if not contract:
            continue
        contract = dict(contract)
        contract['input_refs'] = list(dict.fromkeys([*contract.get('input_refs', []),
            *(hardware_refs[name.casefold()] for name in contract.pop('input_names', []) if name.casefold() in hardware_refs),
            *(sorted(incoming_outputs) if contract.get('role') == 'PROCESSOR' else [])]))
        contract['actuator_refs'] = [hardware_refs[name.casefold()] for name in contract.pop('actuator_names', [])
                                    if name.casefold() in hardware_refs]
        owner_name = contract.pop('owner_name', None)
        owner_ref = hardware_refs.get(str(owner_name or '').casefold()) or (node.get('identity') or {}).get('system_owner_id')
        if owner_ref:
            contract['owner_ref'] = owner_ref
        if contract.get('role') in {'PERCEPTION', 'PROCESSOR'}:
            # Function rows follow all hardware rows on apply. Keeping input
            # references there avoids a cyclic controller/sensor CREATE order.
            node.setdefault('identity', {})['functional_device_contract'] = {
                key: value for key, value in contract.items() if key not in {'input_refs', 'actuator_refs'}}
            node_ref = '$' + change['local_ref']
            for function in changes:
                if (function['object_type'] == 'Function' and function.get('action', 'CREATE') == 'CREATE'
                        and function['data'].get('hardware_node_id') == node_ref):
                    configuration = function['data'].setdefault('configuration', {})
                    # A literal responsibility is a separate function awaiting
                    # dependency review, not another implementation of every
                    # processing role hosted on the same hardware.
                    if configuration.get('source_scoped_function') and configuration.get('dependency_review') == 'REQUIRED':
                        continue
                    configuration['functional_device_contract'] = contract
        else:
            node.setdefault('identity', {})['functional_device_contract'] = contract


def communication_findings(graph, *, include_legacy=False):
    findings = []
    nodes = graph.get('HardwareNode', {})
    functions = graph.get('Function', {})
    interfaces = graph.get('Interface', {})
    messages = graph.get('Message', {})
    signals = graph.get('Signal', {})
    values_by_message = {}
    for signal in signals.values():
        if _functional_value(signal):
            values_by_message.setdefault(str(signal.get('message_id')), []).append(signal)
    def owner(message):
        interface = interfaces.get(str(message.get('interface_id')), {})
        return str(interface.get('hardware_node_id') or functions.get(str(interface.get('function_id')), {}).get('hardware_node_id') or '')
    def add(code, kind, item, message):
        findings.append({'code': code, 'object_type': kind, 'object_id': str(item['id']), 'severity': 'ERROR', 'message': message})
    for node_id, node in nodes.items():
        if node.get('lifecycle_state') in ('deprecated', 'superseded'):
            continue
        profile = DeviceClassificationRegistry().resolve_profile(name=node.get('name', ''), device_type=node.get('device_type', 'ECU'), device_class=node.get('device_class'))
        outgoing = [m for m in messages.values() if owner(m) == node_id and m.get('direction') != 'rx']
        output = [s for s in signals.values() if any(str(s.get('message_id')) == str(m['id']) for m in outgoing)]
        output.extend(s for s in signals.values()
                      if str(((s.get('configuration') or {}).get('direct_signal_binding') or {}).get('source_hardware_node_ref')) == node_id)
        if profile.requires_function_model and not any(str(f.get('hardware_node_id')) == node_id for f in functions.values()):
            add('FUNCTION_MISSING', 'HardwareNode', node, f"{node['name']}: Klasse {profile.device_class} benötigt eine Funktion.")
        if profile.requires_status_model and not any((s.get('semantic') or {}).get('meaning') == 'Betriebszustand' or str(s.get('name', '')).lower().endswith(('status', 'state')) for s in output):
            add('DEVICE_STATUS_MISSING', 'HardwareNode', node, f"{node['name']}: Betriebsstatus fehlt.")
        if node.get('device_type') == 'SensorController' and not output:
            add('SENSOR_VALUE_MISSING', 'HardwareNode', node, f"{node['name']}: Messwert oder funktionsbezogenes Signal fehlt.")
        if node.get('device_type') == 'ActuatorController' and profile.device_class >= 2 and not output:
            add('ACTUATOR_FEEDBACK_MISSING', 'HardwareNode', node, f"{node['name']}: Istwert bzw. Ausführungsrückmeldung fehlt.")
        contract = (node.get('identity') or {}).get('functional_device_contract') or {}
        if contract.get('role') in {'PERCEPTION', 'PROCESSOR'}:
            contract = next(((f.get('configuration') or {}).get('functional_device_contract')
                             for f in functions.values() if str(f.get('hardware_node_id')) == node_id
                             and ((f.get('configuration') or {}).get('functional_device_contract') or {}).get('role') == contract.get('role')), contract)
        if contract.get('version') != 1:
            if include_legacy and (node.get('device_type') in {'SensorController', 'ActuatorController'}
                                   or profile.requires_function_model):
                findings.append({'code': 'FUNCTIONAL_CONTRACT_REVIEW_REQUIRED', 'object_type': 'HardwareNode',
                    'object_id': str(node['id']), 'severity': 'REVIEW',
                    'message': f"{node['name']}: Fachliche Mess-/Verarbeitungs-/Befehlsrolle, Besitz, Ein-/Ausgänge und Empfänger anhand des bestehenden Modells prüfen und als versionierten Änderungsvorschlag bestätigen; vorhandene Codierungen erhalten."})
            continue  # Historical definitions keep their explicit encoding.
        owner_ref = contract.get('owner_ref') or (node.get('identity') or {}).get('system_owner_id')
        incoming = [m for m in messages.values() if node_id in
                    [str(ref) for ref in ((m.get('configuration') or {}).get('transport_unit') or {}).get('consumer_refs', [])]]
        meaningful = [s for s in output if _functional_value(s)]
        received_measurements = {owner(m) for m in incoming if values_by_message.get(str(m['id']))
                                 and m.get('direction') != 'rx'}
        received_measurements.update(str(((s.get('configuration') or {}).get('direct_signal_binding') or {}).get('source_hardware_node_ref'))
                                    for s in signals.values() if _functional_value(s)
                                    and str(((s.get('configuration') or {}).get('direct_signal_binding') or {}).get('destination_hardware_node_ref')) == node_id)
        if contract.get('role') == 'SENSOR':
            if not contract.get('measurement') or not meaningful:
                add('SENSOR_SEMANTICS_MISSING', 'HardwareNode', node, f"{node['name']}: Fachliche Messgröße und codierter Messdatenausgang fehlen; Status allein genügt nicht.")
            if not owner_ref and not any(((m.get('configuration') or {}).get('transport_unit') or {}).get('consumer_refs') for m in outgoing):
                add('SENSOR_CONSUMER_MISSING', 'HardwareNode', node, f"{node['name']}: Verantwortlichen Verarbeiter oder expliziten Messdatenempfänger festlegen.")
            if owner_ref and not any(values_by_message.get(str(m['id'])) and str(owner_ref) in [str(ref) for ref in
                    ((m.get('configuration') or {}).get('transport_unit') or {}).get('consumer_refs', [])] for m in outgoing) and not any(
                    _functional_value(s) and str(((s.get('configuration') or {}).get('direct_signal_binding') or {}).get('destination_hardware_node_ref')) == str(owner_ref) for s in output):
                add('SENSOR_CONSUMER_MISSING', 'HardwareNode', node, f"{node['name']}: Messdateneingang am zugeordneten Verarbeiter fehlt.")
        elif contract.get('role') == 'PROCESSOR':
            inputs = {str(ref) for ref in contract.get('input_refs') or []}
            invalid_inputs = {ref for ref in inputs if ref not in nodes or nodes[ref].get('device_type') == 'ActuatorController'}
            if invalid_inputs:
                add('FUNCTION_INPUT_MISSING', 'HardwareNode', node, f"{node['name']}: Deklarierte Mess-/Verarbeitungseingänge fehlen oder verweisen auf Aktoren statt Datenproduzenten: {', '.join(sorted(invalid_inputs))}.")
            missing_inputs = inputs - invalid_inputs - received_measurements
            if missing_inputs:
                add('FUNCTION_INPUT_ROUTE_MISSING', 'HardwareNode', node, f"{node['name']}: Nicht alle deklarierten Sensoreingänge liefern Messdaten: {', '.join(sorted(missing_inputs))}. Status oder Rückmeldung genügt nicht.")
        elif contract.get('role') == 'PERCEPTION':
            inputs = contract.get('input_refs') or []
            accepted_measurements = contract.get('accepted_measurements') or [contract.get('required_measurement')]
            # A scalar range cannot establish object classification or full kinematics,
            # even if a historic draft called distance an accepted input.
            if contract.get('required_measurement') == 'object_list':
                accepted_measurements = [item for item in accepted_measurements if item != 'distance']
            compatible = [ref for ref in inputs if set(((nodes.get(str(ref), {}).get('identity') or {}).get('functional_device_contract') or {}).get('measurements') or
                [((nodes.get(str(ref), {}).get('identity') or {}).get('functional_device_contract') or {}).get('measurement')]) & set(accepted_measurements)]
            if not compatible:
                add('FUNCTION_INPUT_MISSING', 'HardwareNode', node, f"{node['name']}: Eingang für {contract.get('required_measurement')} fehlt; Aktorrückmeldung ersetzt keine Sensordaten.")
            if compatible and any(str(ref) not in received_measurements for ref in compatible):
                add('FUNCTION_INPUT_ROUTE_MISSING', 'HardwareNode', node, f"{node['name']}: Messdaten sind fachlich zugeordnet, aber ihr Empfang ist nicht vorgesehen.")
            processed = [s for s in meaningful if s.get('name') == contract.get('output_signal')
                         and (s.get('configuration') or {}).get('structured_payload')]
            if not processed:
                add('FUNCTION_OUTPUT_MISSING', 'HardwareNode', node, f"{node['name']}: Strukturierte Objektdaten fehlen; Betriebsstatus ersetzt kein Verarbeitungsergebnis.")
            if processed and not any(((m.get('configuration') or {}).get('transport_unit') or {}).get('consumer_refs') for m in outgoing
                                    if any(str(s.get('message_id')) == str(m['id']) for s in processed)):
                add('FUNCTION_CONSUMER_MISSING', 'HardwareNode', node, f"{node['name']}: Empfänger der Objektdaten bestätigen oder den Funktionsbedarf explizit überarbeiten.")
        elif contract.get('role') == 'ACTUATOR':
            direct_commands = [s for s in signals.values() if _functional_value(s)
                               and (s.get('configuration') or {}).get('generation_role') in {None, 'COMMAND'}
                               and str(((s.get('configuration') or {}).get('direct_signal_binding') or {}).get('destination_hardware_node_ref')) == node_id
                               and str(((s.get('configuration') or {}).get('direct_signal_binding') or {}).get('source_hardware_node_ref')) == str(owner_ref)]
            command_signals = [s for s in signals.values() if _functional_value(s)
                               and (s.get('configuration') or {}).get('generation_role') in {None, 'COMMAND'}
                               and any(str(s.get('message_id')) == str(m['id']) and owner(m) == str(owner_ref)
                                       and m.get('direction') != 'rx' and (
                                           (s.get('configuration') or {}).get('generation_role') == 'COMMAND'
                                           or (((m.get('configuration') or {}).get('transport_unit') or {}).get('provenance') or {}).get('generator') == 'wizard-local-actuator-command')
                                       for m in incoming)]
            if not command_signals and not direct_commands:
                add('ACTUATOR_COMMAND_MISSING', 'HardwareNode', node, f"{node['name']}: Codierter Sollwert/Befehl vom zugeordneten Controller fehlt.")
            if not owner_ref:
                add('ACTUATOR_OWNER_MISSING', 'HardwareNode', node, f"{node['name']}: Verantwortlichen Controller fachlich zuordnen.")
    for message_id, message in messages.items():
        provenance = (((message.get('configuration') or {}).get('transport_unit') or {}).get('provenance') or {})
        if provenance.get('generator') != 'wizard-local-actuator-command':
            continue
        command_signals = [s for s in signals.values() if str(s.get('message_id')) == message_id]
        if not command_signals:
            add('COMMAND_SIGNALS_MISSING', 'Message', message, f"{message['name']}: Befehlssignal, Codierung und Wertebereich festlegen; passende Istwert-/Ausführungsrückmeldung am Aktor prüfen.")
    return findings
