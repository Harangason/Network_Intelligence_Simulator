import type { ReferenceDesignRecord, ReferenceSource } from './engineering-agent';
import { stateSignature } from './wizard-intake-client.ts';

export type ValueOriginAction = '' | 'PRIMARY_MEASUREMENT' | 'CONFIRM_ADDITIONAL' | 'DISCARD';
export type ValueOriginChoice = { action: ValueOriginAction; sourceText: string; sourceName: string };
export type ValueOriginDraft = { binding: string; choices: Record<string, ValueOriginChoice>; invalid?: boolean };
export type ValueOriginDecision = { communication_id: string; action: Exclude<ValueOriginAction, ''>; reference_source_id?: string; source_quote?: string };
export type OriginCommunication = ReferenceDesignRecord['proposal']['communication'][number] & {
  source_port_id?: string; role?: string | null; value_origin_ref?: string | null;
};
export type OriginReferenceRecord = ReferenceDesignRecord & { value_origin_review?: Record<string, unknown> | null; value_origin_review_required?: boolean; value_origin_review_error?: string };
export const emptyValueOriginDraft = (): ValueOriginDraft => ({ binding: '', choices: {} });
export function restoreValueOriginDraft(value: unknown): ValueOriginDraft {
  if (value === undefined || value === null) return emptyValueOriginDraft();
  const invalid = (): ValueOriginDraft => ({ binding: '', choices: {}, invalid: true });
  if (typeof value !== 'object' || Array.isArray(value)) return invalid();
  const candidate = value as Record<string, unknown>;
  if (typeof candidate.binding !== 'string' || !candidate.choices || typeof candidate.choices !== 'object' || Array.isArray(candidate.choices) || candidate.invalid) return invalid();
  const choices: Record<string, ValueOriginChoice> = {};
  for (const [id, raw] of Object.entries(candidate.choices)) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return invalid();
    const choice = raw as Record<string, unknown>;
    if (!['', 'PRIMARY_MEASUREMENT', 'CONFIRM_ADDITIONAL', 'DISCARD'].includes(String(choice.action)) || typeof choice.action !== 'string' || typeof choice.sourceText !== 'string' || typeof choice.sourceName !== 'string') return invalid();
    choices[id] = { action: choice.action as ValueOriginAction, sourceText: choice.sourceText, sourceName: choice.sourceName };
  }
  return { binding: candidate.binding, choices };
}
export function valueOriginRows(record: ReferenceDesignRecord): OriginCommunication[] { return record.proposal.communication; }
export function valueOriginBinding(record: ReferenceDesignRecord) {
  return stateSignature([record.project_id, record.design_id, record.revision, record.source_sha256, record.request_sha256,
    record.proposal]);
}
export function legacyValueOriginReviewRequired(record: OriginReferenceRecord) {
  return Boolean(record.value_origin_review_required || (record.status === 'ACCEPTED' && record.proposal.communication.length > 0 && !record.value_origin_review));
}
export function currentValueOriginChoices(record: ReferenceDesignRecord, draft: ValueOriginDraft) {
  return draft.binding === valueOriginBinding(record) ? draft.choices : {};
}
export function changeValueOriginChoice(record: ReferenceDesignRecord, draft: ValueOriginDraft, id: string, patch: Partial<ValueOriginChoice>): ValueOriginDraft {
  if (!valueOriginRows(record).some(row => row.id === id)) throw new Error('Die Nachricht gehört nicht zum aktuellen Entwurf.');
  const current = currentValueOriginChoices(record, draft);
  const previous = current[id] ?? { action: '' as ValueOriginAction, sourceText: '', sourceName: '' };
  return { binding: valueOriginBinding(record), choices: { ...current, [id]: { ...previous, ...patch } } };
}
export function valueOriginReviewCanSubmit(record: OriginReferenceRecord, draft: ValueOriginDraft) {
  if (draft.invalid || record.value_origin_review_error) return false;
  if (record.status !== 'REVIEW_REQUIRED' && !legacyValueOriginReviewRequired(record)) return false;
  const rows = new Map(valueOriginRows(record).map(row => [row.id, row]));
  const choices = currentValueOriginChoices(record, draft);
  if (Object.keys(choices).some(id => !rows.has(id))) return false;
  if (draft.binding && draft.binding !== valueOriginBinding(record) && Object.keys(draft.choices).length) return false;
  for (const finding of record.proposal.unresolved) {
    if (finding.code === 'REFERENCE_PRIMARY_MEASUREMENT_UNPLANNED') {
      const selectedPrimary = valueOriginRows(record).some(row => row.producer_device_id === finding.target_ref
        && Object.hasOwn(choices, row.id) && choices[row.id].action === 'PRIMARY_MEASUREMENT'
        && record.proposal.measurements.some(measurement => measurement.device_id === row.producer_device_id));
      if (!selectedPrimary) return false;
      continue; // Only the server can prove that the selected wire actually satisfies this source.
    }
    if (finding.code !== 'REFERENCE_VALUE_ORIGIN_UNKNOWN' || !rows.has(finding.target_ref)) return false;
    const choice = choices[finding.target_ref];
    if (!choice?.action || (choice.action === 'CONFIRM_ADDITIONAL' && !choice.sourceText.trim())) return false;
    if (choice.action === 'PRIMARY_MEASUREMENT' && !record.proposal.measurements.some(row => row.device_id === rows.get(finding.target_ref)?.producer_device_id)) return false;
  }
  if (legacyValueOriginReviewRequired(record)) {
    for (const row of rows.values()) {
      if (!row.value_origin_ref && !choices[row.id]?.action) return false;
    }
  }
  return !Object.values(choices).some(choice => choice.action === 'CONFIRM_ADDITIONAL' && !choice.sourceText.trim());
}
export async function valueOriginAcceptance(record: OriginReferenceRecord, draft: ValueOriginDraft, digest: (text: string) => Promise<string>) {
  if (!valueOriginReviewCanSubmit(record, draft)) throw new Error('Die Datenherkunft ist noch offen oder die Entscheidung gehört zu einem anderen Entwurfsstand.');
  const decisions: ValueOriginDecision[] = [], sources: ReferenceSource[] = [];
  const choices = currentValueOriginChoices(record, draft);
  for (const row of valueOriginRows(record)) {
    const choice = choices[row.id];
    if (!choice?.action) continue;
    const decision: ValueOriginDecision = { communication_id: row.id, action: choice.action };
    if (choice.action === 'CONFIRM_ADDITIONAL') {
      // Only literal operator input; never use model rationale/meaning as a source.
      if (!choice.sourceText.trim()) throw new Error('Eine ausdrückliche Quellenklärung fehlt.');
      const sourceHash = await digest(choice.sourceText);
      const identity = await digest(valueOriginBinding(record) + '\n' + row.id + '\n' + sourceHash);
      const source: ReferenceSource = { id: 'value-origin-' + identity.slice(0, 40),
        name: choice.sourceName.trim() || 'Ausdrückliche Quellenklärung zum Zusatzkanal',
        role: 'USER_CLARIFICATION', text: choice.sourceText, source_sha256: sourceHash, allowed_fields: ['communication'] };
      sources.push(source); decision.reference_source_id = source.id; decision.source_quote = choice.sourceText;
    }
    decisions.push(decision);
  }
  return { value_origin_decisions: decisions, value_origin_sources: sources };
}
