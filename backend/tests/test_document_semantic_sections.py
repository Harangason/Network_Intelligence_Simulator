"""Source roles must distinguish transport, examples and installed hardware."""
import pytest
from backend.nis.agent.orchestration.project_intake import (
    document_component_sources, document_source_references, validate_document_interpretation,
)

@pytest.mark.parametrize("header", ["Kommunikation:", "Communication:", "## 2. Kommunikation", "## 2. Communication"])
def test_communication_sections_do_not_offer_transport_as_hardware(header):
    source = header + "\n- GPIO\n- I2C\nHardware:\nSensoren: 2\n"
    units = document_component_sources(document_source_references(source))
    assert not any(unit["text"].strip().lstrip("- ") in {"GPIO", "I2C"} for unit in units)
    assert any(unit["policy"] and unit["policy"]["kind"] == "INSTANCE" for unit in units)

@pytest.mark.parametrize("header", ["Beispiel-Sensoren:", "Example sensors:", "Beispiel-Aktoren:", "Example actuators:"])
def test_example_type_lists_do_not_install_additional_device_groups(header):
    source = header + "\n- Temperatursensor\n- Lüfter\nHardware:\nSensoren: 2\n"
    units = document_component_sources(document_source_references(source))
    for unit in units:
        if unit["text"] != "Sensoren: 2" and unit["text"] != "Hardware:":
            assert unit["policy"] and unit["policy"]["kind"] == "REQUIREMENT", unit
    assert any(unit["policy"] and unit["policy"]["kind"] == "INSTANCE" for unit in units)

@pytest.mark.parametrize("name", ["GPIO", "I2C", "CAN-FD", "Ethernet"])
def test_public_validator_rejects_bare_registered_transport_as_device(name):
    source = "Kommunikation:\n- " + name
    value = {"summary": "Quelle prüfen", "components": [{"name":name,"kind":"CATEGORY","role":"OTHER","quantity":None,"source_quote":"- " + name}], "technologies": [], "proposed_task":"Quelle prüfen", "assumptions":[], "open_questions":["Welche Geräte?"]}
    with pytest.raises(ValueError, match="Kommunikationstechnologie|Gerätebefund|Hardware"):
        validate_document_interpretation(value, source)


def test_source_named_controller_using_transport_word_is_still_physical():
    source = "Controller: CAN"
    units = document_component_sources(document_source_references(source))
    assert any(unit["policy"] and unit["policy"]["role"] == "CONTROLLER" for unit in units)


def test_example_hardware_claim_rejected_by_public_validator():
    source = "Beispiel-Sensoren:\n- Temperatursensor"
    value = {"summary": "Quelle prüfen", "components": [
        {"name": "Temperatursensor", "kind": "CATEGORY", "role": "SENSOR",
         "quantity": None, "source_quote": "- Temperatursensor"}],
        "technologies": [], "proposed_task": "Quelle prüfen", "assumptions": [],
        "open_questions": ["Welche Geräte?"]}
    with pytest.raises(ValueError, match="Quellenangabe|Quellenbefund"):
        validate_document_interpretation(value, source)


def test_original_example_hints_survive_as_requirements_without_extra_counts():
    from backend.nis.agent.orchestration.project_intake import resolve_document_references
    source = "Beispiel-Sensoren:\n- Temperatursensor\nHardware:\nSensoren: 2\n"
    rows = document_source_references(source)
    units = document_component_sources(rows)
    value = {"summary": "Quelle prüfen", "components": {
        unit["source_ref"]: unit["policy"] for unit in units if unit["policy"]},
        "technologies": [], "proposed_task": "Quelle prüfen", "assumptions": [], "open_questions": []}
    resolved = resolve_document_references(value, rows)
    accepted = validate_document_interpretation(resolved, source)
    assert sum(item["quantity"] or 0 for item in accepted["components"]) == 2
    assert any("Temperatursensor" in item["source_quote"] and item["kind"] == "REQUIREMENT"
               for item in accepted["components"])
