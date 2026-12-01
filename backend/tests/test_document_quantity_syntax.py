"""General source counterexamples; no model, product request or successful-write mock."""

import hashlib

import json

import pytest

from backend.nis.agent.orchestration import project_intake as intake

from backend.nis.agent.tools.inventory_quantities import quantities

@pytest.mark.parametrize('source', ['1.5 Sensoren', '1,5 Sensoren', '-1 Sensoren', '−1 Sensoren'])
def test_invalid_quantity_token_cannot_turn_into_positive_trailing_integer(source):
    assert quantities(source)['sensors'] == 0

@pytest.mark.parametrize('source', ['Sensoren: 2', '**Sensoren = 2**', '- 2 Sensoren'])
def test_positive_quantity_notation_keeps_literal_intent(source):
    assert quantities(source)['sensors'] == 2

def test_ecu_absence_does_not_remove_the_separately_declared_compute_family():
    assert quantities('ECUs: 0\nRaspberry Pi: 1')['ecus'] == 1
    assert intake.document_component_policy('ECUs: 0') == {'kind':'REQUIREMENT','role':'OTHER','quantity':None}

@pytest.mark.parametrize('heading', ['Sensortypen:', 'Sensoren zum Beispiel:', 'Optionale Sensoren:'])
def test_type_example_or_optional_lists_do_not_install_devices(heading):
    source = heading+'\n- Temperatursensor\n- Luftfeuchtigkeitssensor'
    units = intake.document_component_sources(intake.document_source_references(source))
    assert not any(unit['policy'] and unit['policy']['kind']=='INSTANCE' for unit in units)

def reviewed_source(source):
    units = intake.document_component_sources(intake.document_source_references(source))
    facts = [{**unit['policy'],'name':unit['text'][:120],
              'source_quote':unit.get('source_quote',unit['text']),
              'source_context':unit['source_context']}
             for unit in units if unit['policy']]
    value = {'source_text':source,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
             'source_chars':len(source),'source_name':'Source','facts':facts,'technologies':[],
             'questions':[],'answers':[],'devices':[],'excluded_questions':[],
             'project_id':'network-project-quantity-contract'}
    return source+'\n- Dokument-Geräte: '+json.dumps(value,ensure_ascii=False)

def test_authoritative_review_accepts_a_source_with_one_unchanged_total():
    result = intake.reviewed_document_evidence(reviewed_source('Sensoren: 2'),expected_project_id='network-project-quantity-contract')
    assert result['source']=='reviewed_document'

def test_authoritative_review_rejects_an_unanswered_same_scope_count_conflict():
    with pytest.raises(ValueError,match='Mengen|Konflikt|widerspr'):
        intake.reviewed_document_evidence(reviewed_source('Sensoren: 2\nSensoren: 3'),expected_project_id='network-project-quantity-contract')
