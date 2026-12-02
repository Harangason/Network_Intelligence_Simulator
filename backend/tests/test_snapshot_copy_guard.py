"""Snapshot contents, provenance and source immutability."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest
from backend.nis.infrastructure.storage.saved_storage import ProjectArtifactStore


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str, allow_nan=False).encode('utf-8')


def digest(value):
    return sha256(value).hexdigest()


class CustomValue:
    def __str__(self): return 'custom'


def make_bundle(variant):
    code = 'def f(x): return x'
    block = {'source_code': code, 'source_sha256': digest(code.encode())}
    defaults = {'lin': {'rate': 19200}}
    owner = {'technology_defaults': defaults, 'defaults_source': {'owner': 'catalog'}, 'seed': 4}
    bundle = {'project_id': 'snapshot-test', 'generated_at': 'ignored',
              'workflow': {'parameters': owner},
              'project_data': {'engineering_signal_behaviors': [
                  {'behavior_type': 'FUNCTION_BLOCK', 'parameters': {'function_block': block}}]}}
    if variant == 'no_workflow': bundle.pop('workflow')
    elif variant == 'no_parameters': bundle['workflow'].pop('parameters')
    elif variant == 'empty': bundle['workflow']['parameters'] = {}
    elif variant == 'parameter_alias': bundle['same_parameters'] = owner
    elif variant == 'catalog_alias': bundle['shared_catalog'] = defaults
    elif variant == 'catalog_to_owner': defaults['owner'] = owner
    elif variant == 'catalog_cycle': defaults['loop'] = defaults
    elif variant == 'custom': defaults['other'] = CustomValue()
    return bundle, owner, defaults, block


def expected(variant, block):
    defaults = {}
    if variant not in ('no_workflow', 'no_parameters', 'empty'):
        catalog = {'lin': {'rate': 19200}}
        if variant == 'catalog_to_owner': catalog['owner'] = {'seed': 4}
        if variant == 'custom': catalog['other'] = 'custom'
        defaults = {'technology_defaults': catalog, 'defaults_source': {'owner': 'catalog'}}
    references = {'owner': 'TechnologyProfile', 'definition_sha256': digest(encode(defaults)),
                  'technology_ids': (['lin', 'owner'] if variant == 'catalog_to_owner' else
                                     ['lin', 'other'] if variant == 'custom' else
                                     ['lin'] if defaults else []),
                  'storage': 'Original NIS catalog; not copied into the project'}
    project = {'project_id': 'snapshot-test',
               'project_data': {'engineering_signal_behaviors': [
                   {'behavior_type': 'FUNCTION_BLOCK', 'parameters': {'function_block': block}}]},
               'default_references': references}
    if variant != 'no_workflow':
        project['workflow'] = {} if variant == 'no_parameters' else {
            'parameters': {} if variant == 'empty' else {'seed': 4}}
    if variant == 'parameter_alias': project['same_parameters'] = {'seed': 4}
    if variant == 'catalog_alias': project['shared_catalog'] = {'lin': {'rate': 19200}}
    project_bytes = encode(project)
    revision = digest(project_bytes)
    def ref(path, content): return {'path': path, 'sha256': digest(content), 'bytes': len(content)}
    source = block['source_code'].encode('utf-8')
    definition = encode(block)
    blocks = [{'source': ref(f'logic/blocks/{digest(source)}/source.py', source),
               'definition': ref(f'logic/blocks/{digest(source)}/definitions/{digest(definition)}.json', definition)}]
    manifest = {'schema_version': 1, 'project_id': 'snapshot-test', 'revision': revision,
                'model_authority': 'Canonical project database',
                'project': ref(f'revisions/{revision}/project.nis-project.json', project_bytes),
                'function_blocks': blocks,
                'directories': {'revisions': 'revisions/', 'function_code': 'logic/blocks/',
                                'simulation_values_and_captures': 'runs/', 'original_imported_traces': 'trace-imports/'},
                'default_references': references}
    return project_bytes, manifest, source, definition


@pytest.mark.parametrize('variant', ['normal', 'no_workflow', 'no_parameters', 'empty', 'parameter_alias',
                                      'catalog_alias', 'catalog_to_owner', 'catalog_cycle', 'custom'])
def test_snapshot_has_exact_project_manifest_and_preserves_input(variant):
    bundle, owner, defaults, block = make_bundle(variant)
    original = deepcopy(bundle)
    store = object.__new__(ProjectArtifactStore)
    store.project_id = 'snapshot-test'
    writes = []
    def stage(path, content, *, immutable=True):
        writes.append((path, content, immutable))
        return {'path': path, 'sha256': digest(content), 'bytes': len(content)}
    store.stage = stage
    if variant == 'catalog_cycle':
        with pytest.raises(ValueError, match='Circular reference detected'):
            store.stage_snapshot(bundle)
        assert not writes
    else:
        manifest = store.stage_snapshot(bundle)
        project_bytes, expected_manifest, source, definition = expected(variant, block)
        assert manifest == expected_manifest
        revision = manifest['revision']
        assert writes == [(f'revisions/{revision}/project.nis-project.json', project_bytes, True),
                          (manifest['function_blocks'][0]['source']['path'], source, True),
                          (manifest['function_blocks'][0]['definition']['path'], definition, True),
                          (f'revisions/{revision}/manifest.json', encode(manifest), True),
                          ('manifest.json', encode(manifest), False)]
    assert bundle['project_id'] == original['project_id'] and bundle['generated_at'] == 'ignored'
    assert bundle['project_data'] == original['project_data']
    assert owner['seed'] == 4 and owner['technology_defaults'] is defaults
    assert owner['defaults_source'] == {'owner': 'catalog'}
    assert defaults['lin'] == {'rate': 19200}
    if variant == 'parameter_alias': assert bundle['same_parameters'] is owner
    if variant == 'catalog_alias': assert bundle['shared_catalog'] is defaults
    if variant == 'catalog_to_owner': assert defaults['owner'] is owner
    if variant == 'catalog_cycle': assert defaults['loop'] is defaults
    if variant == 'custom': assert isinstance(defaults['other'], CustomValue)
    if variant not in ('catalog_to_owner', 'catalog_cycle', 'custom'): assert bundle == original
