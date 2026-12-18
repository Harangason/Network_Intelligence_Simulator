import hashlib

import pytest
from flask import Flask

from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY as registry
from backend.nis.engineering.capacity.rate_plan_service import TechnologyRatePlanService


class Catalog:
    def catalog_json(self):
        return b'{"catalog":"revision"}'


@pytest.fixture
def service():
    return TechnologyRatePlanService(registry, Catalog())


def request(technology="can_fd", parameters=None, messages=None, **extra):
    return {"technology_id": technology, "parameters": parameters if parameters is not None else
            registry.profile(technology)["simulation_defaults"]["values"],
            "messages": messages if messages is not None else [{"payload_bytes": 8, "cycle_ms": 10}],
            "target_load_percent": 60,
            "catalog_sha256": hashlib.sha256(b'{"catalog":"revision"}').hexdigest(), **extra}


def test_can_fd_rate_plan_preserves_native_result(service):
    body, status = service.plan(request())
    assert status == 200
    assert body["technology_id"] == "can_fd"
    assert body["plan"]["status"] == "CAPACITY_CANDIDATE"
    assert body["plan"]["alternatives"] == []
    assert body["plan"]["candidates"]


def test_exact_native_ids_and_unsupported_model_are_rejected(service):
    alias, status = service.plan(request("CAN_FD"))
    assert status == 400 and "exact" in alias["error"]
    unsupported, status = service.plan(request("mipi_csi2"))
    assert status == 422 and "supports" in unsupported["error"]


def test_stale_catalog_and_invalid_explicit_traffic_are_rejected(service):
    stale, status = service.plan({**request(), "catalog_sha256": "0" * 64})
    assert status == 409
    for msg in ({"payload_bytes": True, "cycle_ms": 10},
                {"payload_bytes": 8, "cycle_ms": float("inf")},
                {"payload_bytes": 8, "cycle_ms": 0}):
        body, status = service.plan(request(messages=[msg]))
        assert status == 400
    invalid, status = service.plan(request(parameters={"data_bitrate_bps": float("nan")}))
    assert status == 422


def test_message_count_is_bounded(service):
    body, status = service.plan(request(messages=[{"payload_bytes": 1, "cycle_ms": 1}] * 501))
    assert status == 400


def test_native_payload_limits_target_floor_and_extreme_values(service):
    for target in (0, float("inf"), 101, 10**400):
        body, status = service.plan(request(technology="can", parameters={}, target_load_percent=target))
        assert status == 400
    for technology, size in (("can", 9), ("can_fd", 65)):
        body, status = service.plan(request(technology=technology, parameters={},
                                            messages=[{"payload_bytes": size, "cycle_ms": 10}]))
        assert status == 400
    for cycle in (1e-300, 1e300, 10**400):
        body, status = service.plan(request(technology="can", parameters={},
                                            messages=[{"payload_bytes": 8, "cycle_ms": cycle}]))
        assert status == 400


def test_unrecognized_timing_options_are_not_silently_ignored(service):
    body, status = service.plan({**request(), "functional_deadline_ms": 4})
    assert status == 400 and "functional_deadline_ms" in body["error"]
    body, status = service.plan(request(messages=[{"payload_bytes": 8, "cycle_ms": 10,
                                                   "period_ms": 5}]))
    assert status == 400 and "period_ms" in body["error"]


def test_rate_plan_accepts_explicit_event_release_contract(service):
    body, status = service.plan(request(technology="can", parameters={}, target_load_percent=10,
        messages=[{"payload_bytes": 8, "cycle_ms": None,
                   "transmission": {"mode": "EVENT", "trigger": "explicit",
                                    "minimum_interval_ms": 100, "release_times_ms": [0, 100]}}]))
    assert status == 200, body
    assert body["plan"]["candidates"]


def test_event_rate_plan_demand_tracks_minimum_release_interval(service):
    def load(contract):
        body, status = service.plan(request(technology="can", parameters={}, target_load_percent=10,
            messages=[{"payload_bytes": 8, "cycle_ms": None, "transmission": contract}]))
        assert status == 200, body
        return body["plan"]["candidates"][0]["load_percent"]
    cyclic = load({"mode": "CYCLIC", "period_ms": 100})
    event_100 = load({"mode": "EVENT", "trigger": "explicit", "minimum_interval_ms": 100})
    event_50 = load({"mode": "EVENT", "trigger": "explicit", "minimum_interval_ms": 50})
    assert event_100 == pytest.approx(cyclic)
    assert event_50 == pytest.approx(event_100 * 2)


def test_release_profiles_endpoint_preserves_order_and_rejects_unverifiable_requests():
    from backend.nis.interfaces.http.simulation import api
    app = Flask(__name__)
    app.register_blueprint(api)
    client = app.test_client()
    response = client.post("/technologies/release-profiles", json={"messages": [
        {"cycle_ms": 20, "transmission": {"mode": "CYCLIC"}},
        {"cycle_ms": None, "transmission": {"mode": "EVENT", "trigger": "explicit",
                                               "minimum_interval_ms": 50}},
    ]})
    assert response.status_code == 200
    data = response.get_json()["profiles"]
    assert [item["mode"] for item in data] == ["CYCLIC", "EVENT"]
    assert [item["period_ms"] for item in data] == [20, 50]
    assert data[1]["load_basis"] == "BOUNDED_EVENT_DEMAND"
    rejected = client.post("/technologies/release-profiles", json={"messages": [
        {"cycle_ms": 10, "transmission": {"mode": "ON_REQUEST", "request_source": "bus_message",
                                             "minimum_interval_ms": 100}}
    ]})
    assert rejected.status_code == 200
    assert "verified request/response pairs" in rejected.get_json()["profiles"][0]["errors"][0]
    missing_mode = client.post("/technologies/release-profiles", json={"messages": [
        {"cycle_ms": 10, "transmission": {"trigger": "explicit", "minimum_interval_ms": 50}}
    ]})
    assert missing_mode.status_code == 200
    assert "mode is required" in missing_mode.get_json()["profiles"][0]["errors"][0]
    no_mode_interval = client.post("/technologies/release-profiles", json={"messages": [
        {"cycle_ms": 10, "transmission": {"minimum_interval_ms": 50}}
    ]})
    assert no_mode_interval.status_code == 200
    assert "mode is required" in no_mode_interval.get_json()["profiles"][0]["errors"][0]
    tiny_period = client.post("/technologies/release-profiles", json={"messages": [
        {"cycle_ms": None, "transmission": {"mode": "EVENT", "trigger": "explicit",
                                                "minimum_interval_ms": 1e-320}}
    ]})
    assert tiny_period.status_code == 200
    assert "minimum_interval_ms" in tiny_period.get_json()["profiles"][0]["errors"][0]


def test_empty_native_can_parameters_keep_candidate_load_and_all_traffic(service):
    body, status = service.plan(request(technology="can", parameters={}, target_load_percent=2,
        messages=[{"payload_bytes": 8, "cycle_ms": 10}]))
    assert status == 200, body
    plan = body["plan"]
    assert plan["status"] == "CAPACITY_INSUFFICIENT"
    candidate = plan["candidates"][0]
    assert candidate["load_percent"] == pytest.approx(2.7)
    assert candidate["fits"] is False
    assert candidate["values"]["bitrate"] == 500_000
    assert plan["hardware_evidence"] is False
