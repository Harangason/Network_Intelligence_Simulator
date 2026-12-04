"""Small approved seed ontology for industry-neutral engineering semantics."""

from __future__ import annotations

import re
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Iterable
from uuid import NAMESPACE_URL, uuid5

from backend.nis.intelligence.engineering.semantic_intelligence.models import SemanticConcept
from backend.nis.intelligence.engineering.semantic_intelligence.models import TypicalRange


def normalize_key(value: str) -> str:
    text = value.lower().replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "", text)


class ConceptOntology:
    """Resolve aliases, hierarchy and relations without model-side authority."""

    def __init__(self, concepts: Iterable[SemanticConcept] | None = None) -> None:
        seeded = list(_seed_concepts() if concepts is None else concepts)
        self._concepts = {concept.id: concept for concept in seeded}
        if len(self._concepts) != len(seeded):
            raise ValueError('Duplicate semantic concept identity.')
        self._concepts = {key:replace(concept, child_concept_ids=tuple(sorted(set(
            (*concept.child_concept_ids, *(c.id for c in seeded if c.parent_concept_id==key))))))
            for key,concept in self._concepts.items()}
        self._aliases: dict[str, set[str]] = {}
        for concept in seeded:
            for alias in (concept.id, concept.canonical_name, concept.display_name, *concept.aliases):
                key = normalize_key(alias)
                if key:
                    self._aliases.setdefault(key, set()).add(concept.id)
            _ancestor_ids(concept, self._concepts)

    def concepts(self) -> list[SemanticConcept]:
        return sorted(self._concepts.values(), key=lambda item: item.canonical_name)

    def get(self, concept_id: str) -> SemanticConcept | None:
        return self._concepts.get(concept_id) or self.resolve_alias(concept_id)

    def resolve_alias(self, value: str) -> SemanticConcept | None:
        concept_ids = self._aliases.get(normalize_key(value), set())
        return self._concepts[next(iter(concept_ids))] if len(concept_ids) == 1 else None

    def alias_candidates(self, value: str) -> list[SemanticConcept]:
        return [self._concepts[key] for key in sorted(self._aliases.get(normalize_key(value), ()))]

    @staticmethod
    def object_id(concept_id: str) -> str:
        """Derived bridge into the search graph, never a HardwareNode identity."""
        return str(uuid5(NAMESPACE_URL, 'urn:nis:semantic-concept:' + concept_id))

    def manifest(self) -> dict:
        import json
        return {'ontology_version': 'engineering-ontology-v2',
                'source_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
                'concepts_sha256': sha256(json.dumps([c.to_dict() for c in self.concepts()],
                    ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                'concept_count': len(self._concepts)}

    def documents(self):
        """Public source-reviewed concepts as regenerable search documents."""
        import json
        from backend.nis.knowledge.retrieval import KnowledgeDocument
        for concept in self.concepts():
            # Adding a private child must not re-embed every unchanged public
            # concept. Incoming children are derived graph data, not this text.
            content = concept.to_dict()
            content.pop('child_concept_ids', None)
            revision = sha256(json.dumps(content, ensure_ascii=False,
                                        sort_keys=True).encode()).hexdigest()
            relations = list(concept.relations)
            if concept.parent_concept_id in self._concepts:
                relations.append({'type': 'IS_A', 'target': concept.parent_concept_id,
                                  'evidence': concept.provenance})
            yield KnowledgeDocument(
                object_id=self.object_id(concept.id), object_type='SemanticConcept',
                text=' '.join((concept.display_name, concept.canonical_name, *concept.aliases,
                               concept.description, *concept.expected_units,
                               *concept.provenance.get('retrieval_terms', ()))),
                source_id=concept.provenance.get('source_uri','nis:concept-ontology'), version=revision, created_at='',
                approval_state='reviewed', knowledge_level='L3_VALIDATED',
                evidence=({'concept_id': concept.id, **concept.provenance},),
                extra_metadata={'semantic_concept_id': concept.id, 'aliases': list(concept.aliases),
                    'canonical_name': concept.canonical_name, 'semantic_type': concept.semantic_type,
                    'industry_tags': list(concept.industry_tags),
                    'scope':concept.provenance.get('scope','public_curated_reference'),
                    **({'proposal_id':concept.provenance['proposal_id']} if concept.provenance.get('proposal_id') else {}),
                    'advisory_only': True, 'requires_current_validation': True,
                    'concept_relations': [dict(r, target_object_id=self.object_id(r['target']))
                                          for r in relations if r.get('target') in self._concepts]})

    def resolve_parent(self, concept_id: str) -> SemanticConcept | None:
        concept = self.get(concept_id)
        return self._concepts.get(concept.parent_concept_id) if concept and concept.parent_concept_id else None

    def resolve_child(self, parent_concept_id: str, child: str) -> SemanticConcept | None:
        parent = self.get(parent_concept_id)
        candidate = self.get(child)
        if not parent or not candidate:
            return None
        return candidate if candidate.id in parent.child_concept_ids else None

    def find_related_concepts(self, concept_id: str) -> list[SemanticConcept]:
        concept = self.get(concept_id)
        if not concept:
            return []
        ids = {item for item in concept.related_concepts if item in self._concepts}
        ids.update(item for item in concept.child_concept_ids if item in self._concepts)
        if concept.parent_concept_id in self._concepts:
            ids.add(str(concept.parent_concept_id))
        return sorted((self._concepts[item] for item in ids), key=lambda item: item.canonical_name)

    def validate_concept_relation(self, source_concept_id: str, target_concept_id: str) -> bool:
        source = self.get(source_concept_id)
        target = self.get(target_concept_id)
        if not source or not target:
            return False
        if target.id in source.related_concepts or source.id in target.related_concepts:
            return True
        return self.find_common_ancestor(source.id, target.id) is not None

    def find_common_ancestor(self, left_concept_id: str, right_concept_id: str) -> SemanticConcept | None:
        left = self.get(left_concept_id)
        right = self.get(right_concept_id)
        if not left or not right:
            return None
        left_ancestors = _ancestor_ids(left, self._concepts)
        for concept_id in _ancestor_ids(right, self._concepts):
            if concept_id in left_ancestors:
                return self._concepts[concept_id]
        return None


def _ancestor_ids(concept: SemanticConcept, concepts: dict[str, SemanticConcept]) -> list[str]:
    result = [concept.id]
    current = concept
    while current.parent_concept_id and current.parent_concept_id in concepts:
        if current.parent_concept_id in result:
            raise ValueError('Semantic concept hierarchy contains a cycle.')
        result.append(current.parent_concept_id)
        current = concepts[current.parent_concept_id]
    return result


def _concept(
    concept_id: str,
    canonical_name: str,
    display_name: str,
    description: str,
    *,
    parent: str | None = None,
    children: tuple[str, ...] = (),
    semantic_type: str = "UNKNOWN",
    aliases: tuple[str, ...] = (),
    units: tuple[str, ...] = (),
    datatypes: tuple[str, ...] = (),
    related: tuple[str, ...] = (),
    ranges: tuple[TypicalRange, ...] = (),
) -> SemanticConcept:
    return SemanticConcept(
        id=concept_id,
        canonical_name=canonical_name,
        display_name=display_name,
        description=description,
        aliases=aliases,
        parent_concept_id=parent,
        child_concept_ids=children,
        semantic_type=semantic_type,
        expected_units=units,
        typical_ranges=ranges,
        typical_datatypes=datatypes,
        domain_tags=("engineering",),
        industry_tags=("industry_neutral",),
        related_concepts=related,
        provenance={"source": "SEMANTIC_INTELLIGENCE_ML_DL_LLM_TRAINING_ARCHITECTURE", "type": "approved_seed"},
    )


def _base_seed_concepts() -> tuple[SemanticConcept, ...]:
    physical_children = ("TEMPERATURE", "PRESSURE", "VOLTAGE", "CURRENT", "POSITION", "VELOCITY", "ROTATIONAL_SPEED")
    state_children = ("OPERATING_STATE", "HEALTH_STATE", "SAFETY_STATE", "COMMUNICATION_STATE")
    return (
        _concept("ENGINEERING_CONCEPT", "engineering_concept", "Engineering Concept", "Root concept for engineering semantics.", children=("PHYSICAL_QUANTITY", "STATUS", "COMMAND", "REQUEST", "DIAGNOSTIC")),
        _concept("PHYSICAL_QUANTITY", "physical_quantity", "Physical Quantity", "Measured or calculated physical value.", parent="ENGINEERING_CONCEPT", children=physical_children, semantic_type="NUMERIC"),
        _concept("TEMPERATURE", "temperature", "Temperature", "Thermal state expressed as a physical quantity.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("temp", "actual_temperature", "target_temperature", "isttemperatur", "solltemperatur"), units=("degC", "C", "K", "°C"), datatypes=("signed", "float", "double"), ranges=(TypicalRange(-273.15, 2000, "degC", "physical lower bound plus broad engineering range"),)),
        _concept("PRESSURE", "pressure", "Pressure", "Force per area or normalized pressure measurement.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("press", "bar", "pascal"), units=("Pa", "kPa", "bar", "mbar"), datatypes=("unsigned", "signed", "float", "double")),
        _concept("VOLTAGE", "voltage", "Voltage", "Electrical potential difference.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("volt", "battery_voltage", "u"), units=("V", "mV", "kV"), datatypes=("unsigned", "signed", "float", "double")),
        _concept("CURRENT", "current", "Current", "Electrical current.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("ampere", "amps", "i"), units=("A", "mA"), datatypes=("unsigned", "signed", "float", "double")),
        _concept("POSITION", "position", "Position", "Linear, angular or logical position value.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("pos", "angle", "winkel", "level"), units=("deg", "rad", "mm", "m", "%"), datatypes=("unsigned", "signed", "float", "double")),
        _concept("VELOCITY", "velocity", "Velocity", "Linear speed or rate of change.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("speed", "velocity", "geschwindigkeit"), units=("m/s", "km/h", "mph"), datatypes=("unsigned", "signed", "float", "double")),
        _concept("ROTATIONAL_SPEED", "rotational_speed", "Rotational Speed", "Angular velocity measured as revolutions per time.", parent="PHYSICAL_QUANTITY", semantic_type="NUMERIC", aliases=("rpm", "1/min", "rev_per_min", "rotationspeed", "rotationalspeed", "drehzahl"), units=("rpm", "1/min"), datatypes=("unsigned", "signed", "float", "double")),
        _concept("STATUS", "status", "Status", "Discrete state or condition value.", parent="ENGINEERING_CONCEPT", children=state_children, semantic_type="STATE", aliases=("state", "mode", "zustand", "statuscode"), datatypes=("unsigned", "enum", "string"), related=("WARNING", "ERROR")),
        _concept("OPERATING_STATE", "operating_state", "Operating State", "Discrete operating mode or availability condition.", parent="STATUS", semantic_type="STATE", aliases=("mode", "operation_state", "betrieb", "betriebszustand"), datatypes=("unsigned", "enum", "string"), related=("HEALTH_STATE",)),
        _concept("HEALTH_STATE", "health_state", "Health State", "Discrete condition describing health or availability.", parent="STATUS", semantic_type="STATE", aliases=("health", "quality", "availability"), datatypes=("unsigned", "enum", "string"), related=("ERROR", "WARNING")),
        _concept("SAFETY_STATE", "safety_state", "Safety State", "Discrete safety-relevant state.", parent="STATUS", semantic_type="STATE", aliases=("safe_state", "safety_status", "sicherheitszustand"), datatypes=("unsigned", "enum", "string"), related=("ERROR", "WARNING")),
        _concept("COMMUNICATION_STATE", "communication_state", "Communication State", "Discrete communication or transport state.", parent="STATUS", semantic_type="STATE", aliases=("communication_status", "network_state", "bus_state"), datatypes=("unsigned", "enum", "string"), related=("ERROR", "WARNING")),
        _concept("COMMAND", "command", "Command", "Requested action issued to another engineering object.", parent="ENGINEERING_CONCEPT", semantic_type="COMMAND", aliases=("cmd", "request_command", "setpoint_command"), datatypes=("unsigned", "enum", "string"), related=("REQUEST", "STATUS")),
        _concept("REQUEST", "request", "Request", "Requested service, data or state change.", parent="ENGINEERING_CONCEPT", semantic_type="REQUEST", aliases=("req", "service_request"), datatypes=("unsigned", "enum", "string"), related=("COMMAND", "STATUS")),
        _concept("WARNING", "warning", "Warning", "Non-fatal abnormal condition requiring attention.", parent="DIAGNOSTIC", semantic_type="DIAGNOSTIC", aliases=("warn", "warnung", "degraded"), datatypes=("unsigned", "enum", "string"), related=("STATUS", "ERROR")),
        _concept("ERROR", "error", "Error", "Fault or invalid condition.", parent="DIAGNOSTIC", semantic_type="DIAGNOSTIC", aliases=("fault", "fehler", "invalid"), datatypes=("unsigned", "enum", "string"), related=("STATUS", "WARNING")),
        _concept("DIAGNOSTIC", "diagnostic", "Diagnostic", "Information used for diagnosis or analysis.", parent="ENGINEERING_CONCEPT", children=("WARNING", "ERROR"), semantic_type="DIAGNOSTIC", aliases=("diagnose", "diagnosis", "dtc"), datatypes=("unsigned", "enum", "string"), related=("STATUS",)),
    )


def _seed_concepts() -> tuple[SemanticConcept, ...]:
    """One ontology, composed with existing registered industry terminology.

    Labels support interpretation. They never prescribe a device count, bus,
    controller assignment, physical zone, operating limit or safety approval.
    """
    aliases = {'TEMPERATURE': ('Temperatur',), 'PRESSURE': ('Druck',),
               'VOLTAGE': ('Spannung',), 'CURRENT': ('Strom', 'Stromstärke'),
               'POSITION': ('Position', 'Lage'), 'HEALTH_STATE': ('Gerätezustand',),
               'COMMUNICATION_STATE': ('Kommunikationszustand',),
               'COMMAND': ('Stellbefehl', 'Befehl'), 'REQUEST': ('Anfrage',)}
    source = {'source': 'backend.nis.intelligence.engineering.semantic_intelligence.ontology',
              'locator': '_seed_concepts', 'type': 'curated_reference',
              'source_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
              'authority': 'advisory_only'}
    concepts = [replace(c, aliases=tuple(dict.fromkeys((*c.aliases, *aliases.get(c.id, ())))),
                        provenance={**c.provenance, **source}) for c in _base_seed_concepts()]
    # Curated paraphrases of the cited public definitions, not a bulk import.
    sosa = 'https://www.w3.org/TR/vocab-ssn/'
    nhtsa = 'https://www.nhtsa.gov/vehicle-safety/driver-assistance-technologies'
    px4 = 'https://docs.px4.io/main/en/flight_stack/controller_diagrams'
    families = (
        ('DEVICE_FAMILY','Gerätefamilie','device family',('Geräteart',),'ENGINEERING_CONCEPT','ENTITY_FAMILY',sosa),
        ('SENSOR','Sensor','sensor',('Messgerät','Messaufnehmer','Sensorik'),'DEVICE_FAMILY','DEVICE_FAMILY',sosa),
        ('ACTUATOR','Aktor','actuator',('Stellglied','Aktorik'),'DEVICE_FAMILY','DEVICE_FAMILY',sosa),
        ('CONTROLLER','Controller','controller',('Steuergerät','Steuerung','Regler'),'DEVICE_FAMILY','DEVICE_FAMILY','docs/SPATIAL_ARCHITECTURE_CONTRACT.md'),
        ('CONTROL_FUNCTION','Steuerungsfunktion','control function',('Steuerung','Regler','Regelung'),'FUNCTION_FAMILY','FUNCTION_FAMILY','docs/SPATIAL_ARCHITECTURE_CONTRACT.md'),
        ('GATEWAY','Gateway','gateway',('Protokollgateway','Transportgateway'),'DEVICE_FAMILY','DEVICE_FAMILY','docs/COMMUNICATION_DESIGN_CONTRACT.md'),
        ('FUNCTION_FAMILY','Funktionsfamilie','function family',('Systemfunktion','Funktionsgruppe'),'ENGINEERING_CONCEPT','FUNCTION_FAMILY','docs/SPATIAL_ARCHITECTURE_CONTRACT.md'),
        ('SPATIAL_ZONE','Raumbereich','spatial zone',('Raumcluster','Einbauort','Zone'),'ENGINEERING_CONCEPT','SPATIAL_CONTEXT','docs/SPATIAL_ARCHITECTURE_CONTRACT.md'),
        ('COMMUNICATION_NETWORK','Kommunikationsnetz','communication network',('Busnetz','Netzwerk'),'ENGINEERING_CONCEPT','NETWORK_FAMILY','docs/COMMUNICATION_DESIGN_CONTRACT.md'),
        ('OBSERVABLE_PROPERTY','Beobachtbare Eigenschaft','observable property',('Messgröße','Messgroesse'),'ENGINEERING_CONCEPT','PROPERTY_FAMILY',sosa),
        ('ACTUATABLE_PROPERTY','Beeinflussbare Eigenschaft','actuatable property',('Stellgröße','Stellgroesse'),'ENGINEERING_CONCEPT','PROPERTY_FAMILY',sosa),
        ('DRIVER_ASSISTANCE','Fahrerassistenz','driver assistance',('ADAS','Fahrassistenz','Assistenzsystem'),'FUNCTION_FAMILY','FUNCTION_FAMILY',nhtsa),
        ('CONTROL_SURFACE_CONTROL','Leitwerksteuerung','control surface control',('Flugflächensteuerung','flight control surfaces','Ruderflächensteuerung'),'FUNCTION_FAMILY','FUNCTION_FAMILY',px4),
    )
    descriptions = {
        'SENSOR': 'Sensor observes an observable property. Sensor erfasst eine Messgröße; konkrete Hardware, Menge und Anschluss bleiben quellen- und reviewgebunden.',
        'ACTUATOR': 'Actuator changes an actuatable property. Aktor beeinflusst eine Stellgröße; Stellbefehl, Rückmeldung und technische Grenzen getrennt prüfen.',
        'GATEWAY': 'Transportfunktion zwischen bestätigten Kommunikationsabschnitten. Keine Sensorrolle oder fachliche Empfängerfunktion allein aus dem transportierten Protokollnamen ableiten.',
        'SPATIAL_ZONE': 'Physischer Einbauort in einem eindeutigen Bezugsrahmen. Eine Funktionsgruppe oder ein gemeinsamer Controller beweist keinen gemeinsamen Ort.',
        'FUNCTION_FAMILY': 'Fachliche Aufgabe oder Verantwortung. Ein Begriff bezeichnet keine installierte Geräteinstanz, räumliche Position oder bestimmte Buszuordnung.',
        'DRIVER_ASSISTANCE': 'Familie von Unterstützungsfunktionen für Fahrende, etwa Warnung oder Eingriffe. Konkrete Funktion, Verantwortlichkeit und Grenzen sind projektbezogen zu prüfen.',
        'CONTROL_SURFACE_CONTROL': 'Funktionsfamilie für die Ansteuerung aerodynamischer Steuerflächen. Achsen, Geometrie, Aktoren und Transport nicht aus dem Namen ableiten.',
    }
    for key, label, name, synonyms, parent, kind, uri in families:
        relations = ()
        if key in {'SENSOR', 'ACTUATOR'}:
            relations = ({'type': 'MEASURES' if key == 'SENSOR' else 'CONTROLS',
                          'target': 'OBSERVABLE_PROPERTY' if key == 'SENSOR' else 'ACTUATABLE_PROPERTY',
                          'evidence': {'uri': sosa, 'locator': 'sosa:observes' if key == 'SENSOR' else 'sosa:actsOnProperty'}},)
        concepts.append(SemanticConcept(key,name,label,descriptions.get(key,
            f'{label} / {name}: allgemeiner Engineeringbegriff; konkrete Zuordnung und Ausführung erfordern aktuelle Quellenprüfung.'),
            aliases=synonyms,parent_concept_id=parent,semantic_type=kind,relations=relations,
            provenance={**source,'uri':uri,'retrieved_on':'2026-12-04'}))
    # Profile rules remain authoritative in industry_rag.py; this is a derived view.
    from backend.nis.knowledge.industry_rag import INDUSTRY_RAG_PROFILES
    translations = {'navigation': ('Navigation','Positionsbestimmung','Navigationssystem'),
        'vessel_identity': ('Schiffsidentität','AIS'), 'propulsion': ('Antrieb','Antriebssteuerung'),
        'rudder': ('Ruder','Rudersteuerung'), 'bilge': ('Bilgenüberwachung','Bilgensystem','bilge monitoring'),
        'battery': ('Batterieüberwachung','Batteriemanagement'), 'hvac': ('Klimaregelung','Heizung','Lüftung'),
        'lighting': ('Beleuchtung','Lichtsteuerung'), 'joint_state': ('Gelenkzustand','Gelenküberwachung'),
        'perception': ('Umfelderfassung','Wahrnehmung'), 'pose': ('Pose','Lageschätzung')}
    collected = {}
    for profile in INDUSTRY_RAG_PROFILES:
        for tag, terms in profile.tag_rules:
            entry = collected.setdefault(tag, {'terms':set(), 'industries':set()})
            entry['terms'].update(terms); entry['industries'].add(profile.key)
    for tag, values in sorted(collected.items()):
        # A profile keyword such as 'pump' or 'gps' is a retrieval hint, not an
        # alias proving that every pump is a bilge system or GPS is a function.
        synonyms = tuple(dict.fromkeys(translations.get(tag, ())))
        key = 'INDUSTRY_TOPIC_' + tag.upper()
        functional = tag in {'navigation','propulsion','rudder','bilge','hvac','lighting','perception'}
        concepts.append(SemanticConcept(key,tag,synonyms[0] if synonyms else tag,
            f'Registrierte fachliche Themenfamilie {tag}. Zugehörige Signale und Funktionen im aktuellen Projekt prüfen; keine Gerätezahl, Messart, räumliche Lage oder Technologie aus dem Themenwort bestätigen.',
            aliases=synonyms,parent_concept_id='FUNCTION_FAMILY' if functional else 'ENGINEERING_CONCEPT',
            semantic_type='FUNCTION_FAMILY' if functional else 'ENGINEERING_TOPIC',
            industry_tags=tuple(sorted(values['industries'])),
            provenance={**source, 'source':'backend.nis.knowledge.industry_rag', 'locator':tag,
                'source_sha256':sha256(Path(__file__).resolve().parents[3].joinpath('knowledge/industry_rag.py').read_bytes()).hexdigest(),
                'retrieval_terms':sorted(values['terms'])}))
    return tuple(concepts)
