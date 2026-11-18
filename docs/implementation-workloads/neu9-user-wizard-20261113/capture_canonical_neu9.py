"""GET-only observation of the real user project, not a release test runner.

No creation, confirmation, fixture import or canonical model mutation is exposed.
Raw paginated data remains available for independent source coverage review.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import re

import httpx

PROJECT = 'network-project-20261113084252187-cbbfed0a'
BASE = 'http://127.0.0.1:13500'
RESOURCES = ('hardware-nodes', 'hardware-interfaces', 'functions',
             'interfaces', 'messages', 'signals', 'relations')

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--label', required=True)
args = parser.parse_args()
if not re.fullmatch(r'[a-z0-9-]{1,60}', args.label):
    parser.error('A short literal evidence label is required.')
target = Path(__file__).resolve().parent / ('canonical-' + args.label + '.json')
if target.exists():
    parser.error('Original evidence already exists; choose a new label.')

requests = []
with httpx.Client(base_url=BASE, headers={'X-Project-ID': PROJECT},
                  timeout=60, trust_env=False) as client:
    def get(path, **params):
        response = client.get(path, params=params)
        response.raise_for_status()
        requests.append({'method': 'GET', 'path': path, 'params': params,
                         'status': response.status_code})
        return response.json()

    def pages(resource):
        rows, offset = [], 0
        while True:
            page = get('/api/engineering/' + resource, limit=500, offset=offset)['items']
            rows.extend(page)
            if len(page) < 500:
                break
            offset += len(page)
        if len({str(row['id']) for row in rows}) != len(rows):
            raise ValueError('Duplicate IDs across pages: ' + resource)
        return rows

    data = {name: pages(name) for name in RESOURCES}
    workflow = get('/api/engineering/workflow', view='summary')
    if workflow.get('project_id') != PROJECT:
        raise ValueError('Project scope mismatch; do not accept this observation.')
    parameters = get('/api/engineering/workflow/parameters')
    snapshots = get('/api/engineering/workflow/snapshots')
    jobs = get('/api/simulations')

hardware = {str(row['id']): row for row in data['hardware-nodes']}
functions = {str(row['id']): row for row in data['functions']}
interfaces = {str(row['id']): row for row in data['interfaces']}
physical = {str(row['id']): row for row in data['hardware-interfaces']}
messages = {str(row['id']): row for row in data['messages']}
direct_signals, ambiguities = defaultdict(set), []
for signal in data['signals']:
    message = messages.get(str(signal.get('message_id')), {})
    interface = interfaces.get(str(message.get('interface_id')), {})
    function = functions.get(str(interface.get('function_id')), {})
    port = physical.get(str(message.get('hardware_interface_id')), {})
    owners = {str(value) for value in (interface.get('hardware_node_id'),
              function.get('hardware_node_id'), port.get('hardware_node_id')) if value}
    if len(owners) != 1 or not owners <= set(hardware):
        ambiguities.append({'signal_id': signal['id'], 'owner_candidates': sorted(owners)})
    else:
        direct_signals[next(iter(owners))].add(signal['id'])

summary = {
    'counts': {name: len(rows) for name, rows in data.items()},
    'hardware_by_device_type': dict(Counter(row['device_type'] for row in hardware.values())),
    'direct_signal_definitions_by_hardware': [{
        'id': key, 'name': row['name'], 'device_type': row['device_type'],
        'signal_ids': sorted(direct_signals[key]), 'count': len(direct_signals[key])
    } for key, row in hardware.items()],
    'signal_owner_ambiguities': ambiguities,
    'workflow_statuses': workflow.get('statuses'),
    'note': 'Direct owning definitions only; this is not a count of all received/routed input signals.'
}
record = {'observed_at': datetime.now(timezone.utc).isoformat(), 'project_id': PROJECT,
          'observation_only': True, 'acceptance_claimed': False, 'requests': requests,
          'summary': summary, 'resources': data, 'workflow': workflow,
          'parameters': parameters, 'snapshots': snapshots, 'jobs': jobs}
target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({'evidence': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
                  'counts': summary['counts'], 'acceptance_claimed': False}))
