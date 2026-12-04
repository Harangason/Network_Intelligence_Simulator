import test from 'node:test';
import assert from 'node:assert/strict';
import { emptyConcept, sourceConcepts, spanFromSelection } from './knowledge-form.ts';

test('UTF-16 UI selection produces Python codepoint offsets including emoji and CRLF', () => {
  const text='😀\r\nSensor misst Wert';
  const where=spanFromSelection(text, 4, 10);
  assert.deepEqual(where,{quote:'Sensor',start:'3',end:'9'});
  const row={...emptyConcept(),...where,key:'sensor',name:'Sensor',definition:'Erfasst einen Wert',parent:'engineering',aliases:'Fühler, Sensor'};
  const [concept]=sourceConcepts(text,[row]);
  assert.equal(concept.start,3); assert.equal(concept.end,9);
  assert.deepEqual(concept.aliases,['Fühler','Sensor']);
});

test('malformed or changed evidence fails instead of moving a quote', () => {
  const text='😀\r\nSensor';
  assert.throws(()=>spanFromSelection(text,1,3));
  const row={...emptyConcept(),key:'x',name:'X',definition:'Definition',parent:'engineering',quote:'Sensor',start:'4',end:'10'};
  assert.throws(()=>sourceConcepts(text,[row]));
  assert.throws(()=>sourceConcepts(text,[{...row,start:'3',end:'9',relations:[{type:'misst',target:'x',quote:'fehlt',start:'3',end:'8'}]}]));
});
