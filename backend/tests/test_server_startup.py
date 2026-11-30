from __future__ import annotations

import importlib.util
import json
import base64
import shutil
import socket
import subprocess
import sys
import threading
from io import BytesIO, StringIO
from pathlib import Path

import pytest
import psycopg

from backend.nis.app import create_app
from backend.nis.app.__main__ import ExclusiveThreadedWSGIServer
from backend.nis.app.__main__ import _exclusive_listener
from backend.nis.app.__main__ import _server_settings
from backend.nis.interfaces.http import engineering as engineering_api
from backend.nis.infrastructure.persistence import db as engineering_db
from backend.nis.infrastructure.persistence import schema as engineering_schema


ROOT = Path(__file__).resolve().parents[2]
LAUNCHER_SPEC = importlib.util.spec_from_file_location(
    "communication_simulator_launcher",
    ROOT / "generate_realistic_communication_tool.py",
)
assert LAUNCHER_SPEC and LAUNCHER_SPEC.loader
LAUNCHER = importlib.util.module_from_spec(LAUNCHER_SPEC)
LAUNCHER_SPEC.loader.exec_module(LAUNCHER)


class _RunningProcess:
    returncode = 0

    @staticmethod
    def poll() -> None:
        return None


class _JsonResponse(BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def test_health_exposes_launcher_instance_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIMULATOR_INSTANCE_ID", "test-instance")

    response = create_app(testing=True).test_client().get("/api/health")

    payload = response.get_json()
    assert payload["instance_id"] == "test-instance"
    assert payload["runtime"]["cpu"]["logical_cores"] >= 1
    assert payload["runtime"]["ai"]["local_model"]
    assert payload["jobs"]["max_workers"] >= 1


def test_launcher_rejects_an_occupied_port() -> None:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.listen()
    try:
        with pytest.raises(SystemExit, match="bereits von einem anderen Prozess"):
            LAUNCHER._ensure_port_available("127.0.0.1", port, "Testdienst")
    finally:
        listener.close()


def test_production_listener_cannot_be_stolen_by_a_second_reusing_socket():
    with _exclusive_listener("127.0.0.1", 0) as listener:
        listener.listen()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as second:
            second.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with pytest.raises(OSError):
                second.bind(listener.getsockname())


def test_readiness_check_rejects_a_foreign_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        LAUNCHER,
        "urlopen",
        lambda *_args, **_kwargs: _JsonResponse(b'{"instance_id":"foreign"}'),
    )

    assert not LAUNCHER._wait_for_url(
        "http://127.0.0.1/health",
        _RunningProcess(),
        timeout_s=0.01,
        expected_instance_id="ours",
    )


def test_readiness_check_accepts_its_own_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        LAUNCHER,
        "urlopen",
        lambda *_args, **_kwargs: _JsonResponse(b'{"instance_id":"ours"}'),
    )

    assert LAUNCHER._wait_for_url(
        "http://127.0.0.1/health",
        _RunningProcess(),
        timeout_s=0.01,
        expected_instance_id="ours",
    )


def test_launcher_command_timeout_kills_hung_child_process() -> None:
    result = LAUNCHER._run_command(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_s=0.2,
    )

    assert result.returncode == 124
    assert "Prozessbaum wurde beendet" in result.stdout


@pytest.mark.parametrize('instance,ready', [('ours', True), ('foreign', False)])
def test_backend_catalog_cold_start_keeps_bounded_instance_readiness(monkeypatch, instance, ready):
    elapsed = [0.0]
    monkeypatch.setattr(LAUNCHER.time, 'monotonic', lambda: elapsed[0])
    monkeypatch.setattr(LAUNCHER.time, 'sleep', lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds))
    def health(*args, **kwargs):
        if elapsed[0] < 25:
            raise LAUNCHER.URLError('Native catalog still initializing')
        return _JsonResponse(json.dumps({'instance_id': instance}).encode())
    monkeypatch.setattr(LAUNCHER, 'urlopen', health)
    assert LAUNCHER._wait_for_url('http://127.0.0.1/health', _RunningProcess(),
        timeout_s=LAUNCHER.BACKEND_STARTUP_TIMEOUT_SECONDS, expected_instance_id='ours') is ready
    assert elapsed[0] >= 25
    assert elapsed[0] <= LAUNCHER.BACKEND_STARTUP_TIMEOUT_SECONDS + .2


def test_backend_server_owns_its_port_exclusively() -> None:
    server = ExclusiveThreadedWSGIServer("127.0.0.1", 0, create_app(testing=True))
    competing_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(OSError):
            competing_socket.bind(("127.0.0.1", server.server_port))
    finally:
        competing_socket.close()
        server.server_close()


def test_frontend_dev_command_uses_local_next_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    next_cli = tmp_path / "node_modules" / "next" / "dist" / "bin" / "next"
    next_cli.parent.mkdir(parents=True)
    next_cli.write_text("", encoding="utf-8")
    monkeypatch.setattr(LAUNCHER.shutil, "which", lambda command: "node.exe")

    command = LAUNCHER._frontend_dev_command(tmp_path)

    assert command == [
        "node.exe",
        str(next_cli),
        "dev",
        "--webpack",
        "-p",
        str(LAUNCHER.FRONTEND_PORT),
    ]


def test_frontend_dev_server_uses_isolated_next_dist_dir(tmp_path: Path) -> None:
    frontend = tmp_path / "frontend"
    environment: dict[str, str] = {}

    dist_dir = LAUNCHER._prepare_frontend_dist_dir(frontend, environment, "abcdef123456")

    assert dist_dir == ".next-networkis"
    assert environment["NETWORKIS_NEXT_DIST_DIR"] == ".next-networkis"


def test_frontend_dev_server_reports_unwritable_project_dist_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    frontend = tmp_path / "frontend"
    environment: dict[str, str] = {}

    monkeypatch.setattr(LAUNCHER, "_can_write_file", lambda _path: False)

    with pytest.raises(RuntimeError, match="relativen beschreibbaren Build-Ordner"):
        LAUNCHER._prepare_frontend_dist_dir(frontend, environment, "abcdef123456")

    assert "NETWORKIS_NEXT_DIST_DIR" not in environment


def test_backend_runtime_root_falls_back_when_project_runtime_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_can_write_file", lambda _path: False)
    monkeypatch.setattr(LAUNCHER.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))
    environment: dict[str, str] = {}

    fallback = LAUNCHER._prepare_backend_runtime_root(environment, "abcdef123456")

    assert fallback == tmp_path / "temp" / "networkis-runtime" / "abcdef12"
    assert environment["SIMULATOR_RUNTIME_ROOT"] == str(fallback)


def test_runtime_environment_uses_selected_local_ai_and_thread_workers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "AI_PROVIDER",
        "LOCAL_AI_BASE_URL",
        "LOCAL_AI_MODEL",
        "LOCAL_AI_FAST_MODEL",
        "CLOUD_ESCALATION",
        "OLLAMA_MODELS",
        "OLLAMA_CONTEXT_LENGTH",
        "OLLAMA_KEEP_ALIVE",
        "OLLAMA_FAST_KEEP_ALIVE",
        "NUMERIC_ACCELERATOR",
        "NUMERIC_ACCELERATOR_MIN_ITEMS",
        "NETWORKIS_SHARED_ENV_FILE",
        "WAITRESS_THREADS",
        "SIMULATION_WORKERS",
        "SIMULATION_EXECUTOR",
        "WORKFLOW_EVENT_LIMIT",
        "DATABASE_URL",
        "SIMULATOR_BACKEND_API_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(LAUNCHER.os, "cpu_count", lambda: 32)

    environment = LAUNCHER._runtime_environment()

    assert environment["AI_PROVIDER"] == "local"
    assert environment["LOCAL_AI_MODEL"] == "qwen3.5:9b"
    assert environment["LOCAL_AI_FAST_MODEL"] == "llama3.1:8b"
    assert environment["CLOUD_ESCALATION"] == "never"
    assert environment["OLLAMA_CONTEXT_LENGTH"] == "8192"
    assert environment["OLLAMA_FAST_KEEP_ALIVE"] == "30m"
    assert environment["NUMERIC_ACCELERATOR"] == "auto"
    assert environment["NUMERIC_ACCELERATOR_MIN_ITEMS"] == "256"
    assert environment["WAITRESS_THREADS"] == "16"
    assert environment["SIMULATION_WORKERS"] == "12"
    assert environment["SIMULATION_EXECUTOR"] == "thread"
    assert environment["WORKFLOW_EVENT_LIMIT"] == "100000"
    assert environment["OMP_NUM_THREADS"] == "1"
    assert environment["DATABASE_URL"] == LAUNCHER.DEFAULT_DATABASE_URL
    assert environment["SIMULATOR_BACKEND_API_URL"] == "http://127.0.0.1:15050/api"


def test_runtime_environment_uses_persisted_resource_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "simulator"
    project_root.mkdir()
    config_dir = project_root / "config"
    config_dir.mkdir()
    (config_dir / "networkis.resources.json").write_text(
        """
        {
          "paths": {"ollama_models": "X:\\\\models\\\\ollama"},
          "resources": {
            "waitress_threads": 10,
            "simulation_workers": 6,
            "simulation_executor": "thread",
            "workflow_event_limit": 75000,
            "service_restarts": 2,
            "numeric_threads": 2,
            "ollama_context_length": 4096,
            "ollama_keep_alive": "5m"
          },
          "ai": {
            "active_provider": "local",
            "cloud_escalation": "never",
            "providers": {
              "ollama": {
                "base_url_windows": "http://127.0.0.1:11434/v1",
                "model": "llama3.1:8b",
                "fast_model": "llama3.1:8b",
                "api_key": "ollama"
              },
              "nvidia": {"model": "nvidia/test"}
            }
          }
        }
        """,
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "ROOT", project_root)
    monkeypatch.setattr(LAUNCHER, "RUNTIME_CONFIG_FILE", config_dir / "networkis.resources.json")
    for name in (
        "AI_PROVIDER",
        "LOCAL_AI_BASE_URL",
        "LOCAL_AI_MODEL",
        "LOCAL_AI_FAST_MODEL",
        "LOCAL_AI_API_KEY",
        "CLOUD_ESCALATION",
        "OLLAMA_MODELS",
        "OLLAMA_CONTEXT_LENGTH",
        "OLLAMA_KEEP_ALIVE",
        "OLLAMA_FAST_KEEP_ALIVE",
        "NUMERIC_ACCELERATOR",
        "NUMERIC_ACCELERATOR_MIN_ITEMS",
        "WAITRESS_THREADS",
        "SIMULATION_WORKERS",
        "SIMULATION_EXECUTOR",
        "WORKFLOW_EVENT_LIMIT",
        "NETWORKIS_SERVICE_RESTARTS",
        "OMP_NUM_THREADS",
    ):
        monkeypatch.delenv(name, raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["AI_PROVIDER"] == "local"
    assert environment["LOCAL_AI_MODEL"] == "llama3.1:8b"
    assert environment["WAITRESS_THREADS"] == "10"
    assert environment["SIMULATION_WORKERS"] == "6"
    assert environment["SIMULATION_EXECUTOR"] == "thread"
    assert environment["WORKFLOW_EVENT_LIMIT"] == "75000"
    assert environment["NETWORKIS_SERVICE_RESTARTS"] == "2"
    assert environment["OLLAMA_MODELS"] == "X:\\models\\ollama"
    assert environment["OLLAMA_CONTEXT_LENGTH"] == "4096"
    assert environment["OMP_NUM_THREADS"] == "2"


def test_docker_probe_uses_persisted_docker_cli_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    docker = tmp_path / "docker.exe"
    docker.write_text("", encoding="utf-8")
    config_file = tmp_path / "networkis.resources.json"
    config_file.write_text(
        json.dumps({"paths": {"docker_cli": str(docker)}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "RUNTIME_CONFIG_FILE", config_file)
    monkeypatch.setattr(LAUNCHER.shutil, "which", lambda _command: None)
    monkeypatch.setattr(
        LAUNCHER,
        "_run_command",
        lambda args, **_kwargs: LAUNCHER.subprocess.CompletedProcess(args, 0, "ok"),
    )

    probe = LAUNCHER._docker_probe()

    assert probe.available
    assert probe.executable == str(docker)


def test_launcher_rejects_non_canonical_project_root(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "CANONICAL_ROOT", tmp_path / "canonical")
    monkeypatch.delenv("NETWORKIS_ALLOW_NON_CANONICAL_ROOT", raising=False)

    with pytest.raises(SystemExit, match="Falscher Simulator-Projektpfad"):
        LAUNCHER._assert_canonical_project_root()


def test_launcher_can_explicitly_allow_diagnostic_project_copy(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "CANONICAL_ROOT", tmp_path / "canonical")
    monkeypatch.setenv("NETWORKIS_ALLOW_NON_CANONICAL_ROOT", "1")

    LAUNCHER._assert_canonical_project_root()


def test_runtime_environment_loads_local_env_without_overwriting_process_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env.local").write_text(
        "OPENAI_API_KEY=file-key\nAI_PROVIDER=hybrid\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setenv("AI_PROVIDER", "local")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["OPENAI_API_KEY"] == "file-key"
    assert environment["AI_PROVIDER"] == "local"


def test_runtime_environment_replaces_invalid_process_api_key_placeholder(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / ".env.local").write_text(
        "OPENAI_API_KEY=file-key-with-sufficient-length\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")

    environment = LAUNCHER._runtime_environment()

    assert environment["OPENAI_API_KEY"] == "file-key-with-sufficient-length"


def test_runtime_environment_prefers_shared_openai_organization_alias(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "simulator"
    project_root.mkdir()
    (project_root / ".env.local").write_text(
        "OPENAI_API_KEY=project-key-with-sufficient-length\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text(
        "OPEN_AI_KEY=organization-key-with-sufficient-length\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "ROOT", project_root)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["OPENAI_API_KEY"] == "organization-key-with-sufficient-length"


def test_runtime_environment_loads_shared_parent_env_as_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "simulator"
    project_root.mkdir()
    (tmp_path / ".env").write_text(
        "NVIDIA_API_KEY=shared-nvidia-key\nLOCAL_AI_MODEL=shared-model\n",
        encoding="utf-8",
    )
    (project_root / ".env.local").write_text(
        "LOCAL_AI_MODEL=project-model\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "ROOT", project_root)
    monkeypatch.setattr(
        LAUNCHER,
        "_load_simulator_resource_config",
        lambda: {
            "ai": {
                "active_provider": "hybrid-demand",
                "cloud_escalation": "never",
                "providers": {
                    "ollama": {
                        "ownership_mode": "managed_local",
                        "model": "configured-model",
                        "fast_model": "configured-fast-model",
                    }
                },
            }
        },
    )
    for name in ("AI_PROVIDER", "OLLAMA_OWNERSHIP_MODE", "NVIDIA_API_KEY", "LOCAL_AI_MODEL"):
        monkeypatch.delenv(name, raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["NVIDIA_API_KEY"] == "shared-nvidia-key"
    assert environment["LOCAL_AI_MODEL"] == "project-model"


def test_runtime_environment_loads_explicit_shared_env_after_project_move(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "moved" / "simulator"
    project_root.mkdir(parents=True)
    shared_env = tmp_path / "original-location.env"
    shared_env.write_text(
        "OPEN_AI_KEY=organization-key-after-project-move\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(LAUNCHER, "ROOT", project_root)
    monkeypatch.setenv("NETWORKIS_SHARED_ENV_FILE", str(shared_env))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["OPENAI_API_KEY"] == "organization-key-after-project-move"


def test_ollama_model_matching_accepts_latest_alias() -> None:
    assert LAUNCHER._model_is_installed("qwen3.8", ["qwen3.8:latest"])


def test_hybrid_demand_checks_local_ollama_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: ["qwen3.8:27b"])

    owned_process = LAUNCHER._ensure_local_ai(
        {"AI_PROVIDER": "hybrid-demand", "LOCAL_AI_MODEL": "qwen3.8:27b"},
        None,
    )

    assert owned_process is None
    assert LAUNCHER._service_restart_limit({}) == 5


def test_shared_external_ollama_never_starts_a_local_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: None)
    monkeypatch.setattr(LAUNCHER, "_ollama_listener_available", lambda _environment: False)
    monkeypatch.setattr(LAUNCHER, "_ollama_executable", lambda: pytest.fail("shared external mode must not start Ollama"))

    with pytest.raises(RuntimeError, match="gemeinsam genutzte Ollama-Adapter"):
        LAUNCHER._ensure_local_ai(
            {
                "AI_PROVIDER": "local",
                "OLLAMA_OWNERSHIP_MODE": "shared_external",
                "LOCAL_AI_BASE_URL": "http://127.0.0.1:11436/v1",
                "LOCAL_AI_MODEL": "qwen3.5:9b",
            },
            None,
        )


def test_nis_config_uses_shared_external_adapter_without_changing_models() -> None:
    config = json.loads((ROOT / "config/networkis.resources.json").read_text(encoding="utf-8"))
    ollama = config["ai"]["providers"]["ollama"]

    assert config["ai"]["active_provider"] == "local"
    assert config["ai"]["cloud_escalation"] == "never"
    assert ollama["ownership_mode"] == "shared_external"
    assert ollama["base_url_windows"] == "http://127.0.0.1:11436/v1"
    assert ollama["base_url_docker"] == "http://host.docker.internal:11436/v1"
    assert ollama["model"] == "qwen3.5:9b"
    assert ollama["fast_model"] == "llama3.1:8b"


def test_shared_external_runtime_normalizes_stale_dotenv_values_for_host(monkeypatch: pytest.MonkeyPatch) -> None:
    def load_stale_environment(environment, _path) -> None:
        stale = {
            "OLLAMA_OWNERSHIP_MODE": "managed_local",
            "LOCAL_AI_BASE_URL": "http://127.0.0.1:11434/v1",
            "CLOUD_ESCALATION": "on_failure",
            "LOCAL_AI_MODEL": "stale-model",
            "LOCAL_AI_FAST_MODEL": "stale-fast-model",
        }
        for name, value in stale.items():
            environment.setdefault(name, value)

    monkeypatch.setattr(LAUNCHER, "_load_runtime_env_file", load_stale_environment)
    monkeypatch.setattr(LAUNCHER, "_is_docker_container", lambda: False)
    monkeypatch.setenv("AI_PROVIDER", "local")
    for name in ("OLLAMA_OWNERSHIP_MODE", "LOCAL_AI_BASE_URL", "CLOUD_ESCALATION", "LOCAL_AI_MODEL", "LOCAL_AI_FAST_MODEL"):
        monkeypatch.delenv(name, raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["AI_PROVIDER"] == "local"
    assert environment["OLLAMA_OWNERSHIP_MODE"] == "shared_external"
    assert environment["LOCAL_AI_BASE_URL"] == "http://127.0.0.1:11436/v1"
    assert environment["CLOUD_ESCALATION"] == "never"
    assert environment["LOCAL_AI_MODEL"] == "qwen3.5:9b"
    assert environment["LOCAL_AI_FAST_MODEL"] == "llama3.1:8b"


def test_shared_external_runtime_uses_docker_endpoint_when_container_marker_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    def load_stale_environment(environment, _path) -> None:
        stale = {
            "OLLAMA_OWNERSHIP_MODE": "managed_local",
            "LOCAL_AI_BASE_URL": "http://127.0.0.1:11434/v1",
            "CLOUD_ESCALATION": "on_failure",
            "LOCAL_AI_MODEL": "stale-model",
            "LOCAL_AI_FAST_MODEL": "stale-fast-model",
        }
        for name, value in stale.items():
            environment.setdefault(name, value)

    monkeypatch.setattr(LAUNCHER, "_load_runtime_env_file", load_stale_environment)
    monkeypatch.setattr(LAUNCHER, "_is_docker_container", lambda: True)
    monkeypatch.setenv("AI_PROVIDER", "local")
    for name in ("OLLAMA_OWNERSHIP_MODE", "LOCAL_AI_BASE_URL", "CLOUD_ESCALATION", "LOCAL_AI_MODEL", "LOCAL_AI_FAST_MODEL"):
        monkeypatch.delenv(name, raising=False)

    environment = LAUNCHER._runtime_environment()

    assert environment["AI_PROVIDER"] == "local"
    assert environment["OLLAMA_OWNERSHIP_MODE"] == "shared_external"
    assert environment["LOCAL_AI_BASE_URL"] == "http://host.docker.internal:11436/v1"
    assert environment["CLOUD_ESCALATION"] == "never"
    assert environment["LOCAL_AI_MODEL"] == "qwen3.5:9b"
    assert environment["LOCAL_AI_FAST_MODEL"] == "llama3.1:8b"


def test_shared_external_runtime_preserves_explicit_release_gate_endpoint_and_model_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    def load_stale_environment(environment, _path) -> None:
        stale = {
            "OLLAMA_OWNERSHIP_MODE": "managed_local",
            "LOCAL_AI_BASE_URL": "http://127.0.0.1:11434/v1",
            "CLOUD_ESCALATION": "on_failure",
            "LOCAL_AI_MODEL": "stale-model",
            "LOCAL_AI_FAST_MODEL": "stale-fast-model",
        }
        for name, value in stale.items():
            environment.setdefault(name, value)

    monkeypatch.setattr(LAUNCHER, "_load_runtime_env_file", load_stale_environment)
    monkeypatch.setattr(LAUNCHER, "_is_docker_container", lambda: True)
    monkeypatch.setenv("AI_PROVIDER", "hybrid-demand")
    monkeypatch.setenv("OLLAMA_OWNERSHIP_MODE", "managed_local")
    monkeypatch.setenv("LOCAL_AI_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("CLOUD_ESCALATION", "never")
    monkeypatch.setenv("LOCAL_AI_MODEL", "release-main-model")
    monkeypatch.setenv("LOCAL_AI_FAST_MODEL", "release-fast-model")

    environment = LAUNCHER._runtime_environment()

    assert environment["AI_PROVIDER"] == "hybrid-demand"
    assert environment["OLLAMA_OWNERSHIP_MODE"] == "shared_external"
    assert environment["LOCAL_AI_BASE_URL"] == "http://127.0.0.1:1/v1"
    assert environment["CLOUD_ESCALATION"] == "never"
    assert environment["LOCAL_AI_MODEL"] == "release-main-model"
    assert environment["LOCAL_AI_FAST_MODEL"] == "release-fast-model"


def test_missing_fast_model_falls_back_to_deep_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: ["qwen3.8:27b"])
    environment = {
        "AI_PROVIDER": "hybrid-demand",
        "LOCAL_AI_MODEL": "qwen3.8:27b",
        "LOCAL_AI_FAST_MODEL": "missing:8b",
    }

    assert LAUNCHER._ensure_local_ai(environment, None) is None
    assert environment["LOCAL_AI_FAST_MODEL"] == "qwen3.8:27b"


def test_hybrid_ai_does_not_block_application_startup() -> None:
    assert LAUNCHER._local_ai_enabled({"AI_PROVIDER": "hybrid-demand"}) is True
    assert LAUNCHER._local_ai_required_for_startup({"AI_PROVIDER": "hybrid-demand"}) is False
    assert LAUNCHER._local_ai_required_for_startup({"AI_PROVIDER": "local"}) is True


@pytest.mark.parametrize("mode", ["local", "hybrid-demand"])
@pytest.mark.parametrize("owns_provider", [False, True])
def test_launcher_start_and_recovery_preserve_active_inference(
    monkeypatch, tmp_path, mode, owns_provider,
) -> None:
    """A metadata outage must not enqueue a model or replace a live provider."""
    (tmp_path / "frontend" / "node_modules").mkdir(parents=True)
    environment = {
        "AI_PROVIDER": mode,
        "LOCAL_AI_BASE_URL": "http://127.0.0.1:11434/v1",
        "LOCAL_AI_MODEL": "qwen3.8:27b",
        "LOCAL_AI_FAST_MODEL": "llama3.1:8b",
        "DATABASE_URL": "postgresql://unused-isolated-test",
    }
    provider = _RunningProcess()
    ensured, terminated, requests = [], [], []
    clock = [0.0]
    checks = [0]

    def ensure(_environment, _log):
        ensured.append(True)
        return provider if owns_provider else None

    def models(_environment):
        checks[0] += 1
        # Healthy at startup, one failed watchdog probe, then healthy again.
        return None if checks[0] == 2 else ["qwen3.8:27b", "llama3.1:8b"]

    def sleep(_seconds):
        clock[0] += 6.0
        if clock[0] > 18.0:
            raise KeyboardInterrupt

    def open_request(request, **_kwargs):
        requests.append(request)
        return _JsonResponse(b'{}')

    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "SERVICE_LOG_ROOT", tmp_path / "logs")
    monkeypatch.setattr(LAUNCHER, "_assert_canonical_project_root", lambda: None)
    monkeypatch.setattr(LAUNCHER, "_frontend_command", lambda *_args: ["fake-next"])
    monkeypatch.setattr(LAUNCHER, "_ensure_port_available", lambda *_args: None)
    monkeypatch.setattr(LAUNCHER, "_runtime_environment", lambda: environment.copy())
    monkeypatch.setattr(LAUNCHER, "_prepare_backend_runtime_root", lambda *_args: None)
    monkeypatch.setattr(LAUNCHER, "_prepare_frontend_dist_dir", lambda *_args: None)
    monkeypatch.setattr(LAUNCHER, "_open_service_log", lambda *_args: StringIO())
    monkeypatch.setattr(LAUNCHER, "_ensure_engineering_database", lambda *_args: None)
    monkeypatch.setattr(LAUNCHER, "_ensure_local_ai", ensure)
    monkeypatch.setattr(LAUNCHER, "_ollama_models", models)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(LAUNCHER, "_wait_for_url", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(LAUNCHER.subprocess, "Popen", lambda *_args, **_kwargs: _RunningProcess())
    monkeypatch.setattr(LAUNCHER, "_terminate_process_tree", terminated.append)
    monkeypatch.setattr(LAUNCHER, "urlopen", open_request)
    monkeypatch.setattr(LAUNCHER.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(LAUNCHER.time, "sleep", sleep)
    monkeypatch.setenv("NETWORKIS_OPEN_BROWSER", "0")

    assert LAUNCHER._run_web() == 0
    assert checks[0] >= 3
    assert requests == [], "Startup/watchdog must not generate or prewarm a model."
    assert len(ensured) == 1, "A reachable or live provider must not be replaced."
    assert terminated.count(provider) == (1 if owns_provider else 0), "Owned provider stops only on launcher exit."


def test_metadata_unavailable_reachable_provider_is_not_replaced(monkeypatch):
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: None)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(LAUNCHER.subprocess, "Popen", lambda *_args, **_kwargs: pytest.fail("Duplicate serve"))
    monkeypatch.setattr(LAUNCHER, "_ollama_executable", lambda: "fake-ollama")
    with pytest.raises(RuntimeError, match="Metadaten"):
        LAUNCHER._ensure_local_ai({"AI_PROVIDER": "local", "LOCAL_AI_MODEL": "qwen3.8:27b"}, None)


def test_unreachable_external_provider_never_starts_a_local_replacement(monkeypatch):
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: None)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(LAUNCHER.subprocess, "Popen", lambda *_args, **_kwargs: pytest.fail("Foreign endpoint replacement"))
    with pytest.raises(RuntimeError, match="externe"):
        LAUNCHER._ensure_local_ai({
            "AI_PROVIDER": "local", "LOCAL_AI_MODEL": "qwen3.8:27b",
            "LOCAL_AI_BASE_URL": "http://external-provider.invalid:11434/v1",
        }, None)


def test_local_provider_can_start_after_confirmed_absent_listener(monkeypatch):
    models = iter([None, ["qwen3.8:27b"]])
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: next(models))
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(LAUNCHER, "_ollama_executable", lambda: "fake-ollama")
    started = []
    owned = _RunningProcess()

    def start(command, **_kwargs):
        started.append(command)
        return owned

    monkeypatch.setattr(LAUNCHER.subprocess, "Popen", start)
    assert LAUNCHER._ensure_local_ai({"AI_PROVIDER": "local", "LOCAL_AI_MODEL": "qwen3.8:27b"}, None) is owned
    assert started == [["fake-ollama", "serve"]]


def test_strict_local_start_still_rejects_missing_requested_model(monkeypatch):
    monkeypatch.setattr(LAUNCHER, "_ollama_models", lambda _environment: ["llama3.1:8b"])
    with pytest.raises(RuntimeError, match="qwen3.8:27b.*fehlt"):
        LAUNCHER._ensure_local_ai({"AI_PROVIDER": "local", "LOCAL_AI_MODEL": "qwen3.8:27b"}, None)


@pytest.mark.parametrize(
    ("adapter_status", "expected_ready"),
    [
        ({"schema": "EIP_OLLAMA_DUAL_PORT_STATUS_V1", "healthy": True, "upstream": "127.0.0.1:11434", "processId": 19396, "listeners": ["127.0.0.1:11435", "127.0.0.1:11436"]}, True),
        ({"schema": "EIP_OLLAMA_DUAL_PORT_STATUS_V1", "healthy": False, "upstream": "127.0.0.1:11434", "processId": 19396, "listeners": ["127.0.0.1:11435", "127.0.0.1:11436"]}, False),
        ({"schema": "EIP_OLLAMA_DUAL_PORT_STATUS_V1", "healthy": True, "upstream": "127.0.0.1:11434", "processId": 19396, "listeners": ["127.0.0.1:11435"]}, False),
        ({'schema': 'EIP_OLLAMA_DUAL_PORT_STATUS_V1', 'healthy': True, 'mode': 'ai-core', 'upstream': 'ai-core-ai-gateway-1', 'processId': 0, 'listeners': ['127.0.0.1:11436']}, True),
        ({'schema': 'EIP_OLLAMA_DUAL_PORT_STATUS_V1', 'healthy': False, 'mode': 'ai-core', 'upstream': 'ai-core-ai-gateway-1', 'processId': 0, 'listeners': ['127.0.0.1:11436']}, False),
        ({'schema': 'EIP_OLLAMA_DUAL_PORT_STATUS_V1', 'healthy': True, 'mode': 'unknown', 'upstream': 'ai-core-ai-gateway-1', 'processId': 0, 'listeners': ['127.0.0.1:11436']}, False),
        ({'schema': 'EIP_OLLAMA_DUAL_PORT_STATUS_V1', 'healthy': True, 'mode': 'ai-core', 'upstream': '127.0.0.1:11434', 'processId': 0, 'listeners': ['127.0.0.1:11436']}, False),
        ({'schema': 'EIP_OLLAMA_DUAL_PORT_STATUS_V1', 'healthy': True, 'mode': 'ai-core', 'upstream': 'ai-core-ai-gateway-1', 'processId': 0, 'listeners': ['127.0.0.1:11435']}, False),
        ({'schema': 'EIP_OLLAMA_DUAL_PORT_STATUS_V1', 'healthy': True, 'mode': 'ai-core', 'upstream': 'ai-core-ai-gateway-1', 'processId': 19396, 'listeners': ['127.0.0.1:11436']}, False),
    ],
)
def test_powershell_startup_preserves_provider_and_does_not_generate(adapter_status, expected_ready):
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if shell is None:
        pytest.skip("PowerShell unavailable")
    # Parse and execute only the real provider assignments and contiguous adapter admission block.
    # Docker startup, host telemetry, HTTP and process boundaries remain outside the test.
    script = r'''
$ErrorActionPreference = 'Stop'
$source = '__SOURCE__'
$errors = $null; $tokens = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($source, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw 'PowerShell syntax error' }
$providerVariables = @('$env:AI_PROVIDER', '$env:LOCAL_AI_BASE_URL', '$env:OLLAMA_OWNERSHIP_MODE', '$env:LOCAL_AI_MODEL', '$env:LOCAL_AI_FAST_MODEL', '$env:LOCAL_AI_API_KEY', '$env:CLOUD_ESCALATION')
$providerStatements = @(); $statements = @($ast.EndBlock.Statements)
$adapterStart = -1; $adapterEnd = -1
for ($i = 0; $i -lt $statements.Count; $i++) {
  $node = $statements[$i]
  if ($node -is [System.Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -in $providerVariables) {
    $providerStatements += $node
  }
  if ($node -is [System.Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$OllamaOwnershipMode') {
    $adapterStart = $i
  }
  if ($node -is [System.Management.Automation.Language.IfStatementAst]) {
    $predicate = $node.Clauses[0].Item1
    $admissionCall = $predicate.Find({param($part)
      $part -is [System.Management.Automation.Language.CommandAst] -and
      $part.GetCommandName() -ceq 'Test-NisOllamaAdapterStatus'
    }, $true)
    if ($admissionCall) { $adapterEnd = $i; break }
  }
}
if ($providerStatements.Count -ne $providerVariables.Count -or $adapterStart -lt 0 -or $adapterEnd -lt $adapterStart) { throw 'Provider assignments or adapter admission AST missing' }
$adapterNodes = @($statements[$adapterStart..$adapterEnd])
$validatorNodes = @($adapterNodes | Where-Object { $_ -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $_.Name -ceq 'Test-NisOllamaAdapterStatus' })
if ($validatorNodes.Count -ne 1) { throw 'Real adapter validator missing from selected startup block' }
if ($adapterNodes | Where-Object { $_.Extent.Text -match 'Wait-DockerEngine|HostMetrics|Invoke-RestMethod|Invoke-WebRequest|Start-Process' }) { throw 'Unrelated startup or provider I/O entered adapter AST selection' }
$providerText = (@($providerStatements | ForEach-Object { $_.Extent.Text }) -join "`n")
$adapterFirst = $statements[$adapterStart]; $adapterLast = $statements[$adapterEnd]
$adapterText = $ast.Extent.Text.Substring($adapterFirst.Extent.StartOffset, $adapterLast.Extent.EndOffset - $adapterFirst.Extent.StartOffset)
$selected = $providerText + "`n" + $adapterText
$Config = [pscustomobject]@{
  ai = [pscustomobject]@{
    active_provider = 'local'; cloud_escalation = 'never'
    providers = [pscustomobject]@{
      ollama = [pscustomobject]@{ base_url_windows = 'http://127.0.0.1:11436/v1'; base_url_docker = 'http://host.docker.internal:11436/v1'; ownership_mode = 'shared_external'; model = 'qwen3.5:9b'; fast_model = 'llama3.1:8b'; api_key = 'ollama' }
      nvidia = [pscustomobject]@{ model = 'nvidia/test-model' }
    }
  }
  paths = [pscustomobject]@{ ollama_models = 'isolated-model-path'; ollama_dual_port_script = 'fake-ollama-dual-port.ps1' }
}
$script:adapterCalls = 0; $script:gets = 0; $script:posts = 0; $script:starts = 0
$adapterJson = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__ADAPTER_JSON__'))
function Test-Path {
  param($LiteralPath, $PathType)
  if ($LiteralPath -ne 'fake-ollama-dual-port.ps1' -or $PathType -ne 'Leaf') { throw 'Unexpected path check' }
  return $true
}
function Get-Command { param($Name, $ErrorAction); return [pscustomobject]@{ Source = 'Test-AdapterHost' } }
function Test-AdapterHost {
  param([switch]$NoProfile, [string]$ExecutionPolicy, [string]$File, [string]$Action)
  if (-not $NoProfile -or $ExecutionPolicy -ne 'Bypass' -or $File -ne $OllamaDualPortScript -or $Action -ne 'Ensure') { throw 'Unexpected adapter command' }
  $script:adapterCalls++
  $global:LASTEXITCODE = 0
  return $adapterJson
}
function Invoke-WebRequest { $script:gets++; throw 'Unexpected provider GET' }
function Invoke-RestMethod { $script:posts++; throw 'Unsolicited model generation' }
function Start-Process { $script:starts++; throw 'Unexpected local process start' }
$env:AI_PROVIDER = 'unexpected-provider'
$actualReady = $false
try { & ([scriptblock]::Create($selected)); $actualReady = $true } catch { $failure = $_.Exception.Message }
if ($actualReady -ne __EXPECTED_READY__) { throw "Unexpected adapter admission result: $failure" }
if ($script:adapterCalls -ne 1 -or $script:gets -ne 0 -or $script:posts -ne 0 -or $script:starts -ne 0) { throw 'Provider ownership or no-generation contract violated' }
if ($env:AI_PROVIDER -cne 'local' -or $env:OLLAMA_OWNERSHIP_MODE -cne 'shared_external' -or $env:LOCAL_AI_BASE_URL -cne 'http://host.docker.internal:11436/v1' -or $env:CLOUD_ESCALATION -cne 'never' -or $env:LOCAL_AI_MODEL -cne 'qwen3.5:9b' -or $env:LOCAL_AI_FAST_MODEL -cne 'llama3.1:8b') { throw 'Configured provider or model roles changed' }
'PASS'
'''
    payload = __import__('base64').b64encode(json.dumps(adapter_status, separators=(",", ":")).encode()).decode()
    script = (script.replace("__SOURCE__", str(ROOT / "scripts/dev/start-networkis.ps1").replace("'", "''"))
              .replace("__ADAPTER_JSON__", payload)
              .replace("__EXPECTED_READY__", "$true" if expected_ready else "$false"))
    result = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode("ascii")],
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


def test_prewarm_uses_fast_model_and_keep_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self) -> bytes:
            return b'{}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(LAUNCHER, "urlopen", fake_urlopen)
    environment = {
        "LOCAL_AI_BASE_URL": "http://ollama:11434/v1",
        "LOCAL_AI_MODEL": "qwen3.8:27b",
        "LOCAL_AI_FAST_MODEL": "llama3.1:8b",
        "OLLAMA_FAST_KEEP_ALIVE": "45m",
    }

    assert LAUNCHER._prewarm_local_ai(environment, timeout=7.0) is True
    assert captured == {
        "url": "http://ollama:11434/api/generate",
        "payload": {
            "model": "llama3.1:8b",
            "prompt": "",
            "stream": False,
            "keep_alive": "45m",
        },
        "timeout": 7.0,
    }


def test_optional_local_ai_prewarm_runs_in_a_daemon_thread(monkeypatch) -> None:
    called = threading.Event()

    def fake_prewarm(environment, *, timeout=180.0):
        assert environment["LOCAL_AI_FAST_MODEL"] == "llama3.1:8b"
        called.set()
        return True

    monkeypatch.setattr(LAUNCHER, "_prewarm_local_ai", fake_prewarm)

    worker = LAUNCHER._prewarm_local_ai_in_background({"LOCAL_AI_FAST_MODEL": "llama3.1:8b"})
    worker.join(timeout=1)

    assert worker.daemon is True
    assert called.is_set()


def test_service_restart_limit_rejects_invalid_values() -> None:
    with pytest.raises(RuntimeError, match="ganze Zahl"):
        LAUNCHER._service_restart_limit({"NETWORKIS_SERVICE_RESTARTS": "many"})
    with pytest.raises(RuntimeError, match="nicht negativ"):
        LAUNCHER._service_restart_limit({"NETWORKIS_SERVICE_RESTARTS": "-1"})


def test_docker_inference_failure_is_actionable() -> None:
    probe = LAUNCHER.DockerProbe(
        False,
        "docker",
        "starting services: initializing Inference manager: listening on dockerInference: remove dockerInference: file is locked",
    )

    message = LAUNCHER._docker_unavailable_message(probe)

    assert "Engineering-Datenbank" in message
    assert "dockerInference" in message
    assert "Inference-Manager" in message
    assert "repariert oder deaktiviert" in message


def test_engineering_database_start_reports_docker_inference_blocker(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    compose_file = tmp_path / "docker-compose.engineering-db.yml"
    compose_file.write_text("services: {}\n", encoding="utf-8")
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(
        LAUNCHER,
        "_docker_probe",
        lambda *_args, **_kwargs: LAUNCHER.DockerProbe(
            False,
            "docker",
            "starting services: initializing Inference manager: listening on dockerInference: remove dockerInference: file is locked",
        ),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_try_start_docker_desktop",
        lambda: pytest.fail("Known actionable Docker failures must not enter auto-start."),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_wait_for_docker",
        lambda *_args, **_kwargs: LAUNCHER.DockerProbe(
            False,
            "docker",
            "failed to connect to dockerDesktopLinuxEngine",
        ),
    )

    with pytest.raises(RuntimeError, match="dockerInference"):
        LAUNCHER._ensure_engineering_database({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})


def test_engineering_database_accepts_reachable_endpoint_without_compose_when_docker_unavailable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(
        LAUNCHER,
        "_docker_probe",
        lambda **_kwargs: LAUNCHER.DockerProbe(False, "docker", "Docker unavailable"),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_try_start_docker_desktop",
        lambda: pytest.fail("A reachable external database must not start Docker Desktop."),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_wait_for_docker",
        lambda **_kwargs: pytest.fail("A reachable external database must not wait for Docker."),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_run_command",
        lambda *_args, **_kwargs: pytest.fail("A reachable external database must not invoke Compose."),
    )

    LAUNCHER._ensure_engineering_database({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})


def test_engineering_database_unreachable_without_compose_fails_before_docker_start(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(
        LAUNCHER,
        "_try_start_docker_desktop",
        lambda: pytest.fail("Missing Compose must fail closed without starting Docker Desktop."),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_run_command",
        lambda *_args, **_kwargs: pytest.fail("Missing Compose must fail closed without a Compose command."),
    )

    with pytest.raises(RuntimeError, match="ist nicht erreichbar und docker-compose.engineering-db.yml fehlt"):
        LAUNCHER._ensure_engineering_database({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})


def test_engineering_database_recreates_wrong_project_even_when_endpoint_is_reachable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "docker-compose.engineering-db.yml").write_text("services: {}\n", encoding="utf-8")
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(LAUNCHER, "_docker_probe", lambda **_kwargs: LAUNCHER.DockerProbe(True, "docker", ""))
    monkeypatch.setattr(LAUNCHER, "_configured_docker_executable", lambda: "docker-test")
    calls = []

    def run_command(arguments, **_kwargs):
        calls.append(arguments)
        if arguments[1] == "inspect":
            return LAUNCHER.subprocess.CompletedProcess(arguments, 0, str(tmp_path / "foreign-project"))
        return LAUNCHER.subprocess.CompletedProcess(arguments, 0, "ready")

    monkeypatch.setattr(LAUNCHER, "_run_command", run_command)

    LAUNCHER._ensure_engineering_database({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})

    compose_calls = [call for call in calls if len(call) > 1 and call[1] == "compose"]
    assert len(compose_calls) == 1
    assert compose_calls[0][-1] == "--force-recreate"


def test_engineering_database_accepts_reachable_endpoint_with_matching_compose_origin_without_compose_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(LAUNCHER, "_docker_probe", lambda **_kwargs: LAUNCHER.DockerProbe(True, "docker", ""))
    monkeypatch.setattr(LAUNCHER, "_configured_docker_executable", lambda: "docker-test")
    calls = []

    def run_command(arguments, **_kwargs):
        calls.append(arguments)
        return LAUNCHER.subprocess.CompletedProcess(arguments, 0, str(tmp_path))

    monkeypatch.setattr(LAUNCHER, "_run_command", run_command)

    LAUNCHER._ensure_engineering_database({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})

    assert len(calls) == 1
    assert calls[0][1] == "inspect"


def test_engineering_database_rejects_wrong_compose_origin_without_compose_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    compose_file = tmp_path / "docker-compose.engineering-db.yml"
    assert not compose_file.exists()
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(LAUNCHER, "_docker_probe", lambda **_kwargs: LAUNCHER.DockerProbe(True, "docker", ""))
    monkeypatch.setattr(LAUNCHER, "_configured_docker_executable", lambda: "docker-test")
    calls = []

    def run_command(arguments, **_kwargs):
        calls.append(arguments)
        return LAUNCHER.subprocess.CompletedProcess(arguments, 0, str(tmp_path / "foreign-project"))

    monkeypatch.setattr(LAUNCHER, "_run_command", run_command)

    with pytest.raises(RuntimeError, match="kann nicht gestartet oder neu erstellt werden und docker-compose.engineering-db.yml fehlt"):
        LAUNCHER._ensure_engineering_database({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})

    assert len(calls) == 1
    assert calls[0][1] == "inspect"

def test_engineering_database_rejects_invalid_database_port_before_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        LAUNCHER,
        "_tcp_endpoint_available",
        lambda *_args, **_kwargs: pytest.fail("Invalid DSN must be rejected before endpoint probing."),
    )
    monkeypatch.setattr(
        LAUNCHER,
        "_docker_probe",
        lambda **_kwargs: pytest.fail("Invalid DSN must be rejected before Docker probing."),
    )

    with pytest.raises(ValueError, match="Port could not be cast"):
        LAUNCHER._ensure_engineering_database({"DATABASE_URL": "postgresql://db.invalid:not-a-port/eip"})


def test_dependency_doctor_surfaces_docker_failure_without_starting_services(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    frontend_next = tmp_path / "frontend" / "node_modules" / "next" / "dist" / "bin" / "next"
    frontend_next.parent.mkdir(parents=True)
    frontend_next.write_text("", encoding="utf-8")
    monkeypatch.setattr(LAUNCHER, "ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "CANONICAL_ROOT", tmp_path)
    monkeypatch.setattr(LAUNCHER, "_tcp_endpoint_available", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(
        LAUNCHER,
        "_docker_probe",
        lambda *_args, **_kwargs: LAUNCHER.DockerProbe(False, "docker", "permission denied while trying to connect to docker_engine"),
    )

    checks = LAUNCHER._run_dependency_doctor({"DATABASE_URL": LAUNCHER.DEFAULT_DATABASE_URL})

    docker = next(check for check in checks if check.name == "Docker Engine")
    assert not docker.ok
    assert "Docker Engine" in docker.hint


def test_engineering_database_url_accepts_sqlalchemy_psycopg_scheme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost/db")

    assert engineering_db._database_url() == "postgresql://user:pass@localhost/db"


def test_engineering_database_timeout_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENGINEERING_DB_TIMEOUT", "0")

    with pytest.raises(RuntimeError, match="größer als 0"):
        engineering_db._timeout_seconds("ENGINEERING_DB_TIMEOUT", 2.0)


def test_engineering_missing_tables_return_service_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_missing_table(*_args, **_kwargs):
        raise psycopg.errors.UndefinedTable("missing engineering table")

    monkeypatch.setattr(engineering_api, "list_objects", raise_missing_table)
    client = create_app(testing=False).test_client()

    response = client.get("/api/engineering/hardware-nodes")

    assert response.status_code == 503
    assert "Engineering-Datenbank" in response.get_json()["error"]


def test_direct_ai_object_write_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        engineering_api,
        "create_object",
        lambda *_args, **_kwargs: pytest.fail("repository must not be called"),
    )
    response = create_app(testing=True).test_client().post(
        "/api/engineering/hardware-nodes",
        json={"name": "AI Node", "source": "ai_generated"},
    )

    assert response.status_code == 409
    assert "AIProposal" in response.get_json()["error"]


def test_direct_approval_write_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        engineering_api,
        "update_object",
        lambda *_args, **_kwargs: pytest.fail("repository must not be called"),
    )
    response = create_app(testing=True).test_client().patch(
        "/api/engineering/hardware-nodes/00000000-0000-0000-0000-000000000000",
        json={"approval_state": "approved"},
    )

    assert response.status_code == 409
    assert "Approval-Service" in response.get_json()["error"]


def test_schema_contains_phase_one_and_proposal_tables() -> None:
    ddl = "\n".join(engineering_schema.MIGRATION_STATEMENTS)

    assert "engineering_hardware_nodes" in ddl
    assert "engineering_signals" in ddl
    assert "engineering_relations" in ddl
    assert "engineering_object_versions" in ddl
    assert "engineering_ai_proposals" in ddl


@pytest.mark.parametrize("value", ["0", "65536", "abc"])
def test_invalid_flask_port_is_rejected(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("FLASK_PORT", value)

    with pytest.raises(SystemExit):
        _server_settings()
