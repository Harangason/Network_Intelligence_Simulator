import test from 'node:test';
import assert from 'node:assert/strict';
import { invalidateRestoredReferenceFailure, referenceInputSignature, referenceSignatureMatches, referenceFailureForHydratedInput, restoreReferenceDesignMode } from './reference-signature.ts';
import { stateSignature } from './wizard-intake-client.ts';

// Synthetic fixture, no user source or production/API action.
const data=()=>({project:'p-1',mode:'full',originalSource:'Original source: {"b":1,"a":2}\n- Dokument-Geräte: literal user text',
 equipment:{source_sha256:'abc',facts:[{id:'f1',details:{b:2,a:1}}],devices:[{name:'sensor',quantity:2}],function_assignments:{f1:'controller'}},
 parts:['notes',[{name:'ref',content:'reference',source:'reference'}],'clarification',false,{source:'s',values:{SENSOR:'2'}},{source:'s',values:{i2c:'1'}},'general',['i2c','gpio'],'custom']});
const reordered=(x)=>{const y=structuredClone(x);y.equipment={function_assignments:{f1:'controller'},devices:[{quantity:2,name:'sensor'}],facts:[{details:{a:1,b:2},id:'f1'}],source_sha256:'abc'};return y};
const legacy=x=>JSON.stringify([x.originalSource+'\n- Dokument-Geräte: '+JSON.stringify(x.equipment),...x.parts]);
const bound=x=>({project:x.project,mode:x.mode});

test('RED: previous raw-string signature changes on semantically equal JSONB key order',()=>{
 const a=data(),b=reordered(a); assert.notEqual(legacy(a),legacy(b));assert.equal(stateSignature(a.equipment),stateSignature(b.equipment));
});
test('GREEN: versioned and exact-prefix legacy signatures survive reordered nested equipment and other objects',()=>{
 const a=data(),b=reordered(a),v2=referenceInputSignature(a),old=legacy(a);
 assert.equal(referenceInputSignature(b),v2);assert.ok(referenceSignatureMatches(v2,b,bound(a)));assert.ok(referenceSignatureMatches(old,b,bound(a)));
});
test('stored failure and reviewed plan both retain matching identity after hydration',()=>{
 const a=data(),b=reordered(a),s=legacy(a),saved={referenceSignature:s,referenceError:'saved failure',...bound(a)};
 assert.deepEqual(referenceFailureForHydratedInput(false,saved,b),{consume:false,error:''});
 assert.deepEqual(referenceFailureForHydratedInput(true,saved,b),{consume:true,error:'saved failure'});
 assert.ok(referenceSignatureMatches(s,b,bound(a))); // Same predicate for the persisted referenceDesign and attempt guard.
});
for(const [name,change] of [
 ['literal original source',x=>x.originalSource=x.originalSource.replace('{"b":1,"a":2}','{"a":2,"b":1}')],
 ['source punctuation',x=>x.originalSource+='!'], ['source metadata',x=>x.equipment.source_sha256='def'],
 ['count',x=>x.equipment.devices[0].quantity=3],['function',x=>x.equipment.function_assignments.f1='other'],
 ['port/edit',x=>x.parts[5].values.i2c='2'], ['notes',x=>x.parts[0]='changed'],
 ['reference file',x=>x.parts[1][0].content='changed'],['reference file order',x=>{x.parts[1].push({name:'b',content:'b'});x.parts[1].reverse()}],
 ['industry',x=>x.parts[6]='different'], ['technologies order',x=>x.parts[7].reverse()],
 ['reference mode',x=>x.parts[3]=true],['wizard mode',x=>x.mode='can'],['project',x=>x.project='p-2'],
 ['missing metadata',x=>x.equipment=null],
]) test('explicit change invalidates '+name,()=>{
 const a=data(),b=structuredClone(a),old=legacy(a),fresh=referenceInputSignature(a);change(b);
 assert.notEqual(referenceInputSignature(b),fresh);assert.equal(referenceSignatureMatches(old,b,bound(a)),false);assert.equal(referenceSignatureMatches(fresh,b,bound(a)),false);
 assert.equal(referenceFailureForHydratedInput(true,{referenceSignature:old,referenceError:'old',...bound(a)},b).error,'');
});
test('arrays retain order, including metadata arrays',()=>{
 const a=data();a.equipment.facts.push({id:'f2'});const b=structuredClone(a);b.equipment.facts.reverse();
 assert.notEqual(referenceInputSignature(a),referenceInputSignature(b));assert.equal(referenceSignatureMatches(legacy(a),b,bound(a)),false);
});
test('malformed and forged legacy metadata fail closed',()=>{
 const a=data(),parts=a.parts;const prefix=a.originalSource+'\n- Dokument-Geräte: ';
 for (const src of [prefix+'{',prefix+JSON.stringify(a.equipment)+' trailing',prefix+'{"source_sha256":"x","source_sha256":"abc"}',
  a.originalSource+'\n- Other: '+JSON.stringify(a.equipment),'other'+prefix+JSON.stringify(a.equipment),prefix+'null']) {
  assert.equal(referenceSignatureMatches(JSON.stringify([src,...parts]),a,bound(a)),false);
 }
 assert.equal(referenceSignatureMatches('invalid json',a,bound(a)),false);
 assert.equal(referenceSignatureMatches(JSON.stringify([prefix+JSON.stringify(a.equipment),...parts.slice(1)]),a,bound(a)),false);
});
test('legacy binding requires explicit same server-owned project and wizard mode',()=>{
 const a=data();assert.equal(referenceSignatureMatches(legacy(a),a,{project:'foreign',mode:a.mode}),false);
 assert.equal(referenceSignatureMatches(legacy(a),a,{project:a.project,mode:'can'}),false);
});


test('ready transient nonmatch does not consume failure; matching render restores it',()=>{
 const a=data(),temporary=structuredClone(a);temporary.equipment=null;
 const saved={referenceSignature:legacy(a),referenceError:'original error',...bound(a)};
 assert.deepEqual(referenceFailureForHydratedInput(true,saved,temporary),{consume:false,error:''});
 assert.equal(saved.referenceError,'original error');
 assert.deepEqual(referenceFailureForHydratedInput(true,saved,reordered(a)),{consume:true,error:'original error'});
});
test('hydrated explicit foreign wizard mode remains foreign; legacy missing mode binds current mode',()=>{
 const a=data(),signature=legacy(a);
 const legacyRecord=restoreReferenceDesignMode({signature,project:a.project,record:{}},a.mode);
 const foreignRecord=restoreReferenceDesignMode({signature,project:a.project,mode:'can',record:{}},a.mode);
 assert.equal(legacyRecord.mode,'full');assert.equal(foreignRecord.mode,'can');
 assert.equal(referenceSignatureMatches(signature,a,legacyRecord),true);
 assert.equal(referenceSignatureMatches(signature,a,foreignRecord),false);
});
test('V2 key reorder remains semantically valid with strict shape and literal identity',()=>{
 const a=data();const stored=JSON.parse(referenceInputSignature(a));stored[4]=reordered(a).equipment;
 stored[5][4]={values:{SENSOR:'2'},source:'s'};const reorderedSignature=JSON.stringify(stored);
 assert.notEqual(reorderedSignature,referenceInputSignature(a));assert.equal(referenceSignatureMatches(reorderedSignature,a,bound(a)),true);
 for(const bad of [[...stored,'extra'],['nis-reference-signature-v3',...stored.slice(1)],stored.slice(0,5)])
  assert.equal(referenceSignatureMatches(JSON.stringify(bad),a,bound(a)),false);
 const mutated=structuredClone(stored);mutated[3]=a.originalSource+'!';assert.equal(referenceSignatureMatches(JSON.stringify(mutated),a,bound(a)),false);
});
test('legacy and V2 non-finite number representations cannot alias null',()=>{
 const a=data();a.parts[7]=null;
 const old=legacy(a).replace(',null,"custom"]',',1e400,"custom"]');
 const v2=referenceInputSignature(a).replace(',null,"custom"]',',1e400,"custom"]');
 assert.ok(old.includes('1e400')&&v2.includes('1e400'));
 assert.equal(referenceSignatureMatches(old,a,bound(a)),false);assert.equal(referenceSignatureMatches(v2,a,bound(a)),false);
});

test('literal legacy source equal to the version marker stays literal',()=>{
 const a=data();a.originalSource='nis-reference-signature-v2';a.equipment=null;
 const old=JSON.stringify([a.originalSource,...a.parts]);
 assert.equal(referenceSignatureMatches(old,a,bound(a)),true);
});

test('new reference action invalidates only restored reference failure',()=>{
 const saved={referenceError:'old reference',referenceSignature:'old',documentError:'preserve document error'};
 invalidateRestoredReferenceFailure(saved); assert.deepEqual(saved,{referenceError:'',referenceSignature:'',documentError:'preserve document error'});
 invalidateRestoredReferenceFailure(null);
});
