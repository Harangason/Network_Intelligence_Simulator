"""One explicit communication plan for model review and route generation.

Device ownership defines measurements, commands and feedback. Controller status
without a confirmed external destination stays internal to its producer.
All defaults remain part of the model proposal and require its review.
"""
from copy import deepcopy
import json
import re

VERSION = 2
KINDS = ('HardwareNode', 'Function', 'Interface', 'HardwareNetworkInterface', 'Message', 'Signal')


def _hmi_message_choice_evidence(clusters, graph, route_field="hmi_routes", *, validate_enabled=True):
    """Resolve the existing reviewed route syntax to canonical message/signal identities."""
    names = {str(node['name']).casefold(): str(key) for key, node in graph['HardwareNode'].items()}
    name_counts = {}
    for node in graph['HardwareNode'].values():
        folded = str(node['name']).casefold()
        name_counts[folded] = name_counts.get(folded, 0) + 1
    aliases_by_message = {}
    for identifier, signal in graph.get('Signal', {}).items():
        aliases_by_message.setdefault(str(signal.get('message_id')), {})[str(identifier)] = {
            str(signal[field]).casefold() for field in ('name', 'display_name', 'signal_name') if signal.get(field)}
    evidence = {}
    for cluster in clusters:
        for route in cluster.get(route_field) or []:
            if 'excluded_signals' not in route:
                continue
            enabled = {str(name).casefold() for name in route.get('signals') or []}
            disabled = {str(name).casefold() for name in route.get('excluded_signals') or []}
            if enabled & disabled:
                raise ValueError('HMI-Auswahl enthält widersprüchliche Ein/Aus-Werte.')
            source = names.get(str(route.get('source', '')).casefold())
            target = names.get(str(route.get('target', '')).casefold())
            if not source or not target:
                if enabled:
                    raise ValueError(f'HMI-Auswahl: {route.get("source")} → {route.get("target")} fehlt im Modell.')
                continue
            found = set()
            for key, message in graph['Message'].items():
                interface = graph['Interface'].get(str(message.get('interface_id')), {})
                function = graph.get('Function', {}).get(str(interface.get('function_id')), {})
                producer = str(interface.get('hardware_node_id') or function.get('hardware_node_id') or '')
                if producer != source:
                    continue
                contract = (message.get('configuration') or {}).get('communication_contract') or {}
                if route_field == 'functional_routes' and contract.get('scope') != 'FUNCTION_OUTPUT':
                    continue
                payload = aliases_by_message.get(str(key), {})
                selected = {sid for sid, aliases in payload.items() if enabled & aliases}
                deselected = {sid for sid, aliases in payload.items() if disabled & aliases}
                if selected & deselected:
                    raise ValueError('HMI-Auswahl enthält widersprüchliche Ein/Aus-Werte für dieselbe Signalidentität.')
                found.update(alias for sid in selected for alias in payload[sid] if alias in enabled)
                if route_field == 'functional_routes' and not selected and not deselected:
                    continue
                if ((selected and (deselected or (route_field == 'functional_routes' and set(payload) - selected)))
                        or (route_field == 'functional_routes' and deselected and set(payload) - deselected)):
                    raise ValueError(f'{message["name"]}: Ein- und ausgeschaltete HMI-Werte teilen eine Nachricht. Für die Auswahl ist eine eigene Nachricht mit expliziter Kodierung erforderlich.')
                pair = (str(key), target)
                choice = bool(selected)
                if pair in evidence and evidence[pair]['enabled'] != choice:
                    raise ValueError(f'{message["name"]}: widersprüchliche HMI-Auswahl für {route.get("target")}.' )
                prior = evidence.get(pair)
                ambiguous = bool(prior and (prior['selected_signal_ids'] != selected or prior['deselected_signal_ids'] != deselected))
                name_ambiguous = (name_counts.get(str(route.get('source', '')).casefold(), 0) != 1
                    or name_counts.get(str(route.get('target', '')).casefold(), 0) != 1)
                evidence[pair] = {'enabled': choice, 'producer_id': producer, 'message_id': str(key),
                    'target_id': target, 'selected_signal_ids': set(selected),
                    'deselected_signal_ids': set(deselected), 'selected_aliases': set(enabled),
                    'deselected_aliases': set(disabled),
                    'ambiguous': name_ambiguous or ambiguous or bool(prior and prior.get('ambiguous'))}
            if validate_enabled and enabled - found:
                raise ValueError('HMI-Auswahl: eingeschaltete Signale fehlen am Quell-Controller: ' + ', '.join(sorted(enabled - found)))
    return evidence


def hmi_message_choice_evidence(prompt, graph):
    """Return canonical evidence from the same reviewed graph embedded in the effective prompt."""
    match = re.search(r'^- Systemcluster-Graph:\s*(\[[^\r\n]*\])', prompt or '', re.M)
    if not match:
        return {}
    return _hmi_message_choice_evidence(json.loads(match.group(1)), graph, validate_enabled=False)


def hmi_message_choices(clusters, graph, route_field="hmi_routes"):
    """Resolve explicit display switches to whole canonical messages, never guessed payloads."""
    return {pair: item['enabled'] for pair, item in _hmi_message_choice_evidence(clusters, graph, route_field).items()}


def communication_plan(prompt, graph):
    match = re.search(r'^- Systemcluster-Graph:\s*(\[[^\r\n]*\])', prompt, re.M)
    if not match:
        return {}
    clusters = json.loads(match.group(1))
    nodes = graph['HardwareNode']
    hmi_choices = hmi_message_choices(clusters, graph)
    functional_choices = hmi_message_choices(clusters, graph, "functional_routes")
    names = {str(n['name']).casefold(): key for key, n in nodes.items()}
    controller_types = {'ECU', 'Gateway', 'PLC', 'IndustrialPC', 'DomainController',
                        'EmbeddedController', 'RobotController', 'FlightComputer',
                        'BatteryManagementSystem', 'EnergyController', 'BuildingController'}
    legacy_monitors = sorted(nodes, key=lambda key: (
        0 if str(nodes[key]['name']).casefold() in {'diagnose', 'diagnostics'} else
        1 if nodes[key].get('device_type') == 'Gateway' else 2,
        str(nodes[key]['name']).casefold(),
    ))
    legacy_default_monitor = next((key for key in legacy_monitors
                                   if nodes[key].get('device_type') in controller_types), None)
    owners, displays = {}, {}
    for cluster in clusters:
        controllers = cluster.get('controllers') or []
        for controller in controllers:
            owner = names.get(str(controller.get('ecu', '')).casefold())
            endpoints = [*(controller.get('sensors') or []), *(controller.get('actuators') or [])]
            for endpoint in endpoints:
                identifier = names.get(str(endpoint).casefold())
                if not identifier or not owner:
                    raise ValueError(f'Kommunikationsplanung: Zuordnung {endpoint} → {controller.get("ecu")} fehlt.')
                if identifier in owners and owners[identifier] != owner:
                    raise ValueError(f'Kommunikationsplanung: {endpoint} besitzt mehrere Controller.')
                owners[identifier] = owner
        for route in [*(route for route in cluster.get('hmi_routes') or [] if 'excluded_signals' not in route), *(route for route in cluster.get('functional_routes') or [] if 'excluded_signals' not in route)]:
            source, target = names.get(str(route.get('source', '')).casefold()), names.get(str(route.get('target', '')).casefold())
            if source and target and source != target:
                displays.setdefault(source, set()).add(target)
    result = {}
    for identifier, message in graph['Message'].items():
        interface = graph['Interface'].get(str(message.get('interface_id')), {})
        function = graph['Function'].get(str(interface.get('function_id')), {})
        producer = str(interface.get('hardware_node_id') or function.get('hardware_node_id') or '')
        if producer not in nodes:
            raise ValueError(f'Kommunikationsplanung: Producer für {message["name"]} fehlt.')
        config = deepcopy(message.get('configuration') or {})
        transport = config.setdefault('transport_unit', {})
        targets = set(map(str, transport.get('consumer_refs') or []))
        previous = config.get('communication_contract') or {}
        # Version 1 silently selected a diagnostic ECU, gateway, or arbitrary
        # controller as monitor. Those generated defaults are not user intent.
        # Drop them from the new review proposal while retaining truly explicit
        # recipients and leaving the destination unresolved for review.
        if previous.get('version') == 1 and previous.get('basis') == 'Statusüberwachung: Diagnose, sonst Gateway, sonst Controller':
            if legacy_default_monitor:
                targets.discard(str(legacy_default_monitor))
        if targets:
            role, basis = 'EXPLICIT', 'Bestehende explizite Empfängerzuordnung'
        elif producer in owners:
            targets.add(owners[producer])
            role = 'FEEDBACK' if nodes[producer].get('device_type') == 'ActuatorController' else 'MEASUREMENT'
            basis = 'Bestätigte Gerätezuordnung im Systemcluster'
        elif nodes[producer].get('device_type') in controller_types:
            targets.update(displays.get(producer, set()))
            # Approved automotive functional dependency: exhaust treatment
            # reports to engine control as well as diagnostic/display users.
            if str(nodes[producer]['name']).casefold() == 'abgasnachbehandlung' and 'motorsteuerung' in names:
                targets.add(names['motorsteuerung'])
            role, basis = (
                ('INTERNAL_STATE', 'Betriebszustand bleibt im Controller')
                if not targets else
                ('DEVICE_STATUS', 'Bestätigte Status-Empfänger aus System- oder HMI-Routen')
            )
        else:
            role, basis = 'UNRESOLVED', 'Kein bestätigter Empfänger'
        selected_displays = []
        for (message_id, target), enabled in hmi_choices.items():
            if message_id != str(identifier):
                continue
            if enabled:
                targets.add(target)
            else:
                targets.discard(target)
            selected_displays.append({'target_ref': target, 'enabled': enabled})
        selected_functional = []
        for (message_id, target), enabled in functional_choices.items():
            if message_id != str(identifier):
                continue
            if enabled:
                targets.add(target)
            else:
                targets.discard(target)
            selected_functional.append({'target_ref': target, 'enabled': enabled})
        if selected_functional:
            config['functional_routing_selection'] = selected_functional
            if targets and any(choice['enabled'] for choice in selected_functional):
                config['routing'] = {**config.get('routing', {}), 'enabled': True}
        if selected_displays:
            config['hmi_routing_selection'] = selected_displays
        if producer in targets or any(key not in nodes for key in targets):
            raise ValueError(f'Kommunikationsplanung: {message["name"]} benötigt einen gültigen externen Empfänger.')
        if not targets and nodes[producer].get('device_type') in controller_types:
            role, basis = 'INTERNAL_STATE', 'Betriebszustand bleibt im Controller; externer Export benötigt eine bestätigte Empfängerzuordnung'
        if not targets and role != 'INTERNAL_STATE':
            role, basis = 'UNRESOLVED', 'Status-Empfänger muss vor der Modellfreigabe ergänzt werden.'
        # Preserve the original role when a previously planned message is read.
        if (previous.get('version') == VERSION and previous.get('role') != 'UNRESOLVED'
                and sorted(previous.get('consumer_refs') or []) == sorted(targets)):
            role, basis = previous['role'], previous['basis']
        transport.update(producer_ref=producer, consumer_refs=sorted(targets))
        config['communication_contract'] = {**previous, 'version': VERSION, 'role': role, 'basis': basis,
            'producer_ref': producer, 'consumer_refs': sorted(targets)}
        if role == 'INTERNAL_STATE' and not targets:
            config['routing'] = {**config.get('routing', {}), 'enabled': False}
            config['communication_contract']['scope'] = 'INTERNAL'
        if previous.get('scope'):
            config['communication_contract']['scope'] = previous['scope']
        result[identifier] = config
    return result


def attach_new_message_contracts(prompt, changes, existing):
    graph = {kind: {str(row['id']): row for row in existing.get(kind, [])} for kind in KINDS}
    for change in changes:
        kind = change['object_type']
        if kind in graph:
            key = str(change.get('object_id') or '$' + change['local_ref'])
            graph[kind][key] = {**graph[kind].get(key, {}), **change['data']}
    plan = communication_plan(prompt, graph)
    for change in changes:
        if change['object_type'] == 'Message' and change.get('action', 'CREATE') == 'CREATE':
            key = '$' + change['local_ref']
            if key in plan:
                change['data']['configuration'] = plan[key]


def contract_findings(graph):
    findings = []
    def recipient_hardware(ref):
        ref = str(ref)
        if ref in graph['HardwareNode']:
            return ref
        function = graph.get('Function', {}).get(ref)
        interface = graph.get('Interface', {}).get(ref)
        if interface:
            function = graph.get('Function', {}).get(str(interface.get('function_id')))
            if interface.get('function_id') and not function:
                return ''
            if function and interface.get('hardware_node_id') and str(interface['hardware_node_id']) != str(function.get('hardware_node_id')):
                return ''
            if not function:
                return str(interface.get('hardware_node_id') or '')
        return str((function or {}).get('hardware_node_id') or '')
    for key, message in graph['Message'].items():
        config = message.get('configuration') or {}
        contract = config.get('communication_contract')
        if not contract:
            continue  # Imported models use their own contracts.
        transport = config.get('transport_unit') or {}
        consumers = transport.get('consumer_refs') or []
        contract_consumers = [recipient_hardware(ref) for ref in contract.get('consumer_refs') or []]
        internal = (contract.get('role') == 'INTERNAL_STATE' and contract.get('scope') in {'INTERNAL', 'FUNCTION_OUTPUT'}
                    and (config.get('routing') or {}).get('enabled') is False and not consumers
                    and not contract.get('consumer_refs') and transport.get('producer_ref') in graph['HardwareNode'])
        if (not consumers and not internal or any(str(ref) not in graph['HardwareNode'] for ref in consumers)
                or transport.get('producer_ref') in consumers
                or any(ref not in graph['HardwareNode'] for ref in contract_consumers)
                or sorted(consumers) != sorted(contract_consumers)):
            findings.append({'kind': 'Message', 'id': key, 'code': 'COMMUNICATION_CONTRACT_INVALID',
                'message': f'{message["name"]}: Empfänger fehlen oder widersprechen dem Kommunikationsplan.', 'severity': 'ERROR'})
    return findings
