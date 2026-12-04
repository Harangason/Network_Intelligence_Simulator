from backend.nis.engineering.experience_binding import render_experience_text

def render(kind, before, after):
    record = {'changes': [{'object_type': kind, 'object_id': 'object-1', 'reason': 'CORRECTION', 'note': '', 'before': before, 'after': after, 'before_version': 1, 'after_version': 2}]}
    return render_experience_text(record, {'question_id': None, 'change_index': 0, 'snapshot_id': 'snapshot-1', 'review_revision': 1})

def test_location_owner_and_units_are_bound_to_actual_snapshots():
    assert 'Einbauort: links → rechts' in render('HardwareNode', {'identity': {'installation_zone': 'links'}}, {'identity': {'installation_zone': 'rechts'}})
    assert 'Zugeordnetes Gerät (Kennung): A → B' in render('Function', {'hardware_node_id': 'A'}, {'hardware_node_id': 'B'})
    assert 'Zyklus: 0 ms → 20 ms' in render('Message', {'cycle_ms': 0}, {'cycle_ms': 20})
    assert 'Einheit: °C → K' in render('Signal', {'unit': '°C'}, {'unit': 'K'})

def test_missing_null_unchanged_and_unsupported_are_not_misrepresented():
    assert 'Zyklus: nicht nachgewiesen → nicht festgelegt' in render('Message', {}, {'cycle_ms': None})
    assert 'Zyklus:' not in render('Message', {'cycle_ms': 20}, {'cycle_ms': 20})
    text = render('Signal', {'private': {'secret': 'before'}}, {'private': {'secret': 'after'}})
    assert 'unbekannt' in text and 'secret' not in text and 'before' not in text and 'after' not in text
