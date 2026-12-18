"""Validation and deterministic link arbitration for burst scheduling."""
from __future__ import annotations

import math

from backend.nis.simulation.bus_technologies import normalize_technology_id
from backend.nis.communication.technologies.can.formats.native_configuration import CAN_TECHNOLOGIES, ETHERNET_TECHNOLOGIES


def prepare_arbitration(frames):
    """Return validated network policies and per-message network settings."""
    policies = {}
    message_settings = {}
    technology = {}
    users = {}
    for frame in frames:
        ref = frame.get("messageRef")
        timing = frame.get("timing") or {}
        if not isinstance(timing, dict):
            raise ValueError(f"Invalid timing for {ref}")
        extra = set(timing) - {"deadlineMs", "phaseMs", "networks"}
        if extra:
            raise ValueError(f"Unknown timing fields for {ref}: {', '.join(sorted(extra))}")
        deadline = timing.get("deadlineMs")
        if deadline is not None and (isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline) or deadline <= 0 or deadline > 1e9):
            raise ValueError(f"Invalid deadlineMs for {ref}")
        settings = timing.get("networks") or {}
        if not isinstance(settings, dict):
            raise ValueError(f"Invalid network timing for {ref}")
        used = {h["id"]: h["technology"] for route in frame.get("receiverRoutes", []) for h in route.get("route", [])}
        for net in used:
            users.setdefault(net, set()).add(ref)
        if set(settings) - set(used):
            raise ValueError(f"Timing references unknown network for {ref}")
        phase = timing.get("phaseMs")
        if phase is not None:
            if isinstance(phase, bool) or not isinstance(phase, (int, float)) or not math.isfinite(phase) or phase < 0:
                raise ValueError(f"Invalid phaseMs for {ref}")
            transmission = frame.get("transmission") or {}
            mode = transmission.get("mode", "CYCLIC") if isinstance(transmission, dict) else None
            if str(mode).upper() != "CYCLIC":
                raise ValueError(f"phaseMs only applies to CYCLIC messages: {ref}")
        message_settings[ref] = {"deadlineMs": deadline, "phaseMs": phase, "networks": settings}
        for net, tech in used.items():
            tech_id = normalize_technology_id(tech)
            old = technology.setdefault(net, tech_id)
            if old != tech_id:
                raise ValueError(f"Inconsistent technology for {net}")
            if net not in settings:
                policies.setdefault(net, {"mode": "FIFO"})
                continue
            cfg = settings[net]
            if cfg is None:
                raise ValueError(f"Invalid arbitration for {net}")
            if not isinstance(cfg, dict):
                raise ValueError(f"Invalid arbitration for {net}")
            mode = ("CAN_ID" if tech_id in CAN_TECHNOLOGIES and ("canId" in cfg or "extended" in cfg)
                    else "ETHERNET_PRIORITY" if tech_id in ETHERNET_TECHNOLOGIES and "priority" in cfg
                    else "LIN_SCHEDULE" if tech_id == "lin" and "linSlot" in cfg else None)
            if mode is None:
                raise ValueError(f"Incompatible arbitration settings for {net}")
            expected = {"canId", "extended"} if mode == "CAN_ID" else {"priority"} if mode == "ETHERNET_PRIORITY" else {"linSlot"}
            if set(cfg) - expected or (mode == "CAN_ID" and "canId" not in cfg):
                raise ValueError(f"Ambiguous arbitration settings for {net}")
            if mode == "CAN_ID":
                ident = cfg["canId"]
                ext = cfg.get("extended", False)
                if isinstance(ident, bool) or not isinstance(ident, int) or not isinstance(ext, bool) or ident < 0 or ident > (0x1FFFFFFF if ext else 0x7FF):
                    raise ValueError(f"Invalid CAN ID for {net}")
            elif mode == "ETHERNET_PRIORITY":
                p = cfg["priority"]
                if isinstance(p, bool) or not isinstance(p, int) or not 0 <= p <= 7:
                    raise ValueError(f"Invalid Ethernet priority for {net}")
            else:
                slot = cfg["linSlot"]
                if not isinstance(slot, dict) or set(slot) != {"periodMs", "offsetMs", "durationMs"}:
                    raise ValueError(f"Invalid LIN slot for {net}")
                p, o, d = (slot[x] for x in ("periodMs", "offsetMs", "durationMs"))
                if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (p, o, d)):
                    raise ValueError(f"Invalid LIN slot bounds for {net}")
                try:
                    p, o, d = (float(v) for v in (p, o, d))
                except (OverflowError, TypeError, ValueError):
                    raise ValueError(f"Invalid LIN slot bounds for {net}") from None
                if any(isinstance(v, bool) for v in (slot["periodMs"], slot["offsetMs"], slot["durationMs"])) or not all(math.isfinite(v) and abs(v) <= 1e9 for v in (p, o, d)) or p <= 0 or o < 0 or o >= p or d <= 0 or o + d > p:
                    raise ValueError(f"Invalid LIN slot bounds for {net}")
            existing = policies.get(net)
            candidate = {"mode": mode, "configs": {ref: cfg}}
            if existing is None or existing["mode"] == "FIFO":
                if existing and existing["mode"] == "FIFO":
                    raise ValueError(f"Partial arbitration configuration for {net}")
                policies[net] = candidate
            elif existing["mode"] != mode:
                raise ValueError(f"Incompatible arbitration modes for {net}")
            else:
                existing["configs"][ref] = cfg
    for net, policy in policies.items():
        if policy["mode"] != "FIFO" and set(policy["configs"]) != users.get(net, set()):
            raise ValueError(f"Partial arbitration configuration for {net}")
        if policy["mode"] == "CAN_ID":
            ids = [(cfg["canId"], cfg.get("extended", False)) for cfg in policy["configs"].values()]
            if len(ids) != len(set(ids)):
                raise ValueError(f"Duplicate CAN ID on {net}")
        if policy["mode"] == "LIN_SCHEDULE":
            slots = list(policy["configs"].values())
            base = slots[0]["linSlot"]
            for cfg in slots[1:]:
                slot = cfg["linSlot"]
                if slot["periodMs"] != base["periodMs"]:
                    raise ValueError(f"LIN slots must share a period on {net}")
            durations_by_ref = {f["messageRef"]: max((float(h["transmissionUs"]) / 1000 for route in f.get("receiverRoutes", []) for h in route.get("route", []) if h["id"] == net), default=0.0) for f in frames}
            if any(durations_by_ref.get(ref, 0) > cfg["linSlot"]["durationMs"] + 1e-9 for ref, cfg in policy["configs"].items()):
                raise ValueError(f"LIN wire time exceeds slot duration on {net}")
            ordered = sorted((c["linSlot"]["offsetMs"], c["linSlot"]["durationMs"]) for c in slots)
            if any(a + d > b + 1e-9 for (a, d), (b, _) in zip(ordered, ordered[1:])):
                raise ValueError(f"LIN slots overlap on {net}")
    return {"networks": policies, "messages": message_settings}


def arbitration_key(policy, ref):
    mode = policy["mode"]
    cfg = policy.get("configs", {}).get(ref, {})
    if mode == "CAN_ID":
        ident, extended = cfg["canId"], cfg.get("extended", False)
        base = ident >> 18 if extended else ident
        return (base, 1 if extended else 0, ident & 0x3FFFF if extended else 0)
    if mode == "ETHERNET_PRIORITY":
        return (-cfg["priority"],)
    return ()
