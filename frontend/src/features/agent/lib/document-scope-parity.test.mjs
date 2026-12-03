import test from 'node:test';
import assert from 'node:assert/strict';
import { documentSourceScope, documentSystemScope, documentSourceFunctionAssignments, documentFactIdentity, documentParticipantName } from './document-clarification.ts';

// Expected values are independently fixed and also tested against the Python backend.
for (const caption of ['ECUs:', 'ECU:', 'Controller:', 'Controllers:', 'Gateways:', 'Gateway:', 'Sensoren:', 'Aktoren:', '3 ECUs:', 'drei ECUs:', 'ECUs: 3', '**ECUs:**']) {
  test(`generic caption ${caption}`, () => {
    assert.deepEqual(documentSourceScope(['Anlage A',caption]), ['Anlage A']);
    assert.deepEqual(documentSystemScope(['Anlage A',caption]), ['Anlage A']);
  });
}
for (const caption of ['Controller A', 'Gateway Nord', 'Anlage B', 'ECU links']) {
  test(`named scope retained ${caption}`,()=>{
    assert.deepEqual(documentSourceScope(['Anlage A',caption]),['Anlage A',caption]);
    assert.deepEqual(documentSystemScope(['Anlage A',caption]),['Anlage A',caption]);
  });
}
test('function owner uses same named system and never another system',()=>{
  const fact={name:'Regelung',kind:'FUNCTION',role:'OTHER',quantity:null,source_quote:'Regelung',source_context:['Anlage A','ECUs:']};
  const owners=[{name:'Owner A',source_context:['Anlage A'],duties:[{source_quote:'Regelung'}]},
                {name:'Owner B',source_context:['Anlage B'],duties:[{source_quote:'Regelung'}]}];
  assert.deepEqual(documentSourceFunctionAssignments([fact],owners),{[documentFactIdentity(fact)]:'Owner A'});
  assert.deepEqual(documentSourceFunctionAssignments([fact],[owners[1]]),{});
});
test('identical device names in genuinely different systems keep distinct suffixes',()=>{
  const a={name:'Controller',source_context:['Anlage A']},b={name:'Controller',source_context:['Anlage B']};
  assert.notEqual(documentParticipantName(a,a.name,[a,b]),documentParticipantName(b,b.name,[a,b]));
});

for (const caption of ['Zentrales Gateway', 'Central Gateway']) {
  test('named central gateway source is preserved '+caption,()=>{
    assert.deepEqual(documentSourceScope(['Anlage A',caption]),['Anlage A',caption]);
    assert.deepEqual(documentSystemScope(['Anlage A',caption]),['Anlage A']);
  });
}
for (const caption of ['ECUs:','Controllers:','Sensoren:']) {
  test('literal duty owner under generic inventory caption '+caption,()=>{
    const fact={name:'Temperaturregelung',kind:'FUNCTION',role:'OTHER',quantity:null,source_quote:'Temperaturregelung überwacht den Wärmetauscher.',source_context:['Anlage A','Funktionen:']};
    const owner={name:'Owner A',source_context:['Anlage A',caption],duties:[{source_quote:fact.source_quote}]};
    assert.deepEqual(documentSourceFunctionAssignments([fact],[owner]),{[documentFactIdentity(fact)]:'Owner A'});
    assert.deepEqual(documentSourceFunctionAssignments([fact],[{...owner,source_context:['Anlage B',caption]}]),{});
  });
}
