"""Pure isolated Python schema/DTO checks; application model imports only, no DB/model calls."""
import copy, unittest
from jsonschema import Draft202012Validator
from backend.nis.agent.orchestration import local_reasoner as reasoner
from backend.nis.agent.orchestration.project_intake import ReferenceDesignProposal
ns = {name: getattr(reasoner, name) for name in (
    '_reference_schema_for_stage', '_reference_decode_port_group_choices')}

def group(n=1):return {'technology':'i2c','role':'LOCAL','network_scope':'bus','parameters':{},'rationale':'reviewable source choice','field_references':{},'count':n}
def record(c):return {'connections':c,'rationale':'reviewable reason'}
class DTOTests(unittest.TestCase):
 def test_private_wire_and_actual_public_dto_equivalence(self):
  prepared={'catalog':{'measurements':[],'technology_ids':['i2c']},'facts':{},'reference_sources':{}}
  public=ReferenceDesignProposal.model_json_schema()
  schema=ns['_reference_schema_for_stage'](prepared,{'ports'},port_groups=True,device_ids=('sensor','actuator'))
  Draft202012Validator.check_schema(schema)
  value={'port_groups_by_device':{'sensor':record([group(2)]),'actuator':record(None)}}
  self.assertTrue(Draft202012Validator(schema).is_valid(value),list(Draft202012Validator(schema).iter_errors(value)))
  wrong={**value,'unresolved':[{'code':'LATER_STAGE','target_ref':'later','message':'Not selected.'}]}
  self.assertFalse(Draft202012Validator(schema).is_valid(wrong))
  self.assertNotIn('port_plan_complete',schema['properties'])
  value['port_groups_by_device']['actuator']=record([group()])
  self.assertTrue(Draft202012Validator(schema).is_valid(value))
  result=ns['_reference_decode_port_group_choices']([],value['port_groups_by_device'],('sensor','actuator'))
  parsed=ReferenceDesignProposal.model_validate({'ports':result})
  self.assertEqual(len(parsed.ports),3);self.assertEqual(ReferenceDesignProposal.model_json_schema(),public)
  self.assertEqual([x.device_id for x in parsed.ports],['sensor','sensor','actuator'])
 def test_explicit_unresolved_reason_does_not_create_public_records(self):
  old=[{'id':'existing','device_id':'sensor'}];before=copy.deepcopy(old)
  with self.assertRaisesRegex(ValueError,'sensor'):
   ns['_reference_decode_port_group_choices'](old,{'sensor':record(None)},('sensor',))
  self.assertEqual(old,before)
if __name__=='__main__':unittest.main()



class ActualSelectionBoundaryTests(unittest.TestCase):
    def test_missing_foreign_extra_and_duplicate_selected_participants_are_rejected(self):
        decode = reasoner._reference_decode_port_group_choices
        cases = [({}, ('sensor',)),
                 ({'foreign': record([group()])}, ('sensor',)),
                 ({'sensor': record([group()]), 'foreign': record([group()])}, ('sensor',)),
                 ({'sensor': record([group()])}, ('sensor', 'sensor'))]
        for choices, selected in cases:
            with self.subTest(selected=selected, keys=list(choices)):
                with self.assertRaises(ValueError): decode([], choices, selected)

    def test_open_decision_requires_nonempty_bounded_reason_and_never_mutates_ports(self):
        existing = [{'id': 'held', 'device_id': 'held-device'}]
        before = copy.deepcopy(existing)
        for value in ({'connections': None}, record(None) | {'rationale': ''},
                      record(None) | {'rationale': '   '}, record(None) | {'rationale': 'x' * 241},
                      record([]), record({}), record('invalid')):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    reasoner._reference_decode_port_group_choices(existing, {'sensor': value}, ('sensor',))
                self.assertEqual(existing, before)

    def test_genuine_open_choice_remains_representable_without_global_findings(self):
        prepared = {'catalog': {'measurements': [], 'technology_ids': ['i2c']}, 'facts': {}, 'reference_sources': {}}
        schema = reasoner._reference_schema_for_stage(prepared, {'ports'}, port_groups=True, device_ids=('sensor',))
        value = {'port_groups_by_device': {'sensor': record(None)}}
        self.assertTrue(Draft202012Validator(schema).is_valid(value))
        with self.assertRaisesRegex(ValueError, 'sensor'):
            reasoner._reference_decode_port_group_choices([], value['port_groups_by_device'], ('sensor',))
        for target in ('sensor', 'foreign'):
            illegal = copy.deepcopy(value)
            illegal['unresolved'] = [{'code': 'SOURCE_QUESTION', 'target_ref': target, 'message': 'Question'}]
            self.assertFalse(Draft202012Validator(schema).is_valid(illegal))


class ExactSelectionDiagnosticTests(unittest.TestCase):
    def test_foreign_keys_remain_distinct_from_missing_selected_keys(self):
        decode = reasoner._reference_decode_port_group_choices
        original = [{'id': 'held', 'device_id': 'held-device'}]
        before = copy.deepcopy(original)
        for choices in ({'foreign': record([group()])},
                        {'sensor': record([group()]), 'foreign': record([group()])}):
            with self.subTest(keys=list(choices)):
                with self.assertRaisesRegex(ValueError, 'nicht ausgew'):
                    decode(original, choices, ('sensor',))
                self.assertEqual(original, before)
        with self.assertRaisesRegex(ValueError, 'genau einmal'):
            decode(original, {}, ('sensor',))
        self.assertEqual(original, before)
