import asyncio
import hashlib
import json

import httpx
import pytest

from backend.nis.agent.orchestration.project_intake import validate_document_interpretation
from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner


@pytest.fixture(autouse=True)
def explicit_legacy_qwen_model(monkeypatch):
    monkeypatch.setenv('LOCAL_AI_MODEL', 'qwen3.8:27b')


SOURCE = '1.1 ADAS Domain Controller (ADC)\nSensorik (Radar, Kamera)\nSensor: Probe\nAnschluss: ADC Eingang\nREQ-SAFE-14: Fusion MUSS bei Ausfall eines Sensors degradieren.'


def interpretation():
    return {
        'summary': 'Controller und unquantifizierte Sensorik getrennt prüfen.',
        'components': [
            {'name': 'ADAS Domain Controller', 'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1,
             'source_quote': '1.1 ADAS Domain Controller (ADC)'},
            {'name': 'Radar', 'kind': 'CATEGORY', 'role': 'SENSOR', 'quantity': None,
             'source_quote': 'Sensorik (Radar, Kamera)'},
            {'name': 'Probe', 'kind': 'CATEGORY', 'role': 'SENSOR', 'quantity': None,
             'source_quote': 'Sensor: Probe'},
            {'name': 'Fusion', 'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None,
             'source_quote': 'REQ-SAFE-14: Fusion MUSS bei Ausfall eines Sensors degradieren.'},
        ],
        'technologies': [{'name': 'ADC', 'kind': 'DEVICE_ALIAS', 'source_quote': '1.1 ADAS Domain Controller (ADC)'},
                         {'name': 'ADC', 'kind': 'TRANSPORT', 'source_quote': 'Anschluss: ADC Eingang'}],
        'proposed_task': 'ADAS-Verarbeitung mit Sensorik planen; Stückzahlen und Schnittstellen klären.',
        'assumptions': [], 'open_questions': ['Wie viele konkrete Radarsensoren?'],
    }


def test_mixed_architecture_clauses_have_disjoint_literal_references_and_no_parent_escape():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references
    source = 'Architektur: Raumcontroller, Sensorik (Luft, Temperatur), Aktoren.\r\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    assert [u['policy']['role'] for u in units] == ['CONTROLLER', 'SENSOR', 'ACTUATOR']
    assert all(u['text'] in source and u['required'] for u in units)
    data = {'components': [{'source_ref': u['source_ref'], **u['policy']} for u in units], 'technologies': []}
    projected = resolve_document_references(data, rows)
    assert [c['source_quote'] for c in projected['components']] == ['Raumcontroller', 'Sensorik (Luft, Temperatur)', 'Aktoren']
    data['components'][0]['source_ref'] = 'R0001'
    with pytest.raises(ValueError, match='Ungültige Quellenreferenz'):
        resolve_document_references(data, rows)


@pytest.mark.parametrize('label,role', [('Motorcontroller (z. B. Drive A, Drive B)', 'CONTROLLER'),
                                      ('Mikrocontroller (ChipA, ChipB) für Echtzeitmotorik', 'CONTROLLER'),
                                      ('Ultraschallsensoren (8–12 Stück)', 'SENSOR'),
                                      ('Raumcontroller', 'CONTROLLER'), ('Embedded Controller', 'CONTROLLER')])
def test_generic_or_alternative_hardware_is_not_an_installed_instance(label, role):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(label) == {'kind': 'CATEGORY', 'role': role, 'quantity': None}


@pytest.mark.parametrize('source', [
    'mit externen Systemen kommunizieren (Backend, OTA\u2011Server, Diagnosegeräte).',
    'Der Roboter kommuniziert mit dem Fleet-Server.',
    'mit der Leitwarte kommunizieren (Leitserver, SPS)',
    'Batteriedaten an den Gebäudecontroller senden.',
    'Der Sensor sendet Messwerte an den Controller.',
    'Telemetrie von der Drohnensteuerung empfangen.',
    'Der Controller empfängt Stellbefehle vom Leitsystem.',
    'Der Controller empfaengt Stellbefehle vom Leitsystem.',
    'Roboterdaten an den Fleet-Server übertragen.',
    'Der Gateway überträgt Kameradaten an den Rechner.',
    'Roboterdaten an den Fleet-Server uebertragen.',
    'Der Gateway uebertraegt Kameradaten an den Rechner.',
    'communicate with a backend server.',
    'The robot communicates with the gateway.',
    'transmit sensor readings to the controller.',
    'The gateway transmits actuator data to the server.',
    'The controller receives commands from the server.',
    'The robot sends actuator commands to the motor.',
])
def test_communication_actions_do_not_declare_hardware(source):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(source) == {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}


@pytest.mark.parametrize('source,role', [
    ('Backend-Server', 'CONTROLLER'),
    ('OTA-Server', 'CONTROLLER'),
    ('Kommunikationscontroller', 'CONTROLLER'),
    ('Transmit-Controller', 'CONTROLLER'),
    ('Transmit\u2011Controller', 'CONTROLLER'),
    ('Send-Controller', 'CONTROLLER'),
    ('Receive-Controller', 'CONTROLLER'),
    ('Process-Controller', 'CONTROLLER'),
    ('Empfangscontroller', 'CONTROLLER'),
    ('kommunizierendes Gateway', 'GATEWAY'),
])
def test_communication_hardware_nouns_keep_their_physical_role(source, role):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(source) == {'kind': 'CATEGORY', 'role': role, 'quantity': None}


def test_communication_action_hardware_claim_is_rejected_before_handoff():
    source = 'mit externen Systemen kommunizieren (Backend, OTA\u2011Server, Diagnosegeräte).'
    claim = {'name': 'mit externen Systemen kommunizieren', 'source_quote': source,
             'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None}
    proposal = {**interpretation(), 'components': [claim], 'technologies': []}
    with pytest.raises(ValueError):
        validate_document_interpretation(proposal, source)
    claim.update(kind='FUNCTION', role='OTHER')
    result = validate_document_interpretation(proposal, source)
    assert result['components'][0]['kind'] == 'FUNCTION'
    assert result['components'][0]['source_quote'] == source


def test_communication_requirement_keeps_requirement_precedence():
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    source = 'REQ-COM-01: Das System muss mit dem Backend-Server kommunizieren.'
    assert document_component_policy(source) == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}


def test_processing_and_all_named_function_groups_are_preserved():
    from backend.nis.agent.orchestration.project_intake import document_component_policy, document_component_sources, document_source_references
    assert document_component_policy('Baseband-Processing')['kind'] == 'FUNCTION'
    source = '3. Funktionsbeschreibung\n3.1 Navigation\nPfadplanung\n3.2 Manipulation\nGreifen\n4. Anforderungen\nF-REQ-1: Das System muss stoppen.'
    units = document_component_sources(document_source_references(source))
    functions = [u for u in units if u['required'] and u['policy'] and u['policy']['kind'] == 'FUNCTION']
    assert [u['text'].splitlines()[0] for u in functions] == ['3.1 Navigation', '3.2 Manipulation']
    assert 'Pfadplanung' in functions[0]['text'] and 'Greifen' in functions[1]['text']
    assert units[-1]['policy']['kind'] == 'REQUIREMENT'


def test_canonical_aliases_preserve_unicode_source_and_transport_qualifiers():
    from backend.nis.agent.orchestration.project_intake import document_registered_transport_citation
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    assert DEFAULT_TECHNOLOGY_REGISTRY.normalize_id('I²C') == 'i2c'
    assert DEFAULT_TECHNOLOGY_REGISTRY.normalize_id('WLAN') == 'wifi'
    assert document_registered_transport_citation('i2c', 'Sensor → I²C')
    assert document_registered_transport_citation('wifi', 'Telemetrie über WLAN')
    assert not document_registered_transport_citation('uart', 'SpaceWire/CAN/UART-ähnliche interne Busse')
    assert document_registered_transport_citation('uart', 'UART-ähnlich diskutiert; Anschluss: UART')
    assert document_registered_transport_citation('can_fd', 'Automotive Ethernet, CAN FD und weitere Pfade')
    assert not document_registered_transport_citation('can', 'Automotive Ethernet, CAN FD und weitere Pfade')


def test_sensor_layer_is_a_category_even_when_its_self_check_mentions_ecus():
    from backend.nis.agent.orchestration.project_intake import document_component_policy

    assert document_component_policy(
        'Sensorik-Ebene: Radar, Mono- oder Stereokamera sowie Selbstüberwachung in den Sensorsteuergeräten.'
    ) == {'kind': 'CATEGORY', 'role': 'SENSOR', 'quantity': None}


def test_project_source_comparison_marks_compatible_identity_ambiguity_and_type_conflict():
    from backend.nis.agent.orchestration.project_intake import compare_document_to_project
    from backend.nis.agent.tools.model import ProjectContext

    context = ProjectContext('project-source-match', {
        'hardware': [
            {'id': 's1', 'name': 'Drucksensor', 'device_type': 'SensorController'},
            {'id': 'a1', 'name': 'Ventil A', 'device_type': 'ECU'},
            {'id': 'e1', 'name': 'Steuerung C1', 'device_type': 'ECU'},
            {'id': 'e2', 'name': 'Steuerung C1', 'device_type': 'ECU'},
        ],
        'functions': [{'id': 'f1', 'name': 'Druck prüfen'}],
    })
    specs = [('Gerätename: Drucksensor', 'INSTANCE', 'SENSOR', 1),
             ('Ventil A', 'INSTANCE', 'ACTUATOR', 1),
             ('Steuerung C1', 'INSTANCE', 'CONTROLLER', 1),
             ('Druck prüfen', 'FUNCTION', 'OTHER', None),
             ('Lüfter V1', 'INSTANCE', 'ACTUATOR', 1),
             ('100 Sensoren', 'INSTANCE', 'SENSOR', 100)]
    facts = [{'name': name, 'source_quote': name, 'kind': kind, 'role': role, 'quantity': quantity}
             for name, kind, role, quantity in specs]
    result = compare_document_to_project(facts, context)
    assert result['project_id'] == context.project_id
    assert result['model_revision'] == context.revision
    assert [item['status'] for item in result['observations']] == [
        'MATCH', 'CONFLICT', 'CONFLICT', 'MATCH', 'UNMATCHED',
    ]
    assert [item['id'] for item in result['observations'][2]['objects']] == ['e1', 'e2']


def test_semantic_validation_rejects_wrong_compound_controller_role_and_alternative_instance():
    label = 'Motorcontroller (z. B. Drive A, Drive B)'
    data = {**interpretation(), 'components': [{'name': label, 'source_quote': label, 'kind': 'CATEGORY', 'role': 'ACTUATOR', 'quantity': None}], 'technologies': []}
    with pytest.raises(ValueError, match='CONTROLLER'):
        validate_document_interpretation(data, label)
    data['components'][0].update(kind='INSTANCE', role='CONTROLLER', quantity=1)
    with pytest.raises(ValueError, match='keine individuelle Instanz'):
        validate_document_interpretation(data, label)


def test_missing_function_group_is_a_semantic_failure_even_with_valid_hardware():
    source = 'Funktionen: Navigation, Manipulation.'
    data = {**interpretation(), 'components': [], 'technologies': []}
    with pytest.raises(ValueError, match='Quellenangabe fehlt'):
        validate_document_interpretation(data, source)


def test_connection_only_source_keeps_transport_evidence_without_extra_hardware():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_technology_grounding
    schema = document_output_schema('Motorcontroller → CAN', DocumentInterpretation.model_json_schema())
    assert schema['properties']['components']['maxItems'] == 0
    assert 'can' in document_technology_grounding(schema)['registered_transports']


def test_plain_function_section_body_and_manual_control_do_not_become_controllers():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references('3. Funktionsbeschreibung\nMode Management, FDIR\nManuelle Steuerung des Arms\n4. Anforderungen'))
    functions = [u for u in units if u['policy'] and u['policy']['kind'] == 'FUNCTION']
    assert [unit['text'] for unit in functions] == ['Mode Management', 'FDIR', 'Manuelle Steuerung des Arms']
    assert all(unit['required'] for unit in functions)
    assert functions[0]['source_quote'] == functions[1]['source_quote'] == 'Mode Management, FDIR'


def test_explicit_requirements_cannot_disappear_behind_correct_hardware_or_functions():
    source = 'Funktionen: Dosieren.\nAnforderungen: Stoppfunktion, nachvollziehbare Alarme.'
    data = {**interpretation(), 'components': [{'name': 'Dosieren', 'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None, 'source_quote': 'Funktionen: Dosieren.'}], 'technologies': []}
    with pytest.raises(ValueError, match='Anforderungen'):
        validate_document_interpretation(data, source)


def test_source_windows_reserve_output_capacity_for_every_required_fact():
    source = '\n'.join(f'REQ-G-{i:03d}: Das System muss Zustand {i} melden.\nHinweisblock {i}' for i in range(35))
    observed = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            observed.append(json.loads(request.content))
            raise RuntimeError('output-capacity probe')
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            with pytest.raises(RuntimeError, match='output-capacity probe'):
                await reasoner.interpret_document(source, 'requirements.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    data = json.loads(observed[0]['messages'][1]['content'])
    assert 0 < len(data['required_components']) <= 24
    assert source.startswith(''.join(data['source_lines'].values()))
    assert ''.join(data['source_lines'].values()) != source


def test_adjacent_requirement_groups_preserve_every_original_character_and_avoid_output_loss():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_component_grounding, document_source_references, resolve_document_references
    source = '\r\n\r\n'.join(f'REQ-G-{i:03d}: Das System muss Zustand {i} melden.' for i in range(35))
    rows = document_source_references(source)
    groups = document_component_sources(rows)
    assert 1 < len(groups) < 24
    assert all(len(g['text']) <= 1200 for g in groups)
    wire = {'components': [{'source_ref': g['source_ref'], **g['policy']} for g in groups], 'technologies': []}
    facts = resolve_document_references(wire, rows)['components']
    for line in source.splitlines():
        assert not line or any(line in f['source_quote'] for f in facts)
    assert all(f['source_quote'] in source for f in facts)
    assert all(f['kind'] == 'REQUIREMENT' and f['quantity'] is None for f in facts)
    assert all('source_rows' in value for value in document_component_grounding(rows)['component_sources'].values())


def test_requirement_group_never_splices_over_a_connection_statement():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = 'REQ-A: Das System muss stoppen.\nSensor → UART\nREQ-B: Das System muss protokollieren.'
    units = document_component_sources(document_source_references(source))
    assert len(units) == 2
    assert all(u['text'] in source for u in units)


def test_system_function_scope_stops_at_its_next_sibling_section():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '2.1 Systemfunktionen\n2.1.1 Manuelle Steuerung\nMotorsteuerung\n2.2 Hardware\nMotorcontroller'
    units = document_component_sources(document_source_references(source))
    assert any(u['policy'] and u['policy']['kind'] == 'FUNCTION' and '2.1.1 Manuelle Steuerung' in u['text'] and 'Motorsteuerung' in u['text'] for u in units)
    assert units[-1]['policy']['role'] == 'CONTROLLER'


def test_qualified_transport_cannot_be_confirmed_or_silently_omitted():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_technology_grounding
    source = 'Schnittstellen: UART-ähnliche interne Busse.'
    choices = document_technology_grounding(document_output_schema(source, DocumentInterpretation.model_json_schema()))
    assert 'uart' not in choices['registered_transports']
    assert choices['unresolved_transports'] == {'UART-ähnliche': ['R0001']}
    data = {**interpretation(), 'components': [], 'technologies': []}
    with pytest.raises(ValueError, match='UNRESOLVED erhalten'):
        validate_document_interpretation(data, source)
    data['technologies'] = [{'name': 'UART-ähnliche', 'kind': 'UNRESOLVED', 'source_quote': source}]
    assert validate_document_interpretation(data, source)['technologies'][0]['kind'] == 'UNRESOLVED'


def test_model_keys_couple_single_claims_to_their_exact_source_and_keep_public_lists():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_model_output_schema, document_source_references, resolve_document_references
    from jsonschema import validate, ValidationError
    source = 'Architektur: Raumcontroller, Sensorik, Aktoren.'
    rows = document_source_references(source)
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    data = {**interpretation(), 'components': {'R0001.C01': {'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None}, 'R0001.C02': {'kind': 'CATEGORY', 'role': 'SENSOR', 'quantity': None}, 'R0001.C03': {'kind': 'CATEGORY', 'role': 'ACTUATOR', 'quantity': None}}, 'technologies': []}
    data['technologies'] = {}
    validate(data, schema)
    projected = resolve_document_references(data, rows, model_schema=schema)
    assert isinstance(projected['components'], list) and len(projected['components']) == 3
    assert projected['components'][0]['source_quote'] == 'Raumcontroller'
    data['components']['R0001'] = data['components']['R0001.C01']
    with pytest.raises(ValidationError):
        validate(data, schema)


def test_duplicate_model_json_keys_are_rejected_before_claim_projection():
    from backend.nis.agent.orchestration.project_intake import document_response_json
    with pytest.raises(ValueError, match='Doppelter Schlüssel'):
        document_response_json('{"components":{"R0001":{"kind":"CATEGORY"},"R0001":{"kind":"INSTANCE"}}}')


def test_unknown_inventory_questions_do_not_imply_existing_named_instances():
    from backend.nis.agent.orchestration.project_intake import compose_document_proposal
    part = {'components': [{'name': 'Raumcontroller', 'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None, 'source_quote': 'Raumcontroller'}], 'technologies': []}
    result = compose_document_proposal([part])
    assert result['open_questions'] and 'bereits benannten Instanzen' not in ' '.join(result['open_questions'])
    assert any('Anschlüsse' in q and 'Funktionspartner' in q for q in result['open_questions'])


@pytest.mark.parametrize('name', ['Funkmodul', 'Teach-Panel', 'Messmodul', 'Netzteil', 'DC-DC-Wandler'])
def test_unquantified_physical_assemblies_are_hardware_without_assumed_network_role(name):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(name) == {'kind': 'CATEGORY', 'role': 'OTHER', 'quantity': None}


def test_software_modules_and_named_gateways_keep_distinct_semantics():
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy('Softwaremodul für Signalverarbeitung')['kind'] == 'FUNCTION'
    assert document_component_policy('Gateway (GW)') == {'kind': 'INSTANCE', 'role': 'GATEWAY', 'quantity': 1}


def test_physical_inventory_is_required_without_counting_titles_prose_or_bus_assignments():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = 'Systembeschreibung – Roboter mit Sensorik\nDer Roboter ist mit Kamera ausgestattet.\nSensorik\nUltraschallsensoren (8–12 Stück)\nServomotoren\nCAN-Bus für Motoren\nI²C für Sensoren\nUART für LiDAR'
    units = document_component_sources(document_source_references(source))
    assert [u['text'] for u in units] == ['Sensorik', 'Ultraschallsensoren (8–12 Stück)', 'Servomotoren']
    assert all(u['required'] and u['policy']['kind'] == 'CATEGORY' for u in units)


@pytest.mark.parametrize('name', ['Greifer mit Kraftsensor oder Zweifingermechanik', 'Motor mit Encoder'])
def test_actuator_with_integrated_feedback_does_not_become_a_sensor(name):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(name)['role'] == 'ACTUATOR'


def test_responsibility_section_does_not_turn_control_functions_into_new_hardware():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '2.1 Controller (C1)\nAufgaben:\nMotorsteuerung\nGetriebelogik\nSchnittstellen:\nCAN\n2.2 Controller (C2)'
    units = document_component_sources(document_source_references(source))
    assert units[0]['policy']['kind'] == units[-1]['policy']['kind'] == 'INSTANCE'
    functions = [u for u in units if u['policy'] and u['policy']['kind'] == 'FUNCTION' and u['required']]
    assert [unit['text'] for unit in functions] == ['Motorsteuerung', 'Getriebelogik']
    assert len({unit['source_ref'] for unit in functions}) == 2
    assert all('Schnittstellen:' not in unit['text'] for unit in functions)


def test_complete_requirement_coverage_accepts_different_window_group_boundaries():
    source = 'REQ-A: Das System muss stoppen.\nREQ-B: Das System muss protokollieren.'
    data = {**interpretation(), 'components': [{'name': line, 'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None, 'source_quote': line} for line in source.splitlines()], 'technologies': []}
    assert len(validate_document_interpretation(data, source)['components']) == 2
    data['components'].pop()
    with pytest.raises(ValueError, match='REQ-B'):
        validate_document_interpretation(data, source)


def test_declared_unknown_ports_and_radio_families_are_preserved_without_richer_defaults():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_technology_grounding
    source = 'Kommunikation\nWiFi/Bluetooth für Telemetrie\n5. Schnittstellen\nKamera → CSI\nGreifarm → PWM/Serial\n6. Anforderungen\nREQ-COM-2: Das System muss per Web-Interface bedienbar sein.'
    choices = document_technology_grounding(document_output_schema(source, DocumentInterpretation.model_json_schema()))
    assert set(choices['unresolved_transports']) == {'Bluetooth', 'CSI', 'Serial'}
    assert set(choices['registered_transports']) == {'wifi', 'pwm'}
    assert 'bluetooth_le' not in choices['registered_transports'] and 'mipi_csi2' not in choices['registered_transports']


def test_slash_inside_registered_protocol_is_not_an_unknown_fragment_or_extra_ip_layer():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_technology_grounding
    choices = document_technology_grounding(document_output_schema('Schnittstellen: SOME/IP, Mobilfunk', DocumentInterpretation.model_json_schema()))
    assert set(choices['registered_transports']) == {'someip'}
    assert set(choices['unresolved_transports']) == {'Mobilfunk'}


def test_technology_model_keys_bind_kind_identity_and_citation_independently():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_model_output_schema, document_source_references, resolve_document_references
    from jsonschema import validate, ValidationError
    source = 'Controller (ADC)\nAnschluss: ADC Eingang\nUnbekannte Schnittstelle: XYZ'
    rows = document_source_references(source)
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    facts = {'summary':'Prüfen','proposed_task':'Anschlüsse bestätigen','components':{'R0001':{'kind':'INSTANCE','role':'CONTROLLER','quantity':1}}, 'technologies':{'DEVICE_ALIAS:ADC':'R0001','TRANSPORT:adc':'R0002','UNRESOLVED:XYZ':'R0003'}, 'assumptions':[], 'open_questions':['Welche Realisierung hat XYZ?']}
    validate(facts, schema)
    result = resolve_document_references(facts, rows, model_schema=schema)
    assert {(t['kind'],t['name']) for t in result['technologies']} == {('DEVICE_ALIAS','ADC'),('TRANSPORT','adc'),('UNRESOLVED','XYZ')}
    facts['technologies']['TRANSPORT:adc'] = 'R0001'
    with pytest.raises(ValidationError): validate(facts,schema)
    with pytest.raises(ValueError,match='Nicht belegter'): resolve_document_references(facts,rows,model_schema=schema)


def test_function_and_interface_scope_survive_window_boundaries():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, DocumentInterpretation, document_output_schema, document_technology_grounding
    prefix = '3. Funktionsbeschreibung\n3.1 Navigation\nPfadplanung\n'
    units = document_component_sources(document_source_references('Manuelle Steuerung\n4. Anforderungen'),scope_prefix=prefix)
    assert units[0]['required'] and units[0]['policy']['kind']=='FUNCTION'
    schema = document_output_schema('XYZ',DocumentInterpretation.model_json_schema(),scope_prefix='5. Schnittstellen\n')
    assert set(document_technology_grounding(schema)['unresolved_transports']) == {'XYZ'}


def test_explicit_aggregate_quantity_does_not_become_a_single_named_device_in_task():
    from backend.nis.agent.orchestration.project_intake import compose_document_proposal
    result=compose_document_proposal([{'components':[{'name':'3 Sensoren','kind':'INSTANCE','role':'SENSOR','quantity':3,'source_quote':'3 Sensoren'}],'technologies':[]}])
    assert 'Die 1 Geräteangaben mit Stückzahlen gemeinsam prüfen' in result['proposed_task']
    assert 'Geräteangaben: 3 Sensoren' in result['proposed_task']
    assert 'Benannte Geräte: 3 Sensoren' not in result['proposed_task']
    assert result['components'][0]['quantity'] == 3
    assert '1 konkret benannten Geräte' not in result['proposed_task']


def model_wire_response(value, payload):
    """Mock the actual reference-only model contract, retaining bad references."""
    from copy import deepcopy
    rows = json.loads(payload['messages'][1]['content'])['source_lines']
    result = deepcopy(value)
    for field in ('components', 'technologies'):
        for item in result[field]:
            quote = item.pop('source_quote')
            item['source_ref'] = next((reference for reference, text in rows.items() if quote == text.strip()), 'INVALID')
            if field == 'components':
                item.pop('name')
    shape = payload.get('format', {}).get('properties', {})
    if shape.get('components', {}).get('type') == 'object':
        result['components'] = {item.pop('source_ref'): item for item in result['components']}
    if shape.get('technologies', {}).get('type') == 'object':
        from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
        result['technologies'] = {item['kind'] + ':' + (DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(item['name']) if item['kind'] == 'TRANSPORT' else item['name']): item['source_ref'] for item in result['technologies']}
    return result


def test_source_bound_facts_preserve_unknown_sensor_count_and_device_alias():
    result = validate_document_interpretation(interpretation(), SOURCE)
    assert result['components'][1]['quantity'] is None
    assert result['technologies'][0]['kind'] == 'DEVICE_ALIAS'


@pytest.mark.parametrize('kind,role', [('CATEGORY', 'OTHER'), ('FUNCTION', 'SENSOR'), ('REQUIREMENT', 'CONTROLLER')])
def test_logical_functions_and_requirements_do_not_become_hardware_categories(kind, role):
    source = SOURCE + '\nSensorfusion (Radar, Kamera, Lidar, IMU)'
    data = interpretation()
    data['components'].append({'name': 'Sensorfusion', 'kind': kind, 'role': role,
                               'quantity': None, 'source_quote': 'Sensorfusion (Radar, Kamera, Lidar, IMU)'})
    with pytest.raises(ValueError, match='Gerätekategorie|Geräterolle'):
        validate_document_interpretation(data, source)
    data['components'][-1].update(kind='FUNCTION', role='OTHER')
    assert validate_document_interpretation(data, source)['components'][-1]['kind'] == 'FUNCTION'


@pytest.mark.parametrize('name', ['Mechanische Baugruppen', 'Elektrische Energieversorgung', 'Housing structures'])
def test_other_hardware_categories_remain_categories_without_invented_network_role(name):
    data = interpretation()
    data['components'].append({'name': name, 'kind': 'CATEGORY', 'role': 'OTHER', 'quantity': None, 'source_quote': name})
    assert validate_document_interpretation(data, SOURCE + '\n' + name)['components'][-1]['kind'] == 'CATEGORY'


def test_repeated_bus_cannot_replace_other_explicitly_cited_registered_transports():
    data = interpretation()
    source = SOURCE + '\nCAN-FD\nEthernet\nLIN'
    data['technologies'].extend([{'name': 'CAN-FD', 'kind': 'TRANSPORT', 'source_quote': 'CAN-FD'}] * 3)
    with pytest.raises(ValueError, match='ethernet, lin'):
        validate_document_interpretation(data, source)
    data['technologies'] = [item for item in data['technologies'] if item['source_quote'] != 'CAN-FD']
    data['technologies'].append({'name': 'CAN-FD', 'kind': 'TRANSPORT', 'source_quote': 'CAN-FD'})
    data['technologies'].extend({'name': name, 'kind': 'TRANSPORT', 'source_quote': name} for name in ['Ethernet', 'LIN'])
    validate_document_interpretation(data, source)


def test_model_grounding_uses_same_source_tuples_and_separates_alias_from_physical_adc():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_technology_grounding
    source = 'ADAS Controller (ADC)\nAnschluss: ADC Eingang\nKommunikation: CAN-FD\nUnbekannte Schnittstelle: GMSL'
    choices = document_technology_grounding(document_output_schema(source, DocumentInterpretation.model_json_schema()))
    assert choices['device_aliases'] == {'ADC': ['R0001']}
    assert choices['registered_transports']['adc'] == ['R0002']
    assert choices['registered_transports']['can_fd'] == ['R0003']
    assert 'can' not in choices['registered_transports'] and 'GMSL' not in choices['registered_transports']


@pytest.mark.parametrize('failure', ['invented_quote', 'category_count', 'alias_transport', 'requirement_device', 'unknown_transport', 'missing_question'])
def test_rejects_unproven_document_facts(failure):
    data = interpretation()
    if failure == 'invented_quote':
        data['components'][0]['source_quote'] = 'Der Controller steht vorne links.'
    elif failure == 'category_count':
        data['components'][1]['quantity'] = 4
    elif failure == 'alias_transport':
        data['technologies'][0]['kind'] = 'TRANSPORT'
    elif failure == 'requirement_device':
        data['components'].append({'name': 'Fusion', 'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1,
                                   'source_quote': SOURCE.splitlines()[-1]})
    elif failure == 'unknown_transport':
        data['technologies'] = [{'name': 'GMSL', 'kind': 'TRANSPORT', 'source_quote': 'GMSL'}]
    else:
        data['open_questions'] = []
    with pytest.raises(ValueError):
        validate_document_interpretation(data, SOURCE + ('\nGMSL' if failure == 'unknown_transport' else ''))


def test_utf8_segments_cover_original_source_without_loss_or_overlap():
    from backend.nis.agent.orchestration.project_intake import document_segments
    source = ('Äußere Sensorik 🚗: Kamera\n' * 45) + 'Letzter vollständiger Satz.'
    parts = document_segments(source, max_bytes=250)
    assert ''.join(part['text'] for part in parts) == source
    assert parts[0]['start'] == 0 and parts[-1]['end'] == len(source)
    assert all(a['end'] == b['start'] for a, b in zip(parts, parts[1:]))
    assert all(len(part['text'].encode()) <= 250 for part in parts)


def test_late_controller_evidence_replaces_early_missing_context_prose_in_global_task():
    """Exercise the complete multi-window path with deliberately stale prose."""
    observed = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            payload = json.loads(request.content)
            observed.append(payload)
            text = ''.join(json.loads(payload['messages'][1]['content'])['source_lines'].values())
            value = interpretation() if 'ADAS Domain Controller' in text else {
                **interpretation(), 'components': [], 'technologies': [], 'open_questions': [],
            }
            value.update(proposed_task='Keine konkreten Geräte vorhanden.',
                         assumptions=['R0001: Es sind keine Controller benannt.'],
                         open_questions=['Welche Controller werden später benannt?'])
            return httpx.Response(200, json={'message': {'content': json.dumps(model_wire_response(value, payload))}})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            result = await reasoner.interpret_document('A' * 6500 + '\n' + SOURCE, 'late-controller.txt')
            final = result['interpretation']
            assert result['source_complete'] is True
            assert any(item['kind'] == 'INSTANCE' and 'ADAS Domain Controller' in item['name'] for item in final['components'])
            assert '1 konkret benannten Geräte' in final['proposed_task']
            assert 'Keine konkreten Geräte' not in final['proposed_task']
            assert final['assumptions'] == []
            assert len(final['open_questions']) == 2
            assert 'Anschlüsse' in final['open_questions'][1]
            assert 'Sensorik (Radar, Kamera)' in final['open_questions'][0]
            assert 'Welche Controller' not in final['open_questions'][0]
            assert 'R0001' not in json.dumps(final, ensure_ascii=False)
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert len(observed) > 1


def test_global_review_preserves_unknown_interfaces_and_robot_device_categories():
    from backend.nis.agent.orchestration.project_intake import compose_document_proposal
    late = interpretation()
    late['components'] = [
        {'name': 'Robot Controller (RC)', 'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1,
         'source_quote': 'Robot Controller (RC)'},
        {'name': 'Greifer (elektrisch, pneumatisch)', 'kind': 'CATEGORY', 'role': 'ACTUATOR', 'quantity': None,
         'source_quote': 'Greifer (elektrisch, pneumatisch)'},
        {'name': 'Greifen', 'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None, 'source_quote': 'Greifen'},
    ]
    late['technologies'] = [{'name': 'XYZ-Link', 'kind': 'UNRESOLVED', 'source_quote': 'XYZ-Link'}]
    early = {**interpretation(), 'components': [], 'technologies': [],
             'proposed_task': 'Keine Geräte vorhanden.', 'open_questions': ['Welche Controller gibt es?']}
    result = compose_document_proposal([early, late])
    assert result['components'] == late['components']
    assert result['technologies'] == late['technologies']
    assert any('Greifer (elektrisch, pneumatisch)' in question for question in result['open_questions'])
    assert any('XYZ-Link' in question for question in result['open_questions'])
    assert 'logischen Funktionen' in result['proposed_task']
    assert 'Keine Geräte' not in result['proposed_task']
    assert result['assumptions'] == []


def test_full_vehicle_fixture_fits_reference_context_without_truncation():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[2] / 'frontend/e2e/fixtures/document-intake-vehicle.txt').read_bytes().decode('utf-8')
    observed = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            observed.append(json.loads(request.content))
            raise RuntimeError('budget probe; no inference')
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            with pytest.raises(RuntimeError, match='budget probe'):
                await reasoner.interpret_document(source, 'Fahrzeug komplett.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert len(source) == 19088
    assert len(observed) == 1  # Reaching inference proves all complete windows fit.
    payload = observed[0]
    lines = json.loads(payload['messages'][1]['content'])['source_lines']
    assert isinstance(lines, dict)
    assert source.startswith(''.join(lines.values()))
    assert len(json.dumps(payload['messages'], ensure_ascii=False).encode()) + 4096 + 1800 <= payload['options']['num_ctx']


@pytest.mark.parametrize('failed_section', [2, 10])
def test_a_failed_later_segment_cannot_return_complete_source_success(failed_section):
    calls = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            calls.append(json.loads(request.content))
            value = {**interpretation(), 'components': [], 'technologies': [], 'open_questions': []}
            if len(calls) >= failed_section:
                value['components'] = interpretation()['components']
            return httpx.Response(200, json={'message': {'content': json.dumps(model_wire_response(value, calls[-1]))}})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            with pytest.raises(ValueError, match=f'Abschnitt {failed_section}'):
                await reasoner.interpret_document('Hinweis. ' * (700 * failed_section), 'late-failure.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert len(calls) == failed_section + 1


def test_bounded_local_repair_uses_validation_feedback_and_original_source():
    observed = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            observed.append(json.loads(request.content))
            value = interpretation()
            if len(observed) == 1:
                value['technologies'] = []
            return httpx.Response(200, json={'message': {'content': json.dumps(model_wire_response(value, observed[-1]))}})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            result = await reasoner.interpret_document(SOURCE, 'repair.txt')
            assert result['source_complete'] is True
            assert result['interpretation']['technologies'][0]['kind'] == 'DEVICE_ALIAS'
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert len(observed) == 2
    feedback = json.loads(observed[1]['messages'][1]['content'])
    assert ''.join(feedback['source_lines'].values()) == SOURCE
    assert 'DEVICE_ALIAS' in feedback['validation_feedback']


def test_an_actual_adc_input_is_not_hidden_by_a_same_named_controller():
    data = interpretation()
    result = validate_document_interpretation(data, SOURCE)
    assert any(item['kind'] == 'DEVICE_ALIAS' and item['name'] == 'ADC'
               and item['source_quote'] == '1.1 ADAS Domain Controller (ADC)'
               for item in result['technologies'])
    assert any(item['kind'] == 'TRANSPORT' and item['name'] == 'ADC'
               and item['source_quote'] == 'Anschluss: ADC Eingang'
               for item in result['technologies'])


def test_unicode_hyphen_transport_labels_preserve_the_original_source_quote():
    data = interpretation()
    quote = 'Kommunikationsnetzwerke (CAN, CAN‑FD, Ethernet, LIN)'
    data['technologies'].extend({'name': name, 'kind': 'TRANSPORT', 'source_quote': quote} for name in ['CAN', 'Ethernet', 'LIN', 'CAN-FD'])
    result = validate_document_interpretation(data, SOURCE + '\r\n' + quote)
    assert result['technologies'][-1]['source_quote'] == quote


@pytest.mark.parametrize('controller', ['ADAS Controller', 'Steuergerät', 'SPS'])
def test_requirement_ids_and_controller_subjects_do_not_create_physical_adc_or_lin(controller):
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema, document_technology_grounding, document_device_aliases
    heading = controller + ' (ADC)'
    requirement = 'REQ‑ADC‑01: ADC MUSS Sensorfusion ausführen.\nREQ‑LIN‑14: Das Diagramm MUSS verständlich sein.'
    source = heading + '\n' + requirement
    choices = document_technology_grounding(document_output_schema(source, DocumentInterpretation.model_json_schema()))
    assert choices['registered_transports'] == {}
    assert choices['device_aliases'] == {'ADC': ['R0001']}
    fragment_choices = document_technology_grounding(document_output_schema(requirement, DocumentInterpretation.model_json_schema(), context_aliases=document_device_aliases(source)))
    assert fragment_choices['registered_transports'] == {}
    source += '\nAnschluss: ADC Eingang'
    choices = document_technology_grounding(document_output_schema(source, DocumentInterpretation.model_json_schema()))
    assert choices['registered_transports'] == {'adc': ['R0004']}


def test_nonliteral_quote_is_rejected_with_original_punctuation_and_all_missing_aliases():
    data = interpretation()
    quote = 'Zentrale Domain‑Controller (Powertrain, Chassis)'
    data['components'].append({'name': 'Domain-Controller', 'kind': 'CATEGORY', 'role': 'CONTROLLER',
        'quantity': None, 'source_quote': quote.replace('‑', '-')})
    data['technologies'] = []
    with pytest.raises(ValueError) as failure:
        validate_document_interpretation(data, SOURCE + '\n' + quote)
    feedback = str(failure.value)
    assert 'Quellenzitat ist nicht' in feedback
    assert quote in feedback
    assert 'DEVICE_ALIAS' in feedback and 'ADC' in feedback


def test_ambiguous_punctuation_alignment_does_not_offer_a_fabricated_original_quote():
    data = interpretation()
    quote = 'Domain-Controller Gruppe'
    data['components'].append({'name': 'Domain-Controller', 'kind': 'CATEGORY', 'role': 'CONTROLLER',
        'quantity': None, 'source_quote': quote})
    with pytest.raises(ValueError) as failure:
        validate_document_interpretation(data, SOURCE + '\nDomain‑Controller Gruppe\nDomain–Controller Gruppe')
    assert 'Wortgetreue Originalzitate' not in str(failure.value)


def test_one_correction_receives_all_unsupported_transport_names_without_family_fallback():
    data = interpretation()
    for name in ('Bluetooth', 'Mobilfunk'):
        data['technologies'].append({'name': name, 'kind': 'TRANSPORT', 'source_quote': name})
    with pytest.raises(ValueError, match='Bluetooth, Mobilfunk'):
        validate_document_interpretation(data, SOURCE + '\nBluetooth\nMobilfunk')


def test_registered_identity_can_cite_its_exact_source_alias_without_losing_bus_variant():
    data = interpretation()
    quote = 'Chassis‑CAN/CAN‑FD'
    data['technologies'].append({'name': 'CAN', 'kind': 'TRANSPORT', 'source_quote': quote})
    data['technologies'].append({'name': 'can_fd', 'kind': 'TRANSPORT', 'source_quote': quote})
    assert validate_document_interpretation(data, SOURCE + '\n' + quote)['technologies'][-1]['name'] == 'can_fd'
    data['technologies'][-1]['source_quote'] = 'CAN'
    with pytest.raises(ValueError, match='nicht belegt'):
        validate_document_interpretation(data, SOURCE + '\nCAN')


def test_compound_transport_descriptions_do_not_collapse_an_explicit_bus_variant():
    data = interpretation()
    data['technologies'].append({'name': 'CAN-FD', 'kind': 'TRANSPORT', 'source_quote': 'CAN-FD'})
    for name, quote in [('ethernet', 'Ethernet‑Backbone'), ('LIN', 'LIN-Cluster'), ('CAN', 'CAN-Controller')]:
        data['technologies'].append({'name': name, 'kind': 'TRANSPORT', 'source_quote': quote})
    source = SOURCE + '\nEthernet‑Backbone\nLIN-Cluster\nCAN-Controller\nCAN-FD'
    assert validate_document_interpretation(data, source)['technologies'][-1]['name'] == 'CAN'
    data['technologies'][-1]['source_quote'] = 'CAN-FD'
    with pytest.raises(ValueError, match='nicht belegt'):
        validate_document_interpretation(data, source)


def test_model_schema_cannot_invent_a_transport_variant_missing_from_original():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema
    source = 'Diagnosezugänge (UDS, OBD)\r\nCAN‑FD\r\nConnectivity (Bluetooth, Mobilfunk)'
    schema = document_output_schema(source, DocumentInterpretation.model_json_schema())
    branches = schema['$defs']['DocumentTechnology']['oneOf']
    labels = {name for branch in branches for name in branch['properties']['name']['enum']}
    assert 'OBD' in labels and 'Bluetooth' in labels and 'Mobilfunk' in labels
    assert 'uds' in labels and 'can_fd' in labels
    assert 'obd2' not in labels and 'can' not in labels
    from jsonschema import validate, ValidationError
    data = {**interpretation(), 'components': [], 'technologies': [{'name': 'obd2', 'kind': 'TRANSPORT', 'source_ref': 'R0001'}]}
    with pytest.raises(ValidationError):
        validate(data, schema)
    data['technologies'][0].update(name='OBD', kind='UNRESOLVED')
    validate(data, schema)
    data['technologies'][0].update(name='OBD', kind='TRANSPORT')
    with pytest.raises(ValidationError):
        validate(data, schema)
    data['technologies'][0].update(name='Mobilfunk', kind='UNRESOLVED', source_ref='R0001')
    with pytest.raises(ValidationError):
        validate(data, schema)
    data['technologies'][0]['source_ref'] = 'R0003'
    validate(data, schema)


@pytest.mark.parametrize('prefix', ['', 'Größere Kommunikationsräume: '])
def test_registered_transport_grammar_accepts_literal_can_case_and_excludes_unmentioned_aliases(prefix):
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema
    from jsonschema import validate, ValidationError
    source = prefix + 'Kommunikationsnetzwerke (CAN, CAN‑FD, Ethernet, LIN)'
    schema = document_output_schema(source, DocumentInterpretation.model_json_schema())
    data = {**interpretation(), 'components': [], 'technologies': []}
    for name in ['CAN', 'can', 'CAN‑FD', 'can_fd', 'Ethernet', 'LIN']:
        data['technologies'] = [{'name': name, 'kind': 'TRANSPORT', 'source_ref': 'R0001'}]
        validate(data, schema)
    for name in ['CAN 2.0A/B', 'automotive_ethernet', 'CANFD']:
        data['technologies'][0]['name'] = name
        with pytest.raises(ValidationError):
            validate(data, schema)


def test_embedded_ip_in_someip_is_not_a_separately_declared_ip_transport():
    from backend.nis.agent.orchestration.project_intake import document_registered_transport_citation, document_output_schema, document_technology_grounding, DocumentInterpretation
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    assert not document_registered_transport_citation('ip', 'Middleware (SOME/IP, DDS)')
    assert document_registered_transport_citation('ip', 'Middleware SOME/IP über IP')
    source = 'Middleware (SOME/IP, DDS)'
    choices = document_technology_grounding(document_output_schema(source, DocumentInterpretation.model_json_schema()))
    assert 'ip' not in choices['registered_transports']
    assert DEFAULT_TECHNOLOGY_REGISTRY.normalize_id('SOME/IP') in choices['registered_transports']
    choices = document_technology_grounding(document_output_schema(source + '\nIP als eigenständige Schicht', DocumentInterpretation.model_json_schema()))
    assert choices['registered_transports']['ip'] == ['R0002']


def test_requirement_subject_is_not_an_additional_controller_instance_in_model_grammar():
    from backend.nis.agent.orchestration.project_intake import DocumentInterpretation, document_output_schema
    from jsonschema import validate, ValidationError
    source = 'REQ‑ADC‑02: ADC MUSS Objektliste erzeugen.\n2.4 Body Domain Controller (BDC)'
    schema = document_output_schema(source, DocumentInterpretation.model_json_schema(), context_aliases={'ADC', 'BDC'})
    data = {**interpretation(), 'technologies': [], 'components': [
        {'source_ref': 'R0001', 'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}]}
    validate(data, schema)
    data['components'][0].update(kind='INSTANCE', role='CONTROLLER', quantity=1)
    with pytest.raises(ValidationError):
        validate(data, schema)
    data['components'][0]['source_ref'] = 'R0002'
    validate(data, schema)


def test_controller_alias_without_its_named_instance_is_not_complete_document_interpretation():
    data = interpretation()
    data['components'] = [item for item in data['components'] if item['role'] != 'CONTROLLER']
    with pytest.raises(ValueError, match='eigene.*Deklaration|eigenen Deklaration'):
        validate_document_interpretation(data, SOURCE)


def test_source_references_couple_label_and_quote_and_reject_free_fields():
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_output_schema, document_source_references, resolve_document_references)
    from jsonschema import validate, ValidationError
    source = SOURCE.replace('\n', '\r\n') + '\r\n\r\nSafety‑ und Security‑Mechanismen integriert\r\nEthernet‑Backbone\r\n'
    rows = document_source_references(source)
    assert ''.join(row['text'] for row in rows) == source
    schema = document_output_schema(source, DocumentInterpretation.model_json_schema())
    payload = {'messages': [{}, {'content': json.dumps({'source_lines': {row['source_ref']: row['text'] for row in rows}})}]}
    data = model_wire_response(interpretation(), payload)
    validate(data, schema)
    projected = resolve_document_references(data, rows)
    assert projected['components'][0]['name'] == 'ADAS Domain Controller (ADC)'
    assert projected['components'][0]['source_quote'] == '1.1 ADAS Domain Controller (ADC)'
    data['components'][0]['source_quote'] = 'Safety-Mechanismen'
    with pytest.raises(ValidationError):
        validate(data, schema)
    with pytest.raises(ValueError, match='keine freien Quellenfelder'):
        resolve_document_references(data, rows)
    data['components'][0].pop('source_quote')
    data['components'][0]['source_ref'] = 'UN\u2011ECE'
    with pytest.raises(ValidationError):
        validate(data, schema)
    with pytest.raises(ValueError, match='Ungültige Quellenreferenz'):
        resolve_document_references(data, rows)


def test_a_source_group_cannot_be_duplicated_as_additional_installed_devices():
    from backend.nis.agent.orchestration.project_intake import document_source_references, resolve_document_references
    rows = document_source_references('Aktorik (Bremsaktuator, Lenkaktuator)')
    data = {'components': [
        {'source_ref': 'R0001', 'kind': 'CATEGORY', 'role': 'ACTUATOR', 'quantity': None},
        {'source_ref': 'R0001', 'kind': 'INSTANCE', 'role': 'ACTUATOR', 'quantity': 1}], 'technologies': []}
    with pytest.raises(ValueError, match='nicht mehrfach'):
        resolve_document_references(data, rows)


def test_combined_registered_buses_require_individual_variants_without_base_substitution():
    data = interpretation()
    quote = 'Kommunikation: CAN/CAN‑FD'
    source = SOURCE + '\n' + quote
    data['technologies'].append({'name': 'CAN', 'kind': 'TRANSPORT', 'source_quote': quote})
    with pytest.raises(ValueError, match='can_fd'):
        validate_document_interpretation(data, source)
    data['technologies'].append({'name': 'can_fd', 'kind': 'TRANSPORT', 'source_quote': quote})
    assert validate_document_interpretation(data, source)['technologies'][-1]['name'] == 'can_fd'


def test_known_controller_role_and_every_unquantified_type_group_must_be_classified():
    data = interpretation()
    data['components'][0]['role'] = 'OTHER'
    with pytest.raises(ValueError, match='role CONTROLLER'):
        validate_document_interpretation(data, SOURCE)
    data = interpretation()
    with pytest.raises(ValueError, match='Aktorik'):
        validate_document_interpretation(data, SOURCE + '\nAktorik (Bremsaktuator, Lenkaktuator)')


def test_missing_explicit_controller_alias_is_not_a_complete_semantic_assessment():
    data = interpretation()
    data['technologies'] = []
    with pytest.raises(ValueError, match='DEVICE_ALIAS'):
        validate_document_interpretation(data, SOURCE)


def test_local_inference_contract_uses_main_qwen_complete_source_and_no_tools():
    observed = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            payload = json.loads(request.content)
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            observed.append(payload)
            assert request.url.host in {'127.0.0.1', 'localhost'}
            return httpx.Response(200, json={'message': {'content': json.dumps(model_wire_response(interpretation(), payload))}})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            result = await reasoner.interpret_document(SOURCE, 'requirements.txt')
            assert result['source_sha256'] == hashlib.sha256(SOURCE.encode()).hexdigest()
            assert result['source_complete'] is True
            assert result['canonical_writes'] is False
            assert result['status'] == 'REVIEW_REQUIRED'
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert observed[0]['model'] == 'qwen3.8:27b'
    assert SOURCE == ''.join(json.loads(observed[0]['messages'][1]['content'])['source_lines'].values())
    assert 'tools' not in observed[0]
    assert observed[0]['stream'] is False
    assert observed[0]['format']['properties']['components']
    assert observed[0]['format']['properties']['components']['maxProperties'] == 24
    assert observed[0]['options']['num_predict'] == 3000
    assert observed[0]['format']['properties']['technologies']['maxProperties'] == 16
    assert observed[0]['format']['properties']['proposed_task']['maxLength'] == 500
    assert observed[0]['format']['properties']['assumptions']['items']['maxLength'] == 200


def test_context_overflow_is_explicit_and_never_sends_a_truncated_document():
    metadata_requests = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        reasoner.context_tokens = 100
        await reasoner.client.aclose()
        def metadata_only(request):
            if request.url.path == '/api/show':
                # Provider admission is allowed; the source itself must never
                # reach a generation request, even as a shortened fragment.
                payload = json.loads(request.content)
                assert payload == {'model': reasoner.model}
                metadata_requests.append(payload)
                return httpx.Response(200, json={'details': {'family': 'qwen35'},
                    'model_info': {'general.parameter_count': 27000000000}})
            pytest.fail('Oversize source must not be sent or truncated.')
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(metadata_only))
        try:
            with pytest.raises(ValueError, match='nicht gekürzt'):
                await reasoner.interpret_document(SOURCE, 'context-overflow.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert metadata_requests == [{'model': 'qwen3.8:27b'}]


def test_large_document_processes_every_section_and_preserves_complete_fact_union():
    from backend.nis.engineering.goal_execution.progress import sink
    source = ''.join(f'Controller (U{i:03d})\r\n' + 'Hinweis ohne zusätzliche Angaben. ' * 40 + '\r\nÄußere Quelle 😀\r\n' for i in range(70))
    observed, progress = [], []

    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()

        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
            payload = json.loads(request.content)
            observed.append(payload)
            lines = json.loads(payload['messages'][1]['content'])['source_lines']
            declarations = [line.strip() for line in lines.values() if line.startswith('Controller (')]
            value = {**interpretation(), 'components': [
                {'name': line, 'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1, 'source_quote': line}
                for line in declarations], 'technologies': [
                {'name': line.split('(')[1][:-1], 'kind': 'DEVICE_ALIAS', 'source_quote': line}
                for line in declarations], 'open_questions': []}
            return httpx.Response(200, json={'message': {'content': json.dumps(model_wire_response(value, payload))}})

        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        token = sink.set(progress.append)
        try:
            result = await reasoner.interpret_document(source, 'large-robotics.md')
            assert result['source_complete'] is True and result['canonical_writes'] is False
            assert result['approval_required'] is True and result['status'] == 'REVIEW_REQUIRED'
            assert result['source_chars'] == len(source) > 80000
            assert result['source_sha256'] == hashlib.sha256(source.encode()).hexdigest()
            assert len(result['segments']) == len(observed) > 8
            assert len(result['interpretation']['components']) == 70
            assert {t['name'] for t in result['interpretation']['technologies']} == {f'U{i:03d}' for i in range(70)}
            assert result['segments'][0]['start'] == 0 and result['segments'][-1]['end'] == len(source)
            for part, payload in zip(result['segments'], observed):
                original = source[part['start']:part['end']]
                assert part['sha256'] == hashlib.sha256(original.encode()).hexdigest()
                assert ''.join(json.loads(payload['messages'][1]['content'])['source_lines'].values()) == original
                assert len(json.dumps(payload['messages'], ensure_ascii=False).encode()) + 4096 + 1800 <= payload['options']['num_ctx']
                assert payload['format']['properties']['components']['maxProperties'] == 24
            assert all(a['end'] == b['start'] for a, b in zip(result['segments'], result['segments'][1:]))
        finally:
            sink.reset(token)
            await reasoner.client.aclose()

    asyncio.run(run())
    sections = [p['metadata'] for p in progress if p.get('metadata', {}).get('source') == 'document_intake']
    assert [p['completed'] for p in sections] == list(range(len(observed)))
    assert all(p['total'] == len(observed) for p in sections)


def test_aggregate_still_rejects_missing_late_evidence_and_invented_sources():
    data = {**interpretation(), 'components': interpretation()['components'] * 16}
    assert len(validate_document_interpretation(data, SOURCE, aggregate=True)['components']) == 64
    with pytest.raises(ValueError, match='Quellenangabe fehlt'):
        validate_document_interpretation(data, SOURCE + '\nFunktionen: Späte Endkontrolle.', aggregate=True)
    data['components'].append({'name': 'Erfunden', 'source_quote': 'Erfunden', 'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None})
    with pytest.raises(ValueError, match='Quellenzitat'):
        validate_document_interpretation(data, SOURCE, aggregate=True)


def test_document_source_limits_match_native_tool_and_reject_oversize_without_truncation():
    from backend.nis.agent.orchestration.project_intake import DOCUMENT_SOURCE_MAX_CHARS, DocumentIntakeRequest
    from backend.nis.agent.tools.services import TOOLS
    assert DocumentIntakeRequest(source='x' * DOCUMENT_SOURCE_MAX_CHARS).source.endswith('x')
    schema = TOOLS['interpret_project_document'].input_model.model_json_schema()
    assert schema['properties']['source']['maxLength'] == DOCUMENT_SOURCE_MAX_CHARS
    with pytest.raises(ValueError):
        DocumentIntakeRequest(source='x' * (DOCUMENT_SOURCE_MAX_CHARS + 1))


def test_failed_local_inference_has_no_cloud_or_deterministic_success_fallback():
    calls = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: calls.append(str(request.url)) or httpx.Response(503)))
        try:
            with pytest.raises(RuntimeError, match='Lokaler KI-Dienst'):
                await reasoner.interpret_document(SOURCE, 'requirements.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert len(calls) == 1


def test_cloud_models_behind_a_loopback_service_cannot_interpret_documents():
    calls = []
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            calls.append(str(request.url))
            return httpx.Response(200, json={'remote_host': 'https://ollama.com',
                'details': {'family': 'qwen35'}, 'model_info': {'general.parameter_count': 27000000000}})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            with pytest.raises(ValueError, match='Cloud-Modelle'):
                await reasoner.interpret_document(SOURCE, 'requirements.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert len(calls) == 1 and calls[0].endswith('/api/show')


def test_document_endpoint_requires_explicit_human_action(monkeypatch):
    from flask import Flask
    from backend.nis.agent.tools import api
    app = Flask(__name__)
    app.register_blueprint(api.agent_api, url_prefix='/agent')
    monkeypatch.setattr(api, 'execute', lambda *args, **kwargs: pytest.fail('No inference without human action'))
    assert app.test_client().post('/agent/document-intake', json={'source': SOURCE}).status_code == 403


def test_document_endpoint_accepts_large_unicode_json_and_rejects_oversize_without_leaking_slot(monkeypatch):
    from flask import Flask
    from threading import BoundedSemaphore
    from backend.nis.agent.tools import api
    from backend.nis.agent.api.tool_contract import ToolResult
    from backend.nis.agent.orchestration.project_intake import DOCUMENT_REQUEST_MAX_BYTES
    app = Flask(__name__)
    app.register_blueprint(api.agent_api, url_prefix='/agent')
    monkeypatch.setattr(api, '_slots', BoundedSemaphore(1))
    observed = []
    monkeypatch.setattr(api, 'execute', lambda authority, name, permission, arguments, handler:
                        observed.append(arguments) or ToolResult(data={'source_chars': len(arguments['source'])}))
    client = app.test_client()
    client.set_cookie(api.COOKIE, 'review-token')
    headers = {'X-Human-Review': 'confirmed', 'X-Review-CSRF': 'review-token', 'X-Project-ID': 'test-large-source'}
    assert client.post('/agent/document-intake', data=' ' * (DOCUMENT_REQUEST_MAX_BYTES + 1),
                       content_type='application/json', headers=headers).status_code == 413
    source = '😀' * 100000
    body = json.dumps({'source': source})
    assert len(body) > 512 * 1024
    response = client.post('/agent/document-intake', data=body, content_type='application/json', headers=headers)
    assert response.status_code == 200
    assert observed == [{'source': source}]
    assert response.json['data']['source_chars'] == 100000
    assert api._slots.acquire(blocking=False)
    api._slots.release()


def test_document_stream_reports_progress_and_preserves_failed_tool_result(monkeypatch):
    from flask import Flask
    from backend.nis.agent.tools import api
    from backend.nis.agent.api.tool_contract import ToolResult, ToolStatus, Permission
    app = Flask(__name__)
    app.register_blueprint(api.agent_api, url_prefix='/agent')
    observed = []
    def execute(authority, name, permission, arguments, handler):
        observed.append((authority, name, permission, arguments))
        authority.progress_callback({'type': 'PROGRESS', 'text': 'Abschnitt 2 von 4'})
        return ToolResult(success=False, status=ToolStatus.INVALID_INPUT, findings=[{'message': 'Quellenzitat fehlt.'}])
    monkeypatch.setattr(api, 'execute', execute)
    client = app.test_client()
    client.set_cookie(api.COOKIE, 'review-token')
    response = client.post('/agent/document-intake', json={'source': SOURCE}, headers={
        'Accept': 'application/x-ndjson', 'X-Human-Review': 'confirmed', 'X-Review-CSRF': 'review-token',
        'X-Project-ID': 'test-native-document'}, buffered=True)
    events = [json.loads(line) for line in response.text.splitlines()]
    assert response.mimetype == 'application/x-ndjson'
    assert any(event.get('text') == 'Abschnitt 2 von 4' for event in events)
    assert events[-1]['type'] == 'RESULT' and events[-1]['result']['success'] is False
    assert observed[0][0].project_id == 'test-native-document'
    assert observed[0][1:3] == ('interpret_project_document', Permission.GENERATE_PROPOSAL)
    assert api._slots.acquire(blocking=False)
    api._slots.release()


def test_mcp_and_http_share_the_registered_native_document_tool():
    from backend.nis.agent.tools.services import TOOLS
    from backend.nis.agent.orchestration.project_intake import interpret_project_document
    from backend.nis.agent.orchestration.tool_selection import select_tools
    assert TOOLS['interpret_project_document'].handler is interpret_project_document
    selected = select_tools('Prüfe diese Dokumentdatei und schlage einen Entwurf vor.', [
        {'name': name} for name in TOOLS])
    assert any(tool['name'] == 'interpret_project_document' for tool in selected)


def test_native_document_mcp_budget_covers_local_sections_without_extending_other_tools(monkeypatch):
    from types import SimpleNamespace
    from backend.nis.agent.api.mcp_client import EngineeringMCPClient
    from backend.nis.agent.api.tool_contract import ToolResult
    monkeypatch.setenv('LOCAL_AI_TIMEOUT_SECONDS', '600')
    observed = []
    class Transport:
        async def call_tool(self, name, arguments, **options):
            observed.append((name, options))
            return SimpleNamespace(structured_content=ToolResult(data={}).model_dump(mode='json'))
    async def run():
        client = object.__new__(EngineeringMCPClient)
        client.client = Transport()
        assert (await client.call('interpret_project_document', {'source': SOURCE})).success
        assert (await client.call('calculate_message_size', {'payload_bytes': 1})).success
    asyncio.run(run())
    assert observed == [('interpret_project_document', {'read_timeout_seconds': 9600}), ('calculate_message_size', {})]



@pytest.mark.parametrize('statement', [
    'Sensor- und Aktorfehler erkennen und behandeln.',
    'Das System verarbeitet kontinuierlich Sensordaten und steuert Aktuatoren.',
    'Der Gebäuderegler überwacht die Sensoren und steuert Aktoren.',
    'The robot processes sensor readings and controls actuators.',
])
def test_action_statements_do_not_declare_installed_device_categories(statement):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(statement) == {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}


def test_numbered_architecture_headings_do_not_become_controller_inventory():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references('2. Domain-Controller-Design\nController (PDC)'))
    assert len(units) == 1
    assert units[0]['policy'] == {'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1}


def test_normative_list_scope_preserves_unnumbered_requirements_across_windows():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    prefix = '5. Anforderungen\nDas System muss\n'
    source = '\nEnergieversorgung für alle Subsysteme sicherstellen.\nSystemzustände überwachen und protokollieren.\n6. Hardware\nRaumcontroller'
    units = document_component_sources(document_source_references(source), scope_prefix=prefix)
    requirements = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'REQUIREMENT']
    assert requirements and all(unit['required'] for unit in requirements)
    assert all(any(line in unit['text'] for unit in requirements) for line in source.splitlines()[1:3])
    assert units[-1]['policy']['kind'] == 'CATEGORY'
    assert units[-1]['policy']['role'] == 'CONTROLLER'


def test_standalone_normative_lead_ends_at_a_new_hardware_section():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references('Das System muss\nSystemzustände überwachen.\n2. Hardware\nRaumcontroller'))
    assert units[0]['policy']['kind'] == 'REQUIREMENT'
    assert units[-1]['policy'] == {'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None}


@pytest.mark.parametrize('statement', [
    'NIS soll die Sensoren und Aktoren mit dem Controller fachlich verbinden.',
    'Der Gebäuderegler soll Sensordaten auswerten.',
    'Die Controller sollen die Aktoren steuern.',
    'The robot should process sensor data and control actuators.',
])
def test_soft_normative_statements_are_requirements_not_additional_hardware(statement):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(statement) == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}


@pytest.mark.parametrize('lead', ['Das System soll', 'The system should'])
def test_soft_normative_list_lead_preserves_scoped_clauses(lead):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references(f'{lead}\nSensoren überwachen.\n2. Hardware\nRaumcontroller'))
    assert units[0]['policy']['kind'] == 'REQUIREMENT'
    assert units[-1]['policy']['kind'] == 'CATEGORY'


def test_functional_partner_aliases_and_direct_sensor_links_are_not_false_protocols():
    from backend.nis.agent.orchestration.project_intake import document_declared_unknown_transports, document_source_references
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    source = 'Chassis Controller (CDC)\nSchnittstellen:\nCDC (Lenk-/Bremsanforderungen)\nDirekte Sensorlinks (GMSL, FPD-Link, GigE)\nEthernet möglich'
    unknown = document_declared_unknown_transports(document_source_references(source), DEFAULT_TECHNOLOGY_REGISTRY.profiles())
    assert set(unknown) == {'GMSL', 'FPD-Link', 'GigE'}


def test_unicode_transport_spellings_keep_one_registry_identity_and_both_source_facts():
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    from backend.nis.agent.orchestration.project_intake import compose_document_proposal
    assert {DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(name) for name in ['CAN-FD', 'CAN‑FD', 'can_fd']} == {'can_fd'}
    parts = [{'components': [], 'technologies': [{'name': name, 'kind': 'TRANSPORT', 'source_quote': name}]} for name in ['CAN‑FD', 'can_fd']]
    technologies = compose_document_proposal(parts)['technologies']
    assert len({DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(item['name']) for item in technologies}) == 1
    assert {item['source_quote'] for item in technologies} == {'CAN‑FD', 'can_fd'}
    reverse = compose_document_proposal(list(reversed(parts)))['technologies']
    assert {item['source_quote'] for item in reverse} == {'CAN‑FD', 'can_fd'}
    assert len(compose_document_proposal([*parts, parts[0]])['technologies']) == 2


def test_robotics_markdown_preserves_all_ten_function_scopes_and_110_requirements_without_test_hardware():
    import re
    from pathlib import Path
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    fixture = Path(__file__).resolve().parents[2] / 'frontend/e2e/fixtures/document-intake-industrial-robotics.md'
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == '8fc201a55e8b0afeb7b708ac70abd0c72a7b25eb17d90fceca71d80a291f3cef'
    source = fixture.read_text(encoding='utf-8')
    units = document_component_sources(document_source_references(source))
    assert all(unit['text'] in source for unit in units)
    assert not any('TC-' in unit['text'] or unit['text'].startswith('|') for unit in units)
    functions = [unit for unit in units if unit['source_context'][-1:] == ['4. Funktionsbeschreibung']]
    assert len(functions) > 60
    assert len({unit['source_quote'] for unit in functions}) == 10
    assert all(unit['text'] in unit['source_quote'] for unit in functions)
    assert all(unit['policy'] == {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None} and unit['required'] for unit in functions)
    requirement_ids = set(re.findall(r'REQ-\d{3}-[A-Z]+-\d{3}', '\n'.join(unit['text'] for unit in units if unit['policy'] and unit['policy']['kind'] == 'REQUIREMENT')))
    assert requirement_ids == set(re.findall(r'REQ-\d{3}-[A-Z]+-\d{3}', source))
    assert len(requirement_ids) == 110
    names = [unit['text'] for unit in units]
    assert 'Teach Pendant' in names and 'Endeffektor' in names
    encoders = [unit for unit in units if unit['text'] == 'Encoder']
    assert len(encoders) >= 2 and len({tuple(unit['source_context']) for unit in encoders}) == len(encoders)


def test_markdown_test_sections_override_hardware_words_and_normative_language_across_windows():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    prefix = '# Building\n## Verification and test cases\n'
    source = '- TC-BLD-01: Sensor drift must be detected.\n## Architecture\nRoomcontroller\n## Functions\nSensor fault handling\n## Requirements\nREQ-BLD-01: The room controller shall report faults.'
    units = document_component_sources(document_source_references(source), scope_prefix=prefix)
    assert not any('TC-BLD' in unit['text'] for unit in units)
    assert [unit['policy']['kind'] for unit in units] == ['CATEGORY', 'FUNCTION', 'REQUIREMENT']
    assert units[1]['source_context'] == ['Building', 'Functions']


@pytest.mark.parametrize('section', ['Safety', 'Security', 'Sicherheit', 'Systemkontext', 'Operating modes'])
def test_explicit_safety_and_context_requirements_survive_without_fault_scenario_hardware(section):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = f'# {section}\nREQ-SAFE-01: Das System MUSS Sensorausfälle erkennen.\n'
    units = document_component_sources(document_source_references(source))
    assert len(units) == 1
    assert units[0]['policy'] == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    assert units[0]['text'] == 'REQ-SAFE-01: Das System MUSS Sensorausfälle erkennen.'
    assert units[0]['source_context'] == [section]


def test_a_safety_plc_in_architecture_is_a_controller_and_not_a_safety_section():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references('# Robot\n## Architecture\nSafety-PLC\n'))
    assert len(units) == 1
    assert units[0]['policy'] == {'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None}


def _reviewed_room_document():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references
    source = '# Building\n## Architecture\nRaumcontroller\n## Functions\nRaumtemperatur regeln.\n## Requirements\nREQ-BLD-01: The room controller shall report faults.'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    facts = resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units], 'technologies': []}, rows)['components']
    envelope = {'source_sha256': hashlib.sha256(source.encode()).hexdigest(), 'source_chars': len(source),
                'source_name': 'building.md', 'source_text': source, 'facts': facts, 'technologies': [], 'questions': [], 'answers': []}
    return source, envelope


def test_reviewed_document_handoff_retains_every_typed_fact_in_proposal_source_evidence():
    from backend.nis.agent.orchestration.project_intake import reviewed_document_evidence
    source, envelope = _reviewed_room_document()
    evidence = reviewed_document_evidence(source + '\n- Dokument-Geräte: ' + json.dumps(envelope))
    assert evidence['components'] == envelope['facts']
    assert {fact['kind'] for fact in evidence['components']} == {'CATEGORY', 'FUNCTION', 'REQUIREMENT'}
    assert evidence['source_sha256'] == envelope['source_sha256']
    assert evidence['canonical_writes'] is False and evidence['approval_required'] is True


@pytest.mark.parametrize('change', ['hash', 'omit_requirement', 'context', 'hardware_function'])
def test_reviewed_document_handoff_rejects_changed_source_incomplete_facts_and_wrong_context(change):
    from backend.nis.agent.orchestration.project_intake import reviewed_document_evidence
    source, envelope = _reviewed_room_document()
    if change == 'hash':
        envelope['source_sha256'] = '0' * 64
    elif change == 'omit_requirement':
        envelope['facts'] = [fact for fact in envelope['facts'] if fact['kind'] != 'REQUIREMENT']
    elif change == 'context':
        envelope['facts'][0]['source_context'] = ['An unrelated building']
    else:
        envelope['facts'][1].update(kind='CATEGORY', role='CONTROLLER')
    with pytest.raises(ValueError):
        reviewed_document_evidence(source + '\n- Dokument-Geräte: ' + json.dumps(envelope))


def test_same_component_name_in_different_source_contexts_is_not_deduplicated():
    from backend.nis.agent.orchestration.project_intake import compose_document_proposal
    component = {'name': 'Encoder', 'kind': 'CATEGORY', 'role': 'SENSOR', 'quantity': None, 'source_quote': 'Encoder'}
    parts = [{'components': [{**component, 'source_context': ['Robot A', 'Architecture']}], 'technologies': []},
             {'components': [{**component, 'source_context': ['Robot B', 'Architecture']}], 'technologies': []}]
    assert len(compose_document_proposal(parts)['components']) == 2


def test_markdown_context_validation_survives_different_normative_grouping_at_window_boundaries():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references, compose_document_proposal
    lines = ['# Building\n', '## Requirements\n', *[f'REQ-BLD-{index:03d}: The controller shall retain this original requirement and its complete source text.\n' for index in range(12)]]
    source = ''.join(lines)
    first = ''.join(lines[:5])
    pieces = [first, source[len(first):]]
    parts, prefix = [], ''
    for piece in pieces:
        rows = document_source_references(piece)
        units = document_component_sources(rows, scope_prefix=prefix)
        parts.append(resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units], 'technologies': []}, rows, scope_prefix=prefix))
        prefix += piece
    combined = compose_document_proposal(parts)
    accepted = validate_document_interpretation(combined, source, aggregate=True)
    assert all(fact['source_context'] == ['Building', 'Requirements'] for fact in accepted['components'])
    assert all(f'REQ-BLD-{index:03d}' in '\n'.join(fact['source_quote'] for fact in accepted['components']) for index in range(12))



def test_numeric_plain_text_profiles_preserve_equal_hardware_and_function_facts():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references, compose_document_proposal
    source = '1. Anlage Nord\n1.1 Architektur\nController: SPS\n1.2 Funktionen\nRegelung\n2. Anlage Süd\n2.1 Architektur\nController: SPS\n2.2 Funktionen\nRegelung\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    facts = resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units], 'technologies': []}, rows)['components']
    assert [fact['source_context'] for fact in facts] == [
        ['1. Anlage Nord', '1.1 Architektur'], ['1. Anlage Nord', '1.2 Funktionen'],
        ['2. Anlage Süd', '2.1 Architektur'], ['2. Anlage Süd', '2.2 Funktionen']]
    combined = compose_document_proposal([{'components': [fact], 'technologies': []} for fact in facts])
    assert len(combined['components']) == 4
    assert len(validate_document_interpretation(combined, source, aggregate=True)['components']) == 4


def test_numeric_context_covers_declaring_heading_and_survives_window_prefix():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references
    source = '1. Architektur\n1.1 Hauptrechner\n1.1.1 Aufgaben\nBahnplanung\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    facts = resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units], 'technologies': []}, rows)['components']
    data = {**interpretation(), 'components': facts, 'technologies': []}
    assert validate_document_interpretation(data, source)['components'] == facts
    prefix = '1. Anlage Nord\n1.1 Architektur\n'
    unit = document_component_sources(document_source_references('Controller: SPS\n'), scope_prefix=prefix)[0]
    assert unit['source_context'] == ['1. Anlage Nord', '1.1 Architektur']


def test_missing_numeric_context_is_derived_only_for_an_unambiguous_literal_quote():
    data = {**interpretation(), 'components': [{'name': 'SPS', 'source_quote': 'Controller: SPS', 'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None}], 'technologies': []}
    source = '1. Anlage Nord\n1.1 Architektur\nController: SPS\n'
    result = validate_document_interpretation(data, source)
    assert result['components'][0]['source_context'] == ['1. Anlage Nord', '1.1 Architektur']
    with pytest.raises(ValueError, match='Abschnittskontext'):
        validate_document_interpretation(data, source + '2. Anlage Süd\n2.1 Architektur\nController: SPS\n')


def test_explicit_hardware_quantity_line_does_not_replace_the_numeric_profile_context():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '1. Anlage Nord\n1.1 Architektur\n3 Sensoren\n'
    units = document_component_sources(document_source_references(source))
    assert units[0]['source_context'] == ['1. Anlage Nord', '1.1 Architektur']
    assert units[0]['policy']['quantity'] == 3


@pytest.mark.parametrize('label', ['Fleet Manager', 'MES', 'Historian', 'Datenbank', 'Traceability', 'Alarmmanagement', 'Lagerverwaltung', 'Safety Zones'])
def test_logical_architecture_service_does_not_assert_a_hardware_quantity(label):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy(label) == {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
    assert document_component_policy(label + '-Server')['role'] == 'CONTROLLER'


def test_combined_assurance_chapter_preserves_complete_requirements_across_windows():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    prefix = '# Robot\n## 8. Safety, Security, Qualität und Betrieb\n'
    paragraph = 'Die Sicherheits- und Betriebsargumentation behandelt Sensorblindheit und DCS/SIS-Ausfall.'
    units = document_component_sources(document_source_references(paragraph + '\n## 9. Architektur\nSafety PLC'), scope_prefix=prefix)
    assert units[0]['text'] == paragraph
    assert units[0]['policy'] == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    assert units[1]['policy']['role'] == 'CONTROLLER'


def test_function_atoms_share_full_literal_list_citation_but_cannot_cover_one_another():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references
    source = '# Robot\n## Funktionen\n- Bahnplanung, Kraftregelung, Power and Force Limiting, Tool Change und Diagnose..'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    assert [unit['text'] for unit in units] == ['Bahnplanung', 'Kraftregelung', 'Power and Force Limiting', 'Tool Change', 'Diagnose']
    facts = resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units], 'technologies': []}, rows)['components']
    assert [fact['name'] for fact in facts] == [unit['text'] for unit in units]
    assert len({fact['source_quote'] for fact in facts}) == 1
    data = {**interpretation(), 'components': facts, 'technologies': []}
    assert len(validate_document_interpretation(data, source)['components']) == 5
    data['components'] = facts[:-1]
    with pytest.raises(ValueError, match='Quellenangabe fehlt'):
        validate_document_interpretation(data, source)


def test_test_only_bus_mentions_are_not_project_transport_evidence():
    from backend.nis.agent.orchestration.project_intake import document_transport_candidates, document_output_schema, DocumentInterpretation
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    profiles = DEFAULT_TECHNOLOGY_REGISTRY.profiles()
    prefix = '# Robot\n## Verifikation und Testfälle\n'
    text = '- TC-057-06: WLAN-Roamingfehler.\n'
    assert document_transport_candidates(text, profiles, scope_prefix=prefix) == []
    schema = document_output_schema(text, DocumentInterpretation.model_json_schema(), scope_prefix=prefix)
    assert schema['properties']['technologies']['maxItems'] == 0
    full = '# Robot\n## Schnittstellen\nWLAN\n## Verifikation und Testfälle\n' + text
    assert [p['id'] for p in document_transport_candidates(full, profiles)] == ['wifi']


def test_unclassified_architecture_role_remains_other_in_the_model_grammar():
    from backend.nis.agent.orchestration.project_intake import document_output_schema, DocumentInterpretation
    schema = document_output_schema('# Robot\n## Architecture\nOptik', DocumentInterpretation.model_json_schema())
    branches = schema['$defs']['DocumentComponent']['oneOf']
    assert branches[0]['properties']['role']['enum'] == ['OTHER']
    assert 'INSTANCE' not in branches[0]['properties']['kind']['enum']


def test_mixed_plc_robot_cells_do_not_assert_a_single_controller_role():
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy('PLC-/Robotikzellen') == {'kind': 'CATEGORY', 'role': 'OTHER', 'quantity': None}


def test_composite_cell_match_is_bounded_for_long_non_cell_declarations():
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy('Unspecified mechanism with ' + 'long ' * 100 + 'description') is None
    assert document_component_policy('Manuelle Steuerung des Arms')['role'] == 'CONTROLLER'


def test_test_only_controller_declarations_never_create_alias_or_installed_hardware_obligations():
    source = '# Robot\n## Verification\nTC-R-01: Controller (ABC) fails.\n'
    data = {**interpretation(), 'components': [], 'technologies': []}
    assert validate_document_interpretation(data, source)['components'] == []
    data['components'] = [{'name': 'Controller (ABC)', 'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1,
                           'source_quote': 'TC-R-01: Controller (ABC) fails.'}]
    with pytest.raises(ValueError, match='Test-/Indexzitat'):
        validate_document_interpretation(data, source)


def test_separate_controller_responsibility_rows_keep_distinct_identity_and_exclude_platform_interfaces():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references
    source = '2.3 ADAS Domain Controller (ADC)\nAufgaben:\nSensorfusion (Radar, Kamera)\n\nPerception (Objekte, Spuren)\n\nPlanning (Trajektorien, Manöver)\nVehicle Control (Längs-/Querführung)\nPlattform:\nAUTOSAR Adaptive\nPOSIX-OS\nHochleistungs-SoC\nSchnittstellen:\nEthernet\nDirekte Sensorlinks (GMSL, GigE)\nAnforderungen:\nREQ-ADC-01: ADC MUSS alle Quellen erhalten.'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    functions = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'FUNCTION']
    assert [unit['text'] for unit in functions] == ['Sensorfusion (Radar, Kamera)', 'Perception (Objekte, Spuren)', 'Planning (Trajektorien, Manöver)', 'Vehicle Control (Längs-/Querführung)']
    assert len({unit['source_ref'] for unit in functions}) == 4
    assert all(unit['required'] and 'source_rows' not in unit for unit in functions)
    facts = resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units if unit['required']], 'technologies': []}, rows)['components']
    assert len([fact for fact in facts if fact['kind'] == 'FUNCTION']) == 4
    assert all('AUTOSAR' not in fact['source_quote'] and 'Schnittstellen:' not in fact['source_quote'] for fact in facts)
    assert any(fact['kind'] == 'REQUIREMENT' and 'REQ-ADC-01' in fact['source_quote'] for fact in facts)


def test_plain_interface_and_platform_scopes_end_at_explicit_function_or_hardware_captions():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = 'Schnittstellen:\nCAN\nFunktionen:\nPlanung\nPlattform:\nAUTOSAR Adaptive\nSensorik (Kamera, Radar)\nAufgaben:\nDiagnose'
    units = document_component_sources(document_source_references(source))
    assert [unit['text'] for unit in units] == ['Planung', 'Sensorik (Kamera, Radar)', 'Diagnose']
    assert [unit['policy']['kind'] for unit in units] == ['FUNCTION', 'CATEGORY', 'FUNCTION']
    assert all(unit['required'] for unit in units)


@pytest.mark.parametrize('caption', [
    'Mechanische, elektrische und E/E-Architektur', 'Physical and logical Architecture',
    'Kernfunktionen', 'Core functions', 'Regulatorische Anforderungen', 'Regulatory Requirements',
    'Schnittstellen und Datenobjekte', 'Safety, SOTIF, KI-Sicherheit, Cybersecurity und Compliance',
])
def test_shared_semantic_chapters_preserve_named_independent_systems(caption):
    from backend.nis.agent.orchestration.project_intake import document_system_scope
    assert document_system_scope(['Facility North', '8. ' + caption]) == ['Facility North']
    assert document_system_scope(['Facility South', '8. ' + caption]) == ['Facility South']
    assert document_system_scope(['Safety PLC']) == ['Safety PLC']
    assert document_system_scope(['Physical Inspection System']) == ['Physical Inspection System']


@pytest.mark.parametrize('caption', ['Kernfunktionen', 'Core functions'])
def test_all_core_function_bullets_remain_required_and_source_bound(caption):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, resolve_document_references
    source = '# Warehouse\n## ' + caption + '\n- Material Flow\n- Recovery\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    assert [(unit['text'], unit['required'], unit['policy']['kind']) for unit in units] == [
        ('- Material Flow', True, 'FUNCTION'), ('- Recovery', True, 'FUNCTION')]
    facts = resolve_document_references({'components': [{'source_ref': unit['source_ref'], **unit['policy']} for unit in units], 'technologies': []}, rows)['components']
    data = {**interpretation(), 'components': facts, 'technologies': []}
    assert len(validate_document_interpretation(data, source)['components']) == 2
    data['components'] = facts[:1]
    with pytest.raises(ValueError, match='Quellenangabe fehlt'):
        validate_document_interpretation(data, source)


def test_architecture_modeling_instruction_is_not_split_into_installed_hardware():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    paragraph = 'Die Architektur wird mindestens in Träger, Sensoren, Steuergeräte zerlegt. Für jeden Pfad werden Quelle, Senke und Eigentümer geführt.'
    units = document_component_sources(document_source_references('# Facility\n## Architektur\n' + paragraph))
    assert len(units) == 1
    assert units[0]['text'] == paragraph
    assert units[0]['policy'] == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    assert units[0]['required']


@pytest.mark.parametrize('sentence', [
    'The architecture is composed of 2 controllers and 3 sensors',
    'Die Architektur wird aus zwei Controllern und drei Sensoren gebildet',
])
def test_descriptive_architecture_quantities_are_not_modeling_requirements(sentence):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references(sentence))
    assert [(unit['policy']['kind'], unit['policy']['role'], unit['policy']['quantity']) for unit in units] == [
        ('INSTANCE', 'CONTROLLER', 2), ('INSTANCE', 'SENSOR', 3)]
    assert all(unit['text'] in sentence and unit['required'] for unit in units)


@pytest.mark.parametrize('caption', ['Regulatorische Anforderungen', 'Regulatory Requirements'])
def test_standard_references_stay_required_across_document_windows(caption):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references, document_system_scope
    prefix = '# Device\n## 7. ' + caption + '\n### 7.2 ISO-Normen\n'
    units = document_component_sources(document_source_references('ISO 24089 Software-Updates\n'), scope_prefix=prefix)
    assert len(units) == 1
    assert units[0]['policy'] == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    assert units[0]['required']
    assert document_system_scope(units[0]['source_context']) == ['Device']


def test_function_tables_keep_literal_rows_and_never_override_normative_evidence():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '# Facility\n## Capabilities\n| Function group | Description |\n|---|---|\n| Stop | Operator command and HMI feedback. |\n| Recovery | Controller shall reset actuators. |\n'
    units = document_component_sources(document_source_references(source))
    assert [(unit['text'], unit['policy']['kind'], unit['required']) for unit in units] == [
        ('| Stop | Operator command and HMI feedback. |', 'FUNCTION', True),
        ('| Recovery | Controller shall reset actuators. |', 'REQUIREMENT', True)]
    assert all(unit['policy']['role'] == 'OTHER' and unit['policy']['quantity'] is None for unit in units)


def test_untyped_architecture_terms_leave_qwen_a_bounded_choice_without_inventing_hardware():
    from copy import deepcopy
    from backend.nis.agent.orchestration.project_intake import (
        document_component_sources, document_source_references, document_output_schema,
        document_model_output_schema, resolve_document_references, DocumentInterpretation,
    )
    source = '# Plant\n## Architecture\nSituation Assessment, Optik\nController: SPS\n2 Sensoren\nFunktion: Regelung\nREQ-N-1: Das System muss die Quelle erhalten.\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    untyped = [unit for unit in units if unit['policy'] is None]
    assert [unit['text'] for unit in untyped] == ['Situation Assessment', 'Optik']
    assert all(unit['required'] for unit in untyped)
    grammar = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    for unit in untyped:
        claim = grammar['properties']['components']['properties'][unit['source_ref']]['properties']
        assert claim['kind']['enum'] == ['CATEGORY', 'FUNCTION']
        assert claim['role']['enum'] == ['OTHER']
        assert claim['quantity']['type'] == 'null'
    choices = {'Situation Assessment': 'FUNCTION', 'Optik': 'CATEGORY'}
    wire = {'components': {unit['source_ref']: unit['policy'] or {
        'kind': choices[unit['text']], 'role': 'OTHER', 'quantity': None} for unit in units}, 'technologies': []}
    facts = resolve_document_references(wire, rows, model_schema=grammar)['components']
    value = {**interpretation(), 'components': facts, 'technologies': []}
    accepted = validate_document_interpretation(value, source)['components']
    assert [(fact['kind'], fact['role'], fact['quantity']) for fact in accepted] == [
        ('FUNCTION', 'OTHER', None), ('CATEGORY', 'OTHER', None),
        ('CATEGORY', 'CONTROLLER', None), ('INSTANCE', 'SENSOR', 2),
        ('FUNCTION', 'OTHER', None), ('REQUIREMENT', 'OTHER', None)]
    missing = deepcopy(value)
    missing['components'] = facts[1:]
    with pytest.raises(ValueError, match='Quellenangabe fehlt'):
        validate_document_interpretation(missing, source)
    invented = deepcopy(value)
    invented['components'][0].update(kind='INSTANCE', quantity=1)
    with pytest.raises(ValueError):
        validate_document_interpretation(invented, source)


@pytest.mark.parametrize('markdown', [False, True])
def test_normative_groups_never_inherit_a_neighboring_subchapter_context(markdown):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    heading = lambda level, text: ('#' * level + ' ' if markdown else '') + text + '\r\n'
    source = (heading(1, 'Example facility') if markdown else '') + heading(2, '7. Regulatory Requirements')
    source += heading(3, '7.1 Machinery standards') + 'EN 60204 Machinery safety\r\n\r\n'
    source += heading(3, '7.2 Update standards') + 'ISO 24089 Software updates\r\n\r\nISO 21434 Cybersecurity\r\n'
    units = document_component_sources(document_source_references(source))
    machinery = next(unit for unit in units if 'EN 60204 Machinery safety' in unit['text'])
    updates = next(unit for unit in units if 'ISO 24089 Software updates' in unit['text'])
    assert machinery is not updates
    assert machinery['source_context'][-1] == '7.1 Machinery standards'
    assert updates['source_context'][-1] == '7.2 Update standards'
    assert 'ISO 24089' not in machinery['text'] and 'EN 60204' not in updates['text']
    assert machinery['required'] and updates['required']


@pytest.mark.parametrize('boundary', ['7.2 Update standards', 'ISO 24089 Software updates'])
def test_normative_window_results_compose_without_reassigning_subchapter_provenance(boundary):
    from copy import deepcopy
    from backend.nis.agent.orchestration.project_intake import (
        document_component_sources, document_source_references, resolve_document_references,
        compose_document_proposal,
    )
    source = ('7. Regulatory Requirements\r\n7.1 Machinery standards\r\n'
              'EN 60204 Machinery safety\r\n\r\n7.2 Update standards\r\n'
              'ISO 24089 Software updates\r\n\r\nISO 21434 Cybersecurity\r\n')
    cut = source.index(boundary)
    parts = []
    for start, stop in [(0, cut), (cut, len(source))]:
        text, prefix = source[start:stop], source[:start]
        rows = document_source_references(text)
        units = document_component_sources(rows, scope_prefix=prefix)
        facts = resolve_document_references({'components': [
            {'source_ref': unit['source_ref'], **unit['policy']} for unit in units if unit['required']
        ], 'technologies': []}, rows, scope_prefix=prefix)['components']
        part = {'summary': 'Literal standards in their original subchapters.', 'components': facts,
                'technologies': [], 'proposed_task': 'Review the complete requirements without claiming qualification.',
                'assumptions': [], 'open_questions': []}
        parts.append(validate_document_interpretation(part, text, scope_prefix=prefix))
    proposal = compose_document_proposal(parts)
    accepted = validate_document_interpretation(proposal, source, aggregate=True)
    updates = next(fact for fact in accepted['components'] if 'ISO 24089' in fact['source_quote'])
    assert updates['source_context'][-1] == '7.2 Update standards'
    assert all(line in '\n'.join(fact['source_quote'] for fact in accepted['components']) for line in [
        'EN 60204 Machinery safety', 'ISO 24089 Software updates', 'ISO 21434 Cybersecurity'])
    wrong_context = deepcopy(proposal)
    next(fact for fact in wrong_context['components'] if 'ISO 24089' in fact['source_quote'])['source_context'] = [
        '7. Regulatory Requirements', '7.1 Machinery standards']
    with pytest.raises(ValueError, match='Abschnittskontext|Quellenangabe fehlt'):
        validate_document_interpretation(wrong_context, source, aggregate=True)


@pytest.mark.parametrize('source_kind', ['independent_optional_lines', 'complete_preserved_example'])
def test_document_decoder_cardinality_is_bounded_even_if_provider_ignores_max_properties(source_kind, monkeypatch):
    from pathlib import Path
    monkeypatch.setenv('LOCAL_AI_MODEL', 'llama3.1:8b')
    source = ('\n'.join(f'Sensor: Messfuehler{i:02d}' for i in range(23))
              + '\nBeobachtung: Zusatz A\nBeobachtung: Zusatz B\n')
    if source_kind == 'complete_preserved_example':
        raw = (Path(__file__).resolve().parents[2] / 'frontend/e2e/fixtures/document-preview-example.txt').read_bytes()
        assert hashlib.sha256(raw).hexdigest() == '32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60'
        source = raw.decode('utf-8')
    observed = []
    class PayloadCaptured(Exception):
        pass
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'llama', 'format': 'gguf'},
                    'model_info': {'general.parameter_count': 8030261312}, 'capabilities': ['completion', 'tools']})
            payload = json.loads(request.content)
            observed.append(payload)
            components = payload['format']['properties']['components']
            assert len(components['properties']) <= components['maxProperties'] == 24
            # Choosing every permitted key cannot overflow, even when a provider
            # does not enforce the maxProperties keyword itself.
            assert len(dict.fromkeys(components['properties'])) <= 24
            raise PayloadCaptured()
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            with pytest.raises(PayloadCaptured):
                await reasoner.interpret_document(source, 'bounded-complete-source.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    payload, = observed
    fragment = ''.join(json.loads(payload['messages'][1]['content'])['source_lines'].values())
    assert fragment and source.startswith(fragment) and len(fragment) < len(source)
    assert payload['model'] == 'llama3.1:8b'
    assert payload['options']['num_predict'] == 3000
    assert payload['options']['num_ctx'] == 16384
    assert payload['format']['properties']['technologies']['maxProperties'] == 16


def test_terminal_invalid_document_answer_has_local_raw_response_and_hash_diagnostic(caplog, monkeypatch):
    monkeypatch.setenv('LOCAL_AI_MODEL', 'llama3.1:8b')
    invalid = json.dumps({'components': {'NO_SUCH_SOURCE': {'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1}},
                          'technologies': {}, 'summary': 'Untrusted counterprobe', 'proposed_task': 'Do not adopt',
                          'assumptions': [], 'open_questions': []})
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'llama', 'format': 'gguf'},
                    'model_info': {'general.parameter_count': 8030261312}, 'capabilities': ['completion', 'tools']})
            return httpx.Response(200, json={'message': {'content': invalid}, 'done_reason': 'stop',
                                           'eval_count': 73, 'prompt_eval_count': 121})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            with pytest.raises(ValueError, match='nicht quellenkonform'):
                await reasoner.interpret_document(SOURCE, 'invalid-counterprobe.txt')
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    diagnostics = [row.message for row in caplog.records if row.message.startswith('Native document validation failed: ')]
    assert len(diagnostics) == 1
    diagnostic = json.loads(diagnostics[0].split(': ', 1)[1])
    assert diagnostic['response'] == invalid
    assert diagnostic['response_sha256'] == hashlib.sha256(invalid.encode()).hexdigest()
    assert diagnostic['model'] == 'llama3.1:8b' and diagnostic['attempt'] == 2 and diagnostic['segment'] == 1
    assert diagnostic['done_reason'] == 'stop' and diagnostic['eval_count'] == 73


@pytest.mark.parametrize('source', [
    '## Gateway\nAufgaben:\n- Messages weiterleiten,\n- Signale weiterleiten;\n- Last auswerten.\n',
    '## Verarbeitung\nFunktionen:\n- , Messwerte auswerten,, Status erzeugen;\n',
    'Architektur: Sensor, , Aktor;; Gateway\n',
])
def test_empty_list_delimiters_never_become_private_source_references(source):
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_component_sources, document_source_references,
        document_output_schema, document_model_output_schema, resolve_document_references,
    )
    rows = document_source_references(source)
    units = document_component_sources(rows)
    assert units and all(unit['text'].strip() for unit in units)
    assert all(unit['text'].strip() not in {'-', '*'} for unit in units)
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    keys = schema['properties']['components']['properties']
    projected = resolve_document_references({'components': {key: {} for key in keys}, 'technologies': {}}, rows, model_schema=schema)
    assert projected['components']
    assert all(item['name'].strip() and item['source_quote'].strip() and item['source_quote'] in source
               for item in projected['components'])
    assert ''.join(row['text'] for row in rows) == source


def test_complete_preserved_source_every_permitted_key_projects_and_keeps_all_sections(monkeypatch):
    from pathlib import Path
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    monkeypatch.setenv('LOCAL_AI_MODEL', 'llama3.1:8b')
    raw = (Path(__file__).resolve().parents[2] / 'frontend/e2e/fixtures/document-preview-example.txt').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60'
    source = raw.decode('utf-8')
    observed, fragments = [], []
    position, last_start = 0, 0
    async def run():
        reasoner = LocalEngineeringReasoner()
        await reasoner.client.aclose()
        def transport(request):
            nonlocal position, last_start
            if request.url.path == '/api/show':
                return httpx.Response(200, json={'details': {'family': 'llama', 'format': 'gguf'},
                    'model_info': {'general.parameter_count': 8030261312}, 'capabilities': ['completion', 'tools']})
            payload = json.loads(request.content)
            data = json.loads(payload['messages'][1]['content'])
            fragment = ''.join(data['source_lines'].values())
            if 'validation_feedback' in data:
                assert fragments[-1] == fragment
                start = last_start
            else:
                start = position
                assert source[start:start + len(fragment)] == fragment
                last_start = start
                position += len(fragment)
                fragments.append(fragment)
            rows = document_source_references(fragment)
            units = {unit['source_ref']: unit for unit in document_component_sources(rows, scope_prefix=source[:start])}
            component_schema = payload['format']['properties']['components']
            assert len(component_schema['properties']) <= 24
            claims = {}
            for key, branch in component_schema['properties'].items():
                policy = units[key]['policy']
                if policy is None:
                    kinds = branch['properties']['kind']['enum']
                    roles = branch['properties']['role']['enum']
                    policy = {'kind': 'FUNCTION' if 'FUNCTION' in kinds else kinds[0],
                              'role': 'OTHER' if 'OTHER' in roles else roles[0], 'quantity': None}
                claims[key] = policy
            # Exercise every advertised reference through the unchanged public
            # projection and validator. This is a controlled consistency test,
            # never a native-model or Original acceptance claim.
            technology_schema = payload['format']['properties']['technologies']['properties']
            wire = {'summary': 'Alle wortgetreuen Quellenbefunde prüfen.', 'components': claims,
                    'technologies': {key: branch['enum'][0] for key, branch in technology_schema.items()},
                    'proposed_task': 'Vollständige Quelle mit allen Anforderungen erhalten und prüfen.',
                    'assumptions': [], 'open_questions': ['Welche konkreten Geräte decken die unquantifizierten Kategorien ab?']}
            observed.append(payload)
            return httpx.Response(200, json={'message': {'content': json.dumps(wire, ensure_ascii=False)}})
        reasoner.client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        try:
            result = await reasoner.interpret_document(source, 'complete-source-consistency.txt')
            assert result['source_complete'] is True and result['canonical_writes'] is False
            assert result['source_sha256'] == hashlib.sha256(raw).hexdigest()
            assert result['source_chars'] == len(source)
            assert len(result['segments']) == len(observed)
        finally:
            await reasoner.client.aclose()
    asyncio.run(run())
    assert ''.join(fragments) == source and position == len(source)
    assert all(payload['options']['num_predict'] == 3000 and payload['options']['num_ctx'] == 16384 for payload in observed)


@pytest.mark.parametrize('label,count', [('50 Funktions-ECUs', 50), ('7 ECUs', 7), ('12 FunktionsECUs', 12)])
def test_plural_function_ecu_quantity_is_inventory_not_a_numeric_heading(label, count):
    from backend.nis.agent.tools.inventory_quantities import quantities
    from backend.nis.agent.orchestration.project_intake import document_component_policy, _document_context_heading
    assert quantities(label)['ecus'] == count
    assert document_component_policy(label) == {'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': count}
    assert _document_context_heading(label) is False


@pytest.mark.parametrize('label', ['Signal: MotorRPM', 'MotorCurrent > 5 A', 'MotorRPM = 0',
                                  'Gateway Load', 'Gateway Delay', 'Gateway-Auslastung', 'Motorstromüberwachung'])
def test_signal_and_device_property_evidence_is_not_installed_hardware(label):
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    policy = document_component_policy(label)
    assert policy and policy['kind'] in {'FUNCTION', 'REQUIREMENT'}
    assert policy['role'] == 'OTHER' and policy['quantity'] is None


def test_device_nouns_and_independent_building_inventory_scopes_remain_separate():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_component_policy, document_source_references
    for label, role in [('Body Control Module', 'CONTROLLER'), ('Motor mit Encoder', 'ACTUATOR'),
                        ('Temperatursensor', 'SENSOR'), ('Gateway (GW)', 'GATEWAY')]:
        assert document_component_policy(label)['role'] == role
    source = '# Gebäude Nord\n## Systemumfang\n3 Sensoren\n1 Gateway\n# Gebäude Süd\n## Systemumfang\n3 Sensoren\n1 Gateway\n'
    units = document_component_sources(document_source_references(source))
    instances = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'INSTANCE']
    assert sum(unit['policy']['quantity'] for unit in instances) == 8
    assert {tuple(unit['source_context'][:1]) for unit in instances} == {('Gebäude Nord',), ('Gebäude Süd',)}
    assert ''.join(row['text'] for row in document_source_references(source)) == source


def test_robot_scope_references_and_engineering_views_do_not_add_devices():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = ('# Roboterzelle\n## Systemumfang\n- 8 Sensoren\n- 4 Aktoren\n- 2 ECUs\n- 1 Gateway\n'
              '## Sensoren\nDie 8 Sensoren erfassen Messwerte.\nJeder Sensor erhält mindestens:\n- ID\n- Messgröße\n'
              '## Zentrales Gateway\nEs existiert genau ein zentrales Gateway.\nAufgaben:\n- Daten übertragen\n---\n'
              '## Netzwerk-Editor\nDarstellung von:\n- 8 Sensoren\n- 4 Aktoren\n- 2 ECUs\n- 1 Gateway\n'
              '## Parameter\n- Gateway Delay\n## Signaldefinition\n- Signal: MotorRPM\nMotorCurrent > 5 A\n')
    units = document_component_sources(document_source_references(source))
    instances = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'INSTANCE']
    assert sum(unit['policy']['quantity'] for unit in instances) == 15
    assert not any(unit['text'].strip() == '---' for unit in units)
    assert any('Gateway Delay' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert any('Messgröße' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert ''.join(row['text'] for row in document_source_references(source)) == source


def test_preserved_full_original_source_grammar_retains_declared_scope_without_view_inventory():
    from pathlib import Path
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    raw = (Path(__file__).resolve().parents[2] / 'frontend/e2e/fixtures/document-preview-example.txt').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60'
    source = raw.decode('utf-8')
    units = document_component_sources(document_source_references(source))
    instances = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'INSTANCE']
    totals = {role: sum(unit['policy']['quantity'] for unit in instances if unit['policy']['role'] == role)
              for role in ['SENSOR', 'ACTUATOR', 'CONTROLLER', 'GATEWAY']}
    assert totals == {'SENSOR': 100, 'ACTUATOR': 100, 'CONTROLLER': 50, 'GATEWAY': 1}
    assert not any(unit['text'].strip() == '---' for unit in units)
    assert not any(unit['policy'] and unit['policy']['kind'] in {'INSTANCE', 'CATEGORY'}
                   and any(token in unit['text'] for token in ['MotorRPM', 'MotorCurrent', 'Gateway Load', 'Gateway Delay'])
                   for unit in units)
    assert ''.join(row['text'] for row in document_source_references(source)) == source


@pytest.mark.parametrize('declaration', ['Es gibt weitere 3 Sensoren.', 'There are another 3 sensors.'])
def test_explicitly_additional_inventory_is_not_a_repeated_scope_assertion(declaration):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '# Gebäude\n## Systemumfang\n3 Sensoren\n' + declaration
    units = document_component_sources(document_source_references(source))
    assert sum(unit['policy']['quantity'] for unit in units if unit['policy'] and unit['policy']['kind'] == 'INSTANCE') == 6
    assert any(declaration in unit['text'] for unit in units)


@pytest.mark.parametrize('row', ['25 LIN', '10 CAN-FD', '5 Automotive Ethernet'])
def test_registered_transport_quantity_is_not_an_outline_heading(row):
    from backend.nis.agent.orchestration.project_intake import _document_context_heading, document_source_contexts
    assert _document_context_heading(row) is False
    assert document_source_contexts('## Anforderungen\n' + row + '\nREQ-1: Das System muss gültig bleiben.')[1][-1] == ['Anforderungen']


def test_generic_device_heading_is_retained_in_owner_scope():
    from backend.nis.agent.orchestration.project_intake import document_source_scope
    assert document_source_scope(['Roboterzelle', 'Zentrales Gateway']) == ['Roboterzelle', 'Zentrales Gateway']


@pytest.mark.parametrize('clause', ['Verbindung der LIN-, CAN-FD- und Ethernet-Segmente',
                                  'Temperatur-, Druck- und Feuchtemessung'])
def test_compound_ellipsis_remains_one_complete_function_claim(clause):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '## Funktionen\n- ' + clause + '\n'
    units = document_component_sources(document_source_references(source))
    functions = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'FUNCTION']
    assert len(functions) == 1
    assert clause in functions[0]['text']
    assert not functions[0]['text'].rstrip().endswith('-')


def test_compound_hardware_list_preserves_the_shared_head_noun():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = 'Architektur: Temperatur-, Druck- und Feuchtesensoren'
    units = document_component_sources(document_source_references(source))
    assert len(units) == 1
    assert units[0]['policy'] == {'kind': 'CATEGORY', 'role': 'SENSOR', 'quantity': None}
    assert 'Temperatur-' in units[0]['text'] and 'Feuchtesensoren' in units[0]['text']


def test_ordinary_complete_function_list_still_has_distinct_claims():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references('## Funktionen\n- Messen, Regeln, Status senden\n'))
    assert [unit['text'] for unit in units] == ['Messen', 'Regeln', 'Status senden']


@pytest.mark.parametrize('caption', ['Die ECU verarbeitet daraus beispielsweise:',
                                   'Die 8 Sensoren erfassen Messgrößen, zum Beispiel:',
                                   'The controller processes the following inputs:'])
def test_explanatory_input_list_caption_and_members_are_constraints(caption):
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '## Signalmodell\n' + caption + '\n- TemperatureCurrent\n- TemperatureStatus\n'
    units = document_component_sources(document_source_references(source))
    assert units and all(unit['policy'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert any('TemperatureCurrent' in unit['text'] and 'TemperatureStatus' in unit['text'] for unit in units)


def test_normative_gateway_list_is_not_a_set_of_new_executable_functions():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '## Gateway\nAufgaben:\nRouting\nDas Gateway muss zeigen:\n- welche Messages es passieren,\n- welche Verzögerung entsteht.\n'
    units = document_component_sources(document_source_references(source))
    assert any(unit['policy']['kind'] == 'FUNCTION' and unit['text'] == 'Routing' for unit in units)
    for phrase in ['welche Messages', 'welche Verzögerung']:
        assert any(phrase in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)


def test_gateway_monitoring_function_is_not_only_a_load_parameter():
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    assert document_component_policy('Gateway Load Monitoring') == {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}


@pytest.mark.parametrize('caption', ['6. 50 Funktions-ECUs', '8. 20 ECUs', '5. Beispiel Stromsensor',
                                   '8. Beispiel Batteriemanagement', '9. Beispiel Motion-/Antriebs-ECU',
                                   '10. Kommunikationstechnologien'])
def test_inventory_type_example_and_transport_captions_do_not_create_new_systems(caption):
    from backend.nis.agent.orchestration.project_intake import document_system_scope
    assert document_system_scope(['Fahrzeug A', caption]) == ['Fahrzeug A']


@pytest.mark.parametrize('caption', ['001 PKW', '021 Rettungswagen', '054 Industrial Robotics',
                                   'Beispiel 054 Robotercontroller', '2. Controller C1'])
def test_named_or_numbered_real_source_profiles_remain_distinct(caption):
    from backend.nis.agent.orchestration.project_intake import document_system_scope
    assert document_system_scope(['Anlagen', caption]) == ['Anlagen', caption]


def test_example_measurement_constraints_and_transport_use_are_not_extra_hardware():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = ('# Fahrzeug A\n## Beispiel Stromsensor\n- Bereich: 0 bis 20 A\n- Auflösung: 0,1 A\n'
              'Motorstromüberwachung\n## Kommunikationstechnologien\n### LIN\n- einfache Aktuatoren\n')
    units = document_component_sources(document_source_references(source))
    assert any('0 bis 20 A' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert any('0,1 A' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert any(unit['text'] == 'Motorstromüberwachung' and unit['policy']['kind'] == 'FUNCTION' for unit in units)
    assert any('einfache Aktuatoren' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert not any(unit['policy'] and unit['policy']['kind'] in {'INSTANCE', 'CATEGORY'} for unit in units)


def test_illustration_caption_does_not_override_an_explicit_monitoring_function():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '## Beispiel Stromsensor\nVerwendung:\n- Motorstromüberwachung\nBeispiel:\nMotorCurrent > 5 A\n'
    units = document_component_sources(document_source_references(source))
    assert any('Motorstromüberwachung' in unit['text'] and unit['policy']['kind'] == 'FUNCTION' for unit in units)
    assert any('MotorCurrent > 5 A' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)


def test_code_fence_markers_are_not_executable_functions_or_standalone_requirements():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '## Funktionen\nRouting\n```text\nMotorCurrent > 5 A\n```\n'
    units = document_component_sources(document_source_references(source))
    assert not any(unit['text'].strip().startswith('```') for unit in units)
    assert any(unit['text'] == 'Routing' and unit['policy']['kind'] == 'FUNCTION' for unit in units)
    assert any('MotorCurrent > 5 A' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert ''.join(row['text'] for row in document_source_references(source)) == source


@pytest.mark.parametrize('function', ['Motorstromüberwachung', 'Pfadplanung', 'Gateway Load Monitoring'])
def test_known_function_nouns_are_required_in_minimal_decoder_output(function):
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_component_sources, document_source_references,
        document_model_output_schema, document_output_schema,
    )
    source = '## Fachlicher Umfang\n' + function + '\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    functions = [unit for unit in units if unit['policy'] and unit['policy']['kind'] == 'FUNCTION']
    assert len(functions) == 1
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    assert functions[0]['source_ref'] in schema['properties']['components']['required']


def test_public_source_coverage_rejects_missing_known_function_noun():
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_component_sources, document_source_references,
        document_model_output_schema, document_output_schema, resolve_document_references,
    )
    source = '## Systemumfang\n1 Gateway\n## Fachlicher Umfang\nMotorstromüberwachung\n'
    rows = document_source_references(source)
    units = document_component_sources(rows)
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    claims = {unit['source_ref']: unit['policy'] for unit in units
              if unit['policy'] and unit['policy']['kind'] == 'INSTANCE'}
    assert claims
    projected = resolve_document_references({'components': claims, 'technologies': {}}, rows, model_schema=schema)
    with pytest.raises(ValueError) as rejected:
        validate_document_interpretation({'summary': 'Partial counterprobe', 'proposed_task': 'Never accept omission',
            **projected, 'assumptions': [], 'open_questions': []}, source)
    assert 'Motorstromüberwachung' in str(rejected.value)


@pytest.mark.parametrize('declaration,field,identity', [
    ('Schnittstelle: XYZ', 'unresolved_transports', 'XYZ'),
    ('Unbekannte Schnittstelle: XYZ', 'unresolved_transports', 'XYZ'),
    ('Anschluss: ADC Eingang', 'registered_transports', 'adc'),
])
def test_transport_declarations_remain_technology_evidence_not_functions(declaration, field, identity):
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_component_sources, document_source_references,
        document_output_schema, document_technology_grounding,
    )
    rows = document_source_references(declaration)
    assert not document_component_sources(rows)
    grounding = document_technology_grounding(document_output_schema(declaration, DocumentInterpretation.model_json_schema()))
    assert identity in grounding[field]
    assert ''.join(row['text'] for row in rows) == declaration

def test_document_technology_questions_rebuild_all_citations_and_require_bound_meaning_and_scope():
    import hashlib
    from backend.nis.agent.orchestration.project_intake import (
        document_technology_quantity_conflicts, document_technology_source_evidence,
        validate_document_technology_answers,
    )
    source = 'Kommunikationssysteme:\n25 LIN\n## Kapitel 31\n20 LIN'
    digest = hashlib.sha256(source.encode()).hexdigest()
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
                     'source_quote': row['source_quote'], 'source_context': row['source_context']}
                    for row in document_technology_source_evidence(source)]
    questions = document_technology_quantity_conflicts(technologies, digest, source)
    assert questions == document_technology_quantity_conflicts(list(reversed(technologies)), digest, source)
    assert len(questions) == 1
    question = questions[0]
    assert {row['quantity'] for row in question['evidence']} == {20, 25}
    assert set(question['required_confirmations']) == {'QUANTITY_MEANING_NETWORK_COUNT', 'SAME_PROJECT_TOTAL'}
    selected = next(row for row in question['evidence'] if row['quantity'] == 25)
    answer = {'question_id': question['id'], 'selected_evidence_id': selected['id'],
              'quantity_meaning_confirmation': 'NETWORK_COUNT', 'scope_confirmation': 'SAME_PROJECT_TOTAL'}
    accepted = validate_document_technology_answers(technologies, questions, [answer], digest, source)
    assert accepted[0]['quantity'] == 25 and accepted[0]['quantity_meaning_basis'] == 'USER_CONFIRMED'
    with pytest.raises(ValueError):
        validate_document_technology_answers(technologies, questions,
            [{**answer, 'quantity_meaning_confirmation': None}], digest, source)
    with pytest.raises(ValueError):
        document_technology_quantity_conflicts(technologies[:1], digest, source)


def test_reviewed_document_rebuilds_full_source_evidence_and_binds_authorized_project():
    import copy
    import hashlib
    from backend.nis.agent.orchestration.project_intake import (
        document_technology_quantity_conflicts, document_technology_source_evidence,
        reviewed_document_evidence,
    )
    source = 'Kommunikationssysteme:\n25 LIN\n## Kapitel 31\n20 LIN'
    digest = hashlib.sha256(source.encode()).hexdigest()
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
                     'source_quote': row['source_quote'], 'source_context': row['source_context']}
                    for row in document_technology_source_evidence(source)]
    questions = document_technology_quantity_conflicts(technologies, digest, source)
    selected = next(row for row in questions[0]['evidence'] if row['quantity'] == 25)
    envelope = {'source_text': source, 'source_sha256': digest, 'source_chars': len(source),
        'source_name': 'neu9.txt', 'facts': [], 'technologies': technologies, 'questions': [], 'answers': [],
        'project_id': 'project-a', 'technology_conflicts': questions,
        'technology_answers': [{'question_id': questions[0]['id'], 'selected_evidence_id': selected['id'],
            'quantity_meaning_confirmation': 'NETWORK_COUNT', 'scope_confirmation': 'SAME_PROJECT_TOTAL'}],
        'function_assignments': {}, 'devices': []}
    prompt = source + '\n- Dokument-Geräte: ' + json.dumps(envelope, ensure_ascii=False)
    reviewed = reviewed_document_evidence(prompt, expected_project_id='project-a')
    assert reviewed['technology_decisions'][0]['quantity'] == 25
    with pytest.raises(ValueError, match='autorisierte Projekt gebunden'):
        reviewed_document_evidence(prompt, expected_project_id='project-b')
    dropped = copy.deepcopy(envelope)
    dropped['technologies'].pop()
    dropped_prompt = source + '\n- Dokument-Geräte: ' + json.dumps(dropped, ensure_ascii=False)
    with pytest.raises(ValueError):
        reviewed_document_evidence(dropped_prompt, expected_project_id='project-a')
    omitted = copy.deepcopy(envelope)
    omitted['technology_conflicts'] = []
    omitted_prompt = source + '\n- Dokument-Geräte: ' + json.dumps(omitted, ensure_ascii=False)
    with pytest.raises(ValueError):
        reviewed_document_evidence(omitted_prompt, expected_project_id='project-a')


def test_technology_quantity_units_are_local_and_collect_every_occurrence():
    import hashlib
    from backend.nis.agent.orchestration.project_intake import document_technology_quantity_conflicts, document_technology_source_evidence
    participants = '25 LIN Teilnehmer\n20 LIN Teilnehmer'
    participant_rows = document_technology_source_evidence(participants)
    participant_techs = [{'name': row['technology_id'], 'kind': 'TRANSPORT', 'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in participant_rows]
    assert document_technology_quantity_conflicts(participant_techs, hashlib.sha256(participants.encode()).hexdigest(), participants) == []
    mixed = 'Systemumfang:\n25 LIN Netze bei 19.2 kbit/s\n20 LIN Netze bei 9.6 kbit/s'
    mixed_rows = document_technology_source_evidence(mixed)
    mixed_techs = [{'name': row['technology_id'], 'kind': 'TRANSPORT', 'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in mixed_rows]
    mixed_questions = document_technology_quantity_conflicts(mixed_techs, hashlib.sha256(mixed.encode()).hexdigest(), mixed)
    assert len(mixed_questions) == 1
    assert 'SAME_PROJECT_TOTAL' in mixed_questions[0]['required_confirmations']
    single_quote = 'Systemumfang: 25 LIN Netze; alternativ 20 LIN Netze'
    single_rows = document_technology_source_evidence(single_quote)
    single_techs = [{'name': row['technology_id'], 'kind': 'TRANSPORT', 'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in single_rows]
    single_questions = document_technology_quantity_conflicts(single_techs, hashlib.sha256(single_quote.encode()).hexdigest(), single_quote)
    assert len(single_questions) == 1 and {row['quantity'] for row in single_questions[0]['evidence']} == {20, 25}
    assert 'SAME_PROJECT_TOTAL' in single_questions[0]['required_confirmations']


def test_source_scope_is_unknown_until_explicitly_separate_and_count_gate_is_project_total_only(monkeypatch):
    import hashlib
    from backend.nis.agent.orchestration.project_intake import (
        _validate_reference_design, _validate_source_technology_network_counts,
        document_technology_quantity_conflicts, document_technology_source_evidence,
    )
    unknown = '## Abschnitt A\n25 LIN Netze\n## Abschnitt B\n20 LIN Netze'
    rows = document_technology_source_evidence(unknown)
    techs = [{'name': row['technology_id'], 'kind': 'TRANSPORT', 'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
    questions = document_technology_quantity_conflicts(techs, hashlib.sha256(unknown.encode()).hexdigest(), unknown)
    assert len(questions) == 1 and 'SAME_PROJECT_TOTAL' in questions[0]['required_confirmations']
    separate = '## Getrennte Systeme A\n25 LIN Netze\n## Getrennte Systeme B\n20 LIN Netze'
    rows = document_technology_source_evidence(separate)
    techs = [{'name': row['technology_id'], 'kind': 'TRANSPORT', 'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
    assert document_technology_quantity_conflicts(techs, hashlib.sha256(separate.encode()).hexdigest(), separate) == []
    decision = [{'question_id': 'TQ', 'technology_id': 'lin', 'quantity': 2}]
    incomplete = {'a': {'technology': 'LIN', 'network_scope': 'A'}}
    # Inventory-only and per-profile phases must not enforce a project total.
    from backend.nis.agent.orchestration.project_intake import _validate_source_technology_network_counts
    assert _validate_source_technology_network_counts(incomplete, [], partial_inventory=True) == []
    with pytest.raises(ValueError, match='fordert 2 getrennte lin-Netze'):
        _validate_source_technology_network_counts(incomplete, decision)
    prepared = {'request': {}, 'request_sha256': 'request-hash'}
    current = {'request': {}, 'request_sha256': 'request-hash', 'facts': {}, 'reference_sources': {},
        'catalog': {}, 'source_evidence': {'answers': [], 'technology_decisions': decision, 'function_assignments': {}}}
    monkeypatch.setattr('backend.nis.agent.orchestration.project_intake.prepare_reference_design', lambda request: current)
    # The actual inventory-only validator returns before project-total network
    # enforcement; the complete validator applies the same bound decision.
    assert _validate_reference_design({}, prepared, inventory_only=True) == []
    with pytest.raises(ValueError, match='fordert 2 getrennte lin-Netze'):
        _validate_reference_design({}, prepared)


def test_quantity_object_binding_and_named_subsystem_partition_are_local(monkeypatch):
    import hashlib
    from backend.nis.agent.orchestration.project_intake import (
        _validate_reference_design, _validate_source_technology_network_counts, document_technology_quantity_conflicts,
        document_technology_source_evidence, prepare_reference_design, validate_document_technology_answers,
    )

    participant = 'Systemumfang:\n25 LIN Teilnehmer im Netz\n20 LIN Teilnehmer im Netz'
    rows = document_technology_source_evidence(participant)
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
        'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
    assert document_technology_quantity_conflicts(
        technologies, hashlib.sha256(participant.encode()).hexdigest(), participant) == []

    ports = 'Systemumfang:\n25 LIN Ports pro Netzwerk\n20 LIN Ports pro Netzwerk'
    rows = document_technology_source_evidence(ports)
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
        'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
    assert document_technology_quantity_conflicts(
        technologies, hashlib.sha256(ports.encode()).hexdigest(), ports) == []

    explicit = 'Systemumfang:\n25 LIN Netze mit 16 Teilnehmern\n20 LIN Netze mit 16 Teilnehmern'
    rows = document_technology_source_evidence(explicit)
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
        'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
    questions = document_technology_quantity_conflicts(
        technologies, hashlib.sha256(explicit.encode()).hexdigest(), explicit)
    assert len(questions) == 1
    assert {row['quantity'] for row in questions[0]['evidence']} == {20, 25}
    assert {row['quantity_object'] for row in questions[0]['evidence']} == {'NETWORK'}
    assert all(row['quantity_kind'] == 'NETWORK_COUNT' for row in questions[0]['evidence'])

    same_subsystem = '## Getrennte Systeme A\n25 LIN Netze\n20 LIN Netze\n## Getrennte Systeme B\n10 LIN Netze'
    rows = document_technology_source_evidence(same_subsystem)
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
        'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
    questions = document_technology_quantity_conflicts(
        technologies, hashlib.sha256(same_subsystem.encode()).hexdigest(), same_subsystem)
    assert len(questions) == 1
    question = questions[0]
    assert {row['quantity'] for row in question['evidence']} == {20, 25}
    assert 'SAME_PROJECT_TOTAL' not in question['required_confirmations']
    chosen = next(row for row in question['evidence'] if row['quantity'] == 25)
    decision = validate_document_technology_answers(technologies, questions, [{
        'question_id': question['id'], 'selected_evidence_id': chosen['id'],
    }], hashlib.sha256(same_subsystem.encode()).hexdigest(), same_subsystem)
    assert decision[0]['quantity_scope'] == {
        'kind': 'NAMED_SUBSYSTEM', 'source_scope': ['a'], 'mapping_status': 'UNKNOWN'}
    findings = _validate_source_technology_network_counts(
        {'one': {'technology': 'LIN', 'network_scope': 'A'},
         'two': {'technology': 'LIN', 'network_scope': 'B'}}, decision)
    assert len(findings) == 1 and findings[0]['code'] == 'REFERENCE_TECHNOLOGY_QUANTITY_SCOPE_UNKNOWN'
    monkeypatch.setattr('backend.nis.engineering.projects.project_context.current_project_id', lambda: 'project-a')
    chosen = next(row for row in question['evidence'] if row['quantity'] == 25)
    answers = [{'question_id': question['id'], 'selected_evidence_id': chosen['id']}]
    envelope = {
        'source_text': same_subsystem, 'source_sha256': hashlib.sha256(same_subsystem.encode()).hexdigest(),
        'source_chars': len(same_subsystem), 'source_name': 'same-subsystem.txt',
        'facts': [], 'technologies': technologies, 'questions': [], 'answers': [],
        'project_id': 'project-a', 'technology_conflicts': questions,
        'technology_answers': answers,
        'function_assignments': {}, 'devices': [],
    }
    prompt = same_subsystem + '\n- Dokument-Geräte: ' + json.dumps(envelope, ensure_ascii=False)
    prepared = prepare_reference_design({'mode': 'REAL_PROJECT', 'prompt': prompt})
    result = _validate_reference_design({}, prepared)
    assert any(item['code'] == 'REFERENCE_TECHNOLOGY_QUANTITY_SCOPE_UNKNOWN'
               for item in result['proposal']['unresolved'])


def test_mixed_named_and_unknown_scopes_never_merge_or_accept_global_confirmation():
    import hashlib
    import pytest
    from backend.nis.agent.orchestration.project_intake import (
        document_technology_quantity_conflicts, document_technology_source_evidence,
        validate_document_technology_answers,
    )

    def source_review(source):
        rows = document_technology_source_evidence(source)
        technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
            'source_quote': row['source_quote'], 'source_context': row['source_context']} for row in rows]
        questions = document_technology_quantity_conflicts(
            technologies, hashlib.sha256(source.encode()).hexdigest(), source)
        return technologies, questions

    named_control = ('## Getrennte Systeme A\n25 LIN Netze\n'
                     '## Getrennte Systeme B\n20 LIN Netze')
    technologies, questions = source_review(named_control)
    assert questions == []

    mixed = ('## Getrennte Systeme A\n25 LIN Netze\n'
             '## Getrennte Systeme B\n20 LIN Netze\n'
             '## Kapitel 31\n30 LIN Netze')
    technologies, questions = source_review(mixed)
    assert len(questions) == 1
    blocker = questions[0]
    assert blocker['kind'] == 'QUANTITY_SCOPE_UNKNOWN'
    assert blocker['required_confirmations'] == []
    assert [row['quantity'] for row in blocker['evidence']] == [30]
    forged_global_answer = [{'question_id': blocker['id'],
        'selected_evidence_id': blocker['evidence_ids'][0], 'scope_confirmation': 'SAME_PROJECT_TOTAL'}]
    with pytest.raises(ValueError, match='UNKNOWN'):
        validate_document_technology_answers(technologies, questions, forged_global_answer,
            hashlib.sha256(mixed.encode()).hexdigest(), mixed)

    same_subsystem = ('## Getrennte Systeme A\n25 LIN Netze\n20 LIN Netze\n'
                      '## Getrennte Systeme B\n10 LIN Netze\n## Kapitel 31\n30 LIN Netze')
    technologies, questions = source_review(same_subsystem)
    same_scope = next(row for row in questions if row['kind'] == 'QUANTITY_CONFLICT')
    unknown_scope = next(row for row in questions if row['kind'] == 'QUANTITY_SCOPE_UNKNOWN')
    assert {row['quantity'] for row in same_scope['evidence']} == {20, 25}
    assert [row['quantity'] for row in unknown_scope['evidence']] == [30]
    with pytest.raises(ValueError, match='UNKNOWN'):
        validate_document_technology_answers(technologies, questions, [],
            hashlib.sha256(same_subsystem.encode()).hexdigest(), same_subsystem)

    # Preserve the ordinary all-unknown neu9-style decision path.
    all_unknown = '## Kommunikationssysteme\n25 LIN\n## Kapitel 31\n20 LIN'
    technologies, questions = source_review(all_unknown)
    assert len(questions) == 1 and questions[0]['kind'] == 'QUANTITY_CONFLICT'
    question = questions[0]
    assert {'SAME_PROJECT_TOTAL', 'QUANTITY_MEANING_NETWORK_COUNT'} <= set(question['required_confirmations'])
    selected_25 = next(row for row in question['evidence'] if row['quantity'] == 25)
    decisions = validate_document_technology_answers(technologies, questions, [{
        'question_id': question['id'], 'selected_evidence_id': selected_25['id'],
        'scope_confirmation': 'SAME_PROJECT_TOTAL', 'quantity_meaning_confirmation': 'NETWORK_COUNT',
    }], hashlib.sha256(all_unknown.encode()).hexdigest(), all_unknown)
    assert decisions[0]['quantity_scope'] == {'kind': 'PROJECT_TOTAL', 'basis': 'USER_CONFIRMED'}

def test_one_registered_technology_selection_expands_to_every_grounded_quote():
    from bisect import bisect_right
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_model_output_schema, document_output_schema,
        document_source_contexts, document_source_references, resolve_document_references,
    )
    source = '## Fahrzeugbus\n25 LIN Teilnehmer\n## Steuergeräte\n20 LIN Teilnehmer'
    rows = document_source_references(source)
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    choices = schema['properties']['technologies']['properties']
    key = next(name for name in choices if name.upper().startswith('TRANSPORT:LIN'))
    references = choices[key]['enum']
    assert len(references) == 2
    value = {'summary': 'Quellen prüfen', 'proposed_task': 'Netze prüfen', 'components': {},
             'technologies': {key: references[0]}, 'assumptions': [], 'open_questions': []}
    resolved = resolve_document_references(value, rows, model_schema=schema)
    assert {item['source_quote'] for item in resolved['technologies']} == {'25 LIN Teilnehmer', '20 LIN Teilnehmer'}
    context_offsets, context_values = document_source_contexts(source)
    expected_contexts = {
        tuple(context_values[bisect_right(context_offsets, source.index(quote)) - 1])
        for quote in ('25 LIN Teilnehmer', '20 LIN Teilnehmer')
    }
    assert {tuple(item['source_context']) for item in resolved['technologies']} == expected_contexts


def test_technology_context_uses_trimmed_quote_offset_after_preserved_blanklines():
    from bisect import bisect_right
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    from backend.nis.agent.orchestration.project_intake import (
        DocumentInterpretation, document_model_output_schema, document_output_schema,
        document_source_contexts, document_source_references, resolve_document_references,
        validate_document_interpretation,
    )
    source = '\n\n## System A\n\nCAN-FD\n\n## System B\n\nCAN-FD'
    rows = document_source_references(source)
    schema = document_model_output_schema(document_output_schema(source, DocumentInterpretation.model_json_schema()), rows)
    choices = schema['properties']['technologies']['properties']
    key = 'TRANSPORT:' + DEFAULT_TECHNOLOGY_REGISTRY.normalize_id('CAN-FD')
    assert key in choices
    references = choices[key]['enum']
    assert len(references) == 2
    value = {'summary': 'Quellen prüfen', 'proposed_task': 'Transport prüfen', 'components': {},
             'technologies': {key: references[0]}, 'assumptions': [], 'open_questions': []}
    resolved = resolve_document_references(value, rows, model_schema=schema)
    offsets, contexts = document_source_contexts(source)
    positions = []
    cursor = 0
    while (position := source.find('CAN-FD', cursor)) >= 0:
        positions.append(position)
        cursor = position + len('CAN-FD')
    expected = {tuple(contexts[bisect_right(offsets, position) - 1]) for position in positions}
    actual = {tuple(item['source_context']) for item in resolved['technologies']}
    assert actual == expected
    checked = validate_document_interpretation(resolved, source)
    assert {tuple(item['source_context']) for item in checked['technologies']} == expected


def test_source_scope_strips_role_list_heading_but_retains_named_gateway():
    from backend.nis.agent.orchestration.project_intake import document_source_scope
    assert document_source_scope(['Anlage', 'Sensoren:']) == ['Anlage']
    assert document_source_scope(['Anlage', 'Zentrales Gateway']) == ['Anlage', 'Zentrales Gateway']
    assert document_source_scope(['Anlage', '2.1 Central Gateway']) == ['Anlage', '2.1 Central Gateway']


def test_illustration_source_keeps_explicit_function_but_never_turns_example_count_into_hardware():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    source = '# Beispiel Sensorik\n2 Sensoren\nMotorstromüberwachung\n'
    units = document_component_sources(document_source_references(source))
    assert any('2 Sensoren' in unit['text'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
    assert any('Motorstromüberwachung' in unit['text'] and unit['policy']['kind'] == 'FUNCTION' for unit in units)
    assert not any('2 Sensoren' in unit['text'] and unit['policy']['kind'] == 'INSTANCE' for unit in units)


def test_multiple_aggregate_device_facts_are_not_named_singletons_or_silently_summed():
    from backend.nis.agent.orchestration.project_intake import compose_document_proposal
    facts = [{'name': f'{count} Sensoren', 'kind': 'INSTANCE', 'role': 'SENSOR', 'quantity': count,
              'source_quote': f'{count} Sensoren'} for count in (2, 3)]
    result = compose_document_proposal([{'components': facts, 'technologies': []}])
    assert result['components'] == facts
    assert 'Überschneidungen und Widersprüche klären' in result['proposed_task']
    assert 'Benannte Geräte:' not in result['proposed_task']
    assert '5 konkret benannten' not in result['proposed_task']


def test_registered_quantified_sensor_nouns_share_source_policy():
    from backend.nis.agent.orchestration.project_intake import document_component_policy
    for source, count in (('16 elektrische Messstellen', 16), ('10 intelligente Messknoten', 10), ('12 Positionsrückführungen', 12)):
        assert document_component_policy(source) == {'kind': 'INSTANCE', 'role': 'SENSOR', 'quantity': count}


def test_registered_sensor_nouns_do_not_override_normative_or_example_scope():
    from backend.nis.agent.orchestration.project_intake import document_component_policy, document_component_sources, document_source_references
    for source in ('Jede Funktion soll 16 elektrische Messstellen unterstützen', 'Pro Controller müssen 10 intelligente Messknoten unterstützt werden', 'Das System soll maximal 12 Positionsrückführungen unterstützen'):
        assert document_component_policy(source)['kind'] == 'REQUIREMENT'
    source = '# Beispiel Sensorik\n16 elektrische Messstellen\n'
    units = document_component_sources(document_source_references(source))
    assert not any('16 elektrische Messstellen' in unit['text'] and unit['policy'] and unit['policy']['kind'] == 'INSTANCE' for unit in units)


def test_explicit_normative_controller_host_keeps_requirement_and_literal_quantity():
    from backend.nis.agent.orchestration.project_intake import document_quantity_analysis, document_component_sources, document_source_references
    for source in ('Vier Temperatursensoren und drei Lüfter\nsollen durch eine gemeinsame Steuerung geregelt werden.', 'Sensors shall be controlled by one controller.'):
        units = document_component_sources(document_source_references(source))
        assert any(unit['policy'] and unit['policy']['kind'] == 'REQUIREMENT' for unit in units)
        result = document_quantity_analysis(source)
        evidence = [row for row in result['evidence'] if row['role'] == 'ecus']
        assert len(evidence) == 1 and evidence[0]['quantity'] == 1
        start, end = evidence[0]['source_span']
        assert source[start:end] == evidence[0]['source_quote']


def test_normative_host_does_not_promote_limits_options_examples_or_abstract_functions():
    from backend.nis.agent.orchestration.project_intake import document_quantity_analysis
    for source in ('Es soll durch maximal eine Steuerung geregelt werden.', 'Es soll optional durch eine Steuerung geregelt werden.', 'Je Sensor soll durch eine Steuerung geregelt werden.', '# Beispiel\nEs soll durch eine Steuerung geregelt werden.', 'Es soll durch eine Funktion geregelt werden.'):
        result = document_quantity_analysis(source)
        assert not any(row['role'] == 'ecus' for row in result['evidence'])


def test_single_optional_or_capacity_quantity_is_not_installed_inventory():
    from backend.nis.agent.orchestration.project_intake import document_component_policy, document_quantity_analysis
    for source in ('Optional: 10 intelligente Messknoten', 'Maximal 12 Positionsrückführungen', 'Unterstützt bis zu 16 elektrische Messstellen', 'Optional: 3 Sensoren', 'Maximal 3 Sensoren'):
        assert document_component_policy(source)['kind'] == 'REQUIREMENT'
        assert not any(row['role'] == 'sensors' for row in document_quantity_analysis(source)['evidence'])


@pytest.mark.parametrize('header', ['Kommunikation:', 'Communication:'])
@pytest.mark.parametrize('declaration,role,count', [
    ('1 Building Gateway','gateways',1),('2 Sensoren','sensors',2),
    ('3 Aktoren','actuators',3),('1 Controller','ecus',1),
])
def test_plain_communication_paragraph_does_not_consume_later_explicit_inventory(header,declaration,role,count):
    from backend.nis.agent.orchestration.project_intake import document_quantity_analysis
    source=header+'\n- Ethernet zum Gateway\n\n'+declaration
    value=document_quantity_analysis(source)
    assert value['roles'][role]['state']=='KNOWN'
    assert value['roles'][role]['quantity']==count
    assert any(row['source_quote']==declaration for row in value['evidence'])


@pytest.mark.parametrize('source', [
    'Kommunikation:\n- Ethernet zum Gateway\n\n- 2 Sensoren',
    '## Schnittstellen\nEthernet\n\n2 Sensoren',
    'Kommunikation:\nEthernet für 2 Sensoren',
])
def test_bulleted_structured_and_transport_usage_remain_interface_scope(source):
    from backend.nis.agent.orchestration.project_intake import document_quantity_analysis
    assert document_quantity_analysis(source)['roles']['sensors']['state']=='UNKNOWN'


def test_counted_inventory_captions_bind_counted_members_without_losing_total():
    from backend.nis.agent.orchestration.project_intake import document_source_references, document_component_sources, document_source_contexts
    source = '4 Aktoren:\n- 2 PWM-Ventile\n- 1 DC-Motorcontroller über CAN-FD\n- 1 Relaisausgang'
    units = document_component_sources(document_source_references(source))
    assert any(unit['text'] == '4 Aktoren:' and unit['policy']['quantity'] == 4 for unit in units)
    members = [unit for unit in units if unit.get('inventory_role') == 'ACTUATOR']
    assert [unit['policy']['quantity'] for unit in members] == [2, 1, 1]
    assert all(unit['source_context'][-1] == '4 Aktoren:' for unit in members)


def test_counted_inventory_rejects_optional_and_type_members():
    from backend.nis.agent.orchestration.project_intake import document_source_references, document_component_sources
    source = '4 Aktoren:\n- 2 optional Ventile\n- 1 Aktortyp\n- 1 Beispiel Motor'
    units = document_component_sources(document_source_references(source))
    assert not any(unit.get('inventory_role') == 'ACTUATOR' for unit in units)


def test_bare_inventory_caption_keeps_source_role_and_context():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    units = document_component_sources(document_source_references('Sensoren\n- Temperatursensor'))
    member = next(unit for unit in units if 'Temperatursensor' in unit['text'])
    assert member['inventory_role'] == 'SENSOR'
    assert member['source_context'][-1] == 'Sensoren'


def test_oversized_counted_inventory_member_is_rejected():
    from backend.nis.agent.orchestration.project_intake import document_component_sources, document_source_references
    with pytest.raises(ValueError, match='Maximal 1000'):
        document_component_sources(document_source_references('Aktoren\n- 1001 Motoren'))


from jsonschema import validate as _validate_clause_schema
from backend.nis.agent.orchestration import project_intake as _clause_intake


def _review_source_clauses(source):
    rows=_clause_intake.document_source_references(source)
    units=_clause_intake.document_component_sources(rows)
    schema=_clause_intake.document_model_output_schema(_clause_intake.document_output_schema(
        source,_clause_intake.DocumentInterpretation.model_json_schema()),rows)
    wire={'summary':'Quellengebundene Prüfung','proposed_task':'Bestand und Anforderungen getrennt prüfen.',
          'components':{unit['source_ref']:unit['policy'] for unit in units if unit.get('policy')},
          'technologies':{key:choice['enum'][0] for key,choice in schema['properties']['technologies']['properties'].items()},
          'assumptions':[],'open_questions':['Welche noch unbestimmten Gerätemengen müssen geklärt werden?']}
    _validate_clause_schema(wire,schema)
    projected=_clause_intake.resolve_document_references(wire,rows,model_schema=schema)
    reviewed=_clause_intake.validate_document_interpretation(projected,source)
    return _clause_intake.document_quantity_analysis(source,reviewed['components']),reviewed,units


@pytest.mark.parametrize('source',[
    'Gateways: 0. Weitere Geräte sind nicht vorhanden.',
    'Gateways: 0. Sensoren: 2.',
    'Gateways: 0. Sensoren: 2. Weitere Geräte fehlen.',
])
def test_zero_clause_preserves_absence_and_independent_positive_inventory(source):
    result,reviewed,_=_review_source_clauses(source)
    assert result['roles']['gateways']['state']=='KNOWN'
    assert result['roles']['gateways']['quantity']==0
    assert not any(item['kind']=='INSTANCE' and item['role']=='GATEWAY' for item in reviewed['components'])
    if 'Sensoren: 2' in source:
        assert result['roles']['sensors']['state']=='KNOWN' and result['roles']['sensors']['quantity']==2
        assert any(item['kind']=='INSTANCE' and item['role']=='SENSOR' and item['quantity']==2 for item in reviewed['components'])
    assert all(source[slice(*entry['source_clause_span'])]==entry['source_clause_quote'] for entry in result['evidence'])


@pytest.mark.parametrize('source',[
    'Gateways: 0. Gateways: 2.',
    'Gateways: 0.\nGateways: 2.',
    'Gateways: 0. Gateways: 2. Weitere Geräte fehlen.',
])
def test_zero_positive_conflict_keeps_both_literal_choices(source):
    result,_,_=_review_source_clauses(source)
    assert result['roles']['gateways']['state']=='CONFLICT'
    question=next(item for item in result['questions'] if item['role']=='gateways')
    assert {item['quantity'] for item in question['choices']}=={0,2}
    assert all(source[slice(*entry['source_clause_span'])]==entry['source_clause_quote'] for entry in question['evidence'])


@pytest.mark.parametrize('separator',['. ','; '])
def test_later_requirement_does_not_erase_installed_quantity(separator):
    source='2 Sensoren sind verbaut'+separator+'Die Anlage muss Temperatur messen.'
    result,reviewed,_=_review_source_clauses(source)
    assert result['roles']['sensors']['state']=='KNOWN' and result['roles']['sensors']['quantity']==2
    assert any(item['kind']=='INSTANCE' and item['role']=='SENSOR' for item in reviewed['components'])
    assert any(item['kind']=='REQUIREMENT' and 'muss' in item['source_quote'] for item in reviewed['components'])


@pytest.mark.parametrize('source',[
    'Optional 2 Sensoren. Die Anlage muss Temperatur messen.',
    'Beispiel: 2 Sensoren. Die Anlage muss Temperatur messen.',
    'Maximal 2 Sensoren. Die Anlage muss Temperatur messen.',
    'Anforderungen:\n2 Sensoren. Die Anlage muss Temperatur messen.',
])
def test_non_inventory_count_context_does_not_gain_installed_authority(source):
    result,_,_=_review_source_clauses(source)
    assert result['roles']['sensors']['state']!='KNOWN'


@pytest.mark.parametrize('source,expected',[
    ('Kommunikation:\nGenau 1 gemeinsamer CAN-Bus mit 500 kbit/s, klassischen 11-Bit-Kennungen.\nDas Signal enthält Temperatur, Faktor 0,1, Offset -20, Wertebereich -20 bis 80 degC.',set()),
    ('Interfaces:\nThe sensor sends messages over CAN at 500 kbit/s.\nThe value uses scale 0.1, offset -20, range -20 to 80 degC.',set()),
    ('Schnittstelle: Offset',{'Offset'}),
    ('Schnittstellen:\n- XYZ\n- CustomLink\nCAN',{'XYZ','CustomLink'}),
    ('Schnittstellen: CAN mit 500 kbit/s, XYZ',{'XYZ'}),
])
def test_parameter_prose_is_not_a_protocol_but_declared_unknown_names_remain(source,expected):
    schema=_clause_intake.document_model_output_schema(_clause_intake.document_output_schema(
        source,_clause_intake.DocumentInterpretation.model_json_schema()),_clause_intake.document_source_references(source))
    choices=_clause_intake.document_technology_grounding(schema)
    assert set(choices['unresolved_transports'])==expected
    assert ''.join(item['text'] for item in _clause_intake.document_source_references(source))==source


@pytest.mark.parametrize('prefix,reference,expected',[
    ('1 Controller C1\n1 Temperatursensor T1\n1 Ventilaktor V1\n','Alle drei Geräte gehören funktional zum Prüfkreis.',True),
    ('1 Controller C1\n','Alle drei Geräte gehören funktional zum Prüfkreis.',False),
    ('1. System A\n3 Sensoren\n2. System B\n','Alle drei Geräte gehören funktional zum Prüfkreis.',False),
    ('Optional 3 Sensoren\n','Alle drei Geräte gehören funktional zum Prüfkreis.',False),
    ('2 Sensoren sind verbaut. Die Anlage muss Temperatur messen.\n','Alle zwei Geräte gehören funktional zum Prüfkreis.',True),
    ('2 Sensoren sind verbaut.\n','Alle zwei Geräte gehören funktional zum Prüfkreis.',True),
    ('Optional 2 Sensoren. Die Anlage muss Temperatur messen.\n','Alle zwei Geräte gehören funktional zum Prüfkreis.',False),
    ('## Anlage A\n2 Sensoren sind verbaut. Die Anlage muss Temperatur messen.\n## Anlage B\n','Alle zwei Geräte gehören funktional zum Prüfkreis.',False),
])
def test_collective_membership_requires_the_bound_same_scope_inventory(prefix,reference,expected):
    units=_clause_intake.document_component_sources(_clause_intake.document_source_references(reference),scope_prefix=prefix)
    matching=[unit for unit in units if reference in unit['text']]
    bound=bool(matching and matching[0].get('policy') and matching[0]['policy']['kind']=='FUNCTION')
    assert bound is expected


def test_source_clause_parser_revision_rejects_saved_quantity_decisions(monkeypatch):
    source = 'Gateways: 0. Gateways: 2.'
    _, reviewed, _ = _review_source_clauses(source)
    monkeypatch.setattr(_clause_intake, 'DOCUMENT_QUANTITY_PARSER_VERSION', 'inventory-source-v4')
    old = _clause_intake.document_quantity_analysis(source, reviewed['components'])
    assert old['questions']
    monkeypatch.setattr(_clause_intake, 'DOCUMENT_QUANTITY_PARSER_VERSION', 'inventory-source-v5')
    with pytest.raises(ValueError, match='Mengenfragen'):
        _clause_intake.validate_document_quantity_answers(
            source, reviewed['components'], old['questions'], [],
            project_id='source-clause-project', expected_project_id='source-clause-project')
