import test from 'node:test';
import assert from 'node:assert/strict';
import { evidenceRows, relationshipLabels } from './knowledge-presenter.ts';

test('real retrieval source and relation evidence project into explicit fields',()=>{
  const actual={source_quote:'Temperatur',source_start:0,source_end:10,source_uri:'urn:nis:quelle',source_revision:'r2',scope:'project_private',review_state:'reviewed',internal_secret:'not displayed'};
  assert.deepEqual(evidenceRows(actual).map(row=>row.value),['urn:nis:quelle','Nicht angegeben','r2','Temperatur','0–10','project_private','reviewed','Nicht angegeben']);
  const retrieved=evidenceRows(actual,'urn:nis:retrieval');
  assert.equal(retrieved[0].value,'urn:nis:quelle');
  assert.equal(retrieved.find(row=>row.label==='Trefferherkunft')?.value,'urn:nis:retrieval');
  assert.equal(retrieved.find(row=>row.label==='Zitat')?.value,'Temperatur');
  assert.equal(relationshipLabels.MEASURES,'misst');
  assert.ok(!JSON.stringify(evidenceRows(actual)).includes('not displayed'));
});
test('original identifiers take precedence and fallback never invents evidence',()=>{
  for (const original of [{uri:'urn:nis:original'},{source_id:'canonical-source'}]) {
    assert.equal(evidenceRows(original,'urn:nis:retrieval')[0].value,Object.values(original)[0]);
  }
  const fallback=evidenceRows(undefined,'urn:nis:retrieval');
  assert.equal(fallback[0].value,'urn:nis:retrieval');
  assert.equal(fallback.find(row=>row.label==='Zitat')?.value,'Nicht angegeben');
  assert.equal(fallback.find(row=>row.label==='Prüfstatus')?.value,'Unbekannt');
  assert.ok(!evidenceRows({source_uri:'urn:nis:same'},'urn:nis:same').some(row=>row.label==='Trefferherkunft'));
});
test('missing or malformed evidence remains explicitly unknown',()=>{
  const rows=evidenceRows({source_start:0,source_end:-1});
  assert.equal(rows[0].value,'Unbekannt');assert.equal(rows[4].value,'Nicht angegeben');assert.equal(rows[6].value,'Unbekannt');
});
