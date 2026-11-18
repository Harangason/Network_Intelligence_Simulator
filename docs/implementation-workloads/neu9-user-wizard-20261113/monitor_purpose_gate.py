"""Read-only progress monitor for this exact active gate; stops at terminal receipt."""
from pathlib import Path
import json
import re
import sys
import time

folder = (Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else
    Path(__file__).resolve().parents[3] / 'backend/test-output/release-gates/delivery-4295a17f3b6f/56374cec562e')
receipt = folder / 'receipt.json'
while True:
    value = json.loads(receipt.read_text(encoding='utf8'))
    logs = list(folder.glob('*.log'))
    latest = max(logs, key=lambda p: p.stat().st_mtime) if logs else None
    tail = ''
    if latest:
        with latest.open('rb') as stream:
            stream.seek(max(0, latest.stat().st_size - 2048))
            lines = stream.read().decode('utf8', errors='replace').strip().splitlines()
        tail = lines[-1][-240:] if lines else ''
    backend = folder / 'backend-tests.log'
    backend_text = backend.read_text(encoding='utf8', errors='replace') if backend.exists() else ''
    progress = re.findall(r'\[\s*(\d+)%\]', backend_text)
    failed = any('F' in match[1] or 'E' in match[1] for match in re.finditer(
        r'^([.sFE,xXrR]+)(?:\s+\[\s*\d+%\])?\r?$', backend_text, re.M))
    print(json.dumps({'status': value['status'],
        'passed': [row['name'] for row in value.get('checks', []) if row['exit_code'] == 0],
        'backend_percent': int(progress[-1]) if progress else None,
        'backend_failure_seen': failed,
        'latest_log': latest.name if latest else None, 'tail': tail}), flush=True)
    if value['status'] != 'RUNNING':
        break
    time.sleep(45)
