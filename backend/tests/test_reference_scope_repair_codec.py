"""Private scope-only repair tests; no native simulation evidence."""
from copy import deepcopy
import pytest
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration.local_reasoner import _reference_scope_repair_schema, _reference_apply_scope_repairs


def fixture():
    groups = {'a': {'connections': [{'network_scope':'same','technology':'alpha','count':2,'rationale':'original','field_references':{}}, {'network_scope':'same','technology':'beta','count':1,'rationale':'other','field_references':{}}], 'rationale':'device'}, 'b': {'connections':None,'rationale':'already open'}}
    repair = {'scope_repairs_by_device': {'a': {'0': {'network_scope':'alpha_net','rationale':'one'}, '1': {'network_scope':'beta_net','rationale':'two'}}}}
    return groups, repair


def test_schema_and_merge_only_scope_readonly():
    groups, repair = fixture(); original = deepcopy(groups)
    schema = _reference_scope_repair_schema(groups, ['a','b'], {'properties':{'network_scope':{'type':'string','minLength':1}}}, 'same')
    assert not list(Draft202012Validator(schema).iter_errors(repair))
    result = _reference_apply_scope_repairs(groups, ['a','b'], repair, 'same')
    assert groups == original and result['b'] == original['b']
    expected = deepcopy(original); expected['a']['connections'][0]['network_scope']='alpha_net'; expected['a']['connections'][1]['network_scope']='beta_net'
    assert result == expected


@pytest.mark.parametrize('bad', ['missing','foreign','index','field','empty_rationale'])
def test_invalid_scope_repairs_fail_closed(bad):
    groups, repair = fixture()
    if bad == 'missing': del repair['scope_repairs_by_device']['a']['0']
    if bad == 'foreign': repair['scope_repairs_by_device']['foreign']={}
    if bad == 'index': repair['scope_repairs_by_device']['a']['9']={}
    if bad == 'field': repair['scope_repairs_by_device']['a']['0']['count']=99
    if bad == 'empty_rationale': repair['scope_repairs_by_device']['a']['0']['rationale']=''
    with pytest.raises(ValueError): _reference_apply_scope_repairs(groups,['a','b'],repair,'same')


def test_null_keeps_owner_open_and_preserves_others():
    groups, repair = fixture(); repair['scope_repairs_by_device']['a']['0']['network_scope']=None
    result = _reference_apply_scope_repairs(groups,['a','b'],repair,'same')
    assert result['a']=={'connections':None,'rationale':'one'} and result['b']==groups['b']


def test_only_failed_scope_is_a_repair_target():
    groups, repair = fixture()
    groups['a']['connections'][1]['network_scope'] = 'unrelated'
    del repair['scope_repairs_by_device']['a']['1']
    result = _reference_apply_scope_repairs(groups, ['a', 'b'], repair, 'same')
    assert result['a']['connections'][1] == groups['a']['connections'][1]
    repair['scope_repairs_by_device']['a']['1'] = {'network_scope':'changed','rationale':'invalid'}
    with pytest.raises(ValueError): _reference_apply_scope_repairs(groups, ['a','b'], repair, 'same')
