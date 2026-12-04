import pytest
from backend.nis.workflow.services.results_review import select_questions, stale_questions


def _build(candidates, **overrides):
    values = {"project_id": "p1", "snapshot_id": "s1", "source_versions": {"simulation": 2}, "seed": "seed-1", "candidates": candidates}
    return select_questions(**(values | overrides))


def _item(number, risk="NORMAL"):
    return {"object_type": "HardwareNode", "object_id": str(number), "revision": 1,
            "label": f"Gerät {number} prüfen", "risk": risk, "source_refs": [f"source-{number}"]}


def test_stable_selection_is_independent_of_input_order_and_bounded():
    objects = [_item(i) for i in range(35)] + [_item(99, "CRITICAL")]
    result = _build(objects)
    assert result == _build(list(reversed(objects)))
    assert len(result["questions"]) == 25
    assert any(q.get("object_id") == "99" for q in result["questions"])
    assert all(q.get("source_refs") for q in result["questions"][5:])


def test_small_project_does_not_invent_detail_candidates():
    assert len(_build([])["questions"]) == 5
    assert len(_build([_item(1)])["questions"]) == 6


def test_object_revision_change_invalidates_only_that_object():
    review = _build([_item(1), _item(2)])
    stale = stale_questions(review, project_id="p1", snapshot_id="s1", source_versions={"simulation": 2},
                            object_revisions={"HardwareNode:1": 2, "HardwareNode:2": 1})
    assert stale == [next(q["id"] for q in review["questions"] if q.get("object_id") == "1")]
    with pytest.raises(ValueError):
        stale_questions(review, project_id="p2", snapshot_id="s1", source_versions={"simulation": 2}, object_revisions={})


def test_duplicate_or_unbound_candidates_fail_closed():
    with pytest.raises(ValueError):
        _build([_item(1), _item(1)])
    with pytest.raises(ValueError):
        _build([{"object_type": "HardwareNode", "object_id": "1", "label": "X"}])


def test_source_and_finding_are_derived_from_exact_saved_object_only():
    from backend.nis.workflow.services.results_review import reviewed_candidate, source_state
    digest = 'a' * 64
    row = {'id':'device-a', 'version':3, 'name':'Thermal sensor', 'review_state':'reviewed',
           'identity': {'source_bindings':[{'fact_id':'F1','source_sha256':digest,
                         'source_quote':'Temperature sensor','source_context':['Anlage A'],'source_start':0,'source_end':18}]}}
    analysis = {'id':'analysis-1','analysis_type':'preflight','findings':[
        {'object_type':'HardwareNode','object_id':'device-a','severity':'ERROR','code':'MISSING'},
        {'object_type':'Function','object_id':'device-a','severity':'ERROR','code':'FOREIGN_TYPE'},
        {'object_type':'HardwareNode','object_id':'device-b','severity':'ERROR','code':'OTHER'}]}
    candidate = reviewed_candidate('HardwareNode', row, [analysis])
    assert candidate['risk'] == 'CRITICAL'
    assert [ref['code'] for ref in candidate['evidence_refs']] == ['MISSING']
    assert candidate['source_refs'][0]['source_quote'] == 'Temperature sensor'
    assert source_state(candidate, {digest:'Temperature sensor'}) == 'CURRENT'
    assert source_state(candidate, {'b' * 64:'Other source'}) == 'STALE'
    assert source_state(candidate, None) == 'UNKNOWN'
    assert source_state({'source_refs':[]}, {digest:'Temperature sensor'}) == 'UNKNOWN'


def test_unverified_reference_is_risk_without_fabricated_finding():
    from backend.nis.workflow.services.results_review import reviewed_candidate
    row = {'id':'d','version':1,'name':'Device','review_state':'reviewed',
           'identity':{'reference_design':{'source':'REFERENCE_ASSUMPTION','qualification':'UNVERIFIED'}}}
    candidate = reviewed_candidate('HardwareNode', row, [])
    assert candidate['risk'] == 'UNCERTAIN'
    assert candidate['evidence_refs'] == []


def test_source_invalidation_is_bound_to_each_objects_own_source():
    from backend.nis.workflow.services.results_review import source_state
    first={'source_refs':[{'source_sha256':'a'*64,'source_quote':'One','source_start':0,'source_end':3}]}
    second={'source_refs':[{'source_sha256':'b'*64,'source_quote':'Two','source_start':0,'source_end':3}]}
    current={'a'*64:'One','c'*64:'Other'}
    assert source_state(first,current)=='CURRENT'
    assert source_state(second,current)=='STALE'
    assert source_state(first,None)=='UNKNOWN'


def test_literal_quotes_and_codepoint_spans_are_verified():
    from backend.nis.workflow.services.results_review import source_state
    text = '😀\r\nSensor misst Temperatur'; digest = 'a' * 64
    current = {digest:text}
    valid = {'source_refs':[{'source_sha256':digest,'source_quote':'Sensor','source_start':3,'source_end':9}]}
    assert source_state(valid,current) == 'CURRENT'
    wrong = {'source_refs':[{'source_sha256':digest,'source_quote':'Aktor','source_start':3,'source_end':9}]}
    assert source_state(wrong,current) == 'UNKNOWN'
    assert source_state(valid,{'b'*64:text}) == 'STALE'
    ambiguous = {'source_refs':[{'source_sha256':digest,'source_quote':'Sensor'}]}
    assert source_state(ambiguous,{digest:'Sensor und Sensor'}) == 'UNKNOWN'
    assert source_state(ambiguous,{digest:text}) == 'UNKNOWN'
    from backend.nis.workflow.services.results_review import bind_source_locations
    resolved = bind_source_locations(ambiguous,{digest:text})
    assert resolved['source_refs'][0]['source_start'] == 3 and resolved['source_refs'][0]['source_end'] == 9
    assert source_state(resolved,{digest:text}) == 'CURRENT'
    assert source_state(bind_source_locations(ambiguous,{digest:'Sensor und Sensor'}),{digest:'Sensor und Sensor'}) == 'UNKNOWN'


def test_questions_name_the_actual_engineering_decision():
    from backend.nis.workflow.services.results_review import reviewed_candidate
    sensor=reviewed_candidate('HardwareNode',{'id':'one','version':1,'name':'Temperaturfühler','device_type':'SensorController'},[])
    function=reviewed_candidate('Function',{'id':'two','version':1,'name':'Regelung'},[])
    assert 'Messgröße' in sensor['label'] and 'Empfänger' in sensor['label']
    assert 'Eingänge' in function['label'] and 'Ausgänge' in function['label']
