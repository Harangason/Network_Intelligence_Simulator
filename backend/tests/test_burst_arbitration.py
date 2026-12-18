import pytest
from backend.nis.engineering.capacity.burst_scheduler import schedule_burst
from backend.nis.engineering.capacity.burst_arbitration import prepare_arbitration, arbitration_key


def hop(net="bus", tech="CAN", tx=1000):
    return {"id": net, "sourceHniRef": "src", "targetHniRef": "dst", "technology": tech, "transmissionUs": tx}


def fr(ref, ident, *, extended=False, receiver="r", tech="CAN", tx=1000, deadline=None, net="bus"):
    timing = {"networks": {net: {"canId": ident, "extended": extended}}}
    if deadline is not None:
        timing["deadlineMs"] = deadline
    return {"messageRef": ref, "timing": timing,
            "receiverRoutes": [{"receiverId": receiver, "route": [hop(net, tech, tx)]}]}


def test_can_id_prioritizes_waiting_frames_and_causes_priority_inversion():
    result = schedule_burst([fr("low", 0x100), fr("high", 0x010)], {"low": [0], "high": [0]}, 10, 1)
    rows = {x["messageRef"]: x for x in result["trace"]}
    assert rows["high"]["arrivalMs"] == pytest.approx(1)
    assert rows["low"]["arrivalMs"] == pytest.approx(2)
    assert result["networks"][0]["arbitration"] == "CAN_ID"


def test_standard_can_wins_extended_with_same_base_identifier():
    standard = fr("standard", 0x123)
    extended = fr("extended", (0x123 << 18) | 2, extended=True)
    result = schedule_burst([extended, standard], {"standard": [0], "extended": [0]}, 10, 1)
    assert result["trace"][0]["messageRef"] == "standard"


def test_duplicate_can_ids_are_rejected():
    with pytest.raises(ValueError, match="Duplicate CAN ID"):
        prepare_arbitration([fr("a", 12), fr("b", 12)])


def lin_frame(ref, offset, duration=2, tx=1000):
    return {"messageRef": ref, "timing": {"networks": {"lin": {"linSlot": {
        "periodMs": 10, "offsetMs": offset, "durationMs": duration}}}},
        "receiverRoutes": [{"receiverId": ref, "route": [hop("lin", "LIN", tx)]}]}


def test_lin_slot_aligns_to_native_poll_boundary_and_checks_wire_fit():
    result = schedule_burst([lin_frame("a", 4)], {"a": [0]}, 10, 1)
    assert result["trace"][0]["arrivalMs"] == pytest.approx(5)
    assert result["networks"][0]["arbitration"] == "LIN_SCHEDULE"
    with pytest.raises(ValueError, match="wire time"):
        prepare_arbitration([lin_frame("a", 4, duration=.5, tx=1000)])


def test_lin_slot_overlap_and_partial_configuration_rejected():
    with pytest.raises(ValueError, match="overlap"):
        prepare_arbitration([lin_frame("a", 0, duration=3), lin_frame("b", 2, duration=3)])
    with pytest.raises(ValueError, match="Partial"):
        prepare_arbitration([lin_frame("a", 0), {"messageRef": "b", "receiverRoutes": [
            {"receiverId": "b", "route": [hop("lin", "LIN")] }]}])


def test_deadline_miss_counts_drain_deliveries_beyond_horizon():
    result = schedule_burst([fr("late", 1, tx=3000, deadline=1)], {"late": [0]}, 1, 1)
    assert result["trace"][0]["arrivalMs"] == pytest.approx(3)
    assert result["trace"][0]["deadlineMissed"] is True
    assert result["latencies"][0]["missCount"] == 1
    assert result["latencies"][0]["worstSlackMs"] == pytest.approx(-2)


def test_priority_arbitrates_all_arrivals_while_link_is_busy():
    a = fr("a", 0x300, tx=1000)
    b = fr("b", 0x200, tx=1000)
    c = fr("c", 0x010, tx=1000)
    result = schedule_burst([a, b, c], {"a": [0], "b": [.1], "c": [.2]}, 10, 1)
    rows = {x["messageRef"]: x for x in result["trace"]}
    assert rows["a"]["arrivalMs"] == pytest.approx(1)
    assert rows["c"]["arrivalMs"] == pytest.approx(2)
    assert rows["b"]["arrivalMs"] == pytest.approx(3)


def test_lin_different_slots_are_independent_across_messages():
    a = lin_frame("a", 8, duration=1, tx=500)
    b = lin_frame("b", 2, duration=1, tx=500)
    result = schedule_burst([a, b], {"a": [0], "b": [1]}, 20, 2)
    arrivals = {item["messageRef"]: item["arrivalMs"] for item in result["trace"]}
    assert arrivals["a"] == pytest.approx(8.5)
    assert arrivals["b"] == pytest.approx(2.5)


def test_simultaneous_can_and_lin_networks_use_comparable_heap_keys():
    can = fr("can", 10)
    lin = lin_frame("lin", 0)
    result = schedule_burst([can, lin], {"can": [0], "lin": [0]}, 10, 1)
    assert {row["messageRef"] for row in result["trace"]} == {"can", "lin"}


def ethernet_frame(ref, priority, release_tx=1000):
    return {"messageRef": ref, "timing": {"networks": {"eth": {"priority": priority}}},
            "receiverRoutes": [{"receiverId": ref, "route": [hop("eth", "ethernet", release_tx)]}]}


def test_ethernet_priority_arbitrates_waiting_and_equal_priority_is_fifo():
    low_busy = ethernet_frame("busy", 1, 1000)
    lower_waiter = ethernet_frame("lower", 2)
    higher_waiter = ethernet_frame("higher", 7)
    result = schedule_burst([low_busy, lower_waiter, higher_waiter],
                            {"busy": [0], "lower": [.1], "higher": [.2]}, 10, 1)
    arrivals = {x["messageRef"]: x["arrivalMs"] for x in result["trace"]}
    assert arrivals["higher"] == pytest.approx(2)
    assert arrivals["lower"] == pytest.approx(3)

    z = ethernet_frame("z", 4)
    a = ethernet_frame("a", 4)
    tied = schedule_burst([z, a], {"z": [0], "a": [0]}, 10, 1)
    assert tied["trace"][0]["messageRef"] == "a"


def test_can_decimal_release_tie_is_deterministic():
    late_id = fr("late_id", 0x300)
    early_id = fr("early_id", 0x010)
    result = schedule_burst([late_id, early_id],
                            {"late_id": [.3], "early_id": [.30000000000000004]}, 10, 1)
    assert result["trace"][0]["messageRef"] == "early_id"


def test_lin_slot_rejects_numeric_strings_and_null_network_config():
    row = lin_frame("a", 0)
    row["timing"]["networks"]["lin"]["linSlot"]["periodMs"] = "10"
    with pytest.raises(ValueError, match="LIN slot bounds"):
        prepare_arbitration([row])
    row = lin_frame("b", 0)
    row["timing"]["networks"]["lin"] = None
    with pytest.raises(ValueError, match="Invalid arbitration"):
        prepare_arbitration([row])
