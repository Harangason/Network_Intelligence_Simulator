"""Host-only model-policy regressions; no Docker mutation or inference."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def isolated_model_policy(monkeypatch):
    """Each policy scenario owns its explicit roles, not the host's settings."""
    for key in list(os.environ):
        if key.startswith(('LOCAL_AI_', 'NIS_EMBEDDING_')) or key == 'NIS_LOCAL_TOKENIZER_URL':
            monkeypatch.delenv(key, raising=False)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_embedding_model_binding_preserves_task_prefix_bytes(monkeypatch):
    gate = load('embedding_gate', 'scripts/run-release-gate.py')
    monkeypatch.setenv('NIS_EMBEDDING_PROVIDER', 'ollama')
    monkeypatch.setenv('NIS_EMBEDDING_DOCUMENT_PREFIX', 'search_document: ')
    monkeypatch.setenv('NIS_EMBEDDING_QUERY_PREFIX', 'search_query: ')
    environment = gate.local_ai_model_environment()
    assert environment['NIS_EMBEDDING_DOCUMENT_PREFIX'] == 'search_document: '
    assert environment['NIS_EMBEDDING_QUERY_PREFIX'] == 'search_query: '


def test_embedding_space_and_generation_roles_are_forwarded_independently(monkeypatch):
    settings = {'LOCAL_AI_MODEL':'qwen3.5:9b', 'LOCAL_AI_FAST_MODEL':'llama3.1:8b',
        'NIS_EMBEDDING_PROVIDER':'ollama', 'NIS_EMBEDDING_BASE_URL':'http://own-embedding:11434/v1',
        'NIS_EMBEDDING_MODEL':'nomic-embed-text:latest', 'NIS_EMBEDDING_REVISION':'a'*64,
        'NIS_EMBEDDING_DIMENSIONS':'768', 'NIS_EMBEDDING_CONTEXT_TOKENS':'2048',
        'NIS_EMBEDDING_NUM_GPU':'0', 'NIS_EMBEDDING_DOCUMENT_PREFIX':'search_document: ',
        'NIS_EMBEDDING_QUERY_PREFIX':'search_query: ', 'NIS_EMBEDDING_MIN_SIMILARITY':'0.5'}
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv('LOCAL_AI_API_KEY', 'private-credential-not-forwarded')
    gate = load('embedding_and_generation_gate', 'scripts/run-release-gate.py')
    environment = gate.local_ai_model_environment()
    assert environment == settings
    arguments = gate.local_ai_model_arguments(environment)
    assert arguments[::2] == ['-e'] * len(settings)
    assert dict(value.split('=', 1) for value in arguments[1::2]) == settings


def test_explicit_existing_model_keys_reach_release_docker_arguments_without_secrets(monkeypatch):
    gate = load('model_gate', 'scripts/run-release-gate.py')
    monkeypatch.setenv('LOCAL_AI_MODEL', 'qwen3.8:27b')
    monkeypatch.setenv('LOCAL_AI_FAST_MODEL', 'qwen3.8:27b')
    monkeypatch.setenv('LOCAL_AI_API_KEY', 'authored-secret-that-must-not-be-forwarded')
    helper = getattr(gate, 'local_ai_model_environment', None)
    assert callable(helper), 'Canonical release must preserve explicitly requested model configuration.'
    environment = helper()
    assert environment == {'LOCAL_AI_MODEL': 'qwen3.8:27b', 'LOCAL_AI_FAST_MODEL': 'qwen3.8:27b'}
    assert gate.local_ai_model_arguments(environment) == [
        '-e', 'LOCAL_AI_MODEL=qwen3.8:27b', '-e', 'LOCAL_AI_FAST_MODEL=qwen3.8:27b']


def test_absent_model_overrides_preserve_existing_image_defaults(monkeypatch):
    gate = load('model_gate_defaults', 'scripts/run-release-gate.py')
    monkeypatch.delenv('LOCAL_AI_MODEL', raising=False)
    monkeypatch.setenv('LOCAL_AI_FAST_MODEL', '   ')
    helper = getattr(gate, 'local_ai_model_environment', None)
    assert callable(helper)
    assert helper() == {} and gate.local_ai_model_arguments(helper()) == []


def test_explicit_read_only_tokenizer_endpoint_reaches_same_retained_stack(monkeypatch):
    gate = load('model_gate_tokenizer', 'scripts/run-release-gate.py')
    monkeypatch.delenv('LOCAL_AI_MODEL', raising=False)
    monkeypatch.delenv('LOCAL_AI_FAST_MODEL', raising=False)
    endpoint = 'http://host.docker.internal:13503/tokenize-chat'
    monkeypatch.setenv('NIS_LOCAL_TOKENIZER_URL', endpoint)
    environment = gate.local_ai_model_environment()
    assert environment == {'NIS_LOCAL_TOKENIZER_URL': endpoint}
    assert gate.local_ai_model_arguments(environment) == ['-e', 'NIS_LOCAL_TOKENIZER_URL=' + endpoint]


@pytest.mark.parametrize('actual,allow', [('llama3.1:8b', False), ('qwen3.8:27b', True)])
def test_retained_stack_reuse_checks_actual_configured_model_environment(actual, allow):
    delivery = load('model_delivery', 'scripts/release-and-deploy.py')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'receipt.json'
        names = {'app': 'nis-e2e-app-a', 'db': 'nis-e2e-db-a',
                 'network': 'nis-e2e-network-a', 'runtime': 'nis-e2e-runtime-a'}
        receipt = {'status': 'PREPARED', 'initial_source_sha256': 's', 'initial_commit_id': 'c',
                   'image_id': 'sha256:image', 'containers': names, 'base_url': 'http://127.0.0.1:12345'}
        path.write_text(json.dumps(receipt), encoding='utf8')
        app = {'Name': '/' + names['app'], 'Image': 'sha256:image', 'State': {'Status': 'running'},
               'Config': {'Labels': {'networkis.test': 'disposable'}, 'Env': ['LOCAL_AI_BASE_URL=ai',
                   'DATABASE_URL=postgresql://nis_test:authored@test-db:5432/nis_test_e2e',
                   'LOCAL_AI_MODEL=qwen3.8:27b', 'LOCAL_AI_FAST_MODEL=' + actual]},
               'Mounts': [{'Name': names['runtime'], 'Destination': '/app/var/data'}],
               'NetworkSettings': {'Networks': {names['network']: {}},
                   'Ports': {'13500/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '12345'}]}}}
        db = {**app, 'Name': '/' + names['db']}
        ready = io.StringIO('{}'); ready.status = 200
        build = io.StringIO(json.dumps({'source_sha256': 's', 'commit_id': 'c'}))
        with (patch.object(delivery.subprocess, 'check_output', side_effect=['a\nb', json.dumps([app, db])]),
              patch.object(delivery, 'urlopen', side_effect=[ready, build]),
              patch.object(delivery.subprocess, 'run') as mutation):
            def reuse():
                return delivery.prepared_stack('docker', [path], 's', 'c', prepare=True, keep=False,
                    ai_url='ai', model_environment={'LOCAL_AI_MODEL': 'qwen3.8:27b',
                                                  'LOCAL_AI_FAST_MODEL': 'qwen3.8:27b'})
            if allow:
                assert reuse() == (path, receipt)
            else:
                with pytest.raises(RuntimeError, match='retained test stack'):
                    reuse()
            mutation.assert_not_called()
