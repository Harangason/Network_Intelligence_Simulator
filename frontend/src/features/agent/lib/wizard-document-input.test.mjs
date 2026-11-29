import test from 'node:test';
import assert from 'node:assert/strict';
import { invalidateRestoredReferenceFailure, referenceInputSignature, referenceSignatureMatches } from './reference-signature.ts';
import { wizardDocumentAnalysisRequired } from './engineering-specification.ts';
import { documentRequestSource, restoredDocumentSourceEditIntent, restoredDocumentSourceEditIsCurrent } from './document-clarification.ts';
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
import ts from 'typescript';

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
  const referenceInput = { project: 'project-a', mode: 'full', originalSource: 'Neutral source',
    equipment: { facts: [{ id: 'f1', details: { a: 1, b: 2 } }] }, parts: ['', [], '', false, {}, {}, 'general', [], ''] };
  const base = {
    resumePassive: false, passiveSourceAutomationBlocked: false,
    phase: 'questionnaire', documentInputFocused: false, activeDocumentEquipment: { facts: [] }, referenceExample: false,
    plannedEquipment: { sourcePlanningRequired: true }, effectiveBusy: false, communicationSystemReady: true,
    domainMismatch: false, domainMismatchAccepted: false, currentReference: null,
    sourcePlanAttemptRef: { current: null }, referenceSignature: referenceInputSignature(referenceInput),
    referenceInput, referenceSignatureMatches,
    referenceAction: (...args) => actions.push(args),
    window: { setTimeout(fn, ms) { const id = ++nextId; timers.set(id, { fn, ms }); return id; },
      clearTimeout(id) { cleared.push(id); timers.delete(id); } },
  };
  const runEffect = values => vm.runInNewContext(`(()=>{${body}
})()`, { ...base, ...values });
  assert.equal(runEffect({ resumePassive: true, passiveSourceAutomationBlocked: true }), undefined);
  assert.equal(timers.size, 0, 'opening a saved draft never starts source planning');
  assert.equal(runEffect({ documentInputFocused: true }), undefined);
  assert.equal(timers.size, 0);
  const reorderedInput = { ...referenceInput, equipment: { facts: [{ details: { b: 2, a: 1 }, id: 'f1' }] } };
  const storedAttempt = { signature: referenceInputSignature(reorderedInput), project: referenceInput.project, mode: referenceInput.mode };
  assert.equal(runEffect({ sourcePlanAttemptRef: { current: storedAttempt } }), undefined);
  assert.equal(timers.size, 0, 'an equivalent saved attempt must not schedule a duplicate plan');
  const changedInput = { ...referenceInput, originalSource: 'Neutral source with changed requirement' };
  assert.equal(runEffect({ sourcePlanAttemptRef: { current: storedAttempt }, referenceInput: changedInput, documentInputFocused: true }), undefined);
  assert.equal(timers.size, 0, 'a changed source must still wait for blur');
  const changedCleanup = runEffect({ sourcePlanAttemptRef: { current: storedAttempt }, referenceInput: changedInput, documentInputFocused: false });
  assert.equal(timers.size, 1, 'a changed source can schedule after blur');
  changedCleanup();
  assert.equal(timers.size, 0);
  cleared.length = 0;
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

test('restored source intent is limited to a changed canonical source in the same project and mode', () => {
  const baseline = { projectId: 'project-a', mode: 'full', source: documentRequestSource('Erzeuge ein Testsystem.', []) };
  const changed = { ...baseline, source: documentRequestSource('Erzeuge ein Testsystem mit zwei Sensoren.', []) };
  const intent = restoredDocumentSourceEditIntent(baseline, changed);
  assert.equal(restoredDocumentSourceEditIsCurrent(baseline, intent, changed), true);
  assert.equal(restoredDocumentSourceEditIntent(baseline, baseline), null, 'editing back to the restored value removes the intent');
  assert.equal(restoredDocumentSourceEditIsCurrent(baseline, intent, { ...changed, source: baseline.source }), false);
  assert.equal(restoredDocumentSourceEditIntent(null, changed), null);
  assert.equal(restoredDocumentSourceEditIntent(baseline, { ...changed, projectId: 'project-b' }), null);
  assert.equal(restoredDocumentSourceEditIntent(baseline, { ...changed, mode: 'can' }), null);
});

test('primary attachment add/remove changes canonical source while references and notes stay outside it', () => {
  const baseline = { projectId: 'project-a', mode: 'full', source: documentRequestSource('Erzeuge ein Testsystem.', ['Sensorliste.txt: Sensor T1']) };
  const added = { ...baseline, source: documentRequestSource('Erzeuge ein Testsystem.', ['Sensorliste.txt: Sensor T1', 'Anforderungen.txt: Zwei Geräte']) };
  const addedIntent = restoredDocumentSourceEditIntent(baseline, added);
  assert.equal(restoredDocumentSourceEditIsCurrent(baseline, addedIntent, added), true);
  const removed = { ...baseline, source: documentRequestSource('Erzeuge ein Testsystem.', []) };
  const removedIntent = restoredDocumentSourceEditIntent(baseline, removed);
  assert.equal(restoredDocumentSourceEditIsCurrent(baseline, removedIntent, removed), true);
  assert.equal(documentRequestSource('Erzeuge ein Testsystem.', ['Sensorliste.txt: Sensor T1']), baseline.source,
    'notes and reference-only changes do not alter the canonical primary source');
});
test('automatic document analysis stays passive until a restored source is explicitly changed and blurred', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const timerCall = 'const timer = window.setTimeout(() => { void reviewDocumentWithQwen(); }, 700);';
  const timer = component.indexOf(timerCall);
  const effect = component.lastIndexOf('  useEffect(() => {', timer);
  const end = component.indexOf('  }, [', timer);
  const dependencyEnd = component.indexOf(']);', end);
  assert.ok(timer > 0 && effect > 0 && end > timer && dependencyEnd > end);
  const body = component.slice(effect + '  useEffect(() => {'.length, end);
  assert.match(body, /passiveSourceAutomationBlocked/);
  assert.match(component, /if \(resumePassive \|\| !needsAutomaticRecovery/);
  assert.match(component, /if \(resumePassive \|\| !key \|\| agentPending/);
  const timers = new Map();
  const calls = [];
  let nextId = 0;
  const base = {
    phase: 'questionnaire', documentInputFocused: false, documentAnalysisRequired: true, taskReady: true,
    taskAttachmentError: '', effectiveBusy: false, currentDocumentProposal: null, activeDocumentEquipment: null,
    documentAttemptRef: { current: null }, documentAttemptKey: 'project-a:changed-source',
    reviewDocumentWithQwen: (...args) => calls.push(args),
    window: { setTimeout(fn, ms) { const id = ++nextId; timers.set(id, { fn, ms }); return id; }, clearTimeout(id) { timers.delete(id); } },
  };
  const runEffect = values => vm.runInNewContext(`(()=>{${body}
})()`, { ...base, ...values });
  runEffect({ passiveSourceAutomationBlocked: true });
  assert.equal(timers.size, 0, 'restored source cannot start analysis without changed-source intent');
  runEffect({ passiveSourceAutomationBlocked: false, documentInputFocused: true });
  assert.equal(timers.size, 0, 'editing focus waits for blur');
  const cleanup = runEffect({ passiveSourceAutomationBlocked: false, documentInputFocused: false });
  assert.equal(timers.size, 1);
  const [id] = timers.keys();
  assert.equal(timers.get(id).ms, 700);
  timers.get(id).fn();
  assert.deepEqual(calls, [[]]);
  cleanup();
});
test('the project description input records only the explicit current source edit', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const textarea = component.indexOf('<textarea aria-label="Projektbeschreibung"');
  const start = component.indexOf('onChange={(event) => {', textarea);
  const end = component.indexOf('}} />', start);
  assert.ok(textarea >= 0 && start > textarea && end > start);
  const body = component.slice(start + 'onChange={(event) => {'.length, end);
  const baselineSource = documentRequestSource('Erzeuge ein Projekt mit Sensor.', []);
  const state = { taskText: 'Erzeuge ein Projekt mit Sensor.' };
  const baseline = { projectId: 'project-a', mode: 'full', source: baselineSource };
  const editRef = { current: null };
  const context = {
    projectId: 'project-a', mode: 'full', primaryFiles: [],
    get taskText() { return state.taskText; },
    setTaskText(value) { state.taskText = value; },
    setIntakeRequirement() {}, intakeRequirement: null,
    restoredDocumentSourceBaselineRef: { current: baseline },
    restoredDocumentSourceEditIntentRef: editRef,
    documentRequestSource, restoredDocumentSourceEditIntent,
    formatTaskAttachment(file) { return `${file.name}: ${file.content}`; },
    projectIntakeKey(id) { return `project:${id}`; },
    window: { sessionStorage: { setItem() {}, removeItem() {} } },
    event: { target: { value: 'Erzeuge ein Projekt mit zwei Sensoren.' } },
  };
  vm.runInNewContext(`(()=>{${body}\n})()`, context);
  const current = { projectId: 'project-a', mode: 'full', source: documentRequestSource(state.taskText, []) };
  assert.equal(restoredDocumentSourceEditIsCurrent(baseline, editRef.current, current), true);
  assert.equal(editRef.current.source, current.source);
});
test('analysis and planning function bodies never release restored execution pause', async () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8').replace(/\r\n?/g, '\n');
  const compile = source => ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText;
  const analysisStart = component.indexOf('async function reviewDocumentWithQwen() {');
  const analysisEnd = component.indexOf('\n  }\n\n  async function referenceAction', analysisStart);
  assert.ok(analysisStart >= 0 && analysisEnd > analysisStart);
  const analysisSource = component.slice(analysisStart, analysisEnd + 4);
  assert.doesNotMatch(analysisSource, /setResumePassive/);
  let pauseCalls = 0;
  const analysisContext = { documentIntakeBusy: true, setResumePassive() { pauseCalls += 1; } };
  const analysis = vm.runInNewContext(`(${compile(analysisSource)})`, analysisContext);
  await analysis();
  assert.equal(pauseCalls, 0);

  const planStart = component.indexOf("async function referenceAction(accept = false, mode: 'REAL_PROJECT' | 'EXAMPLE_PROJECT' = currentReference?.request.mode ?? 'EXAMPLE_PROJECT') {");
  const planEnd = component.indexOf('\n  }\n\n  function referenceResultReview', planStart);
  assert.ok(planStart >= 0 && planEnd > planStart);
  const planSource = component.slice(planStart, planEnd + 4);
  assert.doesNotMatch(planSource, /setResumePassive/);
  const planContext = { effectiveBusy: true, activeDocumentEquipment: null, referenceExample: false,
    setResumePassive() { pauseCalls += 1; } };
  const plan = vm.runInNewContext(`(${compile(planSource)})`, planContext);
  await plan(false, 'REAL_PROJECT');
  assert.equal(pauseCalls, 0);
});
test('analysis, planning and acceptance function bodies reach their real transport error paths without releasing passive execution', async () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8').replace(/\r\n?/g, '\n');
  const { readDocumentIntakeResponse, documentRequestErrorMessage } = await import('./engineering-agent.ts');
  const { webcrypto } = await import('node:crypto');
  const compile = source => ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None } }).outputText;
  const controlledFailure = message => new Response(JSON.stringify({ success: false, error: message }), {
    status: 503, headers: { 'Content-Type': 'application/json' },
  });
  const extract = (startMarker, endMarker) => {
    const start = component.indexOf(startMarker);
    const end = component.indexOf(endMarker, start);
    assert.ok(start >= 0 && end > start, `function source found: ${startMarker}`);
    return component.slice(start, end + 4);
  };
  const analysisSource = extract('async function reviewDocumentWithQwen() {', '\n  }\n\n  async function referenceAction');
  assert.doesNotMatch(analysisSource, /setResumePassive/);
  const analysisCalls = [];
  const analysisState = { busy: [], progress: [], errors: [], proposal: [] };
  const source = 'Erzeuge ein kleines Messgerät mit einem Temperatursensor.';
  const analysisContext = {
    documentIntakeBusy: false, taskSource: source, documentAttemptRef: { current: null },
    documentAttemptKey: 'project-a:source-1', documentRequestRef: { current: null }, projectId: 'project-a',
    documentSourceIdentity: source, primaryFiles: [], crypto: webcrypto, AbortController,
    readActiveProjectId: () => 'project-a', completeWizardDocumentText: value => analysisState.completedSource = value,
    fetch: async (url, init = {}) => {
      analysisCalls.push({ url, init });
      if (url === '/api/engineering/agent/review-session') {
        return new Response(JSON.stringify({ csrf_token: 'controlled-session-token' }), { status: 200,
          headers: { 'Content-Type': 'application/json' } });
      }
      return controlledFailure('controlled document-intake 503');
    },
    readDocumentIntakeResponse, documentRequestErrorMessage,
    setDocumentIntakeBusy: value => analysisState.busy.push(value),
    setDocumentIntakeProgress: value => analysisState.progress.push(value),
    setDocumentIntakeError: value => analysisState.errors.push(value),
    setDocumentIntake: value => analysisState.proposal.push(value),
    setResumePassive: () => { throw new Error('analysis must not release passive execution'); },
  };
  const analysis = vm.runInNewContext(`(${compile(analysisSource)})`, analysisContext);
  await analysis();
  assert.deepEqual(analysisCalls.map(call => call.url), [
    '/api/engineering/agent/review-session', '/api/engineering/agent/document-intake',
  ]);
  assert.equal(analysisCalls[1].init.method, 'POST');
  assert.equal(analysisCalls[1].init.headers['X-Review-CSRF'], 'controlled-session-token');
  assert.deepEqual(JSON.parse(analysisCalls[1].init.body), {
    source, source_request_id: JSON.parse(analysisCalls[1].init.body).source_request_id, source_name: 'Projektbeschreibung',
  });
  assert.match(JSON.parse(analysisCalls[1].init.body).source_request_id, /^[0-9a-f]{32}$/);
  assert.equal(analysisState.completedSource, source);
  assert.deepEqual(analysisState.busy, [true, false]);
  assert.equal(analysisState.errors.at(-1), 'controlled document-intake 503');
  assert.equal(analysisState.proposal.at(-1), null, 'a failed analysis creates no proposal');

  const planSource = extract(
    "async function referenceAction(accept = false, mode: 'REAL_PROJECT' | 'EXAMPLE_PROJECT' = currentReference?.request.mode ?? 'EXAMPLE_PROJECT') {",
    '\n  }\n\n  function referenceResultReview',
  );
  assert.doesNotMatch(planSource, /setResumePassive/);
  const runReference = async ({ accept, currentReference }) => {
    const calls = [];
    const state = { busy: [], errors: [], design: [] };
    const context = {
      effectiveBusy: false, activeDocumentEquipment: { source_sha256: 'a'.repeat(64) }, referenceExample: null,
      currentReference, referenceFiles: [], referenceClarification: '', communicationSystemCounts: [],
      sourcePlanAttemptRef: { current: null }, referenceRequestRef: { current: null },
      invalidateRestoredReferenceFailure, restoredIntakeFailures: { current: { referenceSignature: 'old', referenceError: 'old', documentError: 'keep' } },
      referenceInput: { mode: 'REAL_PROJECT' },
      referenceSignature: 'project-a:source-1', sourceTask: 'Erzeuge Motorsteuerung und Anzeige.', notes: '',
      projectId: 'project-a', readActiveProjectId: () => 'project-a', crypto: webcrypto, TextEncoder, AbortController,
      fetch: async (url, init = {}) => {
        calls.push({ url, init });
        if (url === '/api/engineering/agent/review-session') {
          return new Response(JSON.stringify({ csrf_token: 'controlled-session-token' }), { status: 200,
            headers: { 'Content-Type': 'application/json' } });
        }
        return controlledFailure(accept ? 'controlled reference-accept 503' : 'controlled reference-plan 503');
      },
      readDocumentIntakeResponse, documentRequestErrorMessage,
      setReferenceBusy: value => state.busy.push(value), setReferenceError: value => state.errors.push(value),
      setReferenceProgress() {}, setReferenceDesign: value => state.design.push(value),
      setResumePassive: () => { throw new Error('reference work must not release passive execution'); },
    };
    const action = vm.runInNewContext(`(${compile(planSource)})`, context);
    await action(accept, 'REAL_PROJECT');
    assert.equal(context.restoredIntakeFailures.current.documentError, 'keep');
    assert.equal(context.restoredIntakeFailures.current.referenceError, accept ? 'old' : '');
    assert.deepEqual(calls.map(call => call.url), [
      '/api/engineering/agent/review-session',
      accept ? '/api/engineering/agent/document-reference-design/accept' : '/api/engineering/agent/document-reference-design',
    ]);
    assert.equal(calls[1].init.method, 'POST');
    assert.equal(calls[1].init.headers['X-Review-CSRF'], 'controlled-session-token');
    assert.deepEqual(state.busy, [true, false]);
    assert.equal(state.errors.at(-1), accept ? 'controlled reference-accept 503' : 'controlled reference-plan 503');
    assert.deepEqual(state.design, []);
    if (accept) assert.deepEqual(JSON.parse(calls[1].init.body), {
      design_id: 'design-a', revision: 3, request_sha256: 'b'.repeat(64),
    });
    else {
      const body = JSON.parse(calls[1].init.body);
      assert.equal(body.mode, 'REAL_PROJECT');
      assert.match(body.prompt, /Motorsteuerung und Anzeige/);
      assert.equal(body.reference_sources.length, 0);
    }
  };
  await runReference({ accept: false, currentReference: null });
  await runReference({ accept: true, currentReference: { design_id: 'design-a', revision: 3, request_sha256: 'b'.repeat(64) } });
});
