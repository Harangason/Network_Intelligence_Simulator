"""Deterministic, bounded burst scheduling for native NIS routes."""
from __future__ import annotations

import heapq
import math
from collections import defaultdict

from backend.nis.traces.universal_trace import _serialize_event
from backend.nis.engineering.capacity.burst_arbitration import prepare_arbitration, arbitration_key

MAX_FRAMES = 200
MAX_TRANSMISSIONS = 20_000
MAX_NETWORKS = 64
MAX_PATHS = 500
MAX_RELEASES = MAX_TRANSMISSIONS
MAX_TRACE = 500
EPS = 1e-9
MAX_TIMING_MS = 1_000_000_000.0


def _number(value, label, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: finite numeric value required")
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise ValueError(f"{label}: finite numeric value required") from None
    if not math.isfinite(value):
        raise ValueError(f"{label}: finite numeric value required")
    if value < 0 or (positive and value <= 0):
        raise ValueError(f"{label}: {'positive' if positive else 'nonnegative'} value required")
    return value


def schedule_burst(frames, releases, duration_ms, window_ms):
    """Schedule shared per-network transmissions and receiver deliveries.

    Each route hop uses one FIFO serial link per network. The shared prefix
    key models multicast once per message release and source interface.
    """
    duration = _number(duration_ms, "durationMs", positive=True)
    window = _number(window_ms, "windowMs", positive=True)
    if window > duration + EPS or math.ceil(duration / window - EPS) > 500:
        raise ValueError("Invalid burst window count")
    if not isinstance(frames, list) or len(frames) > MAX_FRAMES:
        raise ValueError("Frame budget exceeded")
    if not isinstance(releases, dict):
        raise ValueError("releases must be an object")

    # Validate all route and release inputs before expanding events.
    normalized = []
    networks = {}
    paths = 0
    for frame in frames:
        if not isinstance(frame, dict):
            raise ValueError("Invalid frame")
        ref = frame.get("messageRef")
        if not isinstance(ref, str) or not ref:
            raise ValueError("messageRef required")
        times = releases.get(ref, [])
        if not isinstance(times, list) or len(times) > MAX_RELEASES:
            raise ValueError(f"Release budget exceeded for {ref}")
        times = sorted(set(_number(t, f"release time for {ref}") for t in times))
        if any(t >= duration for t in times):
            raise ValueError(f"Release time outside duration for {ref}")
        routes = frame.get("receiverRoutes")
        if not isinstance(routes, list):
            raise ValueError(f"receiverRoutes required for {ref}")
        checked = []
        for route in routes:
            if not isinstance(route, dict) or not isinstance(route.get("receiverId"), str) or not route["receiverId"]:
                raise ValueError("Invalid receiver route")
            hops = route.get("route")
            if not isinstance(hops, list) or not hops:
                raise ValueError("Receiver route must contain at least one hop")
            if len(hops) > 64:
                raise ValueError("Route hop budget exceeded")
            paths += 1
            for hop in hops:
                if not isinstance(hop, dict):
                    raise ValueError("Invalid route hop")
                for field in ("id", "sourceHniRef", "targetHniRef", "technology"):
                    if not isinstance(hop.get(field), str) or not hop[field]:
                        raise ValueError(f"Route hop {field} required")
                tx_us = _number(hop.get("transmissionUs"), "transmissionUs", positive=True)
                propagation = _number(hop.get("propagationDelayMs", 0), "propagationDelayMs")
                gateway = _number(hop.get("gatewayDelayMs", 0), "gatewayDelayMs")
                if tx_us > MAX_TIMING_MS * 1000 or propagation > MAX_TIMING_MS or gateway > MAX_TIMING_MS:
                    raise ValueError("Route timing exceeds supported bounds")
                previous = networks.setdefault(hop["id"], hop["technology"])
                if previous != hop["technology"]:
                    raise ValueError(f"Inconsistent technology for network {hop['id']}")
            checked.append((route["receiverId"], hops))
        normalized.append((ref, times, checked))
    if paths > MAX_PATHS or len(networks) > MAX_NETWORKS:
        raise ValueError("Route budget exceeded")
    # Worst case no sharing; the exact count can only be lower.
    estimate = sum(len(times) * sum(len(hops) for _, hops in routes) for _, times, routes in normalized)
    if estimate > MAX_TRANSMISSIONS:
        raise ValueError("Physical transmission/delivery budget exceeded")
    arbitration = prepare_arbitration(frames)

    # Ready arrivals feed per-network contender queues. Dispatch markers run
    # after same-time arrivals, so all waiting traffic participates in arbitration.
    heap = []
    seq = 0
    for ref, times, routes in sorted(normalized, key=lambda x: x[0]):
        for release in times:
            for receiver, hops in sorted(routes, key=lambda x: (x[0], tuple(h["id"] for h in x[1]))):
                task = (ref, receiver, release, hops, 0, 0.0, release)
                heapq.heappush(heap, (round(release, 9), 0, (ref, receiver), seq, task))
                seq += 1
    links = {}
    shared = {}
    pending = defaultdict(list)
    dispatch_scheduled = set()
    network_tx = defaultdict(list)
    network_demand = defaultdict(list)
    network_queue = defaultdict(float)
    deliveries = []

    def enqueue_arrival(ready, task):
        nonlocal seq
        ref, receiver, release, hops, index, qsum, original_ready = task
        net, hop = hops[index]["id"], hops[index]
        prefix = tuple((h["id"], h["sourceHniRef"], h["targetHniRef"], h["technology"])
                       for h in hops[:index])
        shared_key = (ref, release, prefix, net, hop["sourceHniRef"], hop["technology"])
        policy = arbitration["networks"].get(net, {"mode": "FIFO"})
        queue_key = (net, ref if policy["mode"] == "LIN_SCHEDULE" else "")
        cached = shared.get(shared_key)
        if cached is not None:
            if abs(cached[3] - ready) > EPS or abs(cached[4] - float(hop["transmissionUs"])) > EPS:
                raise ValueError("Inconsistent timing for shared physical route prefix")
            complete_hop(cached[0], cached[1], cached[2], ready, task)
            return
        # All routes sharing one physical transmission wait as its recipients.
        if shared_key in recipients:
            first = recipients[shared_key][0]
            first_ready = first[6]
            first_hop = first[3][first[4]]
            if abs(first_ready - ready) > EPS or abs(float(first_hop["transmissionUs"]) - float(hop["transmissionUs"])) > EPS:
                raise ValueError("Inconsistent transmissionUs or readiness for shared physical route prefix")
        else:
            policy = arbitration["networks"].get(net, {"mode": "FIFO"})
            key = arbitration_key(policy, ref) + (ready, ref, receiver)
            heapq.heappush(pending[queue_key], (key, seq, shared_key, ready, hop))
            seq += 1
        recipients.setdefault(shared_key, []).append(task)
        schedule_dispatch(queue_key, ready)

    def complete_hop(start, end, qdelay, ready, task):
        nonlocal seq
        ref, receiver, release, hops, index, qsum, original_ready = task
        qsum += qdelay
        arrival = end + float(hops[index].get("propagationDelayMs", 0))
        if index + 1 < len(hops):
            arrival += float(hops[index + 1].get("gatewayDelayMs", 0))
            nxt = (ref, receiver, release, hops, index + 1, qsum, arrival)
            heapq.heappush(heap, (round(arrival, 9), 0, (ref, receiver), seq, nxt))
            seq += 1
        else:
            deliveries.append({"messageRef": ref, "receiverId": receiver,
                               "releaseMs": release, "arrivalMs": arrival,
                               "latencyMs": arrival-release, "queueDelayMs": qsum})

    def schedule_dispatch(queue_key, ready):
        nonlocal seq
        if queue_key in dispatch_scheduled:
            return
        state = links.setdefault(queue_key, {})
        at = max(ready / 1000, state.get(queue_key[0], 0.0)) * 1000
        dispatch_scheduled.add(queue_key)
        heapq.heappush(heap, (round(at, 9), 1, (queue_key,), seq, (queue_key,)))
        seq += 1

    recipients = defaultdict(list)
    while heap:
        now, kind, _, _, payload = heapq.heappop(heap)
        if kind == 0:
            task = payload
            ref, receiver, release, hops, index, qsum, original_ready = task
            enqueue_arrival(now, task)
            continue
        queue_key = payload[0]
        dispatch_scheduled.discard(queue_key)
        if not pending[queue_key]:
            continue
        _, _, shared_key, ready, hop = heapq.heappop(pending[queue_key])
        net = hop["id"]
        waiters = recipients.pop(shared_key, [])
        event = {"time_s": ready / 1000, "network": net,
                 "base_transmission_time_s": float(hop["transmissionUs"]) / 1e6,
                 "configured_latency_ms": 0.0}
        policy = arbitration["networks"].get(net, {"mode": "FIFO"})
        cfg = policy.get("configs", {}).get(shared_key[0], {})
        if policy["mode"] == "LIN_SCHEDULE":
            event["lin_slot"] = {"period_ms": cfg["linSlot"]["periodMs"],
                                 "offset_ms": cfg["linSlot"]["offsetMs"],
                                 "duration_ms": cfg["linSlot"]["durationMs"]}
        state = links.setdefault(queue_key, {})
        _serialize_event(event, {"queue_size": 10**30}, 0.0, state, {})
        start, end = event["tx_start_s"] * 1000, event["tx_end_s"] * 1000
        qdelay = event["queue_delay_ms"]
        shared[shared_key] = (start, end, qdelay, ready, float(hop["transmissionUs"]))
        network_tx[net].append((start, end))
        network_demand[net].append((ready, float(hop["transmissionUs"]) / 1000.0))
        network_queue[net] = max(network_queue[net], qdelay)
        for task in waiters:
            complete_hop(start, end, qdelay, ready, task)
        if pending[queue_key]:
            schedule_dispatch(queue_key, end)

    bins = max(1, math.ceil(duration / window - 1e-12))
    durations = [max(0.0, min(window, duration - i * window)) for i in range(bins)]
    bynet = []
    for net in sorted(networks):
        busy = [0.0] * bins
        demand = [0.0] * bins
        # Demand is offered wire time grouped by readiness, including work
        # that queues beyond the measured horizon.
        for ready, transmission_ms in network_demand[net]:
            if -EPS <= ready < duration:
                idx = min(bins - 1, int(math.floor(max(0.0, ready) / window + 1e-12)))
                demand[idx] += transmission_ms
        for start, end in network_tx[net]:
            clipped_end = min(end, duration)
            if start >= clipped_end:
                continue
            first = max(0, int(math.floor(max(0.0, start) / window)))
            last = min(bins - 1, int(math.ceil(clipped_end / window - 1e-12)) - 1)
            for i in range(first, last + 1):
                busy[i] += max(0.0, min(end, duration, (i+1)*window) - max(start, i*window))
        util = [min(100.0, busy[i] / durations[i] * 100) for i in range(bins)]
        dem = [demand[i] / durations[i] * 100 for i in range(bins)]
        peakd, peaku = max(range(bins), key=lambda i: dem[i]), max(range(bins), key=lambda i: util[i])
        policy = arbitration["networks"].get(net, {"mode": "FIFO"})
        bynet.append({"networkRef": net, "technology": networks[net], "arbitration": policy["mode"], "peakDemandPercent": dem[peakd], "peakDemandStartMs": peakd*window,
                      "peakUtilizationPercent": util[peaku], "peakUtilizationStartMs": peaku*window,
                      "maxQueueDelayMs": network_queue[net], "transmissions": len(network_tx[net]),
                      "windows": [{"startMs": i*window, "endMs": i*window+durations[i],
                                   "demandPercent": dem[i], "utilizationPercent": util[i]} for i in range(bins)]})
    groups = defaultdict(list)
    for item in deliveries:
        groups[(item["messageRef"], item["receiverId"])].append(item)
    latencies = []
    for (ref, receiver), rows in sorted(groups.items()):
        vals = sorted(x["latencyMs"] for x in rows)
        deadline = arbitration["messages"].get(ref, {}).get("deadlineMs")
        misses = sum(x["latencyMs"] > deadline + EPS for x in rows) if deadline is not None else None
        latencies.append({"messageRef": ref, "receiverId": receiver, "count": len(rows),
                          "meanMs": sum(vals)/len(vals), "p95Ms": vals[max(0, math.ceil(.95*len(vals))-1)],
                          "maxMs": vals[-1], "maxQueueDelayMs": max(x["queueDelayMs"] for x in rows),
                          "deadlineMs": deadline, "missCount": misses,
                          "worstSlackMs": deadline - vals[-1] if deadline is not None else None})
    for item in deliveries:
        deadline = arbitration["messages"].get(item["messageRef"], {}).get("deadlineMs")
        item["deadlineMissed"] = item["latencyMs"] > deadline + EPS if deadline is not None else None
    deliveries.sort(key=lambda x: (x["arrivalMs"], x["messageRef"], x["receiverId"], x["releaseMs"]))
    trace = deliveries[:MAX_TRACE]
    return {"ok": True, "durationMs": duration, "windowMs": window, "networks": bynet,
            "latencies": latencies, "trace": trace, "traceTotal": len(deliveries),
            "traceTruncated": len(deliveries) > MAX_TRACE,
            "assumptions": ["Konfiguriertes CAN/Ethernet priorisiert wartende Frames nichtpräemptiv; andere Links verwenden FIFO.",
                            "Konfigurierte LIN-Slots werden gemäß nativer Pollausrichtung und unabhängig je Nachricht eingeplant.",
                            "Physische Laufzeiten stammen aus den NIS-Technologiemodellen; dies ist keine Hardwaremessung."]}
