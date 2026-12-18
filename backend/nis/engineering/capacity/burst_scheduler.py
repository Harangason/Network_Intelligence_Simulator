"""Deterministic, bounded burst scheduling for native NIS routes."""
from __future__ import annotations

import heapq
import math
from collections import defaultdict

from backend.nis.traces.universal_trace import _serialize_event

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

    # Heap entries carry causal receiver progression; link serialization occurs
    # at each hop and all independent work is ordered by readiness.
    heap = []
    seq = 0
    for ref, times, routes in sorted(normalized, key=lambda x: x[0]):
        for release in times:
            for receiver, hops in sorted(routes, key=lambda x: (x[0], tuple(h["id"] for h in x[1]))):
                tie = (ref, receiver, tuple(h["id"] for h in hops), 0)
                heapq.heappush(heap, (release, tie, seq, ref, receiver, release, hops, 0, 0.0))
                seq += 1
    links = {}
    shared = {}
    network_tx = defaultdict(list)
    network_demand = defaultdict(list)
    network_queue = defaultdict(float)
    deliveries = []
    while heap:
        ready, _, _, ref, receiver, release, hops, index, queue_sum = heapq.heappop(heap)
        hop = hops[index]
        net = hop["id"]
        prefix = tuple((h["id"], h["sourceHniRef"], h["targetHniRef"], h["technology"])
                       for h in hops[:index])
        key = (ref, release, prefix, net, hop["sourceHniRef"], hop["technology"])
        cached = shared.get(key)
        if cached is None:
            event = {"time_s": ready / 1000, "network": net,
                     "base_transmission_time_s": float(hop["transmissionUs"]) / 1e6,
                     "configured_latency_ms": 0.0}
            state = links.setdefault(net, {})
            _serialize_event(event, {"queue_size": 10**30}, 0.0, state, {})
            start = event["tx_start_s"] * 1000
            end = event["tx_end_s"] * 1000
            qdelay = event["queue_delay_ms"]
            cached = (start, end, qdelay, ready, float(hop["transmissionUs"]))
            shared[key] = cached
            network_tx[net].append((start, end))
            network_demand[net].append((ready, float(hop["transmissionUs"]) / 1000.0))
            network_queue[net] = max(network_queue[net], qdelay)
        elif abs(cached[3] - ready) > EPS:
            raise ValueError("Inconsistent timing for shared physical route prefix")
        elif abs(cached[4] - float(hop["transmissionUs"])) > EPS:
            raise ValueError("Inconsistent transmissionUs for shared physical route prefix")
        start, end, qdelay, _, _ = cached
        qsum = queue_sum + qdelay
        arrival = end + float(hop.get("propagationDelayMs", 0))
        if index + 1 < len(hops):
            arrival += float(hops[index + 1].get("gatewayDelayMs", 0))
            tie = (ref, receiver, tuple(h["id"] for h in hops), index + 1)
            heapq.heappush(heap, (arrival, tie, seq, ref, receiver, release, hops, index + 1, qsum))
            seq += 1
        else:
            deliveries.append({"messageRef": ref, "receiverId": receiver,
                               "releaseMs": release, "arrivalMs": arrival,
                               "latencyMs": arrival-release, "queueDelayMs": qsum})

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
        bynet.append({"networkRef": net, "technology": networks[net], "peakDemandPercent": dem[peakd], "peakDemandStartMs": peakd*window,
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
        latencies.append({"messageRef": ref, "receiverId": receiver, "count": len(rows),
                          "meanMs": sum(vals)/len(vals), "p95Ms": vals[max(0, math.ceil(.95*len(vals))-1)],
                          "maxMs": vals[-1], "maxQueueDelayMs": max(x["queueDelayMs"] for x in rows)})
    deliveries.sort(key=lambda x: (x["arrivalMs"], x["messageRef"], x["receiverId"], x["releaseMs"]))
    trace = deliveries[:MAX_TRACE]
    return {"ok": True, "durationMs": duration, "windowMs": window, "networks": bynet,
            "latencies": latencies, "trace": trace, "traceTotal": len(deliveries),
            "traceTruncated": len(deliveries) > MAX_TRACE,
            "assumptions": ["Jeder Netzwerkabschnitt wird als FIFO-Seriellink modelliert.",
                            "Physische Laufzeiten stammen aus den NIS-Technologiemodellen; dies ist keine Hardwaremessung."]}
