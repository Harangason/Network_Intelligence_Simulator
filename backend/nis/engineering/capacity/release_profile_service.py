"""Strict bounded adapter for the canonical transmission release contract."""
from __future__ import annotations

import math
from typing import Any

from backend.nis.engineering.capacity.transmission import profile

MAX_TIME_MS = 1_000_000_000
CONTRACT_FIELDS = {
    "mode", "period_ms", "minimum_interval_ms", "trigger", "request_source",
    "response_processing_ms", "request_message_ref", "request_times_ms",
    "release_times_ms", "send_initial",
}


def _finite_time(value: Any, *, allow_zero: bool = False) -> bool:
    if type(value) not in (int, float):
        return False
    lower_ok = value >= 0 if allow_zero else value >= 0.001
    return lower_ok and value <= MAX_TIME_MS and math.isfinite(value)


def release_profile(cycle_ms: Any, contract: Any) -> tuple[dict[str, Any] | None, str | None]:
    if cycle_ms is not None and not _finite_time(cycle_ms):
        return None, "cycle_ms must be null or finite from 0.001 to 1000000000."
    if not isinstance(contract, dict):
        return None, "transmission must be an object."
    unexpected = set(contract) - CONTRACT_FIELDS
    if unexpected:
        return None, "Unsupported transmission field(s): " + ", ".join(sorted(unexpected))
    if "mode" not in contract and ({"trigger", "minimum_interval_ms"} & set(contract)):
        return None, "mode is required when trigger or minimum_interval_ms is supplied."
    for key in ("period_ms", "minimum_interval_ms"):
        if key in contract and not _finite_time(contract[key]):
            return None, f"{key} must be finite from 0.001 to 1000000000."
    if "response_processing_ms" in contract and not _finite_time(contract["response_processing_ms"], allow_zero=True):
        return None, "response_processing_ms must be a nonnegative finite number no greater than 1000000000."
    for key in ("request_times_ms", "release_times_ms"):
        if key in contract:
            values = contract[key]
            if not isinstance(values, list) or len(values) > 500 or any(not _finite_time(value, allow_zero=True) for value in values):
                return None, f"{key} must be a list of at most 500 nonnegative finite times."
    if "send_initial" in contract and type(contract["send_initial"]) is not bool:
        return None, "send_initial must be boolean."
    if "mode" in contract and (not isinstance(contract["mode"], str) or contract["mode"].upper() not in {"CYCLIC", "EVENT", "ON_REQUEST", "MIXED"}):
        return None, "mode must be CYCLIC, EVENT, ON_REQUEST, or MIXED."
    if "trigger" in contract and not isinstance(contract["trigger"], str):
        return None, "trigger must be a string."
    if "request_source" in contract and not isinstance(contract["request_source"], str):
        return None, "request_source must be a string."
    if "request_message_ref" in contract and not isinstance(contract["request_message_ref"], str):
        return None, "request_message_ref must be a string."
    mode = str(contract.get("mode") or "CYCLIC").upper()
    if mode == "ON_REQUEST" and contract.get("request_source") == "bus_message":
        return None, "ON_REQUEST bus_message requires verified request/response pairs and cannot be resolved by this API."
    # Prevent silent compatibility fallback when a supplied legacy cycle is invalid.
    return profile({**contract, "mode": mode}, cycle_ms), None


class ReleaseProfileService:
    def profile_messages(self, messages: Any) -> tuple[dict[str, Any], int]:
        if not isinstance(messages, list) or not 1 <= len(messages) <= 500:
            return {"error": "messages must contain between 1 and 500 release profiles."}, 400
        results = []
        for index, message in enumerate(messages):
            if not isinstance(message, dict) or set(message) != {"cycle_ms", "transmission"}:
                return {"error": f"messages[{index}] must contain exactly cycle_ms and transmission."}, 400
            result, error = release_profile(message["cycle_ms"], message["transmission"])
            if error:
                contract = message["transmission"] if isinstance(message["transmission"], dict) else {}
                mode = contract.get("mode") if isinstance(contract.get("mode"), str) else None
                results.append({"mode": mode, "period_ms": None, "errors": [error],
                                "load_basis": "PERIODIC_DEMAND" if (mode or "CYCLIC").upper() == "CYCLIC" else "BOUNDED_EVENT_DEMAND"})
                continue
            results.append(result)
        return {"profiles": results}, 200
