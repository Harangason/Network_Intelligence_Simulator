"""Recognize project design requests without pretending that a search creates a model."""
import re
import unicodedata

from backend.nis.agent.tools.inventory_quantities import (
    INSTALLATION_ASSERTION, VOCABULARY, quantities,
)
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.nis.agent.context.limits import MAX_DOCUMENT_SOURCE_CHARS

DOCUMENT_SOURCE_MAX_CHARS = MAX_DOCUMENT_SOURCE_CHARS
# JSON can escape one non-BMP character as two six-byte surrogate escapes.
DOCUMENT_REQUEST_MAX_BYTES = 12 * DOCUMENT_SOURCE_MAX_CHARS + 16_384

_DOCUMENT_CONTROLLER_LABEL = r'(?:Controller|Computer|ECU|Steuergerät|Steuergeraet|Rechner|PLC|SPS|Gateway)'
_DOCUMENT_TYPE_GROUP_LABEL = r'(?:Sensorik|Aktorik|Sensor\s+types|Sensortypen|Actuator\s+types|Aktortypen)'
_DOCUMENT_TRANSPORT_QUALIFIER = r'\s*[- ]?(?:ähnlich\w*|aehnlich\w*|like|artig\w*|optional\w*|möglich\w*|moeglich\w*)\b'
_DOCUMENT_ACTION = (
    r'(?<![\w\u2010-\u2014\u2212-])(?:erkennen|behandeln|verarbeitet|verarbeiten|steuert|steuern|erfasst|erfassen|'
    r'überwachen|überwacht|bereitstellen|bereitstellt|protokollieren|sicherstellen|verwalten|'
    r'kommunizier(?:t|en)|sendet|senden|empfängt|empfaengt|empfangen|'
    r'überträgt|uebertraegt|übertragen|uebertragen|'
    r'detects?|process(?:es)?|controls?|monitors?|provides?|communicates?|sends?|receives?|transmits?)(?![\w\u2010-\u2014\u2212-])'
)


class DocumentComponent(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=120)
    kind: Literal['INSTANCE', 'CATEGORY', 'FUNCTION', 'REQUIREMENT']
    role: Literal['CONTROLLER', 'GATEWAY', 'SENSOR', 'ACTUATOR', 'OTHER']
    quantity: int | None = Field(default=None, ge=1, le=1000)
    source_quote: str = Field(min_length=1, max_length=1200)
    source_context: list[str] = Field(default_factory=list, max_length=64)


class DocumentTechnology(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)
    kind: Literal['TRANSPORT', 'DEVICE_ALIAS', 'UNRESOLVED']
    source_quote: str = Field(min_length=1, max_length=1200)
    source_context: list[str] = Field(default_factory=list, max_length=64)
    source_context: list[str] = Field(default_factory=list, max_length=64)


class DocumentInterpretation(BaseModel):
    """Source facts and proposed design remain separate review data."""
    model_config = ConfigDict(extra='forbid')
    summary: str = Field(min_length=1, max_length=1500)
    components: list[DocumentComponent] = Field(default_factory=list, max_length=60)
    technologies: list[DocumentTechnology] = Field(default_factory=list, max_length=32)
    proposed_task: str = Field(min_length=1, max_length=6000)
    assumptions: list[str] = Field(default_factory=list, max_length=16)
    open_questions: list[str] = Field(default_factory=list, max_length=16)


class DocumentIntakeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1, max_length=DOCUMENT_SOURCE_MAX_CHARS)
    source_name: str = Field(default='Projektbeschreibung', min_length=1, max_length=180)
    source_request_id: str | None = Field(default=None, min_length=8, max_length=80)


class DocumentProposalInterpretation(DocumentInterpretation):
    """Union of validated sections; per-inference limits do not cap the union."""
    components: list[DocumentComponent] = Field(default_factory=list)
    technologies: list[DocumentTechnology] = Field(default_factory=list)


def compose_document_proposal(parts: list[dict]):
    """Build a global review task from Qwen facts, never from local absences.

    A section's prose only knows that section. Its missing-context questions and
    assumptions cannot be promoted to assertions about the complete document.
    Keep the source-bound facts and derive the review steps from their union.
    """
    import json
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY

    components = list({json.dumps(item, sort_keys=True, ensure_ascii=False): item
                       for part in parts for item in part['components']}.values())
    # Registry identity selects a technology; literal quote and source context
    # identify independent evidence. Never let a later section overwrite an earlier citation.
    technologies = list({(item['kind'], DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(item['name'])
                          if item['kind'] == 'TRANSPORT' else item['name'].casefold(),
                          item['source_quote'], tuple(item.get('source_context', []))): item
                         for part in parts for item in part['technologies']}.values())
    instances = [item for item in components if item['kind'] == 'INSTANCE']
    instance_count = sum(item.get('quantity') or 1 for item in instances)
    categories = [item for item in components if item['kind'] == 'CATEGORY']
    functions = [item for item in components if item['kind'] == 'FUNCTION']
    requirements = [item for item in components if item['kind'] == 'REQUIREMENT']
    unresolved = [item['name'] for item in technologies if item['kind'] == 'UNRESOLVED']
    task = ['Engineering-Vorschlag anhand der vollständigen quellengebundenen KI-Befunde prüfen.']
    if instances:
        if instance_count == len(instances):
            task.append(f'Die {instance_count} konkret benannten Geräte als Instanzen übernehmen und ihre Anschlüsse sowie Funktionszuordnungen bestätigen.')
        else:
            task.append(f'Die {len(instances)} Geräteangaben mit Stückzahlen gemeinsam prüfen; Überschneidungen und Widersprüche klären, bevor einzelne Identitäten, Anschlüsse und Funktionszuordnungen geplant werden.')
        names = '; '.join(item['name'] for item in instances)
        label = 'Benannte Geräte: ' if instance_count == len(instances) else 'Geräteangaben: '
        task.append(label + names + '.' if len(names) <= 3500
                    else 'Die vollständige Liste der Geräteangaben steht in den Quellenbefunden unter INSTANCE.')
    if categories:
        task.append(f'Die {len(categories)} unquantifizierten Gerätegruppen getrennt halten; konkrete Instanzen und Stückzahlen vor einer Geräteerzeugung klären.')
    if functions:
        task.append('Die erfassten logischen Funktionen den bestätigten Geräten zuordnen und Funktionspartner klären.')
        names = '; '.join(item['name'] for item in functions)
        task.append('Funktionen: ' + names + '.' if len(names) <= 1500 else 'Die vollständige Funktionsliste mit ihren Zitaten steht in den Quellenbefunden unter FUNCTION.')
    if requirements:
        task.append(f'Die {len(requirements)} erfassten Anforderungsangaben einschließlich ihrer vollständigen Zitate als Prüfkriterien erhalten.')
    if any(item['kind'] == 'TRANSPORT' for item in technologies):
        task.append('Die belegten registrierten Kommunikationsvarianten getrennt planen und die tatsächlichen Geräteanschlüsse bestätigen.')
    if unresolved:
        task.append('Nicht eindeutig registrierte Schnittstellen vor einer technischen Zuordnung klären.')
    task.append('Änderungen erst nach Prüfung dieses Vorschlags bestätigen; keine Mengen, Topologien oder technischen Parameter ergänzen.')
    questions = []
    for role in dict.fromkeys(item['role'] for item in categories):
        names = '; '.join(item['name'] for item in categories if item['role'] == role)
        additional = ' zusätzlich zu den bereits benannten Instanzen' if instances else ''
        questions.append(f'Welche konkreten Geräte und Stückzahlen gehören{additional} zu diesen Gruppen: {names}?')
    if unresolved:
        questions.append('Welche technische Realisierung und gegebenenfalls registrierte Variante ist für diese noch ungeklärten Schnittstellen vorgesehen: ' + ', '.join(unresolved) + '?')
    if instances or categories:
        questions.append('Welche Anschlüsse und Funktionspartner sind für die Geräte und Gruppen vorgesehen? Welche Kommunikationsvarianten gehören zu den noch ungeklärten Schnittstellen?')
    return {
        'summary': f'Die vollständige Quelle wurde in {len(parts)} lokalen KI-Abschnitten ausgewertet: {len(instances)} Geräteangaben mit Stückzahlen, {len(categories)} unquantifizierte Gerätegruppen. Der Prüfauftrag wird aus den zusammengeführten Quellenbefunden aufgebaut.',
        'components': components, 'technologies': technologies,
        'proposed_task': '\n'.join(task), 'assumptions': [], 'open_questions': questions,
    }


def document_segments(source: str, max_bytes=6000):
    """Cover every source character in bounded, contiguous inference windows."""
    if max_bytes < 1:
        raise ValueError('Das lokale Kontextfenster ist zu klein.')
    segments = []
    start = 0
    while start < len(source):
        window = source[start:].encode()[:max_bytes].decode('utf-8', errors='ignore')
        boundary = window.rfind('\n')
        if boundary >= len(window) // 2 and start + len(window) < len(source):
            window = window[:boundary + 1]
        if not window:
            raise ValueError('Das lokale Kontextfenster ist zu klein.')
        segments.append({'start': start, 'end': start + len(window), 'text': window})
        start += len(window)
    return segments


def document_source_references(source: str):
    """Number original lines while preserving every character and line ending."""
    rows = []
    prefix = ''
    for line in source.splitlines(keepends=True):
        if not line.strip():
            prefix += line
            continue
        rows.append({'source_ref': f'R{len(rows) + 1:04d}', 'text': prefix + line})
        prefix = ''
    if prefix:
        if rows:
            rows[-1]['text'] += prefix
        else:
            rows.append({'source_ref': 'R0001', 'text': prefix})
    return rows


def resolve_document_references(value: dict, rows: list, *, model_schema=None, scope_prefix=''):
    """Project one selected source reference into its coupled display/citation."""
    from copy import deepcopy
    result = deepcopy(value)
    if isinstance(result.get('components'), dict):
        if len(result['components']) > 24:
            raise ValueError('Höchstens 24 Komponenten pro Auswertungsabschnitt.')
        if any(not isinstance(claim, dict) or 'source_ref' in claim for claim in result['components'].values()):
            raise ValueError('Die Komponentenreferenz gehört ausschließlich in den eindeutigen Objektschlüssel.')
        result['components'] = [{'source_ref': reference, **claim} for reference, claim in result['components'].items()]
    if isinstance(result.get('technologies'), dict):
        if model_schema is None or len(result['technologies']) > 16:
            raise ValueError('Technologie-Schlüssel benötigen ihr Quellenschema und höchstens 16 Angaben.')
        allowed = model_schema['properties']['technologies']['properties']
        claims = []
        for key, reference in result['technologies'].items():
            if key not in allowed or reference not in allowed[key]['enum']:
                raise ValueError('Nicht belegter Technologie-Schlüssel oder Quellenbezug: ' + key)
            kind, name = key.split(':', 1)
            # The model chooses the registered identity. Expand only to the exact
            # source references independently grounded for this same schema key.
            for source_ref in allowed[key]['enum']:
                claims.append({'kind': kind, 'name': name, 'source_ref': source_ref})
        result['technologies'] = claims
    references = {row['source_ref']: row['text'].strip() for row in rows}
    full_source = ''.join(row['text'] for row in rows)
    from bisect import bisect_right
    context_offsets, context_values = document_source_contexts(scope_prefix + full_source)
    positions = {}
    cursor = 0
    for row in rows:
        position = full_source.find(row['text'], cursor)
        if position < 0:
            position = full_source.find(row['text'])
        row_start = max(position, 0)
        citation_start = row_start + len(row['text']) - len(row['text'].lstrip())
        positions[row['source_ref']] = citation_start
        cursor = row_start + len(row['text'])
    component_units = {row['source_ref']: row for row in document_component_sources(rows, scope_prefix=scope_prefix)}
    component_references = {key: row['text'].strip() for key, row in component_units.items()}
    seen_components = set()
    for field in ('components', 'technologies'):
        for item in result.get(field, []):
            reference = item.pop('source_ref', None)
            selected = component_references if field == 'components' else references
            if reference not in selected or not selected[reference] or len(selected[reference]) > 1200:
                raise ValueError(f'Ungültige Quellenreferenz: {reference}. Nur die übergebenen Referenzen verwenden.')
            if 'source_quote' in item or (field == 'components' and ('name' in item or 'source_context' in item)):
                raise ValueError('Name und Zitat werden aus einer Quellenreferenz gebildet; keine freien Quellenfelder zurückgeben.')
            if field == 'components':
                if reference in seen_components:
                    raise ValueError(f'{reference}: eine Quellenangabe nicht mehrfach als verschiedene Geräte/Kategorien ausgeben.')
                seen_components.add(reference)
                lines = component_units[reference]['text'].splitlines()
                display = next((line for line in lines if line.strip() and not re.match(r'^\s*(?:\d+(?:\.\d+)*[.)]?\s+)?(?:Aufgaben|Responsibilities|Funktionsbeschreibung|Functional description|Funktionen|Functions)\s*:?\s*$', line, re.I)), lines[0])
                label = re.sub(r'^(?:\d+(?:\.\d+)*[.)]?\s+|#{1,6}\s+|[-*]\s*)', '', display)
                literal_label = label.strip().rstrip(':.')
                label = re.sub(r'^(?:Funktion|Function|Sensor|Aktor|Actuator|Controller|Gateway)\s*:\s*', '', label, flags=re.I)
                item['name'] = (label.strip().rstrip('.') or literal_label)[:120]
            item['source_quote'] = component_units[reference].get('source_quote', selected[reference]) if field == 'components' else selected[reference]
            if field == 'components':
                item['source_context'] = component_units[reference].get('source_context', [])
            else:
                offset = len(scope_prefix) + positions[reference]
                item['source_context'] = context_values[bisect_right(context_offsets, offset) - 1]
    return result


def document_component_policy(text: str):
    """Source constraints for a claim, independent of industry or filename."""
    from backend.nis.agent.tools.inventory_quantities import quantities, explicit_zero_quantity
    text = text.translate(str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'}))
    if re.search(r'^\s*(?:[\w-]*REQ[-_]|AT[-_]\d+\b|Anforderungen\s*:|Requirements\s*:)|\b(?:muss|müssen|must|shall|soll|sollen|should)\b', text, re.I):
        return {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    # Match-local quantity intent keeps capacity and options as constraints;
    # it does not discard independent installed inventory in another clause.
    from backend.nis.agent.tools.inventory_quantities import quantity_evidence_candidates
    quantity_rows = quantity_evidence_candidates(text)
    if quantity_rows and all(row.get('quantity_constraint') for row in quantity_rows):
        return {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    label = re.sub(r'^\s*(?:[-*]\s+)?\*{0,2}', '', text).strip().rstrip('*')
    if (explicit_zero_quantity(label)
            or (quantity_rows and all(row['quantity'] == 0 and not row.get('quantity_constraint')
                                      and explicit_zero_quantity(row.get('source_clause_quote', ''))
                                      for row in quantity_rows))
            or re.match(r'^(?:je|pro|per|each)\b|^\d+\s+(?:der|of)\s+\d+\b', label, re.I)
            or (re.search(r'(?:->|→)', label) and not any(quantities(label).values()))):
        return {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    if re.match(r'^(?:Sichtbare Verbindung|Sichtbare Gruppierung|Unklar im Bild)\s*:', label, re.I):
        return {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    if (re.match(r'^(?:je|jede[rsnm]?|each|every)\b.*\b(?:erhält|erhalten|receives?|signals?|signale)\b', label, re.I)
            or re.match(r'^(?:Signal|Messgröße|Measurement|Einheit|Unit|Auflösung|Resolution)\s*:', label, re.I)
            or re.match(r'^[A-Za-z_]\w*\s*(?:[<>]=?|==?|!=)', label)
            or re.match(r'^Gateway[- ]+(?:Load|Delay|Drop|Auslastung|Überlast|Last|Latency|Latenz)(?:\s*[:=]|\s*$)', label, re.I)
            or re.match(r'^(?:Verwendung durch|Usage by)\b', label, re.I)
            or (label.endswith(':') and re.search(r'\b(?:beispielsweise|zum Beispiel|following|for example)\b', label, re.I)
                and re.search(_DOCUMENT_ACTION, label, re.I))):
        return {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    # Method requirements describe how to model a system, not its installed inventory.
    if re.match(r'^(?:Die Architektur wird (?:mindestens )?in\b.*\bzerlegt|The architecture (?:is to be|shall be) decomposed\b)|^(?:Jede[rsnm]?|Each|Every)\s+(?:Funktion|Function|Schnittstelle|Interface)\b.*\b(?:wird|werden|must|shall|is to be)\b', text, re.I):
        return {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
    # Bare architecture services describe logical responsibilities. Physical
    # server/controller qualifiers retain their separately proven device role.
    if re.fullmatch(r'\s*(?:[-*]\s*)?(?:Fleet Manager|Map|Traffic Service|MES|WMS-Anbindung|Lagerverwaltung|Warehouse Management|Safety Zones|Rezept- und Batchsystem|Historian|Alarmmanagement|Materialfluss|Qualitätsmanagement|Werkerassistenz|Traceability|Energieplattform|Datenbank)\s*\.?\s*', text, re.I):
        return {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
    if re.fullmatch(r'(?:Body\s+)?Control Module', label, re.I):
        return {'kind': 'CATEGORY', 'role': 'CONTROLLER', 'quantity': None}
    layer = re.match(r'^(Sensorik|Aktorik)(?:-Ebene)\s*:', label, re.I)
    if layer:
        return {'kind': 'CATEGORY', 'role': 'SENSOR' if layer[1].casefold() == 'sensorik' else 'ACTUATOR', 'quantity': None}
    if re.search(r'\b(?:Funktionen?|Functions?|Aufgaben|Responsibilities)\s*:|software|algorithm|logik|processing|fusion|regelung|planung|kontrolle|zeitprogramme|schnittstell|interface|fronthaul|backhaul', text, re.I):
        return {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
    # Actions describe behavior even when their objects contain hardware words.
    # Apply before lexical device detection, without treating noun declarations
    # such as "Motorcontroller (MC)" as capabilities.
    if ((not any(quantities(text).values()) and not document_device_aliases(text))
            or re.match(r'^(?:Die|Der|Das|The|Diese|These)\b', label, re.I)) and re.search(_DOCUMENT_ACTION, text, re.I):
        return {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
    if re.search(r'überwachung\b|\bMonitoring\b', label, re.I):
        return {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
    if re.search(r'\b(?:Sensorlinks?|sensor links?|Punkt-zu-Punkt-Links|point-to-point links?)\b', text, re.I):
        return {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
    # Composite cells are physical groupings, not a single PLC/robot role.
    if re.fullmatch(r'\s*[\w/ -]*(?:zellen|cells)\s*\.?\s*', text, re.I):
        return {'kind': 'CATEGORY', 'role': 'OTHER', 'quantity': None}
    group = re.match(r'^\s*(?:[-*]\s*)?(' + _DOCUMENT_TYPE_GROUP_LABEL + r')\s*[:(]', text, re.I)
    if group and not any(quantities(text).values()):
        return {'kind': 'CATEGORY', 'role': 'SENSOR' if group[1].lower().startswith('sensor') else 'ACTUATOR', 'quantity': None}
    role = None
    if re.search(r'[\w-]*gateways?\b', text, re.I) or quantities(text).get('gateways', 0):
        role = 'GATEWAY'
    elif re.search(r'[\w-]*(?:controller|computer|rechner|steuergerät|steuerung|server|workstation)(?:s|n|en)?\b|\b(?:SPS|DCS|SIS|PLC|CNC|(?:Funktions-?)?ECUs?|HMI|BMS)\b', text, re.I) or quantities(text).get('ecus', 0):
        role = 'CONTROLLER'
    elif re.match(r'\s*(?:Greifer|Greifarm|Endeffektor|[\w-]*motor(?:en)?|[\w-]*(?:aktuator|aktor)(?:en)?)\b', text, re.I):
        role = 'ACTUATOR'  # Integrated feedback does not change the actuator's hardware role.
    elif re.search(r'[\w-]*sensor(?:en|s)?\b|sensorik|\b(?:LiDAR|Radar|Kameras?|IMU|Encoder|Scanner|Waagen?|Messtaster)\b', text, re.I) or quantities(text).get('sensors', 0):
        role = 'SENSOR'
    elif re.search(r'aktor|actuator|aktuator|[\w-]*motor(?:en|s)?\b|reaktionsräder|pumpenmechanik|greifer', text, re.I) or quantities(text).get('actuators', 0):
        role = 'ACTUATOR'
    if role is None:
        if re.search(r'[\w-]*(?:modul|mechanik|panel|wandler|akku|batterie|gehäuse|speicher|netzteil)\b|(?<![\w-])(?:chassis|räder)(?![\w-])', text, re.I):
            return {'kind': 'CATEGORY', 'role': 'OTHER', 'quantity': None}
        return None
    alternative = bool(re.search(r'\bz\.\s*B\.|\be\.\s*g\.|\b(?:oder|or)\b|\([^)]*[,/][^)]*\)', text, re.I))
    key = {'CONTROLLER': 'ecus', 'GATEWAY': 'gateways', 'SENSOR': 'sensors', 'ACTUATOR': 'actuators'}[role]
    count = quantities(text).get(key, 0)
    concrete = bool(document_device_aliases(text) or re.search(r'\b(?:Hauptrechner|main computer)\b', text, re.I)
                    or re.search(r'\b(?:ID|Kennung|Gerätename|device name)\s*[:=]', text, re.I))
    if alternative or re.search(r'\d+\s*[–—-]\s*\d+', text):
        return {'kind': 'CATEGORY', 'role': role, 'quantity': None}
    if concrete or count:
        return {'kind': 'INSTANCE', 'role': role, 'quantity': count or 1}
    return {'kind': 'CATEGORY', 'role': role, 'quantity': None}


def _document_context_heading(text: str) -> bool:
    """Numbered outlines are scopes; explicit quantity rows are not headings."""
    if not re.match(r'^\d+(?:\.\d+)*[.)]?\s+.+', text):
        return False
    if re.match(r'^\d+\s+', text):
        from backend.nis.agent.tools.inventory_quantities import explicit_zero_quantity
        if explicit_zero_quantity(text):
            return False
        policy = document_component_policy(text)
        if policy and policy['kind'] == 'INSTANCE':
            return False
        from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
        try:
            DEFAULT_TECHNOLOGY_REGISTRY.profile(re.sub(r'^\d+\s+', '', text).strip(), fields=('id',))
        except KeyError:
            pass
        else:
            return False  # Registered transport counts are data, not outlines.
    return True


def document_source_contexts(source: str):
    """Bind Markdown and numeric headings to their original character offsets."""
    offsets, contexts, markdown_path, numbered_path = [0], [[]], [], []
    offset = 0
    inventory_caption = None
    semantic_caption = None
    for line in source.splitlines(keepends=True):
        text = line.strip()
        markdown = re.match(r'^(#{1,6})\s+(.+?)(?:\s+#+)?$', text)
        heading = re.match(r'^(\d+(?:\.\d+)*)[.)]?\s+(.+)', text)
        inventory_candidate = (not markdown and text and not re.match(r'^[-*]\s+', text)
                               and not (heading and _document_context_heading(text))
                               and _document_inventory_caption_role(text) is not None)
        next_item = next((item.strip() for item in source[offset+len(line):].splitlines() if item.strip()), '') if inventory_candidate else ''
        plain_inventory = bool(inventory_candidate and re.match(r'^[-*]\s+\S', next_item))
        if plain_inventory:
            semantic_caption = None
            inventory_caption = text
            offsets.append(offset + len(line))
            contexts.append([entry[1] for entry in [*markdown_path, *numbered_path]] + [text])
            offset += len(line)
            continue
        if inventory_caption is not None and text and not re.match(r'^[-*]\s*\S', text):
            inventory_caption = None
            offsets.append(offset)
            contexts.append([entry[1] for entry in [*markdown_path, *numbered_path]])
        plain_semantic = (not markdown and not (heading and _document_context_heading(text))
                          and document_chapter_kind(text) is not None
                          and (text.endswith(':') or document_chapter_kind(text) != 'inventory'))
        if plain_semantic:
            inventory_caption = None
            semantic_caption = text
            offsets.append(offset + len(line))
            contexts.append([entry[1] for entry in [*markdown_path, *numbered_path]] + [text])
            offset += len(line)
            continue
        if (semantic_caption is not None and not markdown
                and not (heading and _document_context_heading(text))
                and text.endswith(':') and document_chapter_kind(text) is None):
            # An unknown plain caption ends the inferred semantic paragraph.
            # It remains literal source, without inventing a named system.
            semantic_caption = None
            inventory_caption = None
            offsets.append(offset)
            contexts.append([entry[1] for entry in [*markdown_path, *numbered_path]])
        if markdown:
            semantic_caption = None
            level = len(markdown[1])
            markdown_path = [entry for entry in markdown_path if entry[0] < level]
            markdown_path.append((level, markdown[2]))
            numbered_path = []
        elif heading and _document_context_heading(text):
            semantic_caption = None
            identifier = heading[1]
            numbered_path = [entry for entry in numbered_path if identifier.startswith(entry[0] + '.')]
            numbered_path.append((identifier, text))
        else:
            offset += len(line)
            continue
        # Numeric headings may themselves declare a controller. Their context
        # starts on the heading row, rather than after its newline.
        offsets.append(offset)
        contexts.append([entry[1] for entry in [*markdown_path, *numbered_path]])
        offset += len(line)
    return offsets, contexts


def document_chapter_kind(caption: str) -> str | None:
    """Resolve semantic chapters through the shared source vocabulary."""
    title = re.sub(r'[\u2010-\u2015\u2212]', '-', unicodedata.normalize('NFKC', caption))
    title = re.sub(r'^\d+(?:\.\d+)*[.)]?\s+', '', title).rstrip(':').strip()
    return next((kind for kind, pattern in VOCABULARY['document_chapters'].items()
                 if re.fullmatch(pattern, title, re.I)), None)



def _document_inventory_caption_role(caption: str) -> str | None:
    from backend.nis.agent.tools.inventory_quantities import canonical_quantity_line, NUMBER
    value = canonical_quantity_line(caption.rstrip(':').strip())
    value = re.sub(r'^' + NUMBER + r'\s+', '', value, count=1)
    # Extend only generic existing vocabulary families, never infer a device count.
    for key, role in (('ecus','CONTROLLER'), ('gateways','GATEWAY')):
        if re.fullmatch(VOCABULARY['roles'][key]['generic'], value):
            return role
    for key, role in (('sensors', 'SENSOR'), ('actuators', 'ACTUATOR')):
        rule = VOCABULARY['roles'][key]
        if re.fullmatch(rule['nouns'], value) and re.fullmatch(rule['generic'], value):
            return role
    return None


def _document_inventory_member_role(text: str, context: list[str]) -> str | None:
    """Role-bound source option, not a confirmed device or qualification."""
    if not context:
        return None
    role = _document_inventory_caption_role(context[-1])
    if not role or any(document_chapter_kind(item) in {'architecture', 'interfaces', 'requirements', 'illustration', 'functions', 'assurance'} for item in context[:-1]):
        return None
    from backend.nis.agent.tools.inventory_quantities import NUMBER, canonical_quantity_line, mask_invalid_quantity_tokens
    normalized = canonical_quantity_line(mask_invalid_quantity_tokens(text))
    if role in {'CONTROLLER', 'GATEWAY'}:
        caption = canonical_quantity_line(context[-1].rstrip(':').strip())
        noun = caption[:-1] if caption.endswith('s') else caption
        label = re.sub(r'^\s*[-*]\s*', '', normalized).strip()
        if (not re.match(r'^\s*[-*]\s+', text) or not re.fullmatch(r'(?:[\w-]+\s+)*' + re.escape(noun), label, re.I)
                or re.search(r'\b(?:optional(?:e[rsnm]?)?|additional|zusaetzlich|beispiel\w*|examples?|alternativ\w*|oder|or|must|shall|muss|steuert|controls|sendet|misst|of)\b', label, re.I)):
            return None
        return role
    counted = re.fullmatch(NUMBER + r'\s+([^,;]+)', normalized, re.I) if re.match(r'^\s*[-*]\s+', text) else None
    if counted:
        if counted[1] == '0' or re.search(r'\b(?:optional(?:e[rsnm]?)?|optionally|maximal|maximum|mindestens|minimum|hoechstens|at most|at least|bis zu|up to|beispiel\w*|examples?|alternativ\w*|oder|or|\w*typ(?:en)?|\w*types?|muss|must|shall)\b', normalized, re.I):
            return None
        if document_component_policy(text) and document_component_policy(text)['kind'] in {'FUNCTION', 'REQUIREMENT'}:
            return None
        from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
        try:
            DEFAULT_TECHNOLOGY_REGISTRY.profile(counted[2], fields=('id',))
        except (KeyError, ValueError):
            pass
        else:
            return None  # A bare communication technology is not a device.
        return role
    from backend.nis.agent.tools.inventory_quantities import uncommitted_inventory_member
    if uncommitted_inventory_member(text):
        return None
    match = re.fullmatch(r'\s*[-*]\s*([^\W\d][\w-]*)\s*', text, re.UNICODE)
    if not match:
        return None
    value = match[1]
    if re.fullmatch(r'v(?:ersion)?[-_]?\d+', value, re.I):
        return None
    if re.search(r'(?:sensoren|aktoren|aktuatoren|actuators|sensors)$', value, re.I):
        return None
    if re.search(r'\b(?:optional|beispiel|example|alternativ|alternative|oder|or|typ|type|muss|must|shall)\b', value, re.I):
        return None
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    try:
        DEFAULT_TECHNOLOGY_REGISTRY.profile(value, fields=('id',))
    except (KeyError, ValueError):
        pass
    else:
        return None
    return role


def _document_inventory_member_policy(text: str, context: list[str]):
    role = _document_inventory_member_role(text, context)
    if not role:
        return None
    if role in {'CONTROLLER', 'GATEWAY'}:
        return {'kind': 'CATEGORY', 'role': role, 'quantity': None}
    base = document_component_policy(text)
    from backend.nis.agent.tools.inventory_quantities import NUMBER, WORDS, canonical_quantity_line, mask_invalid_quantity_tokens
    counted = re.match(r'^' + NUMBER + r'\s+', canonical_quantity_line(mask_invalid_quantity_tokens(text)), re.I)
    if counted:
        count = int(counted[1]) if counted[1].isdigit() else WORDS[counted[1]]
        if count > 1000:
            raise ValueError('Maximal 1000 Geräte pro Geräteart.')
        if count > 0:
            return {'kind': 'INSTANCE', 'role': role, 'quantity': count}
    # Known single devices can be bound deterministically; unknown words are
    # offered as a role-bound model proposal, never silently accepted here.
    if not base or base.get('role') != role or base.get('kind') not in {'INSTANCE', 'CATEGORY'}:
        return None
    return {'kind': 'INSTANCE', 'role': role, 'quantity': 1}


def document_source_scope(context: list[str]) -> list[str]:
    """Remove only a semantic section caption, retaining named device scopes."""
    if not context:
        return []
    chapter = document_chapter_kind(context[-1])
    if chapter in {'architecture', 'functions', 'requirements', 'interfaces', 'overview', 'purpose'} or _document_inventory_caption_role(context[-1]) is not None:
        return context[:-1]
    return context[:]


def document_system_scope(context: list[str]) -> list[str]:
    """Keep named systems while crossing shared semantic chapters."""
    for index, caption in enumerate(context):
        if document_chapter_kind(caption) or _document_inventory_caption_role(caption) is not None:
            return context[:index]
    return context[:]


def document_component_sources(rows: list, *, scope_prefix=''):
    """Expose distinct literal clauses, retaining full lines separately on wire.

    Commas inside parentheses remain one type/alternative group. A mixed
    architecture list gets disjoint references; the original combined reference
    cannot be used to hide its separate roles in an OTHER category.
    """
    result = []
    function_section = None
    first_function_body = False
    excluded_section = None
    excluded_normative = False
    requirement_section = None
    requirement_lead = False
    architecture_section = None
    interface_section = None
    assurance_section = None
    illustration_section = None
    platform_section = None
    markdown_path = []
    numbered_path = []
    heading_sequence = 0
    function_table = False
    declared_scope_quantities = {}
    declared_scope_members = {}
    from bisect import bisect_right
    full_source = scope_prefix + ''.join(item['text'] for item in rows)
    source_offsets, source_contexts = document_source_contexts(full_source)
    source_cursor = 0
    context_rows = [{**row, 'source_ref': 'CTX-' + row['source_ref']} for row in document_source_references(scope_prefix)]
    for row in [*context_rows, *rows]:
        row_offset = source_cursor + len(row['text']) - len(row['text'].lstrip())
        source_cursor += len(row['text'])
        source_context = source_contexts[bisect_right(source_offsets, row_offset) - 1]
        text = row['text'].strip()
        if re.match(r'^(?:#{1,6}\s+)?(?:PROJEKT|PROJECT)\s+\d{1,3}\b', text, re.I):
            continue  # Project metadata stays in the full source, never hardware.
        row_policy = _document_inventory_member_policy(text, source_context) or document_component_policy(text)
        bound_collective_reference = False
        normative_row = row_policy and row_policy['kind'] == 'REQUIREMENT'
        literal_requirement_header = normative_row and text.endswith(':')
        pure_technology_declaration = not normative_row and re.match(
            r'^(?:(?:Unbekannte|Unknown)\s+)?(?:Schnittstellen?|Interfaces?|Anschl(?:uss|üsse)|Connections?)\s*:', text, re.I)
        markdown = re.match(r'^(#{1,6})\s+(.+?)(?:\s+#+)?$', text)
        logical = markdown[2] if markdown else text
        heading = re.match(r'^(\d+(?:\.\d+)*)[.)]?\s+(.+)', logical)
        structural = heading[2] if heading else logical
        chapter = document_chapter_kind(structural)
        bare_caption_boundary = row_policy is None and text.endswith(':')
        # A later normative sentence must not turn a counted first sentence
        # into a numbered section heading.
        if heading and not markdown and re.match(r'^\d+\s+', text):
            first_sentence = re.split(r'[.;!?](?=\s+\S)', text, maxsplit=1)[0]
            if (document_component_policy(first_sentence) or {}).get('kind') == 'INSTANCE':
                heading = None
        if markdown:
            level = len(markdown[1])
            markdown_path = [entry for entry in markdown_path if entry[0] < level]
            heading_sequence += 1
            markdown_path.append((level, logical, str(heading_sequence)))
            heading = {1: '.'.join(entry[2] for entry in markdown_path), 2: structural}
            numbered_path = []
        elif heading and _document_context_heading(logical):
            identifier = heading[1]
            numbered_path = [entry for entry in numbered_path if identifier.startswith(entry[0] + '.')]
            numbered_path.append((identifier, logical))
        elif heading:
            heading = None  # A quantity row cannot end its containing chapter.
        if heading:
            function_table = False
        if text.startswith('|'):
            cells = [cell.strip().strip('*') for cell in text.strip('|').split('|')]
            if any(re.fullmatch(r'Funktionsgruppe|Funktion|Function group|Function', cell, re.I) for cell in cells):
                function_table = True
                continue
            if function_table and all(re.fullmatch(r'[: -]+', cell) for cell in cells):
                continue
            if function_table and not normative_row:
                row_policy = {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
        else:
            function_table = False
        if heading and architecture_section is not None and not heading[1].startswith(architecture_section + '.'):
            architecture_section = None
        if heading and chapter == 'architecture':
            architecture_section = heading[1]
        if heading and interface_section is not None and not heading[1].startswith(interface_section + '.'):
            interface_section = None
        if ((heading or structural.endswith(':')) and chapter == 'interfaces'):
            interface_section = heading[1] if heading else ''
        elif re.match(r'^(?:Aufgaben|Tasks|Responsibilities|Funktionen|Functions|Systemfunktionen|Kernfunktionen|Core functions|Funktionsbeschreibung|Hardware|Architektur|Architecture|Plattform|Platform|Implementierung|Implementation|Sensorik|Aktorik|Anforderungen|Requirements)\s*(?::|\(|$)', structural, re.I) or re.match(r'^(?:Controller|Gateway|ECU)\s*:', structural, re.I):
            interface_section = None
        # A plain communication list ends before a new paragraph asserting
        # quantified physical inventory. Structured chapters and bulleted
        # interface items keep their original scope; transport use is not hardware.
        if (interface_section == '' and row_policy and row_policy['kind'] == 'INSTANCE'
                and not re.match(r'^[-*]\s', text)
                and re.search(r'\n[ \t]*\r?\n[ \t]*$', full_source[:row_offset])):
            interface_section = None
        if heading and platform_section is not None and not heading[1].startswith(platform_section + '.'):
            platform_section = None
        if re.match(r'^(?:Plattform|Platform|Implementierung|Implementation)\s*(?::|$)', structural, re.I):
            platform_section = heading[1] if heading else ''
        elif re.match(r'^(?:Aufgaben|Tasks|Responsibilities|Funktionen|Functions|Systemfunktionen|Kernfunktionen|Core functions|Funktionsbeschreibung|Hardware|Architektur|Architecture|Sensorik|Aktorik|Schnittstellen|Interfaces|Anschlüsse|Anforderungen|Requirements)\s*(?::|\(|$)', structural, re.I):
            platform_section = None
        if heading and assurance_section is not None and not heading[1].startswith(assurance_section + '.'):
            assurance_section = None
        if heading and illustration_section is not None and not heading[1].startswith(illustration_section + '.'):
            illustration_section = None
        illustration_header = chapter == 'illustration'
        if illustration_header:
            illustration_section = heading[1] if heading else ''
        elif chapter is not None or bare_caption_boundary:
            illustration_section = None
        if (illustration_section is not None and function_section is None
                and not (row_policy and row_policy['kind'] == 'FUNCTION')):
            row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
            normative_row = True
        if (not bare_caption_boundary and any(document_chapter_kind(item) == 'illustration' for item in source_context)
                and not (row_policy and row_policy['kind'] == 'FUNCTION')):
            row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
            normative_row = True
        # A declared system purpose describes behavior; it does not install
        # an additional controller/sensor merely because a device noun occurs.
        # Explicit instance declarations retain their independent hardware claim.
        purpose_scope = any(document_chapter_kind(caption) == 'purpose' for caption in source_context)
        if purpose_scope and not bare_caption_boundary and not (row_policy and row_policy['kind'] in {'INSTANCE', 'REQUIREMENT'}):
            row_policy = {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
        if any(document_chapter_kind(caption) == 'requirements' for caption in source_context):
            # The public validator already treats this exact original context
            # as normative. The output grammar must not force hardware there.
            row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
            normative_row = True
        assurance_header = chapter in {'assurance', 'engineering_process'}
        if assurance_header:
            assurance_section = heading[1] if heading else ''
        if assurance_section is not None and not assurance_header:
            row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
            normative_row = True
        requirement_header = chapter == 'requirements'
        if requirement_header:
            if not (heading and requirement_section and heading[1].startswith(requirement_section + '.')):
                requirement_section = heading[1] if heading else ''
            requirement_lead = False
        elif heading and (requirement_section is not None or requirement_lead) and (not requirement_section or not heading[1].startswith(requirement_section + '.')):
            requirement_section = None
            requirement_lead = False
        elif re.fullmatch(r'(?:Hardware|Architektur|Architecture|Interfaces|Schnittstellen|Aufgaben|Responsibilities|Funktionen|Functions)\s*:', structural, re.I):
            requirement_section = None
            requirement_lead = False
        if re.fullmatch(r'(?:Das System|The system)\s+(?:muss|must|shall|soll|should)\s*:?\s*', text, re.I):
            requirement_lead = True
        if literal_requirement_header:
            requirement_lead = True
        if (requirement_section is not None or requirement_lead) and not requirement_header:
            row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
            normative_row = True
        if re.match(r'^(?:Index|Inhaltsverzeichnis|Contents|Table of contents|Testfälle|Test cases|Verifikation|Verification|Varianten|Variants|Erweiterungen|Erweiterungsmöglichkeiten|Extensions|Systemkontext|System context|Betriebsmodi|Operating modes|(?:Safety|Security|Sicherheit)(?=\s*:?\s*$)|Software[- ]?Schnittstellen|Software interfaces|ROS2 Topics|Services)\b', structural, re.I):
            excluded_section = heading[1] if heading else ''
            excluded_normative = bool(re.match(r'^(?:Index|Inhaltsverzeichnis|Contents|Table of contents|Testfälle|Test cases|Verifikation|Verification)\b', structural, re.I))
        elif heading and excluded_section is not None and (not excluded_section or not heading[1].startswith(excluded_section + '.')):
            excluded_section = None
        if (excluded_section is not None and (not normative_row or excluded_normative)) or text.startswith('/') or re.match(r'^\s*[-*]?\s*\*{0,2}TC[-_]', text, re.I):
            continue
        function_header = chapter == 'functions'
        if function_header:
            function_section = heading[1] if heading else ''
            first_function_body = True
        elif function_section is not None and re.match(r'^(?:Schnittstellen|Interfaces|Anschlüsse|Sensorik|Aktorik|Hardware|Anforderungen|Requirements|Kommunikation|Energieversorgung|Plattform|Platform|Implementierung|Implementation)\s*:', text, re.I):
            function_section = None
            first_function_body = False
        elif function_section is not None and heading:
            if function_section == '' and first_function_body and not (row_policy and row_policy['kind'] == 'INSTANCE'):
                function_section = heading[1].rsplit('.', 1)[0] if '.' in heading[1] else heading[1]
            elif not function_section or not heading[1].startswith(function_section + '.'):
                function_section = None
                first_function_body = False
        required_body = bool(first_function_body and not function_header)
        if required_body:
            first_function_body = False
        in_functions = function_section is not None and heading and '.' in heading[1]
        # A repeated existence assertion constrains an already declared scope;
        # it does not install another anonymous group. Named systems and aliases
        # remain separate, and the repeated literal statement stays a requirement.
        if not markdown and row_policy and row_policy['kind'] == 'INSTANCE':
            context = [entry[1] for entry in [*markdown_path, *numbered_path]]
            key = (tuple(document_system_scope(context)), row_policy['role'])
            count = row_policy['quantity']
            if (declared_scope_quantities.get(key) == count and not document_device_aliases(text)
                    and not re.search(r'\b(?:weitere|zusätzliche|additional|another|further)\b', text, re.I)
                    and re.match(r'^(?:Es\s+(?:gibt|existiert|existieren)|There\s+(?:is|are))\b', text, re.I)):
                row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
                normative_row = True
            else:
                declared_scope_quantities[key] = count
        # A collective membership statement is not a second inventory group.
        # Bind it only to a complete, same-scope literal antecedent with the
        # explicitly stated count. Ambiguous/missing antecedents remain open.
        scope_key = tuple(document_system_scope(source_context))
        if row_policy and row_policy['kind'] == 'INSTANCE' and illustration_section is None and not purpose_scope and platform_section is None:
            member_key = (row_policy['role'], text)
            declared_scope_members.setdefault(scope_key, {})[member_key] = row_policy['quantity']
        from backend.nis.agent.tools.inventory_quantities import NUMBER, WORDS
        collective = re.match(r'^(?:Alle|All|Die|The|Diese|These)\s+' + NUMBER + r'\s+(?:(?:genannten|benannten|named|listed|aforementioned)\s+)?(?:Geräte|Komponenten|devices|components)\b', text, re.I)
        if collective and re.search(r'\b(?:gehören|gehoeren|gehört|gehoert|belong)\s+(?:(?:funktional|functionally)\s+)?(?:zu|zum|zur|to)\b', text, re.I):
            literal = collective[1].casefold()
            count = int(literal) if literal.isdigit() else WORDS[literal]
            members = declared_scope_members.get(scope_key, {})
            if members and sum(members.values()) == count:
                row_policy = {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
                bound_collective_reference = True
        is_context = row['source_ref'].startswith('CTX-')
        # Preserve independently asserted inventory and subsequent clauses on
        # one physical source line. Only unambiguous sentence boundaries are
        # used; normative/illustrative section authority always wins.
        from backend.nis.agent.tools.inventory_quantities import (quantity_evidence_candidates,
            mask_invalid_quantity_tokens, uncommitted_inventory_member)
        independent_parts = []
        if (not markdown and not heading and not pure_technology_declaration and requirement_section is None and not requirement_lead
                and assurance_section is None and illustration_section is None and not purpose_scope
                and function_section is None and interface_section is None and platform_section is None
                and not re.search(r'\b(?:z\.\s*B\.|e\.\s*g\.)', text, re.I)):
            masked = mask_invalid_quantity_tokens(text)
            boundaries = [match.end() for match in re.finditer(r'[.;!?](?=\s+\S)', masked)]
            previous = 0
            for end in [*boundaries, len(text)]:
                part = text[previous:end].strip()
                if part:
                    independent_parts.append(part)
                previous = end
            positive_part = any(
                any(q['quantity'] > 0 and not q.get('quantity_constraint') for q in quantity_evidence_candidates(part))
                and (document_component_policy(part) or {}).get('kind') == 'INSTANCE'
                and not uncommitted_inventory_member(part)
                for part in independent_parts)
            if not positive_part or len(independent_parts) < 2:
                independent_parts = []
        if independent_parts:
            if row_policy and row_policy['kind'] == 'INSTANCE':
                declared_scope_members.get(scope_key, {}).pop((row_policy['role'], text), None)
            for index, part in enumerate(independent_parts):
                policy = _document_inventory_member_policy(part, source_context) or document_component_policy(part)
                # Unclassified prose stays on the source wire; it is not forced
                # to become a hardware category or a fabricated requirement.
                required = bool(policy and policy['kind'] in {'CATEGORY', 'INSTANCE', 'FUNCTION', 'REQUIREMENT'})
                if not is_context:
                    result.append({'source_ref': row['source_ref'] + f'.C{index + 1:02d}', 'text':part,
                        'policy':policy, 'required':required, 'source_context':source_context,
                        'inventory_role':_document_inventory_member_role(part, source_context),
                        'source_intent':'INVENTORY' if _document_inventory_member_role(part,source_context) else 'OTHER',
                        'function_scope':False, 'function_heading':False})
                if policy and policy['kind'] == 'INSTANCE':
                    declared_scope_members.setdefault(scope_key, {})[(policy['role'],part)] = policy['quantity']
            continue
        if is_context:
            continue
        if pure_technology_declaration:
            continue  # The independent technology grounding preserves these declarations.
        if (re.fullmatch(r'(?:[-*_]\s*){3,}', text) or re.fullmatch(r'(?:`{3,}|~{3,})[^`~]*', text)
                or re.match(r'^(?:Musterprojekt|Sample project)\b', text, re.I)):
            continue  # Document decoration is not executable hardware or a duty.
        inventory_caption = _document_inventory_caption_role(text) is not None
        inventory_has_members = False
        if inventory_caption:
            prospective_context = [*source_context, text]
            for next_line in full_source[source_cursor:].splitlines():
                item = next_line.strip()
                if not item:
                    continue
                if not re.match(r'^[-*]\s*\S', item):
                    break
                if _document_inventory_member_role(item, prospective_context):
                    inventory_has_members = True
                    break
        if chapter == 'purpose' or function_header or (inventory_caption and inventory_has_members and not (row_policy and row_policy['kind'] == 'INSTANCE')):
            continue  # Listed members cover this caption; an empty category stays open.
        # Markdown headings and two-column numbered index rows navigate the
        # document; they do not declare additional installed hardware.
        if (markdown and not (inventory_caption and not inventory_has_members)) or re.match(r'^\|\s*\d+\s*\|[^|]+\|\s*$', text):
            continue
        if text.endswith(':') and row_policy is None:
            continue  # A bare unclassified caption is context, not hardware.
        if platform_section is not None and not normative_row:
            continue  # Platform metadata stays literal source context, not an executable function.
        if not normative_row and re.match(r'^(?:Direkte?\s+|Direct\s+)?(?:Sensorlinks?|sensor links?|Punkt-zu-Punkt-Links|point-to-point links?)\b', text, re.I):
            continue
        if interface_section is not None and not normative_row:
            if re.search(r'\b(?:jede|each)\b', text, re.I):
                row_policy = {'kind': 'REQUIREMENT', 'role': 'OTHER', 'quantity': None}
                normative_row = True
            else:
                continue  # Transport declarations remain technology facts, not hardware.
        if not normative_row and re.match(r'^(?:Beispiel\s+\d+|Systembeschreibung\b|System description\b|Systemübersicht\s*:|System overview\s*:|Erweiterungen\s*:|Testfälle\s*:)', text, re.I):
            continue  # Context, future ideas and tests do not declare additional installed hardware.
        if not normative_row and not any(quantities(text).values()) and re.match(r'^(?:Der|Die|Das|Es|The)\b', text, re.I) and re.search(r'\b(?:ist|sind|nutzt|beschreibt|besteht|uses|is|are)\b', text, re.I):
            continue
        if not normative_row and re.search(r'\b(?:für|for|über|via)\b', text, re.I):
            from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
            first = text.split()[0].translate(str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'}))
            first = re.sub(r'-Bus$', '', first, flags=re.I).split('/')[0]
            try:
                DEFAULT_TECHNOLOGY_REGISTRY.profile(first, fields=('id',))
            except KeyError:
                pass
            else:
                continue  # "CAN-Bus für Motoren" declares communication, not another motor.
        if requirement_header or re.match(r'^- (?:Aufgaben-Anlage|Architektur-Evidence):', text):
            continue
        if (markdown_path and row_policy is None and architecture_section is None and function_section is None
                and not (source_context and _document_inventory_caption_role(source_context[-1])
                         and re.match(r'^[-*]\s*\S', text))):
            continue  # Unclassified document prose is not a component declaration.
        if heading and not normative_row and function_section is None and (document_component_policy(text) is None or re.search(r'(?:design|architecture|architektur|übersicht|overview)\s*$', structural, re.I)):
            continue
        if re.search(r'->|→|\b(?:angebunden|angeschlossen|verbunden)\b', text, re.I) and function_section is None:
            if not normative_row:
                continue  # Connection statements do not install additional hardware.
            if (requirement_section is None and not requirement_lead
                    and assurance_section is None and illustration_section is None):
                edges = list(re.finditer(r'->|→', text))
                if len(edges) == 1:
                    left = text[:edges[0].start()].strip()
                    right = text[edges[0].end():].strip().strip('*`')
                    left_policy = document_component_policy(left)
                    aliases = document_device_aliases(scope_prefix + ''.join(row['text'] for row in rows))
                    if not (left_policy and left_policy['kind'] == 'REQUIREMENT') and right.casefold() not in {a.casefold() for a in aliases}:
                        from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
                        try:
                            DEFAULT_TECHNOLOGY_REGISTRY.profile(right, fields=('id',))
                        except KeyError:
                            pass
                        else:
                            continue  # The registered technology facet retains this literal quote.
        prefix = re.match(r'^\s*(?:(?:Architektur|Architecture|Hardwarekomponenten|Hardware components)\s*:\s*|(?:Die Architektur (?:wird aus|besteht aus)|The architecture (?:is composed of|consists of))\s+)', text, re.I)
        body = text[prefix.end():] if prefix else text
        clauses, start, depth = [], 0, 0
        for index, char in enumerate(body):
            if char in '([{': depth += 1
            elif char in ')]}': depth = max(0, depth - 1)
            elif depth == 0 and (char in ',;' or (architecture_section is not None and char == '/' and index > 0 and index + 1 < len(body) and body[index - 1] != '-' and body[index + 1] != '-')):
                clauses.append(body[start:index].strip().rstrip('.'))
                start = index + 1
            elif (depth == 0 and not body[:index].rstrip().endswith('-') and re.match(r' (?:und|and) ', body[index:])
                  and (architecture_section is not None or prefix
                       or (document_component_policy(body[start:index].strip()) is not None
                           and any(quantities(body[index + len(re.match(r' (?:und|and) ', body[index:])[0]):]).values())))):
                delimiter = re.match(r' (?:und|and) ', body[index:])[0]
                clauses.append(body[start:index].strip().rstrip('.'))
                start = index + len(delimiter)
        clauses.append(body[start:].strip().rstrip('.'))
        # Delimiters and list markers carry no component claim. Keep their
        # original source row, but never offer an empty citation to the model.
        clauses = [clause for clause in clauses if clause and clause not in {'-', '*'}]
        if not clauses:
            continue
        if any(re.search(r'\w[-\u2010-\u2014\u2212]$', clause) for clause in clauses[:-1]):
            clauses = [body.strip().rstrip('.')]  # Shared head nouns are not independent devices or functions.
        function_list = bool(function_section is not None and not normative_row and not heading
                             and len(clauses) > 1 and not re.search(r'\b(?:muss|soll|shall|must|wenn|falls|if|when)\b|[.!?]\s+\w', body, re.I))
        if function_list:
            last = re.split(r'\s+und\s+(?![^()]*\))', clauses[-1])
            if len(last) == 2 and all(last):
                clauses = [*clauses[:-1], *last]
            clauses = [re.sub(r'^[-*]\s+', '', clause).strip().rstrip('.') for clause in clauses]
            clauses = [clause for clause in clauses if clause and clause not in {'-', '*'}]
        # Independent literal quantity clauses may share one source line. Split
        # only when every non-delimiter character belongs to a distinct clause;
        # preserve the full original row and use existing clause references.
        from backend.nis.agent.tools.inventory_quantities import quantity_evidence_candidates
        quantity_clauses = quantity_evidence_candidates(body)
        spans = [tuple(row['source_clause_span']) for row in quantity_clauses]
        separated_quantities = (len(spans) > 1 and len(set(spans)) == len(spans)
                                and any(row['quantity'] == 0 for row in quantity_clauses)
                                and any(row['quantity'] > 0 for row in quantity_clauses)
                                and all(not row.get('quantity_constraint') for row in quantity_clauses))
        if separated_quantities:
            remaining = list(body)
            for left, right in spans:
                remaining[left:right] = ' ' * (right - left)
            separated_quantities = not re.sub(r'[\s,;.!?]', '', ''.join(remaining))
        if separated_quantities:
            clauses = [body[left:right].strip() for left, right in spans]
        policies = [document_component_policy(clause) for clause in clauses]
        mixed_hardware = len({p['role'] for p in policies if p and p['kind'] in {'CATEGORY', 'INSTANCE'}}) > 1
        counted_hardware_list = (len(policies) > 1 and all(p and p['kind'] in {'CATEGORY', 'INSTANCE'} for p in policies)
                                 and sum(p['kind'] == 'INSTANCE' for p in policies) > 1)
        explicit_installed_clause = any(
            policy and policy['kind'] == 'INSTANCE' and re.search(INSTALLATION_ASSERTION, clause, re.I)
            for clause, policy in zip(clauses, policies))
        split = len(clauses) > 1 and not normative_row and not function_table and (separated_quantities or function_list or prefix or architecture_section is not None or explicit_installed_clause or ((mixed_hardware or counted_hardware_list) and not re.search(r'Funktion|Function|Anforderung|REQ|Testf', text, re.I)))
        for index, clause in enumerate(clauses if split else [text]):
            policy = row_policy if normative_row or function_table or bound_collective_reference else (_document_inventory_member_policy(clause, source_context) or document_component_policy(clause))
            if purpose_scope and not bare_caption_boundary and not (policy and policy['kind'] in {'INSTANCE', 'REQUIREMENT'}):
                policy = {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
            if function_section is not None and not (policy and policy['kind'] == 'REQUIREMENT'):
                policy = {'kind': 'FUNCTION', 'role': 'OTHER', 'quantity': None}
            required = bool(_document_inventory_member_role(clause, source_context) or function_table or architecture_section is not None or split or in_functions or required_body or re.match(r'^(?:Funktionen?|Functions?)\s*:', text, re.I)
                            or (policy and policy['kind'] in {'CATEGORY', 'INSTANCE', 'FUNCTION', 'REQUIREMENT'})
                            or (policy and policy['kind'] == 'FUNCTION' and re.search(_DOCUMENT_ACTION, clause, re.I)))
            if function_section is not None and not function_header:
                required = True
            transport_controller = re.fullmatch(r'([\w-]+)-Controller', clause, re.I)
            if transport_controller and not split:
                from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
                try:
                    DEFAULT_TECHNOLOGY_REGISTRY.profile(transport_controller[1])
                except KeyError:
                    pass
                else:
                    required = False  # A transport implementation is not a project device declaration.
            result.append({'source_ref': row['source_ref'] + (f'.F{index + 1:02d}' if function_list else f'.C{index + 1:02d}' if split else ''),
                           'text': clause, **({'source_quote': text} if function_list else {}), 'policy': policy, 'required': required,
                           'source_context': source_context,
                           'inventory_role': _document_inventory_member_role(text, source_context),
                           'source_intent': ('ILLUSTRATION' if illustration_section is not None or any(document_chapter_kind(item) == 'illustration' for item in source_context) else 'PURPOSE' if purpose_scope else 'REQUIREMENT' if requirement_section is not None or requirement_lead or assurance_section is not None else 'INVENTORY' if _document_inventory_member_role(text, source_context) else 'OTHER'),
                           'function_scope': function_section is not None,
                           'function_heading': bool(function_section is not None and (heading or function_header))})
    # Adjacent normative rows form a bounded literal citation, rather than
    # competing for one output slot per sentence. Their original source rows
    # remain on wire and are never summarized or dropped.
    raw = {row['source_ref']: row['text'] for row in rows}
    order = {row['source_ref']: index for index, row in enumerate(rows)}
    grouped = []
    pending = []
    def flush():
        if not pending:
            return
        if len(pending) == 1:
            grouped.append(pending[0])
        else:
            refs = [u['source_ref'] for u in pending]
            suffix = '.G' if pending[0]['policy']['kind'] == 'REQUIREMENT' else '.F'
            grouped.append({**pending[0], 'source_ref': refs[0] + suffix,
                            'text': ''.join(raw[ref] for ref in refs).strip(), 'source_rows': refs,
                            'required': any(u['required'] for u in pending)})
        pending.clear()
    for unit in result:
        groupable = unit['policy'] and unit['source_ref'] in raw and (unit['policy']['kind'] == 'REQUIREMENT' or (unit['policy']['kind'] == 'FUNCTION' and unit['function_scope'] and (unit['function_heading'] or (pending and pending[0]['function_heading']))))
        if groupable:
            # A citation group has one literal source context. Crossing a
            # chapter would make full-document and windowed provenance differ.
            if pending and (order[unit['source_ref']] != order[pending[-1]['source_ref']] + 1
                            or unit['policy']['kind'] != pending[-1]['policy']['kind']
                            or unit['source_context'] != pending[-1]['source_context']
                            or unit['function_heading']):
                flush()
            proposed = ''.join(raw[u['source_ref']] for u in [*pending, unit]).strip()
            if len(proposed) > 1000:
                flush()
            pending.append(unit)
        else:
            flush()
            grouped.append(unit)
    flush()
    return grouped


def document_registered_transport_citation(name: str, quote: str, *, profiles=None):
    """Match source-proven aliases without silently choosing a richer variant."""
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    punctuation = str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'})
    def normalize(text):
        return text.translate(punctuation).casefold()
    try:
        profile = DEFAULT_TECHNOLOGY_REGISTRY.profile(normalize(name), fields=('id', 'aliases'))
    except KeyError:
        return False
    text = normalize(quote)
    other_aliases = None
    for alias in [profile['id'], *profile.get('aliases', [])]:
        label = normalize(alias)
        for match in re.finditer(r'(?<![\w])' + re.escape(label) + r'(?![\w])', text):
            if re.match(_DOCUMENT_TRANSPORT_QUALIFIER, text[match.end():]):
                continue
            # Most source rows contain no alias for this technology. Expand the
            # ambiguity check only for a real match, retaining every variant.
            if other_aliases is None:
                if profiles is None:
                    profiles = DEFAULT_TECHNOLOGY_REGISTRY.profiles(fields=('id', 'aliases'))
                other_aliases = {normalize(alias) for other in profiles
                                 if other['id'] != profile['id']
                                 for alias in [other['id'], *other.get('aliases', [])]}
            if not any(label in other and len(other) > len(label)
                       and any(outer.start() <= match.start() and outer.end() >= match.end()
                               for outer in re.finditer(r'(?<![\w])' + re.escape(other) + r'(?![\w])', text))
                       for other in other_aliases):
                return True
    return False


def document_qualified_transports(source: str, profiles):
    """Keep literal qualifications visible; a similar bus is not a confirmed port."""
    text = source.translate(str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'}))
    result = set()
    for profile in profiles:
        for alias in [profile['id'], *profile.get('aliases', [])]:
            for match in re.finditer(r'(?<![\w])' + re.escape(alias) + r'(?![\w])', text, re.I):
                qualifier = re.match(_DOCUMENT_TRANSPORT_QUALIFIER, text[match.end():], re.I)
                if qualifier:
                    result.add(source[match.start():match.end() + qualifier.end()])
    return sorted(result)


def document_declared_unknown_transports(rows: list, profiles, *, candidates=None, scope_prefix=''):
    """Literal unknown names from interface declarations, never from arbitrary prose."""
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    if candidates is None:
        candidates = document_transport_candidates(''.join(row['text'] for row in rows), profiles)
    result = {}
    in_section = False
    ignored = False
    aliases = {name.casefold() for name in document_device_aliases(scope_prefix + ''.join(row['text'] for row in rows))}
    context_rows = [{**row, 'source_ref': 'CTX-' + row['source_ref']} for row in document_source_references(scope_prefix)]
    # Explicitly named device partners remain devices even when a later
    # interface diagram refers to their names. This is source-local evidence,
    # not another identity registry or a protocol-name heuristic.
    partner_rows = set()
    for row in [*context_rows, *rows]:
        declaration = re.fullmatch(r'([^:\r\n]{1,80}):\s*([^\r\n]{1,120})', row['text'].strip())
        if declaration:
            policy = document_component_policy(declaration[1])
            if policy and policy['role'] != 'OTHER' and policy['kind'] in {'CATEGORY', 'INSTANCE'}:
                aliases.add(declaration[2].strip().strip('*`').casefold())
                partner_rows.add(row['source_ref'])
    for row in [*context_rows, *rows]:
        if row['source_ref'] in partner_rows:
            continue  # A device declaration does not itself name a port type.
        text = row['text'].strip()
        markdown = re.match(r'^#{1,6}\s+(.+?)(?:\s+#+)?$', text)
        logical = (markdown[1] if markdown else text).strip().strip('*`')
        heading = re.match(r'^\d+(?:\.\d+)*[.)]?\s+(.+)', logical)
        body = heading[1] if heading else logical
        # Section state must change even when the heading is itself classified
        # as a requirement and its contents are skipped below.
        if markdown or heading or re.fullmatch(r'(?:Architektur|Hardware|Anforderungen|Requirements|Energieversorgung)\s*:?\s*', body, re.I):
            in_section = False
            ignored = False
        row_policy = document_component_policy(text)
        # Inventory relationships do not install hardware. A literal port
        # declaration in an interface section still needs its own evidence.
        arrows = list(re.finditer(r'->|→', text))
        link = None
        if in_section and len(arrows) == 1:
            edge = arrows[0]
            left, right = text[:edge.start()].strip(), text[edge.end():].strip()
            left_policy = document_component_policy(left)
            pieces = [part.strip() for part in re.split(r'[,;/]', right)]
            literal_names = all(re.fullmatch(r'[^\W\d][\w-]*(?:\s*\([^()]*\))?', part) for part in pieces)
            hints = [re.sub(r'[_-]?\d+$', '', re.sub(r'\s*\([^()]*\)\s*$', '', part)) for part in pieces]
            if (left and right and literal_names
                    and not (left_policy and left_policy['kind'] == 'REQUIREMENT')
                    and not any(document_component_policy(hint) is not None for hint in hints)
                    and not any(any(quantities('1 ' + hint).values()) for hint in hints)
                    and not any(part.casefold() in aliases for part in pieces)):
                link = (left, right)
        if row_policy and row_policy['kind'] == 'REQUIREMENT' and link is None:
            continue
        if re.match(r'^(?:Testfälle|Test cases|Erweiterungen|Extensions|Software[- ]?Schnittstellen|Software interfaces|Funktionsbeschreibung|Systemfunktionen|Funktionen|Aufgaben|Responsibilities)\b', body, re.I):
            in_section = False
            ignored = True
            continue
        caption = re.match(r'^(?:(?:Unbekannte|Elektrische|Physische)\s+)?(?:Schnittstellen?|Anschlüsse|Anschluss|Interfaces?|Kommunikation|Kommunikationsnetzwerke|Connectivity|Diagnosezugänge)\s*(?::|\(|$)\s*(.*)', body, re.I)
        content = None
        typed_declaration = False
        if caption:
            typed_declaration = True
            ignored = False
            content = caption[1].rstrip(').')
            in_section = not content.strip()
        elif not ignored and link is not None:
            left, right = link
            policy = document_component_policy(left)
            if in_section or (policy and policy['kind'] in {'CATEGORY', 'INSTANCE'}):
                content = right
                typed_declaration = True
        elif not ignored:
            assignment = re.match(r'^(\S+)\s+(?:für|for|über|via)\b', text, re.I)
            if in_section or (assignment and any(document_registered_transport_citation(p['id'], assignment[1], profiles=profiles) for p in candidates)):
                content = assignment[1] if assignment else text
                typed_declaration = assignment is not None
        if not content:
            continue
        # A functional partner ("CDC (Lenk-/Bremsanforderungen)") is not a
        # physical interface. Keep ADC usable when explicitly named as a port.
        partner = re.fullmatch(r'([A-Z][A-Z0-9_-]{1,15})\s*\(([^)]+)\)\s*\.?', content)
        if partner and partner[1].casefold() in aliases:
            continue
        links = re.fullmatch(r'(?:Direkte?\s+|Direct\s+)?(?:Sensorlinks?|sensor links?|Anschlüsse|Interfaces)\s*\(([^)]+)\)\s*\.?', content, re.I)
        if links:
            content = links[1]
            typed_declaration = True
        content = re.sub(r'^\s*(?:[-*•]\s+|\d+[.)]\s+)', '', content).strip()
        qualified_declaration = bool(document_qualified_transports(content, profiles))
        if document_qualified_transports(content, profiles):
            content = re.sub(_DOCUMENT_TRANSPORT_QUALIFIER, '', content, flags=re.I)
        protected = set()
        for profile in candidates:
            for alias in profile.get('aliases', []):
                if '/' in alias:
                    for match in re.finditer(re.escape(alias), content, re.I):
                        protected.update(i for i in range(match.start(), match.end()) if content[i] == '/')
        # A rate unit is data, not two transport names. Preserve its slash
        # independently of the industry's technology names.
        for match in re.finditer(r'(?i)\b(?:[kmgt]?bits?|[kmgt]?bytes?)\s*/\s*s\b', content):
            protected.update(index for index in range(match.start(), match.end()) if content[index] == '/')
        depth = 0
        pieces, start = [], 0
        for index, char in enumerate(content):
            if char == '(': depth += 1
            elif char == ')': depth = max(0, depth - 1)
            if depth == 0 and (char in ',;' or (char == '/' and index not in protected)):
                pieces.append(content[start:index]); start = index + 1
        pieces.append(content[start:])
        if not typed_declaration and not qualified_declaration:
            # A section heading does not turn every following sentence or
            # parameter clause into a protocol declaration. Bare names/lists
            # remain valid; arbitrary prose is still sent in full to the model.
            def bare_name(piece):
                piece = re.sub(r'^\s*(?:[-*•]\s+|\d+\s+)', '', piece.strip()).rstrip('.')
                return bool(re.fullmatch(r'[^\W\d][\w\u2010\u2011\u2012\u2013\u2014\u2212-]*(?:\s*\([^()]*\))?(?:\s+(?:optional|möglich|possible))?', piece, re.I))
            if not all(bare_name(piece) for piece in pieces):
                continue
        for piece in pieces:
            piece = piece.strip().rstrip('.')
            if not piece or any(document_registered_transport_citation(p['id'], piece, profiles=profiles) for p in profiles):
                continue
            match = re.match(r'[^\W\d][\w\u2010\u2011\u2012\u2013\u2014\u2212-]*', piece)
            if not match:
                continue
            name = match.group()
            # Unknown technology labels may have descriptive suffixes, but
            # ordinary connection prose does not introduce a new protocol.
            if name.casefold() in aliases or re.match(r'^(?:Verbindung(?:en)?|connections?)\s+(?:zum|zur|zu|mit|to|with)\b', piece, re.I):
                continue
            if re.fullmatch(r'[\w\u2010\u2011\u2012\u2013\u2014\u2212-]*(?:Signale|Nachrichten|Signals|Messages)\s*(?:\([^)]*\))?', piece, re.I):
                continue
            if len(name) > 80 or row['source_ref'].startswith('CTX-'):
                continue
            result.setdefault(name, set()).add(row['source_ref'])
    return {name: sorted(refs) for name, refs in result.items()}


def document_device_aliases(source: str):
    return {match[1] for match in re.finditer(r'\b' + _DOCUMENT_CONTROLLER_LABEL + r'\s*\(([A-Z][A-Z0-9_-]{1,15})\)', source, re.I)}


def document_technology_source(source: str, *, scope_prefix=''):
    """Mask test/index mentions without changing source character positions."""
    from bisect import bisect_right
    offsets, contexts = document_source_contexts(scope_prefix + source)
    result, offset = [], len(scope_prefix)
    for line in source.splitlines(keepends=True):
        context = contexts[bisect_right(offsets, offset) - 1]
        excluded = any(re.match(r'^(?:\d+(?:\.\d+)*[.)]?\s+)?(?:Index|Inhaltsverzeichnis|Contents|Table of contents|Verifikation|Verification|Testfälle|Test cases)\b', label, re.I) for label in context)
        excluded = excluded or bool(re.match(r'^\s*[-*]?\s*\*{0,2}TC[-_]', line, re.I))
        result.append(''.join(char if char in '\r\n' else ' ' for char in line) if excluded else line)
        offset += len(line)
    return ''.join(result)


def document_transport_candidates(source: str, profiles, *, context_aliases=None, candidates=None, scope_prefix=''):
    """Registry-owned mentions; controller aliases never prove physical ports."""
    source = document_technology_source(source, scope_prefix=scope_prefix)
    text = re.sub(r'\b' + _DOCUMENT_CONTROLLER_LABEL + r'\s*\([^)]+\)', '', source, flags=re.I)
    text = text.translate(str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'}))
    # Requirement IDs are references, not protocol declarations. A known
    # controller acting as a requirement subject is still a device alias.
    text = re.sub(r'\bREQ[-_][\w-]+', '', text, flags=re.I)
    for alias in document_device_aliases(source) if context_aliases is None else context_aliases:
        text = re.sub(r'\b' + re.escape(alias) + r'\b(?=\s+(?:MUSS|MÜSSEN|MUST|SHALL|SOLL)\b)', '', text, flags=re.I)
    return [profile for profile in profiles if candidates is None or profile in candidates
            if document_registered_transport_citation(profile['id'], text, profiles=profiles)]


def document_technology_grounding(schema: dict):
    """Ground model choices with the same source tuples as its output grammar."""
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    choices = {'registered_transports': {}, 'device_aliases': {}, 'unresolved_transports': {}}
    if schema['properties']['technologies'].get('type') == 'object':
        for key, claim in schema['properties']['technologies']['properties'].items():
            kind, name = key.split(':', 1)
            target = {'TRANSPORT': 'registered_transports', 'DEVICE_ALIAS': 'device_aliases', 'UNRESOLVED': 'unresolved_transports'}[kind]
            choices[target][name] = claim['enum']
        return choices
    qualifier_profiles = DEFAULT_TECHNOLOGY_REGISTRY.profiles(fields=('id', 'aliases'))
    for branch in schema['$defs']['DocumentTechnology'].get('oneOf', []):
        kind = branch['properties']['kind']['enum'][0]
        if kind == 'UNRESOLVED':
            names = [name for name in branch['properties']['name']['enum']
                     if re.search(_DOCUMENT_TRANSPORT_QUALIFIER, name, re.I)
                     and document_qualified_transports(name, qualifier_profiles)]
            for name in names:
                choices['unresolved_transports'].setdefault(name, set()).update(branch['properties']['source_ref']['enum'])
            continue
        target = choices['registered_transports' if kind == 'TRANSPORT' else 'device_aliases']
        for name in branch['properties']['name']['enum']:
            identity = DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(name) if kind == 'TRANSPORT' else name
            target.setdefault(identity, set()).update(branch['properties']['source_ref']['enum'])
    for name, refs in schema.get('x-declared-unknown-transports', {}).items():
        choices['unresolved_transports'].setdefault(name, set()).update(refs)
    return {key: {name: sorted(refs) for name, refs in values.items()} for key, values in choices.items()}


def document_component_grounding(rows: list, *, scope_prefix=''):
    units = document_component_sources(rows, scope_prefix=scope_prefix)
    return {'component_sources': {u['source_ref']: {'source_rows': u['source_rows']} if 'source_rows' in u else u['text']
                                  for u in units if '.C' in u['source_ref'] or '.F' in u['source_ref'] or 'source_rows' in u},
            'required_components': [u['source_ref'] for u in units if u['required']]}


def document_model_output_schema(schema: dict, rows: list, *, scope_prefix=''):
    """Project the same claim constraints into unique model-output keys.

    The public proposal stays a list. Grammar-level keys prevent repetition
    loops without accepting duplicates or discarding repeated model claims.
    """
    from copy import deepcopy
    result = deepcopy(schema)
    properties = {}
    for branch in schema['$defs']['DocumentComponent'].get('oneOf', []):
        claim = deepcopy(branch)
        refs = claim['properties'].pop('source_ref')['enum']
        claim['required'] = [name for name in claim['required'] if name != 'source_ref']
        for reference in refs:
            if reference in properties:
                current = properties[reference]
                properties[reference] = {'anyOf': [*(current.get('anyOf', [current])), claim]}
            else:
                properties[reference] = claim
    result['properties']['components'] = {'type': 'object', 'additionalProperties': False,
        'properties': properties, 'required': document_component_grounding(rows, scope_prefix=scope_prefix)['required_components'], 'maxProperties': 24}
    technologies = {}
    grounding = document_technology_grounding(schema)
    for kind, field in [('TRANSPORT', 'registered_transports'), ('DEVICE_ALIAS', 'device_aliases'), ('UNRESOLVED', 'unresolved_transports')]:
        for name, refs in grounding[field].items():
            technologies[kind + ':' + name] = {'type': 'string', 'enum': refs}
    result['properties']['technologies'] = {'type': 'object', 'properties': technologies, 'required': list(technologies), 'additionalProperties': False, 'maxProperties': 16}
    result.pop('x-declared-unknown-transports', None)
    result['required'] = list(dict.fromkeys([*result.get('required', []), 'components', 'technologies']))
    return result


class DuplicateModelKeyError(ValueError):
    """Strictly rejected model-object key with its exact containing path."""

    def __init__(self, key, object_path):
        self.key = key
        self.object_path = tuple(object_path)
        super().__init__('Doppelter Schlüssel in der Modellantwort: ' + key)


def document_response_json(content: str):
    """Materialize object pairs strictly; preserve the path of a duplicate."""
    import json

    class ObjectPairs(list):
        pass

    root = json.loads(content, object_pairs_hook=ObjectPairs)
    if not isinstance(root, (ObjectPairs, list)):
        return root
    result = {} if isinstance(root, ObjectPairs) else []
    # Iterative descent preserves all array/object nesting and does not add a
    # second Python recursion-depth limit after the standard JSON parser.
    def entries(value):
        return iter(value) if isinstance(value, ObjectPairs) else enumerate(value)

    stack = [(entries(root), result, (), isinstance(root, ObjectPairs))]
    while stack:
        iterator, parent, path, is_object = stack[-1]
        try:
            key, child = next(iterator)
        except StopIteration:
            stack.pop()
            continue
        if is_object and key in parent:
            raise DuplicateModelKeyError(key, path)
        nested = isinstance(child, (ObjectPairs, list))
        output = ({} if isinstance(child, ObjectPairs) else []) if nested else child
        if is_object:
            parent[key] = output
        else:
            parent.append(output)
        if nested:
            stack.append((entries(child), output, (*path, key), isinstance(child, ObjectPairs)))
    return result



def document_output_schema(source: str, base_schema: dict, *, context_aliases=None, scope_prefix=''):
    """Use ASCII source identities, not two independently selected text fields."""
    from copy import deepcopy
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    schema = deepcopy(base_schema)
    rows = [row for row in document_source_references(source)
            if row['text'].strip() and len(row['text'].strip()) <= 1200]
    units = document_component_sources(rows, scope_prefix=scope_prefix)
    references = [row['source_ref'] for row in units]
    if not rows:
        # An uninterpretable window is still supplied in full. It cannot
        # contribute fabricated extracted facts or hide a failed later window.
        schema['properties']['components']['maxItems'] = 0
        schema['properties']['technologies']['maxItems'] = 0
        return schema
    profiles = DEFAULT_TECHNOLOGY_REGISTRY.profiles(fields=('id', 'aliases'))
    source_aliases = document_device_aliases(source) if context_aliases is None else context_aliases
    available_profiles = document_transport_candidates(source, profiles, context_aliases=source_aliases, scope_prefix=scope_prefix)
    eligible_source = document_technology_source(source, scope_prefix=scope_prefix)
    declared_unknown = document_declared_unknown_transports(rows, profiles, candidates=available_profiles, scope_prefix=scope_prefix)
    schema['x-declared-unknown-transports'] = declared_unknown
    for definition in ('DocumentComponent',):
        item_schema = schema['$defs'][definition]
        removed = {'source_quote', 'name', 'source_context'} if definition == 'DocumentComponent' else {'source_quote'}
        for field in removed:
            item_schema['properties'].pop(field)
        item_schema['required'] = [field for field in item_schema['required'] if field not in removed] + ['source_ref']
        item_schema['properties']['source_ref'] = {'type': 'string', 'enum': references}
    component_base = schema['$defs']['DocumentComponent']
    component_branches = []
    import json
    policies = {}
    for unit in units:
        role = unit.get('inventory_role')
        if role and unit['policy'] is None:
            # Both choices retain this exact source reference and caption role;
            # selecting INSTANCE does not confer hardware qualification.
            options = ({'kind': 'INSTANCE', 'role': role, 'quantity': 1},
                       {'kind': 'CATEGORY', 'role': role, 'quantity': None})
        else:
            options = (unit['policy'],)
        for policy in options:
            policies.setdefault(json.dumps(policy, sort_keys=True), []).append(unit['source_ref'])
    for encoded, selected in policies.items():
        policy = json.loads(encoded)
        branch = deepcopy(component_base)
        branch['properties']['source_ref']['enum'] = selected
        if policy:
            for key, value in policy.items():
                branch['properties'][key] = {'type': 'null'} if value is None else {'enum': [value], 'type': 'integer' if key == 'quantity' else 'string'}
        else:
            branch['properties']['kind'] = {'type': 'string', 'enum': ['CATEGORY', 'FUNCTION']}
            branch['properties']['role'] = {'type': 'string', 'enum': ['OTHER']}
            branch['properties']['quantity'] = {'type': 'null'}
        component_branches.append(branch)
    schema['$defs']['DocumentComponent'] = {'oneOf': component_branches} if component_branches else {'not': {}}
    if not component_branches:
        schema['properties']['components']['maxItems'] = 0
    # A name, semantic kind and original reference form one allowed tuple.
    # Independent enums allowed valid names to cite unrelated valid rows.
    branches = []
    punctuation = str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'})
    def normalize(text):
        return text.translate(punctuation).casefold()
    for row in rows:
        text = row['text']
        if text.strip() not in eligible_source:
            continue
        labels = {match.group() for match in re.finditer(r'[^\W\d][\w\u2010\u2011\u2012\u2013\u2014\u2212-]*', text)
                  if len(match.group()) <= 80}
        aliases = document_device_aliases(text)
        transports = set()
        normalized_text = text.translate(punctuation)
        for profile in document_transport_candidates(text, profiles, context_aliases=source_aliases, candidates=available_profiles):
            transports.add(profile['id'])
            for alias in [profile['id'], *profile.get('aliases', [])]:
                for match in re.finditer(r'(?<![\w])' + re.escape(alias.translate(punctuation)) + r'(?![\w])', normalized_text, re.I):
                    # Preserve the original spelling, including CAN versus can
                    # and protected hyphens. Do not offer unmentioned aliases
                    # such as CAN 2.0A/B or automotive_ethernet.
                    label = text[match.start():match.end()]
                    if len(label) <= 80:
                        transports.add(label)
        known = {normalize(label) for label in transports | aliases | source_aliases}
        unresolved = {label for label in labels if normalize(label) not in known and not re.match(r'^REQ[-_]', normalize(label), re.I)}
        if not re.search(r'kommunikation|schnittstell|anschluss|interface|bus|connectivity|diagnosezug|telemetri|link|protokoll|protocol|→', text, re.I):
            unresolved = {label for label in unresolved if label.isupper() or len(labels) == 1}
        unresolved.update(document_qualified_transports(text, profiles))
        unresolved.update(name for name, refs in declared_unknown.items() if row['source_ref'] in refs)
        for kind, names in [('TRANSPORT', transports), ('DEVICE_ALIAS', aliases), ('UNRESOLVED', unresolved)]:
            if names:
                branches.append({'type': 'object', 'additionalProperties': False,
                    'properties': {'name': {'type': 'string', 'enum': sorted(names)},
                                   'kind': {'type': 'string', 'enum': [kind]},
                                   'source_ref': {'type': 'string', 'enum': [row['source_ref']]}},
                    'required': ['name', 'kind', 'source_ref']})
    schema['$defs']['DocumentTechnology'] = {'oneOf': branches} if branches else {'not': {}}
    if not branches:
        schema['properties']['technologies']['maxItems'] = 0
    return schema


def _document_source_context_for_row(source: str, row_start: int, *, scope_prefix='') -> list[str]:
    from bisect import bisect_right
    offsets, contexts = document_source_contexts(scope_prefix + source)
    return list(contexts[bisect_right(offsets, len(scope_prefix) + row_start) - 1])


def document_technology_source_evidence(source: str, *, scope_prefix='') -> list[dict]:
    """Rebuild every eligible transport citation from the complete source."""
    import hashlib
    import json
    from bisect import bisect_right
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    profiles = DEFAULT_TECHNOLOGY_REGISTRY.profiles(fields=('id', 'aliases'))
    aliases = document_device_aliases(source)
    # One immutable lookup per source invocation; each row keeps its exact
    # original offset and context without rescanning the complete document.
    context_offsets, context_values = document_source_contexts(scope_prefix + source)
    evidence = {}
    cursor = 0
    for row in document_source_references(source):
        quote = row['text'].strip()
        if not quote:
            continue
        row_start = source.find(row['text'], cursor)
        if row_start >= 0:
            citation_start = row_start + len(row['text']) - len(row['text'].lstrip())
            row_end = row_start + len(row['text'])
        else:
            citation_start = source.find(quote, cursor)
            if citation_start < 0:
                citation_start = source.find(quote)
            row_end = citation_start + len(quote) if citation_start >= 0 else -1
        if citation_start < 0:
            continue
        cursor = row_end
        context = list(context_values[bisect_right(context_offsets, len(scope_prefix) + citation_start) - 1])
        line_start = source.rfind('\n', 0, citation_start) + 1
        preceding = source[max(0, line_start - 240):line_start]
        for profile in document_transport_candidates(quote, profiles, context_aliases=aliases, scope_prefix=scope_prefix):
            identity = profile['id']
            key = (identity, quote, tuple(context))
            evidence[key] = {'technology_id': identity, 'source_quote': quote, 'source_context': context,
                             'source_offset': citation_start, 'preceding_source': preceding}
    return [evidence[key] for key in sorted(evidence)]


def _document_count_occurrences(evidence: dict, source: str) -> list[dict]:
    """Bind a number to its immediate counted object, not a later location."""
    import hashlib
    import json
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    try:
        profile = DEFAULT_TECHNOLOGY_REGISTRY.profile(evidence['technology_id'], fields=('id', 'aliases'))
    except (KeyError, ValueError):
        return []
    quote = evidence['source_quote']
    aliases = sorted(set([profile['id'], *(profile.get('aliases') or [])]), key=len, reverse=True)
    participant_object = re.compile(
        r'^(?:teilnehmer|participants?|station(?:en)?|nodes?|ger\xe4te|devices?|controller|ecus?|ports?|endpunkte)\b', re.I)
    network_object = re.compile(r'^(?:netze?|netzwerke?|buses?|busse|kommunikationsnetze?)\b', re.I)
    excluded_numeric_context = re.compile(
        r'\b(?:adresse|address|version|rev(?:ision)?|frequenz|frequency|zyklus|cycle)\b', re.I)
    found = {}
    for alias in aliases:
        for alias_match in re.finditer(r'(?<![\w])' + re.escape(alias) + r'(?![\w])', quote, re.I):
            prefix = quote[:alias_match.start()]
            number_match = re.search(r'(?<![\w.,/])(?P<number>[1-9]\d{0,3})(?![\d.,/])\s*$', prefix)
            if not number_match:
                continue
            number_start, number_end = number_match.span('number')
            if (number_start and quote[number_start - 1] in '.,/'
                    or quote[number_end:number_end + 1] in '.,/'):
                continue
            if excluded_numeric_context.search(quote[max(0, number_start - 20):number_start]):
                continue

            # Only the first local counted noun determines the number's object.
            # Thus "25 LIN Teilnehmer im Netz" is participants, while
            # "25 LIN Netze mit 16 Teilnehmern" is networks.
            continuation = quote[alias_match.end():].lstrip()
            continuation = re.sub(r'^[-\u2010-\u2014]\s*', '', continuation)
            object_match = participant_object.match(continuation)
            explicit = False
            object_end = alias_match.end()
            object_kind = 'UNSPECIFIED'
            if object_match:
                # A later "im Netz" is a relation/location, not the counted noun.
                continue
            network_match = network_object.match(continuation)
            if network_match:
                explicit = True
                object_kind = 'NETWORK'
                object_end += len(quote[alias_match.end():]) - len(continuation) + network_match.end()
            quantity = int(number_match.group('number'))
            span = [number_start, object_end]
            basis = 'SOURCE_EXPLICIT' if explicit else 'USER_CONFIRMED_REQUIRED'
            payload = [evidence['technology_id'], evidence['source_quote'],
                       evidence.get('source_context', []), span, quantity, object_kind, basis]
            evidence_id = 'TE-' + hashlib.sha256(
                json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
            found[evidence_id] = {
                'id': evidence_id, 'technology_id': evidence['technology_id'],
                'source_quote': evidence['source_quote'], 'source_context': evidence.get('source_context', []),
                'quantity': quantity, 'quantity_object': object_kind,
                'quantity_kind': 'NETWORK_COUNT' if explicit else 'AMBIGUOUS_COUNT',
                'quantity_meaning_basis': basis, 'quantity_span': span,
            }
    return list(found.values())


def _document_explicit_subsystem_scope(context: list[str]) -> tuple[str, ...] | None:
    """Return a source scope only when the heading names a separated subsystem."""
    scoped_context = document_system_scope(context)
    pattern = re.compile(
        r'^\s*(?:getrennte|separate|unabh\xe4ngige|unabhaengige)\s+'
        r'(?:(?:kommunikations)?systeme?)\s*[:\-\u2010-\u2014]?\s+(?P<label>.+?)\s*$', re.I)
    for index, caption in enumerate(scoped_context):
        match = pattern.fullmatch(caption)
        if not match:
            continue
        label = re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', match.group('label'))).strip(' .:-\u2010-\u2014').casefold()
        if label:
            parent = tuple(re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', item)).strip().casefold()
                           for item in scoped_context[:index])
            return (*parent, label)
    return None


def document_technology_quantity_conflicts(technologies: list[dict], source_sha256: str, source: str) -> list[dict]:
    """Derive source-bound count questions without merging separate named systems."""
    import hashlib
    import json
    grounded = {(item['technology_id'], item['source_quote'], tuple(item['source_context']))
                for item in document_technology_source_evidence(source)}
    quoted = {(item['name'], item['source_quote'], tuple(item.get('source_context', [])))
              for item in technologies if item.get('kind') == 'TRANSPORT'}
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    normalized = set()
    for name, quote, context in quoted:
        try:
            normalized.add((DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(name), quote, context))
        except (KeyError, ValueError):
            continue
    if not grounded <= normalized:
        raise ValueError('Nicht alle passenden Originalzitate der Technologie wurden übernommen.')

    all_evidence = []
    for row in document_technology_source_evidence(source):
        all_evidence.extend(_document_count_occurrences(row, source))
    grouped = {}
    for item in all_evidence:
        grouped.setdefault(item['technology_id'], []).append(item)

    questions = []
    for identity, evidence in sorted(grouped.items()):
        scope_keys = [_document_explicit_subsystem_scope(item['source_context']) for item in evidence]
        partitions = {}
        unknown_scope_evidence = []
        for item, key in zip(evidence, scope_keys):
            if key is None:
                unknown_scope_evidence.append(item)
            else:
                # Positive subsystem identity is monotonic: an unrelated
                # unknown citation must never merge two known partitions.
                partitions.setdefault(key, []).append(item)
        if unknown_scope_evidence and partitions:
            evidence_by_id = {item['id']: item for item in unknown_scope_evidence}
            evidence_ids = sorted(evidence_by_id)
            contexts = {tuple(item['source_context']) for item in unknown_scope_evidence}
            blocker_id = 'TQ-' + hashlib.sha256(json.dumps(
                ['technology-scope-blocker-v4', source_sha256, identity, evidence_ids],
                ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
            questions.append({
                'id': blocker_id, 'technology_id': identity, 'kind': 'QUANTITY_SCOPE_UNKNOWN',
                'required_confirmations': [],
                'source_scopes': [list(value) for value in sorted(contexts)],
                'evidence_ids': evidence_ids,
                'evidence': [evidence_by_id[key] for key in evidence_ids],
            })
        elif unknown_scope_evidence:
            # Preserve the ordinary all-unknown source flow. Only a mixture of
            # named and unknown scopes adds the blocking review item above.
            partitions[None] = unknown_scope_evidence

        for scope_key, scope_evidence in sorted(partitions.items(), key=lambda item: str(item[0])):
            if len({item['quantity'] for item in scope_evidence}) < 2:
                continue
            contexts = {tuple(item['source_context']) for item in scope_evidence}
            required = []
            if any(item['quantity_kind'] == 'AMBIGUOUS_COUNT' for item in scope_evidence):
                required.append('QUANTITY_MEANING_NETWORK_COUNT')
            if scope_key is None:
                required.append('SAME_PROJECT_TOTAL')
            evidence_by_id = {item['id']: item for item in scope_evidence}
            evidence_ids = sorted(evidence_by_id)
            question_id = 'TQ-' + hashlib.sha256(json.dumps(
                ['technology-conflict-v3', source_sha256, identity, scope_key, required, evidence_ids],
                ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
            questions.append({
                'id': question_id, 'technology_id': identity, 'kind': 'QUANTITY_CONFLICT',
                'required_confirmations': required,
                'source_scopes': [list(value) for value in sorted(contexts)],
                'evidence_ids': evidence_ids,
                'evidence': [evidence_by_id[key] for key in evidence_ids],
            })
    return questions

def validate_document_technology_answers(technologies: list[dict], questions: list[dict], answers: list[dict], source_sha256: str, source: str) -> list[dict]:
    """Rebuild every source-bound question and require its exact typed confirmations."""
    expected = document_technology_quantity_conflicts(technologies, source_sha256, source)
    if questions != expected:
        raise ValueError('Technologie-Rückfragen gehören nicht exakt zu allen aktuellen Quellenbefunden.')
    if any(question.get('kind') == 'QUANTITY_SCOPE_UNKNOWN' for question in expected):
        raise ValueError('Technologiequellen mit unklarem Bezug zu positiv benannten Systembereichen bleiben UNKNOWN; eine Projektgesamtbestätigung kann diesen Scope nicht auflösen.')
    if not isinstance(answers, list):
        raise ValueError('Gebundene Technologieentscheidungen fehlen.')
    by_id = {row['id']: row for row in expected}
    if len(answers) != len(by_id) or len({row.get('question_id') for row in answers if isinstance(row, dict)}) != len(answers):
        raise ValueError('Jeder Technologiequellenkonflikt benötigt genau eine gebundene Entscheidung.')
    selected = []
    for answer in answers:
        if not isinstance(answer, dict) or set(answer) - {'question_id', 'selected_evidence_id', 'scope_confirmation', 'quantity_meaning_confirmation'}:
            raise ValueError('Unbekannte Felder in einer Technologieentscheidung.')
        question = by_id.get(answer.get('question_id'))
        if not question or answer.get('selected_evidence_id') not in question['evidence_ids']:
            raise ValueError('Technologieentscheidung verweist auf einen fremden Konflikt oder Beleg.')
        if (answer.get('scope_confirmation') not in (None, 'SAME_PROJECT_TOTAL')
                or answer.get('quantity_meaning_confirmation') not in (None, 'NETWORK_COUNT')):
            raise ValueError('Unbekannte Bedeutung oder Reichweite einer Technologieentscheidung.')
        required = set(question['required_confirmations'])
        if ('SAME_PROJECT_TOTAL' in required) != (answer.get('scope_confirmation') == 'SAME_PROJECT_TOTAL'):
            raise ValueError('Projektgesamtmenge muss genau dann bestätigt werden, wenn der Quellenbereich unbekannt ist.')
        if ('QUANTITY_MEANING_NETWORK_COUNT' in required) != (answer.get('quantity_meaning_confirmation') == 'NETWORK_COUNT'):
            raise ValueError('Netzanzahl-Bedeutung muss genau dann ausdrücklich bestätigt werden, wenn die Quelle sie offenlässt.')
        evidence = next(row for row in question['evidence'] if row['id'] == answer['selected_evidence_id'])
        if answer.get('scope_confirmation') == 'SAME_PROJECT_TOTAL':
            quantity_scope = {'kind': 'PROJECT_TOTAL', 'basis': 'USER_CONFIRMED'}
        else:
            subsystem_scope = _document_explicit_subsystem_scope(evidence['source_context'])
            quantity_scope = ({'kind': 'NAMED_SUBSYSTEM', 'source_scope': list(subsystem_scope), 'mapping_status': 'UNKNOWN'}
                              if subsystem_scope is not None else
                              {'kind': 'SOURCE_CONTEXT', 'source_scope': list(evidence['source_context']), 'mapping_status': 'UNKNOWN'})
        selected.append({'question_id': question['id'], 'technology_id': question['technology_id'],
            'evidence_id': evidence['id'], 'source_quote': evidence['source_quote'],
            'source_context': evidence['source_context'], 'quantity': evidence['quantity'],
            'quantity_meaning_basis': ('USER_CONFIRMED' if evidence['quantity_kind'] == 'AMBIGUOUS_COUNT' else 'SOURCE_EXPLICIT'),
            'quantity_meaning_confirmation': answer.get('quantity_meaning_confirmation'),
            'scope_confirmation': answer.get('scope_confirmation'), 'quantity_scope': quantity_scope})
    return selected


def validate_document_interpretation(value, source: str, *, context_aliases=None, scope_prefix='', aggregate=False):
    """Reject invented source claims before displaying a local-model proposal."""
    model = DocumentProposalInterpretation if aggregate else DocumentInterpretation
    result = model.model_validate(value)
    from backend.nis.agent.tools.inventory_quantities import quantities
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    count_keys = {'SENSOR': 'sensors', 'ACTUATOR': 'actuators', 'CONTROLLER': 'ecus', 'GATEWAY': 'gateways'}
    punctuation = str.maketrans({char: '-' for char in '\u2010\u2011\u2012\u2013\u2014\u2212'})
    def normalized_label(text):
        return text.translate(punctuation).casefold()
    profiles = DEFAULT_TECHNOLOGY_REGISTRY.profiles(fields=('id', 'aliases'))
    if context_aliases is None:
        context_aliases = document_device_aliases(source)
    def transport_citation(item):
        identity = DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(item.name))
        target = [p for p in profiles if p['id'] == identity]
        return bool(document_transport_candidates(item.source_quote, profiles, context_aliases=context_aliases, candidates=target))
    eligible_source = document_technology_source(source, scope_prefix=scope_prefix)
    semantic_errors = []
    technology_contexts = {}
    from bisect import bisect_right
    technology_context_offsets, technology_context_values = document_source_contexts(scope_prefix + source)
    for technology in result.technologies:
        if technology.source_quote not in eligible_source:
            semantic_errors.append(f'{technology.name}: Test-/Indexzitat belegt keine Projektschnittstelle.')
        positions = []
        position = source.find(technology.source_quote)
        while position >= 0:
            positions.append(technology_context_values[bisect_right(technology_context_offsets, len(scope_prefix) + position) - 1])
            position = source.find(technology.source_quote, position + 1)
        allowed_contexts = {tuple(context) for context in positions}
        if 'source_context' in technology.model_fields_set:
            if tuple(technology.source_context) not in allowed_contexts:
                semantic_errors.append(f'{technology.name}: unbelegter oder veralteter Technologie-Abschnittskontext.')
        elif len(allowed_contexts) == 1:
            technology.source_context = list(next(iter(allowed_contexts)))
        elif len(allowed_contexts) > 1:
            semantic_errors.append(f'{technology.name}: Abschnittskontext fehlt bei mehrdeutigem Technologiezitat.')
    citation_errors = []
    quote_suggestions = {}
    source_punctuation = source.translate(punctuation)
    for item in [*result.components, *result.technologies]:
        if item.source_quote not in source:
            citation_errors.append(item.name)
            # Suggest the original text only for a unique, character-preserving
            # punctuation match. The changed quote is still rejected.
            candidate = item.source_quote.translate(punctuation)
            position = source_punctuation.find(candidate)
            if position >= 0 and source_punctuation.find(candidate, position + 1) < 0:
                quote_suggestions[item.source_quote] = source[position:position + len(candidate)]
        cited = normalized_label(item.name) in normalized_label(item.source_quote)
        if isinstance(item, DocumentTechnology) and item.kind == 'TRANSPORT':
            try:
                DEFAULT_TECHNOLOGY_REGISTRY.profile(normalized_label(item.name))
            except KeyError:
                pass  # The collected unsupported-transport finding below owns this case.
            else:
                cited = transport_citation(item)
        if not cited:
            semantic_errors.append(f'{item.name}: Die benannte Aussage ist im Quellenzitat nicht belegt.')
    if citation_errors:
        semantic_errors.append('Quellenzitat ist nicht im vollständigen Dokument enthalten: ' + ', '.join(dict.fromkeys(citation_errors)))
        if quote_suggestions:
            semantic_errors.append('Wortgetreue Originalzitate verwenden: ' + repr(list(quote_suggestions.values())))
    # Citation grouping may differ at a window boundary. Bind the context to
    # original character positions rather than to a particular grouping.
    from bisect import bisect_right
    context_offsets, context_values = document_source_contexts(scope_prefix + source)
    context_cache = {}
    for component in result.components:
        if component.source_quote not in context_cache:
            contexts = []
            position = source.find(component.source_quote)
            while position >= 0:
                contexts.append(context_values[bisect_right(context_offsets, len(scope_prefix) + position) - 1])
                position = source.find(component.source_quote, position + 1)
            context_cache[component.source_quote] = contexts
        contexts = context_cache[component.source_quote]
        unique_contexts = {tuple(context) for context in contexts}
        if not component.source_context and len(unique_contexts) == 1:
            component.source_context = list(next(iter(unique_contexts)))
        elif 'source_context' not in component.model_fields_set and len(unique_contexts) > 1:
            semantic_errors.append(f'{component.name}: Abschnittskontext fehlt bei mehrdeutiger Quellenangabe.')
        if component.source_context and component.source_context not in contexts:
            semantic_errors.append(f'{component.name}: unbelegter Abschnittskontext.')
        if any(contexts) and component.source_context not in contexts:
            semantic_errors.append(f'{component.name}: Abschnittskontext fehlt oder ist veraltet.')
        if component.kind in {'INSTANCE', 'CATEGORY'} and component.source_quote not in eligible_source:
            semantic_errors.append(f'{component.name}: Test-/Indexzitat belegt keine installierte Hardware.')
        inventory_role = _document_inventory_member_role(component.source_quote, component.source_context)
        policy = _document_inventory_member_policy(component.source_quote, component.source_context) or document_component_policy(component.source_quote)
        if inventory_role and policy is None:
            if component.kind not in {'INSTANCE', 'CATEGORY'} or component.role != inventory_role:
                raise ValueError(f'{component.name}: Listenmitglied benötigt die belegte Rolle {inventory_role} und eine offene Typentscheidung.')
            if component.kind == 'INSTANCE' and component.quantity != 1:
                raise ValueError(f'{component.name}: Einzelnes Listenmitglied belegt genau eine vorgeschlagene Instanz.')
            # CATEGORY remains an allowed unconfirmed alternative.
            policy = {'kind': component.kind, 'role': inventory_role, 'quantity': component.quantity}
        if component.kind in {'INSTANCE', 'CATEGORY'}:
            transport_label = re.sub(r'^\s*[-*]\s+', '', component.source_quote).strip().strip('*`')
            try:
                DEFAULT_TECHNOLOGY_REGISTRY.profile(normalized_label(transport_label), fields=('id',))
            except KeyError:
                pass
            else:
                semantic_errors.append(f'{component.name}: Eine reine Kommunikationstechnologie ist kein Gerätebefund; als Technologie und nicht als zusätzliche Hardware erfassen.')
        if re.match(r'^(?:#{1,6}\s+)?(?:PROJEKT|PROJECT)\s+\d{1,3}\b', component.source_quote, re.I):
            semantic_errors.append(f'{component.name}: Projektüberschrift ist Metadatum, kein Geräte- oder Funktionsbefund.')
        if (component.kind in {'INSTANCE', 'CATEGORY'}
                and any(document_chapter_kind(caption) == 'requirements' for caption in component.source_context)):
            semantic_errors.append(f'{component.name}: Anforderungsabschnitt bestätigt keine zusätzliche installierte Hardware.')
        if policy is None and component.kind in {'INSTANCE', 'CATEGORY'} and component.role != 'OTHER':
            semantic_errors.append(f'{component.name}: unbelegte Geräterolle; OTHER und explizite Klärung erforderlich.')
        if component.kind == 'INSTANCE' and policy is None:
            semantic_errors.append(f'{component.name}: keine belegte individuelle Geräteidentität oder Stückzahl; keine INSTANCE bilden.')
        if policy and component.kind in {'INSTANCE', 'CATEGORY'}:
            if policy['kind'] in {'FUNCTION', 'REQUIREMENT'}:
                semantic_errors.append(f'{component.name}: logische Verarbeitung/Anforderung ist keine Hardware.')
            elif component.role != policy['role']:
                semantic_errors.append(f'{component.name}: role {policy["role"]} erforderlich.')
            elif component.kind == 'INSTANCE' and policy['kind'] == 'CATEGORY':
                semantic_errors.append(f'{component.name}: Geräteart, Alternative oder Mengenbereich bestätigt keine individuelle Instanz; CATEGORY und quantity null erforderlich.')
            elif (component.kind == 'CATEGORY' and policy['kind'] == 'INSTANCE'
                  and quantities(component.source_quote).get(count_keys.get(component.role, ''), 0) > 0):
                semantic_errors.append(f'{component.name}: Die ausdrücklich belegte Stückzahl darf nicht als unquantifizierte Kategorie entfallen; neue Quellenprüfung erforderlich.')
        logical = re.match(r'\s*(?:Funktion|Function)\s*:', component.source_quote, re.I) or re.search(r'\b[\w-]*(?:fusion|regelung|planung|kontrolle)\b', normalized_label(component.name))
        if component.kind == 'CATEGORY' and component.role == 'OTHER' and logical:
            semantic_errors.append(f'{component.name}: CATEGORY bezeichnet eine Gerätekategorie mit Geräterolle, keine logische Funktion. Funktionen als FUNCTION/OTHER einordnen; keine Hardware aus Funktionslisten ableiten.')
        if component.kind in {'FUNCTION', 'REQUIREMENT'} and component.role != 'OTHER':
            semantic_errors.append(f'{component.name}: Funktionen und Anforderungen benötigen role OTHER; sie bestätigen keine Geräterolle.')
        if component.kind != 'INSTANCE' and component.quantity is not None:
            raise ValueError('Kategorien, Funktionen und Anforderungen bestätigen keine Gerätestückzahl.')
        if component.kind == 'INSTANCE' and re.search(r'^\s*REQ\b|\b(?:muss|müssen|must|shall)\b', component.source_quote, re.I):
            raise ValueError('Ein Anforderungssatz bestätigt keine konkrete Geräteinstanz.')
        if component.quantity and component.quantity > 1:
            key = count_keys.get(component.role)
            if not key or quantities(component.source_quote).get(key, 0) != component.quantity:
                raise ValueError(f'{component.name}: Die Stückzahl ist nicht ausdrücklich belegt.')
    technology_context_offsets, technology_context_values = document_source_contexts(scope_prefix + source)
    for technology in result.technologies:
        contexts = []
        position = source.find(technology.source_quote)
        while position >= 0:
            contexts.append(technology_context_values[bisect_right(technology_context_offsets, len(scope_prefix) + position) - 1])
            position = source.find(technology.source_quote, position + 1)
        unique_contexts = {tuple(context) for context in contexts}
        if 'source_context' not in technology.model_fields_set:
            if len(unique_contexts) == 1:
                technology.source_context = list(next(iter(unique_contexts)))
            elif len(unique_contexts) > 1:
                semantic_errors.append(f'{technology.name}: Abschnittskontext fehlt bei mehrdeutiger Quellenangabe.')
        if tuple(technology.source_context) not in unique_contexts:
            semantic_errors.append(f'{technology.name}: unbelegter oder veralteter Abschnittskontext.')
    expected_transport_evidence = {
        (row['technology_id'], row['source_quote'], tuple(row['source_context']))
        for row in document_technology_source_evidence(source, scope_prefix=scope_prefix)}
    actual_transport_evidence = set()
    actual_transport_count = 0
    for technology in result.technologies:
        if technology.kind != 'TRANSPORT':
            continue
        try:
            identity = DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(technology.name))
        except (KeyError, ValueError):
            continue
        actual_transport_count += 1
        actual_transport_evidence.add((identity, technology.source_quote, tuple(technology.source_context)))
    if (actual_transport_evidence != expected_transport_evidence
            or actual_transport_count != len(actual_transport_evidence)):
        semantic_errors.append('Alle verschiedenen geeigneten Transportzitate und Kontexte der vollständigen Originalquelle erhalten; gleiche Zitate nur innerhalb gleicher Identität und Fundstelle deduplizieren.')

    unknown_transports = []
    for technology in result.technologies:
        if technology.kind != 'TRANSPORT':
            continue
        if any(DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(match[1])) == DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(technology.name))
               for match in re.finditer(r'\b' + _DOCUMENT_CONTROLLER_LABEL + r'\s*\(([^)]+)\)', technology.source_quote, re.I)):
            raise ValueError('Ein Controller-Kürzel ist kein physischer Anschluss.')
        try:
            DEFAULT_TECHNOLOGY_REGISTRY.profile(DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(technology.name)))
        except KeyError:
            unknown_transports.append(technology.name)
    if unknown_transports:
        semantic_errors.append('Nicht eindeutig registrierte Transportnamen müssen UNRESOLVED bleiben: '
                               + ', '.join(unknown_transports) + '. Keine unbelegte Variante ergänzen.')
    missing_transports = [profile['id'] for profile in document_transport_candidates(source, profiles, context_aliases=context_aliases, scope_prefix=scope_prefix)
                          if not any(item.kind == 'TRANSPORT' and DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(item.name)) == profile['id']
                                     for item in result.technologies)]
    if missing_transports:
        semantic_errors.append('Alle eindeutig belegten registrierten Transportvarianten erfassen, ohne Duplikate als Ersatz: '
                               + ', '.join(missing_transports))
    for qualified in document_qualified_transports(eligible_source, profiles):
        if not any(item.kind == 'UNRESOLVED' and item.name.casefold() == qualified.casefold() for item in result.technologies):
            semantic_errors.append('Qualifizierte oder nur ähnliche Technologie als UNRESOLVED erhalten: ' + qualified)
    for name in document_declared_unknown_transports(document_source_references(source), profiles, scope_prefix=scope_prefix):
        if not any(item.kind == 'UNRESOLVED' and item.name.casefold() == name.casefold() for item in result.technologies):
            semantic_errors.append('Explizit genannte unbekannte Schnittstelle als UNRESOLVED erhalten: ' + name)
    combined_source = re.sub(r'\b(?:Controller|Computer|ECU)\s*\([^)]+\)', lambda match: ' ' * len(match.group()), eligible_source)
    for match in re.finditer(r'(?=\b([\w\u2010\u2011\u2012\u2013\u2014\u2212-]+)\s*[/|]\s*([\w\u2010\u2011\u2012\u2013\u2014\u2212-]+)\b)', combined_source):
        try:
            members = {DEFAULT_TECHNOLOGY_REGISTRY.profile(normalized_label(part))['id'] for part in match.groups()}
        except KeyError:
            continue
        if len(members) > 1 and not all(any(item.kind == 'TRANSPORT' and DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(normalized_label(item.name)) == member
                                           for item in result.technologies) for member in members):
            semantic_errors.append('Getrennte registrierte Transportvarianten benötigen eigene TRANSPORT-Einträge: '
                                   + ', '.join(sorted(members)) + '. Keine Variante auf ihre Basis reduzieren; kein gemeinsamer Transportname.')
    missing_aliases = []
    for match in re.finditer(r'\b' + _DOCUMENT_CONTROLLER_LABEL + r'\s*\(([A-Z][A-Z0-9_-]{1,15})\)', eligible_source, re.I):
        if not any(item.kind == 'DEVICE_ALIAS' and item.name == match[1]
                   and match.group() in item.source_quote for item in result.technologies):
            missing_aliases.append(match[1])
    if missing_aliases:
        semantic_errors.append('Alle Gerätekürzel brauchen DEVICE_ALIAS mit vollständigem Controller-/Computerzitat: ' + ', '.join(missing_aliases))
    original_rows = document_source_references(source)
    original_text = {row['source_ref']: row['text'].strip() for row in original_rows}
    for unit in document_component_sources(original_rows, scope_prefix=scope_prefix):
        if unit['required']:
            pieces = [original_text[ref] for ref in unit.get('source_rows', [])] or [unit['text']]
            for piece in pieces:
                if not any(piece in item.source_quote and item.source_context == unit['source_context'] and (not unit.get('source_quote') or item.name == unit['text'][:120]) and (not unit['policy'] or (item.kind == unit['policy']['kind'] and item.role == unit['policy']['role'] and item.quantity == unit['policy']['quantity'])) for item in result.components):
                    semantic_errors.append('Wesentliche getrennte Quellenangabe fehlt: ' + piece[:150])
        if unit['policy']:
            for item in result.components:
                if item.source_context == unit['source_context'] and item.source_quote == unit.get('source_quote', unit['text']) and (item.kind != unit['policy']['kind'] or item.role != unit['policy']['role'] or item.quantity != unit['policy']['quantity']):
                    semantic_errors.append('Quellenangabe benötigt die belegte Einordnung ' + str(unit['policy']) + ': ' + unit['text'][:100])
    for unit in document_component_sources(original_rows, scope_prefix=scope_prefix):
        policy = unit['policy']
        if (policy and policy['kind'] == 'INSTANCE' and policy['role'] in {'CONTROLLER', 'GATEWAY'}
                and document_device_aliases(unit['text'])):
            literal = unit.get('source_quote', unit['text'])
            if not any(item.kind == 'INSTANCE' and item.role == policy['role']
                       and literal in item.source_quote and item.source_context == unit['source_context']
                       for item in result.components):
                semantic_errors.append('Konkret benannten Controller aus seiner eigenen Deklaration als INSTANCE erfassen: ' + literal)
    for component in result.components:
        if component.kind in {'INSTANCE', 'CATEGORY'} and re.search(r'\bcontroller\b', normalized_label(component.name)) and component.role not in {'CONTROLLER', 'GATEWAY'}:
            semantic_errors.append(f'{component.name}: ausdrücklich als Controller benannt; role CONTROLLER erforderlich.')
    for line in eligible_source.splitlines():
        group = re.match(r'^\s*(?:[-*]\s*)?(' + _DOCUMENT_TYPE_GROUP_LABEL + r')\s*[:(]', line, re.I)
        if not group:
            continue
        role = 'SENSOR' if group[1].lower().startswith('sensor') else 'ACTUATOR'
        count_key = 'sensors' if role == 'SENSOR' else 'actuators'
        if quantities(line).get(count_key, 0):
            continue
        if not any(item.kind == 'CATEGORY' and item.role == role and line.strip() in item.source_quote for item in result.components):
            semantic_errors.append(f'{group[1]}: unquantifizierte Typenliste braucht CATEGORY, role {role}, quantity null und das vollständige Listen-Zitat; als eine Gruppe zusammenfassen.')
    if semantic_errors:
        raise ValueError(' '.join(semantic_errors))
    for component in result.components:
        if component.kind == 'REQUIREMENT' and re.match(r'\s*(?:Unbekannte\s+)?(?:Schnittstelle|Anschluss)\s*:', component.source_quote, re.I):
            raise ValueError('Eine Anschlussdeklaration gehört in technologies, nicht in REQUIREMENT.')
    if any(item.kind == 'CATEGORY' for item in result.components) and not result.open_questions:
        raise ValueError('Unquantifizierte Gerätekategorien benötigen eine sichtbare Klärung.')
    return result.model_dump(mode='json')


def compare_document_to_project(components, context):
    """Read-only identity comparison for source review at an exact model revision."""
    from collections import defaultdict
    from hashlib import sha256
    from backend.nis.engineering.scope_rules import hardware_scope_category
    from backend.nis.engineering.structure.structure_rules import normalize_hardware_name

    def key(value):
        return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())

    def hardware_label(value):
        return normalize_hardware_name(re.sub(r'^Gerätename\s*:\s*', '', value, flags=re.I).strip(' "*'))

    snapshot = context.snapshot()
    hardware, functions = defaultdict(list), defaultdict(list)
    for row in snapshot.get('hardware', []):
        hardware[key(hardware_label(row['name']))].append(row)
    for row in snapshot.get('functions', []):
        functions[key(row['name'])].append(row)
    if not hardware and not functions:
        return None

    expected_role = {'CONTROLLER': 'ecus', 'GATEWAY': 'gateways', 'SENSOR': 'sensors', 'ACTUATOR': 'actuators'}
    observations = []
    for fact in components:
        kind = fact['kind']
        label = fact['name']
        if kind == 'INSTANCE' and fact.get('quantity') == 1 and fact['role'] in expected_role:
            candidates = hardware[key(hardware_label(label))]
            compatible = all(hardware_scope_category(row.get('device_type')) == expected_role[fact['role']]
                             for row in candidates)
        elif kind == 'FUNCTION':
            candidates = functions[key(label)]
            compatible = True
        else:
            continue
        observations.append({
            'name': label, 'kind': kind, 'fact_id': sha256(document_fact_identity(fact).encode()).hexdigest(),
            'status': ('MATCH' if len(candidates) == 1 and compatible else 'CONFLICT'
                       if candidates else 'UNMATCHED'),
            'objects': [{'id': str(row['id']), 'name': row['name']} for row in candidates],
        })
    return {'project_id': context.project_id, 'model_revision': context.revision, 'observations': observations}


def interpret_project_document(arguments):
    """Native MCP/HTTP entry point; inference creates review data, no model writes."""
    import asyncio
    from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
    from backend.nis.engineering.projects.project_context import current_project_id
    request = DocumentIntakeRequest.model_validate({key: value for key, value in arguments.items() if not key.startswith('_')})
    async def run():
        reasoner = LocalEngineeringReasoner()
        reasoner.reference_checkpoint_project = current_project_id()
        try:
            result = await reasoner.interpret_document(request.source, request.source_name)
            result['source_request_id'] = request.source_request_id
            return result
        finally:
            await reasoner.client.aclose()
    result = asyncio.run(run())
    from backend.nis.agent.api.tool_contract import Permission
    if Permission.READ_MODEL.value in arguments.get('_permissions', ()):
        from backend.nis.agent.tools.model import ProjectRepository
        result['project_comparison'] = compare_document_to_project(
            result['interpretation']['components'], ProjectRepository().context(),
        )
    return result


def is_project_request(prompt: str) -> bool:
    text = prompt.strip()
    if len(text) > 16000 or 'Strukturierte Vorgaben fuer den Engineering-Agenten:' in text:
        return False
    if re.search(r'\b(?:kein(?:e[nsrm]?)?|nicht|no|not)\s+(?:neues?\s+)?(?:projekt|project|anlage|system)\b', text, re.I):
        return False
    if re.match(r'(?:bitte\s+)?(?:wie|warum|zeige|suche|finde|erkläre|prüfe|prüfen|pruefe|validiere|berechne|how|why|show|find|search|check|validate|calculate)\b', text, re.I):
        return False
    # Meta requests must reach the typing/reasoning path even when one of their
    # examples contains a complete hardware inventory.  Otherwise a request
    # such as "Klassifiziere diese Eingaben: ... Erzeuge eine Architektur ..."
    # is incorrectly converted into a project draft.
    if re.match(
        r'(?:bitte\s+)?(?:klassifiziere|klassifizieren|typisiere|ordne\s+die\s+'
        r'eingaben|classify|categorize|type\s+the\s+inputs)\b',
        text,
        re.I,
    ):
        return False
    # A hardware brief is a whole-design request even without the word
    # "project". Requiring that word routed inventories into signal/function
    # generators and silently reduced their scope. At least two quantified
    # device roles distinguish a brief from a single-object operation.
    number = r'(?:\d+|ein(?:e[nsrm]?)?|zwei|drei|vier|fünf|fuenf|sechs|sieben|acht|neun|zehn)'
    qualifier = r'(?:(?:lokale|zentrale[nrms]?|kleinen|digitale|intelligente|elektrische|funktionalen|sicherheitsrelevante|embedded|edge|motion|safety|zone|smart|io-link)\s+){0,3}'
    roles = [
        r'(?:[\w/-]*sensor(?:en|s)?|messstellen|messknoten|encoder|positionsrückführungen)',
        r'(?:[\w/-]*aktor(?:en)?|actuators?|(?:servo|motor)\s+drives?|[\w-]*antriebe|lüfter|schaltelemente)',
        r'(?:[\w/-]*controller|steuerung(?:en)?|[\w/-]*steuerungen?|plcs?|[\w-]*rechner|recheneinheiten|raspberry\s*pi|steuerungs-/rechenknoten)',
    ]
    quantified_roles = sum(bool(re.search(r'\b' + number + r'\s+' + qualifier + role + r'\b', text, re.I)) for role in roles)
    existing_edit = re.search(r'\b(?:lösche|entferne|delete|remove|benenne|rename|verschiebe|move|ändere|aendere|update|modify)\b', text, re.I)
    if quantified_roles >= 2 and not existing_edit:
        return True
    desire = re.search(r'\b(?:ich\s+(?:möchte|moechte|will|brauche|benötige)|i\s+(?:want|need)|'
                       r'erstelle|erzeuge|plane|entwickle|create|build|design)\b', text, re.I)
    project = re.search(r'\b(?:projekt|project|[\w-]*anlage|[\w-]*system)\b', text, re.I)
    equipment = re.search(r'sensor|aktor|actuator|ventil|valve|raspberry|respary|controller', text, re.I)
    brief = re.match(r'(?:(?:ein|das)\s+)?neues?\s+projekt\s+(?:mit|für|fuer)\b|(?:a\s+)?new\s+project\s+(?:with|for)\b', text, re.I)
    return bool((desire or brief) and project and equipment)


def project_intake_text(requirement: str, devices: list[dict] | None = None) -> str:
    """Describe the actual draft inventory without inventing a control chain."""
    if devices is None:
        from backend.nis.agent.tools.project_draft import parse_requirement
        devices = parse_requirement(requirement)['devices']
    labels = {'CONTROLLER': 'Controller', 'GATEWAY': 'Gateways',
              'SENSOR': 'Sensoren', 'ACTUATOR': 'Aktoren'}
    lines = ['Daraus lässt sich ein Projektentwurf entwickeln. Deine Vorgabe:', requirement]
    inventory = []
    for role, label in labels.items():
        members = [device for device in devices if device['role'] == role]
        if members:
            inventory.append(label + ': ' + ', '.join(device['name'] for device in members))
    if inventory:
        lines += ['Geräte im Entwurf:\n' + '\n'.join(inventory)]
    lines += [
        'Geräteaufgaben, Controller-Zuordnungen und das gewünschte Regelungsverhalten '
        'werden anhand deiner Angaben geprüft. Aus einer gemeinsamen Geräteliste '
        'folgt noch keine bestätigte Steuerkette.',
        'Lokale Messwerte und Stellbefehle bleiben im lokalen System; eine Weiterleitung '
        'an andere Systeme wird nur bei ausdrücklich gewünschter Nutzung eingeplant.',
        'Nicht angegebene Anschlüsse, geeignete Ausgangstreiber, Versorgung und '
        'Abtast-/Schaltzeiten bleiben bis zur Klärung offen. Eine direkte elektrische '
        'Ansteuerung ist damit nicht bestätigt.',
        'Du kannst den gespeicherten Entwurf hier ergänzen und einen Modellvorschlag erstellen. '
        'Die Übernahme ins Modell erfordert die Prüfung und Freigabe des konkreten Vorschlags. '
        'Bisher wurde kein Modell angelegt oder verändert.',
    ]
    return '\n\n'.join(lines)


def document_fact_identity(fact: dict) -> str:
    """Cross-language identity of a literal typed source fact and its scope."""
    import json
    return json.dumps([fact['kind'], fact.get('source_context', []), fact['source_quote'], fact['name']],
                      ensure_ascii=False, separators=(',', ':'))


DOCUMENT_QUANTITY_PARSER_VERSION = 'inventory-source-v5'

_DOCUMENT_QUANTITY_ROLES = {'sensors':'SENSOR','actuators':'ACTUATOR','ecus':'CONTROLLER','gateways':'GATEWAY'}

_BLOCK = re.compile(r"\b(?:optional(?:e[rsnm]?)?|additional|zus(?:aetz|ätz)lich(?:e[rsnm]?)?|beispiel\w*|examples?|alternativ\w*|oder|or|type|typen?|arten|muss|must|shall)\b",re.I)
_ROLE = {'sensors':'SENSOR','actuators':'ACTUATOR','ecus':'CONTROLLER','gateways':'GATEWAY'}

def _document_coverage_candidates(source, components, evidence, units, *, parser_version, fact_identity, system_scope):
    """Derive candidates only; never confirm coverage or alter quantity authority."""
    import hashlib, json
    from backend.nis.agent.tools.inventory_quantities import canonical_quantity_line
    source_hash=hashlib.sha256(source.encode('utf-8')).hexdigest()
    facts={fact_identity(f):f for f in components}
    candidates=[]
    for child_id,child in facts.items():
        if child.get('kind')!='CATEGORY' or child.get('quantity') is not None:continue
        context=child.get('source_context') or []
        if not context:continue
        caption=context[-1].strip().rstrip(':').strip()
        family=canonical_quantity_line(caption)
        quote=child.get('source_quote','')
        if _BLOCK.search(caption) or _BLOCK.search(quote):continue
        noun=family[:-1] if family.endswith('s') else family
        label=canonical_quantity_line(re.sub(r'^\s*[-*]\s*','',quote).strip())
        if not re.fullmatch(r'(?:[\w-]+\s+)*'+re.escape(noun),label,re.I):continue
        matches=[u for u in units if u.get('text','').strip()==quote.strip() and u.get('source_context',[])==context
                 and u.get('source_intent')=='INVENTORY' and u.get('inventory_role')==child.get('role')]
        if len(matches)!=1:continue
        scope=system_scope(context)
        parents=[]
        for row in evidence:
            if row.get('basis')!='EXPLICIT_QUANTITY' or row.get('source_context')!=scope or row.get('family')!=family:continue
            if _ROLE.get(row.get('role'))!=child.get('role') or type(row.get('quantity')) is not int or row['quantity']<1:continue
            ids=row.get('fact_ids') or []
            for parent_id in ids:
                parent=facts.get(parent_id)
                if parent and parent.get('kind')=='INSTANCE' and parent.get('role')==child.get('role') and parent.get('quantity')==row['quantity'] and system_scope(parent.get('source_context',[]))==scope:
                    parents.append((parent_id,row['id']))
        if len(parents)!=1:continue
        parent_id,evidence_id=parents[0]
        body={'source_sha256':source_hash,'parser_version':parser_version,'scope':scope,'family':family,
              'role':child['role'],'parent_fact_id':parent_id,'parent_evidence_id':evidence_id,'member_fact_id':child_id, 'parent_name':facts[parent_id]['name']}
        group_id=hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        candidates.append({'id':group_id,**body})
    return candidates


def _quantity_roles_with_unquantified_category(components, evidence, covered_fact_ids=(), candidate_fact_ids=()):
    """Categories need their existing review unless a same-scope total covers them."""
    roles=set()
    for fact in components:
        if fact.get('kind') != 'CATEGORY' or fact.get('quantity') is not None or document_fact_identity(fact) in covered_fact_ids:
            continue
        role=next((key for key,value in _DOCUMENT_QUANTITY_ROLES.items() if value==fact.get('role')),None)
        if role is None:
            continue
        if document_fact_identity(fact) in candidate_fact_ids:
            roles.add(role)
            continue
        scope=document_system_scope(fact.get('source_context',[]))
        rule=VOCABULARY['roles'][role]
        has_total=any(row['role']==role and row.get('basis')=='EXPLICIT_QUANTITY'
            and row.get('source_context')==scope and re.fullmatch(rule['generic'],row['family'])
            and not (role=='ecus' and re.search(r'\becus?\b',row['family'])) for row in evidence)
        if not has_total:
            roles.add(role)
    return roles

def _mark_category_unknown(resolved, components, evidence, covered_fact_ids=(), candidate_fact_ids=()):
    for role in _quantity_roles_with_unquantified_category(components,evidence,covered_fact_ids,candidate_fact_ids):
        # Do not suppress a prior real conflict or a distinct scope ambiguity.
        state=resolved['roles'][role]
        if state['state']=='KNOWN' or (state['state']=='UNKNOWN' and not state['evidence_ids']):
            state.update(state='UNKNOWN',quantity=None,unknown_reason='UNQUANTIFIED_CATEGORY')

def _document_normative_controller_host(row, policies):
    """Return the literal explicitly quantified passive controller span, if unambiguous."""
    from backend.nis.agent.tools.inventory_quantities import quantity_evidence_candidates
    if row.get('role') != 'ecus' or not any(unit.get('policy') and unit['policy'].get('kind') == 'REQUIREMENT' for unit in policies):
        return None
    if any(unit.get('source_intent') in {'ILLUSTRATION', 'TYPE', 'OPTIONAL'} for unit in policies):
        return None
    quote = row['source_quote']
    if re.search(r'\b(?:je|pro|per|each|every|optional|optionally|optional(?:e[rsnm]?)?|maximal|maximum|mindestens|minimum|at\s+most|at\s+least|beispiel\w*|examples?|beispielsweise|for\s+example|z\.\s*b\.)\b', quote, re.I):
        return None
    patterns = (r'\bdurch\s+(?P<host>[^,;.!?]+?)\s+(?:geregelt|gesteuert|kontrolliert)\b',
                r'\b(?:regulated|controlled)\s+by\s+(?P<host>[^,;.!?]+?)(?=\s+(?:and|or|when|while|to|for)\b|[,;.!?]|$)')
    matches = [match for pattern in patterns for match in re.finditer(pattern, quote, re.I)]
    if len(matches) != 1:
        return None
    match = matches[0]
    host = match.group('host')
    policy = document_component_policy(host)
    host_candidates = quantity_evidence_candidates(host)
    if not (policy and policy['kind'] == 'INSTANCE' and policy['role'] == 'CONTROLLER'
            and len(host_candidates) == 1 and host_candidates[0]['role'] == 'ecus'
            and host_candidates[0]['quantity'] == row['quantity']
            and host_candidates[0]['family'] == row['family']):
        return None
    start = row['source_span'][0] + match.start('host')
    return {**row, 'source_quote': host, 'source_span': [start, start + len(host)]}


def document_quantity_analysis(source: str, components=()):
    """Project current source policy and typed proposals through one resolver."""
    import hashlib
    import json
    from bisect import bisect_right
    from backend.nis.agent.tools.inventory_quantities import (
        quantity_evidence_candidates, resolve_quantity_evidence, explicit_zero_quantity,
    )
    digest=hashlib.sha256(source.encode('utf8')).hexdigest()
    offsets,contexts=document_source_contexts(source)
    scopes=[document_system_scope(context) for context in contexts]
    rows=document_source_references(source)
    units=document_component_sources(rows)
    row_starts=[]
    position=0
    for row in rows:
        row_starts.append(position)
        position+=len(row['text'])
    policy_by_ref={}
    for unit in units:
        refs=unit.get('source_rows') or [unit['source_ref'].split('.')[0]]
        for ref in refs:
            policy_by_ref.setdefault(ref,[]).append(unit)
    facts={document_fact_identity(fact):fact for fact in components}
    evidence=[]
    for row in quantity_evidence_candidates(source,contexts=(offsets,scopes)):
        if row.get('quantity_constraint'):
            continue
        index=bisect_right(row_starts,row['source_span'][0])-1
        if index<0:
            continue
        policies=policy_by_ref.get(rows[index]['source_ref'],[])
        if not policies or all(unit.get('source_intent') in {'ILLUSTRATION','TYPE','OPTIONAL'} for unit in policies):
            continue
        zero=row['quantity']==0 and explicit_zero_quantity(row.get('source_clause_quote', ''))
        matching_units=[unit for unit in policies if unit.get('policy')
                        and unit['policy'].get('kind')=='INSTANCE'
                        and unit['policy'].get('role')==_DOCUMENT_QUANTITY_ROLES[row['role']]
                        and unit['policy'].get('quantity')==row['quantity']]
        normative_host = None
        if not zero and not matching_units:
            normative_host = _document_normative_controller_host(row, policies)
            if normative_host is None:
                continue
            row = normative_host
        full_context=contexts[bisect_right(offsets,row['source_span'][0])-1]
        fact_ids=[key for key,fact in facts.items() if fact['kind']=='INSTANCE'
                  and fact['role']==_DOCUMENT_QUANTITY_ROLES[row['role']]
                  and fact['quantity']==row['quantity']
                  and (row['source_quote'].strip() in fact['source_quote'] or any(
                      unit.get('source_quote',unit['text']).strip() == fact['source_quote'].strip()
                      and unit['text'].strip() in row['source_quote'] for unit in matching_units))
                  and document_system_scope(fact.get('source_context',[]))==row['source_context']]
        row={**row,'system_scope':list(row['source_context']),'source_context_full':list(full_context),
             'fact_ids':fact_ids,'basis':'EXPLICIT_QUANTITY'}
        row['id']=hashlib.sha256(json.dumps([digest,DOCUMENT_QUANTITY_PARSER_VERSION,row],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        evidence.append(row)
    counted_facts={key for row in evidence for key in row['fact_ids']}
    members=[]
    ambiguous_roles=set()
    for fact_id,fact in facts.items():
        if fact['kind']!='INSTANCE' or fact['quantity']!=1 or fact_id in counted_facts:
            continue
        matching=[unit for unit in units if unit.get('inventory_role')==fact['role']
                  and unit.get('source_intent')=='INVENTORY'
                  and unit.get('source_quote',unit['text']).strip()==fact['source_quote'].strip()
                  and unit['source_context']==fact.get('source_context',[])]
        if not matching:
            continue
        role=next((key for key,value in _DOCUMENT_QUANTITY_ROLES.items() if value==fact['role']),None)
        if role is None:
            continue
        if len(matching)>1:
            ambiguous_roles.add(role)
        member_id=hashlib.sha256((digest+':member:'+fact_id).encode()).hexdigest()
        scope=document_system_scope(fact.get('source_context',[]))
        member={'id':member_id,'role':role,'family':'@member:'+member_id,'quantity':1,
                'source_quote':fact['source_quote'],'source_context':scope,'system_scope':scope,
                'source_context_full':fact.get('source_context',[]),'source_span':None,
                'fact_ids':[fact_id],'basis':'REVIEWABLE_INVENTORY_MEMBER','name':fact['name']}
        evidence.append(member)
        members.append(member)
    resolved=resolve_quantity_evidence(evidence)
    for role in ambiguous_roles:
        resolved['roles'][role].update(state='UNKNOWN',quantity=None)
    # A type total and an individual member can overlap. Their distinct labels
    # alone do not prove an additive inventory population.
    for role,rule in VOCABULARY['roles'].items():
        own=[row for row in evidence if row['role']==role]
        scoped={}
        for row in own:
            scoped.setdefault(tuple(row['source_context']),[]).append(row)
        for rows_in_scope in scoped.values():
            has_total=any(row['basis']=='EXPLICIT_QUANTITY' and re.fullmatch(rule['generic'],row['family'])
                          and not (role=='ecus' and re.search(r'\becus?\b',row['family'])) for row in rows_in_scope)
            if (not has_total and any(row['basis']=='REVIEWABLE_INVENTORY_MEMBER' for row in rows_in_scope)
                    and any(row['basis']=='EXPLICIT_QUANTITY' for row in rows_in_scope)):
                resolved['roles'][role].update(state='UNKNOWN',quantity=None)
    coverage_groups=_document_coverage_candidates(source,components,evidence,units,parser_version=DOCUMENT_QUANTITY_PARSER_VERSION,fact_identity=document_fact_identity,system_scope=document_system_scope)
    _mark_category_unknown(resolved,components,evidence,candidate_fact_ids={g['member_fact_id'] for g in coverage_groups})
    questions=[]
    groups=[group for group in resolved['conflicts'] if resolved['roles'][group['role']]['state']=='CONFLICT']
    # UNKNOWN never offers a made-up resolution; it remains a blocking question.
    for role,state in resolved['roles'].items():
        if state['state']=='UNKNOWN' and state['evidence_ids'] and state.get('unknown_reason')!='UNQUANTIFIED_CATEGORY':
            groups.append({'role':role,'family':'unknown','scope':None,
                           'evidence_ids':state['evidence_ids']})
    for group in groups:
        role=group['role']
        involved=[row for row in evidence if row['id'] in group['evidence_ids']]
        question_id=hashlib.sha256(json.dumps([digest,DOCUMENT_QUANTITY_PARSER_VERSION,role,
            group['scope'],group['family'],sorted(group['evidence_ids'])],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        own_members=[row for row in involved if row['basis']=='REVIEWABLE_INVENTORY_MEMBER']
        choices=[]
        if group['family']!='unknown':
            for row in involved:
                if row['basis']!='EXPLICIT_QUANTITY':
                    continue
                superseded=sorted({fid for other in involved if other['basis']=='EXPLICIT_QUANTITY' and other['quantity']!=row['quantity'] for fid in other['fact_ids']})
                choices.append({**row,'superseded_fact_ids':superseded})
            if own_members and group['family']=='scope_total_vs_families':
                superseded=sorted({fid for other in involved if other['basis']=='EXPLICIT_QUANTITY' for fid in other['fact_ids']})
                choices.append({'id':hashlib.sha256((question_id+':members').encode()).hexdigest(),
                    'role':role,'quantity':len(own_members),'basis':'COUNTED_MEMBERS',
                    'source_quotes':[row['source_quote'] for row in own_members],
                    'fact_ids':[key for row in own_members for key in row['fact_ids']],
                    'superseded_fact_ids':superseded})
        questions.append({'id':question_id,'role':role,'scope':group['scope'],'family':group['family'],
            'kind':'QUANTITY_SCOPE_UNKNOWN' if group['family']=='unknown' else 'QUANTITY_CONFLICT',
            'evidence_ids':group['evidence_ids'],'evidence':involved,'choices':choices,
            'members':[{'id':row['id'],'name':row['name'],'source_quote':row['source_quote'],
                        'source_context':row['source_context_full'],'fact_ids':row['fact_ids']} for row in own_members]})
    return {'parser_version':DOCUMENT_QUANTITY_PARSER_VERSION,'source_sha256':digest,
            'roles':resolved['roles'],'evidence':evidence,'questions':questions,'coverage_groups':coverage_groups}

def validate_document_quantity_answers(source: str, components: list[dict], questions, answers,
                                       *, project_id=None, expected_project_id=None, coverage_answers=()):
    """Re-derive source authority; selections never grant model approval."""
    from copy import deepcopy
    from backend.nis.engineering.projects.project_context import normalize_context_project_id
    from backend.nis.agent.tools.inventory_quantities import resolve_quantity_evidence
    analysis=document_quantity_analysis(source,components)
    groups={row['id']:row for row in analysis['coverage_groups']}
    selected={}
    if not isinstance(coverage_answers,(list,tuple)):
        raise ValueError('Ungültige Abdeckungsentscheidungen.')
    if coverage_answers and (not project_id or not expected_project_id or normalize_context_project_id(project_id)!=normalize_context_project_id(expected_project_id)):
        raise ValueError('Abdeckungsentscheidung gehört nicht zum aktuellen Projekt.')
    for answer in coverage_answers:
        if not isinstance(answer,dict) or answer.get('coverage_confirmed') is not True: raise ValueError('Abdeckung benötigt ausdrückliche Bestätigung.')
        group=groups.get(answer.get('coverage_group_id'))
        if not group or answer.get('parent_fact_id')!=group['parent_fact_id'] or answer.get('member_fact_id')!=group['member_fact_id'] or answer.get('quantity')!=0 or answer.get('role')!=group['role']:
            raise ValueError('Abdeckungsentscheidung ist nicht aktuell quellengebunden.')
        child=next((fact for fact in components if document_fact_identity(fact)==group['member_fact_id']),None)
        if not child or answer.get('label')!=child['name'] or answer.get('source_quote')!=child['source_quote'] or answer.get('source_context',[])!=child.get('source_context',[]):
            raise ValueError('Abdeckungsentscheidung gehört nicht zum konkreten Mitglied.')
        if group['member_fact_id'] in selected: raise ValueError('Mehrfache Abdeckungsentscheidung.')
        selected[group['member_fact_id']]=group
    required=analysis['questions']
    if not isinstance(questions,list) or questions!=required:
        raise ValueError('Mengenfragen für Geräte gehören nicht zur aktuellen unveränderten Quelle.')
    if not isinstance(answers,list):
        raise ValueError('Gerätemengenentscheidungen fehlen.')
    if required and (not project_id or not expected_project_id or
                     normalize_context_project_id(project_id)!=normalize_context_project_id(expected_project_id)):
        raise ValueError('Gerätemengenentscheidungen sind nicht an das aktuell autorisierte Projekt gebunden.')
    by_id={answer.get('question_id'):answer for answer in answers if isinstance(answer,dict)}
    if len(by_id)!=len(answers) or set(by_id)!={question['id'] for question in required}:
        raise ValueError('Widersprüchliche Gerätemengen müssen vollständig und ausdrücklich geklärt werden.')
    dropped_evidence=set()
    dropped_facts=set()
    retained_facts=set()
    decisions=[]
    for question in required:
        if question['kind']=='QUANTITY_SCOPE_UNKNOWN':
            raise ValueError('Bezug der Gerätemengen bleibt UNKNOWN; Geräte- und Systemzuordnung vor der Übernahme klären.')
        answer=by_id[question['id']]
        if set(answer)-{'question_id','selected_evidence_id','override_confirmed','included_member_ids'} or answer.get('override_confirmed') is not True:
            raise ValueError('Abweichende Gerätemengen brauchen eine ausdrückliche quellengebundene Entscheidung.')
        chosen=next((row for row in question['choices'] if row['id']==answer.get('selected_evidence_id')),None)
        if chosen is None:
            raise ValueError('Gewählte Gerätemenge ist in der aktuellen Quelle nicht belegt.')
        included=answer.get('included_member_ids',[])
        known_members={row['id']:row for row in question['members']}
        if (not isinstance(included,list) or len(included)!=len(set(included))
                or any(member_id not in known_members for member_id in included)):
            raise ValueError('Nicht belegte Auswahl von Listenmitgliedern.')
        if known_members and len(included)!=chosen['quantity']:
            raise ValueError('Gewählte Gerätemenge und bestätigte Listenmitglieder widersprechen sich.')
        for row in question['evidence']:
            if row['basis']=='REVIEWABLE_INVENTORY_MEMBER':
                if row['id'] not in included:
                    dropped_evidence.add(row['id']);dropped_facts.update(row['fact_ids'])
                else:
                    retained_facts.update(row['fact_ids'])
            elif chosen['basis']=='COUNTED_MEMBERS' or row['quantity']!=chosen['quantity']:
                dropped_evidence.add(row['id']);dropped_facts.update(row['fact_ids'])
            else:
                retained_facts.update(row['fact_ids'])
        retained_facts.update(chosen.get('fact_ids',[]))
        decisions.append({'question_id':question['id'],'selected_evidence_id':chosen['id'],
                          'role':question['role'],'quantity':chosen['quantity'],
                          'included_member_ids':included,'override_confirmed':True,
                          'basis':chosen['basis'],'family':question['family'],
                          'source_context':question['scope'],
                          'selected_fact_ids':sorted(set(chosen.get('fact_ids',[])) | {
                              fid for row in question['evidence']
                              if (row['id'] in included if row['basis']=='REVIEWABLE_INVENTORY_MEMBER'
                                  else chosen['basis']!='COUNTED_MEMBERS' and row['quantity']==chosen['quantity'])
                              for fid in row['fact_ids']})})
    dropped_facts-=retained_facts
    effective=[deepcopy(fact) for fact in components if document_fact_identity(fact) not in dropped_facts]
    effective_ids={document_fact_identity(fact) for fact in effective}
    if any(group['parent_fact_id'] not in effective_ids or group['member_fact_id'] not in effective_ids for group in selected.values()):
        raise ValueError('Geräteabdeckung verweist auf einen ausgeschlossenen Mengenbefund.')
    retained_evidence=[row for row in analysis['evidence'] if row['id'] not in dropped_evidence]
    resolved=resolve_quantity_evidence(retained_evidence)
    _mark_category_unknown(resolved,effective,retained_evidence,selected,{g['member_fact_id'] for g in analysis['coverage_groups']})
    if resolved['conflicts'] or any(state['state'] != 'KNOWN' and state['evidence_ids'] and state.get('unknown_reason')!='UNQUANTIFIED_CATEGORY' for state in resolved['roles'].values()):
        raise ValueError('Die gewählten Gerätemengen lassen weiterhin einen Quellenkonflikt oder UNKNOWN offen.')
    return {'quantity_analysis':{**analysis,'roles':resolved['roles']},'quantity_decisions':decisions,
            'effective_components':effective,'superseded_quantity_fact_ids':sorted(dropped_facts), 'coverage_decisions':list(selected.values())}

def _validate_source_device_quantities(devices: dict, evidence: dict, *, complete: bool):
    """Apply reviewed source counts to whole inventory, not each generation profile."""
    findings=[]
    states=(evidence.get('quantity_analysis') or {}).get('roles',{})
    for role,kind in _DOCUMENT_QUANTITY_ROLES.items():
        state=states.get(role,{})
        if state.get('state')!='KNOWN':
            continue
        expected=state['quantity']
        observed=sum(row['quantity'] for row in devices.values() if row['kind']==kind)
        if observed>expected or (complete and observed!=expected):
            findings.append({'code':'SOURCE_DEVICE_QUANTITY_CONFLICT','target_ref':role,
                             'message':f'Quellengebundene Gerätemenge {kind}: {expected} bestätigt, {observed} geplant. Mengenentscheidung und ursprüngliche Gerätebelege gemeinsam erhalten.'})
    return findings


def reviewed_document_evidence(prompt: str, *, include_source: bool = False, expected_project_id: str | None = None):
    """Validate the reviewed source snapshot before ordinary model proposal use.

    The original source, typed facts and review answers share the existing
    document-equipment envelope. This performs no model writes or approvals.
    """
    import hashlib
    import json
    matches = list(re.finditer(r'^- Dokument-Geräte:\s*([^\r\n]+)$', prompt, re.M))
    if not matches:
        return None
    match = matches[-1]
    value = json.loads(match[1])
    if not isinstance(value, dict) or 'facts' not in value:
        return None  # Existing quantity-only review envelopes remain supported.
    source = value.get('source_text')
    if not isinstance(source, str) or not source or len(source) > DOCUMENT_SOURCE_MAX_CHARS:
        raise ValueError('Vollständige Dokumentquelle für die geprüften Befunde fehlt.')
    digest = hashlib.sha256(source.encode('utf-8')).hexdigest()
    if value.get('source_sha256') != digest or value.get('source_chars') != len(source):
        raise ValueError('Geprüfte Dokumentbefunde gehören nicht zu dieser vollständigen Quelle.')
    outside = prompt[:match.start()] + prompt[match.end():]
    facts = value.get('facts')
    technologies = value.get('technologies')
    if not isinstance(facts, list) or not isinstance(technologies, list):
        raise ValueError('Strukturierte Dokumentbefunde sind unvollständig.')
    for item in [*facts, *technologies]:
        if not isinstance(item, dict) or not item.get('source_quote') or item['source_quote'] not in outside:
            raise ValueError('Ein Dokumentbefund ist nicht in der ursprünglichen Auftragsquelle belegt.')
    interpretation = validate_document_interpretation({
        'summary': 'Geprüfte quellengebundene Dokumentbefunde.',
        'components': facts, 'technologies': technologies,
        'proposed_task': 'Quellenbefunde im normalen Modellvorschlag prüfen; offene Zuordnungen und Mengen nicht ergänzen.',
        'assumptions': [], 'open_questions': ['Offene Angaben bleiben vor Modellfreigabe zu klären.'],
    }, source, aggregate=True)
    technology_questions = value.get('technology_conflicts', [])
    technology_answers = value.get('technology_answers', [])
    derived_questions = document_technology_quantity_conflicts(interpretation['technologies'], digest, source)
    from backend.nis.engineering.projects.project_context import normalize_context_project_id, current_project_id
    current_quantity_review = 'quantity_questions' in value or 'quantity_answers' in value
    if current_quantity_review:
        expected_project_id = expected_project_id or current_project_id()
        if (not value.get('project_id') or
                normalize_context_project_id(value['project_id']) != normalize_context_project_id(expected_project_id)):
            raise ValueError('Gerätemengenentscheidungen gehören nicht zum aktuell autorisierten Projekt.')
    if derived_questions and (not expected_project_id or not value.get('project_id')
            or normalize_context_project_id(value.get('project_id')) != normalize_context_project_id(expected_project_id)):
        raise ValueError('Technologieentscheidungen sind nicht an das aktuell autorisierte Projekt gebunden.')
    if value.get('project_id') is not None and expected_project_id and normalize_context_project_id(value['project_id']) != normalize_context_project_id(expected_project_id):
        raise ValueError('Dokumententscheidungen gehören zu einem anderen Projekt.')
    technology_decisions = validate_document_technology_answers(
        interpretation['technologies'], technology_questions, technology_answers, digest, source)
    raw_answers=value.get('answers', [])
    if not isinstance(raw_answers,list): raise ValueError('Ungültige Dokumentantworten.')
    coverage_answers=[answer for answer in raw_answers if isinstance(answer,dict) and answer.get('coverage_group_id') is not None]
    quantity_review = validate_document_quantity_answers(
        source, interpretation['components'], value.get('quantity_questions', []),
        value.get('quantity_answers', []), project_id=value.get('project_id'),
        expected_project_id=expected_project_id, coverage_answers=coverage_answers)
    if not current_quantity_review:
        # Legacy facts retain their ordinary source/instance validation, but
        # cannot silently acquire the newly introduced total-count authority.
        quantity_review['quantity_analysis']['roles'] = {
            role: {**state, 'state': 'UNKNOWN', 'quantity': None,
                   'unknown_reason': 'LEGACY_QUANTITY_REVIEW_REQUIRED'}
            for role, state in quantity_review['quantity_analysis']['roles'].items()}
    assignments = value.get('function_assignments', {})
    function_ids = {document_fact_identity(fact) for fact in interpretation['components'] if fact['kind'] == 'FUNCTION'}
    if (not isinstance(assignments, dict) or any(key not in function_ids or not isinstance(host, str)
            or not host.strip() for key, host in assignments.items())):
        raise ValueError('Unbelegte Funktionszuordnung in den Dokumentbefunden.')
    return {'source': 'reviewed_document', 'source_name': value.get('source_name'),
            'source_sha256': digest, 'source_chars': len(source),
            **({'source_text': source} if include_source else {}),
            'components': interpretation['components'], 'technologies': interpretation['technologies'],
            'questions': value.get('questions', []), 'answers': [a for a in raw_answers if not (isinstance(a,dict) and a.get('coverage_confirmed') and not a.get('coverage_group_id'))],
            'technology_conflicts': derived_questions, 'technology_answers': technology_answers,
            'technology_decisions': technology_decisions,
            **quantity_review,
            'quantity_questions': quantity_review['quantity_analysis']['questions'],
            'quantity_answers': value.get('quantity_answers', []),
            'excluded_questions': value.get('excluded_questions', []), 'function_assignments': assignments,
            'canonical_writes': False, 'approval_required': True}

# Reference design is a separate planning result, never a source interpretation.
ReferenceField = Literal['quantity', 'device_type', 'function_hosts', 'ports',
                         'measurements', 'commands', 'communication']


class _ReferenceModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)


class ReferenceSource(_ReferenceModel):
    id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=180)
    role: Literal['REFERENCE_SUPPLEMENT', 'USER_CLARIFICATION']
    text: str = Field(min_length=1, max_length=DOCUMENT_SOURCE_MAX_CHARS)
    source_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    allowed_fields: list[ReferenceField] = Field(min_length=1, max_length=7)


class ReferenceDesignRequest(_ReferenceModel):
    mode: Literal['EXAMPLE_PROJECT', 'REAL_PROJECT']
    prompt: str = Field(min_length=1, max_length=4 * DOCUMENT_SOURCE_MAX_CHARS + 100_000)
    reference_sources: list[ReferenceSource] = Field(default_factory=list, max_length=16)
    source_request_id: str | None = Field(default=None, min_length=8, max_length=120)


class _ReferenceChoice(_ReferenceModel):
    rationale: str = Field(min_length=1, max_length=2000)
    field_references: dict[ReferenceField, list[str]] = Field(default_factory=dict)


class ReferenceDevice(_ReferenceChoice):
    id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=120)
    kind: Literal['CONTROLLER', 'GATEWAY', 'SENSOR', 'ACTUATOR', 'PHYSICAL_CONTEXT']
    context_kind: Literal['PASSIVE', 'ASSEMBLY', 'SOFTWARE_SERVICE'] | None = None
    quantity: int = Field(strict=True, ge=1, le=1000)
    source_fact_ids: list[str] = Field(min_length=1, max_length=1000)
    source_member_bindings: dict[str, str] = Field(default_factory=dict)
    owner_device_id: str | None = None
    purpose: str | None = Field(default=None, min_length=1, max_length=500)
    contained_device_ids: list[str] = Field(default_factory=list, max_length=1000)


class ReferenceFunction(_ReferenceChoice):
    source_fact_id: str
    realization: Literal['ATOMIC', 'COMPOSITE']
    executor_device_ids: list[str] = Field(default_factory=list, max_length=1000)
    realized_by_fact_ids: list[str] = Field(default_factory=list, max_length=1000)


class ReferencePort(_ReferenceChoice):
    id: str = Field(min_length=1, max_length=120)
    device_id: str
    technology: str = Field(min_length=1, max_length=80)
    role: Literal['LOCAL', 'BACKBONE']
    network_scope: str = Field(min_length=1, max_length=120)
    parameters: dict = Field(default_factory=dict)


class ReferenceMeasurement(_ReferenceChoice):
    device_id: str
    measurement_id: str = Field(min_length=1, max_length=80)


class ReferenceWireDefinition(_ReferenceModel):
    length_bits: int = Field(strict=True, ge=1, le=524288)
    data_type: Literal['unsigned', 'signed', 'float', 'double', 'float32', 'float64']
    unit: str = Field(min_length=1, max_length=40)
    factor: float
    offset_value: float = 0
    min_value: float | None = None
    max_value: float | None = None
    byte_order: Literal['little_endian', 'big_endian'] = 'little_endian'
    semantic: dict
    data: dict


class ReferenceCommand(_ReferenceChoice):
    device_id: str
    definition: ReferenceWireDefinition


class ReferenceCommunication(_ReferenceChoice):
    id: str = Field(min_length=1, max_length=120)
    producer_device_id: str
    # Internal origin selector; null is explicitly unresolved, never approval.
    value_origin_ref: str | None = Field(default=None, min_length=1, max_length=160)
    consumer_device_ids: list[str] = Field(min_length=1, max_length=1000)
    producer_fact_id: str | None = None
    consumer_fact_ids: list[str] = Field(default_factory=list, max_length=1000)
    source_port_id: str
    consumer_port_ids: list[str] = Field(min_length=1, max_length=1000)
    scope: Literal['LOCAL_IO', 'DEVICE_IO', 'FUNCTION_OUTPUT']
    role: Literal['MEASUREMENT', 'COMMAND', 'FEEDBACK', 'STATUS', 'FUNCTION_OUTPUT'] | None = None
    signal_name: str = Field(min_length=1, max_length=120)
    encoding: ReferenceWireDefinition
    transmission_mode: Literal['CYCLIC', 'EVENT', 'ON_REQUEST', 'MIXED']
    cycle_ms: float | None = Field(default=None, gt=0)
    min_interval_ms: float | None = Field(default=None, gt=0)
    trigger: Literal['on_change', 'explicit'] | None = None
    trigger_description: str | None = Field(default=None, min_length=1, max_length=500)
    release_times_ms: list[float] | None = Field(default=None, max_length=10000)
    request_source: Literal['bus_message', 'external_application'] | None = None
    request_communication_id: str | None = None
    response_processing_ms: float | None = Field(default=None, ge=0)
    request_times_ms: list[float] | None = Field(default=None, max_length=10000)


class ReferenceFinding(_ReferenceModel):
    code: str = Field(min_length=1, max_length=120)
    target_ref: str = Field(min_length=1, max_length=2000)
    message: str = Field(min_length=1, max_length=2000)


class ReferenceFunctionalDependency(_ReferenceChoice):
    id: str = Field(min_length=1, max_length=120)
    producer_fact_id: str
    consumer_fact_ids: list[str] = Field(min_length=1, max_length=1000)
    executor_device_id: str
    signal_name: str = Field(min_length=1, max_length=120)
    encoding: ReferenceWireDefinition


class ReferenceDesignProposal(_ReferenceModel):
    devices: list[ReferenceDevice] = Field(default_factory=list, max_length=2000)
    functions: list[ReferenceFunction] = Field(default_factory=list, max_length=4000)
    ports: list[ReferencePort] = Field(default_factory=list, max_length=10000)
    measurements: list[ReferenceMeasurement] = Field(default_factory=list, max_length=2000)
    commands: list[ReferenceCommand] = Field(default_factory=list, max_length=2000)
    communication: list[ReferenceCommunication] = Field(default_factory=list, max_length=10000)
    functional_dependencies: list[ReferenceFunctionalDependency] = Field(default_factory=list, max_length=10000)
    unresolved: list[ReferenceFinding] = Field(default_factory=list, max_length=4000)


def reference_design_schema(prepared: dict | None = None) -> dict:
    """Expose the complete reference contract, including server-enforced bounds."""
    schema = ReferenceDesignProposal.model_json_schema()
    if prepared is not None:
        schema['$defs']['ReferenceMeasurement']['properties']['measurement_id']['enum'] = [
            item['id'] for item in prepared['catalog']['measurements']]
        schema['$defs']['ReferenceDevice']['properties']['source_fact_ids']['items']['enum'] = list(prepared['facts'])
        schema['$defs']['ReferenceFunction']['properties']['source_fact_id']['enum'] = [
            key for key, fact in prepared['facts'].items() if fact['kind'] == 'FUNCTION']
        schema['$defs']['ReferencePort']['properties']['technology']['enum'] = prepared['catalog']['technology_ids']
    return schema


def reference_model_output_schema(prepared: dict | None = None) -> dict:
    """Avoid expanding large finite repetitions in the local GBNF decoder.

    Only the decoder omits positive array/string upper bounds. The public
    schema and ReferenceDesignProposal validation retain every bound; each
    response must still pass them before review or any model application.
    Required fields, minimums, enums, numeric constraints and closed objects
    remain in the decoder. Zero bounds continue to mean an empty value.
    """
    from copy import deepcopy

    def project(value):
        result = deepcopy(value)
        if not isinstance(result, dict):
            return result
        for key in ('maxItems', 'maxLength'):
            if isinstance(result.get(key), int) and result[key] > 0:
                result.pop(key)
        # Schema maps contain arbitrary property/definition names. Literal
        # defaults, enums and custom annotations must not be interpreted as
        # schema keywords just because they contain a key called maxLength.
        for key in ('properties', 'patternProperties', '$defs', 'definitions', 'dependentSchemas'):
            if isinstance(result.get(key), dict):
                result[key] = {name: project(child) for name, child in result[key].items()}
        for key in ('items', 'additionalProperties', 'unevaluatedProperties', 'contains',
                    'propertyNames', 'if', 'then', 'else', 'not', 'additionalItems', 'unevaluatedItems'):
            if isinstance(result.get(key), (dict, bool)):
                result[key] = project(result[key])
        for key in ('allOf', 'anyOf', 'oneOf', 'prefixItems', 'items'):
            if isinstance(result.get(key), list):
                result[key] = [project(child) for child in result[key]]
        return result

    return project(reference_design_schema(prepared))


def _reference_digest(value) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


# Semantic reference-planning contract, independent of application or UI version.
REFERENCE_PLANNING_CONTRACT_REVISION = 'value-origin-message-keys-v3'


def prepare_reference_design(arguments: dict) -> dict:
    """Validate full primary evidence and field-scoped supplements without writes."""
    import hashlib
    from copy import deepcopy
    from backend.nis.agent.context.limits import MAX_REQUIREMENT_LENGTH
    from backend.nis.agent.tools.wizard_generation import reference_design_catalog
    from backend.nis.engineering.projects.project_context import current_project_id
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    request = ReferenceDesignRequest.model_validate(arguments)
    if len(request.prompt) > MAX_REQUIREMENT_LENGTH:
        raise ValueError('Der vollständige Referenzauftrag überschreitet die Auftragsgrenze.')
    if sum(len(source.text) for source in request.reference_sources) > MAX_REQUIREMENT_LENGTH:
        raise ValueError('Die vollständigen Referenzquellen überschreiten die Auftragsgrenze.')
    project_id = current_project_id()
    evidence = reviewed_document_evidence(request.prompt, include_source=True, expected_project_id=project_id)
    if evidence is None:
        raise ValueError('Eine vollständig geprüfte unveränderte Dokumentquelle ist erforderlich.')
    references = {}
    for source in request.reference_sources:
        if not source.id.strip() or not source.name.strip() or source.id in references:
            raise ValueError('Referenzquellen benötigen eindeutige nichtleere Identitäten.')
        if hashlib.sha256(source.text.encode('utf-8')).hexdigest() != source.source_sha256:
            raise ValueError(f'Referenzquelle {source.id}: vollständiger Quellentext und SHA stimmen nicht überein.')
        if len(set(source.allowed_fields)) != len(source.allowed_fields):
            raise ValueError(f'Referenzquelle {source.id}: doppelte Feldfreigabe.')
        references[source.id] = source.model_dump(mode='json')
    planning_components = evidence.get('effective_components', evidence['components'])
    fact_id_map = {'F' + hashlib.sha256(document_fact_identity(fact).encode('utf-8')).hexdigest()[:12]:
                   document_fact_identity(fact) for fact in planning_components}
    facts = {'F' + hashlib.sha256(document_fact_identity(fact).encode('utf-8')).hexdigest()[:12]:
             fact for fact in planning_components}
    if len(facts) != len(planning_components):
        raise ValueError('Die ursprünglichen Quellenbefunde besitzen doppelte Identitäten.')
    payload = request.model_dump(mode='json')
    catalog = reference_design_catalog(request.prompt)
    if not isinstance(catalog, dict) or not catalog.get('measurements'):
        raise ValueError('Der vorhandene Messgrößenkatalog ist nicht verfügbar.')
    _reference_unique(catalog['measurements'], 'id', 'Messgrößenkatalog')
    catalog.update(DEFAULT_TECHNOLOGY_REGISTRY.catalog_binding())
    catalog['reference_planning_contract_revision'] = REFERENCE_PLANNING_CONTRACT_REVISION
    catalog['source_technology_decisions'] = deepcopy(evidence['technology_decisions'])
    catalog['source_quantity_decisions'] = deepcopy(evidence['quantity_decisions'])
    reverse_fact_ids = {original: key for key, original in fact_id_map.items()}
    catalog['source_coverage_decisions'] = [{**deepcopy(group), 'parent_fact_ref': reverse_fact_ids[group['parent_fact_id']], 'member_fact_ref': reverse_fact_ids[group['member_fact_id']]} for group in evidence['coverage_decisions']]
    catalog_digest = _reference_digest(catalog)
    return {'request': payload, 'project_id': project_id,
            'request_sha256': _reference_digest({'project_id': project_id, 'request': payload, 'catalog': catalog_digest}),
            'catalog': catalog, 'catalog_sha256': catalog_digest,
            'source_sha256': evidence['source_sha256'], 'source_evidence': evidence,
            'facts': facts, 'fact_id_map': fact_id_map, 'reference_sources': references,
            'canonical_writes': False, 'approval_required': True}


def _reference_unique(items: list[dict], field: str, label: str) -> dict:
    result = {}
    for item in items:
        key = item[field]
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f'{label}: doppelte oder leere Identität {key!r}.')
        result[key] = item
    return result


def _reference_preserves_fields(previous, candidate, *, field='') -> bool:
    """Retain explicit values, including complete raw-code vocabularies."""
    if isinstance(previous, dict):
        if not isinstance(candidate, dict):
            return False
        if field in {'enum_values', 'reserved_values', 'invalid_values'}:
            return previous == candidate
        return all(key in candidate and _reference_preserves_fields(value, candidate[key], field=key)
                   for key, value in previous.items())
    return previous == candidate


def _reference_wire_compatible(expected: dict, candidate: dict) -> bool:
    """Compare physical and raw encodings, independent of display labels."""
    defaults = {'offset_value': 0, 'byte_order': 'little_endian'}
    for key in ('length_bits', 'data_type', 'unit', 'factor', 'offset_value', 'min_value', 'max_value', 'byte_order'):
        if key in expected or key in defaults:
            if expected.get(key, defaults.get(key)) != candidate.get(key, defaults.get(key)):
                return False
    semantic = expected.get('semantic', {})
    if any(candidate.get('semantic', {}).get(key) != value for key, value in semantic.items() if key != 'meaning'):
        return False
    return _reference_preserves_fields(expected.get('data', {}), candidate.get('data', {}), field='data')


def _reference_acyclic(graph: dict[str, list[str]], label: str) -> None:
    from collections import deque
    incoming = {key: 0 for key in graph}
    for children in graph.values():
        for child in children:
            incoming[child] = incoming.get(child, 0) + 1
    ready = deque(key for key, count in incoming.items() if count == 0)
    visited = 0
    while ready:
        key = ready.popleft()
        visited += 1
        for child in graph.get(key, []):
            incoming[child] -= 1
            if incoming[child] == 0:
                ready.append(child)
    if visited != len(incoming):
        raise ValueError(f'{label}: zyklische Zuordnung.')


REFERENCE_WIRE_DISCRETE_SEMANTICS = frozenset({'STATE', 'ENUM', 'BOOLEAN', 'FLAG'})
REFERENCE_WIRE_SEMANTICS = REFERENCE_WIRE_DISCRETE_SEMANTICS | frozenset({'NUMERIC', 'COUNTER', 'RAW', 'STRING', 'BYTE_ARRAY'})


def _validate_reference_wire(definition: dict) -> None:
    """Reuse canonical signal checks; never reinterpret physical/raw values."""
    from backend.nis.engineering.signals.signal_integrity import integrity_checks
    from backend.nis.engineering.signals.signal_audit import required_signal_bits
    import math
    if definition['factor'] <= 0:
        raise ValueError('Referenzkodierung: Faktor muss positiv sein.')
    semantic = definition['semantic'].get('semantic_type')
    meaning = definition['semantic'].get('meaning')
    if (not isinstance(meaning, str) or not meaning.strip() or len(meaning) > 2000
            or not isinstance(semantic, str) or semantic not in REFERENCE_WIRE_SEMANTICS):
        raise ValueError('Referenzkodierung: explizite Signalbedeutung und bekannte Semantik fehlen.')
    if not definition['unit'].strip():
        raise ValueError('Referenzkodierung: Einheit fehlt.')
    for field, kind in [('enum_values', dict), ('reserved_values', list), ('invalid_values', list)]:
        if field in definition['data'] and not isinstance(definition['data'][field], kind):
            raise ValueError('Referenzkodierung: Value-Domain besitzt eine ungültige Struktur.')
    errors = integrity_checks(definition)
    if errors:
        raise ValueError('Referenzkodierung: ' + '; '.join(item['code'] for item in errors))
    bits = definition['length_bits']
    if semantic == 'NUMERIC':
        lo, hi = definition.get('min_value'), definition.get('max_value')
        if lo is None or hi is None or lo >= hi:
            raise ValueError('Referenzkodierung: vollständiger physikalischer Wertebereich fehlt.')
        if definition['data_type'] in {'float', 'float32', 'double', 'float64'}:
            expected = 64 if definition['data_type'] in {'double', 'float64'} else 32
            if bits != expected:
                raise ValueError('Referenzkodierung: Gleitkommaformat und Bitlänge widersprechen sich.')
        else:
            required = required_signal_bits(definition)
            # required_signal_bits owns scaling/offset and raw-width reasoning.
            if required is None or required > bits or bits > 64:
                raise ValueError('Referenzkodierung: Wertebereich passt nicht in die Rohkodierung.')
            for value in (lo, hi):
                raw = (value - definition['offset_value']) / definition['factor']
                lower = -(2 ** (bits - 1)) if definition['data_type'] == 'signed' else 0
                upper = 2 ** (bits - (1 if definition['data_type'] == 'signed' else 0)) - 1
                if not math.isfinite(raw) or not lower <= raw <= upper:
                    raise ValueError('Referenzkodierung: Rohwerte außerhalb des Datentyps.')
    elif semantic in REFERENCE_WIRE_DISCRETE_SEMANTICS:
        if not definition['data'].get('enum_values') or bits > 64:
            raise ValueError('Referenzkodierung: diskrete Value-Domain fehlt.')



def validate_reference_communication_binding(item: dict, devices: dict, measurements: list, commands: list, catalog: dict) -> None:
    """Apply the final selected measurement/command encoding contract per page."""
    producer = devices[item['producer_device_id']]
    consumers = item['consumer_device_ids']
    aliases = catalog.get('name_aliases', {})
    def name_identity(name):
        return aliases.get(name, name.casefold())
    role = item['role'] or ('MEASUREMENT' if producer['kind'] == 'SENSOR' else
        'FEEDBACK' if producer['kind'] == 'ACTUATOR' else
        'COMMAND' if all(devices[key]['kind'] == 'ACTUATOR' for key in consumers) else 'FUNCTION_OUTPUT')
    wire = item['encoding']
    if role == 'COMMAND':
        actuators = [devices[key] for key in consumers if devices[key]['kind'] == 'ACTUATOR']
        if not actuators:
            raise ValueError(f"Kommunikation {item['id']}, Sender {item['producer_device_id']}: Stellbefehl benötigt einen tatsächlichen Aktorempfänger.")
        for actuator in actuators:
            command = next((row['definition'] for row in commands if row['device_id'] == actuator['id']), None)
            if command is None:
                command = next((definition for name, definition in catalog.get('confirmed_commands', {}).items()
                                if name_identity(name) == name_identity(actuator['name'])), None)
            if command is None or not _reference_wire_compatible(command, wire):
                raise ValueError(f"Kommunikation {item['id']}, Sender {item['producer_device_id']}: Kommunikationskodierung passt nicht zur Stellgröße des Aktorempfängers {actuator['id']}.")
    if role == 'MEASUREMENT':
        if producer['kind'] != 'SENSOR':
            raise ValueError(f"Kommunikation {item['id']}, Sender {item['producer_device_id']}: Messdaten benötigen einen tatsächlichen Sensorproduzenten.")
        measurement = next((row['measurement_id'] for row in measurements if row['device_id'] == producer['id']), None)
        if measurement is None:
            measurement = next((choice for name, choice in catalog.get('confirmed_measurements', {}).items()
                                if name_identity(name) == name_identity(producer['name'])), None)
        measurement_profile = next((row for row in catalog['measurements'] if row['id'] == measurement), None)
        expected_semantics = ({measurement_profile['semanticType']} if measurement_profile and 'semanticType' in measurement_profile else
                              {'STATE', 'ENUM', 'BOOLEAN', 'FLAG'} if measurement_profile and measurement_profile['unit'] in {'code', 'state'} else {'NUMERIC'})
        if (measurement_profile is None or measurement_profile['unit'] != wire['unit']
                or wire['semantic']['semantic_type'] not in expected_semantics
                or ('payloadBytes' in measurement_profile and measurement_profile['payloadBytes'] * 8 != wire['length_bits'])):
            raise ValueError(f"Kommunikation {item['id']}, Sender {item['producer_device_id']}: Kommunikationskodierung passt nicht zur gewählten Messgröße {measurement or 'unbekannt'}.")


def reference_primary_measurement_origin(producer_id: str, devices: dict, measurements: list, catalog: dict, *, project_id: str, source_sha256: str, request_sha256: str) -> str | None:
    """Derive a stable producer/profile selector; never infer origin from a role."""
    producer = devices.get(producer_id)
    if not producer or producer.get('kind') != 'SENSOR':
        return None
    matches = [row for row in measurements if row.get('device_id') == producer_id]
    if len(matches) > 1:
        raise ValueError('Messauswahl des Senders ist nicht eindeutig.')
    aliases = catalog.get('name_aliases', {})
    def identity(name):
        return aliases.get(name, name.casefold())
    measurement_id = matches[0]['measurement_id'] if matches else next(
        (choice for name, choice in catalog.get('confirmed_measurements', {}).items()
         if identity(name) == identity(producer['name'])), None)
    profiles = [row for row in catalog['measurements'] if row['id'] == measurement_id]
    if len(profiles) > 1:
        raise ValueError('Messprofilidentität ist nicht eindeutig.')
    if not profiles:
        return None
    return 'measurement:' + _reference_digest({'producer_device_id': producer_id,
        'measurement_id': measurement_id, 'measurement_profile': profiles[0],
        'project_id': project_id, 'source_sha256': source_sha256, 'request_sha256': request_sha256})


def validate_reference_primary_value_origin(item: dict, devices: dict, measurements: list, commands: list,
                                            catalog: dict, *, project_id: str, source_sha256: str, request_sha256: str) -> bool:
    """Check an explicit existing primary origin using the ordinary final wire predicate.

    False means unknown; it is never evidence for accepting a second channel.
    Additional user-reviewed channels require the still-unimplemented receipt path.
    """
    from copy import deepcopy
    selected = item.get('value_origin_ref')
    if selected is None:
        return False
    expected = reference_primary_measurement_origin(item['producer_device_id'], devices, measurements,
        catalog, project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
    if expected is None or selected != expected:
        raise ValueError('Kommunikationswertherkunft ist nicht an die aktuelle Messentscheidung gebunden.')
    if item.get('role') not in (None, 'MEASUREMENT'):
        raise ValueError('Die gewählte Messherkunft benötigt eine ausdrückliche Korrektur der Kommunikationsrolle.')
    checked = deepcopy(item)
    checked['role'] = 'MEASUREMENT'
    validate_reference_communication_binding(checked, devices, measurements, commands, catalog)
    return True


def reference_existing_nonmeasurement_origins(producer_id, devices, commands, dependencies, catalog, *, project_id, source_sha256, request_sha256):
    """Offer existing actuator-command and function-output identities, never defaults."""
    if producer_id not in devices:
        raise ValueError('Wertherkunft benötigt einen vorhandenen Sender.')
    choices = {}
    aliases = catalog.get('name_aliases', {})
    def identity(name):
        return aliases.get(name, name.casefold())
    for device_id, device in devices.items():
        if device.get('kind') != 'ACTUATOR' or device.get('owner_device_id') != producer_id:
            continue  # Other routes need their own explicit, reviewed relationship.
        matches = [row['definition'] for row in commands if row.get('device_id') == device_id]
        if len(matches) > 1:
            raise ValueError('Stellgrößenauswahl ist nicht eindeutig.')
        definition = matches[0] if matches else next((value for name, value in catalog.get('confirmed_commands', {}).items()
            if identity(name) == identity(device['name'])), None)
        if definition is not None:
            payload = {'kind':'COMMAND','project_id':project_id,'source_sha256':source_sha256,
                       'request_sha256':request_sha256,'producer_id':producer_id,'target_id':device_id,'definition':definition}
            choices['command:' + _reference_digest(payload)] = {'kind':'COMMAND','target_id':device_id,'definition':definition}
    for dependency in dependencies:
        if dependency.get('executor_device_id') != producer_id:
            continue
        payload = {'kind':'FUNCTION_OUTPUT','project_id':project_id,'source_sha256':source_sha256,
                   'request_sha256':request_sha256,'producer_id':producer_id,'dependency':dependency}
        choices['function:' + _reference_digest(payload)] = {'kind':'FUNCTION_OUTPUT','dependency':dependency}
    return choices


def validate_reference_value_origin(item, devices, measurements, commands, dependencies, catalog, *, project_id, source_sha256, request_sha256):
    """Validate chosen value origin independently of role; None remains UNKNOWN."""
    from copy import deepcopy
    selected = item.get('value_origin_ref')
    if selected is None:
        return False
    if selected.startswith('measurement:'):
        return validate_reference_primary_value_origin(item, devices, measurements, commands, catalog,
            project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
    choices = reference_existing_nonmeasurement_origins(item['producer_device_id'], devices, commands, dependencies,
        catalog, project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
    chosen = choices.get(selected)
    if not chosen:
        raise ValueError('Wertherkunft ist kein aktueller kanonischer Wertebezug.')
    if item.get('role') != chosen['kind']:
        raise ValueError('Wertherkunft widerspricht der angegebenen Kommunikationsrolle.')
    if chosen['kind'] == 'COMMAND':
        if chosen['target_id'] not in item['consumer_device_ids']:
            raise ValueError('Stellwertherkunft benötigt ihren tatsächlichen Aktorempfänger.')
        checked = deepcopy(item); checked['role'] = 'COMMAND'
        validate_reference_communication_binding(checked, devices, measurements, commands, catalog)
    else:
        dependency = chosen['dependency']
        if (item.get('producer_fact_id') != dependency['producer_fact_id']
                or set(item.get('consumer_fact_ids', [])) != set(dependency['consumer_fact_ids'])
                or not _reference_wire_compatible(dependency['encoding'], item['encoding'])):
            raise ValueError('Funktionsoutput benötigt dieselbe belegte Funktions- und Wiredefinition.')
    return True


def reference_unambiguous_existing_origin(item, devices, measurements, commands, dependencies, catalog, *, project_id, source_sha256, request_sha256):
    """Bind a unique existing compatible value definition; never infer status."""
    from copy import deepcopy
    if item.get('value_origin_ref') is not None:
        return None
    if item.get('role') == 'MEASUREMENT':
        origin = reference_primary_measurement_origin(item['producer_device_id'], devices, measurements, catalog,
            project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
        if origin is None:
            return None
        candidate = deepcopy(item); candidate['value_origin_ref'] = origin
        try:
            validate_reference_primary_value_origin(candidate, devices, measurements, commands, catalog,
                project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
        except (ValueError, KeyError, TypeError):
            return None
        return origin
    if item.get('role') not in {'COMMAND','FUNCTION_OUTPUT'}:
        return None
    options = reference_existing_nonmeasurement_origins(item['producer_device_id'], devices, commands, dependencies,
        catalog, project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
    matches = []
    for key, choice in options.items():
        if choice['kind'] != item['role']:
            continue
        candidate = deepcopy(item); candidate['value_origin_ref'] = key
        try:
            validate_reference_value_origin(candidate, devices, measurements, commands, dependencies, catalog,
                project_id=project_id, source_sha256=source_sha256, request_sha256=request_sha256)
        except (ValueError, KeyError, TypeError):
            continue
        matches.append(key)
    return matches[0] if len(matches) == 1 else None


def validate_reference_communication_endpoints(item: dict, devices: dict, ports: dict) -> None:
    """Share the exact final LOCAL_IO owner and physical port checks."""
    consumers = item['consumer_device_ids']
    if any(key not in devices for key in [item['producer_device_id'], *consumers]):
        raise ValueError('Referenzkommunikation benötigt tatsächlich vorhandene Geräteidentitäten.')
    if item['scope'] == 'LOCAL_IO':
        owners = {key if devices[key]['kind'] in {'CONTROLLER', 'GATEWAY'} else devices[key]['owner_device_id']
                  for key in [item['producer_device_id'], *consumers]}
        if None in owners or len(owners) != 1:
            raise ValueError('Lokale Kommunikation darf ihre bestätigte Gerätezuordnung nicht verlassen.')
    if item['source_port_id'] not in ports or ports[item['source_port_id']]['device_id'] != item['producer_device_id']:
        raise ValueError('Kommunikation benötigt den tatsächlichen Senderanschluss.')
    if len(item['consumer_port_ids']) != len(consumers) or len(set(item['consumer_port_ids'])) != len(consumers):
        raise ValueError('Kommunikation benötigt je Empfänger einen eindeutigen Anschluss.')
    for consumer, port_id in zip(consumers, item['consumer_port_ids']):
        if port_id not in ports or ports[port_id]['device_id'] != consumer:
            raise ValueError('Kommunikation benötigt den tatsächlichen Empfängeranschluss.')


def validate_reference_communication_request(item: dict, communication: list[dict], *, allow_pending=False) -> None:
    """Use the same actual request relationship before checkpoint and final approval."""
    if item['transmission_mode'] != 'ON_REQUEST' or item['request_source'] != 'bus_message':
        return
    request = next((row for row in communication if row['id'] == item['request_communication_id']), None)
    if request is None and allow_pending:
        return  # A partial page is not a complete relationship or approval proof.
    if (request is None or request['id'] == item['id']
            or item['producer_device_id'] not in request['consumer_device_ids']
            or request['producer_device_id'] not in item['consumer_device_ids']):
        raise ValueError('Busantwort benötigt die zugehörige tatsächliche Anfrage im selben Kommunikationsmodell.')


def validate_reference_communication_release(item: dict) -> None:
    """Use the existing scalar release rules at stage and final admission."""
    if item['transmission_mode'] in {'CYCLIC', 'MIXED'} and item['cycle_ms'] is None:
        raise ValueError('Zyklischer Referenzverkehr benötigt einen expliziten Zyklus.')
    if item['transmission_mode'] == 'CYCLIC' and item['trigger']:
        raise ValueError('Ereignisanteil benötigt einen entsprechenden Übertragungsmodus.')
    if item['transmission_mode'] != 'CYCLIC' and (not item['trigger'] or not item['trigger'].strip() or item['min_interval_ms'] is None):
        if item['transmission_mode'] != 'ON_REQUEST':
            raise ValueError('Ereignisverkehr benötigt Auslöser und Mindestabstand; kein erfundener periodischer Ersatz.')
    from backend.nis.engineering.capacity.transmission import profile as transmission_profile
    release = transmission_profile(reference_transmission_contract(item), item['cycle_ms'])
    if release['errors']:
        raise ValueError('Referenz-Sendeverhalten: ' + '; '.join(release['errors']))


def reference_transmission_contract(item: dict, *, message_refs: dict | None = None) -> dict:
    """Project authored scenario release fields into the existing native model."""
    contract = {'mode': item['transmission_mode']}
    for source, target in [('cycle_ms', 'period_ms'), ('min_interval_ms', 'minimum_interval_ms'),
                           ('trigger', 'trigger'), ('trigger_description', 'trigger_description'),
                           ('release_times_ms', 'release_times_ms'), ('request_source', 'request_source'),
                           ('response_processing_ms', 'response_processing_ms'), ('request_times_ms', 'request_times_ms')]:
        if item.get(source) is not None:
            contract[target] = item[source]
    if item.get('request_communication_id'):
        identifier = item['request_communication_id']
        contract['request_message_ref'] = (message_refs or {}).get(identifier, identifier)
    return contract


def _reconcile_reference_primary_findings(value, prepared, devices, ports):
    """Refresh only derived primary findings using the same actual wire/port rules."""
    findings = value['unresolved']
    for device_id, device in devices.items():
        if device.get('kind') != 'SENSOR':
            continue
        origin = reference_primary_measurement_origin(device_id, devices, value['measurements'], prepared['catalog'],
            project_id=prepared['project_id'], source_sha256=prepared['source_sha256'], request_sha256=prepared['request_sha256'])
        if origin is None:
            continue  # Do not silently remove an existing open finding.
        matches = [row for row in value['communication']
                   if row.get('producer_device_id') == device_id and row.get('value_origin_ref') == origin]
        if matches:
            for row in matches:
                _validate_reference_wire(row['encoding'])
                validate_reference_communication_endpoints(row, devices, ports)
                validate_reference_communication_release(row)
                validate_reference_primary_value_origin(row, devices, value['measurements'], value['commands'], prepared['catalog'],
                    project_id=prepared['project_id'], source_sha256=prepared['source_sha256'], request_sha256=prepared['request_sha256'])
            findings[:] = [row for row in findings if not (row.get('code') == 'REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED'
                                                            and row.get('target_ref') == device_id)]
        elif not any(row.get('code') == 'REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED' and row.get('target_ref') == device_id for row in findings):
            findings.append({'code':'REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED','target_ref':device_id,
                'message':'Die ausgewählte primäre Messgröße benötigt eine eigene geprüfte Kommunikationsentscheidung.'})


def reference_value_origin_review(prepared, proposal, decisions, review_sources, binding):
    """Normalize explicit human choices; caller owns authenticated project transaction."""
    import hashlib
    from copy import deepcopy
    from backend.nis.agent.context.limits import MAX_REQUIREMENT_LENGTH
    if binding != prepared.get('value_origin_binding') or any(binding.get(key) != prepared.get(key) for key in ('project_id','source_sha256','request_sha256')):
        raise ValueError('Herkunftsprüfung gehört nicht zur aktuellen Projekt- und Quellrevision.')
    if not binding.get('design_id') or not isinstance(binding.get('revision'), int) or binding['revision'] < 1:
        raise ValueError('Herkunftsprüfung benötigt einen aktuellen Referenzentwurf.')
    if _reference_digest(proposal) != binding.get('proposal_sha256'):
        raise ValueError('Herkunftsprüfung gehört zu einem anderen Referenzvorschlag.')
    if not isinstance(review_sources, list) or not isinstance(decisions, list):
        raise ValueError('Herkunftsprüfung benötigt strukturierte Auswahl und Belege.')
    sources = deepcopy(prepared['reference_sources'])
    new_sources = []
    for raw in review_sources:
        source = ReferenceSource.model_validate(raw)
        if (source.role != 'USER_CLARIFICATION' or source.allowed_fields != ['communication']
                or source.id in sources or not source.id.strip() or not source.name.strip()
                or hashlib.sha256(source.text.encode('utf-8')).hexdigest() != source.source_sha256):
            raise ValueError('Zusatzkanal benötigt eine eindeutige aktuelle Nutzerquelle für Kommunikation.')
        sources[source.id] = source.model_dump(mode='json')
        new_sources.append(source.model_dump(mode='json'))
    if sum(len(row['text']) for row in new_sources) > MAX_REQUIREMENT_LENGTH:
        raise ValueError('Die zusätzlichen Reviewquellen überschreiten die Quellenbegrenzung.')
    value = ReferenceDesignProposal.model_validate(proposal).model_dump(mode='json')
    devices = _reference_unique(value['devices'], 'id', 'Teilnehmer')
    rows = _reference_unique(value['communication'], 'id', 'Kommunikation')
    # Re-derive existing deterministic origins before any review receipt is
    # hashed. The immutable input/proposal binding was checked above.
    for row in rows.values():
        if row.get('value_origin_ref') is None:
            row['value_origin_ref'] = reference_unambiguous_existing_origin(row, devices, value['measurements'],
                value['commands'], value['functional_dependencies'], prepared['catalog'],
                project_id=binding['project_id'], source_sha256=binding['source_sha256'], request_sha256=binding['request_sha256'])
    seen, entries, discarded = set(), [], set()
    for decision in decisions:
        if not isinstance(decision, dict) or set(decision) - {'communication_id','action','reference_source_id','source_quote'}:
            raise ValueError('Ungültige Wertherkunftsentscheidung.')
        identity, action = decision.get('communication_id'), decision.get('action')
        if identity not in rows or identity in seen:
            raise ValueError('Wertherkunft benötigt genau eine vorhandene Kommunikationsidentität.')
        seen.add(identity)
        row = rows[identity]
        if action == 'DISCARD':
            if (row.get('value_origin_ref') is not None or row.get('producer_fact_id') or row.get('consumer_fact_ids')
                    or row.get('field_references', {}).get('communication')
                    or row.get('role') == 'MEASUREMENT'
                    or (row.get('role') is None and devices[row['producer_device_id']]['kind'] == 'SENSOR')
                    or any(other.get('request_communication_id') == identity for other in value['communication'])):
                raise ValueError('Belegte oder für andere Kommunikationswerte benötigte Nachricht darf nicht verworfen werden.')
            if decision.get('reference_source_id') is not None or decision.get('source_quote') is not None:
                raise ValueError('Verwerfen benötigt keine fremde Quellenentscheidung.')
            discarded.add(identity)
            entries.append({'communication_id':identity, 'action':action, 'row_sha256':_reference_digest(row)})
            continue
        if action == 'PRIMARY_MEASUREMENT':
            if decision.get('reference_source_id') is not None or decision.get('source_quote') is not None:
                raise ValueError('Primärmessung verwendet ihre bestehende Messentscheidung.')
            origin = reference_primary_measurement_origin(row['producer_device_id'], devices, value['measurements'],
                prepared['catalog'], project_id=binding['project_id'], source_sha256=binding['source_sha256'], request_sha256=binding['request_sha256'])
            if origin is None:
                raise ValueError('Für diesen Sender ist keine eindeutige Primärmessung vorhanden.')
            old_role = row.get('role')
            row['role'], row['value_origin_ref'] = 'MEASUREMENT', origin
            validate_reference_primary_value_origin(row, devices, value['measurements'], value['commands'], prepared['catalog'],
                project_id=binding['project_id'], source_sha256=binding['source_sha256'], request_sha256=binding['request_sha256'])
            entries.append({'communication_id':identity, 'action':action, 'previous_role':old_role,
                            'origin_ref':origin, 'row_sha256':_reference_digest(row)})
            continue
        if action != 'CONFIRM_ADDITIONAL':
            raise ValueError('Unbekannte Wertherkunftsentscheidung.')
        source = sources.get(decision.get('reference_source_id'))
        quote = decision.get('source_quote')
        if (not source or source.get('role') != 'USER_CLARIFICATION' or 'communication' not in source.get('allowed_fields', [])
                or not isinstance(quote, str) or not quote.strip() or quote not in source['text']):
            raise ValueError('Zusätzlicher Wertekanal benötigt ein wörtliches Zitat einer konkreten Nutzerklärung.')
        identity_payload = {'binding':binding, 'communication_id':identity, 'producer_device_id':row['producer_device_id'],
                            'source_port_id':row['source_port_id'], 'encoding_sha256':_reference_digest(row['encoding']),
                            'role':row.get('role'), 'reference_source_id':source['id'],
                            'reference_source_sha256':source['source_sha256'], 'source_quote':quote}
        origin = 'review:' + _reference_digest(identity_payload)
        row['value_origin_ref'] = origin
        entries.append({'communication_id':identity, 'action':action, 'origin_ref':origin,
                        'row_sha256':_reference_digest(row), 'identity_payload':identity_payload})
    value['communication'] = [row for row in value['communication'] if row['id'] not in discarded]
    value['unresolved'] = [row for row in value['unresolved'] if not (row.get('code') == 'REFERENCE_VALUE_ORIGIN_UNKNOWN' and row.get('target_ref') in seen)]
    _reconcile_reference_primary_findings(value, prepared, devices, _reference_unique(value['ports'], 'id', 'Anschlüsse'))
    receipt = {'binding':deepcopy(binding), 'review_sources':new_sources, 'entries':entries,
               'accepted_proposal_sha256':_reference_digest(value)}
    return value, receipt


def _reference_value_origin_receipt_entries(prepared, proposal, receipt):
    """Re-derive exact trusted record binding; never trust a naked origin label."""
    import hashlib
    if receipt is None:
        return {}
    binding = prepared.get('value_origin_binding')
    if not isinstance(receipt, dict) or not isinstance(binding, dict) or receipt.get('binding') != binding:
        raise ValueError('Wertherkunft ist nicht an den aktuellen Serverentwurf gebunden.')
    if any(binding.get(key) != prepared.get(key) for key in ('project_id','source_sha256','request_sha256')):
        raise ValueError('Wertherkunft gehört zu einem anderen Projekt oder einer anderen Quelle.')
    if receipt.get('accepted_proposal_sha256') != _reference_digest(proposal):
        raise ValueError('Referenzvorschlag wurde nach der Herkunftsprüfung verändert.')
    sources = dict(prepared['reference_sources'])
    for raw in receipt.get('review_sources', []):
        source = ReferenceSource.model_validate(raw)
        if (source.role != 'USER_CLARIFICATION' or source.allowed_fields != ['communication'] or source.id in sources
                or hashlib.sha256(source.text.encode('utf-8')).hexdigest() != source.source_sha256):
            raise ValueError('Zusätzliche Reviewquelle ist ungültig oder veraltet.')
        sources[source.id] = source.model_dump(mode='json')
    rows = _reference_unique(proposal['communication'], 'id', 'Kommunikation')
    verified = {}
    for entry in receipt.get('entries', []):
        identity = entry.get('communication_id')
        if identity in verified:
            raise ValueError('Doppelte Wertherkunftsentscheidung.')
        if entry.get('action') == 'DISCARD':
            if identity in rows:
                raise ValueError('Verworfene Kommunikation ist noch vorhanden.')
            verified[identity] = entry
            continue
        row = rows.get(identity)
        if not row or _reference_digest(row) != entry.get('row_sha256') or row.get('value_origin_ref') != entry.get('origin_ref'):
            raise ValueError('Kommunikationswert wurde nach seiner Reviewentscheidung geändert.')
        if entry.get('action') == 'CONFIRM_ADDITIONAL':
            payload = entry.get('identity_payload') or {}
            source = sources.get(payload.get('reference_source_id'))
            if (payload.get('binding') != binding or payload.get('communication_id') != identity
                    or payload.get('producer_device_id') != row['producer_device_id']
                    or payload.get('source_port_id') != row['source_port_id']
                    or payload.get('encoding_sha256') != _reference_digest(row['encoding'])
                    or payload.get('role') != row.get('role')
                    or not source or source.get('role') != 'USER_CLARIFICATION'
                    or 'communication' not in source.get('allowed_fields', [])
                    or payload.get('reference_source_sha256') != source['source_sha256']
                    or not payload.get('source_quote') or payload['source_quote'] not in source['text']
                    or row['value_origin_ref'] != 'review:' + _reference_digest(payload)):
                raise ValueError('Zusätzliche Wertherkunft ist nicht an ihre ursprüngliche Nutzerprüfung gebunden.')
        elif entry.get('action') != 'PRIMARY_MEASUREMENT':
            raise ValueError('Unbekannte gespeicherte Wertherkunftsentscheidung.')
        verified[identity] = entry
    return verified


def validate_reference_design(result: dict, prepared: dict, *, value_origin_review=None) -> dict:
    return _validate_reference_design(result, prepared, value_origin_review=value_origin_review)


def validate_reference_design_profile(result: dict, prepared: dict, profile, *, value_origin_review=None) -> dict:
    """Internal planner feedback only; final acceptance always validates all profiles."""
    if not isinstance(profile, (list, tuple)) or any(not isinstance(value, str) for value in profile):
        raise ValueError('Profilprüfung benötigt eine ursprüngliche Systemidentität.')
    return _validate_reference_design(result, prepared, profile=tuple(profile), value_origin_review=value_origin_review)


def reference_inventory_source_names(prepared: dict, fact_id: str) -> list[str]:
    """Protect authored names, without promoting count expansion to source identity."""
    fact = prepared['facts'][fact_id]
    catalog = prepared['catalog']
    names = [row['name'] for row in catalog.get('source_devices', [])
             if (row.get('evidence') or {}).get('source_quote') == fact['source_quote']
             and (row.get('evidence') or {}).get('source_context', []) == fact.get('source_context', [])]
    if fact['kind'] != 'INSTANCE' or fact['quantity'] <= 1:
        return names  # Preserve existing singleton aliases and uncertain declarations.
    aliases = catalog.get('name_aliases', {})

    def identity(name):
        return aliases.get(name, name.casefold())

    confirmed = {identity(name) for field in ('commands', 'measurements', 'connections', 'owners')
                 for name in catalog.get('confirmed_' + field, {})}
    assignments = {**catalog.get('source_function_assignments', {}),
                   **prepared.get('source_evidence', {}).get('function_assignments', {})}
    confirmed.update(identity(value) for value in assignments.values()
                     if isinstance(value, str))
    if any(identity(name) in confirmed or re.search(
            r'(?<!\w)' + re.escape(name) + r'(?!\w)', fact['source_quote'], re.I) for name in names):
        return names  # Mixed/ambiguous or explicitly confirmed names stay protected.
    return []  # Only quantities are authored; these numbered catalog slots are derived.


def reference_inventory_members(fact: dict) -> list[str]:
    """Literal type-list obligations, not new facts or confirmed quantities."""
    if fact['kind'] != 'CATEGORY' or fact['role'] not in {'SENSOR', 'ACTUATOR'}:
        return []
    text = fact['source_quote'].strip()
    match = re.fullmatch(r'(?:[-*]\s*)?' + _DOCUMENT_TYPE_GROUP_LABEL + r'\s*(?:\(([^()]*)\)|:\s*([^()]*))\.?', text, re.I)
    if not match:
        return []
    body = match[1] if match[1] is not None else match[2]
    if re.search(r'\b(?:oder|or|optional|beispielsweise|etc)\b|z\.\s*B\.|e\.\s*g\.|/|\.\.\.', body, re.I):
        return []  # Alternatives/examples do not establish installed members.
    members = [part.strip() for part in re.split(r'[,;]|\s+(?:und|and)\s+', body) if part.strip()]
    return list(dict.fromkeys(members)) if len(members) > 1 else []


def _validate_reference_inventory(result: dict, prepared: dict, profile, *, partial=False) -> list[dict]:
    """Internal prerequisite only: never returns approval or a review candidate."""
    return _validate_reference_design(result, prepared, profile=tuple(profile), inventory_only=True, partial_inventory=partial)


def reference_function_host_choices(prepared: dict, devices: list[dict], fact_id: str) -> dict:
    """Project the existing canonical executor policy, not inferred ownership."""
    facts = prepared['facts']
    if fact_id not in facts or facts[fact_id]['kind'] != 'FUNCTION':
        raise ValueError('Funktionsrealisierung benötigt einen ursprünglichen Funktionsbefund.')
    expected_scope = tuple(document_system_scope(facts[fact_id].get('source_context', [])))
    catalog = prepared.get('catalog', {})
    aliases = catalog.get('name_aliases', {})
    assignments = {**catalog.get('source_function_assignments', {}),
                   **prepared.get('source_evidence', {}).get('function_assignments', {})}
    confirmed = assignments.get(prepared.get('fact_id_map', {}).get(fact_id, fact_id))
    eligible = []
    for device in devices:
        if device['kind'] not in {'CONTROLLER', 'GATEWAY'}:
            continue
        sources = device.get('source_fact_ids') or []
        if not sources or any(key not in facts for key in sources):
            raise ValueError('Funktionsausführer benötigt ursprüngliche Gerätequellen.')
        if any(tuple(document_system_scope(facts[key].get('source_context', []))) != expected_scope for key in sources):
            continue
        name = device['name']
        if confirmed and aliases.get(name, name.casefold()) != aliases.get(confirmed, confirmed.casefold()):
            continue
        eligible.append(device['id'])
    return {'executor_ids': eligible, 'confirmed': bool(confirmed),
            'child_fact_ids': [key for key, fact in facts.items() if key != fact_id and fact['kind'] == 'FUNCTION'
                and tuple(document_system_scope(fact.get('source_context', []))) == expected_scope]}


def validate_reference_function_hosts(functions: list[dict], devices: list[dict], prepared: dict) -> None:
    """Shared stage/final prerequisites; future composite decisions stay pending."""
    by_device = {row['id']: row for row in devices}
    if len(by_device) != len(devices):
        raise ValueError('Teilnehmer benötigen eindeutige IDs.')
    facts = prepared['facts']
    for function in functions:
        fact_id = function['source_fact_id']
        choices = reference_function_host_choices(prepared, devices, fact_id)
        executors, children = function['executor_device_ids'], function['realized_by_fact_ids']
        if len(executors) != len(set(executors)) or len(children) != len(set(children)):
            raise ValueError('Doppelte Funktionsrealisierung.')
        if choices['confirmed'] and function['realization'] != 'ATOMIC':
            raise ValueError('Bereits bestätigte atomare Funktionszuordnung darf nicht ersetzt werden.')
        if function['realization'] == 'ATOMIC':
            if not executors or children:
                raise ValueError('Atomare Funktion benötigt Ausführer und keine zusammengesetzten Teilverweise.')
            expected_scope = tuple(document_system_scope(facts[fact_id].get('source_context', [])))
            for executor in executors:
                if executor not in by_device or by_device[executor]['kind'] not in {'CONTROLLER', 'GATEWAY'}:
                    raise ValueError('Funktionsausführer ist kein elektronischer Controller.')
                if any(tuple(document_system_scope(facts[key].get('source_context', []))) != expected_scope
                       for key in by_device[executor]['source_fact_ids']):
                    raise ValueError('Funktionsausführer überschreitet die ursprüngliche Profilgrenze.')
            if choices['confirmed'] and set(executors) != set(choices['executor_ids']):
                raise ValueError('Bereits bestätigter Funktionsausführer darf nicht ersetzt werden.')
        elif function['realization'] != 'COMPOSITE' or executors or not children or any(
                key not in facts or facts[key]['kind'] != 'FUNCTION' for key in children):
            raise ValueError('Zusammengesetzte Funktion benötigt gültige Teilfunktionen und keinen eigenen Ausführer.')
        elif any(tuple(document_system_scope(facts[key].get('source_context', [])))
                 != tuple(document_system_scope(facts[fact_id].get('source_context', []))) for key in children):
            raise ValueError('Referenzentwurf überschreitet ursprüngliche System-/Profilgrenzen.')


def _validate_source_technology_network_counts(ports: dict, decisions: list[dict], *, partial_inventory=False) -> list[dict]:
    """Apply reviewed source counts to distinct registered technology network scopes."""
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    findings = []
    for decision in decisions:
        identity = decision['technology_id']
        scope = decision.get('quantity_scope')
        if scope is not None:
            if not isinstance(scope, dict) or scope.get('kind') not in {'PROJECT_TOTAL', 'NAMED_SUBSYSTEM', 'SOURCE_CONTEXT'}:
                raise ValueError('Technologiemengenentscheidung besitzt keine gültige Quellenreichweite.')
            if scope.get('kind') != 'PROJECT_TOTAL':
                findings.append({'code': 'REFERENCE_TECHNOLOGY_QUANTITY_SCOPE_UNKNOWN',
                    'target_ref': decision['question_id'],
                    'message': 'Die gebundene Quellenmenge ist nicht auf die erzeugten Netzwerkbereiche abbildbar; Gesamtprojektvergleich bleibt UNKNOWN.'})
                continue
        identity = decision['technology_id']
        expected_count = decision['quantity']
        actual_scopes = {port['network_scope'] for port in ports.values()
                         if DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(port['technology']) == identity}
        if len(actual_scopes) == expected_count:
            continue
        if partial_inventory and len(actual_scopes) < expected_count:
            findings.append({'code': 'REFERENCE_TECHNOLOGY_QUANTITY_PENDING', 'target_ref': decision['question_id'],
                'message': f'Gebundene Quellenentscheidung fordert {expected_count} getrennte {identity}-Netze; aktuell sind {len(actual_scopes)} nachgewiesen.'})
        else:
            raise ValueError(f'Gebundene Quellenentscheidung fordert {expected_count} getrennte {identity}-Netze; Vorschlag enthält {len(actual_scopes)}.')
    return findings


def validate_reference_function_dependency(item: dict, functions: dict, devices: dict, facts: dict, *, pending_function_ids=frozenset()) -> None:
    """Apply existing final local dependency rules without proposing or changing identities."""
    executor = item['executor_device_id']
    if executor not in devices or devices[executor]['kind'] == 'PHYSICAL_CONTEXT':
        raise ValueError('Kommunikation benötigt einen realisierbaren elektronischen Teilnehmer.')
    if devices[executor]['kind'] not in {'CONTROLLER', 'GATEWAY'}:
        raise ValueError('Entscheidung passt nicht zur Geräteart.')
    producer, consumers = item['producer_fact_id'], item['consumer_fact_ids']
    if len(consumers) != len(set(consumers)) or producer in consumers:
        raise ValueError('Funktionsabhängigkeit benötigt getrennte eindeutige Funktionspartner.')
    for fact_id in [producer, *consumers]:
        if fact_id not in functions:
            if fact_id in pending_function_ids and fact_id in facts and facts[fact_id]['kind'] == 'FUNCTION':
                continue
            raise ValueError('Lokale Funktionsabhängigkeit benötigt bekannte atomare Funktionen.')
        if functions[fact_id]['realization'] != 'ATOMIC':
            raise ValueError('Lokale Funktionsabhängigkeit benötigt bekannte atomare Funktionen.')
        if executor not in functions[fact_id]['executor_device_ids']:
            raise ValueError('Lokale Funktionsabhängigkeit benötigt denselben tatsächlichen Ausführer.')
    device_facts = devices[executor]['source_fact_ids']
    if not device_facts or device_facts[0] not in facts:
        raise ValueError('Funktionsausführer benötigt ursprüngliche Gerätequellen.')
    expected_scope = tuple(document_system_scope(facts[device_facts[0]].get('source_context', [])))
    for fact_id in [producer, *consumers]:
        if fact_id not in facts:
            raise ValueError(f'Unbekannter ursprünglicher Quellenbefund {fact_id}.')
        if tuple(document_system_scope(facts[fact_id].get('source_context', []))) != expected_scope:
            raise ValueError('Referenzentwurf überschreitet ursprüngliche System-/Profilgrenzen.')
    _validate_reference_wire(item['encoding'])


def validate_reference_port_scope(network_scopes: dict, port: dict, device_scope: tuple) -> tuple:
    """Return scope identities without mutating prior state or inventing names."""
    identity = (device_scope, port['technology'])
    previous = network_scopes.get(port['network_scope'])
    if previous is not None and previous[:2] != identity:
        raise ValueError(
            f"Netzsegmentidentität darf keine Profile oder fremden Technologien zusammenführen: "
            f"Scope {port['network_scope']!r}, Anschluss {previous[2]!r} ({previous[1]}) und "
            f"Anschluss {port['id']!r} ({port['technology']}).")
    return (*identity, port['id'])


def validate_reference_port_parameters(port: dict) -> tuple[list[dict], list[dict]]:
    """Apply the canonical technology/parameter-role rules without approving a port.

    Findings remain findings and missing evidence/reference remains UNVERIFIED.
    This detached helper performs no project mutation or qualification.
    """
    from copy import deepcopy
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    port_id = port['id']
    findings, qualification_findings = [], []
    identity = DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(port['technology'])
    try:
        DEFAULT_TECHNOLOGY_REGISTRY.profile(identity)
    except (KeyError, ValueError) as error:
        raise ValueError('Referenzanschluss benötigt eine registrierte Technologie.') from error
    if identity != port['technology']:
        raise ValueError('Referenzanschluss benötigt die kanonische Technologieidentität.')
    roles = DEFAULT_TECHNOLOGY_REGISTRY.parameter_roles(identity)
    normalized_parameters = DEFAULT_TECHNOLOGY_REGISTRY.normalize_parameters(identity, port['parameters'])
    for parameter in normalized_parameters:
        if roles.get(parameter) != 'CONFIGURATION':
            raise ValueError(f'Referenzanschluss {port_id}: {parameter} ist kein zulässiger CONFIGURATION-Wert; Das lokale Modell darf keine Hardware-, Referenz- oder Abnahmebelege erzeugen.')
    review = DEFAULT_TECHNOLOGY_REGISTRY.validate_parameters(identity, port['parameters'])
    for finding in review.get('findings', []):
        parameter = finding.get('parameter')
        if finding.get('code') == 'TECHNOLOGY_PARAMETER_MISSING' and roles.get(parameter) in {'EVIDENCE', 'REFERENCE'}:
            qualification_findings.append({'target_ref': port_id, 'technology': identity,
                'parameter': parameter, 'value_role': roles[parameter],
                'qualification': 'UNVERIFIED', 'hardware_evidence': False, 'finding': deepcopy(finding)})
            continue
        if finding.get('severity') in {'ERROR', 'BLOCKER', 'OPEN', 'REVIEW'}:
            findings.append({'code': 'REFERENCE_PORT_' + finding.get('code', 'REVIEW_REQUIRED'),
                'target_ref': port_id, 'message': finding.get('message') or str(finding)})
    return findings, qualification_findings


def _validate_reference_design(result: dict, prepared: dict, *, profile=None, inventory_only=False, partial_inventory=False, value_origin_review=None) -> dict | list[dict]:
    """Stamp a detached review candidate; no approval, model writes or readiness."""
    from copy import deepcopy
    from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
    if partial_inventory and not inventory_only:
        raise ValueError('Eine interne Inventarteilprüfung darf keinen Referenz-Review erzeugen.')
    # Revalidate the complete primary input, not caller-supplied prepared facts.
    current = prepare_reference_design(prepared['request'])
    if current['request_sha256'] != prepared.get('request_sha256'):
        raise ValueError('Der Referenzentwurf gehört zu einer veralteten Auftragsrevision.')
    full_source = deepcopy(current['source_evidence'])
    full_protected = {field: deepcopy(current['catalog'].get('confirmed_' + field, {}))
                      for field in ('commands', 'measurements', 'connections', 'owners')}
    if profile is not None:
        if profile not in {tuple(document_system_scope(fact.get('source_context', [])))
                           for fact in current['facts'].values() if fact['kind'] != 'REQUIREMENT'}:
            raise ValueError('Profilprüfung darf keine neue oder verkürzte Systemidentität erfinden.')
        current['facts'] = {key: fact for key, fact in current['facts'].items()
            if tuple(document_system_scope(fact.get('source_context', []))) == profile
            or fact['kind'] == 'REQUIREMENT' and not document_system_scope(fact.get('source_context', []))}
        current['source_evidence']['answers'] = [answer for answer in full_source['answers']
            if tuple(document_system_scope(answer.get('source_context', []))) == profile]
        current['catalog']['source_devices'] = [row for row in current['catalog'].get('source_devices', [])
            if tuple(document_system_scope((row.get('evidence') or {}).get('source_context', []))) == profile]
        aliases = current['catalog'].get('name_aliases', {})
        names = [fact['name'] for fact in current['facts'].values() if fact['kind'] in {'CATEGORY', 'INSTANCE'}]
        names.extend(row['name'] for row in current['catalog']['source_devices'])
        identities = {aliases.get(name, name.casefold()) for name in names}
        for field in full_protected:
            current['catalog']['confirmed_' + field] = {name: choice for name, choice in full_protected[field].items()
                if aliases.get(name, name.casefold()) in identities}
    value = ReferenceDesignProposal.model_validate(result).model_dump(mode='json')
    _reference_digest(value)  # Reject non-JSON or nonfinite nested data as well.
    if value_origin_review is not None:
        current['value_origin_binding'] = prepared.get('value_origin_binding')
    verified_origins = _reference_value_origin_receipt_entries(current, value, value_origin_review)
    facts, sources = current['facts'], current['reference_sources']
    source_names = {key: reference_inventory_source_names(current, key)
                    for key, fact in facts.items() if fact['kind'] == 'INSTANCE'}
    devices = _reference_unique(value['devices'], 'id', 'Teilnehmer')
    functions = _reference_unique(value['functions'], 'source_fact_id', 'Funktionen')
    ports = _reference_unique(value['ports'], 'id', 'Anschlüsse')
    _reference_unique(value['communication'], 'id', 'Kommunikation')
    _reference_unique(value['functional_dependencies'], 'id', 'Funktionsabhängigkeiten')
    _reference_unique(value['measurements'], 'device_id', 'Messgrößen')
    _reference_unique(value['commands'], 'device_id', 'Stellbefehle')
    findings = value['unresolved']
    qualification_findings = []
    scopes, bound = {}, {}
    decision_evidence = []
    aliases = current['catalog'].get('name_aliases', {})

    def name_identity(name):
        return aliases.get(name, name.casefold())

    def scope(fact_id):
        if fact_id not in facts:
            raise ValueError(f'Unbekannter ursprünglicher Quellenbefund {fact_id}.')
        return tuple(document_system_scope(facts[fact_id].get('source_context', [])))

    def same_scope(ids, expected):
        if any(scope(fact_id) != expected for fact_id in ids):
            raise ValueError('Referenzentwurf überschreitet ursprüngliche System-/Profilgrenzen.')

    def stamp(item, fields, target, fact_ids):
        if not item['rationale'].strip():
            raise ValueError('Jede Referenzannahme benötigt eine fachliche Begründung.')
        if set(item['field_references']) - set(fields):
            raise ValueError('Referenzbeleg wurde einem fremden Entscheidungsfeld zugeordnet.')
        for field in fields:
            reference_ids = item['field_references'].get(field, [])
            if len(reference_ids) != len(set(reference_ids)):
                raise ValueError('Doppelte Referenzbelege für ein Entscheidungsfeld.')
            for reference_id in reference_ids:
                if reference_id not in sources or field not in sources[reference_id]['allowed_fields']:
                    raise ValueError('Referenzquelle darf dieses Entscheidungsfeld nicht ergänzen.')
            decision_evidence.append({'kind': 'REFERENCE_ASSUMPTION', 'target_ref': target,
                'field': field, 'rationale': item['rationale'], 'source_fact_ids': fact_ids,
                'source_fact_kinds': {fact_id: facts[fact_id]['kind'] for fact_id in fact_ids},
                'reference_sources': [{'id': reference_id, 'role': sources[reference_id]['role'],
                    'source_sha256': sources[reference_id]['source_sha256']} for reference_id in reference_ids]})

    for device_id, device in devices.items():
        ids = device['source_fact_ids']
        if len(ids) != len(set(ids)):
            raise ValueError('Teilnehmer besitzt doppelte Quellenbindungen.')
        device_scope = scope(ids[0])
        same_scope(ids, device_scope)
        scopes[device_id] = device_scope
        if not device['name'].strip():
            raise ValueError('Ein Referenzteilnehmer benötigt einen Namen.')
        physical = device['kind'] == 'PHYSICAL_CONTEXT'
        if not physical and device['quantity'] != 1:
            raise ValueError('Elektronische Referenzteilnehmer benötigen einzelne Identitäten, Anschlüsse und Ausführer; Gruppenmenge ist keine Adressierung.')
        if physical != bool(device['context_kind']) or (device['contained_device_ids'] and not physical):
            raise ValueError('Physischer/Software-Kontext benötigt eine explizite getrennte Realisierung.')
        for fact_id in ids:
            fact = facts[fact_id]
            # Requirements/functions may motivate *proposed* additional devices.
            # They remain their original kinds in source_evidence; this binding
            # never promotes them into confirmed source inventory.
            if fact['role'] != 'OTHER' and device['kind'] != fact['role']:
                raise ValueError('Belegte Geräteart darf durch die Referenzannahme nicht ersetzt werden.')
            bound.setdefault(fact_id, []).append(device_id)
        for fact_id, member in device['source_member_bindings'].items():
            members = reference_inventory_members(facts[fact_id]) if fact_id in ids else []
            if member not in members:
                raise ValueError('Typenbindung benötigt ein wörtliches Mitglied der eigenen ursprünglichen Gerätegruppe.')
            def named_type(value):
                return re.search(r'(?<!\w)' + re.escape(value) + r'(?!\w)', device['name'], re.I)
            if not named_type(member) and any(named_type(other) for other in members if other != member):
                raise ValueError('Typenbindung widerspricht dem im Teilnehmernamen ausdrücklich genannten anderen ursprünglichen Gerätetyp.')
        device_fields = ['quantity', 'device_type']
        if (any(facts[key]['kind'] == 'INSTANCE' and facts[key]['quantity'] > 1
                and not source_names[key] for key in ids)
                and not any(name_identity(device['name']) == name_identity(name)
                            for key in ids for name in source_names.get(key, []))):
            device_fields.append('name')
        if device['owner_device_id'] is not None:
            device_fields.append('function_hosts')
        stamp(device, device_fields, device_id, ids)
    by_name = {}
    collisions = []
    for device in devices.values():
        label = device['name']
        identity = name_identity(label)
        if identity in by_name:
            collisions.extend((by_name[identity], label))
        else:
            by_name[identity] = label
    if collisions:
        names = ', '.join(dict.fromkeys(collisions[:16]))
        raise ValueError(f'Referenzteilnehmer benötigen projektweit eindeutige Namen. Kollisionen: {names}.')
    for device_id, device in devices.items():
        for child in device['contained_device_ids']:
            if child not in devices or scopes[child] != scopes[device_id]:
                raise ValueError('Kontextbindung verweist auf fremden oder unbekannten Teilnehmer.')
        owner = device['owner_device_id']
        if owner is not None and (device['kind'] not in {'SENSOR', 'ACTUATOR', 'PHYSICAL_CONTEXT'}
                or owner not in devices or devices[owner]['kind'] not in {'CONTROLLER', 'GATEWAY'}
                or scopes[owner] != scopes[device_id]):
            raise ValueError('Lokale Gerätezuordnung benötigt einen Controller im selben Profil.')
        if device['kind'] == 'PHYSICAL_CONTEXT' and not device['contained_device_ids'] and owner is None:
            findings.append({'code': 'REFERENCE_CONTEXT_UNBOUND', 'target_ref': device_id,
                'message': 'Passiver, Baugruppen- oder Softwarekontext benötigt eine explizite Zuordnung zu seinen tatsächlichen Geräten, damit er im kanonischen Modell erhalten bleibt.'})
    _reference_acyclic({key: item['contained_device_ids'] for key, item in devices.items()}, 'Kontextbindung')
    for fact_id, fact in facts.items():
        if fact['kind'] not in {'CATEGORY', 'INSTANCE'}:
            continue
        represented = bound.get(fact_id, [])
        if not represented:
            findings.append({'code': 'REFERENCE_INVENTORY_UNCOVERED', 'target_ref': fact_id,
                             'message': 'Ursprünglicher Gerätebefund ist im Referenzentwurf noch nicht abgebildet.'})
        for member in reference_inventory_members(fact):
            if not any(devices[key]['source_member_bindings'].get(fact_id) == member for key in represented):
                findings.append({'code': 'REFERENCE_INVENTORY_MEMBER_UNCOVERED', 'target_ref': fact_id,
                    'message': f'Benannter Gerätetyp {member!r} benötigt eine eigene quellengebundene Referenzinstanz.'})
        if fact['kind'] == 'INSTANCE' and represented:
            count = sum(devices[device_id]['quantity'] for device_id in represented)
            if count != fact['quantity']:
                if partial_inventory and count < fact['quantity']:
                    findings.append({'code': 'REFERENCE_INVENTORY_QUANTITY_PENDING', 'target_ref': fact_id,
                        'message': 'Explizite Quellmenge ist im internen Inventarzwischenstand noch nicht vollständig abgebildet.'})
                else:
                    raise ValueError('Explizite ursprüngliche Instanzmenge darf nicht ersetzt werden.')
            expected_names = {name_identity(name) for name in reference_inventory_source_names(current, fact_id)}
            actual_names = {name_identity(devices[key]['name']) for key in represented}
            if expected_names and (not actual_names <= expected_names if partial_inventory else actual_names != expected_names):
                raise ValueError('Explizite ursprüngliche Instanzidentität muss im bestehenden quellenbezogenen Namenspfad erhalten bleiben.')
    verified_coverage={entry['id']:entry for entry in current['source_evidence'].get('coverage_decisions',[])}
    for answer in current['source_evidence']['answers']:
        if answer.get('coverage_confirmed'):
            decision=verified_coverage.get(answer.get('coverage_group_id'))
            if not decision: raise ValueError('Geräteabdeckung besitzt keine serverseitig geprüfte Quellenbindung.')
            id_lookup={original:key for key,original in current['fact_id_map'].items()}
            parent=id_lookup.get(decision['parent_fact_id']); member=id_lookup.get(decision['member_fact_id'])
            if parent is None or member is None:
                raise ValueError('Geprüfte Geräteabdeckung besitzt keine aktuellen Quellenidentitäten.')
            if member in facts and parent in facts:
                member_devices=set(bound.get(member,[])); parent_devices=set(bound.get(parent,[]))
                if member_devices - parent_devices:
                    raise ValueError('Abgedecktes Listenmitglied muss an dieselben Teilnehmer der bestätigten Elternmenge gebunden sein.')
                label=facts[member]['name'].strip().casefold()
                if any(label not in devices[key]['name'].casefold() for key in member_devices):
                    raise ValueError('Benanntes Listenmitglied benötigt seinen ursprünglichen Gerätenamen.')
            continue
        matching = [fact_id for fact_id, fact in facts.items() if fact['kind'] == 'CATEGORY'
                    and fact['name'] == answer.get('label')
                    and fact.get('source_context', []) == answer.get('source_context', [])]
        if not matching:
            findings.append({'code': 'REFERENCE_REVIEWED_INVENTORY_UNMAPPED', 'target_ref': str(answer.get('id') or 'inventory'),
                             'message': 'Die vorher bestätigte Geräteentscheidung benötigt eine eindeutige Quellenbindung.'})
            continue
        represented = {device_id for fact_id in matching for device_id in bound.get(fact_id, [])
                       if devices[device_id]['kind'] != 'PHYSICAL_CONTEXT'}
        quantity = answer.get('quantity')
        if type(quantity) is not int or quantity < 0 or quantity > 1000:
            raise ValueError('Vorherige bestätigte Geräteentscheidung besitzt keine gültige Menge.')
        count = sum(devices[device_id]['quantity'] for device_id in represented)
        if (answer.get('minimum') and count < quantity) or (not answer.get('minimum') and count != quantity):
            if partial_inventory and count < quantity:
                findings.append({'code': 'REFERENCE_INVENTORY_QUANTITY_PENDING', 'target_ref': str(answer.get('id') or 'inventory'),
                    'message': 'Bestätigte Gerätemenge bleibt im internen Zwischenstand noch offen.'})
            else:
                raise ValueError('Vorher bestätigte Gerätemenge darf nicht ersetzt oder unterschritten werden.')
        if any(answer.get('role') and devices[device_id]['kind'] != answer['role'] for device_id in represented):
            raise ValueError('Vorher bestätigte Geräteart darf nicht ersetzt werden.')

    findings.extend(_validate_source_device_quantities(devices, current['source_evidence'],
        complete=profile is None and not partial_inventory))
    if inventory_only:
        return findings

    # This is a project-total contract. Inventory and per-profile passes run
    # before the complete network set exists and must not apply it locally.
    if profile is None:
        # Preserve an unprovable source-to-network mapping as a blocking unresolved finding.
        findings.extend(_validate_source_technology_network_counts(
            ports, current['source_evidence'].get('technology_decisions', []), partial_inventory=False))

    validate_reference_function_hosts(list(functions.values()), list(devices.values()), current)
    for fact_id, function in functions.items():
        children = function['realized_by_fact_ids']
        if function['realization'] == 'COMPOSITE' and any(child not in functions for child in children):
            raise ValueError('Zusammengesetzte Funktion benötigt gültige Teilfunktionen und keinen eigenen Ausführer.')
        stamp(function, ['function_hosts'], fact_id, [fact_id])
    _reference_acyclic({key: item['realized_by_fact_ids'] for key, item in functions.items()}, 'Funktionsabdeckung')
    for fact_id, fact in facts.items():
        if fact['kind'] == 'FUNCTION' and fact_id not in functions:
            findings.append({'code': 'REFERENCE_FUNCTION_UNCOVERED', 'target_ref': fact_id,
                             'message': 'Ursprünglicher Funktionsbefund benötigt noch eine Realisierung.'})

    def electronic(device_id, kinds=None):
        if device_id not in devices or devices[device_id]['kind'] == 'PHYSICAL_CONTEXT':
            raise ValueError('Kommunikation benötigt einen realisierbaren elektronischen Teilnehmer.')
        if kinds and devices[device_id]['kind'] not in kinds:
            raise ValueError('Entscheidung passt nicht zur Geräteart.')
        return devices[device_id]

    network_scopes = {}
    for port_id, port in ports.items():
        device = electronic(port['device_id'])
        network_scopes[port['network_scope']] = validate_reference_port_scope(
            network_scopes, port, scopes[port['device_id']])
        port_findings, port_qualifications = validate_reference_port_parameters(port)
        findings.extend(port_findings)
        qualification_findings.extend(port_qualifications)
        stamp(port, ['ports'], port_id, device['source_fact_ids'])
    for field, kind in [('measurements', 'SENSOR'), ('commands', 'ACTUATOR')]:
        for item in value[field]:
            device = electronic(item['device_id'], {kind})
            if field == 'commands':
                _validate_reference_wire(item['definition'])
            elif item['measurement_id'] not in {row['id'] for row in current['catalog']['measurements']}:
                raise ValueError('Messgröße gehört nicht zum vorhandenen Messgrößenkatalog.')
            stamp(item, [field], item['device_id'], device['source_fact_ids'])
    for item in value['communication']:
        producer = electronic(item['producer_device_id'])
        consumers = item['consumer_device_ids']
        if len(consumers) != len(set(consumers)):
            raise ValueError('Doppelte Kommunikationsempfänger.')
        if item['producer_device_id'] in consumers:
            raise ValueError('Lokale Verarbeitung ist kein physischer Selbsttransport.')
        for consumer in consumers:
            electronic(consumer)
            if scopes[consumer] != scopes[item['producer_device_id']]:
                raise ValueError('Kommunikation überschreitet unabhängige ursprüngliche Profilgrenzen.')
        function_ids = [*item['consumer_fact_ids'], *([item['producer_fact_id']] if item['producer_fact_id'] else [])]
        if any(fact_id not in functions for fact_id in function_ids):
            raise ValueError('Kommunikation verweist auf unbekannte Funktionsrealisierung.')
        if any(functions[fact_id]['realization'] != 'ATOMIC' for fact_id in function_ids):
            raise ValueError('Physische Kommunikation benötigt konkrete atomare Funktionspartner, keine Zusammenfassung.')
        same_scope(function_ids, scopes[item['producer_device_id']])
        def executors(fact_id):
            pending, seen, hosts = [fact_id], set(), set()
            while pending:
                current_id = pending.pop()
                if current_id in seen:
                    continue
                seen.add(current_id)
                function = functions[current_id]
                hosts.update(function['executor_device_ids'])
                pending.extend(function['realized_by_fact_ids'])
            return hosts
        if item['producer_fact_id'] and item['producer_device_id'] not in executors(item['producer_fact_id']):
            raise ValueError('Funktionaler Sender passt nicht zum bestätigten Referenzausführer.')
        if any(not executors(fact_id).intersection(consumers) for fact_id in item['consumer_fact_ids']):
            raise ValueError('Funktionaler Empfänger passt nicht zum bestätigten Referenzausführer.')
        validate_reference_communication_endpoints(item, devices, ports)
        validate_reference_communication_release(item)
        validate_reference_communication_request(item, value['communication'])
        _validate_reference_wire(item['encoding'])
        validate_reference_communication_binding(item, devices, value['measurements'], value['commands'], current['catalog'])
        origin_review = verified_origins.get(item['id'])
        # Only a single matching already-validated command/function definition
        # can supply an absent origin; status and feedback never use this path.
        if item.get('value_origin_ref') is None and value_origin_review is None:
            item['value_origin_ref'] = reference_unambiguous_existing_origin(item, devices, value['measurements'], value['commands'],
                value['functional_dependencies'], current['catalog'], project_id=current['project_id'],
                source_sha256=current['source_sha256'], request_sha256=current['request_sha256'])
        if origin_review and origin_review['action'] == 'CONFIRM_ADDITIONAL':
            pass  # The exact trusted user/source/wire decision was revalidated above.
        elif not validate_reference_value_origin(item, devices, value['measurements'], value['commands'], value['functional_dependencies'], current['catalog'],
                project_id=current['project_id'], source_sha256=current['source_sha256'], request_sha256=current['request_sha256']):
            if not any(row.get('code') == 'REFERENCE_VALUE_ORIGIN_UNKNOWN' and row.get('target_ref') == item['id'] for row in findings):
                findings.append({'code':'REFERENCE_VALUE_ORIGIN_UNKNOWN','target_ref':item['id'],
                    'message':'Wertherkunft dieses Kommunikationswerts benötigt eine konkrete Prüfung.'})
        stamp(item, ['communication'], item['id'], producer['source_fact_ids'])
    _reconcile_reference_primary_findings(value, current, devices, ports)
    for item in value['functional_dependencies']:
        validate_reference_function_dependency(item, functions, devices, facts)
        stamp(item, ['communication'], item['id'], [item['producer_fact_id'], *item['consumer_fact_ids']])
    # The planner fills gaps. Omitting an unchanged old choice inherits it from
    # the original request; supplying a candidate may add missing fields but
    # cannot rewrite explicit values, vocabularies, recipients or ports.
    participants = {name_identity(device['name']): device_id for device_id, device in devices.items()}
    commands = {item['device_id']: item['definition'] for item in value['commands']}
    measurements = {item['device_id']: item['measurement_id'] for item in value['measurements']}
    protected_fields = {}
    for field in ('commands', 'measurements', 'connections', 'owners'):
        previous = current['catalog'].get('confirmed_' + field, {})
        protected_fields[field] = deepcopy(previous)
        for name, existing_choice in previous.items():
            if field == 'connections' and str(existing_choice).casefold() in {'other', 'unknown', ''}:
                continue
            device_id = participants.get(name_identity(name))
            if device_id is None or devices[device_id]['kind'] == 'PHYSICAL_CONTEXT':
                raise ValueError('Ein zuvor bestätigter Teilnehmer darf nicht entfallen oder umbenannt werden.')
            if field == 'commands' and device_id in commands and not _reference_preserves_fields(existing_choice, commands[device_id]):
                raise ValueError('Vorher bestätigte Aktorkodierung darf nicht überschrieben werden.')
            if field == 'measurements' and device_id in measurements and existing_choice != measurements[device_id]:
                raise ValueError('Vorher bestätigte Messgröße darf nicht überschrieben werden.')
            if field == 'connections':
                expected = existing_choice if isinstance(existing_choice, list) else [existing_choice]
                proposed = {port['technology'] for port in ports.values() if port['device_id'] == device_id}
                if not proposed:
                    findings.append({'code': 'REFERENCE_CONFIRMED_PORT_UNPLANNED', 'target_ref': device_id,
                        'message': 'Vorher bestätigter Anschluss benötigt im Referenzentwurf seine konkrete physische Portidentität.'})
                if proposed and not {DEFAULT_TECHNOLOGY_REGISTRY.normalize_id(item) for item in expected}.issubset(proposed):
                    raise ValueError('Vorher bestätigte Anschlüsse dürfen nicht ersetzt werden.')
            if field == 'owners' and devices[device_id]['owner_device_id'] is not None:
                owner_name = devices[devices[device_id]['owner_device_id']]['name']
                if name_identity(owner_name) != name_identity(existing_choice):
                    raise ValueError('Vorher bestätigte Gerätezuordnung darf nicht ersetzt werden.')
    return {'schema_version': 1, 'status': 'REVIEW_REQUIRED', 'mode': current['request']['mode'],
        'project_id': current['project_id'],
        'request_sha256': current['request_sha256'], 'source_sha256': current['source_sha256'],
        'source_evidence': full_source,
        'request': deepcopy(current['request']), 'fact_id_map': deepcopy(current['fact_id_map']),
        'catalog_sha256': current['catalog_sha256'],
        'protected_fields': full_protected,
        'reference_sources': deepcopy(current['reference_sources']),
        'proposal': value, 'decision_evidence': decision_evidence,
        'processing_evidence': 'NONE', 'timing_evidence': 'NONE',
        'hardware_evidence': False, 'qualification': 'UNVERIFIED', 'qualification_findings': qualification_findings,
        'coverage': {'inventory_fact_ids': [key for key, fact in facts.items() if fact['kind'] in {'INSTANCE', 'CATEGORY'}],
            'function_fact_ids': [key for key, fact in facts.items() if fact['kind'] == 'FUNCTION'],
            'requirement_fact_ids': [key for key, fact in facts.items() if fact['kind'] == 'REQUIREMENT'],
            'inventory_bindings': {key: ids for key, ids in bound.items() if facts[key]['kind'] in {'INSTANCE', 'CATEGORY'}},
            'derived_device_bindings': {key: ids for key, ids in bound.items() if facts[key]['kind'] in {'FUNCTION', 'REQUIREMENT'}}},
        'canonical_writes': False, 'approval_required': True,
        **({'validation_scope': 'PROFILE_ONLY', 'source_profile': list(profile)} if profile is not None else {})}
