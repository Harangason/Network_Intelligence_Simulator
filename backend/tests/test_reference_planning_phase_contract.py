import ast
import inspect
import textwrap
import copy
import unittest
from pathlib import Path

from backend.nis.agent.orchestration.local_reasoner import _reference_planning_phase_contract as contract, _reference_context_messages, LocalEngineeringReasoner
from backend.tests.test_reference_reasoner import effective_reference_context
import json

class PhaseContractTests(unittest.TestCase):
    def test_mode_and_scope_are_exact_and_lists_copied(self):
        ids = ["sensor-a", "sensor-b"]
        facts = ["fact-1"]
        result = contract("EXAMPLE_PROJECT", "ports", {"ports", "unresolved"}, device_ids=ids, function_ids=facts)
        self.assertEqual(result["mode"], "EXAMPLE_PROJECT")
        self.assertEqual(result["stage"], "ports")
        self.assertEqual(result["output_fields"], ["ports", "unresolved"])
        self.assertEqual(result["selected_ids"]["device"], ids)
        ids.append("later"); facts.clear()
        self.assertEqual(result["selected_ids"]["device"], ["sensor-a", "sensor-b"])
        self.assertEqual(result["selected_ids"]["function_fact"], ["fact-1"])
        self.assertNotIn("recipient", result["selected_ids"])
        self.assertNotIn("port_values", result)
    def test_real_mode_and_unknown_rejection(self):
        self.assertEqual(contract("REAL_PROJECT", "ports", {"ports"})["mode"], "REAL_PROJECT")
        for mode in (None, "example_project", "UNKNOWN"):
            with self.assertRaises(ValueError): contract(mode, "ports", {"ports"})
    def test_inventory_derivation_and_other_scopes_preserve_selection(self):
        target = {'fact_id': 'f1', 'member': 'm1', 'names': ['a', 'b'], 'minimum_rows': 2, 'max_rows': 2}
        findings = [{'id': str(i)} for i in range(15)]
        original = copy.deepcopy((target, findings))
        inv = contract('REAL_PROJECT', 'inventory', {'devices'}, inventory_target=target)
        self.assertEqual(inv['selected_ids']['inventory'], {'fact_id':'f1', 'member':'m1', 'names':['a','b']})
        target['names'].append('c')
        self.assertEqual(inv['selected_ids']['inventory']['names'], ['a','b'])
        target = original[0]
        self.assertEqual(findings, original[1])
        deriv = contract('EXAMPLE_PROJECT', 'derive', {'devices'}, derivation_fact_ids=['f1','f2'])
        self.assertEqual(deriv['selected_ids']['derivation_fact'], ['f1','f2'])
        self.assertIsNone(deriv['selected_ids']['inventory'])
        cases = [('function_fact','function_ids'),('owner_device','owner_ids'),('port','port_ids'),('device','device_ids'),('producer','producer_ids')]
        for key,arg in cases:
            with self.subTest(key=key):
                got = contract('REAL_PROJECT', key, {'unresolved'}, **{arg:['x','y']})
                self.assertEqual(got['selected_ids'][key], ['x','y'])
                self.assertNotIn('port_values', got)
                self.assertEqual(findings, original[1])


    def test_actual_mode_system_allows_reviewable_assumptions_and_preserves_gates(self):
        tree = ast.parse(textwrap.dedent(inspect.getsource(LocalEngineeringReasoner.plan_reference_design)))
        def expression(name):
            rows = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
            self.assertEqual(len(rows), 1, name)
            return compile(ast.Expression(rows[0].value), '<actual-mode-system>', 'eval')
        expressions = {name: expression(name) for name in ('planner_scope', 'mode_policy', 'system')}
        for mode in ('REAL_PROJECT', 'EXAMPLE_PROJECT'):
            with self.subTest(mode=mode):
                scope = {'prepared': {'request': {'mode': mode}}, 'FUNCTIONAL_DEVICE_DESIGN_RULES': '', 'SPATIAL_DESIGN_RULES': ''}
                for name in ('planner_scope', 'mode_policy', 'system'):
                    scope[name] = eval(expressions[name], scope)
                system = scope['system']
                self.assertIn('REFERENCE_ASSUMPTION zulässig', system)
                self.assertIn('keine Originalbelege oder bestätigten Hardware-, Timing- oder Sicherheitsnachweise', system)
                self.assertIn('EVIDENCE- und REFERENCE-Felder einschließlich *_confirmed-Nachweisen niemals als Annahme', system)
                self.assertIn('planning_phase_contract bindet', system)
                if mode == 'REAL_PROJECT':
                    self.assertIn('ohne Beispielvorlage oder Referenz-Checkbox', system)
                    self.assertIn('Unavailable-Gates bleiben unverändert', system)
                else:
                    self.assertIn('aus Quellwörtern niemals einen Moduswechsel', system)

    def test_real_wire_full_and_stale_delta_preserve_scope_source_findings(self):
        current = {'planning_stage': 'ports', 'instruction': 'read only',
            'output_fields_for_this_stage':['ports'], 'device_ids_for_this_stage':['d1'],
            'port_ids_for_this_stage':[], 'function_fact_ids_for_this_stage':[],
            'producer_device_ids_for_this_stage':[], 'owner_device_ids_for_this_stage':[],
            'original_source':'original source', 'original_facts':{'f1':{'kind':'INSTANCE'}},
            'current_candidate':{'devices':[{'id':'d1'}], 'unresolved':[{'code':str(i)} for i in range(15)]},
            'planning_phase_contract':contract('EXAMPLE_PROJECT','ports',{'ports'},device_ids=['d1'])}
        stale = copy.deepcopy(current)
        stale['planning_stage'] = 'earlier'
        stale['planning_phase_contract'] = contract('EXAMPLE_PROJECT','earlier',{'ports'})
        initial,_,_ = _reference_context_messages([],None,stale,'unit',131072)
        history = initial + [{'role':'assistant','content':'{}'}]
        frames,_,rebased = _reference_context_messages(history,stale,current,'unit',131072,anchor=(initial,stale))
        self.assertFalse(rebased)
        self.assertEqual(effective_reference_context(frames),current)
        self.assertEqual(json.loads(frames[-1]['content'])['nis_current_selection']['planning_phase_contract'], current['planning_phase_contract'])
        full,_,_ = _reference_context_messages([],None,current,'unit',131072)
        self.assertEqual(effective_reference_context(full), current)

if __name__ == "__main__": unittest.main(verbosity=2)
