import test from 'node:test';
import assert from 'node:assert/strict';
import { documentReviewSource, reviewDocumentEquipment, projectCommunicationEditIdentities } from './document-clarification.ts';
import { selectDeviceConnectionInTask } from './device-connections.ts';
import { selectSensorMeasurements } from './sensor-measurements.ts';

test('device reviews preserve specification identity across multiple system selections', () => {
  const source = 'Zwei Systeme mit KlimaECU, MotorECU und Temperatursensoren.';
  const first = selectDeviceConnectionInTask(source, 'KlimaECU', 'LIN');
  const second = selectSensorMeasurements(selectDeviceConnectionInTask(first, 'MotorECU', 'CAN_FD'), { Temperatur: 'temperature' });
  assert.equal(documentReviewSource(first), source);
  assert.equal(documentReviewSource(second), source);
  assert.notEqual(documentReviewSource(second + '\nEin neuer Teilnehmer.'), source);
});

test('technology conflicts require only source-derived meaning and scope confirmations', () => {
  const source = 'Kommunikationssysteme:\n25 LIN\n## Kapitel 31\n20 LIN';
  const conflict = { id: 'TQ-1', technology_id: 'lin', kind: 'QUANTITY_CONFLICT',
    required_confirmations: ['QUANTITY_MEANING_NETWORK_COUNT', 'SAME_PROJECT_TOTAL'],
    source_scopes: [['Kommunikationssysteme'], ['Kapitel 31']], evidence_ids: ['TE-25', 'TE-20'], evidence: [
      { id: 'TE-25', technology_id: 'lin', source_quote: '25 LIN', source_context: ['Kommunikationssysteme'], quantity: 25, quantity_kind: 'AMBIGUOUS_COUNT', quantity_meaning_basis: 'USER_CONFIRMED_REQUIRED', quantity_span: [0, 5] },
      { id: 'TE-20', technology_id: 'lin', source_quote: '20 LIN', source_context: ['Kapitel 31'], quantity: 20, quantity_kind: 'AMBIGUOUS_COUNT', quantity_meaning_basis: 'USER_CONFIRMED_REQUIRED', quantity_span: [0, 5] },
    ] };
  const proposal = { source_sha256: 'a'.repeat(64), source_name: 'source.md', source_chars: source.length,
    technology_conflicts: [conflict], interpretation: { components: [], technologies: [], summary: '', proposed_task: '', assumptions: [], open_questions: [] } };
  assert.throws(() => reviewDocumentEquipment(source, proposal, {}, false, {}, {}, 'project-a', {}), /ausdrücklich klären/);
  assert.throws(() => reviewDocumentEquipment(source, proposal, {}, false, {}, {}, 'project-a', {
    'TQ-1': { selected_evidence_id: 'TE-25', scope_confirmation: 'SAME_PROJECT_TOTAL' },
  }), /Bedeutung der Mengenangabe/);
  assert.throws(() => reviewDocumentEquipment(source, proposal, {}, false, {}, {}, 'project-a', {
    'TQ-1': { selected_evidence_id: 'foreign', scope_confirmation: 'SAME_PROJECT_TOTAL', quantity_meaning_confirmation: 'NETWORK_COUNT' },
  }), /ausdrücklich klären/);
  const reviewed = reviewDocumentEquipment(source, proposal, {}, false, {}, {}, 'project-a', {
    'TQ-1': { selected_evidence_id: 'TE-25', scope_confirmation: 'SAME_PROJECT_TOTAL', quantity_meaning_confirmation: 'NETWORK_COUNT' },
  });
  assert.equal(reviewed.project_id, 'project-a');
  assert.equal(reviewed.technology_answers[0].selected_evidence_id, 'TE-25');
  assert.equal(reviewed.technology_conflicts[0].evidence[1].source_quote, '20 LIN');
});

test('explicit network units do not ask the user to reinterpret their meaning', () => {
  const source = 'Systemumfang A: 25 LIN Netze\nSystemumfang B: 20 LIN Netze';
  const conflict = { id: 'TQ-2', technology_id: 'lin', kind: 'QUANTITY_CONFLICT',
    required_confirmations: ['SAME_PROJECT_TOTAL'], source_scopes: [['Systemumfang A'], ['Systemumfang B']],
    evidence_ids: ['TE-25', 'TE-20'], evidence: [
      { id: 'TE-25', technology_id: 'lin', source_quote: '25 LIN Netze', source_context: ['Systemumfang A'], quantity: 25, quantity_kind: 'NETWORK_COUNT', quantity_meaning_basis: 'SOURCE_EXPLICIT', quantity_span: [0, 10] },
      { id: 'TE-20', technology_id: 'lin', source_quote: '20 LIN Netze', source_context: ['Systemumfang B'], quantity: 20, quantity_kind: 'NETWORK_COUNT', quantity_meaning_basis: 'SOURCE_EXPLICIT', quantity_span: [0, 10] },
    ] };
  const proposal = { source_sha256: 'b'.repeat(64), source_name: 'source.md', source_chars: source.length,
    technology_conflicts: [conflict], interpretation: { components: [], technologies: [], summary: '', proposed_task: '', assumptions: [], open_questions: [] } };
  const reviewed = reviewDocumentEquipment(source, proposal, {}, false, {}, {}, 'project-a', {
    'TQ-2': { selected_evidence_id: 'TE-25', scope_confirmation: 'SAME_PROJECT_TOTAL' },
  });
  assert.equal(reviewed.technology_answers[0].quantity_meaning_confirmation, undefined);
});

test('mixed named and unknown technology scopes remain blocking despite a forged total confirmation', () => {
  const source = 'Getrennte Systeme A: 25 LIN Netze\nGetrennte Systeme B: 20 LIN Netze\nKapitel 31: 30 LIN Netze';
  const blocker = { id: 'TQ-SCOPE-UNKNOWN', technology_id: 'lin', kind: 'QUANTITY_SCOPE_UNKNOWN',
    required_confirmations: [], source_scopes: [['Kapitel 31']], evidence_ids: ['TE-30'], evidence: [
      { id: 'TE-30', technology_id: 'lin', source_quote: '30 LIN Netze', source_context: ['Kapitel 31'],
        quantity: 30, quantity_kind: 'NETWORK_COUNT', quantity_meaning_basis: 'SOURCE_EXPLICIT', quantity_span: [0, 13] },
    ] };
  const proposal = { source_sha256: 'c'.repeat(64), source_name: 'source.md', source_chars: source.length,
    technology_conflicts: [blocker], interpretation: { components: [], technologies: [], summary: '', proposed_task: '', assumptions: [], open_questions: [] } };
  assert.throws(() => reviewDocumentEquipment(source, proposal, {}, false, {}, {}, 'project-a', {
    'TQ-SCOPE-UNKNOWN': { selected_evidence_id: 'TE-30', scope_confirmation: 'SAME_PROJECT_TOTAL' },
  }), /bleiben UNKNOWN/);
});


test('legacy communication edits bind only to one exact catalog identity', () => {
  const catalog = [{ id: 'lin', label: 'LIN', aliases: ['LIN bus'] }, { id: 'can', aliases: [] }, { id: 'can_fd', aliases: [] }];
  for (const value of ['4', '0', '']) {
    const values = { 'detected:lin': value, unrelated: '7' };
    const output = projectCommunicationEditIdentities(values, catalog);
    assert.deepEqual(output.lin, { value, keys: ['detected:lin'], conflict: false });
    assert.equal(values.unrelated, '7');
  }
  assert.equal(projectCommunicationEditIdentities({ 'detected:lin-bus': '4' }, catalog).lin.value, '4');
  assert.equal(projectCommunicationEditIdentities({ 'detected:can': '4' }, catalog).can_fd.value, undefined);
  assert.equal(projectCommunicationEditIdentities({ lin: '4', 'detected:lin': '5' }, catalog).lin.conflict, true);
  const ambiguous = [...catalog, { id: 'another', aliases: ['LIN'] }];
  assert.equal(projectCommunicationEditIdentities({ 'detected:lin': '4' }, ambiguous).lin.value, undefined);
});

test('communication identity projection keeps conflicting raw values and distinguishes zero and blank', () => {
  const catalog = [{ id: 'x', label: 'X', aliases: [] }, { id: 'other', aliases: [] }];
  const raw = { x: '0', 'detected:x': '', other: '4', unrelated: '9' };
  const before = structuredClone(raw);
  const projection = projectCommunicationEditIdentities(raw, catalog);
  assert.equal(projection.x.conflict, true);
  assert.deepEqual(projection.x.keys, ['x', 'detected:x']);
  assert.equal(projection.x.value, undefined);
  assert.equal(projection.other.value, '4');
  assert.deepEqual(raw, before);
});
