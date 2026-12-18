"""Bounded time-resolved burst simulation adapter."""
from __future__ import annotations

import math
from typing import Any

from backend.nis.engineering.capacity.release_profile_service import release_profile
from backend.nis.engineering.capacity.transmission import release_grid

MAX_DURATION_MS = 60_000
MAX_WINDOWS = 500
MAX_FRAMES = 200
MAX_RELEASES = 500
MAX_ROUTES = 500
MAX_TOTAL_RELEASES = 20_000


def _number(value: Any, label: str, low: float, high: float, *, inclusive: bool = True) -> float:
    if type(value) not in (int, float):
        raise ValueError(f"{label} must be a finite number.")
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise ValueError(f"{label} must be a finite number.") from None
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number.")
    if value < low or value > high or (not inclusive and value == low):
        raise ValueError(f"{label} must be in the range {low} to {high}.")
    return value


def simulate_burst(payload: Any) -> dict:
    """Validate API input, resolve native release contracts, then schedule it."""
    if not isinstance(payload, dict) or set(payload) != {"durationMs", "windowMs", "frames"}:
        raise ValueError("An object containing durationMs, windowMs, and frames is required.")
    duration = _number(payload["durationMs"], "durationMs", .001, MAX_DURATION_MS)
    window = _number(payload["windowMs"], "windowMs", .001, duration)
    bins = math.ceil(duration / window - 1e-12)
    if bins > MAX_WINDOWS:
        raise ValueError(f"The request creates {bins} windows; the limit is {MAX_WINDOWS}.")
    frames = payload["frames"]
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError(f"frames must contain between 1 and {MAX_FRAMES} items.")
    releases: dict[str, list[float]] = {}
    refs: set[str] = set()
    routes = 0
    total_releases = 0
    assumptions: list[str] = []
    for i, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError(f"frames[{i}] must be an object.")
        ref = frame.get("messageRef")
        if not isinstance(ref, str) or not ref.strip() or ref in refs:
            raise ValueError(f"frames[{i}].messageRef must be a unique nonempty string.")
        refs.add(ref)
        cycle = frame.get("cycleTimeMs")
        if cycle is not None:
            _number(cycle, f"frames[{i}].cycleTimeMs", .001, 1_000_000_000)
        source_cycle = frame.get("sourceCycleMs")
        if source_cycle is not None:
            _number(source_cycle, f"frames[{i}].sourceCycleMs", .001, 1_000_000_000)
        transmission = frame.get("transmission", {"mode": "CYCLIC"})
        profile_cycle = source_cycle if source_cycle is not None else cycle
        spec, error = release_profile(profile_cycle, transmission)
        if error:
            raise ValueError(f"frames[{i}].transmission: {error}")
        if spec["errors"]:
            raise ValueError(f"frames[{i}].transmission: {' '.join(spec['errors'])}")
        has_override = "releaseTimesMs" in frame
        explicit = frame.get("releaseTimesMs")
        mode = spec["mode"]
        if has_override:
            if mode == "CYCLIC":
                raise ValueError(f"frames[{i}].releaseTimesMs cannot override CYCLIC releases.")
            if not isinstance(explicit, list) or len(explicit) > MAX_RELEASES:
                raise ValueError(f"frames[{i}].releaseTimesMs must contain at most {MAX_RELEASES} times.")
            times = [_number(t, f"frames[{i}].releaseTimesMs", 0, MAX_DURATION_MS) for t in explicit]
            if times != sorted(set(times)):
                raise ValueError(f"frames[{i}].releaseTimesMs must be strictly increasing and unique.")
            contract = dict(transmission)
            if mode == "ON_REQUEST":
                contract["request_times_ms"] = times
            else:
                contract["trigger"] = "explicit"
                contract["release_times_ms"] = times
            if any(t >= duration for t in times):
                raise ValueError(f"frames[{i}].releaseTimesMs must be inside [0, durationMs).")
            profile, error = release_profile(profile_cycle, contract)
            if error or profile["errors"]:
                raise ValueError(f"frames[{i}].releaseTimesMs violates its native transmission profile.")
            transmission = contract
        else:
            if mode in {"EVENT", "MIXED"} and transmission.get("trigger") == "explicit" and "release_times_ms" not in transmission:
                raise ValueError(f"frames[{i}] uses an explicit trigger but has no release_times_ms (use [] for none).")
            if mode == "ON_REQUEST" and transmission.get("request_source") == "external_application":
                if "request_times_ms" not in transmission:
                    raise ValueError(f"frames[{i}] requires request_times_ms for external requests (use [] for none).")
            if mode == "ON_REQUEST" and transmission.get("request_source") == "bus_message":
                raise ValueError("ON_REQUEST bus_message requires verified request/response pairs.")
        try:
            # Explicit overrides replace the native event trigger; MIXED keeps its heartbeat.
            generated_limit = min(MAX_TOTAL_RELEASES - total_releases, MAX_TOTAL_RELEASES) + 1
            releases[ref] = [t for t in release_grid(transmission, profile_cycle, duration, limit=generated_limit) if t < duration]
        except ValueError as exc:
            raise ValueError(f"frames[{i}]: {exc}") from exc
        total_releases += len(releases[ref])
        if total_releases > MAX_TOTAL_RELEASES:
            raise ValueError(f"The request exceeds {MAX_TOTAL_RELEASES} generated releases.")
        if mode in {"EVENT", "MIXED"} and transmission.get("trigger") == "on_change":
            assumptions.append(f"{ref}: on_change wird mit der nativen Mindestintervallgrenze als dichter Lastobergrenze modelliert.")
        receiver_routes = frame.get("receiverRoutes")
        if not isinstance(receiver_routes, list):
            raise ValueError(f"frames[{i}].receiverRoutes must be a list.")
        routes += len(receiver_routes)
        if routes > MAX_ROUTES:
            raise ValueError(f"receiverRoutes exceeds the {MAX_ROUTES} path limit.")
    from backend.nis.engineering.capacity.burst_scheduler import schedule_burst
    result = schedule_burst(frames, releases, duration, window)
    if not isinstance(result, dict):
        raise ValueError("Burst scheduler returned an invalid result.")
    result.setdefault("assumptions", [])
    result["assumptions"] = list(dict.fromkeys([*result["assumptions"], *assumptions]))
    return result
