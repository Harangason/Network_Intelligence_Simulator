// Regression definitions only; execution is deferred by the user's coding-only scope.
import test from 'node:test';
import assert from 'node:assert/strict';
import { engineeringDraftContents, engineeringDraftFunctions, sourceCommunicationDeclarations } from './engineering-draft.ts';
import { documentFactIdentity } from './document-clarification.ts';
import { extractEngineeringSpecification } from './engineering-specification.ts';
import { prepareEngineeringChains } from './functional-device-design.ts';

function chain(hardware, signal, extra = {}) {
  return { hardware_name: hardware, hardware_description: hardware, device_type: 'PLC',
    function_name: 'Control', function_description: 'Declared control', interface_name: 'Port', interface_type: 'CAN_FD',
    message_name: 'ProcessData', message_id_hex: '0x188', direction: 'tx', cycle_ms: 20, dlc: 8,
    signal_name: signal, signal_display_name: signal, start_bit: 0, length_bits: 8, byte_order: 'little_endian',
    data_type: 'unsigned', factor: 1, offset_value: 0, domain: 'industrial_automation', ...extra };
}

test('one shared draft retains ordinary functions, packed messages and every signal', () => {
  const chains = [chain('PLC_A', 'Speed'), chain('PLC_A', 'State', { start_bit: 8 }), chain('PLC_B', 'Speed')];
  const before = structuredClone(chains);
  const draft = engineeringDraftContents({ chains });
  assert.equal(draft.functions.length, 2);
  assert.equal(draft.messages.length, 2);
  assert.equal(draft.signals.length, 3);
  assert.deepEqual(engineeringDraftFunctions(chains).find(fn => fn.hardware === 'PLC_A').signals, ['Speed', 'State']);
  assert.equal(draft.signals.every(signal => signal.state === 'PROPOSED'), true);
  assert.deepEqual(chains, before);
});

test('all explicit functions/messages/signals survive without a generic Status substitute', () => {
  const declarations = sourceCommunicationDeclarations(`Funktion: Regelung
Nachricht: ProcessData
Signale: Speed, State
Funktion: Diagnose
Nachricht: DiagData
Signal: Code`.split('\n'));
  const chains = [chain('PLC_A', 'PLC_AStatus', { configuration: { source_communication_declarations: declarations } })];
  const draft = engineeringDraftContents({ chains });
  assert.deepEqual(draft.functions.map(row => row.name), ['Regelung', 'Diagnose']);
  assert.deepEqual(draft.messages.map(row => row.name), ['ProcessData', 'DiagData']);
  assert.deepEqual(draft.signals.map(row => row.name), ['Speed', 'State', 'Code']);
  assert.equal(draft.signals.some(row => row.encoding), false);
  assert.equal(draft.messages.every(row => row.consumers.length === 0 && row.state === 'SOURCE'), true);
  assert.equal(draft.findings.length, 1);
  assert.deepEqual(prepareEngineeringChains(chains, 'industrial_automation'), chains);
});

test('ambiguous lists do not attach subsequent signals to the last listed function or message', () => {
  const declarations = sourceCommunicationDeclarations('Funktionen: Regeln, Überwachen\nNachrichten: A, B\nSignale: X, Y'.split('\n'));
  const signals = declarations.filter(row => row.kind === 'SIGNAL');
  assert.equal(signals.length, 2);
  assert.equal(signals.every(row => row.function_name === undefined && row.message_name === undefined), true);
  assert.equal(declarations.filter(row => row.kind === 'FUNCTION').length, 2);
});

test('hardware port and system boundaries preserve equal message and signal names', () => {
  const draft = engineeringDraftContents({ chains: [
    chain('PLC_A [Plant1]', 'Value'), chain('PLC_A [Plant2]', 'Value'),
    chain('PLC_A [Plant1]', 'Value', { interface_name: 'OtherPort' }),
  ] });
  assert.equal(draft.messages.length, 3);
  assert.equal(draft.signals.length, 3);
  assert.equal(draft.interfaceCount, 3);
});

test('passive data and receive-only ports do not become artificial Functions or messages', () => {
  const draft = engineeringDraftContents({ chains: [
    chain('Probe', 'Temperature', { device_type: 'SensorController', device_class: 1 }),
    chain('Receiver', '', { function_name: '', message_name: '', configuration: { reference_receive_only: true } }),
  ] });
  assert.equal(draft.functions.length, 0);
  assert.equal(draft.messages.length, 1);
  assert.equal(draft.signals.length, 1);
});

test('reference functions retain local dependencies separately from transport payloads', () => {
  const facts = ['Acquisition', 'Control'].map(name => ({ kind: 'FUNCTION', role: 'OTHER', name,
    quantity: null, source_quote: 'Function: ' + name, source_context: ['PLC_A'] }));
  const spec = {
    chains: [chain('PLC_A', 'Output', { configuration: { reference_design_id: 'design1', reference_device_id: 'd1',
      reference_port_id: 'p1', reference_function_fact_id: 'F1', reference_communication_id: 'c1' } })],
    reference_design: { design_id: 'design1', status: 'ACCEPTED', original_facts: facts,
      fact_id_map: { F1: documentFactIdentity(facts[0]), F2: documentFactIdentity(facts[1]) },
      proposal: { devices: [{ id: 'd1', name: 'PLC_A' }], functions: [
        { source_fact_id: 'F1', executor_device_ids: ['d1'], realization: 'ATOMIC' },
        { source_fact_id: 'F2', executor_device_ids: ['d1'], realization: 'ATOMIC' },
      ], functional_dependencies: [{ id: 'local1', executor_device_id: 'd1', producer_fact_id: 'F1',
        consumer_fact_ids: ['F2'], signal_name: 'Sample', encoding: { length_bits: 16 }, rationale: 'Local input' }] } },
  };
  const draft = engineeringDraftContents(spec);
  assert.equal(draft.functions.length, 2);
  assert.equal(draft.messages.length, 1);
  assert.equal(draft.signals.length, 2);
  assert.equal(draft.localDataCount, 1);
  const local = draft.signals.find(row => row.local);
  assert.equal(local.messageId, undefined);
  assert.deepEqual(draft.functions.find(row => row.name === 'Control').inputs, [local.id]);
  assert.equal(draft.functions.find(row => row.name === 'Acquisition').outputs.length, 2);
});

test('function sections stop before communication declarations and retain all source names', () => {
  const spec = extractEngineeringSpecification(`Controller: PLC_A
Anschluss: CAN-FD
Funktionen:
- Acquisition
- Control
Nachrichten:
- ProcessData
Signale:
- Temperature
- Status`, {}, 'industrial_automation', false, { preview: true, sourceOnly: true });
  const duties = spec.chains[0].configuration.source_scoped_functions;
  assert.deepEqual(duties.map(row => row.name), ['Acquisition', 'Control']);
  assert.equal(spec.unresolvedCommunication.length, 1);
  const draft = engineeringDraftContents(spec);
  assert.deepEqual(draft.signals.map(row => row.name), ['Temperature', 'Status']);
});

test('structural example scope excludes sample declarations but preserves a later real same-name signal', () => {
  const declarations = sourceCommunicationDeclarations([
    '# Source',
    '## 3. Beispiel Temperatursensor',
    'Funktion: ExampleDuty',
    'Nachricht: ExampleMessage',
    'Signale: `Temperature`, MotorRPM',
    '### Beispielwerte',
    'Signal: NestedExampleOnly',
    '## 4. Neue Anforderungen',
    'Signal: `Temperature`',
  ]);
  assert.deepEqual(declarations.map(row => [row.kind, row.name]), [['SIGNAL', '`Temperature`']]);
  assert.equal(declarations[0].function_name, undefined);
  assert.equal(declarations[0].message_name, undefined);
});

test('markdown declaration headings remain source facts outside example scope', () => {
  const declarations = sourceCommunicationDeclarations([
    '## Signal: RequiredAlone',
    '## Beispiel Sensorreferenz',
    'Funktion: ExampleDuty',
    '## Signal: RequiredAfterExample',
    '## Funktion: ControllerLogic',
    '## Nachricht: ProcessFrame',
    '## Signal: BoundField',
  ]);
  assert.deepEqual(declarations.map(row => [row.kind, row.name]), [
    ['SIGNAL', 'RequiredAlone'],
    ['SIGNAL', 'RequiredAfterExample'],
    ['FUNCTION', 'ControllerLogic'],
    ['MESSAGE', 'ProcessFrame'],
    ['SIGNAL', 'BoundField'],
  ]);
  assert.equal(declarations[0].function_name, undefined);
  assert.equal(declarations[1].function_name, undefined);
  assert.equal(declarations[1].message_name, undefined);
  assert.equal(declarations[4].function_name, 'ControllerLogic');
  assert.equal(declarations[4].message_name, 'ProcessFrame');
});

test('a real heading signal after an example remains visible and unresolved', () => {
  const spec = extractEngineeringSpecification(`Controller: PLC_A
Anschluss: CAN-FD
## Beispiel Sensorreferenz
Signal: ExampleOnly
## Signal: Required
`, {}, 'industrial_automation', false, { preview: true, sourceOnly: true });
  const declarations = spec.chains.flatMap(chain => chain.configuration.source_communication_declarations ?? []);
  assert.deepEqual(declarations.filter(row => row.kind === 'SIGNAL').map(row => row.name), ['Required']);
  assert.equal(spec.unresolvedCommunication.length, 1);
});

test('sample and communication headings do not cut source context at blank-line boundaries', () => {
  const prompts = [
    `Controller: PLC_A\nAnschluss: CAN-FD\n\n## 3. Beispiel Sensorreferenz\nSignal: ExampleOnly\n## Signal: Required\n`,
    `Controller: PLC_A\nAnschluss: CAN-FD\n\n### Signale:\n- Required\n`,
    `Controller: PLC_A\nAnschluss: CAN-FD\n\n### **Signale:**\n- Required\n`,
    `Controller: PLC_A\nAnschluss: CAN-FD\n\n## Anforderungen\n\n### 3.1 Beispiel Sensorreferenz\nSignal: ExampleOnly\n\n### Signale:\n- Required\n`,
  ];
  for (const prompt of prompts) {
    const spec = extractEngineeringSpecification(prompt, {}, 'industrial_automation', false, { preview: true, sourceOnly: true });
    const declarations = spec.chains.flatMap(chain => chain.configuration.source_communication_declarations ?? []);
    assert.deepEqual(declarations.filter(row => row.kind === 'SIGNAL').map(row => row.name), ['Required']);
    assert.equal(spec.unresolvedCommunication.length, 1);
  }
});

test('communication headings do not merge equal device names across system scopes', () => {
  const spec = extractEngineeringSpecification(`## Assembly North\nController: PLC_A\nAnschluss: CAN-FD\n### Signal: Required\n## Assembly South\nController: PLC_A\nAnschluss: CAN-FD\n`, {}, 'industrial_automation', false, { preview: true, sourceOnly: true });
  assert.equal(spec.chains.length, 2);
  assert.equal(new Set(spec.chains.map(chain => chain.hardware_name)).size, 2);
  const north = spec.chains.find(chain => chain.configuration.source_context?.includes('Assembly North'));
  const south = spec.chains.find(chain => chain.configuration.source_context?.includes('Assembly South'));
  assert.ok(north);
  assert.ok(south);
  assert.deepEqual(north.configuration.source_communication_declarations?.filter(row => row.kind === 'SIGNAL').map(row => row.name), ['Required']);
  assert.equal((south.configuration.source_communication_declarations ?? []).some(row => row.kind === 'SIGNAL'), false);
  assert.equal(spec.unresolvedCommunication.length, 1);
});
