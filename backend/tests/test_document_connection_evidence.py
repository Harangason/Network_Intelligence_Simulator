"""Connection evidence and inventory declarations are independent source facets."""
import pytest

from backend.nis.agent.orchestration.project_intake import (
    DocumentInterpretation, document_component_sources, document_output_schema,
    document_source_references, document_technology_grounding,
)
from backend.nis.agent.tools.inventory_quantities import quantities


def unknown_transports(source):
    schema = document_output_schema(source, DocumentInterpretation.model_json_schema())
    return set(document_technology_grounding(schema)['unresolved_transports'])


@pytest.mark.parametrize('arrow', ['→', '->'])
def test_literal_port_edges_keep_their_source_names_without_inventing_a_variant(arrow):
    source = f'Schnittstellen:\nKamera {arrow} CSI\nGreifarm {arrow} PWM/Serial\n'
    assert unknown_transports(source) == {'CSI', 'Serial'}


@pytest.mark.parametrize('target', [
    'Controller', 'Controller1', 'RaspberryPi', 'Raspberry Pi',
    'muss Daten liefern', 'Regelung',
])
def test_device_or_behavior_targets_do_not_become_protocol_names(target):
    assert unknown_transports(f'Schnittstellen:\nSensor → {target}\n') == set()


@pytest.mark.parametrize('declarations', [
    'Controller: ComputeUnitA\nSensor: MeasurementA\nSchnittstellen:\n',
    'Schnittstellen:\n',
])
def test_source_declared_partner_names_are_not_ports_even_when_declared_later(declarations):
    source = declarations + 'Sensor -> ComputeUnitA\nController: ComputeUnitA\n'
    assert unknown_transports(source) == set()


@pytest.mark.parametrize('source', [
    'Architektur:\nSensoren -> RaspberryPi -> Aktoren\n',
    'Sensor → ArbitraryEndpoint\n',
    'Schnittstellen:\nSensoren → RaspberryPi → Aktoren\n',
])
def test_ambiguous_hardware_edges_remain_source_requirements(source):
    assert unknown_transports(source) == set()
    units = document_component_sources(document_source_references(source))
    assert any('→' in unit['text'] or '->' in unit['text'] for unit in units)
    assert all(unit['policy']['kind'] == 'REQUIREMENT' for unit in units)


@pytest.mark.parametrize('name', ['Raspberry Pi', 'RaspberryPi'])
def test_compute_type_spelling_uses_one_registered_role(name):
    assert quantities(f'{name}: 2')['ecus'] == 2
    assert quantities(f'2 {name}')['ecus'] == 2


@pytest.mark.parametrize('header', ['Anforderungen:', 'Requirements:', '6. Anforderungen', '## Anforderungen'])
def test_requirement_heading_ends_interface_scope_before_skipping_its_body(header):
    source = f'Schnittstellen:\n{header}\nSensor → CSI\n'
    assert unknown_transports(source) == set()


@pytest.mark.parametrize('header', ['Schnittstellen:', '5. Schnittstellen', '## Schnittstellen'])
def test_explicit_port_scope_accepts_numbered_and_markdown_headings(header):
    assert unknown_transports(f'{header}\nKamera → CSI\n') == {'CSI'}
