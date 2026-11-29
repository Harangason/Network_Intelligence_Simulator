"""Pure candidate helper/schema tests; no DB, HTTP, browser or inference."""
from copy import deepcopy
import unittest
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration.project_intake import ReferenceDesignProposal

from backend.nis.agent.orchestration import local_reasoner as mod

def device(i,kind,fact,owner=None):
 return {'id':i,'name':i,'kind':kind,'quantity':1,'source_fact_ids':[fact], 'source_member_bindings':{},
         'owner_device_id':owner,'rationale':'original evidence','field_references':{},'context_kind':None,'contained_device_ids':[],'purpose':None}
def choice(decision='ASSIGNED',owner='controller',refs=None):
 return {'owner_device_id':owner,'rationale':'explicit source-based review choice','field_references':refs or {}}
class OwnerTests(unittest.TestCase):
 def setUp(self):
  self.prepared={'facts':{'f_s':{'source_context':['System A']},'f_a':{'source_context':['System A']},'f_c':{'source_context':['System A']},'f_x':{'source_context':['System B']}},
   'reference_sources':{'ok':{'allowed_fields':['function_hosts']},'bad':{'allowed_fields':['ports']}},'catalog':{'name_aliases':{},'confirmed_owners':{}}}
  self.devices=[device('sensor','SENSOR','f_s'),device('actuator','ACTUATOR','f_a'),device('controller','CONTROLLER','f_c')]
 def test_existing_sensor_before_later_controller_and_immutable_fields(self):
  old=deepcopy(self.devices); values={'sensor':choice(refs={'function_hosts':['ok']})}
  result, findings=mod._reference_apply_owner_decisions(self.devices,['sensor'],values,self.prepared)
  self.assertEqual(findings,[]);self.assertEqual(self.devices,old);self.assertEqual(result[0]['owner_device_id'],'controller')
  for key in old[0]:
   if key not in {'owner_device_id','rationale','field_references'}:self.assertEqual(result[0][key],old[0][key])
  self.assertTrue(result[0]['rationale'].startswith(old[0]['rationale']));self.assertEqual(result[0]['field_references'],{'function_hosts':['ok']})
  ReferenceDesignProposal.model_validate({'devices':result})
 def test_unresolved_is_explicit_and_preserves_original(self):
  out,findings=mod._reference_apply_owner_decisions(self.devices,['sensor'],{'sensor':choice('UNRESOLVED',None)},self.prepared)
  self.assertEqual(out,self.devices);self.assertEqual(findings[0]['target_ref'],'sensor');self.assertEqual(findings[0]['code'],'REFERENCE_OWNER_UNRESOLVED')
 def test_missing_foreign_noncontroller_wrong_profile_and_wrong_refs(self):
  for choices in [{},{'foreign':choice()},{'sensor':choice(owner='actuator')},{'sensor':choice(owner='missing')},{'sensor':choice(refs={'function_hosts':['bad']})},{'sensor':{**choice(owner=None),'decision':'GLOBAL'}}]:
   with self.subTest(choices=choices),self.assertRaises(ValueError):mod._reference_apply_owner_decisions(self.devices,['sensor'],choices,self.prepared)
  rows=self.devices+[device('other','CONTROLLER','f_x')]
  with self.assertRaises(ValueError):mod._reference_apply_owner_decisions(rows,['sensor'],{'sensor':choice(owner='other')},self.prepared)
 def test_existing_and_protected_owners_never_overwritten(self):
  rows=deepcopy(self.devices);rows[0]['owner_device_id']='controller'
  with self.assertRaises(ValueError):mod._reference_apply_owner_decisions(rows,['sensor'],{'sensor':choice()},self.prepared)
  p=deepcopy(self.prepared);p['catalog']['confirmed_owners']={'sensor':'different'}
  with self.assertRaises(ValueError):mod._reference_apply_owner_decisions(self.devices,['sensor'],{'sensor':choice()},p)
  with self.assertRaises(ValueError):mod._reference_apply_owner_decisions(self.devices,['sensor'],{'sensor':choice('UNRESOLVED',None)},p)
  self.assertEqual(rows[0]['owner_device_id'],'controller')
 def test_no_controller_offered_but_unresolved_available(self):
  schema=mod._reference_owner_schema(self.prepared,self.devices[:2],['sensor']);validator=Draft202012Validator(schema)
  self.assertTrue(validator.is_valid({'sensor':choice('UNRESOLVED',None)}))
  self.assertFalse(validator.is_valid({'sensor':choice()}))
 def test_private_schema_restricts_ids_and_public_model_unchanged(self):
  schema=mod._reference_owner_schema(self.prepared,self.devices,['sensor']);v=Draft202012Validator(schema);Draft202012Validator.check_schema(schema)
  self.assertTrue(v.is_valid({'sensor':choice()}));self.assertFalse(v.is_valid({'sensor':choice(owner='actuator')}));self.assertFalse(v.is_valid({'sensor':choice(),'extra':choice()}))
  self.assertNotIn('owner_decision',ReferenceDesignProposal.model_json_schema()['$defs']['ReferenceDevice']['properties'])
 def test_full_private_schema_and_stage_order_preserve_public_contract(self):
  prepared=deepcopy(self.prepared)
  for f in prepared['facts'].values(): f['kind']='INSTANCE'
  prepared['catalog'].update(measurements=[],technology_ids=[])
  schema=mod._reference_schema_for_stage(prepared,set(),owner_ids=('sensor',),existing_devices=self.devices)
  Draft202012Validator.check_schema(schema)
  self.assertIn('owner_decisions',schema['required']);self.assertEqual(schema['properties']['devices']['maxItems'],0)
  self.assertTrue(Draft202012Validator(schema).is_valid({'owner_decisions':{'sensor':choice()}}))
 def test_four_open_devices_are_assigned_without_changing_identity(self):
  rows=[device('sensor-1','SENSOR','f_s'),device('sensor-2','SENSOR','f_s'),
        device('actuator-1','ACTUATOR','f_a'),device('actuator-2','ACTUATOR','f_a'),
        device('controller','CONTROLLER','f_c')]
  before=deepcopy(rows)
  targets=[row['id'] for row in rows if row['kind'] in {'SENSOR','ACTUATOR'}]
  result,findings=mod._reference_apply_owner_decisions(rows,targets,{key:choice() for key in targets},self.prepared)
  self.assertEqual(findings,[]);self.assertEqual(rows,before)
  self.assertTrue(all(row['owner_device_id']=='controller' for row in result if row['id'] in targets))
  self.assertEqual([(row['id'],row['name'],row['kind'],row['quantity']) for row in result],
                   [(row['id'],row['name'],row['kind'],row['quantity']) for row in before])
 def test_empty_wrong_choice_duplicate_and_controllers_as_targets(self):
  for selected,choices in [([],{}),(['sensor','sensor'],{'sensor':choice()}),(['controller'],{'controller':choice()}),(['sensor'],{'sensor':choice(owner=None,refs={'function_hosts':['ok']})})]:
   with self.subTest(selected=selected),self.assertRaises(ValueError):mod._reference_apply_owner_decisions(self.devices,selected,choices,self.prepared)
if __name__=='__main__':unittest.main()
