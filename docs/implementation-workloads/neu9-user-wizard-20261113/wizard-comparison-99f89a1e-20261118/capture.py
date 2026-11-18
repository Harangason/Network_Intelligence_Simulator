"""Read-only Git comparison: export selected sources without changing checkout."""
from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
REVISIONS = {'nov02': '99f89a1eb177e6135c4a420a6f16c97bd751d40a', 'head': 'HEAD'}
SEEDS = [
    'frontend/src/features/agent/lib/engineering-specification.ts',
    'frontend/src/features/agent/lib/equipment-clustering.ts',
    'frontend/src/features/agent/lib/document-clarification.ts',
    'frontend/src/features/communication/lib/technology-catalog-selection.ts',
]
REVIEW = [
    'frontend/src/features/agent/ui/agent-chat-core.tsx',
    'frontend/src/features/agent/lib/engineering-agent.ts',
    'frontend/src/app/globals.css',
    'backend/nis/agent/orchestration/local_reasoner.py',
    'backend/nis/agent/orchestration/project_intake.py',
    'backend/nis/agent/tools/services.py',
]

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

manifest = {'baseline': REVISIONS['nov02'], 'head': git('rev-parse', 'HEAD').decode().strip(), 'files': {}}
for label, revision in REVISIONS.items():
    paths = set(git('ls-tree', '-r', '--name-only', revision, 'frontend/src').decode().splitlines())
    visited = set()
    queue = list(SEEDS)
    while queue:
        path = queue.pop()
        if path in visited or path not in paths:
            continue
        visited.add(path)
        data = git('show', f'{revision}:{path}')
        target = OUT / label / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest['files'][f'{label}/{path}'] = hashlib.sha256(data).hexdigest()
        for dependency in re.findall(r'''(?:from\s*|import\s*)['"](\.[^'"]+)['"]''', data.decode()):
            relative = (ROOT / path).parent.joinpath(dependency).resolve().relative_to(ROOT).as_posix()
            for candidate in [relative, relative + '.ts', relative + '.json', relative + '/index.ts']:
                if candidate in paths:
                    queue.append(candidate)
                    break
    for path in REVIEW:
        data = git('show', f'{revision}:{path}')
        target = OUT / label / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest['files'][f'{label}/{path}'] = hashlib.sha256(data).hexdigest()
for name, args in {
    'baseline-to-head.patch': ['diff', '99f89a1e', 'HEAD', '--', *SEEDS, *REVIEW],
    'head-to-working.patch': ['diff', 'HEAD', '--', *SEEDS, *REVIEW],
    'baseline-to-working.patch': ['diff', '99f89a1e', '--', *SEEDS, *REVIEW],
}.items():
    (OUT / name).write_bytes(git(*args))
manifest['working_files'] = {path: hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in SEEDS+REVIEW}
(OUT / 'capture-manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'captured_files': len(manifest['files']), 'head': manifest['head'], 'output': str(OUT)}))
