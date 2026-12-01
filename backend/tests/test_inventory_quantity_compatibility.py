"""Neutral legacy/source integration counterexamples; no invented ports or defaults."""
import pytest
from backend.nis.agent.orchestration.project_intake import document_quantity_analysis
from backend.nis.agent.tools.project_draft import parse_requirement


@pytest.mark.parametrize('word', ['Druck Sensor','Temperatur Sensor','Spannung Sensor'])
def test_spaced_physical_sensor_has_same_explicit_count_as_joined_name(word):
    state=document_quantity_analysis(f'Projekt mit einem {word}')['roles']['sensors']
    assert state['state']=='KNOWN' and state['quantity']==1


def test_additional_dedicated_compute_does_not_disappear_under_control_total():
    source='5 Controller\n2 Edge Compute Nodes\n1 High-Performance Compute Node'
    data=document_quantity_analysis(source)
    assert data['roles']['ecus']['state']=='KNOWN'
    assert data['roles']['ecus']['quantity']==8
    draft=parse_requirement(source,'custom')
    assert sum(row['role']=='CONTROLLER' for row in draft['devices'])==8
    assert all(row['technology'] is None for row in draft['devices'])


def test_explicit_subset_is_not_added_as_disjoint_compute_population():
    state=document_quantity_analysis('5 Controller, davon 2 Edge Compute Nodes')['roles']['ecus']
    assert state['state']=='UNKNOWN' and state['quantity'] is None


def test_disjoint_scopes_keep_separate_compute_totals():
    state=document_quantity_analysis('# Anlage A\n3 Controller\n1 Edge Compute Node\n# Anlage B\n2 Controller\n2 High-Performance Compute Nodes')['roles']['ecus']
    assert state['state']=='KNOWN' and state['quantity']==8


def test_conflicting_control_totals_are_not_replaced_by_largest_plus_compute():
    data=document_quantity_analysis('5 Controller\n7 Controller\n2 Edge Compute Nodes')
    assert data['roles']['ecus']['state']=='CONFLICT'
    assert data['roles']['ecus']['quantity'] is None
    assert len(data['questions'])==1


def test_example_compute_and_malformed_quantities_cannot_install_hardware():
    data=document_quantity_analysis('# Beispiel\n5 Controller\n2 Edge Compute Nodes')
    assert data['roles']['ecus']['state']=='UNKNOWN'
    assert not data['evidence']
    for source in ('-1 Edge Compute Nodes','1.5 Controller','1,5 Edge Compute Nodes'):
        assert not parse_requirement(source,'custom')['devices']


@pytest.mark.parametrize('source', [
    '2 Temperatursensoren, maximal 8 Ventile',
    '2 Temperatursensoren und optional 8 Ventile',
    '2 Temperatursensoren; Unterstützt bis zu 8 Ventile',
])
def test_independent_installed_quantity_survives_adjacent_capacity_clause(source):
    data=document_quantity_analysis(source)
    assert data['roles']['sensors']['state']=='KNOWN'
    assert data['roles']['sensors']['quantity']==2
    assert data['roles']['actuators']['state']=='UNKNOWN'
    assert all(row['role']!='actuators' for row in data['evidence'])


@pytest.mark.parametrize('source', [
    'Optional: 10 intelligente Messknoten und 3 Ventile',
    'Unterstützt bis zu 16 elektrische Messstellen und 2 Lüfter',
])
def test_capacity_or_option_scope_is_not_reset_by_a_list_conjunction(source):
    data=document_quantity_analysis(source)
    assert not data['evidence']


def test_clause_evidence_is_an_exact_original_slice_and_limits_after_unit_do_not_change_count():
    from backend.nis.agent.tools.inventory_quantities import quantity_evidence_candidates
    source=' 2 Temperatursensoren (maximal 100 Hz), optional 3 Lüfter '
    rows=quantity_evidence_candidates(source)
    assert len(rows)==2
    for row in rows:
        assert source[slice(*row['source_clause_span'])]==row['source_clause_quote']
        assert source[slice(*row['source_span'])]==row['source_quote']
    assert not rows[0]['quantity_constraint']
    assert rows[1]['quantity_constraint']


def test_explicit_installed_clause_is_independent_of_previous_optional_clause():
    data=document_quantity_analysis('Optional 3 Sensoren und 4 Aktoren sind installiert')
    assert data['roles']['sensors']['state']=='UNKNOWN'
    assert data['roles']['actuators']['state']=='KNOWN'
    assert data['roles']['actuators']['quantity']==4


def test_postfixed_maximum_is_not_inventory_but_rate_limit_does_not_remove_devices():
    assert document_quantity_analysis('3 Sensoren maximal')['roles']['sensors']['state']=='UNKNOWN'
    assert document_quantity_analysis('2 Sensoren (maximal 100 Hz)')['roles']['sensors']['quantity']==2


def test_german_inclusive_compute_is_not_added_to_total():
    state=document_quantity_analysis('5 Controller, inklusive 1 Edge Compute Node')['roles']['ecus']
    assert state['state']=='UNKNOWN' and state['quantity'] is None


@pytest.mark.parametrize('name', ['BuildingGateway','ThermalGateway','LabGateway'])
def test_compound_gateway_name_keeps_explicit_quantity_without_industry_default(name):
    state=document_quantity_analysis('1 '+name)['roles']['gateways']
    assert state['state']=='KNOWN' and state['quantity']==1
    draft=parse_requirement('1 '+name,'custom')
    assert sum(row['role']=='GATEWAY' for row in draft['devices'])==1
    assert all(row['technology'] is None for row in draft['devices'])


def test_large_capacity_bound_stays_requirement_without_creating_device_slots():
    assert not document_quantity_analysis('Optional: 5000 Sensoren')['evidence']
    assert not parse_requirement('Unterstützt bis zu 5000 Sensoren','custom')['devices']
    with pytest.raises(ValueError,match='Maximal 1000'):
        document_quantity_analysis('5000 Sensoren')


@pytest.mark.parametrize('source', [
    '2 Temperatursensoren\nOptional: 5000 Sensoren',
    '2 Temperatursensoren und maximal 5000 Sensoren',
])
def test_large_noninstalled_capacity_does_not_allocate_or_discard_real_inventory(source):
    draft=parse_requirement(source,'custom')
    sensors=[row for row in draft['devices'] if row['role']=='SENSOR']
    assert len(sensors)==2
    assert draft['declared_counts']['SENSOR']==2
    assert all(row['technology'] is None for row in sensors)


@pytest.mark.parametrize('qualifier', ['optional 1', 'optional 2', 'maximal 1', 'maximal 2'])
def test_noninstalled_sensor_group_cannot_consume_known_inventory(qualifier):
    source = f'2 Sensoren und {qualifier} Feuchtigkeitssensoren'
    draft = parse_requirement(source, 'custom')
    sensors = [row for row in draft['devices'] if row['role'] == 'SENSOR']
    assert len(sensors) == 2
    assert not any('Feuchtigkeit' in row['name'] for row in sensors)


def test_complete_unquantified_inventory_keeps_source_bound_interfaces():
    source = '3 Sensoren:\n- PT100 über SPI\n- Drucksensor über I2C\n- Drehzahlsensor über GPIO'
    draft = parse_requirement(source, 'custom')
    sensors = [row for row in draft['devices'] if row['role'] == 'SENSOR']
    assert len(sensors) == 3
    assert {row['technology'] for row in sensors} == {'SPI', 'I2C', 'GPIO'}


def test_quantified_members_in_explicit_actuator_section_keep_names_and_connections():
    source = ('4 Aktoren:\n- 2 PWM-Ventile\n'
              '- 1 DC-Motorcontroller über CAN-FD\n- 1 Relaisausgang')
    draft = parse_requirement(source, 'custom')
    actuators = [row for row in draft['devices'] if row['role'] == 'ACTUATOR']
    assert len(actuators) == 4
    assert sum('PWMVentile' in row['name'] for row in actuators) == 2
    assert any('DCMotorcontroller' in row['name'] and row['technology'] == 'CAN_FD' for row in actuators)
    assert any('Relaisausgang' in row['name'] for row in actuators)
    assert all('Aktor' not in row['name'] or 'Ventil' in row['name'] for row in actuators)


def test_decimal_member_is_not_converted_to_one_under_known_total():
    source = '4 Aktoren:\n- 1,5 Ventile\n- 3 Relaisausgänge'
    draft = parse_requirement(source, 'custom')
    assert not any('Ventil' in row['name'] for row in draft['devices'])


def test_sensor_measurement_decimals_do_not_hide_list_member():
    source = '3 Sensoren\n- PT100 über SPI-ADC, -20…150 °C, 0,1 °C, 100 ms\n- Drucksensor über I2C, 0,01 bar\n- Drehzahlsensor über GPIO Counter, 10 ms'
    draft = parse_requirement(source, 'custom')
    sensors = [row for row in draft['devices'] if row['role'] == 'SENSOR']
    assert len(sensors) == 3
    assert any('PT100' in row['name'] for row in sensors)


@pytest.mark.parametrize('qualifier', ['optional','beispielsweise','alternativer','Sensortyp'])
def test_unquantified_options_cannot_become_named_stock_under_known_total(qualifier):
    source=f'3 Sensoren\n- PT100\n- {qualifier} Feuchtigkeitssensor\n- Drucksensor'
    draft=parse_requirement(source,'custom')
    sensors=[row for row in draft['devices'] if row['role']=='SENSOR']
    assert len(sensors)==3
    assert not any('Feuchtigkeit' in row['name'] for row in sensors)
    # After exclusion the unquantified list is incomplete relative to total3.
    # The established parser contract forbids inventing a per-kind distribution.
    assert all(not row['known_kind'] for row in sensors)
    assert all(row['technology'] is None for row in sensors)


@pytest.mark.parametrize('qualifier', ['optional','beispielsweise','alternativer','Sensortyp'])
def test_explicit_member_counts_remain_while_unquantified_option_is_excluded(qualifier):
    source=f'3 Sensoren\n- 1 PT100\n- {qualifier} Feuchtigkeitssensor\n- 1 Drucksensor'
    draft=parse_requirement(source,'custom')
    sensors=[row for row in draft['devices'] if row['role']=='SENSOR']
    assert len(sensors)==3
    assert not any('Feuchtigkeit' in row['name'] for row in sensors)
    assert any('PT100' in row['name'] for row in sensors)
    assert any(row['name'].startswith('Drucksensor') for row in sensors)
    assert sum(not row['known_kind'] for row in sensors)==1
