import { compact } from '../../communication/lib/technology-catalog-selection.ts';
import inventoryVocabulary from './inventory-vocabulary.json' with { type: 'json' };
import type { DocumentIntakeProposal, DocumentQuantityQuestion } from './engineering-agent.ts';

type DeviceRole = 'CONTROLLER' | 'GATEWAY' | 'SENSOR' | 'ACTUATOR';
type DocumentFact = DocumentIntakeProposal['interpretation']['components'][number];
export type DocumentDeviceQuestion = { id: string; label: string; role: DeviceRole | 'OTHER'; source_quote: string; source_context?: string[]; covered_by?: string[]; coverage_group_id?: string; parent_fact_id?: string; member_fact_id?: string };
export type DocumentTechnologyConflict = NonNullable<DocumentIntakeProposal['technology_conflicts']>[number];
export type DocumentTechnologyDecision = { selected_evidence_id: string; scope_confirmation?: 'SAME_PROJECT_TOTAL'; quantity_meaning_confirmation?: 'NETWORK_COUNT' };
export type ReviewedDocumentEquipment = {
  source_sha256?: string;
  source_text?: string;
  source_name?: string;
  source_chars?: number;
  facts?: DocumentFact[];
  function_assignments?: Record<string, string>;
  project_id?: string;
  technologies?: DocumentIntakeProposal['interpretation']['technologies'];
  technology_conflicts?: DocumentTechnologyConflict[];
  technology_answers?: { question_id: string; selected_evidence_id: string; scope_confirmation?: 'SAME_PROJECT_TOTAL'; quantity_meaning_confirmation?: 'NETWORK_COUNT' }[];
  quantity_questions?: DocumentQuantityQuestion[];
  quantity_answers?: DocumentQuantityAnswer[];
  questions: DocumentDeviceQuestion[];
  excluded_questions?: string[];
  devices: { name: string; role: DeviceRole; quantity: number; source_quote: string; source_context?: string[]; minimum: boolean }[];
  answers: (DocumentDeviceQuestion & { role: DeviceRole; quantity: number; minimum: boolean; role_confirmed?: boolean; coverage_confirmed?: boolean })[];
};

export type DocumentQuantityAnswer = {
  question_id: string; selected_evidence_id: string; override_confirmed: true; included_member_ids: string[];
};
export const documentQuantityRoleLabel = (role: string) => ({ sensors: 'Sensoren', actuators: 'Aktoren', ecus: 'Controller', gateways: 'Gateways' })[role] ?? role;

/** Review metadata shares the existing source/project-bound persisted answers. */
export function documentQuantityReview(questions: DocumentQuantityQuestion[], values: Record<string, string>, projectId: string) {
  if (!Array.isArray(questions) || new Set(questions.map(q => q.id)).size !== questions.length) throw new Error('Ungültige Mengenfragen.');
  if (questions.length && !projectId.trim()) throw new Error('Mengenentscheidung muss zum aktuellen Projekt gehören.');
  const excluded = new Set<string>();
  const retained = new Set<string>();
  const answers: DocumentQuantityAnswer[] = questions.map(question => {
    if (question.kind !== 'QUANTITY_CONFLICT') throw new Error('Der Bezug der Gerätemengen bleibt offen. Originalquelle oder Systemzuordnung klären und ausdrücklich erneut prüfen.');
    const choice = question.choices.find(row => row.id === values[`quantity-selected:${question.id}`]);
    if (!choice || values[`quantity-confirm:${question.id}`] !== 'confirmed') throw new Error(`Mengenentscheidung für ${documentQuantityRoleLabel(question.role)} ausdrücklich bestätigen.`);
    if (!Number.isSafeInteger(choice.quantity) || choice.quantity < 0 || choice.quantity > 1000 || !Array.isArray(choice.superseded_fact_ids)) throw new Error('Mengenentscheidung hat keine vollständige Quellenbindung. Quelle erneut prüfen.');
    const members = question.members.filter(member => values[`quantity-member:${question.id}:${member.id}`] === 'include');
    if (question.members.length > 0 && members.length !== choice.quantity) throw new Error('Gewählte Anzahl und bestätigte Listenmitglieder widersprechen sich.');
    if (question.members.some(member => !['include', 'exclude'].includes(values[`quantity-member:${question.id}:${member.id}`]))) throw new Error('Jedes betroffene Listenmitglied ausdrücklich einbeziehen oder ausschließen.');
    choice.superseded_fact_ids.forEach(id => excluded.add(id));
    choice.fact_ids?.forEach(id => retained.add(id));
    for (const member of question.members) {
      for (const id of member.fact_ids) (members.includes(member) ? retained : excluded).add(id);
    }
    return { question_id: question.id, selected_evidence_id: choice.id, override_confirmed: true,
      included_member_ids: members.map(member => member.id) };
  });
  retained.forEach(id => excluded.delete(id));
  return { answers, excludedFactIds: excluded };
}

const roles = new Set(['CONTROLLER', 'GATEWAY', 'SENSOR', 'ACTUATOR']);
const questionRoles = new Set([...roles, 'OTHER']);
function questionIdentity(role: string, quote: string, label: string, context: string[] = []) {
  return `${role}:${quote}:${label}${context.length ? ':' + JSON.stringify(context) : ''}`;
}
export const DOCUMENT_EQUIPMENT_MARKER = '- Dokument-Geräte: ';

/** A total is a source requirement, not the identity of each counted device. */
export function documentInventoryTotal(item: { name?: string; label?: string; role: string; quantity: number }) {
  const name = (item.name ?? item.label ?? '').replace(/[*_`]/g, '').trim()
    .replace(/^\d+\s+/, '').replace(/\s*[:=]\s*\d+$/, '').trim();
  const nouns: Record<string, RegExp> = {
    CONTROLLER: /^(?:Funktions[- ]?)?(?:ECUs?|Controller|Steuergeräte|Steuergeraete)$/iu,
    SENSOR: /^Sensor(?:en|s)?$/iu,
    ACTUATOR: /^(?:Aktoren|Aktuatoren|Actuators?)$/iu,
    GATEWAY: /^Gateways?$/iu,
  };
  return item.quantity > 1 && !!nouns[item.role]?.test(name);
}

/** Review selections do not change the original document submitted to Qwen. */
export function documentReviewSource(source: string) {
  return source.replace(/^- (?:Sensor-Messgrößen|Aktor-Befehle|Geräteanschlüsse|Gerätezuordnungen|Geräte-Spezifikationen|Dokument-Geräte):[^\r\n]*(?:\r?\n|$)/gm, '').trim();
}

/** Strip wizard selections only from the editable description, never files. */
export function documentRequestSource(description: string, attachments: string[]) {
  return `${documentReviewSource(description)}\n${attachments.join('\n')}`;
}

export type RestoredDocumentSourceIdentity = { projectId: string; mode: string; source: string };
export type RestoredDocumentSourceEditIntent = RestoredDocumentSourceIdentity & { baselineSource: string };

/** A source edit may enable source-only analysis/planning inside the restored project/mode while execution remains passive. */
export function restoredDocumentSourceEditIntent(
  baseline: RestoredDocumentSourceIdentity | null,
  current: RestoredDocumentSourceIdentity,
): RestoredDocumentSourceEditIntent | null {
  if (!baseline || baseline.projectId !== current.projectId || baseline.mode !== current.mode || baseline.source === current.source) return null;
  return { ...current, baselineSource: baseline.source };
}

export function restoredDocumentSourceEditIsCurrent(
  baseline: RestoredDocumentSourceIdentity | null,
  intent: RestoredDocumentSourceEditIntent | null,
  current: RestoredDocumentSourceIdentity,
): boolean {
  return Boolean(baseline && intent && baseline.projectId === current.projectId && baseline.mode === current.mode
    && intent.projectId === current.projectId && intent.mode === current.mode && intent.baselineSource === baseline.source
    && baseline.source !== current.source && intent.source === current.source);
}
export function documentDeviceQuestions(source: string, proposal?: DocumentIntakeProposal | null): DocumentDeviceQuestion[] {
  const result: DocumentDeviceQuestion[] = [];
  const add = (label: string, role: DeviceRole | 'OTHER', quote: string, context: string[] = []) => {
    label = label.trim();
    if (!label || !source.includes(quote)) return;
    const id = questionIdentity(role, quote, label, context);
    if (!result.some(item => item.id === id)) result.push({ id, label, role, source_quote: quote, ...(context.length ? { source_context: context } : {}) });
  };
  for (const line of source.split(/\r?\n/)) {
    const group = line.match(/^\s*(?:[-*]\s*)?(Sensorik|Aktorik|Sensor\s+types|Sensortypen|Actuator\s+types|Aktortypen)\s*[:(]\s*(.+?)\)?\s*$/iu);
    if (group) {
      const categories = proposal?.interpretation.components.filter(item => item.kind === 'CATEGORY' && item.source_quote === line.trim()) ?? [];
      // A complete native interpretation is authoritative. Partial/legacy
      // review inputs still retain source groups not assessed in their facts.
      if (proposal && !categories.length && (proposal.source_complete || proposal.interpretation.components.some(item => ['FUNCTION', 'REQUIREMENT'].includes(item.kind) && item.source_quote.includes(line.trim())))) continue;
      const role = /^sensor/iu.test(group[1]) ? 'SENSOR' : 'ACTUATOR';
      // Only explicit list members; no one-of-each assumption and no catalog.
      for (const label of group[2].split(/\s*[,;]\s*/)) {
        for (const category of categories.length ? categories : [undefined]) add(label, role, line.trim(), category?.source_context);
      }
    }
  }
  for (const item of proposal?.interpretation.components ?? []) {
    if (item.kind !== 'CATEGORY' || !questionRoles.has(item.role)) continue;
    if (result.some(question => item.source_quote === question.source_quote && JSON.stringify(question.source_context ?? []) === JSON.stringify(item.source_context ?? []))) continue;
    add(item.name, item.role as DeviceRole | 'OTHER', item.source_quote, item.source_context);
  }
  const instances = (proposal?.interpretation.components ?? []).filter(item => item.kind === 'INSTANCE' && roles.has(item.role));
  const normalize = (label: string) => label.toLocaleLowerCase().replace(/[^\p{L}\d]/gu, '');
  for (const question of result) {
    if (question.role === 'OTHER') continue;
    const group = question.source_quote.match(/\(([^)]+)\)/)?.[1];
    if (!group || /\bz\.\s*b\.|\be\.\s*g\.|\b(?:oder|or)\b/iu.test(group)) continue;
    const references: string[] = [];
    let complete = true;
    for (const member of group.split(/\s*[,/]\s*/)) {
      const token = normalize(member);
      const named = instances.filter(item => normalize(item.name).includes(token) && sameDocumentSystem(item.source_context, question.source_context));
      if (named.length) { references.push(...named.map(item => item.name)); continue; }
      // A class overview can refer to the separately enumerated sensor/actor
      // questions; these are references, never additional anonymous devices.
      const role = /^sensor(?:ecus?|controllers?|nodes?|knoten)$/u.test(token) ? 'SENSOR'
        : /^(?:aktor|aktuator|actuator)(?:ecus?|controllers?|nodes?|knoten)$/u.test(token) ? 'ACTUATOR' : null;
      const children = role ? result.filter(item => item.role === role && item.id !== question.id && sameDocumentSystem(item.source_context, question.source_context)) : [];
      if (children.length) references.push(...children.map(item => item.id));
      else { complete = false; break; }
    }
    if (complete && references.length) question.covered_by = [...new Set(references)];
  }
  for (const question of result) {
    const fact = proposal?.interpretation.components.find(item => item.kind === 'CATEGORY' && item.role === question.role
      && item.source_quote === question.source_quote && item.name === question.label
      && JSON.stringify(item.source_context ?? []) === JSON.stringify(question.source_context ?? []));
    const groups = (proposal?.quantity_analysis?.coverage_groups ?? []).filter(group => fact && group.member_fact_id === documentFactIdentity(fact));
    if (groups.length === 1) {
      const group = groups[0]; question.covered_by = [group.parent_name];
      question.coverage_group_id = group.id; question.parent_fact_id = group.parent_fact_id; question.member_fact_id = group.member_fact_id;
    }
  }
  return result;
}

/** Build inventory only from reviewed, literal facts and explicit user answers. */
export function reviewDocumentEquipment(source: string, proposal: DocumentIntakeProposal | null,
  values: Record<string, string>, minimum: boolean, roleAnswers: Record<string, string> = {}, functionAnswers: Record<string, string> = {},
  projectId = '', technologyValues: Record<string, DocumentTechnologyDecision> = {}): ReviewedDocumentEquipment {
  const answers = documentDeviceQuestions(source, proposal).flatMap<ReviewedDocumentEquipment['answers'][number]>(question => {
    const value = values[question.id];
    if (value === undefined || value === '') return [];
    if (value === 'covered' && question.role !== 'OTHER' && question.covered_by?.length) {
      if (question.coverage_group_id && values[`coverage-group:${question.id}`] !== question.coverage_group_id) throw new Error('Diese Geräteabdeckung bitte zur aktuellen Quellenrevision erneut bestätigen.');
      return [{ ...question, role: question.role, quantity: 0, minimum: false, coverage_confirmed: true }];
    }
    if (!/^\d+$/.test(value) || Number(value) > 1000) throw new Error(`Ungültige Anzahl für ${question.label}.`);
    if (question.role === 'OTHER' && value === '0') return [];
    const role = question.role === 'OTHER' ? roleAnswers[question.id] : question.role;
    if (!role || !roles.has(role)) throw new Error(`Geräteart für ${question.label} festlegen.`);
    return [{ ...question, role: role as DeviceRole, quantity: Number(value), minimum, ...(question.role === 'OTHER' ? { role_confirmed: true } : {}) }];
  });
  const quantityQuestions = structuredClone(proposal?.quantity_analysis?.questions ?? []);
  const quantityReview = documentQuantityReview(quantityQuestions, values, projectId);
  const devices = (proposal?.interpretation.components ?? []).flatMap(item => {
    if (quantityReview.excludedFactIds.has(documentFactIdentity(item))) return [];
    if (item.kind !== 'INSTANCE' || !roles.has(item.role)) return [];
    if (!source.includes(item.source_quote) || !Number.isSafeInteger(item.quantity) || !item.quantity || item.quantity > 1000) {
      throw new Error('Der Gerätebefund hat keine belegte Identität oder Anzahl.');
    }
    return [{ name: item.name, role: item.role as DeviceRole, quantity: item.quantity, source_quote: item.source_quote, source_context: item.source_context, minimum: false }];
  });
  const technologyConflicts = structuredClone(proposal?.technology_conflicts ?? []);
  if (technologyConflicts.some(question => question.kind === 'QUANTITY_SCOPE_UNKNOWN')) {
    throw new Error('Technologiequellen mit unklarem Bezug zu positiv benannten Systembereichen bleiben UNKNOWN; vor der Übernahme ist eine Quellen-/Scopeklärung erforderlich.');
  }
  const technologyAnswers = technologyConflicts.map(question => {
    const value = technologyValues[question.id];
    if (!value?.selected_evidence_id || !question.evidence_ids.includes(value.selected_evidence_id)) {
      throw new Error(`Quellenmenge für ${question.technology_id} ausdrücklich klären.`);
    }
    if (![undefined, 'SAME_PROJECT_TOTAL'].includes(value.scope_confirmation)
        || ![undefined, 'NETWORK_COUNT'].includes(value.quantity_meaning_confirmation)) {
      throw new Error(`Unbekannte Bestätigung für ${question.technology_id}.`);
    }
    const required = new Set(question.required_confirmations);
    if (required.has('SAME_PROJECT_TOTAL') !== (value.scope_confirmation === 'SAME_PROJECT_TOTAL')) {
      throw new Error(`Projektgesamtmenge für ${question.technology_id} passend zur Quellenfrage bestätigen.`);
    }
    if (required.has('QUANTITY_MEANING_NETWORK_COUNT') !== (value.quantity_meaning_confirmation === 'NETWORK_COUNT')) {
      throw new Error(`Bedeutung der Mengenangabe für ${question.technology_id} passend zur Quellenfrage bestätigen.`);
    }
    return { question_id: question.id, selected_evidence_id: value.selected_evidence_id,
      ...(value.scope_confirmation ? { scope_confirmation: value.scope_confirmation } : {}),
      ...(value.quantity_meaning_confirmation ? { quantity_meaning_confirmation: value.quantity_meaning_confirmation } : {}) };
  });
  if (Object.keys(technologyValues).some(id => !technologyConflicts.some(question => question.id === id))) {
    throw new Error('Technologieentscheidung gehört nicht zur aktuellen Quellenrevision.');
  }
  return { source_sha256: proposal?.source_sha256, questions: documentDeviceQuestions(source, proposal), devices, answers,
    excluded_questions: documentDeviceQuestions(source, proposal).filter(question => question.role === 'OTHER' && values[question.id] === '0').map(question => question.id),
    ...(proposal ? { source_text: source, source_name: proposal.source_name, source_chars: proposal.source_chars,
      project_id: projectId, technology_conflicts: technologyConflicts, technology_answers: technologyAnswers,
      quantity_questions: quantityQuestions, quantity_answers: quantityReview.answers,
      function_assignments: Object.fromEntries(proposal.interpretation.components.filter(fact => fact.kind === 'FUNCTION')
        .map(fact => [documentFactIdentity(fact), functionAnswers[documentFactIdentity(fact)]?.trim() ?? '']).filter(([, host]) => host)),
      facts: structuredClone(proposal.interpretation.components), technologies: structuredClone(proposal.interpretation.technologies ?? []) } : {}) }; 
}

/** The normal wizard prompt carries the same reviewed input to its shared parser. */
export function readReviewedDocumentEquipment(source: string): ReviewedDocumentEquipment | undefined {
  const selected = [...source.matchAll(/^- Dokument-Geräte:\s*([^\r\n]+)$/gm)].at(-1);
  if (!selected) return;
  const raw = selected[1];
  const value: unknown = JSON.parse(raw);
  if (!value || typeof value !== 'object') throw new Error('Ungültige Dokument-Geräte.');
  const equipment = value as ReviewedDocumentEquipment;
  const position = selected.index ?? 0;
  const original = source.slice(0, position) + source.slice(position + selected[0].length);
  if (!Array.isArray(equipment.devices) || !Array.isArray(equipment.answers) || !Array.isArray(equipment.questions)) throw new Error('Unvollständige Dokument-Geräte.');
  if (equipment.facts !== undefined) {
    if (!Array.isArray(equipment.facts) || typeof equipment.source_text !== 'string') throw new Error('Unvollständige Dokumentbefunde.');
    for (const fact of equipment.facts) {
      if (!fact || typeof fact.name !== 'string' || !fact.name.trim() || !['INSTANCE', 'CATEGORY', 'FUNCTION', 'REQUIREMENT'].includes(fact.kind)
        || !questionRoles.has(fact.role) || typeof fact.source_quote !== 'string' || !fact.source_quote
        || !original.includes(fact.source_quote) || !equipment.source_text.includes(fact.source_quote)
        || (fact.source_context !== undefined && (!Array.isArray(fact.source_context) || fact.source_context.some(label => typeof label !== 'string' || !original.includes(label))))
        || (fact.kind !== 'INSTANCE' && fact.quantity !== null)
        || (['FUNCTION', 'REQUIREMENT'].includes(fact.kind) && fact.role !== 'OTHER')) throw new Error('Unbelegte strukturierte Dokumentbefunde.');
    }
    if (equipment.function_assignments !== undefined && (!equipment.function_assignments || typeof equipment.function_assignments !== 'object' || Array.isArray(equipment.function_assignments)
      || Object.entries(equipment.function_assignments).some(([id, host]) => typeof host !== 'string' || !host.trim() || !equipment.facts?.some(fact => fact.kind === 'FUNCTION' && documentFactIdentity(fact) === id)))) throw new Error('Unbelegte Funktionszuordnung.');
    if (!Array.isArray(equipment.technologies) || equipment.technologies.some(fact => typeof fact.source_quote !== 'string' || !fact.source_quote || !original.includes(fact.source_quote))) throw new Error('Unbelegte Dokument-Technikbefunde.');
    const conflicts = equipment.technology_conflicts ?? [];
    const decisions = equipment.technology_answers ?? [];
    if (Array.isArray(conflicts) && conflicts.some(conflict => conflict.kind === 'QUANTITY_SCOPE_UNKNOWN')) {
      throw new Error('Ungeklärte Technologie-Scopebefunde dürfen nicht als übernommene Wizardentscheidungen gespeichert werden.');
    }
    if (!Array.isArray(conflicts) || !Array.isArray(decisions) || decisions.length !== conflicts.length
      || (conflicts.length > 0 && (!equipment.project_id || equipment.project_id.trim() === ''))) throw new Error('Technologieentscheidungen sind nicht vollständig projektgebunden.');
    for (const conflict of conflicts) {
      if (conflict.kind !== 'QUANTITY_CONFLICT' || typeof conflict.id !== 'string' || !conflict.id
        || !Array.isArray(conflict.required_confirmations)
        || conflict.required_confirmations.some(value => !['SAME_PROJECT_TOTAL', 'QUANTITY_MEANING_NETWORK_COUNT'].includes(value))
        || !Array.isArray(conflict.source_scopes) || conflict.source_scopes.some(scope => !Array.isArray(scope) || scope.some(label => typeof label !== 'string'))
        || !Array.isArray(conflict.evidence_ids) || conflict.evidence_ids.length < 2 || !Array.isArray(conflict.evidence)
        || conflict.evidence.length !== conflict.evidence_ids.length
        || conflict.evidence.some(evidence => !conflict.evidence_ids.includes(evidence.id) || !original.includes(evidence.source_quote)
          || !equipment.source_text?.includes(evidence.source_quote) || !Number.isSafeInteger(evidence.quantity) || evidence.quantity < 1
          || !['NETWORK_COUNT', 'AMBIGUOUS_COUNT'].includes(evidence.quantity_kind)
          || !['SOURCE_EXPLICIT', 'USER_CONFIRMED_REQUIRED'].includes(evidence.quantity_meaning_basis)
          || !Array.isArray(evidence.source_context) || evidence.source_context.some(label => typeof label !== 'string')
          || !Array.isArray(evidence.quantity_span) || evidence.quantity_span.length !== 2
          || evidence.quantity_span.some(value => !Number.isSafeInteger(value) || value < 0))) {
        throw new Error('Technologie-Rückfrage ist nicht an sämtliche Originalzitate gebunden.');
      }
      const answer = decisions.find(item => item.question_id === conflict.id);
      if (!answer || !conflict.evidence_ids.includes(answer.selected_evidence_id)
        || ![undefined, 'SAME_PROJECT_TOTAL'].includes(answer.scope_confirmation)
        || ![undefined, 'NETWORK_COUNT'].includes(answer.quantity_meaning_confirmation)
        || (conflict.required_confirmations.includes('SAME_PROJECT_TOTAL') !== (answer.scope_confirmation === 'SAME_PROJECT_TOTAL'))
        || (conflict.required_confirmations.includes('QUANTITY_MEANING_NETWORK_COUNT') !== (answer.quantity_meaning_confirmation === 'NETWORK_COUNT'))) {
        throw new Error('Technologiequellenkonflikt benötigt eine gültige Auswahl und alle ausdrücklich geforderten Bestätigungen.');
      }
    }
    if (decisions.some(answer => !conflicts.some(conflict => conflict.id === answer.question_id))) throw new Error('Veraltete Technologieentscheidung.');
    const quantityQuestions = equipment.quantity_questions ?? [];
    const quantityAnswers = equipment.quantity_answers ?? [];
    if (!Array.isArray(quantityQuestions) || !Array.isArray(quantityAnswers) || quantityQuestions.length !== quantityAnswers.length
        || new Set(quantityAnswers.map(answer => answer.question_id)).size !== quantityAnswers.length) throw new Error('Unvollständige Mengenentscheidungen.');
    const quantityValues: Record<string, string> = {};
    for (const question of quantityQuestions) {
      if (!Array.isArray(question.evidence) || !Array.isArray(question.choices) || !Array.isArray(question.members)
          || question.evidence.some(row => typeof row.source_quote !== 'string' || !row.source_quote || !equipment.source_text?.includes(row.source_quote))
          || question.members.some(row => !equipment.source_text?.includes(row.source_quote))) throw new Error('Mengenfrage gehört nicht zu den Originalbelegen.');
      const answer = quantityAnswers.find(row => row.question_id === question.id);
      if (!answer || answer.override_confirmed !== true || !Array.isArray(answer.included_member_ids)
          || new Set(answer.included_member_ids).size !== answer.included_member_ids.length
          || answer.included_member_ids.some(id => !question.members.some(member => member.id === id))) throw new Error('Ungültige Mengenentscheidung.');
      quantityValues[`quantity-selected:${question.id}`] = answer.selected_evidence_id;
      quantityValues[`quantity-confirm:${question.id}`] = 'confirmed';
      for (const member of question.members) quantityValues[`quantity-member:${question.id}:${member.id}`] = answer.included_member_ids.includes(member.id) ? 'include' : 'exclude';
    }
    documentQuantityReview(quantityQuestions, quantityValues, equipment.project_id ?? '');
  }
  for (const question of equipment.questions) {
    if (!questionRoles.has(question.role) || typeof question.source_quote !== 'string' || !question.source_quote
      || !original.includes(question.source_quote) || typeof question.label !== 'string' || !question.label.trim()
      || typeof question.id !== 'string' || question.id !== questionIdentity(question.role, question.source_quote, question.label, question.source_context)) {
      throw new Error('Unbelegte Dokument-Rückfrage.');
    }
    if (question.covered_by !== undefined && (!Array.isArray(question.covered_by)
      || question.covered_by.some(reference => typeof reference !== 'string' || !reference))) {
      throw new Error('Ungültige Abdeckungsreferenzen der Gerätegruppe.');
    }
  }
  for (const item of [...equipment.devices, ...equipment.answers]) {
    if (!roles.has(item.role) || !Number.isSafeInteger(item.quantity) || item.quantity < 0 || item.quantity > 1000
      || typeof item.source_quote !== 'string' || !item.source_quote || !original.includes(item.source_quote)
      || typeof item.minimum !== 'boolean') throw new Error('Unbelegte Dokument-Geräte oder ungültige Rückfrageantwort.');
    const label = 'name' in item ? item.name : item.label;
    if (typeof label !== 'string' || !label.trim() || label.length > 120) throw new Error('Ungültiger Gerätename.');
  }
  if (equipment.excluded_questions !== undefined && (!Array.isArray(equipment.excluded_questions) || equipment.excluded_questions.some(id => !equipment.questions.some(question => question.id === id && question.role === 'OTHER')))) throw new Error('Unbelegte ausgeschlossene Dokumentangabe.');
  for (const answer of equipment.answers) {
    const question = equipment.questions.find(question => question.id === answer.id && question.label === answer.label
      && (question.role === answer.role || (question.role === 'OTHER' && answer.role_confirmed && roles.has(answer.role))) && question.source_quote === answer.source_quote);
    if (!question) {
      throw new Error('Die Rückfrageantwort gehört nicht zur belegten Gerätegruppe.');
    }
    if (answer.coverage_confirmed && (!Array.isArray(answer.covered_by) || !answer.covered_by.length || answer.quantity !== 0
      || JSON.stringify([...answer.covered_by].sort()) !== JSON.stringify([...(question.covered_by ?? [])].sort())
      || !answer.covered_by.every(reference => equipment.devices.some(item => item.name === reference && (Boolean(answer.coverage_group_id) || sameDocumentSystem(item.source_context, answer.source_context)))
        || equipment.questions.some(question => question.id === reference && question.id !== answer.id && sameDocumentSystem(question.source_context, answer.source_context))))) {
      throw new Error('Die Abdeckung der Gerätegruppe ist nicht belegt.');
    }
  }
  return equipment;
}

function documentChapterKind(caption: string) {
  const title = caption.normalize('NFKC').replace(/[\u2010-\u2015\u2212]/g, '-').replace(/^\d+(?:\.\d+)*[.)]?\s+/u, '').replace(/:\s*$/u, '').trim();
  return Object.entries(inventoryVocabulary.document_chapters).find(([, pattern]) => new RegExp(`^(?:${pattern})$`, 'iu').test(title))?.[0];
}

/** Match only generic source inventory captions using the same vocabulary and notation as the backend. */
function documentInventoryCaption(caption: string): boolean {
  const number = `(?:\\p{Nd}+|${Object.keys(inventoryVocabulary.count_words).join('|')})`;
  const labels = Object.values(inventoryVocabulary.roles).map(rule => `(?:${rule.nouns})`).join('|')
    + '|' + inventoryVocabulary.roles.ecus.additional_compute;
  let value = caption.replace(/:+$/u, '').trim().toLowerCase()
    .replace(/^\s*\p{Nd}+[.)]\s+/u, '')
    .replace(/([a-zäöü]+)-\/([a-zäöü]+)/gu, '$1$2')
    .replace(/ä/gu, 'ae').replace(/ö/gu, 'oe').replace(/ü/gu, 'ue').replace(/ß/gu, 'ss')
    .replace(/[*_`]/gu, '').trim().replace(/^[-+]\s+/u, '');
  const after = value.match(new RegExp(`^\\s*((?:(?:${inventoryVocabulary.modifiers})\\s+){0,3}(?:${labels}))\\s*[:=]\\s*(${number})\\s*$`, 'u'));
  if (after) value = `${after[2]} ${after[1]}`;
  value = value.replace(/[^a-z0-9]+/gu, ' ').trim().replace(new RegExp(`^${number}\\s+`, 'u'), '');
  const matches = (pattern: string) => new RegExp(`^(?:${pattern})$`, 'u').test(value);
  return matches(inventoryVocabulary.roles.ecus.generic) || matches(inventoryVocabulary.roles.gateways.generic)
    || (matches(inventoryVocabulary.roles.sensors.nouns) && matches(inventoryVocabulary.roles.sensors.generic))
    || (matches(inventoryVocabulary.roles.actuators.nouns) && matches(inventoryVocabulary.roles.actuators.generic));
}

export function documentSourceScope(context: string[]) {
  if (!context.length) return [];
  return ['architecture', 'functions', 'requirements', 'interfaces', 'overview', 'purpose'].includes(documentChapterKind(context.at(-1)!) ?? '') || documentInventoryCaption(context.at(-1)!) ? context.slice(0, -1) : [...context];
}

export function documentSystemScope(context: string[]) {
  const index = context.findIndex(label => documentChapterKind(label) !== undefined || documentInventoryCaption(label));
  return index < 0 ? [...context] : context.slice(0, index);
}

function sameDocumentSystem(left: string[] = [], right: string[] = []) {
  return JSON.stringify(documentSystemScope(left)) === JSON.stringify(documentSystemScope(right));
}

function documentOwnerScopeMatches(owner: string[], fact: string[]) {
  const hostScope = documentSourceScope(owner), factScope = documentSourceScope(fact);
  return JSON.stringify(hostScope) === JSON.stringify(factScope)
    || (hostScope.length > 0 && hostScope.length < factScope.length && hostScope.every((label, index) => factScope[index] === label));
}

export function documentFactIdentity(fact: DocumentFact) {
  return JSON.stringify([fact.kind, fact.source_context ?? [], fact.source_quote, fact.name]);
}

/** Reuse only unique, literal responsibilities already scoped to real hosts. */
export function documentSourceFunctionAssignments(facts: DocumentFact[], owners: {
  name: string; source_context?: string[]; duties: { source_quote: string }[];
}[]) {
  const result: Record<string, string> = {};
  const functions = facts.filter(fact => fact.kind === 'FUNCTION');
  const scopedOwners = (fact: DocumentFact, requireContext = false) => {
    const sharedCitation = functions.some(other => other.name !== fact.name && other.source_quote === fact.source_quote && JSON.stringify(other.source_context ?? []) === JSON.stringify(fact.source_context ?? []));
    return owners.filter(owner => (!requireContext || Boolean(owner.source_context?.length))
      && documentOwnerScopeMatches(owner.source_context ?? [], fact.source_context ?? [])
      && owner.duties.some(duty => duty.source_quote.length >= 3 && fact.source_quote.includes(duty.source_quote) && (!sharedCitation || duty.source_quote.includes(fact.name))));
  };
  for (const fact of functions) {
    let names = [...new Set(scopedOwners(fact).map(owner => owner.name))];
    if (!names.length && fact.source_context?.length && fact.role === 'OTHER' && fact.quantity === null && fact.source_quote.includes(fact.name)) {
      // A chapter overview may repeat an individually declared responsibility.
      // Require an exact source subject and its scoped witness in this system;
      // never infer ownership from a substring, a sole host, or another profile.
      const witnesses = functions.filter(other => other.source_context?.length && other.name === fact.name && other.role === 'OTHER'
        && other.quantity === null && other.source_quote.includes(other.name)
        && sameDocumentSystem(other.source_context, fact.source_context));
      names = [...new Set(witnesses.flatMap(witness => scopedOwners(witness, true).map(owner => owner.name)))];
    }
    if (names.length === 1) result[documentFactIdentity(fact)] = names[0];
  }
  return result;
}

/** Equal labels in separate source systems remain separate participants. */
export function documentParticipantName(item: { source_context?: string[] }, name: string,
  peers: { source_context?: string[]; name?: string; label?: string }[]) {
  const contexts = [...new Map(peers.filter(peer => (peer.name ?? peer.label) === name)
    .map(peer => [JSON.stringify(peer.source_context ?? []), peer.source_context ?? []])).values()];
  const own = item.source_context ?? [];
  if (contexts.length < 2 || !own.length) return name;
  const identityPath = (context: string[]) => {
    const scope = documentSourceScope(context);
    return contexts.some(other => JSON.stringify(other) !== JSON.stringify(context)
      && JSON.stringify(documentSourceScope(other)) === JSON.stringify(scope)) ? context : scope;
  };
  const path = identityPath(own);
  const tokens = (context: string[]) => identityPath(context).map(label => label.match(/^\d+(?:\.\d+)*/)?.[0] ?? label);
  const ownTokens = tokens(own);
  for (let width = 1; width <= ownTokens.length; width += 1) {
    const suffix = ownTokens.slice(-width).join('/');
    if (!contexts.some(other => JSON.stringify(other) !== JSON.stringify(own) && tokens(other).slice(-width).join('/') === suffix)) return `${name} [${suffix}]`;
  }
  return `${name} [${JSON.stringify(path)}]`;
}

/** Counts describe source facts; they never confirm hardware quantities. */
export function documentEvidenceCounts(equipment: ReviewedDocumentEquipment) {
  const facts = equipment.facts ?? [];
  const requirements = facts.filter(item => item.kind === 'REQUIREMENT');
  // Normalize only the comparison key; literal quotes remain untouched.
  const ids = new Set(requirements.flatMap(item => item.source_quote.normalize('NFKC').replace(/[\u2010-\u2015\u2212\ufe63\uff0d]/g, '-').match(/\bREQ[-_][\w-]+/g) ?? []));
  return { devices: facts.filter(item => item.kind === 'INSTANCE' || item.kind === 'CATEGORY').length,
    functions: facts.filter(item => item.kind === 'FUNCTION').length,
    requirements: requirements.length, requirementIds: ids.size, total: facts.length };
}

/** Project saved detected keys only through an unambiguous registered identity. */
export function projectCommunicationEditIdentities(
  values: Record<string, string>,
  technologies: Array<{ id: string; label?: string; aliases?: string[] }>,
) {
  const owners = new Map<string, Set<string>>();
  for (const technology of technologies) {
    for (const text of [technology.id, technology.label ?? '', ...(technology.aliases ?? [])]) {
      const key = compact(text);
      if (!key) continue;
      const ids = owners.get(key) ?? new Set<string>();
      ids.add(technology.id); owners.set(key, ids);
    }
  }
  const keysById: Record<string, string[]> = {};
  for (const key of Object.keys(values)) {
    if (!key.startsWith('detected:')) continue;
    const candidates = owners.get(compact(key.slice('detected:'.length)));
    if (candidates?.size !== 1) continue;
    const id = [...candidates][0];
    (keysById[id] ??= []).push(key);
  }
  const projected: Record<string, { value?: string; keys: string[]; conflict: boolean }> = {};
  for (const technology of technologies) {
    const keys = [...(Object.hasOwn(values, technology.id) ? [technology.id] : []), ...(keysById[technology.id] ?? [])];
    const distinct = new Set(keys.map(key => values[key]));
    projected[technology.id] = { value: distinct.size === 1 ? values[keys[0]] : undefined, keys, conflict: distinct.size > 1 };
  }
  return projected;
}
