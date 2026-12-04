import test from 'node:test';
import assert from 'node:assert/strict';
import { invalidateRestoredReferenceFailure, referenceInputSignature, referenceSignatureMatches } from './reference-signature.ts';
import { wizardDocumentAnalysisRequired } from './engineering-specification.ts';
import { documentReviewSource, documentRequestSource, restoredDocumentSourceEditIntent, restoredDocumentSourceEditIsCurrent } from './document-clarification.ts';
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

test('source analysis and planning have no automatic timer', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(component, /setTimeout\(\(\) => \{ void reviewDocumentWithQwen\(\);/);
  assert.doesNotMatch(component, /setTimeout\(\(\) => \{ void referenceAction\(false/);
  assert.match(component, /Quelle übernehmen und analysieren/);
  assert.match(component, /Geräteplan aus Quelle erstellen/);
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
test('file selection does not call extraction before explicit action', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const start = component.indexOf('<label className="agent-file-drop">');
  const end = component.indexOf('</label>', start);
  const input = component.slice(start, end);
  assert.match(input, /setPendingTaskFiles/);
  assert.doesNotMatch(input, /handleTaskFiles\(/);
  assert.match(component, /Ausgewählte Dateien einlesen/);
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
  analysisContext.requestReviewSession = ({ signal } = {}) => analysisContext.fetch('/api/engineering/agent/review-session', { cache: 'no-store', signal });
  analysisContext.fetchReviewMutation = (url, init) => analysisContext.fetch(url, init);
  const analysis = vm.runInNewContext(`(${compile(analysisSource)})`, analysisContext);
  await analysis();
  assert.equal(pauseCalls, 0);

  const planStart = component.indexOf("async function referenceAction(accept = false, mode: 'REAL_PROJECT' | 'EXAMPLE_PROJECT' = currentReference?.request.mode ?? 'EXAMPLE_PROJECT') {");
  const planEnd = component.indexOf('\n  }\n\n  function referenceResultReview', planStart);
  assert.ok(planStart >= 0 && planEnd > planStart);
  const planSource = component.slice(planStart, planEnd + 4);
  assert.doesNotMatch(planSource, /setResumePassive/);
  const planContext = { unboundEquipmentBasis: false, unboundCommunicationBasis: false, communicationSystemReady: true, effectiveBusy: true, activeDocumentEquipment: null, referenceExample: false,
    setResumePassive() { pauseCalls += 1; } };
  const plan = vm.runInNewContext(`(${compile(planSource)})`, planContext);
  await plan(false, 'REAL_PROJECT');
  assert.equal(pauseCalls, 0);
});
test('analysis, planning and acceptance function bodies reach their real transport error paths without releasing passive execution', async () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8').replace(/\r\n?/g, '\n');
  const { readDocumentIntakeResponse, documentRequestErrorMessage } = await import('./engineering-agent.ts');
  const { valueOriginAcceptance, emptyValueOriginDraft } = await import('./reference-value-origin-review.ts');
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
  const reviewState = { reviewed: ['old review'], reference: ['old plan'], answers: [], technologies: [], functions: [], roles: [], minimum: [], origins: [] };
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
    mode: 'full', invalidateRestoredReferenceFailure, emptyValueOriginDraft,
    restoredIntakeFailures: { current: { referenceSignature: 'old', referenceError: 'old', documentError: 'keep' } },
    setReviewedDocument: value => reviewState.reviewed.push(value),
    setReferenceDesign: value => reviewState.reference.push(value), setReferenceError() {},
    setDocumentAnswers: value => reviewState.answers.push(value),
    setDocumentTechnologyAnswers: value => reviewState.technologies.push(value),
    setDocumentFunctions: value => reviewState.functions.push(value),
    setDocumentRoles: value => reviewState.roles.push(value),
    setDocumentMinimum: value => reviewState.minimum.push(value),
    setReferenceOriginDraft: value => reviewState.origins.push(value),
    setDocumentIntakeBusy: value => analysisState.busy.push(value),
    setDocumentIntakeProgress: value => analysisState.progress.push(value),
    setDocumentIntakeError: value => analysisState.errors.push(value),
    setDocumentIntake: value => analysisState.proposal.push(value),
    setResumePassive: () => { throw new Error('analysis must not release passive execution'); },
  };
  analysisContext.requestReviewSession = ({ signal } = {}) => analysisContext.fetch('/api/engineering/agent/review-session', { cache: 'no-store', signal });
  analysisContext.fetchReviewMutation = (url, init) => analysisContext.fetch(url, init);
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
  assert.equal(reviewState.reviewed.at(-1), null, 'a failed explicit new review cannot retain the previous document adoption');
  assert.equal(reviewState.reference.at(-1), null, 'the previous accepted plan cannot remain active after explicit reanalysis');
  for (const field of ['answers', 'functions', 'roles']) {
    assert.deepEqual(JSON.parse(JSON.stringify(reviewState[field])), [{ source: '', project: '', values: {} }]);
  }
  assert.deepEqual(JSON.parse(JSON.stringify(reviewState.technologies)), [{ source: '', project: '', mode: 'full', values: {} }]);
  assert.deepEqual(reviewState.minimum, [false]);
  assert.deepEqual(JSON.parse(JSON.stringify(reviewState.origins)), [emptyValueOriginDraft()], 'old source-origin choices cannot block the next reference plan');
  assert.equal(analysisContext.restoredIntakeFailures.current.referenceError, '');
  assert.equal(analysisContext.restoredIntakeFailures.current.documentError, 'keep');

  const planSource = extract(
    "async function referenceAction(accept = false, mode: 'REAL_PROJECT' | 'EXAMPLE_PROJECT' = currentReference?.request.mode ?? 'EXAMPLE_PROJECT') {",
    '\n  }\n\n  function referenceResultReview',
  );
  assert.doesNotMatch(planSource, /setResumePassive/);
  const runReference = async ({ accept, currentReference, blockedBasis = null, blockedOrigin = false, succeeds = false }) => {
    const calls = [];
    const state = { busy: [], errors: [], design: [], origins: [] };
    const context = {
      unboundEquipmentBasis: blockedBasis === 'equipment', unboundCommunicationBasis: blockedBasis === 'communication',
      communicationSystemReady: blockedBasis !== 'registry',
      effectiveBusy: false, activeDocumentEquipment: { source_sha256: 'a'.repeat(64) }, referenceExample: null,
      currentReference, referenceFiles: [], referenceClarification: '', communicationSystemCounts: [],
      valueOriginAcceptance, referenceOriginDraft: emptyValueOriginDraft(), emptyValueOriginDraft,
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
        if (succeeds) return new Response(JSON.stringify({success:true,data:{
          schema_version:1,project_id:'project-a',design_id:'new-design',revision:1,
          request_sha256:'c'.repeat(64),source_sha256:'a'.repeat(64),status:'REVIEW_REQUIRED',canonical_writes:false,
          proposal:{devices:[],ports:[],measurements:[],communication:[],unresolved:[]},
        }}), {status:200,headers:{'Content-Type':'application/json'}});
        return controlledFailure(accept ? 'controlled reference-accept 503' : 'controlled reference-plan 503');
      },
      readDocumentIntakeResponse, documentRequestErrorMessage,
      setReferenceBusy: value => state.busy.push(value), setReferenceError: value => state.errors.push(value),
      setReferenceProgress() {}, setReferenceDesign: value => state.design.push(value),
      setReferenceOriginDraft: value => state.origins.push(value),
      setResumePassive: () => { throw new Error('reference work must not release passive execution'); },
    };
    context.requestReviewSession = ({ signal } = {}) => context.fetch('/api/engineering/agent/review-session', { cache: 'no-store', signal });
    context.fetchReviewMutation = (url, init) => context.fetch(url, init);
    const action = vm.runInNewContext(`(${compile(planSource)})`, context);
    await action(accept, 'REAL_PROJECT');
    if (blockedBasis) {
      assert.deepEqual(calls, [], 'unconfirmed or unresolved quantities cannot dispatch planning or acceptance');
      assert.deepEqual(state.busy, []);
      assert.deepEqual(state.design, []);
      assert.equal(state.errors.length, 1);
      assert.equal(context.restoredIntakeFailures.current.referenceError, 'old');
      return;
    }
    assert.equal(context.restoredIntakeFailures.current.documentError, 'keep');
    assert.equal(context.restoredIntakeFailures.current.referenceError, accept ? 'old' : '');
    if (blockedOrigin) {
      assert.deepEqual(calls.map(call => call.url), ['/api/engineering/agent/review-session']);
      assert.deepEqual(state.busy, [true, false]);
      assert.match(state.errors.at(-1), /Datenherkunft.*offen/);
      assert.deepEqual(state.design, []);
      return;
    }
    assert.deepEqual(calls.map(call => call.url), [
      '/api/engineering/agent/review-session',
      accept ? '/api/engineering/agent/document-reference-design/accept' : '/api/engineering/agent/document-reference-design',
    ]);
    assert.equal(calls[1].init.method, 'POST');
    assert.equal(calls[1].init.headers['X-Review-CSRF'], 'controlled-session-token');
    assert.deepEqual(state.busy, [true, false]);
    if (succeeds) {
      assert.equal(state.design.at(-1).record.design_id, 'new-design');
      assert.deepEqual(JSON.parse(JSON.stringify(state.origins)), [emptyValueOriginDraft()], 'a new reference record replaces old source-origin choices');
      assert.equal(state.errors.at(-1), '');
      return;
    }
    assert.equal(state.errors.at(-1), accept ? 'controlled reference-accept 503' : 'controlled reference-plan 503');
    assert.deepEqual(state.design, []);
    if (accept) assert.deepEqual(JSON.parse(calls[1].init.body), {
      design_id: 'design-a', revision: 3, request_sha256: 'b'.repeat(64),
      value_origin_decisions: [], value_origin_sources: [],
    });
    else {
      const body = JSON.parse(calls[1].init.body);
      assert.equal(body.mode, 'REAL_PROJECT');
      assert.match(body.prompt, /Motorsteuerung und Anzeige/);
      assert.equal(body.reference_sources.length, 0);
    }
  };
  const reviewedReference = { schema_version: 1, project_id: 'project-a', design_id: 'design-a',
    revision: 3, request_sha256: 'b'.repeat(64), source_sha256: 'a'.repeat(64), status: 'REVIEW_REQUIRED',
    proposal: { devices: [], ports: [], measurements: [], communication: [], unresolved: [] } };
  await runReference({ accept: false, currentReference: null });
  await runReference({ accept: false, currentReference: null, succeeds: true });
  await runReference({ accept: true, currentReference: reviewedReference });
  const missingOrigin = structuredClone(reviewedReference);
  missingOrigin.proposal.communication.push({ id: 'value', producer_device_id: 'sensor', role: 'FEEDBACK', value_origin_ref: null });
  missingOrigin.proposal.unresolved.push({ code: 'REFERENCE_VALUE_ORIGIN_UNKNOWN', target_ref: 'value', message: 'Herkunft offen' });
  await runReference({ accept: true, currentReference: missingOrigin, blockedOrigin: true });
  for (const blockedBasis of ['equipment','communication','registry']) {
    await runReference({ accept:false,currentReference:null,blockedBasis });
    await runReference({ accept:true,currentReference:{design_id:'design-a',revision:3,request_sha256:'b'.repeat(64)},blockedBasis });
  }
});


function compileBasisConfirmation(component) {
  const ast=ts.createSourceFile('agent-chat-core.tsx',component,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
  const functions=[];
  const visit=node=>{if(ts.isFunctionDeclaration(node)&&node.name?.text==='confirmBasisCountsForSource')functions.push(node);ts.forEachChild(node,visit);};
  visit(ast);assert.equal(functions.length,1,'one actual confirmation implementation');
  return ts.transpileModule(functions[0].getText(ast),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.None}}).outputText;
}

test('basis counts retain explicit zero, leave blanks unknown and bind only current registered rows', () => {
  const component=readFileSync(new URL('../ui/agent-chat-core.tsx',import.meta.url),'utf8');
  const compiled=compileBasisConfirmation(component);
  for(const invalid of [null,'-1','1.5','1001']) {
    const writes=[],errors=[];
    const values=invalid===null ? {gateways:'0',sensors:'3',actuators:''} : {sensors:invalid};
    const context={
      equipmentEdits:{source:'old source',values},
      communicationSystemEdits:{source:'old source',values:{registered:'2',not_current:''}},
      communicationSystemRows:[{id:'registered'}],
      basisCommunicationRows:[{id:'registered',value:'2',explicit:true,conflict:false,unresolved:false},{id:'not_current',value:'',explicit:true,conflict:false,unresolved:true}],
      equipmentReviewSource:'current full source',
      communicationSystemSource:'current source and industry',
      setEquipmentEdits:value=>writes.push(['devices',JSON.parse(JSON.stringify(value))]),
      setCommunicationSystemEdits:value=>writes.push(['networks',JSON.parse(JSON.stringify(value))]),
      setDocumentIntakeError:value=>errors.push(value),
    };
    const accepted=vm.runInNewContext(compiled+';confirmBasisCountsForSource()',context);
    if(invalid!==null){assert.equal(accepted,false);assert.deepEqual(writes,[]);assert.equal(errors.length,1);continue;}
    assert.equal(accepted,true);assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[['devices',{source:'current full source',values:{gateways:'0',sensors:'3'}}],
      ['networks',{source:'current source and industry',values:{registered:'2'}}]]);
  }
});

test('basis confirmation preserves unresolved and contradictory stored quantities until explicit correction', () => {
  const component=readFileSync(new URL('../ui/agent-chat-core.tsx',import.meta.url),'utf8');
  const compiled=compileBasisConfirmation(component);
  for (const conflict of [false,true]) {
    const values=conflict ? {registered:'2','detected:registered':'4'} : {registered:'2',not_current:'4'};
    const original=JSON.stringify(values),writes=[],errors=[];
    const context={
      equipmentEdits:{source:'old',values:{gateways:'0'}},communicationSystemEdits:{source:'old',values},
      communicationSystemRows:[{id:'registered'}],
      basisCommunicationRows:conflict ? [{id:'registered',value:'',explicit:true,conflict:true,unresolved:false}]
        : [{id:'registered',value:'2',explicit:true,conflict:false,unresolved:false},{id:'not_current',value:'4',explicit:true,conflict:false,unresolved:true}],
      equipmentReviewSource:'new',communicationSystemSource:'new and industry',
      setEquipmentEdits:value=>writes.push(['devices',JSON.parse(JSON.stringify(value))]),
      setCommunicationSystemEdits:value=>writes.push(['networks',JSON.parse(JSON.stringify(value))]),
      setDocumentIntakeError:value=>errors.push(value),
    };
    const accepted=vm.runInNewContext(compiled+';confirmBasisCountsForSource()',context);
    assert.equal(accepted,false);assert.deepEqual(writes,[]);assert.equal(errors.length,1);
    assert.equal(JSON.stringify(context.communicationSystemEdits.values),original,'a rejected confirmation cannot discard either stored value');
    if (!conflict) {
      context.communicationSystemEdits.values.not_current='';
      context.basisCommunicationRows[1].value='';
      assert.equal(vm.runInNewContext(compiled+';confirmBasisCountsForSource()',context),true);
      assert.deepEqual(writes,[['devices',{source:'new',values:{gateways:'0'}}],['networks',{source:'new and industry',values:{registered:'2'}}]]);
    }
  }
});

test('quantity source binding uses the original source while accepted plan metadata changes', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const ast = ts.createSourceFile('agent-chat-core.tsx', component, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  let expression;
  const visit = node => {
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.name.text === 'equipmentReviewSource')
      expression = node.initializer.getText(ast);
    ts.forEachChild(node, visit);
  };
  visit(ast);
  assert.ok(expression, 'the actual component source binding is present');
  const compiled = ts.transpileModule('(' + expression + ')', {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None },
  }).outputText;
  const description = 'Controller: Regelung; Sensor: Temperatur';
  const attachments = ['Spezifikation.txt:\n- Dokument-Geräte: literal source data\nSensoranzahl: 1'];
  const source = documentRequestSource(description, attachments);
  const bind = (identity, metadata) => vm.runInNewContext(compiled, {
    documentSourceIdentity: identity, taskSource: identity + '\n- Dokument-Referenzentwurf: ' + JSON.stringify(metadata),
    documentReviewSource,
  });
  assert.equal(bind(source, { design_id: 'a', revision: 1 }), source.trim());
  assert.equal(bind(source, { design_id: 'a', revision: 2, status: 'ACCEPTED' }), source.trim());
  assert.match(bind(source, {}), /literal source data/, 'metadata-like original attachment lines remain source data');
  const changed = documentRequestSource(description + '; Sensor: Druck', attachments);
  assert.notEqual(bind(changed, {}), bind(source, {}), 'a real source edit still invalidates the quantity binding');
});

test('confirmation of one wizard step cannot rebind the other step values', () => {
  const component=readFileSync(new URL('../ui/agent-chat-core.tsx',import.meta.url),'utf8');
  const compiled=compileBasisConfirmation(component);
  for (const scope of ['devices','communication']) {
    const writes=[],errors=[];
    const context={equipmentEdits:{source:'old devices',values:{gateways:'0',sensors:scope==='communication'?'-1':'2'}},
      communicationSystemEdits:{source:'old networks',values:{registered:'3',foreign:scope==='devices'?'4':''}},
      communicationSystemRows:[{id:'registered'}],basisCommunicationRows:[{id:'registered',value:'3',explicit:true,conflict:false,unresolved:false},
        {id:'foreign',value:scope==='devices'?'4':'',explicit:true,conflict:false,unresolved:true}],
      equipmentReviewSource:'new devices',communicationSystemSource:'new networks',
      setEquipmentEdits:value=>writes.push(['devices',JSON.parse(JSON.stringify(value))]),
      setCommunicationSystemEdits:value=>writes.push(['networks',JSON.parse(JSON.stringify(value))]),setDocumentIntakeError:value=>errors.push(value)};
    const beforeDevices=JSON.stringify(context.equipmentEdits),beforeNetworks=JSON.stringify(context.communicationSystemEdits);
    assert.equal(vm.runInNewContext(compiled+`;confirmBasisCountsForSource('${scope}')`,context),true);
    assert.deepEqual(errors,[]);assert.equal(writes.length,1);assert.equal(writes[0][0],scope==='devices'?'devices':'networks');
    assert.equal(JSON.stringify(context.equipmentEdits),beforeDevices);assert.equal(JSON.stringify(context.communicationSystemEdits),beforeNetworks);
    assert.deepEqual(writes[0][1],scope==='devices'?{source:'new devices',values:{gateways:'0',sensors:'2'}}:{source:'new networks',values:{registered:'3'}});
  }
});


test('serialized wizard autosave properties are admitted by the backend state contract', () => {
  const component = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const backend = readFileSync(new URL('../../../../../backend/nis/agent/tools/wizard_intake.py', import.meta.url), 'utf8');
  const file = ts.createSourceFile('agent-chat-core.tsx', component, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const snapshots = [];
  function visit(node) {
    if (ts.isVariableDeclaration(node) && node.type && ts.isTypeReferenceNode(node.type)
        && ts.isIdentifier(node.type.typeName) && node.type.typeName.text === 'PersistedIntake'
        && node.initializer && ts.isObjectLiteralExpression(node.initializer)) snapshots.push(node.initializer);
    ts.forEachChild(node, visit);
  }
  visit(file);
  assert.equal(snapshots.length, 1, 'expected exactly one concrete PersistedIntake initializer');
  const serialized = snapshots[0].properties.map(property => {
    assert.ok(ts.isShorthandPropertyAssignment(property) || ts.isPropertyAssignment(property),
      'autosave fields must have statically determinable wire names');
    const name = property.name;
    assert.ok(name && (ts.isIdentifier(name) || ts.isStringLiteral(name)),
      'computed and spread autosave names require explicit contract coverage');
    return name.text;
  });
  assert.equal(new Set(serialized).size, serialized.length, 'duplicate autosave names');
  const declaration = /^STATE_FIELDS\s*=\s*\{([^{}]*)\}\s*$/m.exec(backend);
  assert.ok(declaration, 'expected one literal STATE_FIELDS set');
  const block = declaration[1].replace(/#[^\r\n]*/g, '');
  const members = block.split(',').map(value => value.trim()).filter(Boolean);
  assert.ok(members.length > 0);
  const allowed = members.map(value => {
    const match = /^(?:'([A-Za-z_][A-Za-z0-9_]*)'|"([A-Za-z_][A-Za-z0-9_]*)")$/.exec(value);
    assert.ok(match, `nonliteral STATE_FIELDS member: ${value}`);
    return match[1] ?? match[2];
  });
  assert.equal(new Set(allowed).size, allowed.length, 'duplicate backend state fields');
  assert.deepEqual(serialized.filter(name => !allowed.includes(name)), [],
    'frontend autosave fields missing from the backend allowlist');
});
