"""Public source contracts: purpose, examples, context and numeric authority."""
from copy import deepcopy

from jsonschema import Draft202012Validator
import pytest

from backend.nis.agent.orchestration import project_intake as intake


def authored(source, claims):
    """Supply explicit expected claim kinds, never derive them from policy."""
    rows = intake.document_source_references(source)
    units = intake.document_component_sources(rows)
    schema = intake.document_model_output_schema(
        intake.document_output_schema(
            source, intake.DocumentInterpretation.model_json_schema()), rows)
    values = {}
    for quote, kind, role, count in claims:
        matches = [unit for unit in units if unit['text'] == quote]
        assert len(matches) == 1, (quote, units)
        values[matches[0]['source_ref']] = {
            'kind': kind, 'role': role, 'quantity': count}
    raw = {'summary': 'Originalquelle prüfen', 'proposed_task': 'Quelle prüfen',
           'components': values,
           'technologies': {
               key: value['enum'][0] for key, value in
               schema['properties']['technologies']['properties'].items()},
           'assumptions': [], 'open_questions': []}
    return rows, schema, raw


def accept(source, claims):
    rows, schema, raw = authored(source, claims)
    Draft202012Validator(schema).validate(raw)
    value = intake.resolve_document_references(
        raw, rows, model_schema=schema)
    return intake.validate_document_interpretation(value, source)


@pytest.mark.parametrize('heading', [
    'Systemidee:', 'System idea:', 'Purpose and system boundary:'])
def test_declared_purpose_does_not_add_controller_population(heading):
    statement = 'Steuerung einer Wasseraufbereitungsanlage.'
    source = f'{heading}\n{statement}\n\nHardware:\nController: 1\n'
    result = accept(source, [
        (statement, 'FUNCTION', 'OTHER', None),
        ('Controller: 1', 'INSTANCE', 'CONTROLLER', 1)])
    assert sum(row['quantity'] or 0 for row in result['components']) == 1
    assert not any(row['kind'] == 'CATEGORY' for row in result['components'])
    assert any(row['source_quote'] == statement and row['kind'] == 'FUNCTION'
               for row in result['components'])


@pytest.mark.parametrize('heading', [
    'Beispiel-Sensoren:', 'Example sensors:'])
def test_quantified_illustration_is_preserved_without_installing_devices(heading):
    body = '- 4 pressure sensors'
    source = f'{heading}\n{body}\nHardware:\nController: 1\n'
    result = accept(source, [
        (heading, 'REQUIREMENT', 'OTHER', None),
        (body, 'REQUIREMENT', 'OTHER', None),
        ('Controller: 1', 'INSTANCE', 'CONTROLLER', 1)])
    assert sum(row['quantity'] or 0 for row in result['components']) == 1
    assert any(body in row['source_quote'] for row in result['components'])
    assert all(row['kind'] == 'REQUIREMENT'
               for row in result['components'] if body in row['source_quote'])


def test_purpose_preserves_an_explicit_independent_controller_declaration():
    source = 'Purpose:\nController (ABC): 1\n'
    result = accept(source, [
        ('Controller (ABC): 1', 'INSTANCE', 'CONTROLLER', 1)])
    assert result['components'][0]['quantity'] == 1
    assert result['components'][0]['role'] == 'CONTROLLER'


def test_real_alias_declaration_remains_mandatory():
    source = '## Hardware\nController (ABC): 1\n'
    result = accept(source, [
        ('Controller (ABC): 1', 'INSTANCE', 'CONTROLLER', 1)])
    value = {**result, 'components': []}
    with pytest.raises(ValueError, match='Quellenangabe fehlt|Controller'):
        intake.validate_document_interpretation(value, source)


def test_requirement_alias_is_not_a_second_hardware_declaration():
    source = '## Anforderungen\nController (ABC): 1\n'
    result = accept(source, [
        ('Controller (ABC): 1', 'REQUIREMENT', 'OTHER', None)])
    assert not any(row['kind'] in {'INSTANCE', 'CATEGORY'}
                   for row in result['components'])
    bad = deepcopy(result)
    bad['components'][0].update(
        kind='INSTANCE', role='CONTROLLER', quantity=1)
    with pytest.raises(ValueError, match='Anforderungsabschnitt|Quellenangabe'):
        intake.validate_document_interpretation(bad, source)


def test_explicit_root_technology_context_is_not_a_missing_field():
    source = 'Ethernet\n## Anlage A\nEthernet\n'
    rows, schema, raw = authored(source, [])
    value = intake.resolve_document_references(
        raw, rows, model_schema=schema)
    result = intake.validate_document_interpretation(value, source)
    assert {tuple(row['source_context']) for row in result['technologies']} == {
        (), ('Anlage A',)}
    missing = deepcopy(value)
    missing['technologies'][0].pop('source_context')
    with pytest.raises(ValueError, match='Abschnittskontext fehlt'):
        intake.validate_document_interpretation(missing, source)


def test_explicit_empty_context_cannot_claim_a_named_section_quote():
    source = '## Anlage A\nEthernet\n'
    rows, schema, raw = authored(source, [])
    value = intake.resolve_document_references(
        raw, rows, model_schema=schema)
    value['technologies'][0]['source_context'] = []
    with pytest.raises(ValueError, match='unbelegter|veraltet'):
        intake.validate_document_interpretation(value, source)


@pytest.mark.parametrize('count', [4, 17])
def test_normative_repeated_counts_cannot_create_another_population(count):
    source = (f'## Systemumfang\n{count} Funktions-ECUs\n1 zentrales Gateway\n'
              f'## Gesamtworkflow\n- {count} ECUs\n- 1 Gateway\n'
              f'## Ziel des Musterprojekts\n{count} Funktions-ECUs\n'
              '1 zentralen Gateway\n')
    analysis = intake.document_quantity_analysis(source)
    assert analysis['roles']['ecus']['state'] == 'KNOWN'
    assert analysis['roles']['ecus']['quantity'] == count
    assert analysis['roles']['gateways']['state'] == 'KNOWN'
    assert analysis['roles']['gateways']['quantity'] == 1
    assert not any(row['source_quote'].startswith('- ')
                   for row in analysis['evidence'])


def test_explicit_passive_controller_host_requirement_keeps_its_count():
    source = '## Anforderungen\nTemperatur wird durch 2 SPS gesteuert.\n'
    result = intake.document_quantity_analysis(source)
    assert result['roles']['ecus']['state'] == 'KNOWN'
    assert result['roles']['ecus']['quantity'] == 2


def test_zero_ecu_does_not_erase_a_separate_compute_family():
    result = intake.document_quantity_analysis(
        'ECUs: 0\nRaspberry Pi: 1\nGateways: 0\n')
    assert result['roles']['ecus']['quantity'] == 1
    assert result['roles']['gateways']['quantity'] == 0


def test_purpose_source_scope_matches_surrounding_executor_scope():
    context = ['Anlage A', 'Systemidee:']
    assert intake.document_source_scope(context) == ['Anlage A']
    assert intake.document_system_scope(context) == ['Anlage A']


def test_unknown_plain_caption_ends_only_inferred_purpose_context():
    source = ('# Anlage A\nSystemidee:\nSteuerung einer Anlage.\n'
              'Weitere Anschlüsse der Anlage:\n- CAN\n')
    from bisect import bisect_right
    offsets, contexts = intake.document_source_contexts(source)
    assert contexts[bisect_right(offsets, source.index('- CAN'))-1] == [
        'Anlage A']
