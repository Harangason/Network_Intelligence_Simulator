"""Lossless source-context lookup without repeated full-document scans."""
from hashlib import sha256
from pathlib import Path

from backend.nis.agent.orchestration import project_intake as intake


def test_unconfirmed_quantity_slots_remain_batched_without_literal_device_names():
    import json
    from backend.tests.test_reference_design import fixture_request
    from backend.nis.agent.orchestration import local_reasoner as planner

    request = fixture_request(controller_count=3)
    source, encoded = request['prompt'].split('\n- Dokument-Geräte: ', 1)
    envelope = json.loads(encoded)
    source = source.replace('Controller (ECU)', 'Controller')
    for collection in ('facts', 'devices'):
        for row in envelope[collection]:
            if row['role'] == 'CONTROLLER':
                row['name'] = 'Controller'
                row['source_quote'] = '3 Controller'
    envelope.update(source_text=source, source_chars=len(source),
                    source_sha256=sha256(source.encode()).hexdigest(), technologies=[])
    request['prompt'] = source + '\n- Dokument-Geräte: ' + json.dumps(envelope, ensure_ascii=False)
    prepared = intake.prepare_reference_design(request)
    fact_id = next(key for key, row in prepared['facts'].items() if row['role'] == 'CONTROLLER')
    slots = [row['name'] for row in prepared['catalog']['source_devices']
             if row['evidence']['source_quote'] == '3 Controller']
    assert len(slots) == 3
    assert intake.reference_inventory_source_names(prepared, fact_id) == []
    assert planner._reference_declared_instances(prepared, prepared['facts'])[0] == []
    target = dict(fact_id=fact_id, member=None, names=slots, minimum_rows=3,
                  max_rows=3, proposed_names=True)
    schema = planner._reference_schema_for_stage(prepared, {'devices'}, inventory_target=target)
    for slot in slots:
        definition = schema['properties']['inventory_choices']['properties'][slot]
        choices = definition.get('anyOf', [definition])
        new = next(row for row in choices if row['properties']['choice_kind']['enum'] == ['NEW_CONTROLLER'])
        assert 'enum' not in new['properties']['name']
    assert prepared['canonical_writes'] is False


def test_unrelated_source_rows_do_not_prepare_other_protocol_aliases():
    visited = []

    class ObservedAlias(str):
        def translate(self, table):
            visited.append(str(self))
            return super().translate(table)

    profiles = [{'id': 'lin', 'aliases': []}, {'id': 'can_fd', 'aliases': [ObservedAlias('CAN-FD')]}]
    assert not intake.document_registered_transport_citation('lin', 'Eine reine Funktionsanforderung.', profiles=profiles)
    assert visited == []
    assert not intake.document_registered_transport_citation('can', '10 CAN-FD', profiles=profiles)
    assert visited  # A real candidate still performs the complete richer-variant check.
    assert intake.document_registered_transport_citation('can_fd', '10 CAN-FD', profiles=profiles)


def test_transport_evidence_builds_the_complete_context_map_once(monkeypatch):
    prefix = '# Fahrzeug\n## Baugruppe\n'
    source = '### System A\n25 LIN\n### System B\n25 LIN\n'
    original = intake.document_source_contexts
    complete_scans = []

    def observed(text):
        if text == prefix + source:
            complete_scans.append(text)
        return original(text)

    monkeypatch.setattr(intake, 'document_source_contexts', observed)
    rows = intake.document_technology_source_evidence(source, scope_prefix=prefix)
    assert len(complete_scans) == 1, 'each row must reuse the same complete-source context map'
    assert [(row['technology_id'], row['source_quote'], row['source_context']) for row in rows] == [
        ('lin', '25 LIN', ['Fahrzeug', 'Baugruppe', 'System A']),
        ('lin', '25 LIN', ['Fahrzeug', 'Baugruppe', 'System B']),
    ]
    for row in rows:
        assert source[row['source_offset']:].startswith(row['source_quote'])


def test_transport_quantity_heading_reads_identity_without_expanding_profile(monkeypatch):
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    original = DEFAULT_TECHNOLOGY_REGISTRY.profile
    selections = []

    def observed(name, *args, **kwargs):
        selections.append(kwargs.get('fields'))
        return original(name, *args, **kwargs)

    monkeypatch.setattr(DEFAULT_TECHNOLOGY_REGISTRY, 'profile', observed)
    assert intake._document_context_heading('25 LIN') is False
    assert intake._document_context_heading('3 NochUnbekannterBereich') is True
    assert selections and all(fields == ('id',) for fields in selections)


def test_original_neu9_citations_keep_conflicts_and_refresh_changed_sources():
    source_file = Path(__file__).resolve().parents[2] / 'docs/implementation-workloads/document-function-owner-cross-reference-20261017/reference-source-review/neu 9.txt'
    raw = source_file.read_bytes()
    assert sha256(raw).hexdigest() == '32c864c91ac85c2884ef0c3c9e62456e6ade59cc2a22cae384bdfe5a2e2eff60'
    source = raw.decode('utf-8')
    rows = intake.document_technology_source_evidence(source)
    assert {row['technology_id'] for row in rows} == {'lin', 'can_fd', 'ethernet'}
    assert any('25 LIN' in row['source_quote'] for row in rows if row['technology_id'] == 'lin')
    assert any('20 LIN' in row['source_quote'] for row in rows if row['technology_id'] == 'lin')
    assert all(source[row['source_offset']:].startswith(row['source_quote']) for row in rows)
    assert rows == intake.document_technology_source_evidence(source)
    changed = intake.document_technology_source_evidence(source.replace('25 LIN', '30 LIN'))
    assert any('30 LIN' in row['source_quote'] for row in changed)
    assert not any('25 LIN' in row['source_quote'] for row in changed)
    assert any('25 LIN' in row['source_quote'] for row in rows)
