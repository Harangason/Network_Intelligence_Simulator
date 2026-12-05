"""Persistent workflow state, provenance snapshots and invalidation rules."""

from __future__ import annotations

import json
import hashlib
import math
from datetime import datetime, timezone
from typing import Any

from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.infrastructure.storage.saved_storage import project_parameter_values
from backend.nis.infrastructure.storage.saved_storage import committed_user_defined_values
from backend.nis.infrastructure.storage.saved_storage import stage_user_defined_values
from backend.nis.domain.vocabulary import EngineeringValidationError
from backend.nis.engineering.scope_rules import normalize_engineering_scope_rules
from backend.nis.engineering.scope_rules import scope_placeholder_sql
from backend.nis.engineering.scope_rules import scope_count_mismatches
from backend.nis.workflow.services.models import WORKFLOW_LABELS
from backend.nis.workflow.services.models import WORKFLOW_STATUSES
from backend.nis.workflow.services.models import WORKFLOW_STEPS
from backend.nis.workflow.services.models import default_statuses
from backend.nis.workflow.services.models import default_versions
from backend.nis.workflow.services.models import normalize_step
from backend.nis.workflow.services.models import set_step_status
from backend.nis.workflow.services.models import transition_state
from backend.nis.engineering.projects.project_context import activate_project
from backend.nis.engineering.simulation_coverage import simulation_coverage
from backend.nis.engineering.simulation_coverage import assess_simulation
from backend.nis.engineering.network.bus_settings import normalize_bus_limits

DEFAULT_PROJECT_ID = "default"

WIZARD_SCOPE_IDS = (
    "engineering_model",
    "routing",
    "network_editor",
    "parameters",
    "capacity_timing",
    "validation",
    "simulation",
    "results_analysis",
    "data_science_intelligence",
)
WIZARD_PROCESS_IDS = ("defaults", "review_gate", "approve_after_allow")


def normalize_engineering_wizard_settings(value: Any) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}

    def selected_ids(key: str, allowed: tuple[str, ...]) -> list[str]:
        raw = source.get(key)
        if not isinstance(raw, list):
            return list(allowed)
        result: list[str] = []
        for item in raw:
            normalized = str(item)
            if normalized in allowed and normalized not in result:
                result.append(normalized)
        return result or list(allowed)

    raw_model_type = source.get("model_type")
    model_type = raw_model_type.strip()[:64] if isinstance(raw_model_type, str) else "automotive"
    if not model_type or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for character in model_type):
        model_type = "automotive"
    raw_project_name = source.get("project_name")
    project_name = raw_project_name.strip()[:120] if isinstance(raw_project_name, str) else ""
    process_ids = selected_ids("process_ids", WIZARD_PROCESS_IDS)
    if "approve_after_allow" not in process_ids:
        process_ids.append("approve_after_allow")
    return {
        "project_name": project_name,
        "model_type": model_type,
        "scope_ids": selected_ids("scope_ids", WIZARD_SCOPE_IDS),
        "process_ids": process_ids,
        "bus_participant_limits": normalize_bus_limits(source.get("bus_participant_limits")),
    }


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def edit_token(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


def check_edit_token(expected: Any, value: Any) -> None:
    if expected is not None and expected != edit_token(value):
        raise WorkflowConflictError("Dieser Projektstand wurde in einem anderen Browser geändert. Deine Eingaben bleiben erhalten. Bitte den aktuellen Stand laden und vergleichen.")


def is_topology_layout_only_change(current: Any, candidate: Any) -> bool:
    if not isinstance(current, dict) or not isinstance(candidate, dict) or current == candidate:
        return False

    def semantic_view(topology: dict[str, Any]) -> dict[str, Any]:
        nodes = []
        for raw_node in topology.get("nodes", []):
            if not isinstance(raw_node, dict):
                continue
            node = {
                key: value
                for key, value in raw_node.items()
                if key not in {"x", "y", "width", "height", "ports"}
            }
            node["ports"] = sorted(
                (
                    {
                        key: value
                        for key, value in raw_port.items()
                        if key not in {"side", "offset"}
                    }
                    for raw_port in raw_node.get("ports", [])
                    if isinstance(raw_port, dict)
                ),
                key=lambda port: (str(port.get("id", "")), _json(port)),
            )
            nodes.append(node)

        edges = [edge for edge in topology.get("edges", []) if isinstance(edge, dict)]
        return {
            **{key: value for key, value in topology.items() if key not in {"nodes", "edges", "scene"}},
            "nodes": sorted(nodes, key=lambda node: (str(node.get("id", "")), _json(node))),
            "edges": sorted(edges, key=lambda edge: (str(edge.get("id", "")), _json(edge))),
        }

    return semantic_view(current) == semantic_view(candidate)


class WorkflowConflictError(RuntimeError):
    """Raised when a snapshot no longer matches its source versions."""


class WorkflowStatusService:
    def __init__(self, project_id: str = DEFAULT_PROJECT_ID) -> None:
        self.project_id = str(project_id or DEFAULT_PROJECT_ID)
        activate_project(self.project_id)

    def _ensure(self, connection) -> None:
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ('engineering-project:' + self.project_id,))
        if connection.execute('SELECT 1 FROM engineering_deleted_projects WHERE project_id=%s', (self.project_id,)).fetchone():
            raise EngineeringValidationError('Dieses Projekt wurde gelöscht. Bitte ein anderes Projekt öffnen.')
        connection.execute(
            """
            INSERT INTO engineering_workflow_projects
                (project_id, versions, statuses, stale_reasons, context, parameters, topology)
            VALUES (%s, %s::jsonb, %s::jsonb, '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, '{}'::jsonb)
            ON CONFLICT (project_id) DO NOTHING
            """,
            (self.project_id, _json(default_versions()), _json(default_statuses())),
        )

    @staticmethod
    def _state(row: dict[str, Any]) -> dict[str, Any]:
        cached_parameters = row.get('parameters') or {}
        raw_context = row.get('context') or {}
        stored = committed_user_defined_values(row['project_id'], raw_context)
        parameters = ({**{key: cached_parameters[key] for key in ('technology_defaults', 'defaults_source') if key in cached_parameters},
                       **stored['parameters']} if stored else cached_parameters)
        if parameters != cached_parameters:
            WorkflowStatusService._validate_parameter_reviews(parameters, cached_parameters)
        if 'technology_parameter_reviews' in parameters:
            from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
            parameters = DEFAULT_TECHNOLOGY_REGISTRY.with_parameter_reviews(parameters)
        statuses = {**default_statuses(), **(row.get("statuses") or {})}
        stale_reasons = {
            step: reason
            for step, reason in (row.get("stale_reasons") or {}).items()
            if statuses.get(step) in {"OUTDATED", "ERROR"}
        }
        context = {
            "selected_object": None,
            "selected_route": None,
            "selected_network": None,
            "selected_signal": None,
            "selected_simulation": None,
            **{key: value for key, value in raw_context.items() if key != '_user_values_revision'},
            "active_project": row["project_id"],
            "active_workflow_step": row["active_step"],
        }
        return {
            "project_id": row["project_id"],
            "active_step": row["active_step"],
            "versions": {**default_versions(), **(row.get("versions") or {})},
            "statuses": statuses,
            "stale_reasons": stale_reasons,
            "context": context,
            "parameters": parameters,
            "parameter_storage": {'source': 'PROJECT_USER_DEFINED_VALUES' if stored else 'LEGACY_PROJECT_STATE',
                                  'project_id': row['project_id'], 'filename': 'user_defined_values.json',
                                  'revision': raw_context.get('_user_values_revision')},
            "topology": row.get("topology") or {},
            "edit_tokens": {'topology': edit_token(row.get('topology') or {}), 'parameters': edit_token(parameters)},
            "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
        }

    def _get_locked(self, connection) -> dict[str, Any]:
        # RequestUnit already owns this transaction lock; direct background
        # writers take the same lock before locking the workflow row.
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ('engineering-project:' + self.project_id,))
        self._ensure(connection)
        row = connection.execute(
            "SELECT * FROM engineering_workflow_projects WHERE project_id = %s FOR UPDATE",
            (self.project_id,),
        ).fetchone()
        return self._state(row)

    def routing_source_inputs(self) -> dict[str, Any]:
        """Read routing inputs without creating or reconciling a project."""
        with get_connection() as connection:
            row = connection.execute(
                "SELECT topology, parameters FROM engineering_workflow_projects WHERE project_id = %s",
                (self.project_id,),
            ).fetchone()
        return {"project_id": self.project_id,
                "topology": row["topology"] if row else None,
                "parameters": row["parameters"] if row else None}

    def get(self, *, summary: bool = False) -> dict[str, Any]:
        with get_connection() as connection:
            row = connection.execute(
                "SELECT * FROM engineering_workflow_projects WHERE project_id = %s",
                (self.project_id,),
            ).fetchone()
            # Even ON CONFLICT DO NOTHING waits for an in-flight UPDATE of the
            # existing row. Polling must be able to read its committed version.
            if row is None:
                self._ensure(connection)
                row = connection.execute(
                    "SELECT * FROM engineering_workflow_projects WHERE project_id = %s",
                    (self.project_id,),
                ).fetchone()
            state = self._state(row)
            artifact_checks = self._bootstrap_statuses(connection, state)
            latest = connection.execute(
                """
                SELECT id, analysis_type, status, is_outdated, outdated_reason, created_at
                FROM engineering_analysis_snapshots
                WHERE project_id = %s
                ORDER BY created_at DESC
                """,
                (self.project_id,),
            ).fetchall()
            simulations = []
            if not summary:
                simulations = self._list_simulation_snapshot_rows(connection, include_details=False)
        latest_by_type: dict[str, dict[str, Any]] = {}
        for item in latest:
            latest_by_type.setdefault(item["analysis_type"], self._serialize_row(item))
        state.update(
            {
                "steps": [
                    {
                        "id": step,
                        "position": index + 1,
                        "label": WORKFLOW_LABELS[step],
                        "status": state["statuses"][step],
                        "version": state["versions"][step],
                        "reason": state["stale_reasons"].get(step),
                    }
                    for index, step in enumerate(WORKFLOW_STEPS)
                ],
                "latest_analyses": latest_by_type,
                "simulation_snapshots": [self._serialize_row(item) for item in simulations],
                "status_vocabulary": list(WORKFLOW_STATUSES),
                "artifact_checks": artifact_checks,
                "rule": "Define -> Route -> Connect -> Configure -> Calculate -> Validate -> Simulate -> Analyze -> Assess -> Learn -> Improve",
            }
        )
        if summary:
            state["parameters"] = {}
            state["topology"] = {}
        return state

    def _list_simulation_snapshot_rows(self, connection, *, include_details: bool) -> list[dict[str, Any]]:
        detail_columns = ", configuration, calculated_metrics, result" if include_details else ""
        return connection.execute(
            f"""
            SELECT id, source_versions, validation_snapshot_id,
                   status, job_id, is_outdated, outdated_reason, created_at{detail_columns}
            FROM engineering_simulation_snapshots
            WHERE project_id = %s ORDER BY created_at DESC LIMIT 20
            """,
            (self.project_id,),
        ).fetchall()

    def list_simulation_snapshots(self, *, include_details: bool = False) -> list[dict[str, Any]]:
        with get_connection() as connection:
            # A metadata read must not wait on an unrelated project write.
            # An unknown project naturally has no persisted snapshots.
            rows = self._list_simulation_snapshot_rows(connection, include_details=include_details)
        return [self._serialize_row(item) for item in rows]

    @staticmethod
    def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
        value = dict(row)
        for key, item in list(value.items()):
            if hasattr(item, "isoformat"):
                value[key] = item.isoformat()
            elif item is not None and key.endswith("id"):
                value[key] = str(item)
        return value

    def _model_artifact_check(self, connection) -> dict[str, Any]:
        placeholder = scope_placeholder_sql("h")
        count_queries = {
            "hardware_nodes": (
                "SELECT COUNT(*) AS count FROM engineering_hardware_nodes h "
                f"WHERE h.project_id = %s AND NOT {placeholder}"
            ),
            "functions": (
                "SELECT COUNT(*) AS count FROM engineering_functions f "
                "JOIN engineering_hardware_nodes h ON h.id = f.hardware_node_id AND h.project_id = f.project_id "
                f"WHERE f.project_id = %s AND NOT {placeholder}"
            ),
            "hardware_interfaces": (
                "SELECT COUNT(*) AS count FROM engineering_hardware_interfaces hi "
                "JOIN engineering_hardware_nodes h ON h.id = hi.hardware_node_id AND h.project_id = hi.project_id "
                f"WHERE hi.project_id = %s AND NOT {placeholder}"
            ),
            "interfaces": (
                "SELECT COUNT(*) AS count FROM engineering_interfaces i "
                "JOIN engineering_hardware_nodes h ON h.id = i.hardware_node_id AND h.project_id = i.project_id "
                f"WHERE i.project_id = %s AND NOT {placeholder}"
            ),
            "messages": (
                "SELECT COUNT(*) AS count FROM engineering_messages m "
                "JOIN engineering_interfaces i ON i.id = m.interface_id AND i.project_id = m.project_id "
                "JOIN engineering_hardware_nodes h ON h.id = i.hardware_node_id AND h.project_id = i.project_id "
                f"WHERE m.project_id = %s AND NOT {placeholder}"
            ),
            "signals": (
                "SELECT COUNT(*) AS count FROM engineering_signals s "
                "JOIN engineering_messages m ON m.id = s.message_id AND m.project_id = s.project_id "
                "JOIN engineering_interfaces i ON i.id = m.interface_id AND i.project_id = m.project_id "
                "JOIN engineering_hardware_nodes h ON h.id = i.hardware_node_id AND h.project_id = i.project_id "
                f"WHERE s.project_id = %s AND NOT {placeholder}"
            ),
        }
        counts = {
            label: int(
                connection.execute(
                    query,
                    (self.project_id,),
                ).fetchone()["count"]
            )
            for label, query in count_queries.items()
        }
        hardware_by_type = {
            str(item["device_type"]): int(item["count"])
            for item in connection.execute(
                "SELECT h.device_type, COUNT(*) AS count FROM engineering_hardware_nodes h "
                f"WHERE h.project_id = %s AND NOT {placeholder} GROUP BY h.device_type",
                (self.project_id,),
            ).fetchall()
        }
        broken = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM engineering_functions f
                 WHERE f.project_id = %s AND (f.hardware_node_id IS NULL OR NOT EXISTS (
                     SELECT 1 FROM engineering_hardware_nodes n
                     WHERE n.id = f.hardware_node_id AND n.project_id = f.project_id))) AS functions,
                (SELECT COUNT(*) FROM engineering_interfaces i
                 WHERE i.project_id = %s AND (i.hardware_node_id IS NULL
                     OR NOT EXISTS (SELECT 1 FROM engineering_hardware_nodes n
                         WHERE n.id = i.hardware_node_id AND n.project_id = i.project_id)
                     OR (i.function_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM engineering_functions f
                         WHERE f.id = i.function_id AND f.project_id = i.project_id)))) AS interfaces,
                (SELECT COUNT(*) FROM engineering_messages m
                 WHERE m.project_id = %s AND (m.interface_id IS NULL OR m.direction IS NULL
                     OR m.hardware_interface_id IS NULL OR m.dlc IS NULL
                     OR NOT EXISTS (SELECT 1 FROM engineering_interfaces i
                         WHERE i.id = m.interface_id AND i.project_id = m.project_id)
                     OR NOT EXISTS (SELECT 1 FROM engineering_hardware_interfaces hi
                         WHERE hi.id = m.hardware_interface_id AND hi.project_id = m.project_id))) AS messages,
                (SELECT COUNT(*) FROM engineering_signals s
                 WHERE s.project_id = %s AND (CASE
                     WHEN s.configuration -> 'direct_signal_binding' IS NOT NULL THEN
                         s.message_id IS NOT NULL OR s.length_bits IS NULL OR s.length_bits <= 0
                         OR s.data_type IS NULL
                         OR COALESCE(s.configuration -> 'direct_signal_binding' ->> 'source_hardware_node_ref', '') = ''
                         OR COALESCE(s.configuration -> 'direct_signal_binding' ->> 'destination_hardware_node_ref', '') = ''
                         OR NOT EXISTS (SELECT 1 FROM engineering_hardware_interfaces hi
                             WHERE hi.id::text = s.configuration -> 'direct_signal_binding' ->> 'physical_port_ref'
                               AND hi.project_id = s.project_id
                               AND hi.hardware_node_id::text = s.configuration -> 'direct_signal_binding' ->> 'source_hardware_node_ref'
                               AND lower(hi.technology) = lower(s.configuration -> 'direct_signal_binding' ->> 'signal_type'))
                         OR NOT EXISTS (SELECT 1 FROM engineering_hardware_nodes n
                             WHERE n.id::text = s.configuration -> 'direct_signal_binding' ->> 'destination_hardware_node_ref'
                               AND n.project_id = s.project_id)
                     ELSE s.message_id IS NULL OR s.start_bit IS NULL OR s.length_bits IS NULL
                         OR s.byte_order IS NULL OR s.data_type IS NULL OR s.factor IS NULL
                         OR s.offset_value IS NULL
                         OR NOT EXISTS (SELECT 1 FROM engineering_messages m
                             WHERE m.id = s.message_id AND m.project_id = s.project_id)
                     END)) AS signals
            """,
            (self.project_id, self.project_id, self.project_id, self.project_id),
        ).fetchone()
        incomplete = {key: int(value or 0) for key, value in broken.items()}
        from backend.nis.engineering.capacity.transmission import profile
        from backend.nis.engineering.capacity.dimensioning import transmission_contract
        transmission_rows = connection.execute(
            """SELECT cycle_ms,
                CASE WHEN jsonb_typeof(configuration) = 'object'
                     THEN jsonb_build_object('communication_contract', configuration -> 'communication_contract')
                     ELSE configuration END AS configuration
                FROM engineering_messages WHERE project_id = %s""", (self.project_id,),
        ).fetchall()
        incomplete['transmission'] = sum(bool(profile(transmission_contract(row), row.get('cycle_ms'))['errors'])
            for row in transmission_rows)
        consistency_row = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM engineering_hardware_nodes h
                 WHERE h.project_id = %s AND COALESCE(h.device_class, 0) >= 3
                   AND h.lifecycle_state NOT IN ('deprecated', 'superseded')) AS function_required,
                (SELECT COUNT(*) FROM engineering_hardware_nodes h
                 WHERE h.project_id = %s AND COALESCE(h.device_class, 0) >= 3
                   AND h.lifecycle_state NOT IN ('deprecated', 'superseded')
                   AND NOT EXISTS (SELECT 1 FROM engineering_functions f
                       WHERE f.project_id = h.project_id AND f.hardware_node_id = h.id
                         AND f.lifecycle_state NOT IN ('deprecated', 'superseded')
                         AND f.provenance ->> 'origin' IS DISTINCT FROM 'network-editor')) AS functions_missing,
                (SELECT COUNT(*) FROM engineering_functions f
                 JOIN engineering_hardware_nodes h ON h.id = f.hardware_node_id AND h.project_id = f.project_id
                 WHERE f.project_id = %s AND COALESCE(h.device_class, 0) < 3
                   AND f.lifecycle_state NOT IN ('deprecated', 'superseded')
                   AND f.provenance ->> 'origin' IS DISTINCT FROM 'network-editor') AS functions_unexpected,
                (SELECT COALESCE(SUM(grouped.count - 1), 0) FROM (
                    SELECT f.hardware_node_id, COUNT(*) AS count
                    FROM engineering_functions f
                    WHERE f.project_id = %s AND f.lifecycle_state NOT IN ('deprecated', 'superseded')
                    GROUP BY f.hardware_node_id, lower(trim(f.name)) HAVING COUNT(*) > 1
                ) grouped) AS functions_duplicate,
                (SELECT COUNT(*) FROM engineering_hardware_nodes h
                 WHERE h.project_id = %s AND h.lifecycle_state NOT IN ('deprecated', 'superseded')
                   AND NOT EXISTS (SELECT 1 FROM engineering_hardware_interfaces hi
                       WHERE hi.project_id = h.project_id AND hi.hardware_node_id = h.id
                         AND hi.lifecycle_state NOT IN ('deprecated', 'superseded'))) AS hardware_interfaces_missing,
                (SELECT COUNT(*) FROM engineering_messages m
                 WHERE m.project_id = %s AND m.lifecycle_state NOT IN ('deprecated', 'superseded')
                   AND COALESCE(m.dlc, 0) * 8 < COALESCE((
                       SELECT MAX(s.start_bit + s.length_bits) FROM engineering_signals s
                       WHERE s.project_id = m.project_id AND s.message_id = m.id
                         AND s.lifecycle_state NOT IN ('deprecated', 'superseded')
                   ), 0)) AS messages_overflow
            """,
            (self.project_id,) * 6,
        ).fetchone()
        consistency = {key: int(value or 0) for key, value in consistency_row.items()}
        has_any = any(counts.values())
        required_counts_present = (
            counts["hardware_nodes"] > 0
            and counts["hardware_interfaces"] > 0
            and counts["interfaces"] > 0
            and counts["messages"] > 0
            and counts["signals"] > 0
            and (consistency["function_required"] == 0 or counts["functions"] > 0)
        )
        blocking_consistency = {key: value for key, value in consistency.items() if key != "function_required"}
        complete = required_counts_present and not any(incomplete.values()) and not any(blocking_consistency.values())
        return {
            "status": "COMPLETE" if complete else ("IN_PROGRESS" if has_any else "EMPTY"),
            "complete": complete,
            "counts": counts,
            "hardware_by_type": hardware_by_type,
            "incomplete": incomplete,
            "consistency": consistency,
        }

    def _routing_artifact_check(self, connection, scope: dict | None = None) -> dict[str, Any]:
        counts = connection.execute(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE approval_state = 'APPROVED') AS approved,
                   COUNT(*) FILTER (WHERE validation ->> 'valid' = 'true') AS valid,
                   COUNT(*) FILTER (WHERE validation ->> 'valid' = 'false') AS invalid,
                   COUNT(*) FILTER (WHERE status = 'CONFLICT') AS conflicts
            FROM engineering_routing_entries
            WHERE project_id = %s
              AND status NOT IN ('SUPERSEDED', 'DEPRECATED', 'REJECTED', 'OUTDATED')
            """,
            (self.project_id,),
        ).fetchone()
        total = int(counts["total"] or 0)
        approved = int(counts["approved"] or 0)
        valid = int(counts["valid"] or 0)
        invalid = int(counts["invalid"] or 0)
        conflicts = int(counts["conflicts"] or 0)
        fanout = connection.execute(
            """
            WITH active_routes AS (
                SELECT id, source, destinations
                FROM engineering_routing_entries
                WHERE project_id = %s
                  AND status NOT IN ('SUPERSEDED', 'DEPRECATED', 'REJECTED', 'OUTDATED')
            ),
            route_interfaces AS (
                SELECT id AS route_id, source ->> 'interface_id' AS interface_id
                FROM active_routes
                UNION ALL
                SELECT route.id AS route_id, destination.value ->> 'interface_id' AS interface_id
                FROM active_routes AS route
                CROSS JOIN LATERAL jsonb_array_elements(
                    CASE
                        WHEN jsonb_typeof(route.destinations) = 'array' THEN route.destinations
                        ELSE '[]'::jsonb
                    END
                ) AS destination(value)
            )
            SELECT COUNT(DISTINCT route_interfaces.route_id) AS routes,
                   COUNT(DISTINCT interfaces.id) AS interfaces
            FROM route_interfaces
            JOIN engineering_interfaces AS interfaces
              ON interfaces.id::text = route_interfaces.interface_id
             AND interfaces.project_id = %s
            WHERE interfaces.name ~* '^system_[0-9]+_[0-9]+$'
            """,
            (self.project_id, self.project_id),
        ).fetchone()
        fanout_routes = int(fanout["routes"] or 0)
        fanout_interfaces = int(fanout["interfaces"] or 0)
        messages = connection.execute(
            # Coverage consumes these complete contracts, not signal metadata or
            # generation history. Retain malformed types and explicit nulls;
            # an absent transport_unit alone has the legacy empty-object meaning.
            """SELECT id, name, lifecycle_state,
                CASE WHEN jsonb_typeof(configuration) = 'object' THEN
                    jsonb_build_object('communication_contract', configuration -> 'communication_contract',
                                       'routing', configuration -> 'routing')
                    || CASE WHEN configuration ? 'transport_unit'
                            THEN jsonb_build_object('transport_unit', configuration -> 'transport_unit')
                            ELSE '{}'::jsonb END
                ELSE configuration END AS configuration
                FROM engineering_messages WHERE project_id = %s""", (self.project_id,),
        ).fetchall()
        signals = connection.execute(
            "SELECT id, message_id, lifecycle_state, "
            "CASE WHEN message_id IS NULL THEN configuration -> 'direct_signal_binding' END AS direct_signal_binding "
            "FROM engineering_signals WHERE project_id = %s", (self.project_id,),
        ).fetchall()
        declared_routes = connection.execute(
            """SELECT id, status, approval_state, validation ->> 'valid' AS valid,
                CASE WHEN jsonb_typeof(payload) = 'object' THEN
                    jsonb_build_object('message_id', payload -> 'message_id', 'message_ids', payload -> 'message_ids',
                                       'signal_id', payload -> 'signal_id', 'signal_ids', payload -> 'signal_ids')
                ELSE payload END AS payload
                FROM engineering_routing_entries WHERE project_id = %s""",
            (self.project_id,),
        ).fetchall()
        routes = [route for route in declared_routes if route.get("approval_state") == "APPROVED" and route.get("valid") == "true"]
        coverage = simulation_coverage(messages, signals, routes, scope, declared_transports=declared_routes,
                                       transport_only=True)
        complete = total > 0 and approved == total and valid == total and coverage["complete"]
        status = "APPROVED" if complete else (
            "ERROR" if invalid or fanout_routes else ("WARNING" if conflicts else ("IN_PROGRESS" if total else "EMPTY"))
        )
        return {
            "status": status,
            "complete": complete,
            "coverage": coverage,
            "counts": {
                "total": total,
                "approved": approved,
                "valid": valid,
                "invalid": invalid,
                "conflicts": conflicts,
                "gateway_fanout_routes": fanout_routes,
                "gateway_fanout_interfaces": fanout_interfaces,
            },
        }

    @staticmethod
    def _topology_artifact_check(topology: dict[str, Any]) -> dict[str, Any]:
        nodes = topology.get("nodes") if isinstance(topology.get("nodes"), list) else []
        edges = topology.get("edges") if isinstance(topology.get("edges"), list) else []
        node_map = {
            str(node.get("id")): node
            for node in nodes
            if isinstance(node, dict) and node.get("id")
        }
        port_owner: dict[str, str] = {}
        invalid_nodes = 0
        for node_id, node in node_map.items():
            ports = node.get("ports") if isinstance(node.get("ports"), list) else []
            # An explicitly modelled device can be physically isolated until
            # its network binding is confirmed.  The generator preserves such
            # devices in the scene; lacking a port alone is not malformed.
            if not node.get("name") or not node.get("kind") or not node.get("engineeringId"):
                invalid_nodes += 1
            for port in ports:
                if isinstance(port, dict) and port.get("id"):
                    port_owner[str(port["id"])] = node_id
                    if not (port.get("engineeringId") or port.get("hardwareInterfaceId")):
                        invalid_nodes += 1
                else:
                    invalid_nodes += 1
        invalid_edges = 0
        for edge in edges:
            if not isinstance(edge, dict):
                invalid_edges += 1
                continue
            source = str(edge.get("source") or "")
            target = str(edge.get("target") or "")
            source_port = str(edge.get("sourcePort") or "")
            target_port = str(edge.get("targetPort") or "")
            has_connection_identity = bool(edge.get("engineeringRelationId")) or (
                bool(edge.get("engineeringSegmentId"))
                and edge.get("origin") in {"ROUTING_TABLE", "CANONICAL_BUS_BINDING"}
            )
            if (
                not edge.get("id")
                or source == target
                or source not in node_map
                or target not in node_map
                or port_owner.get(source_port) != source
                or port_owner.get(target_port) != target
                or not has_connection_identity
            ):
                invalid_edges += 1
        has_any = bool(nodes or edges)
        complete = (
            len(node_map) >= 2
            and len(edges) >= 1
            and len(node_map) == len(nodes)
            and invalid_nodes == 0
            and invalid_edges == 0
        )
        return {
            "status": "COMPLETE" if complete else ("IN_PROGRESS" if has_any else "EMPTY"),
            "complete": complete,
            "counts": {"nodes": len(nodes), "edges": len(edges)},
            "invalid": {"nodes": invalid_nodes, "edges": invalid_edges},
        }

    @staticmethod
    def _parameter_artifact_check(parameters: dict[str, Any]) -> dict[str, Any]:
        if not parameters:
            return {
                "status": "EMPTY",
                "complete": False,
                "uses_defaults": False,
                "required": {},
                "invalid_numeric": [],
            }
        formats = parameters.get("formats")
        required = {
            "industry": bool(str(parameters.get("industry") or "").strip()),
            "technology": bool(str(parameters.get("technology") or "").strip()),
            "formats": isinstance(formats, list) and bool(formats),
            "bitrate": isinstance(parameters.get("bitrate"), (int, float))
            and float(parameters["bitrate"]) > 0,
            "cycle_ms": isinstance(parameters.get("cycle_ms"), (int, float))
            and float(parameters["cycle_ms"]) > 0,
            "payload_bytes": isinstance(parameters.get("payload_bytes"), (int, float))
            and float(parameters["payload_bytes"]) >= 0,
            "queue_size": isinstance(parameters.get("queue_size"), (int, float))
            and float(parameters["queue_size"]) > 0,
        }
        from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY as registry
        profile_findings = []
        effective, scenario = {}, False
        hardware_evidence, uses_scenario = False, False
        try:
            schema = {item['key']: item for item in registry.parameter_fields(parameters.get('technology'))}
            from backend.nis.engineering.capacity.service import simulation_parameters_for_protocol
            effective = simulation_parameters_for_protocol(parameters['technology'], parameters,
                                                confirmed_parameters=parameters)
            scenario = bool(effective.get('_simulation_assumption_fields')) and not effective.get('_rate_evidenced')
            hardware_evidence, uses_scenario = bool(effective.get('_rate_evidenced')), scenario
            from backend.nis.communication.catalog import PARAMETER_CORE_ALIASES
            native_aliases = registry.profile(parameters['technology']).get('parameter_aliases', {})
            values = {key: value for key, value in effective.items()
                      if key in registry.parameter_keys(parameters['technology'])
                      or key == 'bitrate' and registry.normalize_id(parameters['technology']) == 'can_fd'}
            normalized = registry.normalize_parameters(parameters['technology'], values)
            for key in ('bitrate', 'payload_bytes', 'queue_size'):
                if key not in schema or not schema[key].get('required'):
                    required[key] = True
            for key, spec in schema.items():
                if spec.get('required'):
                    if scenario and spec.get('value_role') in {'EVIDENCE', 'REFERENCE'}:
                        continue
                    field = native_aliases.get(key, PARAMETER_CORE_ALIASES.get(key, key))
                    required[key] = field in normalized and normalized[field] is not None and normalized[field] != ''
            validation = registry.validate_parameters(parameters['technology'], values)
            profile_findings = effective.get('_simulation_parameter_findings', []) if scenario else validation['findings']
            required['profile_values'] = bool(effective.get('_simulation_parameters_usable')) if scenario else validation['status'] == 'VALID'
            # A configured primary bus cannot complete a mixed project whose
            # other declared technologies still have no saved configuration.
            primary = registry.normalize_id(parameters['technology'])
            other_technologies = {registry.normalize_id(network.get('technology'))
                                  for network in parameters.get('networks') or []} - {primary}
            for technology in sorted(other_technologies):
                try:
                    scoped = simulation_parameters_for_protocol(technology, parameters,
                                                               confirmed_parameters=parameters)
                    hardware_evidence = hardware_evidence and bool(scoped.get('_rate_evidenced'))
                    uses_scenario = uses_scenario or bool(scoped.get('_simulation_assumption_fields'))
                    required['technology:' + technology] = bool(scoped.get('_simulation_parameters_usable'))
                    profile_findings.extend({**finding, 'technology_id': technology}
                                            for finding in scoped.get('_simulation_parameter_findings', []))
                except (KeyError, ValueError) as error:
                    required['technology:' + technology] = False
                    hardware_evidence = False
                    profile_findings.append({'code': 'TECHNOLOGY_PARAMETER_INVALID', 'severity': 'BLOCKER',
                                             'technology_id': technology, 'message': str(error)})
        except ValueError as error:
            required['profile_values'] = False
            profile_findings = [{'code': 'TECHNOLOGY_PARAMETER_INVALID', 'severity': 'BLOCKER',
                                 'message': str(error)}]
        except KeyError:
            schema = {}
            required['technology'] = False
        invalid_numeric = [
            key
            for key, value in parameters.items()
            if isinstance(value, (int, float))
            and not isinstance(value, bool)
            and ((value < 0 and key not in schema)
                 or (key in {"bitrate", "cycle_ms", "duration_s"} and value <= 0))
        ]
        thresholds = [
            parameters.get("warning_threshold"),
            parameters.get("critical_threshold"),
            parameters.get("overload_threshold"),
        ]
        thresholds_valid = all(isinstance(value, (int, float)) for value in thresholds) and (
            0 <= float(thresholds[0]) < float(thresholds[1]) < float(thresholds[2]) <= 100
        )
        required["load_thresholds"] = thresholds_valid
        if 'technology_parameter_reviews' in parameters:
            reviews = registry.with_parameter_reviews(parameters)['technology_parameter_reviews']
            required['parameter_reviews'] = all(review['status'] == 'CONFIRMED' for review in reviews.values())
            for technology, review in reviews.items():
                if review['status'] == 'REVIEW_REQUIRED':
                    for changed in review['changed_parameters'] or [{'parameter': 'technology_profile'}]:
                        profile_findings.append({'code': 'CATALOG_PARAMETER_REVIEW_REQUIRED', 'severity': 'REVIEW',
                                                 'technology_id': technology, 'parameter': changed['parameter'],
                                                 'message': f"{technology}: {changed['parameter']} wurde seit der gespeicherten Prüfung geändert; den aktuellen Wert bestätigen."})
        target_bus_load = parameters.get("target_bus_load_percent", 60)
        required["target_bus_load"] = (
            isinstance(target_bus_load, (int, float))
            and not isinstance(target_bus_load, bool)
            and 0 <= float(target_bus_load) <= 100
        )
        complete = all(required.values()) and not invalid_numeric
        return {
            "status": "APPROVED" if complete else "IN_PROGRESS",
            "complete": complete,
            "uses_defaults": False,
            "required": required,
            "invalid_numeric": invalid_numeric,
            "profile_findings": profile_findings,
            "configuration_basis": "SAVED_SIMULATION_ASSUMPTIONS" if uses_scenario else "PROJECT_PARAMETERS",
            "hardware_evidence": hardware_evidence,
        }

    def _source_artifact_check(
        self,
        connection,
        step: str,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        if step == "engineering_model":
            check = self._model_artifact_check(connection)
            raw_rules = (state.get("context") or {}).get("engineering_scope_rules")
            mismatches = scope_count_mismatches(check["hardware_by_type"], raw_rules)
            if raw_rules:
                rules = normalize_engineering_scope_rules(raw_rules)
                for key, target in (rules.get("model_counts") or {}).items():
                    actual = int(check["counts"].get(key, 0))
                    if actual != int(target):
                        mismatches[key] = {
                            "target": int(target),
                            "actual": actual,
                            "missing": max(0, int(target) - actual),
                            "excess": max(0, actual - int(target)),
                        }
            check["scope_mismatches"] = mismatches
            if mismatches:
                check["complete"] = False
                if check["status"] == "COMPLETE":
                    check["status"] = "IN_PROGRESS"
            return check
        if step == "routing":
            return self._routing_artifact_check(connection, (state.get("parameters") or {}).get("simulation_scope"))
        if step == "network_editor":
            topology = state.get("topology") or {}
            check = self._topology_artifact_check(topology)
            if topology.get("nodes"):
                from backend.nis.engineering.network.physical_ports import topology_port_findings
                hardware = connection.execute("SELECT id FROM engineering_hardware_nodes WHERE project_id = %s", (self.project_id,)).fetchall()
                interfaces = connection.execute(
                    "SELECT id, hardware_node_id, technology, network_ref, channel_index, controller_ref, physical_port_ref "
                    "FROM engineering_hardware_interfaces WHERE project_id = %s", (self.project_id,),
                ).fetchall()
                findings = topology_port_findings(topology, hardware, interfaces)
                check["physical_findings"] = findings
                if findings:
                    check.update(complete=False, status="IN_PROGRESS")
            return check
        if step == "parameters":
            return self._parameter_artifact_check(state.get("parameters") or {})
        raise ValueError(f"Kein Quellen-Artefaktcheck fuer {step!r}.")

    def _bootstrap_statuses(self, connection, state: dict[str, Any]) -> dict[str, Any]:
        """Reconcile source statuses with real, project-scoped artifacts."""
        statuses = state["statuses"]
        observed_state = {
            **state,
            "statuses": dict(statuses),
            "stale_reasons": dict(state["stale_reasons"]),
        }
        checks: dict[str, Any] = {}
        changed = False
        for step in WORKFLOW_STEPS[:4]:
            check = self._source_artifact_check(connection, step, state)
            checks[step] = check
            if statuses.get(step) == "OUTDATED" and step != "parameters":
                continue
            expected = check["status"]
            previous = statuses.get(step)
            if previous != expected:
                statuses[step] = expected
                changed = True
                if previous in {"COMPLETE", "APPROVED"} and expected not in {"COMPLETE", "APPROVED"}:
                    reason = f"{WORKFLOW_LABELS[step]} besitzt kein vollstaendiges Artefakt mehr."
                    for dependent in WORKFLOW_STEPS[WORKFLOW_STEPS.index(step) + 1 :]:
                        if statuses.get(dependent) != "EMPTY":
                            statuses[dependent] = "OUTDATED"
                            state["stale_reasons"][dependent] = reason
        if changed:
            # Reconciliation is opportunistic for reads: never wait behind the
            # running writer or overwrite a commit made after our initial read.
            # Compare the full state because updates in one transaction may share
            # updated_at, and some legacy writers do not advance that timestamp.
            current = connection.execute(
                "SELECT * FROM engineering_workflow_projects WHERE project_id = %s FOR UPDATE SKIP LOCKED",
                (self.project_id,),
            ).fetchone()
            if current is not None and self._state(current) == observed_state:
                connection.execute(
                    "UPDATE engineering_workflow_projects SET statuses = %s::jsonb, "
                    "stale_reasons = %s::jsonb, updated_at = now() WHERE project_id = %s",
                    (_json(statuses), _json(state["stale_reasons"]), self.project_id),
                )
        return checks

    def artifact_status(self, step: str) -> dict[str, Any]:
        if step not in WORKFLOW_STEPS[:4]:
            raise ValueError("artifact_status ist nur fuer Quellschritte verfuegbar.")
        with get_connection() as connection:
            state = self._get_locked(connection)
            return self._source_artifact_check(connection, step, state)

    def refresh_source_status(
        self,
        step: str,
        *,
        actor: str | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Refresh one source status without invalidating an already aligned successor.

        This is intentionally narrower than ``mark_changed``: reconciliation can
        update route metadata to match the current topology without constituting a
        new upstream edit. In that case, bumping the routing version would make the
        topology stale again and create an invalidation loop.
        """
        if step not in WORKFLOW_STEPS[:4]:
            raise ValueError("refresh_source_status ist nur fuer Quellschritte verfuegbar.")
        with get_connection() as connection:
            state = self._get_locked(connection)
            status = self._source_artifact_check(connection, step, state)["status"]
            statuses = dict(state["statuses"])
            stale_reasons = dict(state["stale_reasons"])
            statuses[step] = status
            if status in {"OUTDATED", "ERROR"}:
                stale_reasons[step] = str(reason or f"{WORKFLOW_LABELS[step]} ist nicht aktuell.")
            else:
                stale_reasons.pop(step, None)
            connection.execute(
                """
                UPDATE engineering_workflow_projects
                SET statuses = %s::jsonb, stale_reasons = %s::jsonb, updated_at = now()
                WHERE project_id = %s
                """,
                (_json(statuses), _json(stale_reasons), self.project_id),
            )
            connection.execute(
                """
                INSERT INTO engineering_workflow_events
                    (project_id, step, event_type, reason, source_versions, actor)
                VALUES (%s, %s, 'STATUS_REFRESHED', %s, %s::jsonb, %s)
                """,
                (
                    self.project_id,
                    step,
                    str(reason or f"{WORKFLOW_LABELS[step]}-Status neu bewertet."),
                    _json(state["versions"]),
                    actor,
                ),
            )
        return self.get()

    def mark_changed(
        self,
        step: str,
        reason: str,
        *,
        status: str = "COMPLETE",
        actor: str | None = None,
    ) -> dict[str, Any]:
        normalize_step(step)
        reason = str(reason or f"{WORKFLOW_LABELS[step]} wurde geaendert.")
        with get_connection() as connection:
            state = self._get_locked(connection)
            if step in WORKFLOW_STEPS[:4] and status not in {"OUTDATED", "ERROR"}:
                status = self._source_artifact_check(connection, step, state)["status"]
            next_state = transition_state(state, step, reason, status=status)
            connection.execute(
                """
                UPDATE engineering_workflow_projects
                SET active_step = %s, versions = %s::jsonb, statuses = %s::jsonb,
                    stale_reasons = %s::jsonb, updated_at = now()
                WHERE project_id = %s
                """,
                (
                    step,
                    _json(next_state["versions"]),
                    _json(next_state["statuses"]),
                    _json(next_state["stale_reasons"]),
                    self.project_id,
                ),
            )
            changed_index = WORKFLOW_STEPS.index(step)
            analysis_types = []
            if changed_index < WORKFLOW_STEPS.index("capacity_timing"):
                analysis_types.append("capacity_timing")
            if changed_index < WORKFLOW_STEPS.index("validation"):
                analysis_types.append("preflight")
            if analysis_types:
                connection.execute(
                    """
                    UPDATE engineering_analysis_snapshots
                    SET is_outdated = TRUE, status = 'OUTDATED', outdated_reason = %s
                    WHERE project_id = %s AND analysis_type = ANY(%s) AND is_outdated = FALSE
                    """,
                    (reason, self.project_id, analysis_types),
                )
            if changed_index < WORKFLOW_STEPS.index("simulation"):
                connection.execute(
                    """
                    UPDATE engineering_simulation_snapshots
                    SET is_outdated = TRUE, status = 'OUTDATED', outdated_reason = %s, updated_at = now()
                    WHERE project_id = %s AND is_outdated = FALSE
                    """,
                    (reason, self.project_id),
                )
            if changed_index < WORKFLOW_STEPS.index("data_science_intelligence"):
                connection.execute(
                    """
                    UPDATE engineering_analysis_snapshots
                    SET is_outdated = TRUE, status = 'OUTDATED', outdated_reason = %s
                    WHERE project_id = %s AND analysis_type = 'intelligence' AND is_outdated = FALSE
                    """,
                    (reason, self.project_id),
                )
            connection.execute(
                """
                INSERT INTO engineering_workflow_events
                    (project_id, step, event_type, reason, source_versions, actor)
                VALUES (%s, %s, 'CHANGED', %s, %s::jsonb, %s)
                """,
                (self.project_id, step, reason, _json(next_state["versions"]), actor),
            )
        return self.get()

    def set_context(self, context: dict[str, Any], *, summary: bool = False,
                    client_write: bool = False, execution_guard: dict | None = None) -> dict[str, Any]:
        allowed = {
            "communication_sizing_history",
            "communication_sizing_receipt",
            "agent_execution",
            "agent_wizard_status",
            "wizard_request",
            "active_workflow_step",
            "engineering_wizard_settings",
            "engineering_scope_rules",
            "selected_object",
            "selected_route",
            "selected_network",
            "selected_signal",
            "selected_simulation",
        }
        cleaned = {key: value for key, value in context.items() if key in allowed}
        if "engineering_scope_rules" in cleaned:
            cleaned["engineering_scope_rules"] = normalize_engineering_scope_rules(
                cleaned["engineering_scope_rules"]
            )
        if "engineering_wizard_settings" in cleaned:
            cleaned["engineering_wizard_settings"] = normalize_engineering_wizard_settings(
                cleaned["engineering_wizard_settings"]
            )
        active_step = cleaned.get("active_workflow_step")
        if active_step:
            normalize_step(str(active_step))
        with get_connection() as connection:
            state = self._get_locked(connection)
            if client_write and (state['context'].get('wizard_request') or {}).get('version') == 2:
                if {'agent_execution', 'agent_wizard_status', 'wizard_request'} & cleaned.keys():
                    raise WorkflowConflictError('Der Wizardzustand ist serverseitig verwaltet. Bitte das passende Auftragskommando verwenden.')
            current_execution = state["context"].get("agent_execution") or {}
            if execution_guard is not None and any(current_execution.get(key) != value for key, value in execution_guard.items()):
                raise WorkflowConflictError('Der Agentenlauf wurde inzwischen fortgesetzt oder beendet.')
            next_execution = cleaned.get("agent_execution") or {}
            if (
                isinstance(current_execution, dict)
                and isinstance(next_execution, dict)
                and current_execution.get("state") == "CANCELED"
                and current_execution.get("run_id")
                and current_execution.get("run_id") == next_execution.get("run_id")
                and next_execution.get("state") != "CANCELED"
            ):
                cleaned.pop("agent_execution", None)
            current_wizard = state["context"].get("agent_wizard_status") or {}
            next_wizard = cleaned.get("agent_wizard_status") or {}
            if (
                isinstance(current_wizard, dict)
                and isinstance(next_wizard, dict)
                and current_wizard.get("status") == "CANCELED"
                and current_wizard.get("run_id")
                and current_wizard.get("run_id") == next_wizard.get("run_id")
                and next_wizard.get("status") != "CANCELED"
            ):
                cleaned.pop("agent_wizard_status", None)
            merged = {**state["context"], **cleaned, "active_project": self.project_id}
            revision = state.get('parameter_storage', {}).get('revision')
            if revision:
                merged['_user_values_revision'] = revision
            raw_wizard_settings = context.get('engineering_wizard_settings')
            if (isinstance(raw_wizard_settings, dict)
                    and isinstance(raw_wizard_settings.get('project_name'), str)
                    and raw_wizard_settings['project_name'].strip()):
                merged['project_name'] = cleaned['engineering_wizard_settings']['project_name']
            connection.execute(
                """
                UPDATE engineering_workflow_projects
                SET active_step = %s, context = %s::jsonb, updated_at = now()
                WHERE project_id = %s
                """,
                (active_step or state["active_step"], _json(merged), self.project_id),
            )
        return self.get(summary=summary)

    def rename_project(self, name: str) -> dict[str, str]:
        if not isinstance(name, str):
            raise EngineeringValidationError('Projektname muss Text sein.')
        normalized = name.strip()
        if not normalized or len(normalized) > 120 or any(ord(char) < 32 or ord(char) == 127 for char in normalized):
            raise EngineeringValidationError('Projektname muss 1 bis 120 Zeichen ohne Steuerzeichen enthalten.')
        with get_connection() as connection:
            row = connection.execute(
                'SELECT context, parameters FROM engineering_workflow_projects WHERE project_id = %s FOR UPDATE',
                (self.project_id,),
            ).fetchone()
            if row is None:
                raise EngineeringValidationError('Projekt nicht gefunden.')
            context = row['context'] or {}
            current_settings = context.get('engineering_wizard_settings')
            if isinstance(current_settings, dict):
                settings = {**current_settings, 'project_name': normalized}
            else:
                industry = (row['parameters'] or {}).get('industry')
                settings = normalize_engineering_wizard_settings({
                    'project_name': normalized,
                    'model_type': industry if isinstance(industry, str) else 'custom',
                })
            updated = {**context, 'project_name': normalized, 'engineering_wizard_settings': settings}
            connection.execute(
                'UPDATE engineering_workflow_projects SET context = %s::jsonb, updated_at = now() WHERE project_id = %s',
                (_json(updated), self.project_id),
            )
        return {'project_id': self.project_id, 'name': normalized}

    def save_parameters(self, parameters: dict[str, Any], actor: str | None = None) -> dict[str, Any]:
        if isinstance(parameters, dict) and 'technology_parameter_reviews' in parameters:
            from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
            parameters = DEFAULT_TECHNOLOGY_REGISTRY.with_parameter_reviews(parameters)
        if isinstance(parameters, dict) and 'spatial_architecture' in parameters:
            from backend.nis.engineering.structure.spatial_architecture import architecture_from
            parameters = {**parameters, 'spatial_architecture': architecture_from(parameters)}
        if "communication_sizing" in parameters:
            from backend.nis.engineering.capacity.dimensioning import policy_for
            policy_for(parameters)
        if not isinstance(parameters, dict) or not parameters:
            raise ValueError("parameters muss ein nicht-leeres Objekt sein.")
        with get_connection() as connection:
            state = self._get_locked(connection)
            self._validate_parameter_reviews(parameters, state['parameters'])
            explicit_scope = "simulation_scope" in parameters
            # Parameter forms must not erase the separately confirmed architecture.
            for key in ('spatial_architecture', 'spatial_zoning'):
                if key not in parameters and key in state['parameters']:
                    parameters = {**parameters, key: state['parameters'][key]}
            if not explicit_scope and "simulation_scope" in (state.get("parameters") or {}):
                parameters = {**parameters, "simulation_scope": state["parameters"]["simulation_scope"]}
            if explicit_scope:
                from backend.nis.engineering.simulation_scope import normalize_simulation_scope
                normalized_scope = normalize_simulation_scope(parameters["simulation_scope"])
                previous_scope = (state.get("parameters") or {}).get("simulation_scope")
                if normalize_simulation_scope(previous_scope) != normalized_scope:
                    normalized_scope = normalize_simulation_scope(parameters["simulation_scope"], require_reason=True)
                elif "simulation_scope" in state["parameters"]:
                    # Preserve an unchanged legacy selection without forcing an
                    # unrelated parameter edit to supply a new justification.
                    normalized_scope = previous_scope
                parameters = {**parameters, "simulation_scope": normalized_scope}
            unchanged = state["parameters"] == parameters
            check = self._parameter_artifact_check(parameters)
            already_current = state["statuses"]["parameters"] == check["status"]
            # The file leads user values; refresh the project-scoped runtime
            # projection even when the submitted file values did not change.
            connection.execute(
                "UPDATE engineering_workflow_projects SET parameters = %s::jsonb WHERE project_id = %s",
                (_json(parameters), self.project_id),
            )
            stage_user_defined_values(self.project_id, parameters, connection)
        if unchanged and already_current:
            return self.get()
        return self.mark_changed(
            "parameters",
            "Technologie- oder Timing-Parameter wurden bestaetigt." if unchanged else "Technologie- oder Timing-Parameter wurden geaendert.",
            status=check["status"],
            actor=actor,
        )

    @staticmethod
    def _validate_parameter_reviews(parameters: dict[str, Any], previous: dict[str, Any]) -> None:
        """Validate edited groups/networks against the same authoritative profile."""
        from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY as registry

        def validate(technology, values, *, partial=False):
            result = registry.validate_parameters(technology, values)
            if result['status'] != 'VALID' and not (partial and result['status'] == 'UNVERIFIED'):
                raise ValueError('; '.join(f"{item['code']}: {item['message']}" for item in result['findings']))

        keys = registry.parameter_keys()
        assumptions = parameters.get('simulation_parameter_assumptions', {})
        if not isinstance(assumptions, dict):
            raise ValueError('simulation_parameter_assumptions muss ein Objekt sein.')
        for assumed_technology, group in assumptions.items():
            if not isinstance(group, dict) or not isinstance(group.get('values'), dict) or not isinstance(group.get('provenance'), dict):
                raise ValueError('Simulationsannahmen benötigen Werte und Herkunft.')
            allowed = registry.parameter_keys(assumed_technology)
            if set(group['values']) - allowed:
                raise ValueError('Fremde Parameter in den Simulationsannahmen.')
            for key, value in group['values'].items():
                proof = group['provenance'].get(key) or {}
                if (proof.get('source') != 'NIS_SIMULATION_ASSUMPTION' or proof.get('status') != 'ASSUMED'
                        or proof.get('technology') != assumed_technology or proof.get('hardware_evidence') is not False
                        or proof.get('value') != value):
                    raise ValueError('Simulationsannahmen dürfen keine Gerätebestätigung vortäuschen.')
        technology = parameters.get('technology')
        values = {key: parameters[key] for key in keys if key in parameters and parameters[key] is not None}
        if values and technology and (technology != previous.get('technology') or any(parameters.get(key) != previous.get(key) for key in keys)):
            result = registry.validate_parameters(technology, values)
            if result['status'] in {'INVALID', 'UNKNOWN'}:
                raise ValueError('; '.join(f"{item['code']}: {item['message']}" for item in result['findings']))

        groups = parameters.get('technology_parameters', {})
        if not isinstance(groups, dict): raise ValueError('technology_parameters muss ein Objekt sein.')
        for technology, group in groups.items():
            if not isinstance(group, dict) or not isinstance(group.get('values'), dict) or not isinstance(group.get('provenance'), dict):
                raise ValueError('Technologieparameter benötigen Werte und Bestätigungsnachweise.')
            # Unedited historical groups remain reviewable. Consumers filter
            # by the current profile; storing another group's correction must
            # not erase or implicitly reconfirm these old device facts.
            if group == (previous.get('technology_parameters') or {}).get(technology):
                continue
            allowed = registry.parameter_keys(technology)
            if 'data_bitrate' in allowed: allowed.add('bitrate')
            foreign = set(group['values']) - allowed
            if foreign:
                phases = {'bitrate', 'bitrate_bps', 'arbitration_bitrate', 'nominal_bitrate_bps', 'data_bitrate', 'data_bitrate_bps'}
                code = 'TECHNOLOGY_RATE_MODEL_MISMATCH' if foreign & phases else 'TECHNOLOGY_PARAMETER_NOT_APPLICABLE'
                raise ValueError(f'{code}: Fremde Parameter im Technologieprofil: {", ".join(sorted(foreign))}.')
            for key, value in group['values'].items():
                proof = group['provenance'].get(key) or {}
                if proof.get('source') != 'USER_CONFIRMED' or proof.get('status') != 'CONFIRMED' or proof.get('value') != value:
                    raise ValueError('Technologieparameter sind noch nicht bestätigt.')
            # Each supplied value is reviewed individually. Missing device facts
            # remain UNVERIFIED at the profile/capacity gates; they must not stop
            # the user from preserving an already checked clock or address.
            validate(technology, group['values'], partial=True)
        old_networks = {str(item.get('id')): item for item in previous.get('networks', [])}
        network_keys = registry.parameter_keys()
        for network in parameters.get('networks', []):
            old = old_networks.get(str(network.get('id')), {})
            values = {key: network[key] for key in network_keys if key in network}
            if values and (network.get('technology') != old.get('technology') or any(network.get(key) != old.get(key) for key in network_keys)):
                validate(network.get('technology'), values, partial=True)

    def save_topology(self, topology: dict[str, Any], actor: str | None = None, *, layout_positions: dict | None = None) -> dict[str, Any]:
        if not isinstance(topology, dict) or not isinstance(topology.get("nodes"), list):
            raise ValueError("topology.nodes muss eine Liste sein.")
        if not topology['nodes']:
            topology = {**topology, 'edges': []}
            topology.pop('scene', None)
        with get_connection() as connection:
            state = self._get_locked(connection)
            if topology.get('nodes') and isinstance(topology.get('edges', []), list) and all(e.get('physicalNetworkId') for e in topology.get('edges', [])):
                zoning = state['parameters'].get('spatial_zoning') or {}
                if zoning.get('enabled'):
                    from backend.nis.engineering.structure.spatial_zoning import zone_findings
                    from backend.nis.engineering.pagination import all_pages
                    from backend.nis.infrastructure.persistence.repository import list_objects
                    findings = zone_findings(topology, all_pages(list_objects, 'HardwareNode'),
                        prompt=(state.get('context', {}).get('wizard_request') or {}).get('prompt', ''),
                        driving_side=zoning.get('driving_side'), parameters=state['parameters'])
                    if findings:
                        raise ValueError('Einbauzonen dürfen nicht auf einem lokalen Bus gemischt werden. ' + findings[0]['message'])
                from backend.nis.engineering.network.network_scene import build_network_scene
                from backend.nis.engineering.network.network_scene import model_signature
                from backend.nis.engineering.network.network_scene import SCENE_VERSION
                old_scene = state['topology'].get('scene') or {}
                scene = topology.get('scene') or {}
                if scene != old_scene or scene.get('version') != SCENE_VERSION or scene.get('modelSignature') != model_signature(topology):
                    context = state.get('context') or {}
                    prompt = (context.get('wizard_request') or {}).get('prompt', '')
                    topology = build_network_scene(topology, prompt, positions=old_scene.get('manualPositions') if layout_positions is None else layout_positions)
            unchanged = state["topology"] == topology
            layout_only = is_topology_layout_only_change(state["topology"], topology)
            check = self._topology_artifact_check(topology)
            already_current = state["statuses"]["network_editor"] == check["status"]
            if not unchanged:
                connection.execute(
                    "UPDATE engineering_workflow_projects SET topology = %s::jsonb WHERE project_id = %s",
                    (_json(topology), self.project_id),
                )
        if layout_only:
            return self.get()
        if unchanged and already_current:
            return self.get()
        return self.mark_changed(
            "network_editor",
            "Die technische Netzwerktopologie wurde bestaetigt." if unchanged else "Die technische Netzwerktopologie wurde geaendert.",
            status=check["status"],
            actor=actor,
        )

    def network_view(self) -> dict:
        """Read the prepared scene without analyses, simulation results or layout writes."""
        with get_connection() as connection:
            row = connection.execute(
                'SELECT topology, parameters, versions, context FROM engineering_workflow_projects WHERE project_id = %s',
                (self.project_id,),
            ).fetchone()
        topology = (row or {}).get('topology') or {'nodes': [], 'edges': []}
        parameters = project_parameter_values(self.project_id, (row or {}).get('parameters') or {}, (row or {}).get('context') or {})
        return {'project_id': self.project_id, 'topology': topology,
                'edit_tokens': {'topology': edit_token(topology), 'parameters': edit_token(parameters)}, 'versions': (row or {}).get('versions') or {}}

    def rename_network(self, network_id: str, name: str, *, expected_token, expected_parameters_token):
        from backend.nis.engineering.network.network_naming import rename_network_with_interfaces
        if not expected_token or not expected_parameters_token:
            raise ValueError('Die aktuelle Projektversion fehlt. Bitte die Ansicht neu laden.')
        with get_connection() as connection:
            state = self._get_locked(connection)
            check_edit_token(expected_token, state['topology'])
            check_edit_token(expected_parameters_token, state['parameters'])
            parameters, topology = rename_network_with_interfaces(state, network_id, name)
            # A label edit does not change communication or invalidate timing results.
            connection.execute(
                'UPDATE engineering_workflow_projects SET parameters = %s::jsonb, topology = %s::jsonb, updated_at = now() WHERE project_id = %s',
                (_json(parameters), _json(topology), self.project_id),
            )
            stage_user_defined_values(self.project_id, parameters, connection)
        return self.get()

    def normalize_ethernet_names(self, *, expected_token, expected_parameters_token):
        from backend.nis.engineering.naming import ethernet_names
        from backend.nis.engineering.network.network_naming import rename_network_with_interfaces
        if not expected_token or not expected_parameters_token:
            raise ValueError('Die aktuelle Projektversion fehlt. Bitte die Ansicht neu laden.')
        with get_connection() as connection:
            state = self._get_locked(connection)
            check_edit_token(expected_token, state['topology'])
            check_edit_token(expected_parameters_token, state['parameters'])
            named = ethernet_names(state['parameters'].get('networks', []), topology=state['topology'])
            for network_id, row in named.items():
                old = next(n for n in state['parameters']['networks'] if n['id'] == network_id)
                if old.get('name') == row.get('name'):
                    continue
                parameters, topology = rename_network_with_interfaces(state, network_id, row['name'], name_source='generated')
                next(n for n in parameters['networks'] if n['id'] == network_id).update(name_context=row['name_context'])
                state.update(parameters=parameters, topology=topology)
            connection.execute(
                'UPDATE engineering_workflow_projects SET parameters = %s::jsonb, topology = %s::jsonb, updated_at = now() WHERE project_id = %s',
                (_json(state['parameters']), _json(state['topology']), self.project_id))
            stage_user_defined_values(self.project_id, state['parameters'], connection)
        return self.get()

    def prepare_network_view(self, *, expected_token=None, positions: dict | None = None, reset=False, bus_routes=None, reset_wires=False) -> dict:
        """Explicit rebuild or manual layout save, atomic and independent of model status."""
        from backend.nis.engineering.network.network_scene import build_network_scene
        with get_connection() as connection:
            state = self._get_locked(connection)
            check_edit_token(expected_token, state['topology'])
            old = state['topology'].get('scene') or {}
            manual = {} if reset else {**old.get('manualPositions', {})}
            if not reset:
                for node_id, position in (positions or {}).items():
                    if not isinstance(position, dict):
                        raise ValueError('Jede Knotenposition muss ein Objekt sein.')
                    manual[node_id] = {**manual.get(node_id, {}), **position}
            if reset_wires:
                connected = {edge[side + 'Port'] for edge in state['topology'].get('edges', []) for side in ('source', 'target')}
                manual = {key: {**value, 'ports': {port: placement for port, placement in (value.get('ports') or {}).items() if port not in connected}}
                          for key, value in manual.items()}
            topology = build_network_scene(state['topology'], (state['context'].get('wizard_request') or {}).get('prompt', ''),
                                           positions=manual, bus_routes={} if reset or reset_wires else bus_routes)
            connection.execute('UPDATE engineering_workflow_projects SET topology = %s::jsonb WHERE project_id = %s',
                               (_json(topology), self.project_id))
        return self.network_view()

    def get_topology_layout(self, topology_key: str, layout_version: int) -> dict[str, Any]:
        key = str(topology_key or "").strip()
        version = int(layout_version)
        if not key or version < 1:
            raise ValueError("topology_key und eine positive layout_version sind erforderlich.")
        with get_connection() as connection:
            self._ensure(connection)
            rows = connection.execute(
                """
                SELECT node_id, x, y, width, height, ports, updated_at
                FROM engineering_topology_layouts
                WHERE project_id = %s AND topology_key = %s AND layout_version = %s
                ORDER BY node_id
                """,
                (self.project_id, key, version),
            ).fetchall()
        return {
            "project_id": self.project_id,
            "topology_key": key,
            "layout_version": version,
            "nodes": [self._serialize_row(row) for row in rows],
        }

    def save_topology_layout(
        self,
        topology_key: str,
        layout_version: int,
        nodes: list[dict[str, Any]],
    ) -> dict[str, Any]:
        key = str(topology_key or "").strip()
        version = int(layout_version)
        if not key or version < 1 or not isinstance(nodes, list):
            raise ValueError("topology_key, layout_version und nodes sind erforderlich.")

        normalized: dict[str, dict[str, Any]] = {}
        for raw_node in nodes:
            if not isinstance(raw_node, dict):
                raise ValueError("Jeder Layout-Knoten muss ein Objekt sein.")
            node_id = str(raw_node.get("node_id") or "").strip()
            try:
                x = float(raw_node["x"])
                y = float(raw_node["y"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError("Jeder Layout-Knoten benoetigt endliche x/y-Koordinaten.") from error
            if not node_id or not math.isfinite(x) or not math.isfinite(y):
                raise ValueError("Jeder Layout-Knoten benoetigt ID und endliche x/y-Koordinaten.")

            dimensions: dict[str, float | None] = {}
            for field in ("width", "height"):
                value = raw_node.get(field)
                if value is None:
                    dimensions[field] = None
                    continue
                number = float(value)
                if not math.isfinite(number) or number <= 0:
                    raise ValueError(f"{field} muss positiv und endlich sein.")
                dimensions[field] = number

            raw_ports = raw_node.get("ports") or {}
            if not isinstance(raw_ports, dict):
                raise ValueError("ports muss ein Objekt sein.")
            ports: dict[str, dict[str, Any]] = {}
            for port_id, raw_port in raw_ports.items():
                if not isinstance(raw_port, dict) or raw_port.get("side") not in {"left", "right", "top", "bottom"}:
                    raise ValueError("Jeder Layout-Port benoetigt eine gueltige Seite.")
                offset = float(raw_port.get("offset", 0.5))
                if not math.isfinite(offset):
                    raise ValueError("Port-Offsets muessen endlich sein.")
                ports[str(port_id)] = {"side": raw_port["side"], "offset": max(0.0, min(1.0, offset))}

            normalized[node_id] = {
                "node_id": node_id,
                "x": x,
                "y": y,
                "width": dimensions["width"],
                "height": dimensions["height"],
                "ports": ports,
            }

        with get_connection() as connection:
            self._ensure(connection)
            connection.execute(
                "DELETE FROM engineering_topology_layouts WHERE project_id = %s AND topology_key = %s AND layout_version = %s",
                (self.project_id, key, version),
            )
            for node in normalized.values():
                connection.execute(
                    """
                    INSERT INTO engineering_topology_layouts
                        (project_id, topology_key, layout_version, node_id, x, y, width, height, ports)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    (
                        self.project_id,
                        key,
                        version,
                        node["node_id"],
                        node["x"],
                        node["y"],
                        node["width"],
                        node["height"],
                        _json(node["ports"]),
                    ),
                )
        return self.get_topology_layout(key, version)

    def create_analysis_snapshot(
        self,
        analysis_type: str,
        *,
        input_data: dict[str, Any],
        results: dict[str, Any],
        findings: list[dict[str, Any]],
        provenance: dict[str, Any],
        status: str,
    ) -> dict[str, Any]:
        if analysis_type not in {"capacity_timing", "preflight", "intelligence"}:
            raise ValueError("Unbekannter Analysetyp.")
        step = {
            "capacity_timing": "capacity_timing",
            "preflight": "validation",
            "intelligence": "data_science_intelligence",
        }[analysis_type]
        with get_connection() as connection:
            state = self._get_locked(connection)
            reason = {
                "capacity_timing": "Capacity & Timing wurde neu berechnet.",
                "preflight": "Validation / Preflight wurde neu ausgefuehrt.",
                "intelligence": "Data Science & Intelligence wurde neu bewertet.",
            }[analysis_type]
            next_state = transition_state(state, step, reason, status=status)
            connection.execute(
                """
                UPDATE engineering_analysis_snapshots
                SET is_outdated = TRUE, status = 'OUTDATED', outdated_reason = %s
                WHERE project_id = %s AND analysis_type = %s AND is_outdated = FALSE
                """,
                ("Durch einen neueren Snapshot ersetzt.", self.project_id, analysis_type),
            )
            if analysis_type == "capacity_timing":
                connection.execute(
                    """
                    UPDATE engineering_analysis_snapshots
                    SET is_outdated = TRUE, status = 'OUTDATED', outdated_reason = %s
                    WHERE project_id = %s AND analysis_type = 'preflight' AND is_outdated = FALSE
                    """,
                    (reason, self.project_id),
                )
            if analysis_type in {"capacity_timing", "preflight"}:
                connection.execute(
                    """
                    UPDATE engineering_simulation_snapshots
                    SET is_outdated = TRUE, status = 'OUTDATED', outdated_reason = %s, updated_at = now()
                    WHERE project_id = %s AND is_outdated = FALSE
                    """,
                    (reason, self.project_id),
                )
            row = connection.execute(
                """
                INSERT INTO engineering_analysis_snapshots
                    (project_id, analysis_type, source_versions, input_data, results,
                     findings, provenance, status)
                VALUES (%s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s)
                RETURNING *
                """,
                (
                    self.project_id,
                    analysis_type,
                    _json(next_state["versions"]),
                    _json(input_data),
                    _json(results),
                    _json(findings),
                    _json({**provenance, "timestamp": provenance.get("timestamp") or _now()}),
                    status,
                ),
            ).fetchone()
            connection.execute(
                """
                UPDATE engineering_workflow_projects
                SET versions = %s::jsonb, statuses = %s::jsonb,
                    stale_reasons = %s::jsonb, active_step = %s, updated_at = now()
                WHERE project_id = %s
                """,
                (
                    _json(next_state["versions"]),
                    _json(next_state["statuses"]),
                    _json(next_state["stale_reasons"]),
                    step,
                    self.project_id,
                ),
            )
        return self._serialize_row(row)

    def latest_analysis(self, analysis_type: str, *, include_outdated: bool = False) -> dict[str, Any] | None:
        query = """
            SELECT * FROM engineering_analysis_snapshots
            WHERE project_id = %s AND analysis_type = %s
        """
        if not include_outdated:
            query += " AND is_outdated = FALSE"
        query += " ORDER BY created_at DESC LIMIT 1"
        with get_connection() as connection:
            row = connection.execute(query, (self.project_id, analysis_type)).fetchone()
        return self._serialize_row(row) if row else None

    def create_simulation_snapshot(self, configuration: dict[str, Any], *, metadata_only: bool = False) -> dict[str, Any]:
        from backend.nis.app.build_info import build_info
        from backend.nis.engineering.simulation_scope import normalize_simulation_scope
        configuration = {**configuration, "release": build_info()}
        validation = self.latest_analysis("preflight")
        if not validation or validation["status"] not in {"COMPLETE", "APPROVED", "WARNING"}:
            raise WorkflowConflictError("Ein aktueller, erfolgreicher Preflight ist erforderlich.")
        decision = (validation.get("results") or {}).get("preflight_status")
        if decision is not None and (
            decision not in {"READY", "READY_WITH_WARNINGS"}
            or (validation.get("results") or {}).get("ready_for_simulation") is not True
        ):
            raise WorkflowConflictError(f"Der Preflight erlaubt keine Simulation ({decision}).")
        with get_connection() as connection:
            state = self._get_locked(connection)
            persisted_scope = normalize_simulation_scope((state.get("parameters") or {}).get("simulation_scope"))
            scenario = configuration.get("scenario") or {}
            for supplied_scope in (configuration.get("simulation_scope"), scenario.get("simulation_scope")):
                if supplied_scope is not None and normalize_simulation_scope(supplied_scope) != persisted_scope:
                    raise WorkflowConflictError("Der Simulationsumfang weicht vom Preflight ab. Umfang speichern und erneut prüfen.")
            configuration = {**configuration, "simulation_scope": persisted_scope,
                             "scenario": {**scenario, "simulation_scope": persisted_scope}}
            model = configuration.get("engineering_model") or {}
            if model:
                # Scope filtering has already reduced the runtime model. Count
                # against the canonical inventory while holding this project's
                # lock; a supplied coverage claim is never an authorization.
                messages = connection.execute(
                    "SELECT id, name, configuration, lifecycle_state FROM engineering_messages WHERE project_id = %s", (self.project_id,),
                ).fetchall()
                signals = connection.execute(
                    "SELECT id, message_id, lifecycle_state FROM engineering_signals WHERE project_id = %s", (self.project_id,),
                ).fetchall()
                declared_routes = connection.execute(
                    "SELECT id, payload, status FROM engineering_routing_entries WHERE project_id = %s", (self.project_id,),
                ).fetchall()
                coverage = simulation_coverage(messages, signals,
                                               configuration.get("communications") or [], persisted_scope,
                                               declared_transports=declared_routes)
                if not coverage["complete"]:
                    raise WorkflowConflictError(
                        f"Simulationsumfang nicht vollständig ausführbar: {len(coverage['missing_message_ids'])} Nachrichten "
                        f"und {len(coverage['missing_signal_ids'])} Signale ohne Transport. " + " ".join(coverage["errors"])
                    )
                configuration = {**configuration, "scope_coverage": coverage}
            validation_sources = validation["source_versions"]
            if any(
                validation_sources.get(step) != state["versions"].get(step)
                for step in WORKFLOW_STEPS[: WORKFLOW_STEPS.index("simulation")]
            ):
                raise WorkflowConflictError("Der Preflight passt nicht mehr zu den aktuellen Quelldaten.")
            capacity = self.latest_analysis("capacity_timing") or {}
            next_state = set_step_status(state, "simulation", "IN_PROGRESS")
            next_versions = next_state["versions"]
            next_versions["simulation"] = int(next_versions.get("simulation", 0)) + 1
            connection.execute(
                """
                UPDATE engineering_simulation_snapshots
                SET is_outdated = TRUE, status = 'OUTDATED',
                    outdated_reason = 'Durch einen neueren Simulationslauf ersetzt.',
                    updated_at = now()
                WHERE project_id = %s AND is_outdated = FALSE
                """,
                (self.project_id,),
            )
            # Creation callers that only dispatch the persisted snapshot need its
            # identity and revision, not the full frozen model or capacity report.
            # The default remains the complete response for existing clients.
            returning = ("id, project_id, source_versions, validation_snapshot_id, status, job_id, "
                         "created_at, updated_at, is_outdated, outdated_reason" if metadata_only else "*")
            row = connection.execute(
                f"""
                INSERT INTO engineering_simulation_snapshots
                    (project_id, source_versions, validation_snapshot_id, configuration, calculated_metrics)
                VALUES (%s, %s::jsonb, %s, %s::jsonb, %s::jsonb)
                RETURNING {returning}
                """,
                (
                    self.project_id,
                    _json(next_versions),
                    validation["id"],
                    _json(configuration),
                    _json(capacity.get("results") or {}),
                ),
            ).fetchone()
            connection.execute(
                """
                UPDATE engineering_workflow_projects
                SET versions = %s::jsonb, statuses = %s::jsonb,
                    stale_reasons = %s::jsonb, active_step = 'simulation', updated_at = now()
                WHERE project_id = %s
                """,
                (
                    _json(next_versions),
                    _json(next_state["statuses"]),
                    _json(next_state["stale_reasons"]),
                    self.project_id,
                ),
            )
        return self._serialize_row(row)

    def get_simulation_snapshot(self, snapshot_id: str, *, require_current: bool = False,
                                metadata_only: bool = False, configuration_only: bool = False) -> dict[str, Any] | None:
        # Recovery must bind the frozen input and current revision in one read.
        # Missing legacy revision metadata is not authority to execute again.
        columns = ("id, project_id, source_versions, status, job_id, is_outdated, outdated_reason"
                   if metadata_only else "*")
        if configuration_only:
            columns = ("id, project_id, source_versions, status, job_id, is_outdated, outdated_reason, configuration, "
                       "result->'runtime_metrics'->'networks' AS analysis_network_metrics, "
                       "result->'model_simulation'->'bus_load' AS analysis_bus_load")
        query = f"SELECT {columns} FROM engineering_simulation_snapshots WHERE id = %s AND project_id = %s"
        if require_current:
            selected = ', '.join('snapshot.' + column.strip() for column in columns.split(','))
            query = f"""
                SELECT {selected} FROM engineering_simulation_snapshots AS snapshot
                JOIN engineering_workflow_projects AS project ON project.project_id = snapshot.project_id
                WHERE snapshot.id = %s AND snapshot.project_id = %s
                  AND jsonb_typeof(snapshot.source_versions -> 'simulation') = 'number'
                  AND snapshot.source_versions -> 'simulation' = project.versions -> 'simulation'
            """
        with get_connection() as connection:
            row = connection.execute(query, (snapshot_id, self.project_id)).fetchone()
        return self._serialize_row(row) if row else None

    def claim_simulation_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        """Atomically reserve a validated snapshot for exactly one submission."""
        with get_connection() as connection:
            self._get_locked(connection)
            row = connection.execute(
                "UPDATE engineering_simulation_snapshots SET status = 'RUNNING', updated_at = now() "
                "WHERE id = %s AND project_id = %s AND status = 'READY' AND is_outdated = FALSE RETURNING *",
                (snapshot_id, self.project_id),
            ).fetchone()
            if row is None:
                raise WorkflowConflictError("Der SimulationSnapshot wurde bereits gestartet oder ist veraltet.")
        return self._serialize_row(row)

    def update_simulation_snapshot(
        self,
        snapshot_id: str,
        *,
        status: str,
        job_id: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> None:
        with get_connection() as connection:
            state = self._get_locked(connection)
            # Read only what this transition needs, under the same project and
            # snapshot locks used by cancellation/invalidation. A completed
            # result can be tens of MB; never fetch it back merely to set status.
            snapshot_columns = "source_versions, job_id"
            if status == "COMPLETED":
                snapshot_columns += ", configuration"
            updated = connection.execute(
                f"SELECT {snapshot_columns} FROM engineering_simulation_snapshots "
                "WHERE id = %s AND project_id = %s "
                "AND status <> 'CANCELED' AND is_outdated = FALSE FOR UPDATE",
                (snapshot_id, self.project_id),
            ).fetchone()
            if not updated:
                return
            snapshot_versions = updated.get("source_versions") or {}
            if snapshot_versions.get("simulation") != state["versions"].get("simulation"):
                return
            assessment = None
            if status == "COMPLETED":
                assessment = assess_simulation(updated.get("configuration") or {}, result)
                if isinstance(result, dict):
                    result["assessment"] = assessment
            # Assessment and the complete raw result are committed together.
            # COALESCE preserves existing evidence for status-only transitions.
            serialized_result = _json(result) if result is not None else None
            persisted = connection.execute(
                """
                UPDATE engineering_simulation_snapshots
                SET status = CASE WHEN is_outdated THEN status ELSE %s END,
                    job_id = COALESCE(%s, job_id),
                    result = COALESCE(%s::jsonb, result),
                    updated_at = now()
                WHERE id = %s AND project_id = %s
                  AND status <> 'CANCELED' AND is_outdated = FALSE
                RETURNING id
                """,
                (status, job_id, serialized_result, snapshot_id, self.project_id),
            ).fetchone()
            if not persisted:
                return
            next_state = set_step_status(
                state,
                "simulation",
                "COMPLETE" if status == "COMPLETED" else ("ERROR" if status in {"FAILED", "CANCELED"} else "IN_PROGRESS"),
            )
            step = "simulation"
            if status == "COMPLETED":
                next_state = set_step_status(next_state, "simulation", assessment["status"])
                has_evidence = isinstance(result, dict) and bool(
                    result.get("runtime_metrics")
                    or result.get("trace")
                    or result.get("hardware_validation")
                    or result.get("warnings")
                )
                if has_evidence:
                    next_state = set_step_status(next_state, "results_analysis", assessment["status"])
                    next_state["versions"]["results_analysis"] = int(
                        next_state["versions"].get("results_analysis", 0)
                    ) + 1
                    connection.execute(
                        """
                        UPDATE engineering_analysis_snapshots
                        SET is_outdated = TRUE, status = 'OUTDATED',
                            outdated_reason = 'Durch eine neuere Ergebnisanalyse ersetzt.'
                        WHERE project_id = %s AND analysis_type = 'results_analysis'
                          AND is_outdated = FALSE
                        """,
                        (self.project_id,),
                    )
                    runtime = result.get("runtime_metrics") or {}
                    warnings = result.get("warnings") or []
                    findings = [
                        {
                            "severity": "WARNING",
                            "code": "SIMULATION_WARNING",
                            "message": str(item),
                        }
                        for item in warnings
                    ]
                    if assessment["conformance"] != "PASS":
                        findings.append({"severity": "ERROR" if assessment["conformance"] == "FAIL" else "WARNING",
                                         "code": "SIMULATION_CONFORMANCE_" + assessment["conformance"],
                                         "message": "Lauf beendet; Anforderungserfüllung oder vollständige Abdeckung ist nicht nachgewiesen.",
                                         "assessment": assessment})
                    summary = {
                        "simulation_snapshot_id": str(snapshot_id),
                        "job_id": job_id or updated.get("job_id"),
                        "status": status,
                        "runtime_metrics": runtime,
                        "trace": result.get("trace") or {},
                        "hardware_validation": result.get("hardware_validation") or {},
                        "warning_count": len(warnings),
                        "assessment": assessment,
                    }
                    connection.execute(
                        """
                        INSERT INTO engineering_analysis_snapshots
                            (project_id, analysis_type, source_versions, input_data, results,
                             findings, provenance, status)
                        VALUES (%s, 'results_analysis', %s::jsonb, %s::jsonb, %s::jsonb,
                                %s::jsonb, %s::jsonb, %s)
                        """,
                        (
                            self.project_id,
                            _json(next_state["versions"]),
                            _json({
                                "simulation_snapshot_id": str(snapshot_id),
                                "configuration": updated.get("configuration") or {},
                            }),
                            _json(summary),
                            _json(findings),
                            _json({
                                "source": "simulation-service",
                                "job_id": job_id or updated.get("job_id"),
                                "timestamp": _now(),
                            }),
                            assessment["status"],
                        ),
                    )
                    if next_state["statuses"].get("data_science_intelligence") != "EMPTY":
                        next_state = set_step_status(
                            next_state,
                            "data_science_intelligence",
                            "OUTDATED",
                            "Neue Simulationsergebnisse muessen in Intelligence neu bewertet werden.",
                        )
                    connection.execute(
                        """
                        UPDATE engineering_analysis_snapshots
                        SET is_outdated = TRUE, status = 'OUTDATED',
                            outdated_reason = 'Neue Simulationsergebnisse muessen in Intelligence neu bewertet werden.'
                        WHERE project_id = %s AND analysis_type = 'intelligence' AND is_outdated = FALSE
                        """,
                        (self.project_id,),
                    )
                    step = "results_analysis"
                else:
                    next_state = set_step_status(
                        next_state,
                        "results_analysis",
                        "ERROR",
                        "Der Simulator lieferte kein auswertbares Ergebnisartefakt.",
                    )
            connection.execute(
                "UPDATE engineering_workflow_projects SET versions = %s::jsonb, statuses = %s::jsonb, stale_reasons = %s::jsonb, active_step = %s, updated_at = now() WHERE project_id = %s",
                (
                    _json(next_state["versions"]),
                    _json(next_state["statuses"]),
                    _json(next_state["stale_reasons"]),
                    step,
                    self.project_id,
                ),
            )
