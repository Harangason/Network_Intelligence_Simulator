"""Bounded HTTP adapter for native, technology-specific rate planning."""
from __future__ import annotations

import hashlib
import math
from typing import Any

from backend.nis.engineering.capacity.dimensioning import bus_rate_plan
from backend.nis.engineering.capacity.release_profile_service import release_profile


class TechnologyRatePlanService:
    def __init__(self, registry: Any, simulations: Any) -> None:
        self.registry = registry
        self.simulations = simulations

    def plan(self, payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        revision = self.registry.revision
        catalog_hash = hashlib.sha256(self.simulations.catalog_json()).hexdigest()
        if payload.get("catalog_sha256") != catalog_hash:
            return {"error": "Technology catalog revision is stale.", "catalog_sha256": catalog_hash}, 409
        allowed_request_fields = {"technology_id", "catalog_sha256", "target_load_percent", "parameters", "messages"}
        unexpected = set(payload) - allowed_request_fields
        if unexpected:
            return {"error": "Unsupported request field(s): " + ", ".join(sorted(unexpected)), "catalog_sha256": catalog_hash}, 400
        technology = payload.get("technology_id")
        parameters = payload.get("parameters")
        messages = payload.get("messages")
        target = payload.get("target_load_percent")
        if not isinstance(technology, str) or not isinstance(parameters, dict):
            return {"error": "technology_id and parameters object are required.", "catalog_sha256": catalog_hash}, 400
        if type(target) not in (int, float) or target <= 0 or target > 100 or not math.isfinite(target):
            return {"error": "target_load_percent must be finite, greater than 0 and at most 100.", "catalog_sha256": catalog_hash}, 400
        if not isinstance(messages, list) or not messages or len(messages) > 500:
            return {"error": "messages must contain between 1 and 500 explicit periodic messages.", "catalog_sha256": catalog_hash}, 400
        try:
            profile = self.registry.profile(technology, fields=["id", "max_payload_bytes"])
        except (ValueError, KeyError):
            profile = None
        if not profile or profile.get("id") != technology:
            return {"error": "technology_id must be an exact registered profile ID.", "catalog_sha256": catalog_hash}, 400
        try:
            validation = self.registry.validate_parameters(technology, parameters)
        except (TypeError, ValueError, KeyError) as error:
            return {"error": str(error), "catalog_sha256": catalog_hash}, 400
        if validation.get("status") in {"INVALID", "UNKNOWN"}:
            return {"error": "Native technology parameters did not pass validation.", "catalog_sha256": catalog_hash,
                    "validation": validation}, 422
        max_payload = profile.get("max_payload_bytes")
        if type(max_payload) is not int or max_payload < 0:
            return {"error": "Technology profile has no valid native payload limit.", "catalog_sha256": catalog_hash}, 422
        traffic = []
        for index, message in enumerate(messages):
            if not isinstance(message, dict):
                return {"error": f"messages[{index}] must be an object.", "catalog_sha256": catalog_hash}, 400
            extra_message_fields = set(message) - {"payload_bytes", "cycle_ms", "transmission"}
            if extra_message_fields:
                return {"error": f"messages[{index}] has unsupported field(s): " + ", ".join(sorted(extra_message_fields)), "catalog_sha256": catalog_hash}, 400
            size, cycle = message.get("payload_bytes"), message.get("cycle_ms")
            if type(size) is not int or not 0 <= size <= max_payload:
                return {"error": f"messages[{index}] payload_bytes must be 0..{max_payload}.", "catalog_sha256": catalog_hash}, 400
            contract = message.get("transmission", {"mode": "CYCLIC"})
            if cycle is not None and (type(cycle) not in (int, float) or cycle < 0.001 or cycle > 1_000_000_000 or not math.isfinite(cycle)):
                return {"error": f"messages[{index}] cycle_ms must be null or finite from 0.001 to 1000000000.", "catalog_sha256": catalog_hash}, 400
            release, error = release_profile(cycle, contract)
            if error:
                return {"error": f"messages[{index}]: {error}", "catalog_sha256": catalog_hash}, 400
            if release["errors"]:
                return {"error": f"messages[{index}] has invalid transmission contract.", "catalog_sha256": catalog_hash,
                        "release_profile": release}, 422
            traffic.append({"id": f"rate-plan-{index}", "dlc": size, "cycle_ms": cycle,
                            "configuration": {"communication_contract": {"transmission": contract}}})
        try:
            plan = bus_rate_plan(technology, traffic, {
                "technology": technology,
                "technology_parameters": {technology: {"values": parameters}},
            }, target_load_percent=target, alternatives=False)
        except (TypeError, ValueError, KeyError, OverflowError) as error:
            return {"error": str(error), "catalog_sha256": catalog_hash}, 422
        if revision != self.registry.revision:
            return {"error": "Technology catalog changed during rate planning.",
                    "catalog_sha256": hashlib.sha256(self.simulations.catalog_json()).hexdigest()}, 409
        if plan.get("status") in {"MODEL_OR_DEVICE_CONTEXT_UNRESOLVED", "TRAFFIC_UNRESOLVED"}:
            return {"error": "No native rate planning model supports this request.",
                    "catalog_sha256": catalog_hash, "plan": plan}, 422
        return {"technology_id": technology, "catalog_sha256": catalog_hash, "plan": plan}, 200
