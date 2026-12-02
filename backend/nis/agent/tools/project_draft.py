"""DE: Gemeinsamer, versionierter Projektentwurf für Chat und Wizard.

EN: Shared, revisioned project draft for chat and wizard. Drafts are not
canonical hardware and never grant proposal approval or invent a transport.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from backend.nis.infrastructure.persistence.db import ConcurrentUpdateError, get_connection, get_pool
from backend.nis.engineering.requirements.generation_rule_manager import industry_candidates as generation_industry_candidates
from backend.nis.engineering.requirements.generation_rule_manager import resolve_generation_policy
from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.agent.tools import conversation as conversation


class DeviceUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    device_id: str = Field(min_length=1, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    known_kind: bool | None = None
    owner_id: str | None = Field(default=None, max_length=80)
    technology: str | None = Field(default=None, min_length=1, max_length=80)
    technologies: list[str] | None = Field(default=None, min_length=1, max_length=32)
    command: dict | None = None
    purpose: str | None = Field(default=None, min_length=1, max_length=500)


class DraftCommand(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: str = Field(pattern='^(CREATE|AMEND|RESOLVE)$')
    operation_id: str = Field(min_length=8, max_length=120)
    revision: int | None = Field(default=None, ge=1)
    requirement: str = Field(default='', max_length=16000)
    industry: str | None = Field(default=None, max_length=80)
    devices: list[DeviceUpdate] = Field(default_factory=list, max_length=1000)
    remove_device_ids: list[str] = Field(default_factory=list, max_length=1000)
    allow_simulation_defaults: bool | None = None


_COUNTS = {'ein': 1, 'eine': 1, 'einen': 1, 'einem': 1, 'one': 1,
           'zwei': 2, 'two': 2, 'drei': 3, 'three': 3, 'vier': 4,
           'four': 4, 'fünf': 5, 'fuenf': 5, 'five': 5, 'sechs': 6,
           'six': 6, 'sieben': 7, 'seven': 7, 'acht': 8, 'eight': 8,
           'neun': 9, 'nine': 9, 'zehn': 10, 'ten': 10}
_NUMBER = r'(\d+|' + '|'.join(_COUNTS) + ')'


def _negated(text, match):
    """Ignore explicitly excluded alternatives, without discarding later clauses."""
    prefix = re.split(r'[.!?;,\n]|\b(?:sondern|but|instead|und|and)\b', text[:match.start()], flags=re.I)[-1]
    if re.search(r'\b(?:kein\w*|nicht|ohne|nix|no|not|non)\b', ' '.join(prefix.split()[-4:]), re.I):
        return True
    return bool(re.match(r'\s+(?:(?:ist|is)\s+)?(?:ausgeschlossen|unerwünscht|nicht\s+gewünscht|excluded)\b', text[match.end():], re.I))


def industry_candidates(text):
    """Compatibility wrapper around the central generation rule manager."""
    return generation_industry_candidates(text)


def explicit_industry(text):
    found = industry_candidates(text)
    return next(iter(found)) if len(found) == 1 else None


def migrate_draft(value):
    """Read v1 without changing identity/revision; persist v2 on the next edit.

    Unknown future versions must never be interpreted as today's schema.
    """
    if value is None:
        return None
    draft = deepcopy(value)
    version = draft.get('schema_version')
    if version not in {1, 2}:
        raise ValueError(f'Nicht unterstützte Entwurfsversion {version}. Gespeicherten Entwurf nicht überschreiben.')
    if draft.get('project_id') != current_project_id():
        raise ValueError('Der gespeicherte Entwurf gehört nicht zum aktuellen Projekt.')
    if type(draft.get('revision')) is not int or draft['revision'] < 1 or not draft.get('draft_id'):
        raise ValueError('Die Identität des gespeicherten Entwurfs ist ungültig.')
    if not isinstance(draft.get('devices'), list) or len({d['id'] for d in draft['devices']}) != len(draft['devices']):
        raise ValueError('Der gespeicherte Entwurf besitzt ungültige Geräteidentitäten.')
    draft.setdefault('removed_device_ids', [])
    if not draft.get('generation_policy'):
        source_text = '\n'.join(str(item.get('text') or '') for item in draft.get('sources') or [])
        bus_types = [technology for device in draft['devices']
                     for technology in (device.get('technologies') or [device.get('technology')]) if technology]
        draft['generation_policy'] = resolve_generation_policy(
            source_text,
            industry=draft.get('industry'),
            bus_types=bus_types,
        )
    draft['schema_version'] = 2
    return draft


def parse_requirement(requirement: str, industry: str | None = None) -> dict:
    """Extract only explicit inventory. Missing facts become actionable gaps."""
    from backend.nis.agent.orchestration.project_intake import document_quantity_analysis, document_source_references, document_component_sources
    from backend.nis.agent.tools.inventory_quantities import mask_invalid_quantity_tokens, canonical_quantity_line
    source_quantities = document_quantity_analysis(requirement)
    counting_text = mask_invalid_quantity_tokens(requirement)
    allowed_counts = {
        role: source_quantities['roles'][key]['quantity']
        for key, role in [('sensors', 'SENSOR'), ('actuators', 'ACTUATOR'),
                          ('ecus', 'CONTROLLER'), ('gateways', 'GATEWAY')]
        if source_quantities['roles'][key]['state'] == 'KNOWN'
    }
    # Admission is per original quantified clause, not merely per role budget.
    # Ambiguous qualified clauses fail closed; source offsets remain unchanged by masking.
    role_keys = {'SENSOR': 'sensors', 'ACTUATOR': 'actuators', 'CONTROLLER': 'ecus', 'GATEWAY': 'gateways'}
    source_rows = document_source_references(requirement)
    source_units = document_component_sources(source_rows)
    row_spans = {}
    cursor = 0
    for source_row in source_rows:
        row_spans[source_row['source_ref']] = (cursor, cursor + len(source_row['text']))
        cursor += len(source_row['text'])
    def admits_quantity(role, quantity, start, end, matched_text):
        for unit in source_units:
            policy = unit.get('policy') or {}
            span = row_spans.get(unit['source_ref'].split('.')[0])
            if (span and span[0] <= start < end <= span[1]
                    and unit.get('inventory_role') == role and unit.get('source_intent') == 'INVENTORY'
                    and policy.get('kind') == 'INSTANCE' and policy.get('role') == role
                    and policy.get('quantity') == quantity
                    and unit['text'].strip() == requirement[span[0]:span[1]].strip()):
                return True
        for row in source_quantities['evidence']:
            span = row.get('source_clause_span')
            if (row.get('role') != role_keys.get(role) or row.get('quantity') != quantity
                    or row.get('quantity_constraint') or not span or not (span[0] <= start < end <= span[1])):
                continue
            # The numeric match must be the same registered source family, not
            # another equal-sized group in the same source clause.
            if not re.search(r'(?<!\w)' + re.escape(row['family']) + r'(?!\w)', canonical_quantity_line(matched_text)):
                continue
            before = requirement[span[0]:start]
            after = requirement[end:span[1]]
            if re.search(r'\b(?:optional(?:e[rsnm]?)?|optionally|maximal|maximum|mindestens|minimum|höchstens|hoechstens|at\s+most|at\s+least|bis\s+zu|up\s+to)\b', before, re.I):
                continue
            if re.match(r'^\s*(?:optional(?:e[rsnm]?)?|optionally|maximal|maximum|mindestens|minimum|höchstens|hoechstens|at\s+most|at\s+least)\b', after, re.I):
                continue
            return True
        return False

    devices = {}
    count_derived = set()
    counts = {}
    issues = []
    pi = any(not _negated(requirement, match) for match in re.finditer(
        r'\b(?:raspberry|rasberry|rasperry|respary)[\s-]*pi\b|\braspi\b', requirement, re.I))

    def add(name, role, source, *, known_kind=True, count_derived_slot=False):
        key = name.casefold()
        existing = devices.get(key)
        if existing and existing['role'] != role:
            issues.append({'code': 'DEVICE_ROLE_CONFLICT', 'device': name,
                           'message': f'{name}: widersprüchliche Gerätearten.', 'action': 'CORRECT_REQUIREMENT'})
            return
        if count_derived_slot:
            count_derived.add(key)
        devices[key] = {'id': hashlib.sha256((role + ':' + key).encode()).hexdigest()[:20],
                        'name': name, 'role': role, 'source': source,
                        'known_kind': known_kind, 'source_known_kind': known_kind, 'technology': None, 'owner_id': None}

    if pi and not any(row['quantity'] == 0 and re.search(r'raspberry', row['family'], re.I) for row in source_quantities['evidence']):
        add('RaspberryPi', 'CONTROLLER', 'Raspberry Pi in der Nutzeranforderung')
    for match in re.finditer(r'\b(Controller|ECU|SPS|PLC|Sensor|Aktor|Gateway)\s*(?:namens|named|:)\s*["„\']([^"“\'\n]+)["“\']', requirement, re.I):
        if _negated(requirement, match):
            continue
        role = {'sensor': 'SENSOR', 'aktor': 'ACTUATOR', 'gateway': 'GATEWAY'}.get(match[1].lower(), 'CONTROLLER')
        add(match[2].strip(), role, match[0])
    for role, pattern, stem, known in [
        ('SENSOR', r'temperatur(?:mess)?sensor(?:en|s)?|temperature\s+sensors?|sensor(?:en|s)?\s+(?:(?:für|fuer|zur messung von)\s+temperatur(?:en)?|(?:die\s+)?temperatur(?:en)?\s+messen|for\s+temperatures?)', 'Temperatursensor', True),
        ('SENSOR', r'druck[\s-]*sensor(?:en|s)?|pressure\s+sensors?', 'Drucksensor', True),
        ('SENSOR', r'feuchtigkeits(?:mess)?sensor(?:en|s)?|humidity\s+sensors?', 'Feuchtigkeitssensor', True),
        ('SENSOR', r'stromsensor(?:en|s)?|current\s+sensors?', 'Stromsensor', True),
        ('SENSOR', r'spannungssensor(?:en|s)?|voltage\s+sensors?', 'Spannungssensor', True),
        ('ACTUATOR', r'ventil[\s-]*aktor(?:en)?|ventil(?:e|en)?|valves?|aktor(?:en)?\s+(?:(?:für|fuer)\s+ventile|zum\s+(?:steuern\s+von\s+ventilen|ventil\s+steuern|(?:proportional\s+)?schlie(?:ß|ss)en\s+(?:eines?\s+)?ventils?))', 'Ventilaktor', True),
        ('SENSOR', r'sensor(?:en|s)?', 'Sensor', False),
        ('ACTUATOR', r'aktor(?:en)?|actuators?', 'Aktor', False),
    ]:
        matches = [match for match in re.finditer(r'\b' + _NUMBER + r'\s+(?:' + pattern + r')\b', counting_text, re.I)
                   if not _negated(requirement, match) and role in allowed_counts
                   and (int(match[1]) if match[1].isdigit() else _COUNTS[match[1].lower()]) <= allowed_counts[role]
                   and admits_quantity(role, int(match[1]) if match[1].isdigit() else _COUNTS[match[1].lower()], match.start(), match.end(), match.group(0))]
        if not matches or (not known and any(d['role'] == role for d in devices.values())):
            continue
        match = matches[-1]
        number = int(match[1]) if match[1].isdigit() else _COUNTS[match[1].lower()]
        if number > 1000:
            raise ValueError('Maximal 1000 Geräte pro Geräteart.')
        counts[role] = counts.get(role, 0) + number
        for i in range(number):
            add(f'{stem}{i + 1}', role, requirement[match.start():match.end()], known_kind=known, count_derived_slot=True)
    if re.search(r'\b(?:ventile(?:n)?|valves|aktoren|actuators)\b', requirement, re.I) and 'ACTUATOR' not in counts and not any(d['role'] == 'ACTUATOR' for d in devices.values()):
        issues.append({'code': 'ACTUATOR_COUNT_REQUIRED', 'message': 'Wie viele Ventile bzw. Aktoren sollen gesteuert werden?', 'action': 'SPECIFY_COUNT'})
    # Preserve the entire requested inventory, including qualified/compound
    # roles. Unspecified identities are draft slots, never confirmed hardware
    # capabilities, connections or canonical model objects.
    from backend.nis.agent.tools.inventory_details import details
    explicit_groups = details(requirement, allowed_counts=allowed_counts, admit_quantity=admits_quantity)
    original_rows = dict(zip(counting_text.splitlines(), requirement.splitlines()))
    for group in explicit_groups:
        group['source'] = '\n'.join(original_rows.get(line, line) for line in group['source'].splitlines())
    for role in {g['role'] for g in explicit_groups}:
        # Prefer explicit typed lines to the earlier prose fallback for this
        # role. Keep user-named objects when there is no matching line group.
        for key in [k for k, d in devices.items() if d['role'] == role]:
            del devices[key]
        for group in (g for g in explicit_groups if g['role'] == role):
            stem = re.sub(r'[^\w]', '', group['name'])
            if re.search(r'raspberry', stem, re.I): stem = 'RaspberryPi'
            for index in range(group['count']):
                name = stem if group['count'] == 1 and role in {'CONTROLLER', 'GATEWAY'} else f'{stem}{index + 1}'
                add(name, role, group['source'], known_kind=group['known_kind'], count_derived_slot=True)
                devices[name.casefold()].update(technology=group['technology'],
                    connection_candidates=group['connection_candidates'], purpose=group['name'] if group['known_kind'] else None)
                if group.get('technologies'):
                    devices[name.casefold()]['technologies'] = group['technologies']
    for key, role, stem in [('sensors', 'SENSOR', 'Sensor'), ('actuators', 'ACTUATOR', 'Aktor'),
                            ('ecus', 'CONTROLLER', 'Controller'), ('gateways', 'GATEWAY', 'Gateway')]:
        state = source_quantities['roles'][key]
        # A conflicting or ungrounded numeric parser result must not produce
        # anonymous inventory. Explicit user-named identities remain visible.
        if state['state'] != 'KNOWN':
            for name in [name for name, device in devices.items() if device['role'] == role and name in count_derived]:
                del devices[name]
            counts.pop(role, None)
            if state['evidence_ids']:
                issues.append({'code': 'SOURCE_QUANTITY_REVIEW_REQUIRED', 'device': role,
                    'message': f'{role}: Quellenmenge oder Systembezug bleibt offen; ursprüngliche Angaben ausdrücklich klären.',
                    'action': 'CORRECT_REQUIREMENT'})
        if state['state'] == 'KNOWN' and state['quantity'] == 0:
            for name in [name for name, device in devices.items() if device['role'] == role and name in count_derived]:
                del devices[name]
        current = sum(d['role'] == role for d in devices.values())
        target = state['quantity'] if state['state'] == 'KNOWN' else current
        if state['state'] == 'KNOWN':
            counts[role] = target
        if current > target:
            issues.append({'code': 'SOURCE_QUANTITY_REVIEW_REQUIRED', 'device': role,
                'message': f'{role}: {target} laut Quelle, aber {current} benannte Geräte; Widerspruch vor Planung klären.',
                'action': 'CORRECT_REQUIREMENT'})
        index = 0
        while current < target:
            index += 1
            name = f'{stem}{index}'
            if name.casefold() in devices:
                continue
            add(name, role, f'Aus ausdrücklich genanntem Geräteumfang ({target}), Typ/Funktion noch zu klären',
                known_kind=False)
            current += 1
    controllers = [d for d in devices.values() if d['role'] in {'CONTROLLER', 'GATEWAY'}]
    endpoints = [d for d in devices.values() if d['role'] in {'SENSOR', 'ACTUATOR'}]
    if endpoints and not controllers:
        issues.append({'code': 'CONTROLLER_REQUIRED', 'message': 'Welcher Controller verarbeitet die Messwerte oder steuert die Aktoren?', 'action': 'ADD_CONTROLLER'})
    for device in endpoints:
        if not device['known_kind']:
            issues.append({'code': 'DEVICE_KIND_REQUIRED', 'device': device['name'],
                           'message': f"{device['name']}: Welcher Gerätetyp und welche Aufgabe?", 'action': 'SPECIFY_DEVICE'})
        if controllers:
            issues.append({'code': 'OWNER_REQUIRED', 'device': device['name'],
                           'message': f"{device['name']}: Controller-Zuordnung bestätigen.",
                           'action': 'ASSIGN_CONTROLLER', 'candidates': [d['id'] for d in controllers]})
    if not devices:
        issues.append({'code': 'INVENTORY_REQUIRED', 'message': 'Welche Geräte und Funktionen soll das Projekt enthalten?', 'action': 'SPECIFY_DEVICE'})
    candidates = industry_candidates(requirement)
    resolved_industry = industry or (next(iter(candidates)) if len(candidates) == 1 else None)
    if not candidates and not resolved_industry and pi:
        resolved_industry = 'embedded_systems'
    if not resolved_industry:
        issues.append({'code': 'INDUSTRY_REQUIRED', 'message': 'Für welchen Einsatzbereich wird das Projekt geplant?', 'action': 'SET_INDUSTRY'})
    for device in devices.values():
        if device['technology']:
            continue
        issues.append({'code': 'CONNECTION_REQUIRED', 'device': device['name'],
                       'message': f"{device['name']}: Physische Anschlüsse sind noch offen.", 'action': 'SPECIFY_CONNECTION'})
    for issue in issues:
        issue['id'] = hashlib.sha256((issue['code'] + ':' + issue.get('device', '')).encode()).hexdigest()[:20]
    bus_types = [device['technology'] for device in devices.values() if device.get('technology')]
    generation_policy = resolve_generation_policy(
        requirement,
        industry=resolved_industry,
        bus_types=bus_types,
    )
    return {'devices': list(devices.values()), 'declared_counts': counts, 'quantity_analysis': source_quantities,
            'industry': resolved_industry, 'generation_policy': generation_policy,
            'issues': issues}


def inspect(_=None):
    """Return the persisted draft in the authoritative project context."""
    return migrate_draft(conversation.snapshot(current_project_id()).get('engineering_draft'))


def resolve_devices(draft, updates):
    """Validate explicit edits against this draft, without implicit references."""
    devices = {d['id']: d for d in draft['devices']}
    for update in updates:
        if update.device_id not in devices:
            raise ValueError('Das Gerät gehört nicht zu diesem Entwurf.')
        device = devices[update.device_id]
        changes = update.model_dump(exclude_unset=True, exclude={'device_id'})
        if changes.get('owner_id'):
            owner = devices.get(changes['owner_id'])
            if not owner or owner['role'] not in {'CONTROLLER', 'GATEWAY'} or owner['id'] == device['id']:
                raise ValueError('Die Controller-Zuordnung ist ungültig.')
        if changes.get('technology'):
            from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
            # Only actual register technologies can resolve a connection gap.
            technology_id = DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(changes['technology'])
            DEFAULT_TECHNOLOGY_REGISTRY.profile(technology_id)
            changes['technology'] = technology_id
        if changes.get('technologies'):
            from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
            ids = list(dict.fromkeys(DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(value) for value in changes['technologies']))
            for technology_id in ids:
                DEFAULT_TECHNOLOGY_REGISTRY.profile(technology_id)
            if device['role'] not in {'CONTROLLER', 'GATEWAY'} and len(ids) > 1:
                raise ValueError('Mehrere Endpunktanschlüsse benötigen eine explizite Zuordnung der Messwerte oder Befehle.')
            if changes.get('technology') and changes['technology'] not in ids:
                raise ValueError('Der primäre Anschluss fehlt in den bestätigten Geräteanschlüssen.')
            changes['technologies'] = ids
            # Legacy consumers require a primary interface. This is only the
            # first explicitly listed connection, not an inferred capability.
            changes.setdefault('technology', ids[0])
        confirmed_connections = changes.get('technologies', device.get('technologies'))
        primary_connection = changes.get('technology', device.get('technology'))
        if confirmed_connections and primary_connection not in confirmed_connections:
            raise ValueError('Der primäre Anschluss fehlt in den bestätigten Geräteanschlüssen. Die Anschlussliste ausdrücklich aktualisieren.')
        if 'name' in changes:
            if changes['name'] is None or not changes['name'].strip():
                raise ValueError('Ein Gerätename darf nicht leer sein.')
            changes['name'] = changes['name'].strip()
        if changes.get('purpose'):
            if not changes['purpose'].strip():
                raise ValueError('Die Geräteaufgabe darf nicht leer sein.')
            changes['known_kind'] = True
        elif 'purpose' in changes and 'known_kind' not in changes:
            changes['known_kind'] = device.get('source_known_kind',
                device.get('known_kind', False) if not device.get('confirmed_fields', {}).get('purpose') else False)
        device.update(changes)
        if changes:
            device.setdefault('confirmed_fields', {}).update(deepcopy(changes))
    names = [d['name'].strip().casefold() for d in devices.values()]
    if len(set(names)) != len(names):
        raise ValueError('Gerätenamen müssen im Entwurf eindeutig sein.')
    reevaluated = {'CONTROLLER_REQUIRED', 'OWNER_REQUIRED', 'DEVICE_KIND_REQUIRED', 'CONNECTION_REQUIRED', 'INDUSTRY_REQUIRED', 'ACTUATOR_COMMAND_REQUIRED', 'INVENTORY_REQUIRED'}
    draft['issues'] = [i for i in draft['issues'] if i['code'] not in reevaluated]
    controllers = [d for d in devices.values() if d['role'] in {'CONTROLLER', 'GATEWAY'}]
    def issue(code, message, action, device=None):
        draft['issues'].append({'id': hashlib.sha256((code + ':' + (device or {}).get('id', '')).encode()).hexdigest()[:20],
                                'code': code, 'message': message, 'action': action,
                                **({'device': device['name'], 'device_id': device['id']} if device else {})})
    if not draft['industry']:
        issue('INDUSTRY_REQUIRED', 'Für welchen Einsatzbereich wird das Projekt geplant?', 'SET_INDUSTRY')
    if not devices:
        issue('INVENTORY_REQUIRED', 'Welche Geräte soll das Projekt enthalten?', 'SPECIFY_DEVICE')
    for device in devices.values():
        if device['role'] in {'SENSOR', 'ACTUATOR'}:
            if not controllers:
                issue('CONTROLLER_REQUIRED', f"{device['name']}: Controller ergänzen.", 'ADD_CONTROLLER', device)
            elif not device.get('owner_id'):
                issue('OWNER_REQUIRED', f"{device['name']}: Controller zuordnen.", 'ASSIGN_CONTROLLER', device)
            if not device.get('known_kind'):
                issue('DEVICE_KIND_REQUIRED', f"{device['name']}: Typ und Aufgabe angeben.", 'SPECIFY_DEVICE', device)
        if not device.get('technology'):
            issue('CONNECTION_REQUIRED', f"{device['name']}: Physische Anschlüsse angeben.", 'SPECIFY_CONNECTION', device)
        if device['role'] == 'ACTUATOR' and not device.get('command'):
            issue('ACTUATOR_COMMAND_REQUIRED', f"{device['name']}: Stellbefehl und Kodierung festlegen (zum Beispiel Auf/Zu oder Stellposition).", 'SPECIFY_COMMAND', device)
    source_text = '\n'.join(str(item.get('text') or '') for item in draft.get('sources') or [])
    bus_types = [technology for device in devices.values()
                 for technology in (device.get('technologies') or [device.get('technology')]) if technology]
    draft['generation_policy'] = resolve_generation_policy(
        source_text,
        industry=draft.get('industry'),
        bus_types=bus_types,
    )
    return draft


REFERENCE_DESIGN_MARKER = '- Dokument-Referenzentwurf: '


def inspect_reference_design():
    """Inspect the shared draft's reference candidate without creating a model."""
    state = conversation.snapshot(current_project_id())
    record = deepcopy((state.get('engineering_draft') or {}).get('reference_design'))
    if record and record.get('status') == 'ACCEPTED' and record.get('proposal', {}).get('communication') and not record.get('value_origin_review'):
        record['value_origin_review_required'] = True
        # Read-only migration view: derive current known origins and UNKNOWN
        # findings without changing the saved record or accepting a decision.
        from backend.nis.agent.orchestration.project_intake import prepare_reference_design, validate_reference_design
        try:
            prepared = prepare_reference_design(record['request'])
            record['proposal'] = validate_reference_design(record['proposal'], prepared)['proposal']
        except ValueError as error:
            record['value_origin_review_error'] = str(error)
    return record


def generate_reference_design(arguments):
    """Use the native local planner, preserving its draft and source revision."""
    import asyncio
    from datetime import datetime, timezone
    from backend.nis.agent.orchestration.project_intake import prepare_reference_design
    from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
    prepared = prepare_reference_design({key: value for key, value in arguments.items() if not key.startswith('_')})
    operation_id = prepared['request'].get('source_request_id') or str(uuid4())
    project_id = current_project_id()
    lock_name = f'nis:wizard-reference:{project_id}'
    state = conversation.read()
    draft = deepcopy(state.get('engineering_draft') or {
        'schema_version': 2, 'source_format': 'REFERENCE_DOCUMENT', 'draft_id': str(uuid4()),
        'revision': 0, 'project_id': current_project_id(), 'mode': prepared['request']['mode'],
        'original_requirement': prepared['source_evidence']['source_text'],
        'devices': [], 'issues': [], 'sources': [{'source': 'REVIEWED_DOCUMENT', 'text': prepared['source_evidence']['source_text'],
            'source_sha256': prepared['source_sha256']}], 'removed_device_ids': [],
    })
    pending = draft.get('reference_generation') or {}
    if draft.get('source_format') == 'REFERENCE_DOCUMENT':
        draft['mode'] = prepared['request']['mode']
    if pending.get('operation_id') == operation_id and pending.get('request_sha256') != prepared['request_sha256']:
        raise ConcurrentUpdateError('Dieselbe Referenzoperation darf nicht andere Quellen verwenden.')
    if pending.get('status') == 'RUNNING':
        # A server restart releases session locks. A saved RUNNING row alone
        # must not prevent a new worker from resuming the same source.
        with get_connection() as conn:
            available = conn.execute(
                'SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS available',
                (lock_name,),
            ).fetchone()['available']
        if not available:
            raise ConcurrentUpdateError('Dieser Referenzauftrag läuft bereits. Den gespeicherten Stand abwarten.')
    existing = draft.get('reference_design')
    if existing:
        prior_request = existing.get('request') or {}
        # A retry carries a new transport operation ID. Equivalent source
        # inputs still refer to the already validated project draft revision.
        same_inputs = (
            {key: value for key, value in prior_request.items() if key != 'source_request_id'}
            == {key: value for key, value in prepared['request'].items() if key != 'source_request_id'}
        )
        if (existing.get('request_sha256') == prepared['request_sha256']
                or (same_inputs and existing.get('catalog_sha256') == prepared['catalog_sha256']
                    and existing.get('source_sha256') == prepared['source_sha256'])):
            return deepcopy(existing)
    if existing:
        history = draft.setdefault('reference_design_history', [])
        history.append(deepcopy(existing))
        del history[:-20]
    draft.pop('reference_design', None)
    generation_token = str(uuid4())
    draft['reference_generation'] = {'token': generation_token, 'operation_id': operation_id,
        'request_sha256': prepared['request_sha256'], 'source_sha256': prepared['source_sha256'], 'status': 'RUNNING'}
    draft['revision'] += 1
    if draft.get('source_format') == 'REFERENCE_DOCUMENT':
        draft['status'] = 'REFERENCE_PLANNING'
    state['engineering_draft'] = draft
    conversation.write(state)
    from backend.nis.agent.tools.runtime import PostCommitAction
    def generate():
        async def infer():
            reasoner = LocalEngineeringReasoner()
            reasoner.reference_checkpoint_project = current_project_id()
            try:
                return await reasoner.plan_reference_design(prepared)
            finally:
                await reasoner.client.aclose()
        try:
            candidate = asyncio.run(infer())
        except (Exception, asyncio.CancelledError) as error:
            cancelled = isinstance(error, asyncio.CancelledError)
            message = 'Referenzplanung abgebrochen; kein unvollständiger Entwurf wurde übernommen.' if cancelled else str(error)
            failed = conversation.read()
            current = failed.get('engineering_draft') or {}
            generation = current.get('reference_generation') or {}
            if generation.get('token') == generation_token:
                generation.update(status='CANCELED' if cancelled else 'FAILED', error=message[:2000])
                if current.get('source_format') == 'REFERENCE_DOCUMENT':
                    current['status'] = 'REFERENCE_CANCELED' if cancelled else 'REFERENCE_FAILED'
                conversation.write(failed)
            if cancelled:
                from backend.nis.agent.api.tool_contract import ToolResult, ToolStatus
                return ToolResult(success=False, status=ToolStatus.BLOCKED,
                                  findings=[{'code': 'DOCUMENT_REQUEST_CANCELED', 'severity': 'ERROR', 'message': message}])
            raise
        state = conversation.read()
        draft = state.get('engineering_draft') or {}
        generation = draft.get('reference_generation') or {}
        if generation.get('token') != generation_token or generation.get('request_sha256') != candidate['request_sha256']:
            raise ConcurrentUpdateError('Ein neuerer Referenzauftrag hat diesen Entwurf abgelöst. Aktuellen Quellenstand prüfen.')
        record = {**deepcopy(candidate), 'design_id': str(uuid4()), 'revision': 1,
                  'draft_id': draft['draft_id'], 'operation_id': operation_id,
                  'created_at': datetime.now(timezone.utc).isoformat()}
        draft['reference_design'] = record
        generation['status'] = 'REVIEW_REQUIRED'
        draft['revision'] += 1
        record['draft_revision'] = draft['revision']
        if draft.get('source_format') == 'REFERENCE_DOCUMENT':
            draft['status'] = 'REFERENCE_REVIEW_REQUIRED'
        conversation.write(state)
        return deepcopy(record)

    def dispatch():
        # This session is separate from the project mutation transaction and
        # keeps the worker claim across inference without holding row locks.
        with get_pool().connection() as lock_conn:
            acquired = lock_conn.execute(
                'SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired', (lock_name,),
            ).fetchone()['acquired']
            if not acquired:
                raise ConcurrentUpdateError('Eine Referenzplanung für dieses Projekt läuft bereits.')
            try:
                current = lock_conn.execute(
                    "SELECT state #>> '{engineering_draft,reference_generation,token}' AS token "
                    'FROM engineering_agent_conversations WHERE project_id=%s', (project_id,),
                ).fetchone()
                lock_conn.commit()
                if not current or current['token'] != generation_token:
                    raise ConcurrentUpdateError('Ein neuerer Referenzauftrag hat diesen Entwurf abgelöst.')
                return generate()
            finally:
                lock_conn.rollback()
                lock_conn.execute('SELECT pg_advisory_unlock(hashtextextended(%s, 0))', (lock_name,))
    return PostCommitAction(dispatch, lambda: None)


def _reference_origin_binding(record):
    from backend.nis.agent.orchestration.project_intake import _reference_digest
    accepted_origin = record.get('status') == 'ACCEPTED' and bool(record.get('value_origin_review'))
    return {'project_id': current_project_id(), 'design_id': record['design_id'],
            'revision': record['revision'] - (1 if accepted_origin else 0),
            'source_sha256': record['source_sha256'], 'request_sha256': record['request_sha256'],
            'proposal_sha256': _reference_digest(record.get('generated_proposal', record['proposal']))}


def accept_reference_design(arguments):
    """Human draft review; all value-origin authority stays in this server record."""
    from datetime import datetime, timezone
    from typing import Literal
    from backend.nis.agent.orchestration.project_intake import (prepare_reference_design,
        validate_reference_design, ReferenceSource, ReferenceDesignProposal, reference_value_origin_review, _reference_digest)
    review_limit = ReferenceDesignProposal.model_json_schema()['properties']['communication']['maxItems']
    class OriginDecision(BaseModel):
        model_config = ConfigDict(extra='forbid', strict=True)
        communication_id: str = Field(min_length=1, max_length=120)
        action: Literal['PRIMARY_MEASUREMENT', 'CONFIRM_ADDITIONAL', 'DISCARD']
        reference_source_id: str | None = Field(default=None, min_length=1, max_length=120)
        source_quote: str | None = Field(default=None, min_length=1, max_length=200000)
    class AcceptReference(BaseModel):
        model_config = ConfigDict(extra='forbid')
        design_id: str = Field(min_length=1, max_length=80)
        revision: int = Field(strict=True, ge=1)
        request_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
        value_origin_decisions: list[OriginDecision] = Field(default_factory=list, max_length=review_limit)
        value_origin_sources: list[ReferenceSource] = Field(default_factory=list, max_length=review_limit)
    request = AcceptReference.model_validate({key:value for key,value in arguments.items() if not key.startswith('_')})
    review_payload = {'value_origin_decisions':[row.model_dump(mode='json', exclude_none=True) for row in request.value_origin_decisions],
                      'value_origin_sources':[row.model_dump(mode='json') for row in request.value_origin_sources]}
    review_hash = _reference_digest(review_payload)
    state = conversation.read(); draft = state.get('engineering_draft') or {}
    record = draft.get('reference_design') or {}
    legacy = record.get('status') == 'ACCEPTED' and not record.get('value_origin_review')
    allowed_revisions = {request.revision, request.revision+1} if record.get('status') == 'ACCEPTED' and not legacy else {request.revision}
    if (record.get('project_id') != current_project_id() or record.get('design_id') != request.design_id
            or record.get('revision') not in allowed_revisions or record.get('request_sha256') != request.request_sha256):
        raise ConcurrentUpdateError('Der Referenzentwurf wurde geändert oder gehört zu einem anderen Projekt. Aktuelle Revision prüfen.')
    if record.get('status') == 'ACCEPTED' and not legacy:
        if record.get('value_origin_accept_request_sha256') != review_hash:
            raise ConcurrentUpdateError('Diese Reviewrevision enthält bereits andere Herkunftsentscheidungen.')
        return deepcopy(record)
    if record.get('status') != 'REVIEW_REQUIRED' and not legacy:
        raise ValueError('Nur ein aktueller Referenzvorschlag darf geprüft werden.')
    prepared = prepare_reference_design(record['request'])
    binding = _reference_origin_binding(record); prepared['value_origin_binding'] = binding
    original = deepcopy(record['proposal'])
    proposal, receipt = reference_value_origin_review(prepared, original,
        review_payload['value_origin_decisions'], review_payload['value_origin_sources'], binding)
    checked = validate_reference_design(proposal, prepared, value_origin_review=receipt)
    if checked['request_sha256'] != record['request_sha256'] or checked['catalog_sha256'] != record['catalog_sha256']:
        raise ConcurrentUpdateError('Quellen oder Referenzkatalog wurden geändert. Entwurf neu prüfen.')
    if checked['proposal']['unresolved']:
        raise ValueError('Der Referenzentwurf enthält offene Auslegungsangaben: '
            + '; '.join(item['message'] for item in checked['proposal']['unresolved'][:8]))
    if receipt['accepted_proposal_sha256'] != _reference_digest(checked['proposal']):
        raise ConcurrentUpdateError('Die normalisierte Werteherkunft passt nicht zum geprüften Entwurf.')
    record.update(status='ACCEPTED', revision=record['revision']+1,
        generated_proposal=original, proposal=checked['proposal'], decision_evidence=checked['decision_evidence'],
        value_origin_review=receipt, value_origin_accept_request_sha256=review_hash,
        reviewed_at=datetime.now(timezone.utc).isoformat(), review_source='EXPLICIT_DRAFT_REVIEW')
    record.pop('value_origin_review_required',None)
    draft['revision'] += 1; record['draft_revision'] = draft['revision']
    if draft.get('source_format') == 'REFERENCE_DOCUMENT':draft['status'] = 'REFERENCE_ACCEPTED'
    conversation.write(state)
    return deepcopy(record)


def reference_design_for_prompt(prompt):
    """Resolve only the accepted current server design, never client replacements."""
    from backend.nis.agent.orchestration.project_intake import prepare_reference_design, reviewed_document_evidence, validate_reference_design
    matches = re.findall(r'^- Dokument-Referenzentwurf:\s*(\{[^\r\n]*\})\s*$', prompt, re.M)
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError('Der Auftrag enthält mehrere widersprüchliche Referenzentwürfe.')
    marker = json.loads(matches[0])
    expected_fields = {'schema_version', 'design_id', 'revision', 'request_sha256', 'source_sha256',
                       'status', 'proposal', 'fact_id_map', 'decision_evidence', 'protected_fields'}
    if isinstance(marker, dict) and 'value_origin_review' in marker:
        expected_fields.add('value_origin_review')
    if (not isinstance(marker, dict) or set(marker) != expected_fields
            or marker.get('schema_version') != 1 or marker.get('status') != 'ACCEPTED'):
        raise ValueError('Ungültige oder ungeprüfte Referenzmetadaten im Auftrag.')
    record = inspect_reference_design() or {}
    if (record.get('project_id') != current_project_id() or record.get('status') != 'ACCEPTED'
            or marker.get('design_id') != record.get('design_id') or marker.get('revision') != record.get('revision')
            or marker.get('request_sha256') != record.get('request_sha256')):
        raise ConcurrentUpdateError('Der Referenzentwurf ist nicht aktuell bestätigt. Seine normale Review-Revision übernehmen.')
    if any(marker.get(key) != record.get(key) for key in ('proposal', 'fact_id_map', 'decision_evidence', 'protected_fields', 'source_sha256')):
        raise ValueError('Der Auftrag darf die serverseitig geprüften Referenzannahmen nicht ersetzen.')
    if record.get('value_origin_review') != marker.get('value_origin_review'):
        raise ConcurrentUpdateError('Die gespeicherte Werteherkunft wurde verändert. Aktuelle Review übernehmen.')
    evidence = reviewed_document_evidence(prompt, expected_project_id=current_project_id())
    original = reviewed_document_evidence(record['request']['prompt'], expected_project_id=current_project_id())
    if evidence is None or evidence != original or evidence['source_sha256'] != record['source_sha256']:
        raise ConcurrentUpdateError('Die ursprüngliche Dokumentquelle wurde nach der Referenzplanung geändert.')
    from backend.nis.agent.tools.wizard_generation import reference_design_catalog
    primary_prompt = re.sub(r'^- Dokument-Referenzentwurf:[^\r\n]*$', '', prompt, flags=re.M)
    actual_catalog = reference_design_catalog(primary_prompt)
    if any(actual_catalog.get('confirmed_' + field, {}) != record['protected_fields'].get(field, {})
           for field in ('commands', 'measurements', 'connections', 'owners')):
        raise ConcurrentUpdateError('Bestätigte Gerätefelder wurden nach der Referenzplanung geändert. Den Referenzentwurf mit den aktuellen Entscheidungen neu prüfen.')
    prepared = prepare_reference_design(record['request'])
    prepared['value_origin_binding'] = _reference_origin_binding(record)
    checked = validate_reference_design(record['proposal'], prepared, value_origin_review=record.get('value_origin_review'))
    if checked['proposal']['unresolved']:
        raise ConcurrentUpdateError('Der bestätigte Referenzentwurf erfüllt die aktuellen Entwurfsanforderungen nicht mehr. Erneut prüfen: '
            + '; '.join(item['message'] for item in checked['proposal']['unresolved'][:8]))
    if checked['request_sha256'] != record['request_sha256'] or checked['catalog_sha256'] != record['catalog_sha256']:
        raise ConcurrentUpdateError('Die Quellen- oder Katalogrevision des Referenzentwurfs ist veraltet.')
    return deepcopy(record)


def command(arguments):
    """Atomically persist source, revision and operation receipt, never a model."""
    request = DraftCommand.model_validate({k: v for k, v in arguments.items() if not k.startswith('_')})
    state = conversation.read()
    operations = state.setdefault('engineering_draft_operations', {})
    payload = request.model_dump(mode='json')
    signature = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    previous = operations.get(request.operation_id)
    if previous:
        if previous['signature'] != signature:
            raise ConcurrentUpdateError('Diese Operations-ID gehört zu einer anderen Eingabe.')
        return deepcopy(previous['result'])
    old = migrate_draft(state.get('engineering_draft'))
    if old and old.get('source_format') == 'REFERENCE_DOCUMENT':
        raise ValueError('Den vollständigen Dokumententwurf über seine Referenzprüfung und den normalen Wizard bearbeiten; der kleine Inventarparser darf ihn nicht ersetzen.')
    if request.action == 'CREATE' and old:
        raise ConcurrentUpdateError('Ein Entwurf ist vorhanden. Diesen ergänzen oder ein neues Projekt anlegen.')
    if request.action != 'CREATE' and (not old or old['revision'] != request.revision):
        raise ConcurrentUpdateError('Der Entwurf wurde inzwischen geändert. Bitte den aktuellen Stand laden.')
    if request.action in {'CREATE', 'AMEND'} and not request.requirement.strip():
        raise ValueError('Eine konkrete Projektanforderung ist erforderlich.')
    sources = [*(old or {}).get('sources', []), {'text': request.requirement, 'source': 'USER', 'operation_id': request.operation_id}]
    text = '\n'.join(item['text'] for item in sources)
    if len(text) > 60000 and not (old and old.get('source_format') == 'WIZARD_V2'):
        raise ValueError('Der Entwurf überschreitet 60000 Zeichen.')
    if old and old.get('source_format') == 'WIZARD_V2':
        from backend.nis.agent.tools.structured_project_draft import amend
        draft = amend(old, request)
        draft.pop('pending_model_confirmation', None)
        draft.pop('model_confirmation', None)
        result = {'draft': draft, 'receipt': {'operation_id': request.operation_id, 'revision': draft['revision'], 'accepted': True}}
        state['engineering_draft'] = draft
        operations[request.operation_id] = {'signature': signature, 'result': deepcopy(result)}
        conversation.write(state)
        return result
    new_industries = industry_candidates(request.requirement)
    selected_industry = request.industry or explicit_industry(request.requirement)
    if not selected_industry and not new_industries:
        selected_industry = (old or {}).get('industry')
    draft = {**parse_requirement(text, selected_industry),
             'schema_version': 2, 'draft_id': (old or {}).get('draft_id') or str(uuid4()),
             'project_id': current_project_id(), 'revision': (old or {}).get('revision', 0) + 1,
             'mode': 'REAL_PROJECT', 'original_requirement': sources[0]['text'], 'sources': sources,
             'edits': deepcopy((old or {}).get('edits', []))}
    if request.action == 'RESOLVE':
        draft = {**deepcopy(old), 'revision': old['revision'] + 1,
                 'industry': (request.industry.strip() or None) if request.industry is not None else
                     None if 'industry' in request.model_fields_set else old.get('industry')}
    elif old:
        # Re-extraction may discover new devices, but must not discard human
        # decisions for unchanged device identities. References are rechecked.
        previous_devices = {d['id']: d for d in old['devices']}
        current_ids = {d['id'] for d in draft['devices']}
        for device in draft['devices']:
            confirmed = deepcopy(previous_devices.get(device['id'], {}).get('confirmed_fields', {}))
            if confirmed.get('owner_id') not in current_ids:
                confirmed.pop('owner_id', None)
            device.update(confirmed)
            device['confirmed_fields'] = confirmed
    draft.setdefault('edits', []).append({
        'revision': draft['revision'], 'operation_id': request.operation_id,
        'action': request.action, 'devices': [d.model_dump(exclude_unset=True) for d in request.devices],
        'industry': request.industry,
        'remove_device_ids': request.remove_device_ids,
    })
    # Explicit removal is a draft decision, not a canonical delete. Preserve it
    # across later source re-extraction; never silently resurrect removed parts.
    removed = set((old or {}).get('removed_device_ids', []))
    known_ids = {d['id'] for d in draft['devices']} | removed
    if set(request.remove_device_ids) - known_ids:
        raise ValueError('Ein zu entfernendes Gerät gehört nicht zu diesem Entwurf.')
    removed.update(request.remove_device_ids)
    draft['removed_device_ids'] = sorted(removed)
    draft['devices'] = [d for d in draft['devices'] if d['id'] not in removed]
    for device in draft['devices']:
        if device.get('owner_id') in removed:
            device['owner_id'] = None
            device.get('confirmed_fields', {}).pop('owner_id', None)
    draft['allow_simulation_defaults'] = (request.allow_simulation_defaults if request.allow_simulation_defaults is not None
                                         else (old or {}).get('allow_simulation_defaults', False))
    draft.pop('pending_model_confirmation', None)
    draft.pop('model_confirmation', None)
    draft = resolve_devices(draft, request.devices)
    draft['status'] = 'NEEDS_DECISION' if draft['issues'] else 'READY_TO_PLAN'
    result = {'draft': draft, 'receipt': {'operation_id': request.operation_id, 'revision': draft['revision'], 'accepted': True}}
    state['engineering_draft'] = draft
    operations[request.operation_id] = {'signature': signature, 'result': deepcopy(result)}
    conversation.write(state)
    return result


def assert_proposal_source(row):
    """Review and apply must bind to the exact source draft revision."""
    if (row.get('engineering_contract') or {}).get('status') == 'APPLIED':
        return  # An accepted operation remains replayable after later draft edits.
    for evidence in row.get('evidence') or []:
        if evidence.get('source') != 'engineering_draft':
            continue
        current = inspect()
        if not current or current['draft_id'] != evidence.get('draft_id') or current['revision'] != evidence.get('revision'):
            raise ConcurrentUpdateError('Der Projektentwurf wurde nach der Planung geändert. Vorschlag neu erzeugen und prüfen.')


def planning_prompt(draft):
    """Versioned adapter into the shared model generator, not a second generator."""
    if draft.get('source_format') == 'REFERENCE_DOCUMENT':
        raise ValueError('Den geprüften Referenzentwurf im vollständigen Wizard übernehmen.')
    if draft.get('source_format') == 'WIZARD_V2':
        from backend.nis.agent.tools.wizard_commands import effective_wizard_prompt
        return effective_wizard_prompt(draft['structured_source']['prompt'])
    if draft['issues']:
        raise ValueError('Offene Entwurfsangaben: ' + '; '.join(i['message'] for i in draft['issues'][:8]))
    if not draft.get('allow_simulation_defaults'):
        raise ValueError('Technische Parameter fehlen. Simulations-Defaults ausdrücklich wählen oder die Gerätespezifikation ergänzen.')
    devices = draft['devices']
    labels = {'CONTROLLER': 'Controller', 'GATEWAY': 'Gateway', 'SENSOR': 'Sensor', 'ACTUATOR': 'Aktor'}
    counts = {key: sum(d['role'] == role for d in devices) for key, role in
              [('ecus', 'CONTROLLER'), ('gateways', 'GATEWAY'), ('sensors', 'SENSOR'), ('actuators', 'ACTUATOR')]}
    lines = []
    by_id = {d['id']: d for d in devices}
    clusters = []
    for controller in devices:
        if controller['role'] not in {'CONTROLLER', 'GATEWAY'}:
            continue
        clusters.append({'id': 'draft-' + controller['id'], 'name': controller['name'], 'active': True,
                         'network_id': controller['technology'], 'bus_name': controller['name'],
                         'controller_status_scope': 'INTERNAL',
                         'controllers': [{'ecu': controller['name'],
                                          **({'device_type': 'Gateway'} if controller['role'] == 'GATEWAY' else {}),
                                          'sensors': [d['name'] for d in devices if d['role'] == 'SENSOR' and d['owner_id'] == controller['id']],
                                          'actuators': [d['name'] for d in devices if d['role'] == 'ACTUATOR' and d['owner_id'] == controller['id']]}]})
    for device in devices:
        name = json.dumps(device['name'], ensure_ascii=False)
        purpose = ' mit der Funktion ' + device['purpose'] if device.get('purpose') else ''
        lines.append(f"{labels[device['role']]} namens {name} mit {device['technology']}{purpose}.")
        if device.get('owner_id'):
            lines.append(f"{device['name']} wird von {by_id[device['owner_id']]['name']} ausgewertet.")
    technologies = sorted({tech for d in devices for tech in (d.get('technologies') or [d['technology']])})
    return '\n'.join([
        'Strukturierte Vorgaben fuer den Engineering-Agenten:',
        '- Generierungsmodus: REAL_PROJECT',
        '- Projekt-Modelltyp: ' + draft['industry'],
        '- Erzeugungsregel: ' + json.dumps(draft['generation_policy'], ensure_ascii=False, sort_keys=True),
        '- Projektentwurf: ' + draft['draft_id'] + ' Revision ' + str(draft['revision']),
        '- Hardware-Sollwerte: ' + json.dumps(counts),
        '- Netzwerktechnologien: ' + ', '.join(f'{tech} ({tech})' for tech in technologies),
        '- Systemcluster-Graph: ' + json.dumps(clusters, ensure_ascii=False),
        '- Geräteanschlüsse: ' + json.dumps({d['name']: d['technology'] for d in devices}, ensure_ascii=False),
        '- Bestätigte-Geräteanschlüsse: ' + json.dumps({d['name']: d.get('technologies') or [d['technology']] for d in devices}, ensure_ascii=False),
        '- Geräte-Spezifikationen: ' + json.dumps({d['name']: d.get('source', '') for d in devices}, ensure_ascii=False),
        '- Aktor-Befehle: ' + json.dumps({d['name']: d['command'] for d in devices if d['role'] == 'ACTUATOR'}, ensure_ascii=False),
        '- Fachliche-Anforderungen: ' + json.dumps([source['text'] for source in draft['sources']], ensure_ascii=False),
        '- Parameter: Technologie-Defaults für Simulation; reale Hardwareeignung bleibt unbestätigt.',
        'Konkrete Aufgabe des Nutzers, per Wizard-Uebernehmen bestaetigt:',
        *lines,
        'Lokale Messwerte und Stellbefehle bleiben im lokalen System. Keine externe Weiterleitung beauftragt.',
    ])


def plan_model(arguments):
    from backend.nis.agent.tools import wizard_generation as wizard_generation
    from backend.nis.agent.tools import proposal_service as proposal_service
    state = conversation.read()
    draft = migrate_draft(state.get('engineering_draft'))
    if not draft or draft['draft_id'] != arguments['draft_id'] or draft['revision'] != arguments['revision']:
        raise ConcurrentUpdateError('Der Entwurf wurde inzwischen geändert.')
    prompt = planning_prompt(draft)
    result = wizard_generation.generate({'prompt': prompt}, source_evidence=[{
        'source': 'engineering_draft', 'draft_id': draft['draft_id'], 'revision': draft['revision'],
        'requirement': draft['original_requirement'], 'requirements': [source['text'] for source in draft['sources']], 'adapter_version': 2}])
    if not result.get('proposal_id'):
        if result.get('status') == 'MODEL_CONFIRMATION_REQUIRED':
            draft['pending_model_confirmation'] = {
                'draft_id': draft['draft_id'], 'revision': draft['revision'],
                'model_revision': result['model_revision'],
            }
            draft.pop('model_confirmation', None)
            state['engineering_draft'] = draft
            conversation.write(state)
        return result
    proposal = proposal_service.validate(result['proposal_id'])
    draft['model_proposal_id'] = proposal['proposal_id']
    state['engineering_draft'] = draft
    conversation.write(state)
    return proposal


def confirm_model(arguments):
    """Record a human no-delta decision without changing canonical objects."""
    from backend.nis.agent.tools import model as model
    from backend.nis.workflow.services.service import WorkflowStatusService
    state = conversation.read()
    draft = migrate_draft(state.get('engineering_draft'))
    if not draft or draft['draft_id'] != arguments['draft_id'] or draft['revision'] != arguments['revision']:
        raise ConcurrentUpdateError('Der Entwurf wurde inzwischen geändert. Aktuellen Stand laden.')
    previous = draft.get('model_confirmation') or {}
    if previous.get('operation_id') == arguments['operation_id']:
        return {'status': 'MODEL_CONFIRMED', 'draft': draft, 'receipt': previous}
    pending = draft.get('pending_model_confirmation') or {}
    if pending != {'draft_id': draft['draft_id'], 'revision': draft['revision'],
                   'model_revision': model.model_revision()}:
        raise ConcurrentUpdateError('Der Modellstand oder die Entwurfsrevision hat sich geändert. Erneut prüfen.')
    workflow = WorkflowStatusService(current_project_id()).get()
    if not (workflow.get('artifact_checks', {}).get('engineering_model') or {}).get('complete'):
        raise ConcurrentUpdateError('Das Engineering-Modell ist nicht mehr vollständig. Erneut prüfen.')
    receipt = {**pending, 'operation_id': arguments['operation_id'], 'accepted': True}
    draft['model_confirmation'] = receipt
    draft.pop('pending_model_confirmation', None)
    state['engineering_draft'] = draft
    conversation.write(state)
    return {'status': 'MODEL_CONFIRMED', 'draft': draft, 'receipt': receipt}


def workflow_request(arguments):
    """Adapt the same draft to the existing durable nine-stage executor."""
    from datetime import datetime, timezone
    from backend.nis.workflow.services.models import WORKFLOW_STEPS
    draft = inspect()
    if not draft or draft['draft_id'] != arguments['draft_id'] or draft['revision'] != arguments['revision']:
        raise ConcurrentUpdateError('Der Entwurf wurde inzwischen geändert. Aktuellen Stand laden.')
    scopes = arguments['scope_ids']
    if not scopes or len(set(scopes)) != len(scopes) or any(scope not in WORKFLOW_STEPS for scope in scopes):
        raise ValueError('Ein gültiger Workflowumfang ist erforderlich.')
    scopes = [scope for scope in WORKFLOW_STEPS if scope in scopes]
    name = arguments['project_name'].strip()
    if not name:
        raise ValueError('Projektname fehlt.')
    run_id = arguments['run_id']
    if draft.get('source_format') == 'WIZARD_V2':
        from backend.nis.agent.tools.structured_project_draft import workflow
        return workflow(draft, run_id, name, scopes)
    prompt = planning_prompt(draft)
    prompt = prompt.replace('Strukturierte Vorgaben fuer den Engineering-Agenten:',
        'Strukturierte Vorgaben fuer den Engineering-Agenten:\n- Lauf-ID: ' + run_id +
        '\n- Projektname: ' + name + '\n- Workflowumfang: ' + '; '.join(scopes), 1)
    context = {'project_id': current_project_id(), 'run_id': run_id, 'project_name': name,
               'confirmed_at': datetime.now(timezone.utc).isoformat(), 'mode': 'full',
               'industry': draft['industry'], 'model_type': draft['industry'],
               'scope': scopes, 'scope_ids': scopes, 'process': [], 'process_ids': [],
               'notes': '', 'attachments': [], 'parameters': 'Technologie-Defaults für Simulation',
               'technologies': sorted({tech for d in draft['devices'] for tech in (d.get('technologies') or [d['technology']])}),
               'task': '\n\n'.join(source['text'] for source in draft['sources']),
               'agent_prompt': prompt,
               'engineering_draft_ref': {'draft_id': draft['draft_id'], 'revision': draft['revision']}}
    return {'prompt': prompt, 'context': context, 'target': scopes[-1]}


def plan_simple_project(arguments):
    """Plan a small, explicit structure in the open project without a transport default.

    This intentionally stops at model structure. A bus, physical port, message
    encoding or owner relationship is not implied by the device inventory.
    The shared proposal service performs validation and the ordinary human
    review/apply path performs the canonical write.
    """
    from backend.nis.agent.tools import model as access
    from backend.nis.agent.tools import proposal_service as proposals
    from backend.nis.infrastructure.persistence.repository import normalize_hardware_name

    requirement = str(arguments['requirement']).strip()
    parsed = parse_requirement(requirement)
    devices = parsed['devices']
    roles = {role: [device for device in devices if device['role'] == role]
             for role in ('CONTROLLER', 'SENSOR', 'ACTUATOR')}
    expected = (len(devices) == 3 and all(len(items) == 1 for items in roles.values())
                and roles['SENSOR'][0]['name'].casefold().startswith('drucksensor')
                and roles['ACTUATOR'][0]['name'].casefold().startswith('ventilaktor')
                and not parsed['generation_policy'].get('bus_types')
                and not any(issue['code'] not in {'OWNER_REQUIRED', 'INDUSTRY_REQUIRED', 'CONNECTION_REQUIRED'}
                            for issue in parsed['issues']))
    if not expected:
        return {'supported': False, 'reason': 'Der direkte Strukturpfad ist nur für ein eindeutig beschriebenes kleines Projekt bestimmt.'}

    existing = {str(row['name']).casefold(): row for row in access.objects('HardwareNode')}
    changes = []
    refs = {}
    device_types = {'CONTROLLER': 'EmbeddedController', 'SENSOR': 'GenericDevice', 'ACTUATOR': 'GenericDevice'}
    for role in ('CONTROLLER', 'SENSOR', 'ACTUATOR'):
        device = roles[role][0]
        name = normalize_hardware_name(device['name'])
        old = existing.get(name.casefold())
        if old:
            if old.get('device_type') != device_types[role]:
                return {'supported': True, 'status': 'BLOCKED', 'reason':
                        f'{name} existiert bereits mit einer anderen Geräteklasse. Bitte die Identität klären.'}
            refs[role] = str(old['id'])
        else:
            ref = f'simple-{role.casefold()}'
            refs[role] = '$' + ref
            changes.append({'object_type': 'HardwareNode', 'local_ref': ref, 'data': {
                'name': name, 'device_type': device_types[role],
                'description': f'Aus der Projektanforderung: {device["source"]}. Kommunikation und Einbauort offen.'}})

    existing_functions = {str(row['name']).casefold(): row for row in access.objects('Function')}
    for name, ref in [('PressureAcquire', 'pressure-acquire'), ('ValveControl', 'valve-control')]:
        old = existing_functions.get(name.casefold())
        if old:
            if refs['CONTROLLER'].startswith('$') or str(old.get('hardware_node_id')) != refs['CONTROLLER']:
                return {'supported': True, 'status': 'BLOCKED', 'reason':
                        f'{name} existiert bereits; die Zuordnung zum Controller muss geprüft werden.'}
            refs[ref] = str(old['id'])
        else:
            refs[ref] = '$' + ref
            changes.append({'object_type': 'Function', 'local_ref': ref, 'data': {
                'name': name, 'hardware_node_id': refs['CONTROLLER'],
                'description': 'Fachliche Funktion aus der ausdrücklichen Drucksensor-/Ventilaktor-Anforderung; Datenpfad offen.'}})

    from backend.nis.workflow.services.service import WorkflowStatusService
    stored_models = ((WorkflowStatusService(current_project_id()).get().get('parameters') or {})
                     .get('engineering_models') or {}).get('DataObject') or []
    existing_data = {str(row.get('name') or '').casefold() for row in stored_models}
    for name, producer in [('PressureValue', 'pressure-acquire'), ('ValveCommand', 'valve-control')]:
        if name.casefold() in existing_data:
            continue
        changes.append({'object_type': 'DataObject', 'local_ref': name.casefold(), 'data': {
            'name': name, 'producer_function_ref': refs[producer],
            'description': 'Fachliches Datenkonzept. Datentyp, Einheit, Kodierung und Übertragung sind nicht festgelegt.',
            'fields': [{'name': 'value', 'data_type': 'UNASSIGNED', 'dimension_status': 'UNSPECIFIED'}]}})

    if not changes:
        return {'supported': True, 'status': 'ALREADY_PRESENT', 'canonical_ids':
                [{'object_type': 'HardwareNode', 'id': refs[role]} for role in roles],
                'model_revision': access.model_revision()}
    proposal = proposals.create('SIMPLE_PROJECT_STRUCTURE', changes,
        'Projektstruktur aus Controller, Drucksensor und Ventilaktor im geöffneten Projekt anlegen.',
        assumptions=['Kommunikationstechnologie, physische Anschlüsse und räumliche Zuordnung bleiben offen.',
                     'Die Funktions- und Datenobjektnamen sind fachliche Struktur; konkrete Signaldefinitionen erfordern Kodierung und Zuordnung.'],
        evidence=[{'source': 'explicit_project_requirement', 'requirement': requirement,
                   'engineering_goal_id': arguments.get('workload_id'),
                   'inventory': [{'name': d['name'], 'role': d['role']} for d in devices]}])
    return {'supported': True, 'status': 'READY_FOR_REVIEW',
            'proposal': proposals.validate(proposal['proposal_id']),
            'open_decisions': [issue for issue in parsed['issues'] if issue['code'] in
                               {'OWNER_REQUIRED', 'INDUSTRY_REQUIRED', 'CONNECTION_REQUIRED'}],
            'model_revision_before': access.model_revision()}
