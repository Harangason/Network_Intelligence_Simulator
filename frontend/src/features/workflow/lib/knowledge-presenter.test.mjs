import test from 'node:test';
import assert from 'node:assert/strict';
import { evidenceRows, relationshipLabels } from './knowledge-presenter.ts';

test('real retrieval source and relation evidence project into explicit fields',()=>{
  const actual={source_quote:'Temperatur',source_start:0,source_end:10,source_uri:'urn:nis:quelle',source_revision:'r2',scope:'project_private',review_state:'reviewed',internal_secret:'not displayed'};
  assert.deepEqual(evidenceRows(actual).map(row=>row.value),['urn:nis:quelle','Nicht angegeben','r2','Temperatur','0–10','project_private','reviewed','Nicht angegeben']);
  assert.equal(evidenceRows(actual,'urn:nis:retrieval')[0].value,'urn:nis:retrieval');
  assert.equal(relationshipLabels.MEASURES,'misst');
  assert.ok(!JSON.stringify(evidenceRows(actual)).includes('not displayed'));
});
test('missing or malformed evidence remains explicitly unknown',()=>{
  const rows=evidenceRows({source_start:0,source_end:-1});
  assert.equal(rows[0].value,'Unbekannt');assert.equal(rows[4].value,'Nicht angegeben');assert.equal(rows[6].value,'Unbekannt');
});
