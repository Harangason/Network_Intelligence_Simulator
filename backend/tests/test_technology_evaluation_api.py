import hashlib

import pytest

from backend.nis.communication import DEFAULT_TECHNOLOGY_REGISTRY
from backend.nis.communication.services.evaluation import TechnologyEvaluationService


class Catalog:
    def catalog_json(self):
        return b'{"catalog":"revision"}'


@pytest.fixture
def service():
    return TechnologyEvaluationService(DEFAULT_TECHNOLOGY_REGISTRY, Catalog())


def req(technology, parameters=None, calculation=None):
    return {"technology_id": technology, "parameters": parameters or {},
            "calculation": calculation,
            "catalog_sha256": hashlib.sha256(b'{"catalog":"revision"}').hexdigest()}


def test_catalog_hash_and_exact_ids_are_enforced(service):
    stale, code = service.evaluate({**req("can"), "catalog_sha256": "0" * 64})
    assert code == 409 and stale["catalog_sha256"] != "0" * 64
    alias, code = service.evaluate(req("CAN"))
    assert code == 400


def test_native_validation_is_returned_without_fabricated_calculation(service):
    body, code = service.evaluate(req("can"))
    assert code == 200
    assert body["validation"]["status"] == "UNVERIFIED"
    assert body["calculation_status"] == "not_requested"
    assert body["result"] is None


@pytest.mark.parametrize("technology,calculation,parameters", [
    ("can", {"payload_bytes": 8, "cycle_ms": 10, "bitrate": 500_000}, {}),
    ("can_fd", {"payload_bytes": 8, "cycle_ms": 10, "arbitration_bitrate": 500_000, "data_bitrate": 2_000_000}, {}),
    ("ethernet", {"payload_bytes": 8, "cycle_ms": 10, "bitrate": 10_000_000}, {"bitrate_bps": 10_000_000, "eth_phy": "10BASE_T", "duplex": "FULL", "mtu_bytes": 1500, "eth_frame_profile": "BASIC_MAC", "eth_payload_layer": "MAC_CLIENT", "eth_upper_header_bytes": 0, "eth_vlan_tags": 0, "eth_ifg_bits": 96, "eth_link_up": True, "eth_pause_rx": False, "eth_pause_tx": False, "eth_eee_enabled": False}),
    ("i2c", {"payload_bytes": 8, "cycle_ms": 10, "local_timing_evidence": {"master_node_id": "m", "slave_address": "0x20", "address_bits": 7, "i2c_mode": "FAST", "transfer_direction": "READ", "start_stop_bound_us": 2, "clock_stretch_limit_us": 5, "multi_master": False, "transfer_bits_bound": 100, "bitrate_bps": 400_000, "confirmed": True, "source": "actual device specification"}}, {"i2c_mode": "FAST", "local_timing_evidence": {"master_node_id": "m", "slave_address": "0x20", "address_bits": 7, "i2c_mode": "FAST", "transfer_direction": "READ", "start_stop_bound_us": 2, "clock_stretch_limit_us": 5, "multi_master": False, "transfer_bits_bound": 100, "bitrate_bps": 400_000, "confirmed": True, "source": "actual device specification"}}),
    ("lin", {"payload_bytes": 8, "cycle_ms": 10, "bitrate": 19_200}, {**{"lin_"+k:"confirmed-actual-"+k for k in ('revision','device_source','binding_source','physical_source','ldf_source','encoding_source','schedule_source','capacity_source','acceptance_source','commander_node_id')}, "lin_edition":"LIN_2_2A_2010", "lin_physical_profile":"LIN_2_2A_SINGLE_WIRE", "lin_node_role":"COMMANDER", "lin_frame_kind":"UNCONDITIONAL", "lin_bitrate_bps":19_200}),
    ("spi", {"payload_bytes": 8, "cycle_ms": 10, "local_timing_evidence": {"master_node_id": "m", "chip_select": "CS0", "word_length_bits": 8, "duplex_mode": "FULL_DUPLEX", "cpol": 0, "cpha": 0, "cs_setup_bound_us": 2, "inter_transfer_gap_us": 1, "transfer_bits_bound": 64, "bitrate_bps": 1_000_000, "confirmed": True, "source": "actual device specification"}}, {"local_timing_evidence": {"master_node_id": "m", "chip_select": "CS0", "word_length_bits": 8, "duplex_mode": "FULL_DUPLEX", "cpol": 0, "cpha": 0, "cs_setup_bound_us": 2, "inter_transfer_gap_us": 1, "transfer_bits_bound": 64, "bitrate_bps": 1_000_000, "confirmed": True, "source": "actual device specification"}}),
])
def test_registered_native_calculator_runs_all_six_models(service, technology, calculation, parameters):
    body, code = service.evaluate(req(technology, parameters, calculation))
    assert code == 200
    assert body["calculation_status"] == "calculated", body.get("reason")
    assert body["result"]["transmission_time_us"] > 0
    assert body["result"]["load_percent"] > 0


def test_conflicting_parameters_and_nonfinite_inputs_are_rejected(service):
    conflict, _ = service.evaluate(req("can", calculation={"payload_bytes": 8, "cycle_ms": 10,
                                                           "technology_parameters": {"bitrate": 1}}))
    assert conflict["calculation_status"] == "invalid"
    nonfinite, _ = service.evaluate(req("can", calculation={"payload_bytes": 8, "cycle_ms": float("inf")}))
    assert nonfinite["calculation_status"] == "invalid"


def test_duplicate_calculation_inputs_must_match_parameters(service):
    body, _ = service.evaluate(req("can", {"cycle_ms": 20},
                                   {"payload_bytes": 8, "cycle_ms": 10, "bitrate": 500_000}))
    assert body["calculation_status"] == "invalid"
    body, _ = service.evaluate(req("can_fd", {"nominal_bitrate_bps": 250_000},
                                   {"payload_bytes": 8, "cycle_ms": 10,
                                    "arbitration_bitrate": 500_000, "data_bitrate": 2_000_000}))
    assert body["calculation_status"] == "invalid"


def test_unsupported_technology_and_nonserial_evidence_are_explicit(service):
    unsupported, _ = service.evaluate(req("mipi_csi2", calculation={"payload_bytes": 8, "cycle_ms": 10}))
    assert unsupported["calculation_status"] == "unsupported"
    body, _ = service.evaluate(req("can", {"local_timing_evidence": {"confirmed": True}},
                                   {"payload_bytes": 8, "cycle_ms": 10, "bitrate": 500_000}))
    assert body["calculation_status"] == "invalid"
