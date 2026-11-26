/** DE: Quellengebundene Leseprojektion des vorhandenen Wizardentwurfs.
 * EN: Source-bound read projection of the existing wizard draft, without writes.
 * Draft counts never assert persisted objects, execution or hardware evidence. */
import type { ExtractedEngineeringChain, ExtractedEngineeringSpecification } from './engineering-specification.ts';
import { conciseGeneratedName } from '../../engineering/lib/engineering-names.ts';
import { documentFactIdentity, type ReviewedDocumentEquipment } from './document-clarification.ts';
import type { DocumentIntakeProposal } from './engineering-agent.ts';

export type DraftState = 'SOURCE' | 'PROPOSED' | 'REVIEWED';
export type DraftFunction = {
  id: string; name: string; hardware: string; state: DraftState; source?: string;
  realization?: string; inputs: string[]; outputs: string[];
};
export type DraftMessage = {
  id: string; name: string; hardware: string; interfaceName: string;
  state: DraftState; functionId?: string; signals: string[]; consumers: string[]; source?: string;
};
export type DraftSignal = {
  id: string; name: string; hardware: string; state: DraftState;
  messageId?: string; functionId?: string; consumerFunctionIds: string[];
  local: boolean; source?: string; encoding?: Record<string, unknown>;
};
export type SourceCommunicationDeclaration = {
  kind: 'FUNCTION' | 'MESSAGE' | 'SIGNAL'; name: string;
  function_name?: string; message_name?: string; source_quote: string;
};
type Row = Record<string, unknown>;
const record = (value: unknown): Row => value && typeof value === 'object' && !Array.isArray(value) ? value as Row : {};
const rows = (value: unknown): Row[] => Array.isArray(value) ? value.map(record) : [];
const strings = (value: unknown): string[] => Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
const key = (...parts: unknown[]) => JSON.stringify(parts);
const text = (value: unknown) => typeof value === 'string' ? value : '';
const unique = (values: string[]) => [...new Set(values)];

const SOURCE_COMMUNICATION_KINDS = { funktion: 'FUNCTION', function: 'FUNCTION', funktionen: 'FUNCTION', functions: 'FUNCTION',
  nachricht: 'MESSAGE', message: 'MESSAGE', nachrichten: 'MESSAGE', messages: 'MESSAGE',
  signal: 'SIGNAL', signale: 'SIGNAL', signals: 'SIGNAL' } as const;
const SOURCE_COMMUNICATION_HEAD = /^(Funktion(?:en)?|Functions?|Nachricht(?:en)?|Messages?|Signale?|Signals?)\s*:\s*(.*)$/iu;
const SOURCE_COMMUNICATION_BOLD_HEAD = /\*\*(Funktion(?:en)?|Functions?|Nachricht(?:en)?|Messages?|Signale?|Signals?)(:?)\*\*/iu;

function structuralHeadingTitle(value: string): string {
  return value.trim().replace(/^#{1,6}\s+/, '').replace(/\s+#+\s*$/, '').trim();
}

/** A heading starts an illustrative source scope only when the structural title begins with Beispiel. */
export function isSourceExampleHeading(value: string): boolean {
  const title = structuralHeadingTitle(value);
  return /^(?:\d+(?:\.\d+)*[.)]?\s*)?Beispiel(?:\s|:|$)/iu.test(title);
}

/** Reuse the parser's exact declaration grammar when building document system scopes and section boundaries. */
export function sourceCommunicationHeadingKind(value: string): SourceCommunicationDeclaration['kind'] | undefined {
  const title = structuralHeadingTitle(value).replace(SOURCE_COMMUNICATION_BOLD_HEAD, '$1$2');
  const match = title.match(SOURCE_COMMUNICATION_HEAD);
  return match ? SOURCE_COMMUNICATION_KINDS[match[1].toLowerCase() as keyof typeof SOURCE_COMMUNICATION_KINDS] : undefined;
}

/** Read explicit labels only. Missing bindings/encoding stay open for the planner.
 * Lists preserve each item; prose is never split at words such as "und". */
export function sourceCommunicationDeclarations(lines: string[]): SourceCommunicationDeclaration[] {
  const result: SourceCommunicationDeclaration[] = [];
  let currentFunction: string | undefined;
  let currentMessage: string | undefined;
  let functionListCount = 0;
  let messageListCount = 0;
  let section: SourceCommunicationDeclaration['kind'] | undefined;
  const headingStack: { level: number; example: boolean }[] = [];
  for (const original of lines) {
    const heading = original.trim().match(/^(#{1,6})\s+(.+?)\s*$/);
    if (heading) {
      const level = heading[1].length;
      let exampleBoundary = false;
      while (headingStack.length && headingStack.at(-1)!.level >= level) {
        if (headingStack.pop()!.example) exampleBoundary = true;
      }
      const title = heading[2].replace(/\s+#+\s*$/, '').trim();
      const exampleHeading = isSourceExampleHeading(title);
      if (exampleHeading) exampleBoundary = true;
      headingStack.push({ level, example: exampleHeading });
      if (exampleBoundary) {
        currentFunction = undefined; currentMessage = undefined; functionListCount = 0; messageListCount = 0;
      }
      section = undefined;
      if (headingStack.some(item => item.example)) continue;
    }
    if (headingStack.some(item => item.example)) continue;
    const line = original.trim().replace(/^[-*]\s+/, '').replace(/^#{1,6}\s+/, '')
      .replace(/\*\*(Funktion(?:en)?|Functions?|Nachricht(?:en)?|Messages?|Signale?|Signals?)(:?)\*\*/iu, '$1$2');
    const match = line.match(SOURCE_COMMUNICATION_HEAD);
    let kind = match ? SOURCE_COMMUNICATION_KINDS[match[1].toLowerCase() as keyof typeof SOURCE_COMMUNICATION_KINDS] : undefined;
    let value = match?.[2].trim();
    if (kind) {
      section = kind;
      if (kind === 'FUNCTION') { currentFunction = undefined; currentMessage = undefined; functionListCount = 0; }
      if (kind === 'MESSAGE') { currentMessage = undefined; messageListCount = 0; }
      if (!value) continue;
    } else if (section && /^\s*[-*]\s+/.test(original) && line && !/^[^:]+:/.test(line)) {
      kind = section; value = line;
    } else {
      if (line && (/^[^:]+:\s*/u.test(line) || /^#{1,6}\s+/u.test(original.trim()))) {
        section = undefined;
        if (/^(?:Aufgaben|Tasks|Responsibilities|Schnittstellen|Interfaces|Anschlüsse|Anforderungen|Requirements|Plattform|Platform)\s*:/iu.test(line)) {
          currentFunction = undefined; currentMessage = undefined;
        }
      }
      continue;
    }
    if (!kind || !value) continue;
    const plural = match && /^(?:Funktionen|Functions|Nachrichten|Messages|Signale|Signals)$/iu.test(match[1]);
    for (const name of (plural ? value!.split(/[,;]/u) : [value!]).map(value => value.trim()).filter(Boolean)) {
      if (kind === 'FUNCTION') {
        functionListCount++;
        currentFunction = functionListCount === 1 ? name : undefined;
        currentMessage = undefined;
      }
      if (kind === 'MESSAGE') {
        messageListCount++;
        currentMessage = messageListCount === 1 ? name : undefined;
      }
      result.push({ kind, name, function_name: currentFunction, message_name: currentMessage, source_quote: original.trim() });
    }
  }
  return [...new Map(result.map(row => [key(row.kind, row.function_name, row.message_name, row.name), row])).values()];
}

/** A view only: reuse the source and reference identities; never infer recipients. */
export function engineeringDraftContents(spec: Pick<ExtractedEngineeringSpecification, 'chains' | 'reference_design'>,
  equipment?: ReviewedDocumentEquipment | null) {
  const functions = new Map<string, DraftFunction>();
  const messages = new Map<string, DraftMessage>();
  const signals = new Map<string, DraftSignal>();
  const interfaces = new Set<string>();
  const findings = new Set<string>();
  const aliases = new Map<string, string>();
  const reference = record(spec.reference_design);
  const plan = record(reference.proposal);
  const devices = new Map(rows(plan.devices).map(row => [text(row.id), text(row.name)]));
  const factMap = record(reference.fact_id_map);
  const originalFacts = (reference.original_facts ?? []) as DocumentIntakeProposal['interpretation']['components'];
  const facts = new Map(originalFacts.map(row => [documentFactIdentity(row), row]));
  // original_facts use document identities, addressed by the plan's fact map.
  const fact = (id: string) => facts.get(text(factMap[id]));
  const referenceFunctions = new Map<string, string[]>();
  const sourceFunctions = new Map<string, string[]>();
  const addFunction = (id: string, name: string, hardware: string, state: DraftState, source?: string, realization?: string) => {
    if (!functions.has(id)) functions.set(id, { id, name, hardware, state, source, realization, inputs: [], outputs: [] });
    return id;
  };
  for (const row of rows(plan.functions)) {
    const factId = text(row.source_fact_id);
    const source = fact(factId);
    const hosts = strings(row.executor_device_ids);
    const ids = (hosts.length ? hosts : ['']).map(host => {
      const hardware = devices.get(host) ?? host;
      return addFunction(key('reference-function', reference.design_id, factId, host),
        text(source?.name) || factId, hardware, 'REVIEWED', text(source?.source_quote) || text(row.rationale), text(row.realization));
    });
    referenceFunctions.set(factId, ids);
  }
  if (!spec.reference_design) for (const row of equipment?.facts ?? []) {
    if (row.kind !== 'FUNCTION') continue;
    const identity = documentFactIdentity(row);
    const hardware = equipment?.function_assignments?.[identity] ?? '';
    const id = addFunction(key('source-function', identity), row.name, hardware, 'SOURCE', row.source_quote);
    const scope = key(hardware, row.name);
    sourceFunctions.set(scope, [...(sourceFunctions.get(scope) ?? []), id]);
  }
  for (const chain of spec.chains) {
    const config = record(chain.configuration);
    const hardware = chain.hardware_name;
    const identity = config.reference_device_id ?? hardware;
    if (chain.interface_name && !config.reference_no_port)
      interfaces.add(key(identity, config.reference_port_id ?? chain.interface_name, chain.transport_network_ref));
    const declarations = rows(config.source_communication_declarations);
    const hasDeclarations = declarations.some(row => row.kind === 'MESSAGE' || row.kind === 'SIGNAL');
    for (const duty of rows(config.source_scoped_functions)) {
      const name = text(duty.name);
      if (!name) continue;
      const id = config.reference_design_id
        ? referenceFunctions.get(text(duty.source_fact_id))?.find(id => functions.get(id)?.hardware === hardware)
          ?? addFunction(key('reference-function', config.reference_design_id, duty.source_fact_id, identity), name, hardware, 'REVIEWED', text(duty.source_quote), 'ATOMIC')
        : sourceFunctions.get(key(hardware, name))?.length === 1 ? sourceFunctions.get(key(hardware, name))![0]
          : addFunction(key('function', identity, name), name, hardware, 'SOURCE', text(duty.source_quote));
      if (config.reference_design_id && !referenceFunctions.has(text(duty.source_fact_id)))
        referenceFunctions.set(text(duty.source_fact_id), [id]);
      if (id) aliases.set(key(identity, conciseGeneratedName('Function', `${hardware}_${name}`)), id);
    }
    for (const declaration of declarations.filter(row => row.kind === 'FUNCTION')) {
      const name = text(declaration.name);
      const id = aliases.get(key(identity, conciseGeneratedName('Function', `${hardware}_${name}`)))
        ?? addFunction(key('function', identity, name), name, hardware, 'SOURCE', text(declaration.source_quote));
      aliases.set(key(identity, conciseGeneratedName('Function', `${hardware}_${name}`)), id);
    }
    if (hasDeclarations) {
      // An incomplete original declaration is visible, never replaced by Status.
      for (const declaration of declarations.filter(row => row.kind === 'MESSAGE')) {
        const functionId = declaration.function_name
          ? aliases.get(key(identity, conciseGeneratedName('Function', `${hardware}_${declaration.function_name}`))) : undefined;
        const id = key('declared-message', identity, declaration.function_name ?? '', declaration.name);
        if (!messages.has(id)) messages.set(id, { id, name: text(declaration.name), hardware, interfaceName: chain.interface_name,
          functionId, signals: [], consumers: [], state: 'SOURCE', source: text(declaration.source_quote) });
      }
      for (const declaration of declarations.filter(row => row.kind === 'SIGNAL')) {
        const messageId = declaration.message_name
          ? key('declared-message', identity, declaration.function_name ?? '', declaration.message_name) : undefined;
        const functionId = declaration.function_name
          ? aliases.get(key(identity, conciseGeneratedName('Function', `${hardware}_${declaration.function_name}`))) : undefined;
        const id = key('declared-signal', identity, functionId, messageId, declaration.name);
        signals.set(id, { id, name: text(declaration.name), hardware, functionId, messageId, state: 'SOURCE',
          consumerFunctionIds: [], local: false, source: text(declaration.source_quote) });
        const message = messageId ? messages.get(messageId) : undefined;
        if (message) message.signals = unique([...message.signals, id]);
        if (functionId && functions.has(functionId)) functions.get(functionId)!.outputs = unique([...functions.get(functionId)!.outputs, id]);
      }
      findings.add(`${hardware}: Quellenangaben zu Nachrichten und Signalen benötigen noch eine geprüfte Kodierung sowie Sender-/Empfängerbindung.`);
      continue;
    }
    let functionId = config.reference_function_fact_id
      ? referenceFunctions.get(text(config.reference_function_fact_id))?.find(id => functions.get(id)?.hardware === hardware)
      : aliases.get(key(identity, chain.function_name));
    const explicitFunctions = rows(config.source_scoped_functions).length > 0;
    const mayHaveFunction = !chain.device_class || chain.device_class >= 3;
    if (!functionId && chain.function_name && !config.reference_design_id && !explicitFunctions && mayHaveFunction
        && (!['SensorController', 'ActuatorController', 'Gateway'].includes(chain.device_type) || (chain.device_class ?? 0) >= 3)) {
      functionId = addFunction(key('function', identity, chain.function_name), chain.function_name, hardware, 'PROPOSED');
    }
    if (config.reference_receive_only || !chain.message_name || !chain.signal_name) continue;
    const state: DraftState = config.reference_design_id ? 'REVIEWED' : 'PROPOSED';
    const messageId = key('message', identity, config.reference_port_id ?? chain.interface_name, chain.transport_network_ref, chain.message_name);
    const signalId = key('signal', messageId, config.reference_communication_id ?? chain.signal_name, chain.start_bit);
    const communication = record(config.reference_communication);
    const consumerFunctions = strings(communication.consumer_fact_ids).flatMap(id => referenceFunctions.get(id) ?? [])
      .filter(id => strings(chain.communication?.consumers).includes(functions.get(id)!.hardware));
    const message = messages.get(messageId) ?? { id: messageId, name: chain.message_name, hardware, interfaceName: chain.interface_name,
      functionId, signals: [], consumers: strings(chain.communication?.consumers), state };
    message.signals = unique([...message.signals, signalId]);
    messages.set(messageId, message);
    signals.set(signalId, { id: signalId, name: chain.signal_display_name || chain.signal_name, hardware, messageId,
      functionId, consumerFunctionIds: consumerFunctions, local: false, state,
      encoding: { length_bits: chain.length_bits, start_bit: chain.start_bit, data_type: chain.data_type,
        byte_order: chain.byte_order, factor: chain.factor, offset_value: chain.offset_value,
        unit: chain.unit, min_value: chain.min_value, max_value: chain.max_value, semantic: chain.semantic, data: chain.data } });
    if (functionId) functions.get(functionId)!.outputs = unique([...functions.get(functionId)!.outputs, signalId]);
    for (const id of consumerFunctions) functions.get(id)!.inputs = unique([...functions.get(id)!.inputs, signalId]);
  }
  for (const dependency of rows(plan.functional_dependencies)) {
    const hardware = devices.get(text(dependency.executor_device_id)) ?? '';
    const producer = referenceFunctions.get(text(dependency.producer_fact_id))?.find(id => functions.get(id)?.hardware === hardware);
    const consumers = strings(dependency.consumer_fact_ids).flatMap(id => referenceFunctions.get(id) ?? [])
      .filter(id => functions.get(id)?.hardware === hardware);
    const id = key('local-data', reference.design_id, dependency.id);
    signals.set(id, { id, name: text(dependency.signal_name), hardware, state: 'REVIEWED', functionId: producer,
      consumerFunctionIds: consumers, local: true, source: text(dependency.rationale), encoding: record(dependency.encoding) });
    if (producer) functions.get(producer)!.outputs = unique([...functions.get(producer)!.outputs, id]);
    for (const consumer of consumers) functions.get(consumer)!.inputs = unique([...functions.get(consumer)!.inputs, id]);
  }
  const signalRows = [...signals.values()];
  return { functions: [...functions.values()], messages: [...messages.values()], signals: signalRows,
    interfaceCount: interfaces.size, localDataCount: signalRows.filter(row => row.local).length, findings: [...findings] };
}

/** Preserve the old tree shape, using the same complete projection as step 5. */
export function engineeringDraftFunctions(chains: ExtractedEngineeringChain[]) {
  const draft = engineeringDraftContents({ chains });
  const signals = new Map(draft.signals.map(row => [row.id, row]));
  const treeName = (row: DraftFunction) => {
    if (row.state === 'PROPOSED' || !row.hardware) return row.name;
    const prefix = `${row.hardware}_`;
    return conciseGeneratedName('Function', row.name.startsWith(prefix) ? row.name : `${prefix}${row.name}`);
  };
  return draft.functions.map(row => ({
    hardware: row.hardware, name: treeName(row), signals: row.outputs.map(id => signals.get(id)!.name),
  }));
}
