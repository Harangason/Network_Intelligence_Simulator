"""Native, registry-backed technology validation and load evaluation."""

from __future__ import annotations

import hashlib
import inspect
import math
from typing import Any


class TechnologyEvaluationService:
    def __init__(self, registry: Any, simulations: Any) -> None:
        self.registry = registry
        self.simulations = simulations

    def evaluate(self, payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        registry_revision = self.registry.revision
        catalog_hash = hashlib.sha256(self.simulations.catalog_json()).hexdigest()
        supplied_hash = payload.get("catalog_sha256")
        if supplied_hash != catalog_hash:
            return {"error": "Technology catalog revision is stale.", "catalog_sha256": catalog_hash}, 409

        technology_id = payload.get("technology_id")
        parameters = payload.get("parameters")
        calculation = payload.get("calculation")
        if not isinstance(technology_id, str) or not isinstance(parameters, dict):
            return {"error": "technology_id and parameters object are required.", "catalog_sha256": catalog_hash}, 400
        if calculation is not None and not isinstance(calculation, dict):
            return {"error": "calculation must be an object or null.", "catalog_sha256": catalog_hash}, 400
        # This contract accepts canonical profile IDs only; aliases and stacks
        # would make the requested technology ambiguous.
        try:
            canonical = self.registry.profile(technology_id, fields=["id"])
        except (ValueError, KeyError):
            canonical = None
        if not canonical or canonical.get("id") != technology_id:
            return {"error": "technology_id must be an exact registered profile ID.", "catalog_sha256": catalog_hash}, 400

        validation = self.registry.validate_parameters(technology_id, parameters)
        status = "not_requested"
        result = None
        reason = None
        if calculation is not None:
            if "technology_parameters" in calculation:
                status = "invalid"
                reason = "technology_parameters is supplied from parameters and cannot be overridden."
            else:
                try:
                    calculator = self.registry.resolve_stack(technology_id).get("load_calculator")
                except (ValueError, LookupError) as error:
                    calculator = None
                    reason = str(error)
                if calculator is None:
                    status = "unsupported"
                    reason = reason or "No native load calculator is registered for this technology."
                elif validation.get("status") in {"INVALID", "UNKNOWN"}:
                    status = "invalid"
                    reason = "Native technology parameter validation did not pass; calculation was not run."
                else:
                    try:
                        if "local_timing_evidence" in parameters and technology_id not in {"i2c", "spi"}:
                            raise ValueError("local_timing_evidence is not applicable to this technology.")
                        if "local_timing_evidence" in calculation and technology_id not in {"i2c", "spi"}:
                            raise ValueError("local_timing_evidence is not applicable to this technology.")
                        if ("local_timing_evidence" in calculation and "local_timing_evidence" in parameters
                                and calculation["local_timing_evidence"] != parameters["local_timing_evidence"]):
                            raise ValueError("Conflicting local_timing_evidence values.")
                        if "local_timing_evidence" in parameters and "local_timing_evidence" not in calculation:
                            calculation = {**calculation, "local_timing_evidence": parameters["local_timing_evidence"]}
                        duplicate_fields = {
                            "payload_bytes": ("payload_bytes",),
                            "cycle_ms": ("cycle_ms",),
                            "bitrate": ("bitrate", "bitrate_bps"),
                            "arbitration_bitrate": ("nominal_bitrate_bps", "arbitration_bitrate", "arbitration_bitrate_bps"),
                            "data_bitrate": ("data_bitrate", "data_bitrate_bps"),
                            "can_fd_brs": ("can_fd_brs",),
                            "can_frame_format": ("can_frame_format",),
                            "can_fd_dlc": ("can_fd_dlc",),
                            "can_fd_wire_data_bytes": ("can_fd_wire_data_bytes",),
                        }
                        for calc_key, param_keys in duplicate_fields.items():
                            if calc_key in calculation:
                                for param_key in param_keys:
                                    if param_key in parameters and calculation[calc_key] != parameters[param_key]:
                                        raise ValueError(f"Conflicting {calc_key} and {param_key} values.")
                        allowed = set(inspect.signature(calculator.calculate).parameters) - {"self", "technology_parameters"}
                        if set(calculation) - allowed:
                            raise ValueError("Unsupported calculation field(s): " + ", ".join(sorted(set(calculation) - allowed)))
                        for key, value in calculation.items():
                            if isinstance(value, bool) and key != "can_fd_brs":
                                raise ValueError(f"{key} must not be boolean.")
                            if isinstance(value, (int, float)) and not math.isfinite(value):
                                raise ValueError(f"{key} must be finite.")
                        if "payload_bytes" in calculation and (not isinstance(calculation["payload_bytes"], int) or calculation["payload_bytes"] < 0):
                            raise ValueError("payload_bytes must be a nonnegative integer.")
                        if "cycle_ms" in calculation and (not isinstance(calculation["cycle_ms"], (int, float)) or calculation["cycle_ms"] <= 0):
                            raise ValueError("cycle_ms must be positive.")
                        if technology_id != "can_fd" and ({"arbitration_bitrate", "data_bitrate", "can_fd_brs", "can_fd_dlc", "can_fd_wire_data_bytes"} & set(calculation)):
                            raise ValueError("CAN-FD calculation fields are only valid for can_fd.")
                        for key in ("bitrate", "arbitration_bitrate", "data_bitrate"):
                            if key in calculation and (not isinstance(calculation[key], int) or calculation[key] <= 0):
                                raise ValueError(f"{key} must be a positive integer.")
                        result = calculator.calculate(**calculation, technology_parameters=parameters)
                        if not all(math.isfinite(value) for value in result.values()):
                            raise ValueError("Native calculator returned a non-finite result.")
                        status = "calculated"
                    except (TypeError, ValueError, KeyError, OverflowError) as error:
                        status = "invalid"
                        result = None
                        reason = str(error)
        response = {"technology_id": technology_id, "catalog_sha256": catalog_hash,
                    "validation": validation, "calculation_status": status, "result": result}
        if reason:
            response["reason"] = reason
        if registry_revision != self.registry.revision:
            return {"error": "Technology catalog changed during evaluation.",
                    "catalog_sha256": hashlib.sha256(self.simulations.catalog_json()).hexdigest()}, 409
        return response, 200
