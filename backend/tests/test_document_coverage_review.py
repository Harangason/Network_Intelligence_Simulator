"""Source-bound family review through real NIS services; not a native acceptance test."""
from copy import deepcopy
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4
import pytest
from backend.nis.agent.orchestration import project_intake as intake
from backend.nis.engineering.projects.project_context import current_project_id

SOURCE = 'Raspberry Pi: 1\nECUs: 3\n\nECUs:\n- Drive ECU\n- Sensor ECU\n- Power ECU\n'

def fixture():
    # Expected claims are independently literal: never derive the oracle from policy.
    specs = [
        ('Raspberry Pi: 1', 'INSTANCE', 1, 'Raspberry Pi: 1', []),
        ('ECUs: 3', 'INSTANCE', 3, 'ECUs: 3', []),
        ('Drive ECU', 'CATEGORY', None, '- Drive ECU', ['ECUs:']),
        ('Sensor ECU', 'CATEGORY', None, '- Sensor ECU', ['ECUs:']),
        ('Power ECU', 'CATEGORY', None, '- Power ECU', ['ECUs:']),
    ]
    facts = [{'name': name, 'kind': kind, 'role': 'CONTROLLER', 'quantity': count,
              'source_quote': quote, 'source_context': scope} for name, kind, count, quote, scope in specs]
    analysis = intake.document_quantity_analysis(SOURCE, facts)
    groups = analysis['coverage_groups']
    assert len(groups) == 3
    assert analysis['roles']['ecus']['state'] == 'UNKNOWN'
    # Generate the complete envelope through the actual frontend review path.
    # This includes normal questions/IDs/devices, not only backend source facts.
    proposal = {'source_name': 'quelle.txt', 'source_sha256': analysis['source_sha256'],
        'source_chars': len(SOURCE), 'source_complete': True, 'quantity_analysis': analysis,
        'interpretation': {'summary': 'Quelle prüfen', 'proposed_task': 'Quelle prüfen',
            'components': facts, 'technologies': [], 'assumptions': [], 'open_questions': []}}
    script = """import { readFileSync } from 'node:fs';
import { documentDeviceQuestions, reviewDocumentEquipment } from './src/features/agent/lib/document-clarification.ts';
const input = JSON.parse(readFileSync(0, 'utf8'));
const questions = documentDeviceQuestions(input.source, input.proposal);
const values = Object.fromEntries(questions.flatMap(q => [[q.id, 'covered'], ['coverage-group:'+q.id, q.coverage_group_id]]));
process.stdout.write(JSON.stringify(reviewDocumentEquipment(input.source,input.proposal,values,false,{}, {},input.project)));
"""
    result = subprocess.run([shutil.which('node'), '--experimental-strip-types', '--input-type=module', '-e', script],
        cwd=Path(__file__).resolve().parents[2]/'frontend', input=json.dumps({
            'source': SOURCE, 'proposal': proposal, 'project': current_project_id()}),
        text=True, encoding='utf-8', capture_output=True, timeout=30, check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0)
    assert result.returncode == 0, result.stderr
    value = json.loads(result.stdout)
    assert len(value['answers']) == len(value['questions']) == 3
    assert sum(device['quantity'] for device in value['devices']) == 4
    return value, analysis

def prompt(value):
    return value['source_text'] + '\n- Dokument-Geräte: ' + json.dumps(value, ensure_ascii=False)

def prepare(value):
    return intake.prepare_reference_design({'mode': 'REAL_PROJECT', 'prompt': prompt(value), 'reference_sources': []})

def design(prepared):
    ids = {fact['name']: ref for ref, fact in prepared['facts'].items()}
    parent, pi = ids['ECUs: 3'], ids['Raspberry Pi: 1']
    rows = [{'id': 'ecu-' + str(i), 'name': name, 'kind': 'CONTROLLER', 'quantity': 1,
             'source_fact_ids': [parent, ids[name]], 'rationale': 'Wörtliche Quellenzuordnung'}
            for i, name in enumerate(('Drive ECU', 'Sensor ECU', 'Power ECU'))]
    rows.append({'id': 'pi', 'name': 'Raspberry Pi: 1', 'kind': 'CONTROLLER', 'quantity': 1,
                 'source_fact_ids': [pi], 'rationale': 'Separater Quellenbefund'})
    return {'devices': rows}

def test_coverage_review_preserves_explicit_parent_members_and_separate_pi():
    value, _ = fixture()
    evidence = intake.reviewed_document_evidence(prompt(value), expected_project_id=current_project_id())
    assert evidence['quantity_analysis']['roles']['ecus']['state'] == 'KNOWN'
    assert evidence['quantity_analysis']['roles']['ecus']['quantity'] == 4
    assert len(evidence['coverage_decisions']) == 3
    prepared = prepare(value)
    assert len(prepared['catalog']['source_coverage_decisions']) == 3
    candidate = design(prepared)
    assert not [f for f in intake._validate_reference_inventory(candidate, prepared, []) if f['code'].startswith('REFERENCE_INVENTORY')]
    full = intake.validate_reference_design(candidate, prepared)
    assert full['status'] == 'REVIEW_REQUIRED' and full['approval_required'] is True and full['canonical_writes'] is False
    assert full['source_evidence']['coverage_decisions'] == evidence['coverage_decisions']

def test_missing_member_is_uncovered_and_foreign_parent_is_rejected():
    value, _ = fixture(); prepared = prepare(value); candidate = design(prepared)
    missing = deepcopy(candidate); missing['devices'][0]['source_fact_ids'].pop()
    findings = intake._validate_reference_inventory(missing, prepared, [])
    assert any(f['code'] == 'REFERENCE_INVENTORY_UNCOVERED' and f['target_ref'] in prepared['facts'] and prepared['facts'][f['target_ref']]['name'] == 'Drive ECU' for f in findings)
    # Keep the parent population at three while binding Drive ECU to a distinct device.
    # The failure must therefore come from membership, not merely a wrong total.
    foreign = deepcopy(candidate); parent = foreign['devices'][0]['source_fact_ids'].pop(0)
    foreign['devices'].append({'id':'other-ecu','name':'Andere ECU','kind':'CONTROLLER','quantity':1,
        'source_fact_ids':[parent],'rationale':'Separater Teilnehmer'})
    with pytest.raises(ValueError, match='Abgedecktes Listenmitglied'):
        intake._validate_reference_inventory(foreign, prepared, [])

@pytest.mark.parametrize('which', ['foreign_project','parent','member','scope','role','confirmation','stale_group','duplicate'])
def test_forged_decisions_never_grant_coverage(which):
    value, _ = fixture(); a = value['answers'][0]; expected = current_project_id()
    if which == 'foreign_project': value['project_id'] = 'foreign-' + uuid4().hex
    if which == 'parent': a['parent_fact_id'] = 'forged'
    if which == 'member': a['member_fact_id'] = 'forged'
    if which == 'scope': a['source_context'] = ['Other system']
    if which == 'role': a['role'] = 'SENSOR'
    if which == 'confirmation': a['coverage_confirmed'] = False
    if which == 'stale_group': a['coverage_group_id'] = '0'*64
    if which == 'duplicate': value['answers'].append(deepcopy(a))
    with pytest.raises(ValueError): intake.reviewed_document_evidence(prompt(value), expected_project_id=expected)

def test_unconfirmed_partial_and_legacy_coverage_remain_unknown():
    for count in (0, 1, 2):
        value, _ = fixture(); value['answers'] = value['answers'][:count]
        result = intake.reviewed_document_evidence(prompt(value), expected_project_id=current_project_id())
        assert result['quantity_analysis']['roles']['ecus']['state'] == 'UNKNOWN'
    value, _ = fixture(); value['answers'] = [{'coverage_confirmed': True}]
    result = intake.reviewed_document_evidence(prompt(value), expected_project_id=current_project_id())
    assert result['quantity_analysis']['roles']['ecus']['state'] == 'UNKNOWN'
    assert result['answers'] == []

@pytest.mark.parametrize('source', [
    'ECUs:\n- Drive ECU\n',
    'ECUs: 3\nECUs:\n- optional Drive ECU\n',
    'ECUs: 3\nECUs:\n- zusätzlicher Drive ECU\n',
    'ECUs: 3\nECUs:\n- Beispiel Drive ECU\n',
    '# Anlage A\nECUs: 3\n# Anlage B\nECUs:\n- Drive ECU\n',
    'ECUs: 3\nECUs: 4\nECUs:\n- Drive ECU\n',
])
def test_unbound_optional_foreign_or_ambiguous_never_offers_automatic_coverage(source):
    units = intake.document_component_sources(intake.document_source_references(source))
    facts = [{'name':u['text'].lstrip('- ').rstrip('.'),'kind':u['policy']['kind'],'role':u['policy']['role'],
              'quantity':u['policy']['quantity'],'source_quote':u.get('source_quote',u['text']),'source_context':u['source_context']}
             for u in units if u['policy']]
    assert not intake.document_quantity_analysis(source, facts)['coverage_groups']

@pytest.mark.parametrize('which', ['source_hash','parser_revision'])
def test_source_or_parser_revision_invalidates_previous_decision(which, monkeypatch):
    value, _ = fixture()
    if which == 'source_hash':
        value['source_text'] += '\nNew requirement'
        value['source_sha256'] = hashlib.sha256(value['source_text'].encode()).hexdigest()
        value['source_chars'] = len(value['source_text'])
    else:
        monkeypatch.setattr(intake, 'DOCUMENT_QUANTITY_PARSER_VERSION', 'inventory-source-other-revision')
    with pytest.raises(ValueError):
        intake.reviewed_document_evidence(prompt(value), expected_project_id=current_project_id())
