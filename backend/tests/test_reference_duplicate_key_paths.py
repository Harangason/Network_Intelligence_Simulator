"""Strict parser path regressions; no native inference or acceptance claim."""
import json
import pytest
from backend.nis.agent.orchestration.project_intake import DuplicateModelKeyError, document_response_json


@pytest.mark.parametrize(('raw', 'key', 'path'), [
    ('{"communication_by_id":{"a":{},"a":{}}}', 'a', ('communication_by_id',)),
    ('{"communication_by_id":{"a":{"encoding":{"data":{"x":1,"x":2}}}}}', 'x',
     ('communication_by_id', 'a', 'encoding', 'data')),
    ('{"list":[{"nested":{"x":1,"x":2}}]}', 'x', ('list', 0, 'nested')),
    ('{"communication_by_id":{},"communication_by_id":{}}', 'communication_by_id', ()),
])
def test_duplicate_model_keys_keep_exact_containing_path(raw, key, path):
    with pytest.raises(DuplicateModelKeyError, match='Doppelter Schlüssel') as caught:
        document_response_json(raw)
    assert isinstance(caught.value, ValueError)
    assert caught.value.key == key
    assert caught.value.object_path == path


@pytest.mark.parametrize('value', [None, [], {}, [1, {'a': [None, True, 0, 'x']}],
                                    {'communication_by_id': {'a/b~c': {'data': []}}, 'n': -0.0}])
def test_valid_json_roundtrip_has_identical_objects_and_arrays(value):
    raw = json.dumps(value, ensure_ascii=False)
    assert document_response_json(raw) == json.loads(raw)
    assert json.dumps(document_response_json(raw), ensure_ascii=False) == json.dumps(json.loads(raw), ensure_ascii=False)


def test_malformed_json_is_still_rejected():
    with pytest.raises(ValueError):
        document_response_json('{"unfinished":')
