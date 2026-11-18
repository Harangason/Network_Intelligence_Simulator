"""Register thin capability adapters; engineering calculations stay in Python."""
from __future__ import annotations

from collections import defaultdict
from enum import Enum
from typing import Any, Literal
from pydantic import Field
from backend.nis.agent.api.agent_response import InteractiveOption
from backend.nis.agent.api.tool_contract import Permission as P
from backend.nis.agent.api.tool_contract import ToolResult
from backend.nis.agent.api.tool_contract import ToolStatus
from backend.nis.infrastructure.persistence.repository import get_object
from backend.nis.infrastructure.persistence.repository import ENTITY_SPECS
from backend.nis.infrastructure.persistence.repository import BASE_COLUMNS
from backend.nis.infrastructure.persistence.repository import NotFoundError
from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.domain.device_classification import DeviceClassificationRegistry
from backend.nis.engineering.requirements.generation_rule_manager import inspect_generation_rules
from backend.nis.engineering.requirements.generation_experience import GenerationExperienceService
from backend.nis.intelligence.engineering.semantic_intelligence import SemanticClassificationService
from backend.nis.engineering.signals.signal_audit import required_signal_bits
from backend.nis.engineering.signals.signal_audit import inspect_signal
from backend.nis.engineering.signals.signal_audit import inspect_message_signals
from backend.nis.engineering.capacity.calculators import estimate_frame
from backend.nis.engineering.capacity.calculators import utilization_percent
from backend.nis.engineering.capacity.service import CapacityTimingService
from backend.nis.engineering.capacity.service import PreflightService
from backend.nis.engineering.signals.message_packing import valid_payload_bytes
from backend.nis.engineering.routing.generation import RoutingGenerationService
from backend.nis.engineering.routing.generation import routing_candidate_batch
from backend.nis.engineering.routing.validation import RoutingValidator
from backend.nis.engineering.routing.repository import get_route
from backend.nis.workflow.services.service import WorkflowStatusService
from backend.nis.engineering.workloads import EngineeringWorkloadOrchestrator
from backend.nis.intelligence.engineering.intelligence import IntelligenceService
from backend.nis.domain.addressing import AddressResolutionService
from backend.nis.domain.addressing import LogicalNodeAddressAllocator
from backend.nis.intelligence.ml import MLInferenceService
from backend.nis.communication import DEFAULT_TECHNOLOGY_ONBOARDING
from backend.nis.agent.tools import model as access
from backend.nis.agent.tools import generation as generation
from backend.nis.agent.tools import proposal_service as proposals
from backend.nis.agent.tools import analysis as analysis
from backend.nis.agent.tools import audit as audit
from backend.nis.agent.tools import wizard_generation as wizard_generation
from backend.nis.agent.tools import timing_diagnosis as timing_diagnosis
from backend.nis.agent.tools import communication_path as communication_path
from backend.nis.agent.tools.catalog import TOOLS
from backend.nis.agent.tools.catalog import register
from backend.nis.agent.tools.catalog import ID
from backend.nis.agent.tools.catalog import TEXT
from backend.nis.agent.tools.catalog import PROMPT
from backend.nis.agent.tools.catalog import OBJECT
from backend.nis.agent.tools.catalog import OPTIONAL_OBJECT
from backend.nis.agent.tools.catalog import ITEMS
from backend.nis.agent.tools.catalog import COUNT
from backend.nis.agent.tools.catalog import LIMIT
from backend.nis.agent.tools.catalog import TECHNOLOGY

CanonicalObjectType = Enum('CanonicalObjectType', {name: name for name in ENTITY_SPECS}, type=str)

# Advertise the same option fields consumed by InteractiveQuestion. Older MCP
# callers may use `value` as the identity; _ask_question normalizes that alias.
QUESTION_OPTION_SCHEMA = InteractiveOption.model_json_schema()
QUESTION_OPTION_SCHEMA['properties']['value'] = dict(QUESTION_OPTION_SCHEMA['properties']['id'])
QUESTION_OPTION_SCHEMA['required'] = ['label']
QUESTION_OPTION_SCHEMA['anyOf'] = [{'required': ['id']}, {'required': ['value']}]

from backend.nis.agent.tools import model_import as model_import
_import_fields = dict(filename=(str, Field(min_length=1, max_length=240)),
                     text=(str | None, Field(default=None, max_length=5 * 1024 * 1024)),
                     content_base64=(str | None, Field(default=None, max_length=7 * 1024 * 1024)))


def _inspect_project(_arguments):
    result = WorkflowStatusService(current_project_id()).get()
    wizard = (result.get('context') or {}).get('agent_wizard_status') or {}
    request = (result.get('context') or {}).get('wizard_request') or {}
    if '- Systemcluster-Graph:' in str(request.get('prompt') or wizard.get('agent_prompt') or ''):
        messages = access.objects('Message')
        missing = [str(message['id']) for message in messages
                   if not (message.get('configuration') or {}).get('communication_contract')]
        result['wizard_communication'] = {'complete': bool(messages) and not missing,
                                           'missing_message_ids': missing}
    return result


def _validation(data: dict) -> ToolResult:
    findings = data.get("findings") or data.get("errors") or data.get("checks") or []
    valid = data.get("valid")
    if valid is None:
        valid = data.get("status") not in {"ERROR", "OPEN", "FAILED", "BLOCKED"}
    return ToolResult(success=bool(valid), status=ToolStatus.SUCCESS if valid else ToolStatus.VALIDATION_FAILED,
                      data=access.json_safe(data), findings=access.json_safe(findings))


def _spatial_architecture(arguments):
    from backend.nis.engineering.structure.spatial_zoning import spatial_assessment
    from backend.nis.engineering.structure.spatial_architecture import REASONING_RULES
    state = WorkflowStatusService(current_project_id()).get()
    assessment = spatial_assessment(state, access.objects('HardwareNode'))
    query = str(arguments.get('query') or '').casefold()
    if query:
        assessment['decisions'] = [d for d in assessment['decisions'] if query in d['name'].casefold() or query == d['hardware_id']]
    return {**assessment, 'reasoning_rules': REASONING_RULES,
            'input_contract': 'parameters.spatial_architecture oder - Raumarchitektur: JSON im Wizard-Prompt; '
                'reference_frame, zones [{id, label, parent_id?}], assignments {Hardware-ID oder exakter Name: Zonen-ID}. '
                'Einbauorte alternativ in HardwareNode.identity.installation_zone; Quelle und Bezugsrahmen angeben. '
                'Benannte Zonen müssen deklariert sein. Bestehende Bestätigungen dürfen nicht still überschrieben werden.'}


def _device(a):
    data = a.get("device") or get_object("HardwareNode", a["hardware_id"])
    from backend.nis.domain.device_classification import TechnologyCandidateResolver
    from backend.nis.domain.device_classification import DEVICE_CLASS_PROFILES
    profile = DeviceClassificationRegistry().resolve_profile(**{k:v for k,v in data.items() if k in
        {"name", "device_type", "device_class", "device_typing", "data_complexity"}})
    hardware_information = data.get('hardware_information') or {}
    capabilities = hardware_information.get('communication_interfaces') or hardware_information.get('interface_capabilities') or []
    existing_ports = [row for row in access.objects('HardwareNetworkInterface')
                      if str(row.get('hardware_node_id')) == str(data.get('id'))] if data.get('id') else []
    capabilities = [*capabilities, *(str(row.get('technology') or '') for row in existing_ports)]
    return {**profile.to_dict(), 'device_class_profile': DEVICE_CLASS_PROFILES[profile.device_class].to_dict(),
            'technology_candidates': TechnologyCandidateResolver().resolve(
                device_class=profile.device_class, data_complexity=profile.data_complexity,
                hardware_capabilities=capabilities,
                existing_interfaces=[str(row.get('technology') or '') for row in existing_ports]),
            'technology_binding_status': 'REVIEW_REQUIRED' if not capabilities else 'CANDIDATES_AVAILABLE'}


def _communication_validation(a):
    from backend.nis.engineering.communication.device_communication import communication_findings
    context = access.ProjectRepository().context()
    snapshot = context.snapshot()
    graph = {kind: {str(row['id']): row for row in snapshot[section]}
             for section, kind in access.SECTIONS.items()}
    findings = communication_findings(graph, include_legacy=a.get('include_legacy', True))
    return _validation({'valid': bool(graph['HardwareNode']) and not any(f['severity'] in {'ERROR', 'REVIEW'} for f in findings),
        'findings': findings, 'project_id': context.project_id, 'model_revision': context.revision,
        'mutation': 'NONE', 'scope': 'Functional model intent; physical routing, processing logic and current preflight require separate evidence.',
        'next_steps': ['Resolve existing canonical IDs and missing requirements.',
                       'Create/update through regular proposals; preserve encodings and recipient boundaries.',
                       'Validate and obtain human review before apply.',
                       'Recalculate routing/capacity and pass current preflight before a new simulation.']})


def _signal(a):
    return a.get("signal") or get_object("Signal", a["signal_id"])


def _ask_question(a):
    from backend.nis.agent.api.agent_response import AgentResponse
    from backend.nis.agent.api.agent_response import InteractiveQuestion
    from uuid import uuid4
    from backend.nis.agent.tools import conversation as conversation
    answered = conversation.snapshot(current_project_id()).get('answered_questions', {}).get(a['question_id'])
    if answered:
        return {'decision_already_answered': a['question_id'], 'answer': answered,
                'next_action': 'Continue using the persisted decision. A new requirement revision is needed to change it.'}
    options = [{**{key:value for key,value in option.items() if key != 'value'},
        'id':option.get('id') or option.get('value')} for option in a['options']]
    question = InteractiveQuestion(id=str(uuid4()), question=a['question'], description=a.get('question_description', ''),
        selection_mode='MULTI' if a.get('multiple') else 'SINGLE', options=options,
        recommended_options=a.get('recommended_options') or [], required=a.get('required', True),
        engineering_impact=a.get('engineering_impact', 'REQUIRED'))
    response = AgentResponse(type='MULTI_SELECT' if a.get('multiple') else 'SINGLE_SELECT', text=a['question'], question=question,
        metadata={'decision_key':a['question_id']})
    return {'agent_response':response.model_dump(mode='json', exclude_none=True)}


def _message_validation(a):
    reports = inspect_message_signals(a["signals"],a["message"])
    findings = [check for report in reports for check in report["checks"]]
    return _validation({"valid":not any(f["severity"] in {"ERROR","OPEN"} for f in findings),"findings":findings,"signals":reports})


def _capacity(a):
    return CapacityTimingService(current_project_id()).calculate(a.get("overrides"), persist=False)


def _network(a):
    networks = access.networks()
    item = next((n for n in networks if str(n.get("id")) == a["network_id"]), None)
    if item is None:
        raise NotFoundError("Netzwerk im aktiven Projekt nicht gefunden.")
    return item


def _frame(a):
    technology, size = a["technology"], a["payload_bytes"]
    payload = valid_payload_bytes(technology, size)
    if payload is None:
        raise ValueError(f"Nutzlast von {size} Byte überschreitet die Grenze für {technology}.")
    estimate = estimate_frame(technology, payload, a.get("parameters") or {})
    if estimate.is_generic_estimate:
        raise NotImplementedError(f'Kein technologiespezifisches Frame-Modell für {technology}. Eine generische Schätzung ist kein bestätigter Technologienachweis.')
    return {**estimate.to_dict(), "status": "VERIFIED" if estimate.transmission_time_available else "UNVERIFIED"}


def _empty_network_capacity(network):
    """Zero demand is evidenced only for a modeled, configured, unattached net."""
    from backend.nis.engineering.capacity.service import parameters_for_protocol
    from backend.nis.workflow.services.service import WorkflowStatusService
    parameters = WorkflowStatusService(current_project_id()).get()['parameters']
    resolved = parameters_for_protocol(network['technology'], parameters,
        network, network['id'], confirmed_parameters=parameters)
    frame = estimate_frame(network['technology'], 0, resolved)
    if frame.is_generic_estimate or not frame.transmission_time_available:
        return None
    if any(str(port.get('network_ref') or '') == network['id']
           for port in access.objects('HardwareNetworkInterface')):
        return None  # Missing route metrics on an attached net are not zero demand.
    if any(str((route.get('source') or {}).get('network_id') or '') == network['id']
           for route in access.routes()):
        return None
    limit = float(network.get('target_load_limit') or parameters.get('target_bus_load_percent') or 60)
    return {'network_id': network['id'], 'protocol': network['technology'],
            'average_load_percent': 0.0, 'capacity_margin_percent': 100.0,
            'target_margin_percent': limit, 'route_count': 0, 'capacity_verified': True,
            'status': 'VERIFIED', 'evidence_basis': 'CONFIGURED_UNATTACHED_NETWORK'}


def _network_capacity(a):
    network = _network(a)
    result = _capacity(a)
    metric = next((item for item in result["results"]["networks"] if item["network_id"]==a["network_id"]),None)
    if metric is None:
        metric = _empty_network_capacity(network)
    if metric is None:
        metric = {"network_id": a["network_id"], "protocol": network["technology"],
                  "average_load_percent": None, "capacity_margin_percent": None,
                  "target_margin_percent": None, "route_count": 0,
                  "capacity_verified": False, "status": "UNVERIFIED"}
    return {**metric,"findings":[item for item in result["findings"] if a["network_id"] in str(item)],"network":network}


def _available(a):
    result = _capacity(a)
    metrics = {item["network_id"]:item for item in result["results"]["networks"]}
    candidates = []
    for network in access.networks():
        if network["id"]==a.get("exclude_network_id"):
            continue
        if a.get("technology") and network.get("technology") != a["technology"]:
            continue
        metric = metrics.get(network["id"])
        if metric is None:
            metric = _empty_network_capacity(network)
        if not metric or metric.get("capacity_verified") is not True:
            continue
        if metric.get("target_margin_percent") is not None and metric["target_margin_percent"] >= a.get("required_load_percent",0):
            candidates.append({"network":network,"metrics":metric})
    return {"candidates":sorted(candidates,key=lambda item:item["metrics"]["average_load_percent"]),"required_load_percent":a.get("required_load_percent",0)}


def _interface_load(a):
    interface = get_object("HardwareNetworkInterface",a["interface_id"])
    messages = [item for item in access.objects("Message") if str(item.get("hardware_interface_id"))==a["interface_id"]]
    loads = [_load({"technology": interface["technology"], "payload_bytes": message.get("dlc") or 0,
                "cycle_ms": message.get("cycle_ms") or 10, "parameters": {"bitrate": interface.get("bitrate"), "data_bitrate": interface.get("data_bitrate")}})["load_percent"] for message in messages]
    load = sum(loads) if all(value is not None for value in loads) else None
    limit = float(interface.get("target_load_limit") or 60)
    return {"interface_id": a["interface_id"], "load_percent": load, "message_count": len(messages),
            "limit_percent": limit, "status": "UNVERIFIED" if load is None else "VERIFIED",
            "valid": load is not None and load <= limit}


def _load(a):
    frame = _frame(a)
    if frame["transmission_time_s"] is None:
        return {**frame, "load_percent": None, "valid": False}
    load = utilization_percent(frame["transmission_time_s"], a["cycle_ms"], a.get("multiplicity", 1))
    return {**frame, "load_percent": load, "valid": load <= 100}


def _technology_pack(a, *, persist: bool) -> dict:
    request = dict(a["request"])
    return DEFAULT_TECHNOLOGY_ONBOARDING.create_pack(request, persist=persist)


def _technology_readiness(a) -> dict:
    pack = DEFAULT_TECHNOLOGY_ONBOARDING.load_pack(a["technology_id"])
    validation = pack["files"]["validation.json"]
    return {
        "technology_id": pack["technology_id"],
        "status": validation["status"],
        "selected_simulation_scopes": validation.get("selected_simulation_scopes") or [],
        "readiness": validation["readiness"],
        "data_gaps": validation.get("data_gaps") or [],
        "findings": validation.get("findings") or [],
        "pack_sha256": pack["pack_sha256"],
    }


def _technology_parameter(a) -> dict:
    pack = DEFAULT_TECHNOLOGY_ONBOARDING.load_pack(a["technology_id"])
    validation = pack["files"]["validation.json"]
    parameter = str(a["parameter"])
    resolved = (validation.get("selected_parameters") or {}).get(parameter)
    return {
        "technology_id": pack["technology_id"],
        "parameter": parameter,
        "status": "RESOLVED" if resolved else "DATA_GAP",
        "value": resolved,
        "pack_sha256": pack["pack_sha256"],
    }


def _identifier(a):
    interface = get_object("Interface", a["interface_id"])
    used = set()
    for message in access.objects("Message"):
        if str(message.get("interface_id")) == str(interface["id"]) and message.get("message_id_hex"):
            used.add(int(str(message["message_id_hex"]), 16))
    maximum = 0x1FFFFFFF if a.get("extended") else 0x7FF
    candidate = next((value for value in range(a.get("start", 0x100), maximum+1) if value not in used), None)
    if candidate is None:
        return ToolResult(success=False, status=ToolStatus.CAPACITY_EXCEEDED, findings=[{"message": "Kein freier Identifier."}])
    return {"message_id_hex": hex(candidate), "reserved": False, "requires_validation_at_apply": True}


def _route_proposal(a):
    data = a.get("route")
    if data:
        routes = [data]
    else:
        with routing_candidate_batch(RoutingGenerationService()) as service:
            routes = [service.generate_route(source_node_id=a["source_node_id"],
                        destination_node_id=target, message_id=a.get("message_id")) for target in a["destination_node_ids"]]
    return proposals.create("ROUTING", [{"object_type": "RoutingEntry", "data": route} for route in routes],
                            a.get("prompt") or "Technisch geeignete Routen vorschlagen.")


def _rank(a):
    validated = []
    for route in a["routes"]:
        result = RoutingValidator().validate(route, exclude_route_id=route.get("id"))
        if result["valid"]:
            validated.append({**route, "validation": result, "validation_status": "VALID"})
    result = MLInferenceService().rank_routes(validated)
    return {**result, "rejected_count": len(a["routes"])-len(validated),
            "explanation_context": MLInferenceService().explain_for_qwen(result)}


def _update(a):
    return proposals.create("OBJECT_UPDATE", [{"object_type": a["object_type"], "object_id": a["object_id"],
        "action": "UPDATE", "data": a["changes"]}], a["rationale"])


def _create_objects(a):
    """Use the same canonical validators and review boundary as the model UI."""
    changes = []
    for item in a['objects']:
        if set(item) - {'object_type', 'local_ref', 'data'}:
            raise ValueError('Anlagevorschläge erlauben nur object_type, local_ref und data.')
        if item.get('object_type') not in ENTITY_SPECS:
            raise ValueError('Unbekannter kanonischer Objekttyp.')
        if not isinstance(item.get('data'), dict):
            raise ValueError('Objektdaten fehlen.')
        fields = set(BASE_COLUMNS) | set(ENTITY_SPECS[item['object_type']].own_columns)
        unknown = set(item['data']) - fields
        if unknown:
            raise ValueError('Unbekannte oder nicht editierbare Felder: ' + ', '.join(sorted(unknown)))
        changes.append({**item, 'action': 'CREATE'})
    proposal = proposals.create('MODEL_OBJECT_CREATION', changes, a['rationale'])
    return proposals.validate(proposal['proposal_id'])


def _delete(a):
    impact = proposals.impact(a["object_type"], a["object_id"])
    return proposals.create("OBJECT_DELETE", [{"object_type": a["object_type"], "object_id": a["object_id"],
        "action": "DELETE", "impact_analysis": impact}], a["rationale"], evidence=[impact])


def _workloads():
    return EngineeringWorkloadOrchestrator(current_project_id())


def _workload_review(a):
    service = _workloads()
    workload = service.get_workload(a["workload_id"])
    if workload["status"] != "READY_FOR_REVIEW":
        return ToolResult(success=False, status=ToolStatus.BLOCKED, data=service.progress(a["workload_id"]),
                          findings=[{"message": "Workload ist noch nicht vollständig validiert."}])
    pending = [item for item in service.list_workload_objects(a["workload_id"]) if not item.get("canonical_id")]
    from backend.nis.engineering import proposals as store
    ids = sorted({str(item["proposal_id"]) for item in pending if item.get("proposal_id")})
    for identifier in ids:
        existing = store.get_proposal(identifier)
        if existing.get("engineering_contract"):
            return {"workload": service.progress(a["workload_id"]), "proposals": [proposals.get(identifier)]}
    if not pending:
        return {"workload": service.progress(a["workload_id"]), "proposals": []}
    proposal = proposals.create("WORKLOAD_RESULT", [{"object_type":item["definition"].get("object_type") or workload["target_object"],
        "data":{key:value for key,value in item["definition"].items() if key not in
            {"object_type","resource","canonical_id","approval_state","review_state","source","created_by"}}} for item in pending],
        workload["prompt"],workload_id=a["workload_id"],evidence=[{"workload_id":a["workload_id"],"requested":workload["requested_total"],"valid":workload["valid_count"]}])
    for index,item in enumerate(pending):
        service.attach_object_to_proposal(item,proposal,index)
    for identifier in ids:
        store._update_proposal_row(identifier,status="SUPERSEDED",actor="engineering-review-consolidation")
    return {"workload":service.progress(a["workload_id"]),"proposals":[proposals.validate(proposal["proposal_id"])]}


def _simulation(a, action):
    from backend.nis.agent.tools import simulation_gateway as simulation_gateway
    workflow = WorkflowStatusService(current_project_id())
    if action == "snapshot":
        from backend.nis.engineering.simulation import prepare_workflow_simulation_config
        return workflow.create_simulation_snapshot(prepare_workflow_simulation_config(a.get("configuration") or {}, current_project_id()),
                                                   metadata_only=bool(a.get("metadata_only", False)))
    if action == "start":
        from backend.nis.agent.tools.runtime import PostCommitAction
        return PostCommitAction(lambda:simulation_gateway.start(a["snapshot_id"]),lambda:None)
    # Poll only job state. Completed model traces belong to the explicit results
    # import; returning them on the first completed poll can dwarf the simulation.
    item = (simulation_gateway.stop(a["job_id"]) if action == "stop"
            else simulation_gateway.job(a["job_id"], metadata=True) if action == "status"
            else simulation_gateway.job(a["job_id"]))
    if item is None:
        raise NotFoundError("Simulation im aktiven Projekt nicht gefunden.")
    return item.get("result") or {"status": item["status"]} if action == "results" else item


def register_tools():
    if TOOLS:
        return
    from backend.nis.agent.tools.hardware_request import prepare_hardware_request
    register("prepare_hardware_request", "Einfachen einzelnen ECU-/Controller-/PLC-Auftrag ohne Technikannahmen als validierten Hardwarevorschlag vorbereiten; bestehende identische Anforderung wiederverwenden.", P.GENERATE_PROPOSAL, prepare_hardware_request, prompt=PROMPT)
    register("inspect_project", "Aktiven Workflow und Projektstand lesen.", P.READ_MODEL, _inspect_project)
    register("inspect_spatial_architecture", "Raumcluster, Einbauorte, Quellen, offene Zuordnungen und lokale Buskonflikte branchenübergreifend prüfen; query grenzt Gerätedetails ein.", P.READ_MODEL, _spatial_architecture, query=(str, ''))
    register("inspect_object", "Kanonisches Objekt lesen. object_id muss eine vorhandene UUID aus search_model sein, niemals ein Name. Für allgemeine Begriffsfragen keinen Objektabruf verwenden.", P.READ_MODEL, lambda a: get_object(a["object_type"], a["object_id"]), object_type=(CanonicalObjectType, ...), object_id=(str, Field(pattern=r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')))
    for name, kind in {"inspect_function":"Function", "inspect_hardware":"HardwareNode", "inspect_function_interface":"Interface", "inspect_hardware_interface":"HardwareNetworkInterface", "inspect_signal":"Signal", "inspect_message":"Message"}.items():
        register(name, f"Vorhandenes {kind} im aktiven Projekt lesen. UUID zuerst mit search_model ermitteln; keine Namen als IDs verwenden.", P.READ_MODEL, lambda a, k=kind: get_object(k,a["object_id"]), object_id=(str, Field(pattern=r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')))
    register("inspect_network", "Kanonisches Netzwerk lesen.", P.READ_MODEL, _network, network_id=ID)
    register("inspect_route", "Kanonische Route lesen.", P.READ_MODEL, lambda a: get_route(a["route_id"]), route_id=ID)
    register("inspect_findings", "Projektfindings aus vorhandenen Analysediensten lesen.", P.READ_MODEL, lambda a: IntelligenceService(current_project_id()).assess(persist=False))
    register("resolve_network_technology", "Netzwerk- oder Protokollnamen gegen Built-ins, gelernte Aliase, Revisionen und ähnliche Kandidaten auflösen; ändert kein Projekt.", P.READ_MODEL,
             lambda a: DEFAULT_TECHNOLOGY_ONBOARDING.resolve(a["technology"], requested_revision=a.get("revision")),
             technology=TEXT, revision=(str | None, None))
    register("research_network_technology", "Research-Plan aus Discovery-Triggern erstellen und konfigurierte sichere Research-Provider ausführen; unbekannte Werte bleiben DATA_GAP.", P.READ_MODEL,
             lambda a: DEFAULT_TECHNOLOGY_ONBOARDING.research(a["technology"], triggers=a["triggers"]),
             technology=TEXT, triggers=(list[str], Field(default_factory=lambda: ["unknown_protocol"], min_length=1, max_length=8)))
    register("validate_technology_pack", "Strukturierte technische Quellen, Einheiten, Revisionen, Konflikte und Simulation Readiness ohne Persistenz prüfen.", P.VALIDATE,
             lambda a: _technology_pack(a, persist=False), request=OBJECT)
    register("persist_technology_pack", "Validiertes oder vorläufiges allgemeines Technology Pack versioniert speichern; ändert kein Projekt und registriert noch keinen Generator.", P.ADMIN,
             lambda a: _technology_pack(a, persist=True), request=OBJECT)
    register("inspect_technology_simulation_readiness", "Readiness und DATA_GAPs eines gespeicherten Technology Packs je Simulationsumfang lesen.", P.READ_MODEL,
             _technology_readiness, technology_id=TECHNOLOGY)
    register("resolve_technology_parameter", "Einen normalisierten Parameter mit Einheit und Provenienz aus einem gespeicherten Technology Pack lesen.", P.READ_MODEL,
             _technology_parameter, technology_id=TECHNOLOGY, parameter=TEXT)
    register("register_technology_pack", "Ein konfliktfreies validiertes Technology Pack in den allgemeinen NIS Knowledge Core aufnehmen; überschreibt keine Built-ins und ändert kein Projekt.", P.ADMIN,
             lambda a: DEFAULT_TECHNOLOGY_ONBOARDING.register_pack(a["technology_id"]), technology_id=TECHNOLOGY)
    register("get_logical_node_address", "Logische Diagnoseadresse eines HardwareNode lesen.", P.READ_MODEL,
             lambda a: AddressResolutionService(namespace=a["namespace"]).resolve_address(a["hardware_id"]),
             hardware_id=ID, namespace=(str, "PROJECT"))
    register("resolve_logical_node_address", "Diagnoseadresse in HardwareNode, Interfaces und Netze auflösen.", P.READ_MODEL,
             lambda a: AddressResolutionService(namespace=a["namespace"]).resolve(a["address"]),
             address=(str | int, ...), namespace=(str, "PROJECT"))
    register("find_free_logical_node_address", "Nächste freie Diagnoseadresse ausschließlich im Python-Allocator ermitteln.", P.READ_MODEL,
             lambda a: LogicalNodeAddressAllocator(namespace=a["namespace"]).find_next_free_address().to_dict(),
             namespace=(str, "PROJECT"))
    register("validate_logical_node_address", "Diagnoseadresse gegen Projektpolicy, Reservierungen und Eindeutigkeit prüfen.", P.VALIDATE,
             lambda a: _validation(LogicalNodeAddressAllocator(namespace=a["namespace"]).validate_address(a["address"], node_id=a.get("hardware_id"))),
             address=(str | int, ...), hardware_id=(str | None, None), namespace=(str, "PROJECT"))
    register("allocate_logical_node_address", "Freie oder explizite Diagnoseadresse serverseitig atomar zuweisen.", P.APPLY_APPROVED_PROPOSAL,
             lambda a: LogicalNodeAddressAllocator(namespace=a["namespace"]).assign_address(
                 a["hardware_id"], a.get("address"), assignment_mode=a["assignment_mode"], actor=a.get("_actor")
             ), hardware_id=ID, address=(str | int | None, None), assignment_mode=(str, "AUTO"), namespace=(str, "PROJECT"))
    register("resolve_route_by_address", "Kanonische Routen zwischen zwei logischen Diagnoseadressen auflösen.", P.READ_MODEL,
             lambda a: {"items": AddressResolutionService(namespace=a["namespace"]).resolve_routes(a["source_address"], a["destination_address"])},
             source_address=(str | int, ...), destination_address=(str | int, ...), namespace=(str, "PROJECT"))
    register("search_model", "Objekte über Typen hinweg nach Namen suchen.", P.READ_MODEL, lambda a: {"items": [
        {**item,"object_type":kind} for kind in ([a["object_type"]] if a.get("object_type") else ENTITY_SPECS)
        for item in access.objects(kind) if a["query"].casefold() in str(item.get("name", "")).casefold()][:a["limit"]]}, query=(str,Field(default="",max_length=2000)), object_type=(CanonicalObjectType|None,None), limit=LIMIT)
    register("expand_requirement", "Anforderung fachlich expandieren; Annahmen und offene Entscheidungen sichtbar halten.", P.READ_MODEL, generation.expand, prompt=PROMPT, domain=(str|None,None))
    register("resolve_generation_rules", "Branche und Bustypen einer Aufgabe getrennt erkennen und den passenden, registry-basierten Erzeugungspfad mit Findings erklären.",
             P.READ_MODEL, inspect_generation_rules, prompt=PROMPT,
             industry=(str | None, None), bus_types=(list[str], Field(default_factory=list, max_length=64)))
    register("inspect_generation_experience", "Ausschließlich menschlich geprüfte und angewendete oder abgelehnte Generatorentscheidungen als unverbindliche Erfahrung abrufen; aktuelle Registry und Validierung bleiben maßgeblich.",
             P.READ_MODEL, lambda a: GenerationExperienceService().inspect(a), prompt=PROMPT,
             industry=(str | None, None), bus_types=(list[str], Field(default_factory=list, max_length=64)))
    for name in ["generate_functions", "generate_function_structure", "decompose_function"]:
        register(name, "Funktionen aus der Anforderung als gemeinsamen Proposal erzeugen.", P.GENERATE_PROPOSAL,
                 lambda a,n=name: generation.functions({**a,"decompose":n=="decompose_function"}), prompt=PROMPT, hardware_id=(str|None,None),
                 new_hardware=(dict[str, str]|None, None), status_technology=(str|None, None),
                 status_cycle_ms=(float|None, Field(default=None, gt=0, le=3600000)),
                 count=(int|None,Field(default=None,ge=1,le=100)), domain=(str|None,None))
    register("generate_function_interfaces", "Logische Interfaces einer Funktion vorschlagen.", P.GENERATE_PROPOSAL, generation.interfaces, function_id=ID, count=COUNT, technology=TECHNOLOGY, name=(str,"Interface"))
    for name in ["generate_hardware_interfaces", "create_hardware_interface_proposal"]:
        register(name, "Physische Hardware-Schnittstellen vorschlagen.", P.GENERATE_PROPOSAL, lambda a:generation.interfaces(a,physical=True), hardware_id=ID, count=COUNT, technology=TECHNOLOGY, name=(str,"Port"))
    for name,kind in [("generate_status_models","StatusModel"),("generate_data_objects","DataObject")]:
        register(name, "Fachliches Modell aus der Anforderung vorschlagen.", P.GENERATE_PROPOSAL, lambda a,k=kind:generation.data_models(a,k), prompt=PROMPT, domain=(str|None,None))
    for name in ["classify_device", "get_device_class_profile", "get_device_capabilities", "inspect_hardware_capabilities"]:
        register(name, "Geräteklasse und Fähigkeiten mit dem Python-Register bestimmen.", P.READ_MODEL, _device, device=(dict[str,Any]|None,None), hardware_id=(str|None,None))
    register("generate_device_capabilities", "Bestimmte Gerätefähigkeiten zur Freigabe vorschlagen.", P.GENERATE_PROPOSAL,
             lambda a:_update({"object_type":"HardwareNode","object_id":a["hardware_id"],"changes":{"hardware_information":{**(get_object("HardwareNode",a["hardware_id"]).get("hardware_information") or {}),"capability_profile":_device(a)}},"rationale":"Gerätefähigkeiten aus dem Klassenregister übernehmen."}), hardware_id=ID)
    register("validate_device_classification", "Klasse, Typisierung und Datenkomplexität prüfen.", P.VALIDATE, lambda a:_validation(dict(zip(("valid","message"),DeviceClassificationRegistry().validate_combination(**a["classification"])))), classification=OBJECT)
    for name in ["classify_signal_semantics", "classify_semantics"]:
        register(name, "Semantik anhand der Ontologie und Evidenz klassifizieren.", P.READ_MODEL, lambda a:SemanticClassificationService().classify(a["object"]), object=OBJECT)
    register("calculate_signal_bit_length", "Bitbedarf aus der Signaldefinition berechnen.", P.READ_MODEL, lambda a:{"required_bits":required_signal_bits(a["signal"])}, signal=OBJECT)
    register("resolve_signal_encoding", "Encoding und darstellbaren Wertebereich prüfen.", P.READ_MODEL, lambda a:inspect_signal(a["signal"],a.get("message")), signal=OBJECT, message=OPTIONAL_OBJECT)
    register("resolve_signal_emulator", "Physikalisches oder Statusmodell über den bestehenden ML-Dienst auswählen.", P.READ_MODEL, lambda a:MLInferenceService().select_physical_model(a["signal"]), signal=OBJECT)
    register("validate_signal", "Signal einschließlich Nutzlastgrenze prüfen.", P.VALIDATE, lambda a:_validation(inspect_signal(a["signal"],a.get("message"))), signal=OBJECT, message=OPTIONAL_OBJECT)
    register("find_similar_signals", "Signale mit gleicher Einheit oder ähnlichem Namen finden.", P.READ_MODEL, lambda a:{"items":[s for s in access.objects("Signal") if a["query"].casefold() in s["name"].casefold() or (a.get("unit") and s.get("unit")==a["unit"])][:a["limit"]]}, query=TEXT, unit=(str|None,None), limit=LIMIT)
    register("map_function_to_hardware", "Hardwarezuordnung einer Funktion vorschlagen.", P.GENERATE_PROPOSAL, generation.mapping, function_id=ID, hardware_id=ID)
    register("validate_function_mapping", "Existenz und Zuordnung der Funktion prüfen.", P.VALIDATE, lambda a:_validation({"valid":str(get_object("Function",a["function_id"])["hardware_node_id"])==a["hardware_id"],"hardware":get_object("HardwareNode",a["hardware_id"])}), function_id=ID, hardware_id=ID)
    register("get_function_interfaces", "Alle logischen Interfaces der Funktion lesen.", P.READ_MODEL, lambda a:{"items":[i for i in access.objects("Interface") if str(i.get("function_id"))==a["function_id"]]}, function_id=ID)
    packing_fields=dict(signals=ITEMS,technology=TECHNOLOGY,function_id=(str|None,None),hardware_id=(str|None,None),cycle_ms=(float,10.0))
    for name in ["group_signals_for_messages","pack_message","pack_function_messages"]:
        register(name, "Signale nach Funktion, Zyklus und Empfängern gruppieren und Nutzlastgrenzen einhalten.", P.READ_MODEL, generation.packed, **packing_fields)
    register("generate_messages", "Gepackte Nachrichten und Signale als Proposal erzeugen.", P.GENERATE_PROPOSAL, generation.messages, interface_id=ID,signals=ITEMS,prompt=(str,"Signale packen."))
    register("calculate_message_payload", "Nutzlastgröße aus Signalbelegung berechnen.", P.READ_MODEL, lambda a:{"packed_messages":generation.packed(a)}, **packing_fields)
    register("allocate_message_identifier", "Freien Identifier ermitteln; Reservierung erst bei Apply.", P.READ_MODEL, _identifier, interface_id=ID,extended=(bool,False),start=(int,256))
    register("validate_message", "Signalüberlappung und Payload prüfen.", P.VALIDATE, _message_validation,message=OBJECT,signals=ITEMS)
    register("validate_device_communication", "Aktuelle Sensor-Verarbeiter-Ausgang-Empfänger-Aktor-Ketten jeder Branche lesen und prüfen. Alle deklarierten Eingänge, getrennte Objektdaten und explizite Befehle prüfen; Altverträge als Reviewbedarf ausweisen. Keine Modellmutation; fehlende Angaben über reguläre Vorschläge/Freigabe ergänzen. Liefert Projekt und Modellrevision; belegt keine physische Übertragung oder echte Erkennung.", P.VALIDATE, _communication_validation, include_legacy=(bool, True))
    frame_fields=dict(technology=TECHNOLOGY,payload_bytes=(int,Field(ge=0,le=65535)),parameters=OPTIONAL_OBJECT)
    register("calculate_message_size", "Technologiespezifische Framegröße und Sendezeit berechnen.", P.READ_MODEL,_frame,**frame_fields)
    register("calculate_bus_load", "Technologiespezifische Buslast berechnen.", P.READ_MODEL,_load,**frame_fields,cycle_ms=(float,Field(gt=0)),multiplicity=(int,Field(default=1,ge=1,le=100000)))
    register("calculate_capacity","Kapazität und Timing berechnen; kanonische Eingaben als aktuellen Prüfsnapshot speichern.",P.VALIDATE,lambda a:CapacityTimingService(current_project_id()).calculate(a.get("overrides"),persist=not bool(a.get("overrides"))),overrides=OPTIONAL_OBJECT)
    register('inspect_message_timing', 'Eine benannte kanonische Nachricht mit aktueller berechneter E2E-Latenz, Frist und Teilzeiten untersuchen; keine Trace-Messung behaupten.',
             P.READ_MODEL, timing_diagnosis.inspect_message_timing, request=PROMPT)
    register('inspect_communication_path', 'Bestehenden gerichteten Funktionspfad mit aktuellen berechneten Laufzeiten lesen; keine Objekte erzeugen oder beobachtete Transaktionen erfinden.',
             P.READ_MODEL, communication_path.inspect_communication_path, source_ref=TEXT, target_ref=TEXT)
    register("calculate_network_load","Last des gewählten Netzwerks berechnen.",P.READ_MODEL,_network_capacity,network_id=ID,overrides=OPTIONAL_OBJECT)
    register("validate_network","Kapazität des gewählten Netzwerks validieren.",P.VALIDATE,lambda a:_validation((lambda metric:{**metric,"valid":metric["status"] not in {"FAIL","OVERLOAD","CRITICAL"}})(_network_capacity(a))),network_id=ID,overrides=OPTIONAL_OBJECT)
    register("calculate_interface_load","Last aus den tatsächlich zugeordneten Nachrichten berechnen.",P.READ_MODEL,_interface_load,interface_id=ID)
    register("validate_interface_capacity","Last der physischen Schnittstelle gegen ihr Ziel prüfen.",P.VALIDATE,lambda a:_validation(_interface_load(a)),interface_id=ID)
    for name in ["find_available_capacity","find_alternative_network"]:
        register(name,"Technologisch passende Netze mit ausreichender Reserve suchen.",P.READ_MODEL,_available,technology=(str|None,None),exclude_network_id=(str|None,None),required_load_percent=(float,Field(default=0,ge=0,le=100)))
    register("create_network_proposal", "Neues Netzwerk im Topologiemodell vorschlagen.", P.GENERATE_PROPOSAL,generation.network,name=TEXT,network_id=(str|None,None),technology=TECHNOLOGY,configuration=OPTIONAL_OBJECT)
    register("assign_network_to_interface", "Physische Schnittstelle einem vorhandenen Netzwerk zuordnen.", P.GENERATE_PROPOSAL,
             lambda a:_update({"object_type":"HardwareNetworkInterface","object_id":a["interface_id"],"changes":{"network_ref":_network(a)["id"]},"rationale":"Netzwerkzuordnung vorschlagen."}),interface_id=ID,network_id=ID)
    register("allocate_message_to_hardware_interface", "Nachricht einem physischen Interface zuordnen.", P.GENERATE_PROPOSAL,
             lambda a:_update({"object_type":"Message","object_id":a["message_id"],"changes":{"hardware_interface_id":str(get_object("HardwareNetworkInterface",a["interface_id"])["id"])},"rationale":"Physisches Interface für Nachricht vorschlagen."}),message_id=ID,interface_id=ID)
    register("find_route_candidates", "Graphbasierte Routen zwischen zwei Hardwareknoten suchen.", P.READ_MODEL, lambda a:RoutingGenerationService().find_candidate_paths(a["source_node_id"],a["destination_node_id"],limit=a["limit"]),source_node_id=ID,destination_node_id=ID,limit=LIMIT)
    register("validate_route", "Route durch Python-Regeln validieren.", P.VALIDATE,lambda a:_validation(RoutingValidator().validate(a["route"],exclude_route_id=a["route"].get("id"))),route=OBJECT)
    register("calculate_route_metrics", "Routing-Metriken mit dem bestehenden Validator berechnen.", P.READ_MODEL,lambda a:RoutingValidator().validate(a["route"])["metrics"],route=OBJECT)
    for name in ["rank_routes","rank_candidates"]:
        register(name,"Nur Python-validierte Routen bewerten; Evidenz für Erklärung bereitstellen.",P.READ_MODEL,_rank,routes=ITEMS)
    register("create_route_proposal","Eine Route zur Prüfung vorschlagen.",P.GENERATE_PROPOSAL,_route_proposal,route=OBJECT,prompt=(str,"Route vorschlagen."))
    register("generate_routing","Routen für Sender und Empfänger vorschlagen.",P.GENERATE_PROPOSAL,_route_proposal,source_node_id=ID,destination_node_ids=(list[str],Field(min_length=1,max_length=100)),message_id=(str|None,None),prompt=(str,"Routing erzeugen."))
    for name in ["generate_simulation_scenario","generate_fault_scenario_proposal"]:
        register(name,"Szenario als freizugebenden Vorschlag erzeugen.",P.GENERATE_PROPOSAL,generation.scenario,scenario=OBJECT,prompt=(str,"Szenario vorschlagen."))
    from backend.nis.agent.tools import function_blocks
    register("inspect_function_block_standards", "Gemeinsamen Funktionsbaukasten aus dem bestehenden SignalBehaviorRegistry lesen. Standards werden mit expliziten Signalbindungen, vollständigen Wahrheitstabellen und Review übernommen.",
             P.READ_MODEL, function_blocks.inspect_standards, standard_id=(str | None, None), include_source=(bool, False))
    register("inspect_logic_expression", "Geklammerte boolesche Entscheidung als Graph prüfen. UND/ODER/NICHT, XOR, NAND, NOR, XNOR, IMPLIES, SELECT und JOIN(N, A, B, ...): genau N wahre Operanden, N als ganzzahliger Modellparameter; keine Modelländerung.",
             P.READ_MODEL, function_blocks.inspect_logic, expression=TEXT)
    register("inspect_function_block_context", "Aktuelle kanonische ECU-Funktion, Eingänge, Ausgang, Parameter und Modellrevision für lokal generierten Code lesen.",
             P.READ_MODEL, function_blocks.inspect_context, signal_id=ID)
    register("generate_function_block_proposal", "Das konfigurierte lokale Modell erzeugt ausführbaren Simulationscode für eine Klasse-3/4-Funktion. Explizite Anforderungen, Signalbindungen, Parameter und Modellrevision erforderlich; bestehender Review-/Apply-Pfad bleibt verbindlich.",
             P.GENERATE_PROPOSAL, function_blocks.generate_proposal, signal_id=ID, model_revision=TEXT,
             requirements=TEXT, input_bindings=OBJECT, parameter_values=OBJECT, verification_cases=ITEMS,
             standard_id=(str | None, None), logic_expression=(str | None, None),
             on_invalid=(Literal['hold_output','fallback'], ...), invalid_output=(float | bool, ...))
    register("generate_signal_behavior_proposal","Signalverhalten zur Prüfung vorschlagen.",P.GENERATE_PROPOSAL,lambda a:proposals.create("SIGNAL_BEHAVIOR",[{"object_type":"SignalBehavior","data":a["behavior"]}],a["rationale"]),behavior=OBJECT,rationale=TEXT)
    register("validate_simulation_preflight","Verbindliche Vorprüfung vor einem Simulationslauf durchführen.",P.VALIDATE,lambda a:_validation(PreflightService(current_project_id()).run()))
    register("create_simulation_snapshot","Validierten unveränderlichen Simulationsstand erzeugen.",P.RUN_SIMULATION,lambda a:_simulation(a,"snapshot"),configuration=OPTIONAL_OBJECT,metadata_only=(bool,False))
    register("start_simulation","Einen validierten Snapshot einmalig starten.",P.RUN_SIMULATION,lambda a:_simulation(a,"start"),snapshot_id=ID)
    for name,action in [("get_simulation_status","status"),("stop_simulation","stop"),("get_simulation_results","results")]:
        register(name,"Projektgebundenen Simulationslauf lesen oder stoppen.",P.RUN_SIMULATION,lambda a,x=action:_simulation(a,x),job_id=ID)
    trace_fields=dict(job_id=(str|None,None),events=(list[dict[str,Any]]|None,None))
    time_fields = dict(job_id=(str|None,None), session_id=(str|None,None),
                       time_s=(float,Field(ge=0)), time_basis=(str|None,None))
    register('resolve_trace_time', 'Gemeinsame Zeitposition der Trace-Ansichten prüfen; keine unbekannten Uhren umrechnen.',
             P.ANALYZE_TRACE, analysis.resolve_trace_time, **time_fields)
    register('resolve_trace_event_context', 'Genaues Ereignis und Modellreferenzen der synchronisierten Trace-Auswahl lesen.',
             P.ANALYZE_TRACE, analysis.resolve_trace_event_context, **time_fields, event_id=ID)
    for name in ('inspect_trace_session', 'get_trace_metadata'):
        register(name, 'Projektgebundene Import-, Simulations- oder ausdrücklich gewählte Golden-Trace-Quelle mit Zeitbasis und vollständiger Ereigniszahl lesen.',
                 P.ANALYZE_TRACE, analysis.inspect_trace_session, job_id=(str|None,None), session_id=(str|None,None), golden=(bool,False))
    for name,handler in [("load_trace",analysis.window),("get_trace_window",analysis.window),("analyze_trace",analysis.analyze),("find_trace_root_cause",analysis.root_cause),("find_anomalies",analysis.analyze)]:
        import_fields = dict(session_id=(str|None,None), query=(str,Field(default='',max_length=2000))) if handler == analysis.window else {}
        register(name,"Projektgebundene Trace-Ereignisse auswerten. Job-/Import-Fenster: next_cursor als cursor fortsetzen; offset nur für Inline-Ereignisse.",P.ANALYZE_TRACE,handler,**trace_fields,**import_fields,start_s=(float,0.0),end_s=(float,1e12),limit=LIMIT,offset=(int,Field(default=0,ge=0)),cursor=(int,Field(default=0,ge=0)),configuration=OPTIONAL_OBJECT)
    register("correlate_signals","Signalreihen auf gemeinsamen Zeitpunkten korrelieren.",P.ANALYZE_TRACE,analysis.correlate,**trace_fields,signal_names=(list[str]|None,None))
    register("compare_golden_trace","Trace mit einem Golden Trace vergleichen.",P.ANALYZE_TRACE,analysis.compare,**trace_fields,golden_job_id=(str|None,None),golden_events=(list[dict[str,Any]],Field(default_factory=list)))
    for name in ["classify_trace_fault","classify_fault"]:
        register(name,"Trace-Fehler über den ML-Fachdienst klassifizieren.",P.ANALYZE_TRACE,lambda a:MLInferenceService().classify_fault(a["trace"]),trace=OBJECT)
    register("evaluate_architecture","Kanonische Architektur bewerten.",P.VALIDATE,lambda a:IntelligenceService(current_project_id()).assess(persist=False))
    register("assess_intelligence","Data Science & Intelligence als aktuellen Workflow-Nachweis speichern.",P.VALIDATE,
             lambda a:IntelligenceService(current_project_id()).assess(persist=True))
    for name in ["find_graph_gaps","find_single_points_of_failure"]:
        register(name,"Graphlücken und Ausfallpunkte aus kanonischen Routen ermitteln.",P.READ_MODEL,lambda a:analysis.graph_analysis())
    register("describe_model_object_fields", "Editierbare Felder, Pflichtangaben und erlaubte Werte des kanonischen Modells vor einer Anlage lesen.", P.READ_MODEL,
             lambda a: {'object_type': a['object_type'], 'fields': list(BASE_COLUMNS) + list(ENTITY_SPECS[a['object_type']].own_columns),
                        'required': ['name', *ENTITY_SPECS[a['object_type']].required], 'enum_fields': ENTITY_SPECS[a['object_type']].enum_fields or {},
                        'json_fields': sorted(ENTITY_SPECS[a['object_type']].json_columns)}, object_type=(CanonicalObjectType, ...))
    register("create_objects_via_proposal", "Kanonische Modellobjekte gemeinsam anlegen lassen: object_type, lokale Referenz local_ref und vollständige data; Verweise innerhalb des Vorschlags als $local_ref. Felder mit describe_model_object_fields lesen. Validiert den konkreten Vorschlag. Übernahme ausschließlich nach menschlicher Freigabe.", P.GENERATE_PROPOSAL, _create_objects, objects=ITEMS, rationale=TEXT)
    register("update_object_via_proposal","Versionierte Änderung als Proposal erzeugen.",P.GENERATE_PROPOSAL,_update,object_type=TEXT,object_id=ID,changes=OBJECT,rationale=TEXT)
    register("delete_object_via_impact_analysis","Löschung mit Auswirkungsanalyse ausschließlich vorschlagen. Erst menschliches Review und autorisiertes Apply löschen das Objekt.",P.GENERATE_PROPOSAL,_delete,object_type=TEXT,object_id=ID,rationale=TEXT)
    register("inspect_proposal","Gemeinsamen Proposal-Vertrag lesen.",P.READ_MODEL,lambda a:proposals.get(a["proposal_id"]),proposal_id=ID)
    register("validate_proposal","Proposal und referenzierten Modellstand validieren.",P.VALIDATE,lambda a:proposals.validate(a["proposal_id"]),proposal_id=ID)
    register("apply_approved_proposal","Ausschließlich menschlich freigegebenen, aktuellen Proposal atomar anwenden.",P.APPLY_APPROVED_PROPOSAL,lambda a:proposals.apply(a["proposal_id"],actor=a["_actor"],trace_id=a["_trace_id"]),proposal_id=ID)
    register("generate_wizard_model", "Bestätigte Wizard-Spezifikation mit den Branchenvorlagen in einen prüfbaren Modellvorschlag umsetzen.", P.GENERATE_PROPOSAL, wizard_generation.generate, prompt=PROMPT)
    register("generate_wizard_routing", "Bestätigten Systemcluster-Graph deterministisch in einen prüfbaren Routing-Vorschlag umsetzen.", P.GENERATE_PROPOSAL, wizard_generation.generate_routing, prompt=PROMPT)
    register("generate_wizard_communication_contract", "Fehlende Kommunikationsabsichten als prüfbare Modelländerung ergänzen.", P.GENERATE_PROPOSAL, wizard_generation.generate_communication_contract, prompt=PROMPT)
    register("generate_wizard_network", "Freigegebene Wizard-Routen deterministisch in eine prüfbare physische Netzwerktopologie umsetzen.", P.GENERATE_PROPOSAL, wizard_generation.generate_network_topology, prompt=PROMPT)
    register("generate_wizard_parameters", "Technologieabhängige Wizard-Defaults speichern oder vorhandene vollständige Projektwerte ohne Strukturänderung erneut auslegen.", P.VALIDATE, wizard_generation.generate_parameters, prompt=PROMPT, sizing_only=(bool, Field(default=False)))
    register("plan_capacity_remediation", "Überlastete physische Zweige paketweise analysieren und gegen freie Bussegmente sowie geeignete Technologien planen.", P.READ_MODEL, wizard_generation.plan_capacity_remediation, prompt=PROMPT)
    register("generate_capacity_network_repair", "Segmentanzahl automatisch aus Last bestimmen, vorhandene Ressourcen zuerst nutzen und zusätzlichen Bedarf als prüfbaren Topologie-Vorschlag ausweisen; explizite harte Grenzen bleiben verbindlich.", P.GENERATE_PROPOSAL, wizard_generation.generate_capacity_network_repair, prompt=PROMPT)
    register("create_workload","Messbaren Auftrag mit Sollzahlen planen und speichern.",P.GENERATE_PROPOSAL,lambda a:_workloads().create_workload(a["request"]),request=OBJECT)
    register("generate_signals","Signalauftrag durch vorhandenen Workload-Generator planen.",P.GENERATE_PROPOSAL,lambda a:_workloads().create_workload({**a["request"],"workload_type":"SIGNAL_GENERATION"}),request=OBJECT)
    for name,method in [("start_workload","start_workload"),("validate_workload","validate_workload"),("repair_workload","retry_invalid"),("generate_missing","generate_missing"),("inspect_workload","get_workload"),("get_workload_progress","progress")]:
        register(name,"Bestehenden Workload-Kern für Ausführung, Reparatur oder Fortschritt verwenden.",P.READ_MODEL if name.startswith(("inspect","get_")) else P.GENERATE_PROPOSAL,lambda a,m=method:getattr(_workloads(),m)(a["workload_id"]),workload_id=ID)
    register("prepare_workload_review","Vollständig validierten Workload in den gemeinsamen Review-Vertrag übernehmen.",P.GENERATE_PROPOSAL,_workload_review,workload_id=ID)
    register("inspect_agent_audit","Projektgebundene Audit-Ereignisse lesen.",P.READ_MODEL,lambda a:audit.events(a["limit"]),limit=LIMIT)
    register("discover_engineering_tools","Weitere verfügbare Werkzeuge nach Begriff suchen.",P.READ_MODEL,
             lambda a:{"tools":[{"name":item.name,"description":item.description} for item in TOOLS.values() if a["query"].casefold() in (item.name+" "+item.description).casefold()][:12]},query=TEXT)
    register('generate_camera_architecture', 'Explizit ausgewählte Kameraarchitektur als prüfbaren Vorschlag erzeugen.', P.GENERATE_PROPOSAL,
             generation.camera_architecture, coverage=TEXT, profile=TEXT, outputs=(list[str],Field(min_length=1,max_length=4)), prompt=PROMPT)
    register("ask_engineering_question","Nach Prüfung der Modellfakten eine fehlende fachliche Entscheidung erfragen. Keine erneute Zustimmung zum bereits erteilten Auftrag. Jede Option benötigt id und label; bekannte Modellfakten nicht beim Nutzer erfragen.",P.READ_MODEL,
             _ask_question, question_id=ID,question=(str,Field(min_length=1,max_length=2000)),multiple=(bool,False),
             options=(list[dict[str,Any]],Field(min_length=2,max_length=4,json_schema_extra={'items':QUESTION_OPTION_SCHEMA})),
             question_description=(str,Field(default='',max_length=2000)), required=(bool,True),
             engineering_impact=(Literal['OPTIONAL','REQUIRED','CRITICAL'],'REQUIRED'),
             recommended_options=(list[str],Field(default_factory=list,max_length=4)))


register_tools()
register('preview_model_import', 'Engineering-Datei mit dem UI-Parser lesen. Keine Modelländerung.',
         P.READ_MODEL, model_import.preview, **_import_fields)
register('plan_model_import', 'Dateiinhalt als editierbaren Modellvorschlag planen; menschliches Review und Apply erforderlich.',
         P.GENERATE_PROPOSAL, model_import.plan, **_import_fields, rationale=TEXT)
register('export_project_bundle', 'Aktuelles Projektpaket mit dem UI-Exportdienst erzeugen. Metadaten und Downloadadresse; include_data liefert bis 5 MiB Paketinhalt.',
         P.READ_MODEL, model_import.export_project, include_data=(bool, False))

from backend.nis.intelligence.engineering.reasoning.tools import register_reasoning_tools
register_reasoning_tools()
from backend.nis.agent.tools import capabilities as capabilities
register('describe_engineering_concepts', 'Allgemeine Modellbegriffe erklären: Hardware, Funktionen, Anschlüsse, Interfaces, Nachrichten und Signale. Dafür sind keine Objekt-IDs erforderlich.', P.READ_MODEL,
         lambda _: {'concepts': capabilities.CONCEPTS, 'scope': 'model-contract'})
register('inspect_assistant_capabilities', 'Verfügbare Agenten, alle Wizards, Fähigkeiten und ausführbare Aktionen im aktuellen Projekt erklären.', P.READ_MODEL,
         capabilities.catalog, capability_id=(str | None, None))
register('prepare_assistant_action', 'Passenden Wizard oder Fachagenten als ausführbare Kachel anbieten. Öffnen führt keine Modelländerung aus.', P.READ_MODEL,
         capabilities.prepare_action, capability_id=ID)
register('prepare_project_request', 'Projektanforderung als versionierten Entwurf speichern und fehlende Vorgaben benennen. Keine Modelländerung.', P.GENERATE_PROPOSAL,
         capabilities.prepare_project_request, requirement=(str, Field(min_length=1, max_length=16000)),
         planning_notes=(str, Field(default='', max_length=6000)),
         operation_id=(str | None, Field(default=None, min_length=8, max_length=120)),
         revision=(int | None, Field(default=None, ge=1)))
from backend.nis.agent.tools import project_draft as project_draft
from backend.nis.agent.orchestration.project_intake import DOCUMENT_SOURCE_MAX_CHARS, interpret_project_document
register('interpret_project_document', 'Vollständige Projektquelle mit dem konfigurierten lokalen Modell als quellengebundenen Prüfvorschlag auswerten: Instanzen, Kategorien, Funktionen, Anforderungen und Controller-Kürzel unterscheiden. Keine Modelländerung oder Freigabe.',
         P.GENERATE_PROPOSAL, interpret_project_document,
         source=(str, Field(min_length=1, max_length=DOCUMENT_SOURCE_MAX_CHARS)),
         source_name=(str, Field(default='Projektbeschreibung', min_length=1, max_length=180)),
         source_request_id=(str | None, Field(default=None, min_length=8, max_length=80)))
from backend.nis.agent.tools import configuration as configuration
from backend.nis.agent.tools import project_creation as project_creation
from backend.nis.agent.tools import project_bundle_restore as project_bundle_restore
register('plan_project_bundle_restore', 'Projektpaket als prüfbaren Vorschlag in ein neues benanntes Projekt übernehmen. Menschliche Freigabe erforderlich; startet keine gespeicherten Aufträge.', P.GENERATE_PROPOSAL,
         project_bundle_restore.plan, bundle=OBJECT, name=(str, Field(min_length=1, max_length=120)), rationale=TEXT)
register('create_project_from_draft', 'Aus einer bestimmten Entwurfsrevision ausdrücklich ein neues Projekt anlegen. Das Ursprungsmodell bleibt unverändert.', P.GENERATE_PROPOSAL,
         project_creation.create, operation_id=(str, Field(min_length=8, max_length=120)), draft_id=ID,
         revision=(int, Field(ge=1)), name=(str, Field(min_length=1, max_length=120)))
from backend.nis.agent.orchestration.project_intake import ReferenceSource
from backend.nis.agent.context.limits import MAX_REQUIREMENT_LENGTH
register('generate_reference_design', 'Fehlende Auslegungsdaten aus vollständig geprüften Quellen mit dem lokalen Modell als begründeten Vorschlag planen. REAL_PROJECT verwendet die Originalanforderungen ohne Beispielvorlage; EXAMPLE_PROJECT bleibt eine ausdrücklich gewählte Option. Quellen erhalten; neue Daten bleiben REFERENCE_ASSUMPTION, keine kanonische Änderung oder Freigabe.',
         P.GENERATE_PROPOSAL, project_draft.generate_reference_design,
         mode=(str, Field(pattern='^(EXAMPLE_PROJECT|REAL_PROJECT)$')),
         prompt=(str, Field(min_length=1, max_length=MAX_REQUIREMENT_LENGTH)),
         reference_sources=(list[ReferenceSource], Field(default_factory=list, max_length=16)),
         source_request_id=(str | None, Field(default=None, min_length=8, max_length=120)))
register('inspect_reference_design', 'Aktuellen quellengebundenen Referenzentwurf im gemeinsamen Projektentwurf lesen.',
         P.READ_MODEL, lambda _: project_draft.inspect_reference_design())
register('inspect_project_draft', 'Gespeicherten Projektentwurf und offene Entscheidungen lesen.', P.READ_MODEL, project_draft.inspect)
register('prepare_draft_workflow', 'Gespeicherten Entwurf für den vorhandenen dauerhaften Workflow vorbereiten. Start und Review erfolgen separat.', P.READ_MODEL,
         project_draft.workflow_request, draft_id=ID, revision=(int, Field(ge=1)),
         run_id=(str, Field(min_length=8, max_length=120, pattern=r'^[A-Za-z0-9._-]+$')),
         project_name=(str, Field(min_length=1, max_length=120, pattern=r'^[^\r\n]+$')),
         scope_ids=(list[str], Field(min_length=1, max_length=9)))
register('plan_project_model', 'Modell aus geklärter Entwurfsrevision durch den gemeinsamen Engineering-Generator planen und validieren. Menschliche Modellfreigabe bleibt erforderlich.', P.GENERATE_PROPOSAL,
         project_draft.plan_model, draft_id=ID, revision=(int, Field(ge=1)))
register('plan_simple_project', 'Eine eindeutige kleine Projektstruktur direkt im geöffneten Projekt als validierten Core-Vorschlag vorbereiten. Unbekannte Technik und Anschlüsse bleiben offen; menschliches Review und Apply sind erforderlich.', P.GENERATE_PROPOSAL,
         project_draft.plan_simple_project, requirement=(str, Field(min_length=1, max_length=16000)),
         workload_id=(str | None, None))
register('plan_lin_bitrate', 'Explizite LIN-Bitrate gegen TechnologyProfile prüfen und das eindeutig deklarierte Netz versionsgebunden zur Freigabe vorschlagen.', P.GENERATE_PROPOSAL,
         configuration.plan_lin_bitrate, requirement=(str, Field(min_length=1, max_length=16000)),
         workload_id=(str | None, None))
from backend.nis.agent.tools import hardware_channel as hardware_channel
from backend.nis.agent.tools import gateway_outage as gateway_outage
register('inspect_gateway_outage_request', 'Ausdrücklichen Gateway-Ausfallauftrag anhand des gespeicherten Ziels und kanonischer Projektauswahl prüfen.',
         P.READ_MODEL, gateway_outage.inspect_request, workload_id=ID)
register('prepare_gateway_outage', 'Vom Nutzer ausdrücklich beauftragten Gateway-Ausfall als Szenario und aktuellen Simulationsstand speichern. Keine erfundenen Fehler oder Modelländerungen.',
         P.RUN_SIMULATION, gateway_outage.prepare, workload_id=ID,
         expected_model_revision=(str, Field(min_length=1, max_length=128)))
register('assess_gateway_outage', 'Gespeichertes Szenario, aktuellen abgeschlossenen Lauf und persistierte Trace-Befunde des ausgewählten Gateways gemeinsam prüfen.',
         P.ANALYZE_TRACE, gateway_outage.assess, workload_id=ID, reasoning_id=ID)

from backend.nis.agent.tools import repair_execution as repair_execution
from backend.nis.agent.tools import periodic_acquisition as periodic_acquisition
register('prepare_periodic_acquisition', 'Explizite Positionsquellen, bestätigte Controller-Vorlage und Anfrage/Antwort-Verträge in einen vollständigen prüfbaren Abfragevorschlag überführen. Keine erfundenen Protokolldaten oder automatische Freigabe.',
         P.GENERATE_PROPOSAL, periodic_acquisition.prepare, workload_id=ID)
register('prepare_diagnostic_acquisition', 'Eine bestätigte kanonische Diagnosevorgabe mit Zyklus, Dienst, Datenquellen und vorhandenem Controller in einen prüfbaren Anfrage-/Antwortvorschlag überführen. Keine erfundenen Protokolldaten, zusätzlichen Controller oder automatische Freigabe.',
         P.GENERATE_PROPOSAL, periodic_acquisition.prepare_diagnostic, workload_id=ID)
register('inspect_signal_recipients', 'Alle kanonischen Signale auf belegte Empfänger und validierte Routen prüfen; fehlende Empfänger nicht aus Erreichbarkeit ableiten.',
         P.READ_MODEL, repair_execution.inspect_recipients, workload_id=ID)
register('prepare_signal_recipient_repair', 'Nur eindeutig fehlende Routen zu gespeicherten Empfängern zur Prüfung vorschlagen; ungeklärte Fälle als Review-Befunde erhalten.',
         P.GENERATE_PROPOSAL, repair_execution.prepare_recipients, workload_id=ID,
         expected_model_revision=(str, Field(min_length=1, max_length=200)))
register('inspect_hardware_channel_request', 'Einen ausdrücklich angeforderten Hardwarekanal gegen kanonische Identität, TechnologyProfile und bestätigte Ressourcen prüfen. Keine Änderungen.',
         P.READ_MODEL, hardware_channel.inspect_request, request=(str, Field(min_length=1, max_length=2000)))
register('prepare_hardware_channel', 'Genau einen verfügbaren Hardwarekanal versionsgebunden zur menschlichen Freigabe vorbereiten. Keine erfundene Netzbindung, Bitrate oder Kommunikation.',
         P.GENERATE_PROPOSAL, hardware_channel.prepare, request=(str, Field(min_length=1, max_length=2000)),
         workload_id=ID, expected_model_revision=(str, Field(min_length=1, max_length=128)))
register('update_project_draft', 'Entwurf unter Revisionsprüfung ergänzen. Keine Freigabe oder Modelländerung.', P.GENERATE_PROPOSAL,
         project_draft.command, action=(str, Field(pattern='^(CREATE|AMEND|RESOLVE)$')),
         operation_id=(str, Field(min_length=8, max_length=120)), revision=(int | None, Field(default=None, ge=1)),
         requirement=(str, Field(default='', max_length=16000)), industry=(str | None, Field(default=None, max_length=80)),
         devices=(list[project_draft.DeviceUpdate], Field(default_factory=list, max_length=1000)),
         remove_device_ids=(list[str], Field(default_factory=list, max_length=1000)),
         allow_simulation_defaults=(bool | None, None))
register('inspect_communication_repair', 'Aktuelle Hardwarearchitektur, etablierte Funktionspartner, alte und neue Signalwege sowie betroffene Routing-Einträge vergleichen. Nur Vorschau; Strategie wird im Reparatur-Agenten gewählt.', P.READ_MODEL,
         capabilities.repair_preview)
register('analyze_structure_transfer', 'Quellstruktur mit expliziten Ziel-ECUs vergleichen und prüfbare Transfer-Vorschläge erzeugen.', P.GENERATE_PROPOSAL,
         capabilities.structure_preview, source_hardware_id=ID, target_hardware_ids=(list[str], Field(min_length=1, max_length=100)))
from backend.nis.agent.tools import structure_transfer_adapter as structure_transfer_adapter
register('plan_structure_transfer', 'Einen analysierten ECU-Transfer mit expliziten create/reuse/skip-Entscheidungen in einen validierten gemeinsamen Vorschlag überführen. Keine Freigabe oder direkte Modelländerung.', P.GENERATE_PROPOSAL,
         structure_transfer_adapter.plan, transfer_proposal_id=ID, rationale=PROMPT,
         decisions=(list[dict], Field(default_factory=list, max_length=1000)))
register('evaluate_structure_dependencies', 'Ausgewählte Hardware, Funktionen, Interfaces, Nachrichten und Signale semantisch zuordnen. Prüfung im Structure Wizard.', P.GENERATE_PROPOSAL,
         capabilities.structure_evaluate, selection=OBJECT)
register('plan_structure_assignments', 'Explizite Hierarchiezuordnungen über denselben Fachdienst wie der Structure Wizard als validierten Vorschlag vorbereiten. Menschliche Freigabe bleibt erforderlich.', P.GENERATE_PROPOSAL,
         capabilities.structure_assignments, assignments=(list[dict], Field(min_length=1, max_length=1000)), rationale=PROMPT)
register('inspect_system_duplicates', 'Mögliche System-Dubletten mit Strukturevidenz vergleichen. Keine Zusammenführung.', P.READ_MODEL, capabilities.duplicates_preview)
register('generate_fault_proposals', 'Modellbezogene Fehlerszenarien vorbereiten. Vor Aktivierung als Szenario prüfen und menschlich freigeben.', P.GENERATE_PROPOSAL, capabilities.fault_proposals)
register('plan_fault_activation', 'Ausgewählte Fehlervorschläge als Simulationsszenario zur menschlichen Freigabe planen. Erst Apply aktiviert das gespeicherte Szenario; startet keinen Lauf.',
         P.GENERATE_PROPOSAL, capabilities.plan_fault_activation,
         fault_proposal_ids=(list[str], Field(min_length=1, max_length=100)), name=TEXT,
         duration_s=(float, Field(gt=0, le=3600)), rationale=TEXT)
register("get_interface_load", "Physische Schnittstellenlast durch den vorhandenen Kapazitätsrechner bestimmen.", P.READ_MODEL, _interface_load, interface_id=ID)
from backend.nis.engineering.goal_execution import tools as goal_execution_tools
from backend.nis.agent.tools import repair_execution as repair_execution
register('prepare_communication_repair', 'Fachagent bewertet technisch ermittelte neue und historische Wege. Speichert einen projektgebundenen Reparaturauftrag zur Strategieentscheidung.',
         P.GENERATE_PROPOSAL, repair_execution.prepare)
register('continue_communication_repair', 'Gespeicherte menschliche Reparaturentscheidung atomar auf Nachrichten, Anschlüsse und Routen anwenden und technisch validieren. Ohne gespeicherte Entscheidung keine Änderung.',
         P.EXECUTE_AUTHORIZED_GOAL, repair_execution.resume, workload_id=ID)
register('review_communication_repair', 'Gespeicherten Reparaturplan durch den lokalen Fachagenten bewerten; Modellrevision vor Veröffentlichung erneut prüfen.',
         P.GENERATE_PROPOSAL, repair_execution.review_saved, workload_id=ID)
