"""Relevance qualifiers do not select an industry or add a hardware subtype."""
import json
from pathlib import Path

import pytest

from backend.nis.agent.tools.inventory_quantities import quantities, explicit_zero_quantity


@pytest.mark.parametrize("context", ["fahrzeug", "gebaeude", "robotik", "medizin", "prozess", "labor"])
def test_generic_relevance_total_is_not_added_to_named_sensor_groups(context):
    text = f"6 {context}relevante Sensoren\n2 Temperatursensoren\n4 Drucksensoren"
    assert quantities(text)["sensors"] == 6


@pytest.mark.parametrize("context", ["fahrzeug", "gebaeude", "robotik", "medizin", "prozess", "labor"])
def test_neutral_qualifier_accepts_label_syntax_and_explicit_absence(context):
    assert quantities(f"{context}relevante Sensoren: 6")["sensors"] == 6
    assert explicit_zero_quantity(f"0 {context}relevante Sensoren")
    assert quantities(f"keine 6 {context}relevante Sensoren")["sensors"] == 0


def test_specific_sensor_kinds_remain_distinct_and_browser_vocabulary_matches():
    assert quantities("6 technische medizintechnischrelevante Sensoren\n2 Temperatursensoren\n4 Drucksensoren")["sensors"] == 6
    assert quantities("2 Temperatursensoren\n4 Drucksensoren")["sensors"] == 6
    root = Path(__file__).resolve().parents[2]
    server = root / "backend/nis/domain/inventory-vocabulary.json"
    browser = root / "frontend/src/features/agent/lib/inventory-vocabulary.json"
    assert json.loads(server.read_text(encoding="utf8")) == json.loads(browser.read_text(encoding="utf8"))
