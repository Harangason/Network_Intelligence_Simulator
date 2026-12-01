import pytest
from backend.nis.agent.tools.project_draft import parse_requirement
from backend.nis.agent.orchestration import project_intake as intake

@pytest.mark.parametrize('source',['1.5 Sensoren','1,5 Sensoren','-1 Sensoren','−1 Sensoren'])
def test_invalid_quantities_do_not_create_draft_slots(source):
    value=parse_requirement(source,'custom')
    assert not [row for row in value['devices'] if row['role']=='SENSOR']
    assert 'SENSOR' not in value['declared_counts']

def test_conflicting_totals_do_not_generate_the_maximum_number_of_slots():
    value=parse_requirement('Sensoren: 2\nSensoren: 3','custom')
    assert not [row for row in value['devices'] if row['role']=='SENSOR']
    assert 'SENSOR' not in value['declared_counts']
    assert any(row['code']=='SOURCE_QUANTITY_REVIEW_REQUIRED' for row in value['issues'])

def test_explicit_absence_and_unknown_remain_distinct_in_a_draft():
    value=parse_requirement('Gateways: 0\nRaspberry Pi: 1','custom')
    assert value['declared_counts']['GATEWAY']==0
    assert 'SENSOR' not in value['declared_counts']
    assert sum(row['role']=='CONTROLLER' for row in value['devices'])==1

def test_existing_neutral_valve_aliases_share_the_source_quantity_path():
    source='Projekt mit einem Raspberry-Pi, drei Temperatursensoren und zwei Ventilen'
    value=intake.document_quantity_analysis(source)
    assert value['roles']['sensors']['quantity']==3
    assert value['roles']['actuators']['quantity']==2
    draft=parse_requirement(source)
    assert len(draft['devices'])==6
