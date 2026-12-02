import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { emptyValueOriginDraft, valueOriginBinding, changeValueOriginChoice, valueOriginReviewCanSubmit,
 valueOriginAcceptance, legacyValueOriginReviewRequired, restoreValueOriginDraft } from './reference-value-origin-review.ts';
const digest=async value=>createHash('sha256').update(value,'utf8').digest('hex');
function record(){return {schema_version:1,project_id:'project-A',design_id:'design-A',revision:1,source_sha256:'a'.repeat(64),request_sha256:'b'.repeat(64),status:'REVIEW_REQUIRED',canonical_writes:false,proposal:{devices:[{id:'sensor',name:'Sensor'}],ports:[],measurements:[{device_id:'sensor',measurement_id:'temperature'}],communication:[{id:'c',producer_device_id:'sensor',source_port_id:'p',role:'FEEDBACK',signal_name:'Value',encoding:{unit:'%'}}],unresolved:[{code:'REFERENCE_VALUE_ORIGIN_UNKNOWN',target_ref:'c',message:'Herkunft offen'}]}};}
test('missing origin stays blocked and unrelated findings cannot be cleared by a row decision',()=>{
 const r=record();assert.equal(valueOriginReviewCanSubmit(r,emptyValueOriginDraft()),false);
 const d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'PRIMARY_MEASUREMENT'});
 assert.equal(valueOriginReviewCanSubmit(r,d),true);
 r.proposal.unresolved.push({code:'OTHER_REQUIRED_GATE',target_ref:'c',message:'Andere Pflicht'});
 assert.equal(valueOriginReviewCanSubmit(r,d),false);
});
test('review choices never cross project, source, revision, request or changed wire',()=>{
 const r=record(),d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'PRIMARY_MEASUREMENT'});
 for(const key of ['project_id','design_id','source_sha256','request_sha256']){const other=structuredClone(r);other[key]+='-changed';assert.equal(valueOriginReviewCanSubmit(other,d),false);}
 const newer=structuredClone(r);newer.revision++;assert.equal(valueOriginReviewCanSubmit(newer,d),false);
 const changed=structuredClone(r);changed.proposal.communication[0].encoding.unit='degC';assert.equal(valueOriginReviewCanSubmit(changed,d),false);
 assert.throws(()=>changeValueOriginChoice(r,d,'foreign',{action:'DISCARD'}));
});
test('additional source is exact typed operator text with stable repeat identity and no model autofill',async()=>{
 const r=record();r.proposal.communication[0].rationale='MODEL TEXT IS NOT A SOURCE';
 let d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'CONFIRM_ADDITIONAL'});
 await assert.rejects(valueOriginAcceptance(r,d,digest));
 const text='Expliziter zusätzlicher Diagnosekanal: 0–100 %.\r\nQuelle: Nutzerklärung.';
 d=changeValueOriginChoice(r,d,'c',{sourceText:text,sourceName:'Bestätigte Zusatzangabe'});
 const first=await valueOriginAcceptance(r,d,digest),repeat=await valueOriginAcceptance(r,d,digest);
 assert.deepEqual(first,repeat);assert.equal(first.value_origin_sources[0].text,text);
 assert.equal(first.value_origin_sources[0].source_sha256,await digest(text));
 assert.equal(first.value_origin_decisions[0].source_quote,text);
 assert.equal(first.value_origin_sources[0].role,'USER_CLARIFICATION');
 assert.deepEqual(first.value_origin_sources[0].allowed_fields,['communication']);
 assert.equal(JSON.stringify(first).includes('MODEL TEXT'),false);
});
test('pending review survives serialize/reload and never accepts implicitly',async()=>{
 const r=record();const d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'DISCARD'});
 const restored=JSON.parse(JSON.stringify(d));assert.equal(restored.binding,valueOriginBinding(r));
 assert.deepEqual(await valueOriginAcceptance(r,restored,digest),{value_origin_decisions:[{communication_id:'c',action:'DISCARD'}],value_origin_sources:[]});
 assert.equal(r.status,'REVIEW_REQUIRED');assert.equal(r.proposal.communication.length,1);
});
test('legacy accepted reference requires explicit origin review but a current receipt stays accepted',()=>{
 const r=record();r.status='ACCEPTED';assert.equal(legacyValueOriginReviewRequired(r),true);
 r.value_origin_review={binding:{}};assert.equal(legacyValueOriginReviewRequired(r),false);
});
test('malformed persisted decisions remain blocked and require a new explicit choice',async()=>{
 const r=record();
 for(const raw of [42,[],{}, {binding:'a',choices:{c:{action:'CONFIRM_ADDITIONAL',sourceText:42,sourceName:''}}}, {binding:'a',choices:{c:{action:'UNKNOWN',sourceText:'x',sourceName:''}}}]){
  const restored=restoreValueOriginDraft(raw);assert.equal(restored.invalid,true);
  assert.equal(valueOriginReviewCanSubmit(r,restored),false);await assert.rejects(valueOriginAcceptance(r,restored,digest));
  const corrected=changeValueOriginChoice(r,restored,'c',{action:'PRIMARY_MEASUREMENT'});
  assert.equal(valueOriginReviewCanSubmit(r,corrected),true);
 }
 const valid=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'DISCARD'});
 assert.deepEqual(restoreValueOriginDraft(JSON.parse(JSON.stringify(valid))),valid);
});
test('consumer, timing, measurement and unresolved changes invalidate pending decisions',()=>{
 const r=record(),d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'PRIMARY_MEASUREMENT'});
 for(const modify of [x=>x.proposal.communication[0].consumer_device_ids=['foreign'],x=>x.proposal.communication[0].period_ms=200,x=>x.proposal.measurements[0].measurement_id='humidity',x=>x.proposal.unresolved=[]]){
  const changed=structuredClone(r);modify(changed);assert.equal(valueOriginReviewCanSubmit(changed,d),false);
 }
});
test('JSONB object-key reordering preserves pending choices while literal and array changes do not',()=>{
 const r=record(),d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'PRIMARY_MEASUREMENT'});
 const reorder=x=>Array.isArray(x)?x.map(reorder):x&&typeof x==='object'?Object.fromEntries(Object.entries(x).reverse().map(([k,v])=>[k,reorder(v)])):x;
 const restored=reorder(r);assert.equal(valueOriginBinding(restored),d.binding);assert.equal(valueOriginReviewCanSubmit(restored,d),true);
 restored.proposal.communication[0].rationale='Literal source changed';assert.equal(valueOriginReviewCanSubmit(restored,d),false);
});
test('legacy drafts without new findings still require each missing origin to be reviewed',()=>{
 const r=record();r.status='ACCEPTED';r.proposal.unresolved=[];
 assert.equal(valueOriginReviewCanSubmit(r,emptyValueOriginDraft()),false);
 const d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'PRIMARY_MEASUREMENT'});
 assert.equal(valueOriginReviewCanSubmit(r,d),true);
 r.value_origin_review_error='Source catalog unavailable';assert.equal(valueOriginReviewCanSubmit(r,d),false);
});
test('only the matching explicit primary choice can submit a missing primary for server validation',()=>{
 const r=record();r.proposal.unresolved.push({code:'REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED',target_ref:'sensor',message:'Primary source missing'});
 const d=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'PRIMARY_MEASUREMENT'});
 assert.equal(valueOriginReviewCanSubmit(r,d),true);
 const status=changeValueOriginChoice(r,emptyValueOriginDraft(),'c',{action:'CONFIRM_ADDITIONAL',sourceText:'Separate status'});
 assert.equal(valueOriginReviewCanSubmit(r,status),false);
 r.proposal.unresolved.push({code:'REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED',target_ref:'another-sensor',message:'Another primary missing'});
 assert.equal(valueOriginReviewCanSubmit(r,d),false);
});
