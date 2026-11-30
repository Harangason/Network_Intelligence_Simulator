"""Pure AST extraction checks for the host status validator; no provider starts."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "dev" / "start-networkis.ps1"
PWSH = shutil.which("pwsh") or shutil.which("pwsh.exe")

@pytest.mark.parametrize("status,expected", [
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"mode":"ai-core","upstream":"ai-core-ai-gateway-1","listeners":["127.0.0.1:11436"],"processId":0}, True),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":42}, True),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":"true","mode":"ai-core","upstream":"ai-core-ai-gateway-1","listeners":["127.0.0.1:11436"],"processId":0}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":False,"mode":"ai-core","upstream":"ai-core-ai-gateway-1","listeners":["127.0.0.1:11436"],"processId":0}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"mode":"unknown","upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":1}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"mode":"ai-core","upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11436"],"processId":0}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"mode":"ai-core","upstream":"ai-core-ai-gateway-1","listeners":["127.0.0.1:11436"],"processId":1}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"mode":"ai-core","upstream":"ai-core-ai-gateway-1","listeners":["127.0.0.1:11435"],"processId":0}, False),
    ({"schema":"wrong","healthy":True,"mode":"ai-core","upstream":"ai-core-ai-gateway-1","listeners":["127.0.0.1:11436"],"processId":0}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11436"],"processId":42}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":0}, False),
    ({"schema":None,"healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":1}, False),
    ({"schema":["EIP_OLLAMA_DUAL_PORT_STATUS_V1"],"healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":1}, False),
    ({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"upstream":["127.0.0.1:11434"],"listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":1}, False),
    *[({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":pid}, False) for pid in (None, "1", True, -1, 1.5)],
    *[({"schema":"EIP_OLLAMA_DUAL_PORT_STATUS_V1","healthy":True,"upstream":"127.0.0.1:11434","listeners":listeners,"processId":1}, False) for listeners in (None, "127.0.0.1:11436", [["127.0.0.1:11435"], "127.0.0.1:11436"])],
    ({"healthy":True,"upstream":"127.0.0.1:11434","listeners":["127.0.0.1:11435","127.0.0.1:11436"],"processId":1}, False),
])
def test_status_contract(status, expected):
    if not PWSH:
        pytest.skip("PowerShell 7 required")
    # Parse and execute only the single named function; never execute the starter.
    program = r"""param([string]$StarterPath, [string]$JsonPayload)
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($StarterPath,[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw 'PowerShell parse error' }
$f=@($ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq 'Test-NisOllamaAdapterStatus'},$true))
if ($f.Count -ne 1) { throw 'Expected exactly one validator' }
. ([scriptblock]::Create($f[0].Extent.Text))
$status=ConvertFrom-Json -InputObject $JsonPayload
if (Test-NisOllamaAdapterStatus $status) { 'true' } else { 'false' }
"""
    with tempfile.TemporaryDirectory(prefix="nis-status-test-") as temporary:
        script = Path(temporary) / "extract-validator.ps1"
        script.write_text(program, encoding="utf-8")
        completed = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-File", str(script), "-StarterPath", str(SCRIPT), "-JsonPayload", json.dumps(status, separators=(",", ":"))], capture_output=True, text=True, timeout=15, check=True)
        assert completed.stdout.strip() == str(expected).lower()
