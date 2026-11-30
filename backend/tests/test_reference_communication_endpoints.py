"""Pure tests only: no SQL, HTTP, browser, model or product mutation."""
import unittest
from copy import deepcopy
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration.project_intake import ReferenceDesignProposal, validate_reference_communication_endpoints as endpoint
from backend.nis.agent.orchestration import local_reasoner as reasoner

class CandidateTests(unittest.TestCase):
 def setUp(self):
    self.devices={'sensor':{'kind':'SENSOR','owner_device_id':'controller'},'controller':{'kind':'CONTROLLER','owner_device_id':None},'other':{'kind':'CONTROLLER','owner_device_id':None}}
    self.ports={'p-s':{'device_id':'sensor'},'p-c':{'device_id':'controller'},'p-other':{'device_id':'other'}}
    self.item={'scope':'LOCAL_IO','producer_device_id':'sensor','consumer_device_ids':['controller'],'source_port_id':'p-s','consumer_port_ids':['p-c']}
 def test_valid_endpoint_and_future_request_do_not_depend_on_other_messages(self):
    endpoint({**self.item,'request_communication_id':'future-message','transmission_mode':'ON_REQUEST'},self.devices,self.ports)
 def test_wrong_owner_wrong_source_and_positional_consumer_fail(self):
    for patch in [{'source_port_id':'p-c'},{'consumer_port_ids':['p-s']},{'consumer_port_ids':[]},{'consumer_port_ids':['p-other']},{'consumer_device_ids':['other'],'consumer_port_ids':['p-other']}]:
        with self.subTest(patch=patch),self.assertRaises(ValueError): endpoint({**self.item,**patch},self.devices,self.ports)
 def test_nonlocal_uses_same_port_checks_without_local_owner_requirement(self):
    endpoint({**self.item,'scope':'DEVICE_IO','consumer_device_ids':['other'],'consumer_port_ids':['p-other']},self.devices,self.ports)
 def test_real_fan_same_source_and_consumer_port_rejected(self):
    item={'scope':'LOCAL_IO','producer_device_id':'fan','consumer_device_ids':['pi'],'source_port_id':'p','consumer_port_ids':['p']}
    devices={'fan':{'kind':'ACTUATOR','owner_device_id':'pi'},'pi':{'kind':'CONTROLLER','owner_device_id':None}}
    with self.assertRaisesRegex(ValueError,'Empfängeranschluss'): endpoint(item,devices,{'p':{'device_id':'fan'}})
 def test_page_lengths_and_complete(self):
    for n in [0,1,4]:
        page={'communication':[],'communication_choices':[{'id':str(x)} for x in range(n)],'communication_complete':True}
        self.assertTrue(reasoner._reference_expand_communication_page(page));self.assertEqual(len(page['communication']),n)
    for page in [{'communication':[],'communication_choices':[{}]*5,'communication_complete':True},
                 {'communication':[],'communication_choices':[],'communication_complete':False},
                 {'communication':[],'communication_choices':[],'communication_complete':'true'},
                 {'communication':[],'communication_choices':[]},
                 {'communication':[{}],'communication_choices':[],'communication_complete':True},
                 {'communication':[],'communication_choices':{},'communication_complete':True}]:
        with self.subTest(page=page),self.assertRaises(ValueError):reasoner._reference_expand_communication_page(page)
 def test_private_schema_bound_public_schema_unchanged(self):
    prepared={'facts':{},'catalog':{'measurements':[],'technology_ids':[]},'reference_sources':{}}
    schema=reasoner._reference_schema_for_stage(prepared,{'communication'},producer_ids=('sensor',))
    page=schema['properties']['communication_choices'];self.assertEqual(page['type'],'array');self.assertEqual(page['maxItems'],4)
    Draft202012Validator.check_schema(schema)
    validator=Draft202012Validator(schema)
    empty={'communication':[],'communication_choices':[],'communication_complete':True}
    self.assertTrue(validator.is_valid(empty))
    row={'id':'m','producer_device_id':'sensor','consumer_device_ids':['controller'],
         'source_port_id':'p-s','consumer_port_ids':['p-c'],'scope':'LOCAL_IO','signal_name':'t',
         'encoding':{'length_bits':8,'data_type':'unsigned','unit':'C','factor':1.0,
                     'min_value':0,'max_value':255,
                     'semantic':{'semantic_type':'NUMERIC','meaning':'Authored temperature'},'data':{}},
         'transmission_mode':'CYCLIC','cycle_ms':10,'rationale':'source'}
    for n in (1,4):
        value={**empty,'communication_choices':[deepcopy(row) for _ in range(n)]}
        self.assertTrue(validator.is_valid(value), list(validator.iter_errors(value)))
    self.assertFalse(validator.is_valid({**empty,'communication_choices':[row]*5}))
    self.assertEqual(ReferenceDesignProposal.model_json_schema()['properties']['communication']['maxItems'],10000)

 def test_bounded_page_preserves_authored_rows_and_rejects_wrong_endpoint(self):
    item={'scope':'LOCAL_IO','producer_device_id':'actuator','consumer_device_ids':['controller'],
          'source_port_id':'actuator-port','consumer_port_ids':['actuator-port'], 'id':'m'}
    page={'communication':[],'communication_choices':[deepcopy(item)],'communication_complete':False}
    self.assertFalse(reasoner._reference_expand_communication_page(page))
    self.assertEqual(page['communication'],[item])
    devices={'actuator':{'kind':'ACTUATOR','owner_device_id':'controller'}, 'controller':{'kind':'CONTROLLER','owner_device_id':None}}
    with self.assertRaisesRegex(ValueError,'Empfängeranschluss'):
        endpoint(item,devices,{'actuator-port':{'device_id':'actuator'}})
if __name__=='__main__':unittest.main()

