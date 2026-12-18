import pytest
from flask import Flask

from backend.nis.engineering.capacity.burst_service import simulate_burst
from backend.nis.interfaces.http.simulation import api as simulation_api


def _frame(**extra):
    frame = {
        "messageRef": "m1", "cycleTimeMs": 5, "sourceCycleMs": 5,
        "receiverRoutes": [{"receiverId": "ecu1", "route": [{
            "id": "net1", "sourceHniRef": "a", "targetHniRef": "b",
            "technology": "ETHERNET", "transmissionUs": 100,
        }]}],
    }
    frame.update(extra)
    return frame


def test_simulate_burst_returns_network_and_latency_metrics():
    result = simulate_burst({"durationMs": 10, "windowMs": 5, "frames": [_frame()]})
    assert result["ok"] is True
    assert result["networks"][0]["transmissions"] == 2
    assert result["latencies"][0]["count"] == 2
    assert result["traceTotal"] == 2


@pytest.mark.parametrize("duration,window", [(60000, .001), (1, 0), (1, 2)])
def test_rejects_invalid_or_unbounded_windows(duration, window):
    with pytest.raises(ValueError):
        simulate_burst({"durationMs": duration, "windowMs": window, "frames": [_frame()]})


def test_explicit_times_override_event_and_use_native_spacing():
    frame = _frame(cycleTimeMs=None, transmission={"mode": "EVENT", "minimum_interval_ms": 2, "trigger": "explicit"}, releaseTimesMs=[0, 1])
    with pytest.raises(ValueError, match="native transmission profile"):
        simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})


def test_event_without_explicit_times_is_not_silently_periodic():
    frame = _frame(cycleTimeMs=None, transmission={"mode": "EVENT", "minimum_interval_ms": 2, "trigger": "explicit", "release_times_ms": []})
    result = simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})
    assert result["traceTotal"] == 0


def test_on_change_override_uses_native_minimum_interval():
    frame = _frame(cycleTimeMs=None, transmission={"mode": "EVENT", "minimum_interval_ms": 2, "trigger": "on_change"}, releaseTimesMs=[0, 2, 4])
    result = simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})
    assert result["traceTotal"] == 3


def test_mixed_override_preserves_native_heartbeat_and_spacing():
    frame = _frame(cycleTimeMs=5, transmission={"mode": "MIXED", "period_ms": 5, "minimum_interval_ms": 2, "trigger": "on_change"}, releaseTimesMs=[2])
    result = simulate_burst({"durationMs": 12, "windowMs": 1, "frames": [frame]})
    assert result["traceTotal"] == 4  # 0, 2, 5, 10 ms


def test_external_on_request_requires_explicit_times_and_accepts_override():
    base = {"mode": "ON_REQUEST", "minimum_interval_ms": 2, "request_source": "external_application"}
    frame = _frame(cycleTimeMs=None, transmission=base)
    with pytest.raises(ValueError, match="requires request_times_ms"):
        simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})
    frame["releaseTimesMs"] = [1, 3]
    assert simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})["traceTotal"] == 2


def test_native_periodic_grid_can_exceed_explicit_timestamp_cap():
    frame = _frame(cycleTimeMs=1, sourceCycleMs=1)
    result = simulate_burst({"durationMs": 1000, "windowMs": 10, "frames": [frame]})
    assert result["traceTotal"] == 1000


def test_generated_release_grid_has_request_wide_limit():
    frame = _frame(cycleTimeMs=1, sourceCycleMs=1)
    with pytest.raises(ValueError, match="20000 generated releases"):
        simulate_burst({"durationMs": 60_000, "windowMs": 120, "frames": [frame]})


def test_explicit_native_trigger_requires_stored_times_when_no_override():
    frame = _frame(cycleTimeMs=None, transmission={"mode": "EVENT", "minimum_interval_ms": 2, "trigger": "explicit"})
    with pytest.raises(ValueError, match="no release_times_ms"):
        simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})


def test_override_times_must_be_sorted_unique_and_inside_horizon():
    frame = _frame(cycleTimeMs=None, transmission={"mode": "EVENT", "minimum_interval_ms": 1, "trigger": "on_change"}, releaseTimesMs=[2, 1])
    with pytest.raises(ValueError, match="strictly increasing"):
        simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})
    frame["releaseTimesMs"] = [10]
    with pytest.raises(ValueError, match="inside"):
        simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [frame]})


def test_rejects_enormous_integer_without_overflowing():
    with pytest.raises(ValueError):
        simulate_burst({"durationMs": 10**10000, "windowMs": 1, "frames": [_frame()]})


def test_http_route_maps_invalid_burst_to_400():
    app = Flask(__name__)
    app.register_blueprint(simulation_api)
    response = app.test_client().post("/technologies/burst", json={"durationMs": 1, "windowMs": 2, "frames": [_frame()]})
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_optimizer_preserves_four_periodic_release_counts_and_bounds_metrics():
    frames = [_frame(messageRef=f"m{i}", cycleTimeMs=4, sourceCycleMs=4) for i in range(4)]
    base = simulate_burst({"durationMs": 40, "windowMs": 4, "frames": frames})
    optimized = simulate_burst({"durationMs": 40, "windowMs": 4, "frames": frames, "optimize": True})
    assert optimized["optimization"]["evaluated"] <= 33
    assert optimized["traceTotal"] == base["traceTotal"] == 40
    assert optimized["optimization"]["result"]["missCount"] <= optimized["optimization"]["baseline"]["missCount"]
    assert optimized["optimization"]["result"]["peakDemandPercent"] <= optimized["optimization"]["baseline"]["peakDemandPercent"] + 1e-9
    assert optimized["optimization"]["result"]["maxLatencyMs"] <= optimized["optimization"]["baseline"]["maxLatencyMs"] + 1e-9


def test_sparse_event_times_do_not_change_under_optimization():
    event = _frame(messageRef="event", cycleTimeMs=None, sourceCycleMs=None,
                   transmission={"mode": "EVENT", "minimum_interval_ms": 2, "trigger": "explicit", "release_times_ms": [1, 7]})
    res = simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [event], "optimize": True})
    assert [x["releaseMs"] for x in res["trace"]] == [1, 7]


@pytest.mark.parametrize("timing", [None, {"phaseMs": 5}, {"unknown": 1}, {"deadlineMs": 0}])
def test_rejects_malformed_timing(timing):
    with pytest.raises(ValueError):
        simulate_burst({"durationMs": 10, "windowMs": 1, "frames": [_frame(timing=timing)]})
