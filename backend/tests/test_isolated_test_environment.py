"""Resolved Docker executable must accompany the canonical disposable DSN."""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys


def test_resolved_docker_is_exported_with_only_the_owned_test_database(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root/'scripts'))
    path = root/'scripts/run-isolated-tests.py'
    spec = importlib.util.spec_from_file_location('isolated_environment_under_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    docker = 'owned-docker-executable'
    monkeypatch.setattr(module, 'docker_executable', lambda: docker)
    monkeypatch.delenv('NIS_TEST_DOCKER', raising=False)
    monkeypatch.setenv('DATABASE_URL', 'postgresql://product:unused@127.0.0.1:1/networkis')
    monkeypatch.setenv('ENGINEERING_TEST_DATABASE_URL', 'postgresql://foreign:unused@127.0.0.1:1/foreign')
    monkeypatch.setattr(sys, 'argv', [str(path), '--image', 'sha256:'+'a'*64, '--', 'backend/tests/test_example.py', '-q'])
    monkeypatch.setattr(module.subprocess, 'check_output', lambda *a, **kw: 'sha256:'+'a'*64)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[0] == docker:
            if command[1] == 'inspect':
                return SimpleNamespace(returncode=0, stdout=json.dumps([{'NetworkSettings': {'Ports': {
                    '5432/tcp': [{'HostPort': '59999'}]}}}]))
            return SimpleNamespace(returncode=0, stdout='')
        environment = kwargs['env']
        assert environment['NIS_TEST_DOCKER'] == docker
        assert environment['DATABASE_URL'] == environment['ENGINEERING_TEST_DATABASE_URL']
        assert '@127.0.0.1:59999/nis_test_' in environment['DATABASE_URL']
        assert environment['NIS_TEST_DB_CONTAINER'].startswith('nis-test-db-')
        assert environment['NUMERIC_ACCELERATOR'] == 'cpu'
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(module.subprocess, 'run', run)
    assert module.main() == 0
    assert calls[-1][:3] == [docker, 'rm', '-f']
