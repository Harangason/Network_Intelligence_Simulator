import test from 'node:test';
import assert from 'node:assert/strict';
import * as lib from './document-clarification.ts';
import { extractEngineeringTargetCounts } from './engineering-specification.ts';

const facts=[2,3].map(quantity=>({kind:'INSTANCE',role:'SENSOR',quantity,name:'Sensoren'+quantity,source_quote:quantity+' Sensoren',source_context:[]}));
const ids=facts.map(lib.documentFactIdentity);
const question={id:'Q1',role:'sensors',kind:'QUANTITY_CONFLICT',evidence_ids:['E2','E3'],members:[],
 evidence:facts.map((fact,i)=>({id:i?'E3':'E2',quantity:fact.quantity,source_quote:fact.source_quote,source_context:[],basis:'EXPLICIT_QUANTITY',fact_ids:[ids[i]]})),
 choices:[2,3].map((quantity,i)=>({id:'E'+quantity,quantity,basis:'EXPLICIT_QUANTITY',fact_ids:[ids[i]],superseded_fact_ids:[ids[1-i]]}))};
const source='2 Sensoren\n3 Sensoren';
const proposal={source_sha256:'a'.repeat(64),source_name:'Quelle',source_chars:source.length,quantity_analysis:{parser_version:'inventory-source-v1',source_sha256:'a'.repeat(64),questions:[question],roles:{}},interpretation:{components:facts,technologies:[],summary:'',proposed_task:'',assumptions:[],open_questions:[]}};
const values={'quantity-selected:Q1':'E2','quantity-confirm:Q1':'confirmed'};
test('unanswered and implicit overrides fail closed',()=>{
 assert.throws(()=>lib.reviewDocumentEquipment(source,proposal,{},false,{}, {},'project'),/ausdrücklich/);
 assert.throws(()=>lib.reviewDocumentEquipment(source,proposal,{'quantity-selected:Q1':'E2'},false,{}, {},'project'),/ausdrücklich/);
 assert.throws(()=>lib.documentQuantityReview([question],values,''),/Projekt/);
});
let reviewed;
test('explicit review preserves raw facts and filters only superseded inventory',()=>{
 reviewed=lib.reviewDocumentEquipment(source,proposal,values,false,{}, {},'project');
 assert.equal(reviewed.facts.length,2);assert.equal(reviewed.devices.length,1);assert.equal(reviewed.devices[0].quantity,2);
 assert.equal(reviewed.quantity_questions[0].evidence.length,2);assert.equal(reviewed.quantity_answers[0].override_confirmed,true);
});
test('normal prompt and reload preserve project-bound choices and original quotes',()=>{
 const prompt=source+'\n- Dokument-Geräte: '+JSON.stringify(reviewed);
 const restored=lib.readReviewedDocumentEquipment(prompt);
 assert.deepEqual(restored.quantity_answers,reviewed.quantity_answers);assert.equal(restored.project_id,'project');assert.equal(restored.facts.length,2);
 assert.throws(()=>lib.readReviewedDocumentEquipment(source+'\n- Dokument-Geräte: '+JSON.stringify({...reviewed,quantity_answers:[{...reviewed.quantity_answers[0],selected_evidence_id:'forged'}]})),/ausdrücklich/);
});
test('scope uncertainty cannot be adopted by a generic override',()=>{
 assert.throws(()=>lib.documentQuantityReview([{...question,kind:'QUANTITY_SCOPE_UNKNOWN'}],values,'project'),/Bezug/);
});
test('list selection is complete and cannot exceed its chosen total',()=>{
 const members=['A','B','C'].map(name=>({id:name,name,source_quote:name,source_context:['Sensoren'],fact_ids:[name]}));
 const q={...question,members};
 assert.throws(()=>lib.documentQuantityReview([q],values,'project'),/Listenmitglied/);
 const selected={...values,...Object.fromEntries(members.map(m=>['quantity-member:Q1:'+m.id,'include']))};
 assert.throws(()=>lib.documentQuantityReview([q],selected,'project'),/widersprechen/);
 selected['quantity-member:Q1:C']='exclude';
 const result=lib.documentQuantityReview([q],selected,'project');assert.deepEqual(result.answers[0].included_member_ids,['A','B']);assert.ok(result.excludedFactIds.has('C'));
});
test('zero is a valid explicit choice and never produces an instance',()=>{
 const q={...question,choices:[{id:'E0',quantity:0,basis:'EXPLICIT_QUANTITY',fact_ids:[],superseded_fact_ids:ids}]};
 const result=lib.reviewDocumentEquipment(source,{...proposal,quantity_analysis:{...proposal.quantity_analysis,questions:[q]}},{'quantity-selected:Q1':'E0','quantity-confirm:Q1':'confirmed'},false,{}, {},'project');
 assert.equal(result.devices.length,0);assert.equal(result.facts.length,2);
});

for (const source of ['1.5 Sensoren', '1,5 Sensoren', '-1 Sensoren', '−1 Sensoren', '1/2 Sensoren']) {
  test(`invalid numeric form remains an open count: ${source}`, () => {
    assert.equal(extractEngineeringTargetCounts(source).sensors, 0);
  });
}
test('a spaced list bullet retains its explicit integer count', () => {
  assert.equal(extractEngineeringTargetCounts('- 2 Sensoren').sensors, 2);
});
