import test from 'node:test';
import assert from 'node:assert/strict';
import { getKnowledgeConcepts, getKnowledgeSources, searchKnowledge, stageKnowledgeSource, reviewKnowledgeSource } from './workflow-api.ts';

test('knowledge requests keep explicit project scope, source review CAS and explicit search', async () => {
  const original=globalThis.fetch, calls=[];
  globalThis.fetch=async (url,options)=>{calls.push({url,options});return new Response(JSON.stringify({items:[],proposal_id:'p'}),{status:200,headers:{'Content-Type':'application/json'}});};
  try {
    const controller=new AbortController();
    await getKnowledgeConcepts('project-A',controller.signal); await getKnowledgeSources('project-A',controller.signal);
    assert.equal(calls.length,2); assert.ok(calls.every(call=>call.options.headers['X-Project-ID']==='project-A'));
    assert.ok(calls.every(call=>!String(call.url).includes('/knowledge/search')));
    await searchKnowledge('project-A','sensor',controller.signal);
    assert.equal(JSON.parse(calls[2].options.body).query,'sensor');
    const payload={name:'N',text:'Quelle',revision:'1',source_uri:'urn:nis:test',scope:'project_private',concepts:[]};
    await stageKnowledgeSource('project-A',payload,controller.signal);
    assert.deepEqual(JSON.parse(calls[3].options.body),payload);
    await reviewKnowledgeSource('project-A','id/1',{status:'ACCEPTED',actor:'M',reason:'Geprüft',expected_updated_at:'timestamp',confirmed_review:true},controller.signal);
    assert.ok(String(calls[4].url).endsWith('/intelligence/proposals/id%2F1'));
    assert.equal(JSON.parse(calls[4].options.body).expected_updated_at,'timestamp');
    assert.ok(calls.every(call=>call.options.signal===controller.signal));
  } finally {globalThis.fetch=original;}
});
