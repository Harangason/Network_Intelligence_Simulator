"""Exercise real planner schema, decoder, source guards and checkpoint path with mocked HTTP."""
from copy import deepcopy
import asyncio,json
import httpx
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration.local_reasoner import LocalEngineeringReasoner
from backend.tests.test_reference_reasoner import reasoner_with_transport, encode_actor_command_reply


def test_actual_provider_flow_uses_reserved_ids_and_preserves_distinct_values(monkeypatch):
    reasoner,prepared,_=reasoner_with_transport(monkeypatch)
    authored_handler=reasoner.client._transport.handler
    asyncio.run(reasoner.client.aclose())
    observed=[]
    fixture_message_ids={}
    def handler(request):
        if request.url.path.endswith('/show'):return authored_handler(request)
        payload=json.loads(request.content)
        if 'communication_by_id' not in payload['format'].get('properties',{}):return authored_handler(request)
        # Obtain the unchanged authored fixture rows first; adapt only their
        # private framing, as the existing inventory/port fixture encoder does.
        old_payload=deepcopy(payload)
        old_payload['format']['properties']['communication_choices']['maxItems']=4
        response=authored_handler(httpx.Request(request.method,request.url,json=old_payload))
        body=response.json();decoded=json.loads(body['message']['content'])
        if 'communication_by_id' in decoded:
            decoded = encode_actor_command_reply(decoded, payload['format'])
            Draft202012Validator(payload['format']).validate(decoded)
            observed.append({'encoded':True})
            body['message']['content'] = json.dumps(decoded)
            return httpx.Response(200, json=body)
        rows=decoded['communication_choices']
        assert len({row['id'] for row in rows})==len(rows)
        from backend.tests.test_reference_reasoner import effective_reference_context
        ids=effective_reference_context(payload['messages'])['communication_identity_slots']
        primary={}
        for identity in ids['primary']:
            matches=[row for row in rows if row['producer_device_id']==identity and row['role']=='MEASUREMENT']
            assert len(matches)==1,'Fixture must author the required source; never fabricate it.'
            authored=matches[0];rows.remove(authored)
            fixture_message_ids[authored['id']]=ids['primary'][identity]
            primary[identity]={key:deepcopy(value) for key,value in authored.items()
                               if key not in {'id','producer_device_id','role','value_origin_ref'}}
        assert len(rows)<=len(ids['additional'])
        if ids['primary']:
            decoded['primary_measurement_slots']=primary
        decoded['communication_by_id']={}
        for row in rows:
            identity=row['id']
            if row.get('request_communication_id'):
                row['request_communication_id']=fixture_message_ids.get(row['request_communication_id'],row['request_communication_id'])
            row.setdefault('value_origin_ref',None)
            decoded['communication_by_id'][identity]={key:deepcopy(value) for key,value in row.items() if key!='id'}
        decoded['communication_choices']=[]
        decoded = encode_actor_command_reply(decoded, payload['format'])
        Draft202012Validator(payload['format']).validate(decoded)
        observed.append({'ids':deepcopy(ids),'primary':deepcopy(primary),'extras':deepcopy(rows)})
        body['message']['content']=json.dumps(decoded)
        return httpx.Response(200,json=body)
    reasoner.client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    async def run():
        try:return await reasoner.plan_reference_design(prepared)
        finally:await reasoner.client.aclose()
    result=asyncio.run(run())
    proposal=result['proposal'];rows=proposal['communication']
    assert observed and len(rows)==len({row['id'] for row in rows})
    sensors={row['id'] for row in proposal['devices'] if row['kind']=='SENSOR'}
    assert {row['producer_device_id'] for row in rows if row['role']=='MEASUREMENT'}==sensors
    assert all(row['value_origin_ref'].startswith('measurement:') for row in rows if row['role']=='MEASUREMENT')
    assert any(row['code']=='REFERENCE_VALUE_ORIGIN_UNKNOWN' for row in proposal['unresolved'])
    assert result['status']=='REVIEW_REQUIRED' and result['canonical_writes'] is False
