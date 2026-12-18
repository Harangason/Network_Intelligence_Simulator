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
MAX_OPTIMIZATION_EVALUATIONS = 33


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


def _metrics(result: dict) -> dict:
    latencies = result.get("latencies", [])
    networks = result.get("networks", [])
    return {"missCount": sum(int(x.get("missCount") or 0) for x in latencies),
            "peakDemandPercent": max((float(x.get("peakDemandPercent", 0)) for x in networks), default=0.0),
            "maxLatencyMs": max((float(x.get("maxMs", 0)) for x in latencies), default=0.0)}


def _miss_vector(result: dict) -> dict:
    return {(x.get("messageRef"), x.get("receiverId")): int(x.get("missCount") or 0)
            for x in result.get("latencies", [])}


def simulate_burst(payload: Any) -> dict:
    """Validate API input, resolve native release contracts, then schedule it."""
    if not isinstance(payload, dict) or not {"durationMs", "windowMs", "frames"} <= set(payload) or set(payload)-{"durationMs", "windowMs", "frames", "optimize"}:
        raise ValueError("An object containing durationMs, windowMs, and frames is required.")
    optimize = payload.get("optimize", False)
    if type(optimize) is not bool:
        raise ValueError("optimize must be a boolean.")
    duration = _number(payload["durationMs"], "durationMs", .001, MAX_DURATION_MS)
    window = _number(payload["windowMs"], "windowMs", .001, duration)
    bins = math.ceil(duration / window - 1e-12)
    if bins > MAX_WINDOWS:
        raise ValueError(f"The request creates {bins} windows; the limit is {MAX_WINDOWS}.")
    frames = payload["frames"]
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError(f"frames must contain between 1 and {MAX_FRAMES} items.")
    releases: dict[str, list[float]] = {}
    periods: dict[str, float] = {}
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
        timing = frame.get("timing")
        phase = 0.0
        if "timing" in frame and timing is None:
            raise ValueError(f"frames[{i}].timing must be an object.")
        if timing is not None:
            if not isinstance(timing, dict) or set(timing)-{"deadlineMs", "phaseMs", "networks"}:
                raise ValueError(f"frames[{i}].timing contains unsupported fields.")
            if "deadlineMs" in timing:
                _number(timing["deadlineMs"], f"frames[{i}].timing.deadlineMs", 0, 1_000_000_000, inclusive=False)
            if "phaseMs" in timing:
                phase = _number(timing["phaseMs"], f"frames[{i}].timing.phaseMs", 0, 1_000_000_000)
            if "networks" in timing and not isinstance(timing["networks"], dict):
                raise ValueError(f"frames[{i}].timing.networks must be an object.")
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
        periods[ref] = float(spec["period_ms"])
        if "phaseMs" in (timing or {}):
            if spec["mode"] != "CYCLIC":
                raise ValueError(f"frames[{i}].timing.phaseMs is only valid for CYCLIC messages.")
            if phase >= spec["period_ms"]:
                raise ValueError(f"frames[{i}].timing.phaseMs must be below its period.")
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
            releases[ref] = [t for t in release_grid(transmission, profile_cycle, duration, phase_ms=phase, limit=generated_limit) if t < duration]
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
    cyclic = sorted((f for f in frames if str((f.get("transmission") or {}).get("mode", "CYCLIC")).upper() == "CYCLIC"), key=lambda f: f["messageRef"])
    offsets = {f["messageRef"]: float((f.get("timing") or {}).get("phaseMs", 0)) for f in cyclic}
    baseline = _metrics(result)
    evaluated, best = 1, (result, releases, offsets, baseline)
    if optimize and cyclic:
        expanded = sum(len(releases[f["messageRef"]]) * sum(len(r["route"]) for r in f["receiverRoutes"]) for f in frames)
        candidate_budget = min(MAX_OPTIMIZATION_EVALUATIONS-1, max(1, 80_000 // max(1, expanded)))
        # Candidate set is bounded independently of duration/release count. Include a
        # uniform stagger plus single-message half-period shifts for local refinement.
        stagger = {}
        for i, frame in enumerate(cyclic):
            p = periods[frame["messageRef"]]
            stagger[frame["messageRef"]] = (i * p / len(cyclic)) % p
        candidates = [stagger]
        # Reserve one slot for uniform staggering, and bound refinements for large inputs.
        for frame in cyclic[:max(0, candidate_budget-1)]:
            ref, period = frame["messageRef"], periods[frame["messageRef"]]
            candidate = dict(offsets)
            candidate[ref] = (offsets[ref] + period / 2) % period
            candidates.append(candidate)
        for proposed in candidates[:candidate_budget]:
            trial = {f["messageRef"]: list(ts) for f, ts in ((f, releases[f["messageRef"]]) for f in frames)}
            for f in cyclic:
                ref = f["messageRef"]
                legacy_period = f.get("sourceCycleMs") if f.get("sourceCycleMs") is not None else f.get("cycleTimeMs")
                old_count = len(releases[ref])
                trial[ref] = [t for t in release_grid(f.get("transmission", {"mode":"CYCLIC"}), legacy_period, duration, phase_ms=proposed[ref], limit=old_count+1) if t < duration]
                if len(trial[ref]) != old_count: break
            if any(len(trial[f["messageRef"]]) != len(releases[f["messageRef"]]) for f in cyclic): continue
            if sum(map(len, trial.values())) > MAX_TOTAL_RELEASES: continue
            expanded_trial = sum(len(trial[f["messageRef"]]) * sum(len(r["route"]) for r in f["receiverRoutes"]) for f in frames)
            if expanded_trial > 20_000: continue
            candidate_result = schedule_burst(frames, trial, duration, window); evaluated += 1
            metrics = _metrics(candidate_result)
            baseline_vector, candidate_vector = _miss_vector(result), _miss_vector(candidate_result)
            if any(candidate_vector.get(k, 0) > v for k, v in baseline_vector.items()) or any(v > 0 and k not in baseline_vector for k, v in candidate_vector.items()) or metrics["missCount"] > baseline["missCount"] or metrics["peakDemandPercent"] > baseline["peakDemandPercent"] + 1e-9 or metrics["maxLatencyMs"] > baseline["maxLatencyMs"] + 1e-9:
                continue
            current = best[3]
            if (metrics["missCount"], metrics["peakDemandPercent"], metrics["maxLatencyMs"]) < (current["missCount"], current["peakDemandPercent"], current["maxLatencyMs"]):
                best = (candidate_result, trial, proposed, metrics)
                candidate_result["assumptions"] = list(dict.fromkeys([*candidate_result.get("assumptions", []), *assumptions]))
    result, releases, offsets, final_metrics = best
    result["optimization"] = {"requested": optimize, "applied": optimize and final_metrics != baseline, "evaluated": evaluated,
                               "phaseMs": offsets, "baseline": baseline, "result": final_metrics}
    if optimize:
        result["assumptions"] = list(dict.fromkeys([*result["assumptions"], "Phasenoptimierung ist eine begrenzte deterministische Suche; nur zyklische Freigaben werden verschoben, Ereignisse und Mischprofile bleiben unverändert."]))
    return result
