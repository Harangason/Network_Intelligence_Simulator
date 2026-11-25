"""Tests für scripts/app_update.py: Versionsvergleich und sichere Update-Entscheidung."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "app_update.py"
spec = importlib.util.spec_from_file_location("app_update", SCRIPT)
app_update = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules["app_update"] = app_update
spec.loader.exec_module(app_update)


def run(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def commit_version(repo: Path, version: str, message: str) -> None:
    (repo / "VERSION").write_text(version + "\n", encoding="utf-8")
    run(repo, "add", "VERSION")
    run(repo, "commit", "-q", "-m", message)


@pytest.fixture()
def repos(tmp_path: Path):
    remote = tmp_path / "remote.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    upstream = tmp_path / "upstream"
    run(tmp_path, "clone", "-q", str(remote), str(upstream))
    for repo in (upstream,):
        run(repo, "config", "user.email", "t@example.com")
        run(repo, "config", "user.name", "Test")
        run(repo, "checkout", "-q", "-b", "main")
    (upstream / "app.txt").write_text("a\n", encoding="utf-8")
    run(upstream, "add", "app.txt")
    commit_version(upstream, "1.0.0", "start")
    run(upstream, "push", "-q", "origin", "main")
    local = tmp_path / "local"
    run(tmp_path, "clone", "-q", "-b", "main", str(remote), str(local))
    run(local, "config", "user.email", "t@example.com")
    run(local, "config", "user.name", "Test")
    return upstream, local


def test_compare_versions():
    assert app_update.compare_versions("1.10.0", "1.9.9") == 1
    assert app_update.compare_versions("1.0.0", "1.0.0") == 0
    assert app_update.compare_versions(None, "0.0.1") == -1
    assert app_update.compare_versions("2.0.0", "kaputt") == 1


def test_up_to_date(repos):
    _, local = repos
    state = app_update.check(local)
    assert state["current"] == "1.0.0" and state["remote"] == "1.0.0"
    assert not state["available"] and state["reason"] == "aktuell"


def test_newer_version_is_applied_and_deployed(repos, tmp_path):
    upstream, local = repos
    commit_version(upstream, "1.1.0", "neu")
    run(upstream, "push", "-q", "origin", "main")
    state = app_update.check(local)
    assert state["available"] and state["canApply"] and state["behind"] == 1
    marker = tmp_path / "deployed.txt"
    deploy = [sys.executable, "-c", f"open(r'{marker}', 'w').write('ok')"]
    result = app_update.apply(state, local, deploy, tmp_path / "state")
    assert result["applied"] and result["current"] == "1.1.0" and result["deploy"] == "ok"
    assert marker.read_text() == "ok"


def test_local_changes_block_update(repos, tmp_path):
    upstream, local = repos
    commit_version(upstream, "1.1.0", "neu")
    run(upstream, "push", "-q", "origin", "main")
    (local / "app.txt").write_text("lokal geändert\n", encoding="utf-8")
    state = app_update.check(local)
    assert state["available"] and not state["canApply"]
    assert "Lokale Änderungen" in state["reason"]
    result = app_update.apply(state, local, None, tmp_path / "state")
    assert not result["applied"]
    assert (local / "app.txt").read_text(encoding="utf-8") == "lokal geändert\n"


def test_local_commits_block_update(repos):
    upstream, local = repos
    commit_version(upstream, "1.1.0", "neu")
    run(upstream, "push", "-q", "origin", "main")
    (local / "eigen.txt").write_text("x\n", encoding="utf-8")
    run(local, "add", "eigen.txt")
    run(local, "commit", "-q", "-m", "eigene Arbeit")
    state = app_update.check(local)
    assert state["available"] and not state["canApply"]
    assert "Lokale Commits" in state["reason"]


def test_local_newer_than_github(repos):
    _, local = repos
    commit_version(local, "1.2.0", "lokal neuer")
    state = app_update.check(local)
    assert not state["available"] and state["reason"] == "Lokaler Stand ist neuer als GitHub"


def test_missing_remote_version_is_not_an_update(tmp_path):
    remote = tmp_path / "remote.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    local = tmp_path / "local"
    run(tmp_path, "clone", "-q", str(remote), str(local))
    run(local, "config", "user.email", "t@example.com")
    run(local, "config", "user.name", "Test")
    run(local, "checkout", "-q", "-b", "main")
    (local / "a.txt").write_text("a", encoding="utf-8")
    run(local, "add", "a.txt")
    run(local, "commit", "-q", "-m", "ohne Version")
    run(local, "push", "-q", "origin", "main")
    (local / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    state = app_update.check(local)
    assert state["remote"] is None and not state["available"]
