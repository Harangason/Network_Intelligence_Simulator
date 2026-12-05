"""The emitted native grammar must agree with the unchanged identity decoder."""
from copy import deepcopy
import json

import httpx
import pytest
from backend.nis.agent.orchestration.local_reasoner import (
    _reference_bound_communication_schema, _reference_expand_communication_page,
)
from backend.nis.agent.orchestration.project_intake import validate_reference_communication_binding
from jsonschema import Draft202012Validator

from backend.tests.test_reference_communication_pagination import expanded_design
from backend.tests.test_reference_reasoner import (
    effective_reference_context,
    reasoner_with_transport,
    run_reference,
    encode_actor_command_reply,
)


def test_native_schema_marks_previously_issued_extra_keys_readonly(monkeypatch):
    planner, prepared, _ = reasoner_with_transport(
        monkeypatch, design_factory=expanded_design
    )
    authored = planner.client._transport.handler
    observed = []

    def respond(request):
        response = authored(request)
        if request.url.path.endswith('/show'):
            return response
        payload = json.loads(request.content)
        if 'communication_by_id' not in payload['format'].get('properties', {}):
            return response
        context = effective_reference_context(payload['messages'])
        known = context['known_communication']
        occupied = [
            row['id'][len('extra:'):]
            for row in known if row['id'].startswith('extra:')
        ]
        value = json.loads(response.json()['message']['content'])
        value = encode_actor_command_reply(value, payload['format'])
        response_body = response.json()
        response_body['message']['content'] = json.dumps(value)
        response = httpx.Response(200, json=response_body)
        validator = Draft202012Validator(payload['format'])
        validator.validate(value)
        new_values = [
            row for row in value['communication_by_id'].values()
            if row is not None
        ]
        if not occupied or not new_values:
            return response
        before = deepcopy(known)
        key = occupied[0]
        active = deepcopy(value)
        # Reuse an otherwise valid current sender/port/value. The sole defect
        # is reissuing an identity already owned by an accepted previous page.
        active['communication_by_id'] = {key: deepcopy(new_values[0])}
        assert not validator.is_valid(active), (
            'Native schema permits an active occupied extra key that the '
            'authoritative decoder necessarily rejects.'
        )
        reminder = deepcopy(value)
        reminder['communication_by_id'] = {key: None}
        validator.validate(reminder)
        # The property is optional; no known message must be re-emitted.
        empty = deepcopy(value)
        empty['communication_by_id'] = {}
        validator.validate(empty)
        # New free aliases remain available for genuine later request IDs.
        fresh = deepcopy(value)
        fresh['communication_by_id'] = {'future-poll-alias': deepcopy(new_values[0])}
        validator.validate(fresh)
        # Primary and private identities remain distinct, as before. Do not
        # prohibit a spelling solely because it resembles a canonical ID.
        primary_spelling = next(
            (identity for identity in context['communication_identity_slots']['all_primary'].values()
             if identity not in occupied), None
        )
        if primary_spelling:
            fresh['communication_by_id'] = {primary_spelling: deepcopy(new_values[0])}
            validator.validate(fresh)
        assert before == known
        observed.append(key)
        return response

    monkeypatch.setattr(planner.client._transport, 'handler', respond)
    result = run_reference(planner, prepared)
    assert observed
    rows = result['proposal']['communication']
    assert len(rows) == len({row['id'] for row in rows}) == 9
    assert result['source_evidence'] == prepared['source_evidence']
    assert result['canonical_writes'] is False
    assert result['approval_required'] is True



# General private model contract; canonical validation remains authoritative.
DEVICES = [{"id":"producer","kind":"CONTROLLER","name":"Producer"}, {"id":"actor","kind":"ACTUATOR","name":"Actor"}, {"id":"actor2","kind":"ACTUATOR","name":"Actor2"}, {"id":"monitor","kind":"CONTROLLER","name":"Monitor"}, {"id":"sensor","kind":"SENSOR","name":"Sensor"}]
PORTS = [{"id":"p","device_id":"producer"}]
WIRE = {"length_bits":8,"data_type":"unsigned","unit":"state","factor":1,"offset_value":0,"byte_order":"little_endian","semantic":{"semantic_type":"STATE","meaning":"state"},"data":{"enum_values":{"0":"off","1":"on"}}}
COMMANDS = [{"device_id":"actor","definition":WIRE},{"device_id":"actor2","definition":WIRE}]
CATALOG = {"measurements":[], "confirmed_commands":{}, "name_aliases":{}}

def schema(devices=DEVICES, minimum=1, maximum=3):
    properties={"producer_device_id":{"type":"string"},"source_port_id":{"type":"string"},"consumer_device_ids":{"type":"array","items":{"type":"string"},"minItems":minimum,"maxItems":maximum},"consumer_port_ids":{"type":"array","items":{"type":"string"}},"role":{"type":["string","null"]},"value_origin_ref":{"type":["string","null"]}}
    release={"anyOf":[{"type":"object","properties":properties,"required":list(properties),"additionalProperties":False}]}
    context={"producer":{"producer_device":devices[0],"producer_actual_ports":PORTS}}
    state={"devices":devices,"ports":PORTS,"commands":COMMANDS,"functional_dependencies":[]}
    prepared={"project_id":"project","source_sha256":"source","request_sha256":"request"}
    return _reference_bound_communication_schema(release,{"anyOf":[]},context,["producer"],CATALOG,prepared,state)

def row(**extra):
    return {"producer_device_id":"producer","source_port_id":"p","consumer_port_ids":[],"role":"COMMAND","value_origin_ref":None,**extra}

def valid(value, **kwargs):
    return Draft202012Validator(schema(**kwargs)).is_valid(value)

def test_public_command_without_actor_is_not_schema_legal():
    assert not valid(row(consumer_device_ids=["monitor"]))

def test_private_command_actual_actor_is_schema_legal():
    assert valid(row(actor_receiver_device_id="actor",other_consumer_device_ids=["monitor"]))

def test_no_actor_peers_offer_no_command():
    assert not valid(row(actor_receiver_device_id="actor",other_consumer_device_ids=[]),devices=[DEVICES[0],DEVICES[3],DEVICES[4]])

@pytest.mark.parametrize("actor",["foreign","producer","monitor","sensor"])
def test_actor_must_be_actual_nonself_actor(actor):
    assert not valid(row(actor_receiver_device_id=actor,other_consumer_device_ids=[]))

def test_actor_enums_offer_each_actual_actor():
    for actor in ("actor","actor2"):
        assert valid(row(actor_receiver_device_id=actor,other_consumer_device_ids=[]))

@pytest.mark.parametrize("others,expected",[([],False),(["monitor"],True),(["monitor","sensor"],True),(["monitor","sensor","actor2"],False)])
def test_total_consumer_bounds_preserved(others,expected):
    assert valid(row(actor_receiver_device_id="actor",other_consumer_device_ids=others),minimum=2,maximum=3) is expected

def expand(value,reserved):
    d={"communication":[],"communication_complete":True,"communication_choices":[] if reserved else [deepcopy(value)]}
    ids={"primary":{},"additional":["1","2","3","4"],"occupied":[],"all_primary":{}} if reserved else None
    if reserved: d["communication_by_id"]={"item":deepcopy(value)}
    _reference_expand_communication_page(d,{},ids)
    return d["communication"][0]

@pytest.mark.parametrize("reserved",[False,True])
def test_private_expansion_multiple_consumers_and_duplicates(reserved):
    value={"role":"COMMAND","actor_receiver_device_id":"actor","other_consumer_device_ids":["monitor","actor2"]}
    assert expand(value,reserved)["consumer_device_ids"]==["actor","monitor","actor2"]
    value["other_consumer_device_ids"]=["monitor","actor"]
    with pytest.raises(ValueError,match="Doppelte"): expand(value,reserved)

@pytest.mark.parametrize("role",["FEEDBACK","COMMAND"])
def test_legacy_public_expansion_unchanged(role):
    value={"role":role,"consumer_device_ids":["actor","monitor"]}
    assert expand(value,False)==value

def binding(consumers,wire=WIRE):
    item={"id":"m","producer_device_id":"producer","consumer_device_ids":consumers,"role":"COMMAND","encoding":wire}
    validate_reference_communication_binding(item,{v["id"]:v for v in DEVICES},[],COMMANDS,CATALOG)

def test_canonical_validator_accepts_actual_actor_matching_wire():
    binding(["actor","monitor"])

def test_canonical_validator_still_rejects_bad_wire():
    with pytest.raises(ValueError): binding(["actor"],{**WIRE,"unit":"V"})

def test_canonical_validator_still_rejects_incompatible_second_actor():
    second=deepcopy(COMMANDS[1]["definition"]);second["unit"]="V"
    commands=[COMMANDS[0],{"device_id":"actor2","definition":second}]
    item={"id":"m","producer_device_id":"producer","consumer_device_ids":["actor","actor2"],"role":"COMMAND","encoding":WIRE}
    with pytest.raises(ValueError): validate_reference_communication_binding(item,{v["id"]:v for v in DEVICES},[],commands,CATALOG)
