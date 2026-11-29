"""General document count and scope regressions from the initial source failures."""
import pytest

from backend.nis.agent.tools.inventory_quantities import quantities
from backend.nis.agent.orchestration.project_intake import (
    document_component_policy, document_component_sources, document_source_references,
    document_system_scope, resolve_document_references,
)


def test_labelled_counts_use_existing_inventory_vocabulary():
    text = 'Sensoren: 2\nAktoren: 2\nRaspberry Pi: 1\nECUs: 0\nGateways: 0'
    assert quantities(text) == {'sensors': 2, 'actuators': 2, 'ecus': 1, 'gateways': 0}
    assert quantities('- **Sensoren: 2**')['sensors'] == 2
    assert document_component_policy('Raspberry Pi: 1') == {
        'kind': 'INSTANCE', 'role': 'CONTROLLER', 'quantity': 1}
    assert document_component_policy('Gateways: 1') == {
        'kind': 'INSTANCE', 'role': 'GATEWAY', 'quantity': 1}


@pytest.mark.parametrize('text', ['ECUs: 0', '0 Gateways', 'je LIN-Bus zwei Sensoren',
                                 '25 der 50 ECUs sind Master', 'AT-01 Exakt 100 Sensoren',
                                 'Sensoren -> Raspberry Pi -> Aktoren'])
def test_absence_and_constraints_do_not_declare_extra_hardware(text):
    assert document_component_policy(text) == {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}


def test_exact_registered_heading_survives_prefix_removal():
    rows = document_source_references('Gateway:\n')
    units = document_component_sources(rows)
    ref = next(row['source_ref'] for row in units if row['text'].strip() == 'Gateway:')
    result = resolve_document_references({'components': {
        ref: {'kind': 'CATEGORY', 'role': 'GATEWAY', 'quantity': None}}, 'technologies': []}, rows)
    assert result['components'][0]['name'] == 'Gateway'
    assert result['components'][0]['source_quote'] == 'Gateway:'


def test_project_title_is_not_a_hardware_claim():
    rows = document_source_references('PROJEKT 01 – Mini Environmental Controller\nSensoren: 2\n')
    units = document_component_sources(rows)
    assert not any(row['text'].startswith('PROJEKT') for row in units)
    assert any(row['policy'] == {'kind': 'INSTANCE', 'role': 'SENSOR', 'quantity': 2} for row in units)


def test_semantic_rules_preserve_named_scope_and_original_requirements():
    assert document_system_scope(['Werk A', 'Raum West', '33. Pflichtattribute und Beziehungen']) == ['Werk A', 'Raum West']
    source = ('## 32. Verbindliche Modellierungsregeln und Referenztopologie\n'
              '### 32.1 Mengen und Identität\n50 ECUs\n'
              '### 32.2 Verteilung\nje LIN-Bus zwei Sensoren\n')
    units = document_component_sources(document_source_references(source))
    for quote in ['50 ECUs', 'je LIN-Bus zwei Sensoren']:
        assert any(quote in row['text'] and row['policy']['kind'] == 'REQUIREMENT' for row in units)
