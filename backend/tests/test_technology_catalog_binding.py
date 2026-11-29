"""Metadata cost, complete fingerprints, invalidation and source preservation."""
from copy import deepcopy
from hashlib import sha256
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from backend.nis import communication
from backend.nis.communication.registry import TechnologyRegistry
from backend.nis.communication.core.models import TechnologyProfile
from backend.nis.agent.orchestration import project_intake as intake


def definition(label, **extra):
    return {'label': label, 'layer': 'DATA_LINK', 'implementation_status': 'PLANNED',
            'rate_model': {'fields': []}, **extra}


def registry():
    result = TechnologyRegistry()
    result.register_profile('meta_bus', definition('Méta Bus', aliases=['MBUS'],
        metadata_integer=2**64, parameter_schema={'native_rate': {
            'label': 'Rate', 'type': 'number', 'value_role': 'CONFIGURATION'}}))
    result.register_profile('meta_fd', definition('Méta FD', aliases=['MBUS FD']))
    return result


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def expected_binding(value):
    profiles = value.profiles()
    return {'technology_ids': sorted(row['id'] for row in profiles),
            'technology_catalog_sha256': digest(profiles),
            'technology_parameter_roles_sha256': digest({
                row['id']: value.parameter_roles(row['id']) for row in profiles})}


def test_citation_and_counting_do_not_copy_full_technical_definitions(monkeypatch):
    current = registry()
    monkeypatch.setattr(communication, 'DEFAULT_TECHNOLOGY_REGISTRY', current)
    source = 'Kommunikationssysteme:\n7 MBUS Netze\n5 MBUS Netze\nMBUS FD\n'
    expected = intake.document_technology_source_evidence(source)
    technologies = [{'name': row['technology_id'], 'kind': 'TRANSPORT',
                     'source_quote': row['source_quote'], 'source_context': row['source_context']}
                    for row in expected]
    source_hash = sha256(source.encode()).hexdigest()
    expected_conflicts = intake.document_technology_quantity_conflicts(technologies, source_hash, source)
    assert {row['technology_id'] for row in expected} == {'meta_bus', 'meta_fd'}
    assert len(expected_conflicts) == 1

    def forbidden_copy(self):
        raise AssertionError('A citation lookup must not copy full simulation definitions.')

    monkeypatch.setattr(TechnologyProfile, 'to_dict', forbidden_copy)
    assert intake.document_technology_source_evidence(source) == expected
    assert intake.document_technology_quantity_conflicts(technologies, source_hash, source) == expected_conflicts
    current.register_profile('meta_new', definition('New Meta', aliases=['NEWBUS']))
    fresh = intake.document_technology_source_evidence('Kommunikation:\nNEWBUS\n')
    assert [row['technology_id'] for row in fresh] == ['meta_new']


def test_projected_profiles_accept_iterators_and_remain_detached():
    current = registry()
    expected = [{key: row[key] for key in ('id', 'aliases')} for row in current.profiles()]
    actual = current.profiles(fields=(key for key in ('id', 'aliases')))
    assert actual == expected
    actual[0]['aliases'].append('CALLER_MUTATION')
    assert current.profiles(fields=('id', 'aliases')) == expected


def test_catalog_fingerprints_match_full_unicode_and_integer_content_without_recopy(monkeypatch):
    current = registry()
    expected = expected_binding(current)
    original = TechnologyProfile.to_dict
    calls = []

    def counted(self):
        calls.append(self.id)
        return original(self)

    monkeypatch.setattr(TechnologyProfile, 'to_dict', counted)
    first = current.catalog_binding()
    assert first == expected and len(calls) == 2
    first['technology_ids'].clear()
    for _ in range(10):
        assert current.catalog_binding() == expected
    assert len(calls) == 2
    current.register_profile('meta_new', definition('New Meta'))
    latest = current.catalog_binding()
    assert len(calls) == 5
    assert latest == expected_binding(current)
    assert latest['technology_catalog_sha256'] != expected['technology_catalog_sha256']


def test_generated_update_invalidates_aliases_and_parameter_role_fingerprint():
    current = TechnologyRegistry()
    generated = definition('Generated Meta', id='generated_meta',
        knowledge_origin='GENERATED_TECHNOLOGY_PACK', aliases=['OLDMETA'],
        parameter_schema={'device_source': {'label': 'Source', 'type': 'text'}})
    current.register_generated_profile(generated)
    first = current.catalog_binding()
    current.register_generated_profile({**generated, 'aliases': ['NEWMETA'],
        'parameter_schema': {'native_rate': {'label': 'Rate', 'type': 'number',
                                            'value_role': 'CONFIGURATION'}}})
    latest = current.catalog_binding()
    assert latest == expected_binding(current)
    assert latest['technology_parameter_roles_sha256'] != first['technology_parameter_roles_sha256']
    assert latest['technology_catalog_sha256'] != first['technology_catalog_sha256']
    assert current.normalize_id('NEWMETA') == 'generated_meta'
    assert current.normalize_id('OLDMETA') != 'generated_meta'
    other = TechnologyRegistry()
    other.register_generated_profile({**generated, 'aliases': ['THIRDMETA']})
    assert other.catalog_binding() != latest


def test_registry_drift_during_fingerprint_does_not_publish_a_stale_snapshot(monkeypatch):
    current = registry()
    original = current.profiles

    def changing_profiles(*, fields=None):
        result = original(fields=fields)
        current.register_profile('meta_changed', definition('Changed during binding'))
        return result

    with monkeypatch.context() as patch:
        patch.setattr(current, 'profiles', changing_profiles)
        with pytest.raises(ValueError, match='registry changed'):
            current.catalog_binding()
    assert current.catalog_binding() == expected_binding(current)


@pytest.mark.parametrize('reader_kind', ['catalog_binding', 'profiles'])
@pytest.mark.parametrize('rollback', [False, True])
def test_generated_replacement_and_snapshot_share_one_atomic_boundary(monkeypatch, reader_kind, rollback):
    current = TechnologyRegistry()
    original = definition('Generated Atomic Meta', id='atomic_meta',
        knowledge_origin='GENERATED_TECHNOLOGY_PACK', aliases=['OLDMETA'])
    current.register_generated_profile(original)
    before = current.catalog_binding()
    replacement = {**deepcopy(original), 'aliases': ['NEWMETA']}
    midpoint, proceed, reader_entered, reader_finished = Event(), Event(), Event(), Event()
    register_defaults = current.register_defaults

    def paused_registration(definitions):
        # The existing generated-pack implementation has removed its old maps
        # and has not yet incremented the revision or installed the replacement.
        midpoint.set()
        assert proceed.wait(5), 'Test coordinator did not release its own writer.'
        if rollback:
            raise ValueError('Controlled generated-pack rejection')
        return register_defaults(definitions)

    def read_snapshot():
        reader_entered.set()
        try:
            return current.catalog_binding() if reader_kind == 'catalog_binding' else current.profiles(fields=('id', 'aliases'))
        finally:
            reader_finished.set()

    monkeypatch.setattr(current, 'register_defaults', paused_registration)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(current.register_generated_profile, replacement)
        assert midpoint.wait(5)
        reader = pool.submit(read_snapshot)
        assert reader_entered.wait(5)
        try:
            assert not reader_finished.wait(0.25), 'An in-flight mutation exposed an old cache or a partial catalog.'
        finally:
            proceed.set()
        if rollback:
            with pytest.raises(ValueError, match='Controlled generated-pack rejection'):
                writer.result(timeout=5)
        else:
            writer.result(timeout=5)
        actual = reader.result(timeout=5)
    if reader_kind == 'catalog_binding':
        assert actual == expected_binding(current)
        assert (actual == before) is rollback
    else:
        assert actual == current.profiles(fields=('id', 'aliases'))
        assert bool('OLDMETA' in actual[0]['aliases']) is rollback
        assert bool('NEWMETA' in actual[0]['aliases']) is not rollback
