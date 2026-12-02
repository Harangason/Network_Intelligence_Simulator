"""Real isolated canonical writes from a mocked reviewed plan; no Qwen/E2E claim."""
from uuid import uuid4
from copy import deepcopy

import pytest

from backend.nis.agent.api.tool_contract import Permission
from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.agent.tools import project_draft, proposal_service, wizard_generation, model
from backend.nis.agent.tools.runtime import ToolAuthority, execute
from backend.tests.test_reference_design import fixture_request, wire
from backend.tests.test_reference_reasoner import complete_design
from backend.tests.test_reference_design_integration import marker


@pytest.mark.parametrize('with_type_members', [False, True])
def test_accepted_reference_model_survives_normal_validation_review_apply(monkeypatch, with_type_members):
    """Keep full facts, real recipients, local dependencies, ports and assumption role."""
    async def local_unit_fixture(_self, prepared):
        plan = complete_design(prepared)
        if with_type_members:
            sensor = plan['devices'][1]
            fact_id = sensor['source_fact_ids'][0]
            sensor['source_member_bindings'] = {fact_id: 'Temperatur links'}
            plan['devices'].append({**deepcopy(sensor), 'id': 'S2', 'name': 'Zweiter Temperatursensor',
                'source_member_bindings': {fact_id: 'Temperatur rechts'}})
            plan['ports'].append({**deepcopy(plan['ports'][1]), 'id': 'PS2', 'device_id': 'S2'})
            plan['measurements'].append({**deepcopy(plan['measurements'][0]), 'device_id': 'S2'})
            plan['communication'].append({**deepcopy(plan['communication'][0]), 'id': 'second-temperature',
                'signal_name': 'second-temperature', 'producer_device_id': 'S2', 'source_port_id': 'PS2'})
        ids = {fact['name']: key for key, fact in prepared['facts'].items()}
        for row in plan['functions']:
            if row['source_fact_id'] == ids['Gesamtfunktion']:
                row.update(realization='COMPOSITE', executor_device_ids=[],
                           realized_by_fact_ids=[ids['Regelung'], ids['Diagnose']])
        for row in plan['communication']:
            if row['role'] == 'COMMAND':
                row.update(producer_fact_id=ids['Regelung'], transmission_mode='CYCLIC', cycle_ms=50)
                for field in ('request_source', 'request_communication_id', 'response_processing_ms', 'min_interval_ms'):
                    row.pop(field, None)
            elif row['role'] == 'MEASUREMENT':
                row['consumer_fact_ids'] = [ids['Regelung']]
        plan['functional_dependencies'] = [{'id': 'control-diagnostic', 'producer_fact_id': ids['Regelung'],
            'consumer_fact_ids': [ids['Diagnose']], 'executor_device_id': 'C', 'signal_name': 'ControlDiagnostic',
            'encoding': wire(), 'rationale': 'Local explicit test dependency'}]
        # Explicit status contract, never a generator-invented default recipient.
        status = {'length_bits': 4, 'data_type': 'unsigned', 'unit': 'code', 'factor': 1,
            'min_value': 0, 'max_value': 15, 'semantic': {'semantic_type': 'STATE', 'meaning': 'Controller state'},
            'data': {'enum_values': {'OFF': 0, 'INIT': 1, 'READY': 2, 'ACTIVE': 3, 'DEGRADED': 4, 'ERROR': 5},
                     'invalid_raw': [15], 'reserved_raw': list(range(6, 15)), 'default_value': 0}}
        plan['communication'].append({'id': 'state', 'producer_device_id': 'C', 'consumer_device_ids': ['A'],
            'producer_fact_id': ids['Diagnose'], 'source_port_id': 'PC', 'consumer_port_ids': ['PA'],
            'scope': 'LOCAL_IO', 'role': 'STATUS', 'signal_name': 'ControllerState', 'encoding': status,
            'transmission_mode': 'CYCLIC', 'cycle_ms': 100, 'rationale': 'Explicit test state recipient'})
        # Distinct receive-only Ethernet port exercises the public CORE bitrate alias.
        plan['ports'].append({'id': 'BACKBONE', 'device_id': 'C', 'technology': 'ethernet', 'role': 'BACKBONE',
            'network_scope': 'backbone', 'parameters': {'bitrate': 1000000000}, 'rationale': 'Explicit example assumption'})
        return intake.validate_reference_design(plan, prepared)

    monkeypatch.setattr(LocalEngineeringReasoner, 'plan_reference_design', local_unit_fixture)
    authority = ToolAuthority('reference-model-' + uuid4().hex, 'test-human')
    request = fixture_request(sensor_group='Sensortypen (Temperatur links, Temperatur rechts)') if with_type_members else fixture_request()
    request.update(source_request_id=uuid4().hex)
    request['prompt'] = ('- Projekt-Modelltyp: embedded_systems\n- Industrie: Embedded Systems\n'
                         '- Netzwerktechnologien: CAN (can), Ethernet (ethernet)\n- Systemcluster-Graph: []\n'
                         + request['prompt'])
    def call(name, handler, arguments=None):
        result = execute(authority, name, Permission.GENERATE_PROPOSAL, arguments or {}, handler)
        assert result.success, result.model_dump(mode='json')
        return result.data

    record = call('reference', project_draft.generate_reference_design, request)
    # Both synthetic channels are deliberately unproven until an explicit
    # test-review decision; the fixture is not external/user source evidence.
    assert {(row['code'], row['target_ref']) for row in record['proposal']['unresolved']} == {
        ('REFERENCE_VALUE_ORIGIN_UNKNOWN', 'request'), ('REFERENCE_VALUE_ORIGIN_UNKNOWN', 'state')}
    import hashlib
    texts = {'request': 'Explicit synthetic reviewer clarification: the actuator reports its local open/close request state to its controller.',
             'state': 'Explicit synthetic reviewer clarification: the controller transmits OFF/INIT/READY/ACTIVE/DEGRADED/ERROR state to its actuator every 100 ms using the proposed four-bit encoding.'}
    sources = [{'id': 'fixture-review-' + key, 'name': 'Synthetic review: ' + key, 'role': 'USER_CLARIFICATION',
                'text': text, 'source_sha256': hashlib.sha256(text.encode()).hexdigest(),
                'allowed_fields': ['communication']} for key, text in texts.items()]
    record = call('accept', project_draft.accept_reference_design, {
        **{key: record[key] for key in ('design_id', 'revision', 'request_sha256')},
        'value_origin_sources': sources,
        'value_origin_decisions': [{'communication_id': key, 'action': 'CONFIRM_ADDITIONAL',
            'reference_source_id': 'fixture-review-' + key, 'source_quote': text} for key, text in texts.items()]})
    prompt = request['prompt'] + '\n' + marker(record)
    proposal = call('generate', wizard_generation.generate, {'prompt': prompt})
    checked = call('validate', lambda _: proposal_service.validate(proposal['proposal_id']))
    assert checked['status'] == 'VALIDATED', checked['validation_result']
    approved = call('review', lambda _: proposal_service.review(checked['proposal_id'],
        revision=checked['revision'], decision='approve', actor='test-human', trace_id=uuid4().hex))
    applied = call('apply', lambda _: proposal_service.apply(approved['proposal_id'], actor='test-human', trace_id=uuid4().hex))
    assert applied['status'] == 'APPLIED'
    def saved_model(_):
        from backend.nis.workflow.services.service import WorkflowStatusService
        from backend.nis.engineering.projects.project_context import current_project_id
        saved = {kind: model.objects(kind) for kind in
                 ('HardwareNode', 'Function', 'HardwareNetworkInterface', 'Message', 'Signal')}
        saved['DataObject'] = WorkflowStatusService(current_project_id()).get()['parameters']['engineering_models']['DataObject']
        return saved
    objects = call('read', saved_model)
    assert len(objects['HardwareNode']) == 3 + with_type_members
    interfaces = objects['HardwareNetworkInterface']
    assert len(interfaces) == 4 + with_type_members
    assert len({row['physical_port_ref'] for row in interfaces}) == 4 + with_type_members
    ethernet = next(row for row in interfaces if row['technology'] == 'Ethernet')
    assumptions = ethernet['capabilities']['simulation_parameter_assumptions']['ethernet']
    assert assumptions['values']['bitrate_bps'] == 1000000000
    assert assumptions['provenance']['bitrate_bps']['hardware_evidence'] is False
    assert assumptions['provenance']['bitrate_bps']['reference_origin']['qualification'] == 'UNVERIFIED'
    assert ethernet['name'].startswith('ETH_')
    functions = objects['Function']
    covered = [entry for row in functions for entry in row.get('configuration', {}).get('reference_source_coverage', [])]
    assert len({entry['fact_id'] for entry in covered}) == 3
    assert any(entry['realization'] == 'COMPOSITE' for entry in covered)
    assert all(row.get('configuration', {}).get('processing_evidence') == 'NONE' for row in functions)
    requirements = [entry for row in objects['HardwareNode'] for entry in row.get('identity', {}).get('reference_source_requirements', [])]
    assert len(requirements) == 1
    assert requirements[0]['source_quote'] == 'REQ-001: Das System MUSS diagnostizierbar sein.'
    assert requirements[0]['allocation'] == 'UNALLOCATED_SOURCE_SCOPE'
    assert len(objects['DataObject']) == 1
    assert len(objects['Message']) == len(record['proposal']['communication'])
    assert len(objects['Signal']) == len(record['proposal']['communication'])
    saved_ports = {row['physical_port_ref'].rsplit(':', 1)[1]: row for row in interfaces}
    device_ids = {}
    for port in record['proposal']['ports']:
        hardware_id = str(saved_ports[port['id']]['hardware_node_id'])
        assert device_ids.setdefault(port['device_id'], hardware_id) == hardware_id
    assert set(device_ids.values()) == {str(row['id']) for row in objects['HardwareNode']}
    if with_type_members:
        for device in record['proposal']['devices']:
            if device['kind'] != 'SENSOR':
                continue
            node = next(row for row in objects['HardwareNode'] if str(row['id']) == device_ids[device['id']])
            binding = next(row for row in node['identity']['source_bindings'] if 'reference_member' in row)
            assert binding['kind'] == 'CATEGORY' and binding['role'] == 'SENSOR'
            assert binding['source_quote'] == 'Sensortypen (Temperatur links, Temperatur rechts)'
            member = binding['reference_member']
            assert member['label'] == next(iter(device['source_member_bindings'].values()))
            assert member['source'] == 'REFERENCE_ASSUMPTION' and member['hardware_evidence'] is False
            assert member['design_id'] == record['design_id'] and member['request_sha256'] == record['request_sha256']
    expected_communication = {row['id']: row for row in record['proposal']['communication']}
    for message in objects['Message']:
        config = message['configuration']
        expected = expected_communication[config['reference_design']['communication_id']]
        contract = config['communication_contract']
        assert contract['producer_ref'] == device_ids[expected['producer_device_id']]
        assert contract['consumer_refs'] == [device_ids[key] for key in expected['consumer_device_ids']]
        assert config['transport_unit']['consumer_refs'] == contract['consumer_refs']
    # Repeating generation may propose nothing but must never duplicate canonical objects.
    repeated = call('repeat', wizard_generation.generate, {'prompt': prompt})
    assert repeated['status'] == 'APPLIED'
    assert repeated['proposal_id'] == applied['proposal_id']
    assert repeated['canonical_ids'] == applied['canonical_ids']
    assert call('read-again', saved_model) == objects
    # A legitimate reviewed model change invalidates the old exact replay proof.
    edited = call('edit', lambda _: proposal_service.create('TEST_MODEL_EDIT', [{'object_type': 'Function',
        'action': 'UPDATE', 'object_id': str(functions[0]['id']), 'local_ref': 'reviewed-function-edit',
        'data': {'description': 'Explicit reviewed isolated test modification'}}], 'Test canonical revision guard'))
    edited = call('edit-validate', lambda _: proposal_service.validate(edited['proposal_id']))
    assert edited['status'] == 'VALIDATED', edited['validation_result']
    edited = call('edit-review', lambda _: proposal_service.review(edited['proposal_id'], revision=edited['revision'],
        decision='approve', actor='test-human', trace_id=uuid4().hex))
    assert call('edit-apply', lambda _: proposal_service.apply(edited['proposal_id'], actor='test-human', trace_id=uuid4().hex))['status'] == 'APPLIED'
    rejected = execute(authority, 'stale-repeat', Permission.GENERATE_PROPOSAL, {'prompt': prompt}, wizard_generation.generate)
    assert not rejected.success
    assert any('geänderten Modell- oder Generatorstand' in row['message'] for row in rejected.findings)
