import test from 'node:test';
import assert from 'node:assert/strict';
import { wizardDocumentAnalysisRequired } from './engineering-specification.ts';
import { extractEngineeringSpecification } from './engineering-specification.ts';

test('literal multiline role declarations retain the deterministic device path', () => {
  const source = 'Controller: Control1\nSensor: Temperature1\nAktor: Fan1';
  assert.equal(wizardDocumentAnalysisRequired(source, 0, false), false);
  const spec = extractEngineeringSpecification(source, {}, 'custom', false, {preview:true});
  assert.deepEqual([...new Set(spec.chains.map(row=>row.hardware_name))].sort(), ['Control1','Fan1','Temperature1']);
  assert.equal(wizardDocumentAnalysisRequired(source+'\n- Geräteanschlüsse: {"Temperature1":"I2C"}',0,false),false);
});

test('attachments and explicit source-review requirements never inherit a literal-list exemption', () => {
  const source = 'Controller: Control1\nSensor: Temperature1';
  assert.equal(wizardDocumentAnalysisRequired(source,1,false),true);
  assert.equal(wizardDocumentAnalysisRequired(source,0,true),true);
});

test('prose, functional constraints, headings and ambiguous declarations stay on full source analysis', () => {
  for (const extra of ['Temperatur darf 80 Grad nicht überschreiten.', 'Funktion: Regelung',
    '# Systemanforderungen','Sensor: Temperature1 oder Pressure1', 'Sensor: X, Y', 'Sensor:']) {
    assert.equal(wizardDocumentAnalysisRequired('Controller: Control1\n'+extra,0,false),true,extra);
  }
  assert.equal(wizardDocumentAnalysisRequired('Vollständige Quelle\n100 Sensoren und 100 Aktoren',0,false),true);
});

test('ordinary one-line commands and whitespace do not acquire document work', () => {
  assert.equal(wizardDocumentAnalysisRequired('Erstelle ein Projekt mit einem Controller und einem Sensor.',0,false),false);
  assert.equal(wizardDocumentAnalysisRequired('  ',0,false),false);
  assert.equal(wizardDocumentAnalysisRequired('Controller: Control1\r\nSensor: Temperature1\r\n',0,false),false);
});


import { readFileSync } from 'node:fs';
import vm from 'node:vm';

test('source planning waits for blur and cancels its pending timer when the input refocuses', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const timerCall = "const timer = window.setTimeout(() => { void referenceAction(false, 'REAL_PROJECT'); }, 700);";
  const timer = component.indexOf(timerCall);
  const effect = component.lastIndexOf('  useEffect(() => {', timer);
  const end = component.indexOf('  }, [', timer);
  const dependencyEnd = component.indexOf(']);', end);
  assert.ok(timer > 0 && effect > 0 && end > timer && dependencyEnd > end);
  assert.match(component.slice(end, dependencyEnd), /documentInputFocused/);
  const body = component.slice(effect + '  useEffect(() => {'.length, end);
  const timers = new Map();
  const cleared = [];
  const actions = [];
  let nextId = 0;
  const base = {
    resumePassive: false,
    phase: 'questionnaire', documentInputFocused: false, activeDocumentEquipment: { facts: [] }, referenceExample: false,
    plannedEquipment: { sourcePlanningRequired: true }, effectiveBusy: false, communicationSystemReady: true,
    domainMismatch: false, domainMismatchAccepted: false, currentReference: null,
    sourcePlanAttemptRef: { current: null }, referenceSignature: 'source-a',
    referenceAction: (...args) => actions.push(args),
    window: { setTimeout(fn, ms) { const id = ++nextId; timers.set(id, { fn, ms }); return id; },
      clearTimeout(id) { cleared.push(id); timers.delete(id); } },
  };
  const runEffect = values => vm.runInNewContext(`(()=>{${body}
})()`, { ...base, ...values });
  assert.equal(runEffect({ resumePassive: true }), undefined);
  assert.equal(timers.size, 0, 'opening a saved draft never starts source planning');
  assert.equal(runEffect({ documentInputFocused: true }), undefined);
  assert.equal(timers.size, 0);
  const firstCleanup = runEffect({ documentInputFocused: false });
  assert.equal(timers.size, 1);
  const pendingId = [...timers.keys()][0];
  assert.equal(timers.get(pendingId).ms, 700);
  firstCleanup(); // React cleanup before the focus-state rerender.
  assert.deepEqual(cleared, [pendingId]);
  assert.equal(timers.size, 0);
  assert.equal(runEffect({ documentInputFocused: true }), undefined);
  assert.equal(timers.size, 0);
  const blurCleanup = runEffect({ documentInputFocused: false });
  assert.equal(timers.size, 1);
  const [blurId] = timers.keys();
  timers.get(blurId).fn();
  assert.deepEqual(actions, [[false, 'REAL_PROJECT']]);
  blurCleanup();
  assert.equal(timers.size, 0);
});
