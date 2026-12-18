import pytest

from backend.nis.engineering.capacity.burst_scheduler import schedule_burst


def hop(net="n1", **kw):
    return {"id": net, "sourceHniRef": "src", "targetHniRef": "dst",
            "technology": "CAN_FD", "transmissionUs": 1000, **kw}


def frame(routes, ref="m"):
    return {"messageRef": ref, "receiverRoutes": routes}


def test_simultaneous_frames_serialize_fifo_and_report_queue_delay():
    frames = [frame([{"receiverId": "r", "route": [hop()]}], "a"),
              frame([{"receiverId": "r", "route": [hop()]}], "b")]
    result = schedule_burst(frames, {"a": [0], "b": [0]}, 10, 1)
    net = result["networks"][0]
    assert net["transmissions"] == 2
    assert result["latencies"][1]["maxQueueDelayMs"] == pytest.approx(1)


def test_gateway_propagation_and_processing_in_end_to_end_latency():
    result = schedule_burst([frame([{"receiverId": "r", "route": [
        hop("a", propagationDelayMs=2),
        hop("b", sourceHniRef="gw", propagationDelayMs=4, gatewayDelayMs=3)]}])], {"m": [0]}, 20, 2)
    assert result["trace"][0]["arrivalMs"] == pytest.approx(11)
    assert result["trace"][0]["latencyMs"] == pytest.approx(11)


def test_multicast_shares_common_physical_transmission():
    routes = [{"receiverId": r, "route": [hop()]} for r in ("r1", "r2")]
    result = schedule_burst([frame(routes)], {"m": [0]}, 10, 1)
    assert result["networks"][0]["transmissions"] == 1
    assert result["traceTotal"] == 2


def test_crossing_window_and_fractional_time_bins_are_clipped():
    result = schedule_burst([frame([{"receiverId": "r", "route": [hop(transmissionUs=1500)]}])],
                           {"m": [0.25]}, 2.5, 1)
    windows = result["networks"][0]["windows"]
    assert windows[-1]["endMs"] == pytest.approx(2.5)
    assert windows[0]["utilizationPercent"] == pytest.approx(75)
    assert windows[1]["utilizationPercent"] == pytest.approx(75)


def test_empty_input_returns_empty_metrics_and_windows():
    result = schedule_burst([], {}, 2, 1)
    assert result["trace"] == [] and result["networks"] == [] and result["latencies"] == []


def test_aggregates_all_deliveries_beyond_trace_cap():
    routes = [{"receiverId": f"r{i}", "route": [hop()]} for i in range(3)]
    result = schedule_burst([frame(routes)], {"m": [i for i in range(500)]}, 500, 1)
    assert result["traceTotal"] == 1500
    assert len(result["trace"]) == 500
    assert result["traceTruncated"] is True
    assert result["latencies"][0]["count"] == 500


def test_rejects_bad_route_time_and_expansion_budget():
    with pytest.raises(ValueError):
        schedule_burst([frame([{"receiverId": "r", "route": [hop(transmissionUs=0)]}])], {"m": []}, 10, 1)
    with pytest.raises(ValueError):
        schedule_burst([frame([{"receiverId": "r", "route": [hop()]}])], {"m": [10]}, 10, 1)
    with pytest.raises(ValueError):
        schedule_burst([frame([{"receiverId": f"r{i}", "route": [hop()]} for i in range(5)])],
                       {"m": list(range(5000))}, 10000, 20)


def test_demand_is_offered_wire_time_and_utilization_is_clamped():
    fs = [frame([{"receiverId": "r", "route": [hop(transmissionUs=600)]}], ref) for ref in ("m1", "m2")]
    result = schedule_burst(fs, {"m1": [0], "m2": [0]}, 2, 1)
    net = result["networks"][0]
    assert net["windows"][0]["demandPercent"] == pytest.approx(120)
    assert all(w["utilizationPercent"] <= 100 for w in net["windows"])
    assert net["technology"] == "CAN_FD"


def test_gateway_delay_is_applied_before_outbound_hop():
    result = schedule_burst([frame([{"receiverId": "r", "route": [
        hop("a", propagationDelayMs=2), hop("b", sourceHniRef="gw", gatewayDelayMs=3)]}])],
        {"m": [0]}, 20, 2)
    assert result["trace"][0]["arrivalMs"] == pytest.approx(7)


def test_shared_prefix_with_inconsistent_ready_time_is_rejected():
    routes = [
        {"receiverId": "r1", "route": [hop("a", propagationDelayMs=1), hop("shared", sourceHniRef="gw")]},
        {"receiverId": "r2", "route": [hop("a", propagationDelayMs=2), hop("shared", sourceHniRef="gw")]},
    ]
    with pytest.raises(ValueError, match="Inconsistent timing"):
        schedule_burst([frame(routes)], {"m": [0]}, 20, 2)


def test_decimal_boundary_counting_uses_nonempty_release():
    result = schedule_burst([frame([{"receiverId": "r", "route": [hop()]}])],
                            {"m": [0.03]}, 0.07, 0.01)
    assert len(result["networks"][0]["windows"]) == 7
    assert result["networks"][0]["windows"][3]["demandPercent"] == pytest.approx(10000)


def test_broadcast_with_different_targets_shares_transmission():
    routes = [{"receiverId": "r1", "route": [hop("bus", targetHniRef="target1")]},
              {"receiverId": "r2", "route": [hop("bus", targetHniRef="target2")]}]
    result = schedule_burst([frame(routes)], {"m": [0]}, 10, 1)
    assert result["networks"][0]["transmissions"] == 1
    assert result["traceTotal"] == 2


def test_broadcast_with_inconsistent_shared_wire_time_is_rejected():
    routes = [{"receiverId": "r1", "route": [hop("bus", targetHniRef="target1", transmissionUs=1000)]},
              {"receiverId": "r2", "route": [hop("bus", targetHniRef="target2", transmissionUs=2000)]}]
    with pytest.raises(ValueError, match="Inconsistent transmissionUs"):
        schedule_burst([frame(routes)], {"m": [0]}, 10, 1)


def test_trace_is_arrival_sorted_and_p95_uses_nearest_rank():
    routes = [{"receiverId": "r", "route": [hop("slow", propagationDelayMs=i, targetHniRef=f"t{i}")]}
              for i in range(1, 20)]
    routes.append({"receiverId": "r", "route": [hop("fast", propagationDelayMs=0)]})
    result = schedule_burst([frame(routes)], {"m": [0]}, 30, 1)
    assert result["trace"][0]["arrivalMs"] == pytest.approx(1)
    assert result["trace"] == sorted(result["trace"], key=lambda x: x["arrivalMs"])
    assert result["latencies"][0]["count"] == 20
    assert result["latencies"][0]["p95Ms"] == pytest.approx(19)
