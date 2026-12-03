import test from 'node:test';
import assert from 'node:assert/strict';
import { documentFactIdentity, documentDeviceQuestions, reviewDocumentEquipment, readReviewedDocumentEquipment } from './document-clarification.ts';
const source='Raspberry Pi: 1\nECUs: 3\n\nECUs:\n- Drive ECU\n';
const parent={name:'ECUs: 3',kind:'INSTANCE',role:'CONTROLLER',quantity:3,source_quote:'ECUs: 3',source_context:[]};
const pi={name:'Raspberry Pi: 1',kind:'INSTANCE',role:'CONTROLLER',quantity:1,source_quote:'Raspberry Pi: 1',source_context:[]};
const child={name:'Drive ECU',kind:'CATEGORY',role:'CONTROLLER',quantity:null,source_quote:'- Drive ECU',source_context:['ECUs:']};
const group={id:'g1',source_sha256:'a'.repeat(64),parser_version:'inventory-source-v4',scope:[],family:'ecus',role:'CONTROLLER',parent_fact_id:documentFactIdentity(parent),member_fact_id:documentFactIdentity(child),parent_name:parent.name,parent_evidence_id:'e1'};
const proposal={source_name:'Quelle',source_sha256:'a'.repeat(64),source_chars:source.length,interpretation:{components:[pi,parent,child],technologies:[],summary:'x',proposed_task:'x',assumptions:[],open_questions:[]},quantity_analysis:{parser_version:'inventory-source-v4',source_sha256:'a'.repeat(64),roles:{},questions:[],coverage_groups:[group]}};
test('parent candidate requires explicit covered choice and preserves ids through envelope',()=>{
 const [q]=documentDeviceQuestions(source,proposal); assert.equal(q.coverage_group_id,'g1'); assert.deepEqual(q.covered_by,[parent.name]);
 assert.equal(reviewDocumentEquipment(source,proposal,{},false,{}, {},'project').answers.length,0); assert.throws(()=>reviewDocumentEquipment(source,proposal,{[q.id]:'covered',[`coverage-group:${q.id}`]:'stale'},false,{}, {},'project'),/erneut bestätigen/);
 const r=reviewDocumentEquipment(source,proposal,{[q.id]:'covered',[`coverage-group:${q.id}`]:q.coverage_group_id},false,{}, {},'project');
 assert.equal(r.answers[0].coverage_confirmed,true);assert.equal(r.answers[0].member_fact_id,group.member_fact_id);assert.equal(r.answers[0].parent_fact_id,group.parent_fact_id);
 const restored=readReviewedDocumentEquipment(source+'\n- Dokument-Geräte: '+JSON.stringify(r));assert.equal(restored.answers[0].coverage_group_id,'g1');
});
test('without server candidate no parent coverage is inferred',()=>{
 const q=documentDeviceQuestions(source,{...proposal,quantity_analysis:{...proposal.quantity_analysis,coverage_groups:[]}})[0];assert.equal(q.coverage_group_id,undefined);
});
