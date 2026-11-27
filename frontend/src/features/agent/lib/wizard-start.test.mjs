import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';
import { acceptWizardStart, retainWizardStartPacket, reuseWizardStartAttempt, wizardStartIntent, wizardStartLifecycleMatches } from './wizard-start.ts';
import { compactProjectId, expandBrowserProjectId } from '../../settings/lib/user-settings.ts';
import { wizardReceipt, wizardRequestRevision, wizardTargets } from './wizard-protocol.ts';
import { normalizeEngineeringWizardSettings } from '../../engineering/lib/engineering-wizard-settings.ts';

const draft = { project_id: 'project-a', task: 'Temperature controls fan',
  run_id: 'run-a', confirmed_at: 'first-time', agent_prompt: 'stamped-prompt-a',
  network_architecture: { id: 'direct', approved: true, approved_at: 'first-time' },
  technologies: ['CAN'], hardware_counts: { ecus: 1, sensors: 1, actuators: 1 },
  attachments: [{ name: 'spec.txt', size: 4 }], scope_ids: ['simulation'] };

test('an in-flight START shows no accepted context before its receipt', async () => {
  let resolve;
  const receipt = new Promise(done => { resolve = done; });
  let activated = 0;
  const pending = acceptWizardStart(() => receipt, () => { activated++; });
  await Promise.resolve();
  assert.equal(activated, 0);
  resolve(true);
  await pending;
  assert.equal(activated, 1);
});

test('busy dispatch and a failed transport never activate execution', async () => {
  let activated = 0;
  await assert.rejects(acceptWizardStart(async () => false, () => { activated++; }), /nicht übermittelt/);
  await assert.rejects(acceptWizardStart(async () => { throw new Error('transport lost'); }, () => { activated++; }), /transport lost/);
  assert.equal(activated, 0);
});

test('a receipt recovered by the existing command reconciler activates once', async () => {
  let activated = 0;
  await acceptWizardStart(async () => true, () => { activated++; });
  assert.equal(activated, 1);
});

test('unchanged uncertain START retains its identity despite new candidate stamps', () => {
  const intent = wizardStartIntent(draft, 'full original attachment text');
  const previous = reuseWizardStartAttempt(intent, null, { runId: 'run-original', confirmedAt: 'original-time' });
  const stamped = { ...draft, run_id: 'new-run', confirmed_at: 'new-time', agent_prompt: 'new-prompt',
    network_architecture: { ...draft.network_architecture, approved_at: 'new-time' } };
  assert.equal(reuseWizardStartAttempt(wizardStartIntent(stamped, 'full original attachment text'), previous,
    { runId: 'run-new', confirmedAt: 'new-time' }), previous);
});

test('changed project, source, selections, approval or target cannot reuse an old START', () => {
  const previous = reuseWizardStartAttempt(wizardStartIntent(draft, 'source-a'), null,
    { runId: 'run-original', confirmedAt: 'original-time' });
  for (const change of [ { project_id: 'project-b' }, { task: 'Changed task' }, { technologies: ['I2C'] },
    { hardware_counts: { ...draft.hardware_counts, sensors: 2 } }, { scope_ids: ['engineering_model'] },
    { network_architecture: { ...draft.network_architecture, approved: false } } ]) {
    const next = reuseWizardStartAttempt(wizardStartIntent({ ...draft, ...change }, 'source-a'), previous,
      { runId: 'run-new', confirmedAt: 'new-time' });
    assert.notEqual(next, previous);
    assert.equal(next.runId, 'run-new');
  }
  assert.notEqual(reuseWizardStartAttempt(wizardStartIntent(draft, 'source-b'), previous,
    { runId: 'run-new', confirmedAt: 'new-time' }), previous);
});


test('uncertain START retry reuses the complete original command packet despite refreshed limits and learning context', async () => {
  const intent = wizardStartIntent(draft, 'source remains unchanged', 'engineering_model');
  const attempt = reuseWizardStartAttempt(intent, null, { runId: 'run-original', confirmedAt: 'original-time' });
  const original = {
    text: 'confirmed prompt with bus limit 12 and 3 learned assignments',
    input: { source: 'source-a', revision: 'source-revision-a' },
    command: { action: 'START', run_id: 'run-original', operation_id: 'operation-original', target: 'engineering_model',
      wizard_context: { project_id: 'project-a', mode: 'full', engineering_wizard_settings: { bus_participant_limits: { CAN: 12 } },
        learning: { assignment_count: 3, corpus_count: 2 } } },
    context: { ...draft, run_id: 'run-original' }, target: 'engineering_model', runId: 'run-original',
  };
  const sent = [];
  let activated = 0;
  await assert.rejects(acceptWizardStart(async () => {
    sent.push(retainWizardStartPacket(attempt, original));
    throw new Error('response lost after send');
  }, () => { activated++; }), /response lost/);
  const refreshed = {
    ...original,
    text: 'refreshed prompt with bus limit 20 and 4 learned assignments',
    input: { source: 'source-a', revision: 'source-revision-a', fresh_counter: 9 },
    command: { ...original.command, operation_id: 'operation-refreshed',
      wizard_context: { ...original.command.wizard_context, engineering_wizard_settings: { bus_participant_limits: { CAN: 20 } },
        learning: { assignment_count: 4, corpus_count: 3 } } },
  };
  await acceptWizardStart(async () => {
    sent.push(retainWizardStartPacket(attempt, refreshed));
    return true;
  }, () => { activated++; });
  assert.deepEqual(sent[0], original);
  assert.deepEqual(sent[1], original);
  assert.equal(sent[1].command.operation_id, 'operation-original');
  assert.equal(JSON.stringify(sent[1]), JSON.stringify(sent[0]));
  assert.equal(activated, 1);
});

test('project, source, target, and lifecycle changes prevent START packet reuse or stale activation', () => {
  const previous = reuseWizardStartAttempt(wizardStartIntent(draft, 'source-a', 'engineering_model'), null,
    { runId: 'run-a', confirmedAt: 'time-a' });
  const packet = { text: 'original', command: { operation_id: 'op-a' } };
  retainWizardStartPacket(previous, packet);
  for (const nextIntent of [
    wizardStartIntent({ ...draft, project_id: 'project-b' }, 'source-a', 'engineering_model'),
    wizardStartIntent(draft, 'source-b', 'engineering_model'),
    wizardStartIntent(draft, 'source-a', 'simulation'),
  ]) {
    const next = reuseWizardStartAttempt(nextIntent, previous, { runId: 'run-b', confirmedAt: 'time-b' });
    assert.notEqual(next, previous);
    assert.equal(next.packet, undefined);
  }
  const lifetime = { generation: 4, projectId: 'project-a', mode: 'full' };
  assert.equal(wizardStartLifecycleMatches(lifetime, lifetime), true);
  assert.equal(wizardStartLifecycleMatches(lifetime, { ...lifetime, generation: 5 }), false);
  assert.equal(wizardStartLifecycleMatches(lifetime, { ...lifetime, projectId: 'project-b' }), false);
  assert.equal(wizardStartLifecycleMatches(lifetime, { ...lifetime, mode: 'can' }), false);
  // A -> B -> A remains stale because the invalidation generation advanced.
  assert.equal(wizardStartLifecycleMatches(lifetime, { ...lifetime, generation: 6 }), false);
});


function actualWizardFunctions(ui) {
  const senderStart = ui.indexOf('  async function sendWizardOperation(');
  const submitStart = ui.indexOf('  async function submitQuestionnaire() {', senderStart);
  const submitEnd = ui.indexOf('\n  async function submitLinkedDraft()', submitStart);
  assert.ok(senderStart >= 0 && submitStart > senderStart && submitEnd > submitStart);
  const extracted = ui.slice(senderStart, submitStart) + '\n' + ui.slice(submitStart, submitEnd);
  const result = ts.transpileModule(extracted, { compilerOptions: {
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.Preserve,
  }, reportDiagnostics: true });
  assert.equal((result.diagnostics ?? []).filter(item => item.category === ts.DiagnosticCategory.Error).length, 0);
  const factory = vm.runInNewContext(`(deps => { with (deps) { ${result.outputText}\nreturn { submitQuestionnaire, sendWizardOperation }; } })`,
    { performance: { now: () => 1 } });
  return deps => {
    deps.flushIntake ??= async () => {};
    deps.setResumePassive ??= () => {};
    return factory(deps);
  };
}

function actualLifecycleEffect(ui, env) {
  const refStart = ui.indexOf('  const wizardStartLifecycleRef = useRef(0);');
  const effectStart = ui.indexOf('  useEffect(() => {', refStart);
  const effectEnd = ui.indexOf('  }, [projectId, mode]);', effectStart);
  assert.ok(refStart >= 0 && effectStart > refStart && effectEnd > effectStart);
  const effect = ui.slice(effectStart, effectEnd + '  }, [projectId, mode]);'.length);
  const result = ts.transpileModule(effect, { compilerOptions: {
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, jsx: ts.JsxEmit.Preserve,
  }, reportDiagnostics: true });
  assert.equal((result.diagnostics ?? []).filter(item => item.category === ts.DiagnosticCategory.Error).length, 0);
  let cleanup;
  vm.runInNewContext(result.outputText, { ...env, useEffect(callback, dependencies) {
    assert.deepEqual(Array.from(dependencies), [env.projectId, env.mode]);
    cleanup = callback();
  } });
  return cleanup;
}

test('actual submit and sender retain the complete START packet across a missing receipt and matching retry', async () => {
  const ui = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  let generated = 0;
  let currentProject = 'project-a';
  let matchingReceipt = false;
  let flushIntakeCalls = 0;
  let rejectIntakeFlush = false;
  const normalizedTasks = [];
  const transmitted = [];
  const activations = [];
  const submittedContexts = [];
  const selectedArchitecture = { id: 'sensor_ecu_actuator', label: 'Direkt', rules: 'rules' };
  const workflow = { context: { engineering_wizard_settings: { bus_participant_limits: { can: 4 } } } };
  const env = {
    acceptWizardStart, retainWizardStartPacket, reuseWizardStartAttempt, wizardStartIntent, wizardStartLifecycleMatches,
    wizardTargets, wizardReceipt, wizardRequestRevision, normalizeEngineeringWizardSettings,
    projectId: 'project-a', runId: 'old-run', mode: 'full', startBlockers: [], effectiveBusy: false, selectedArchitecture,
    commandInFlightRef: { current: false }, setSubmitting() {}, setStatusError() {},
    flushIntake: async () => { flushIntakeCalls++; if (rejectIntakeFlush) throw new Error('latched draft conflict'); },
    technologyGroup: { options: [] }, selectedTechnologies: [], SCOPE_GROUP: { options: [] }, scope: ['engineering_model'],
    PROCESS_GROUP: { options: [] }, process: [], parameterMode: 'defaults', customParameters: {}, notes: '',
    primaryFiles: [], formatTaskAttachment: () => '', acceptedReference: null, taskText: 'Temperature controller task',
    resolvedSensorMeasurements: {}, selectSensorMeasurements: value => value, setTaskText(value) { normalizedTasks.push(value); }, referenceMarker: '',
    activeDocumentEquipment: null, DOCUMENT_EQUIPMENT_MARKER: '\n- equipment: ', taskFiles: [], projectName: 'Project Alpha',
    selectedDomain: { id: 'automotive', label: 'Automotive' }, selectedIndustry: 'automotive', networkArchitecture: 'sensor_ecu_actuator',
    architectureOption: () => selectedArchitecture, architectureAiProposal: '',
    equipmentCounts: { gateways: 0, ecus: 1, sensors: 1, actuators: 0 }, communicationSystemCounts: { CAN: 1 },
    plannedNetworkConnections: 0, equipmentClusterAssignments: [],
    topologyClusterKnowledgeSummary: () => ({ profile: 'none', ruleSummary: [], lessonSummary: [] }),
    workflow, learnedEquipmentAssignments: [{ controller: 'Control1' }], assignmentLearningCorpusSize: 1,
    equipmentClusterSummary: () => '', equipmentClusterGraphPrompt: () => '', selectedActuatorCommands: {}, previewDomain: 'automotive',
    startAttemptRef: { current: null }, wizardRunRef: { current: '' }, requestRevisionRef: { current: undefined },
    pendingCommandRef: { current: null }, acceptedOperationsRef: { current: new Set() }, workflowEpochRef: { current: 0 },
    workflowSignatureRef: { current: '' }, loggedQuestionRef: { current: '' }, missingResponseLogRef: { current: false },
    missingQuestionSignatureRef: { current: '' }, wizardStartLifecycleRef: { current: 7 },
    startSubmissionSequenceRef: { current: 0 },
    stepNavigationIntentRef: { current: 0 }, questionnaireSteps: [{ id: 'project' }, { id: 'equipment' }],
    traceWizardDiagnostic() {}, readActiveProjectId: () => currentProject,
    crypto: { randomUUID: () => `generated-${++generated}` },
    window: { sessionStorage: { removeItem() {} }, dispatchEvent() {} },
    setRunId() {}, setWizardConversation() {}, setReviewProposal() {}, setSubmittedAt() {},
    setSubmittedContext(value) { submittedContexts.push(JSON.parse(JSON.stringify(value))); },
    setPhase() {}, setStep() {}, activateEngineeringAgentWizardSession(projectId) { activations.push(projectId); },
    projectIntakeKey: value => `intake:${value}`, agentErrorText: value => value,
    recordEquipmentAssignmentLearning: async () => {},
    readConversation: async () => {
      if (!matchingReceipt) return { data: { wizard_operations: {} } };
      const command = transmitted.at(-1).body.wizard_command;
      return { data: { wizard_operations: { [command.operation_id]: {
        accepted: true, duplicate: false, run_id: command.run_id, operation_id: command.operation_id,
        request_revision: 'receipt-revision', target: command.target,
      } } } };
    },
    sendWizardMessage: async (message, options) => {
      // Snapshot exactly what crosses the SDK boundary; later object mutation cannot mask a mismatch.
      transmitted.push(JSON.parse(JSON.stringify({ message, body: options.body })));
    },
    getWorkflowSummary: async () => workflow, setWorkflow() {}, WORKFLOW_CHANGED_EVENT: 'workflow-changed',
  };
  const run = actualWizardFunctions(ui)(env);
  await run.submitQuestionnaire();
  assert.equal(flushIntakeCalls, 1, 'a fresh START persists the current intake first');
  assert.equal(normalizedTasks.length, 0, 'START-derived task normalization waits for server acceptance');
  assert.equal(transmitted.length, 1);
  assert.equal(activations.length, 0);
  const first = transmitted[0];
  assert.match(first.message.text, /Bus-Teilnehmergrenzen:.*"can":4/);
  assert.match(first.message.text, /RAG-Controller-Zuordnungen: 1 wiederverwendet aus 1 Projekt/);
  const originalOperation = first.body.wizard_command.operation_id;
  const originalRun = first.body.wizard_command.run_id;
  env.taskText = 'Changed task';
  rejectIntakeFlush = true;
  await run.submitQuestionnaire();
  assert.equal(flushIntakeCalls, 2, 'a changed START intent still attempts the durable draft flush');
  assert.equal(transmitted.length, 1, 'a changed intent cannot reuse the frozen packet after a draft conflict');
  assert.equal(env.startAttemptRef.current.packet.command.operation_id, originalOperation, 'the blocked changed intent leaves the uncertain original attempt intact');
  env.taskText = 'Temperature controller task';
  workflow.context.engineering_wizard_settings.bus_participant_limits = { can: 20 };
  env.learnedEquipmentAssignments.push({ controller: 'Control2' });
  env.assignmentLearningCorpusSize = 2;
  matchingReceipt = true;
  await run.submitQuestionnaire();
  assert.equal(flushIntakeCalls, 2, 'an identical retry with a frozen packet bypasses the latched draft conflict');
  assert.deepEqual(normalizedTasks, ['Temperature controller task'], 'task normalization occurs only after acceptance');
  assert.equal(transmitted.length, 2);
  assert.deepEqual(transmitted[1], first);
  assert.equal(transmitted[1].body.wizard_command.operation_id, originalOperation);
  assert.equal(transmitted[1].body.wizard_command.run_id, originalRun);
  assert.match(transmitted[1].message.text, /Bus-Teilnehmergrenzen:.*"can":4/);
  assert.match(transmitted[1].message.text, /RAG-Controller-Zuordnungen: 1 wiederverwendet aus 1 Projekt/);
  assert.deepEqual(activations, ['project-a']);
  assert.equal(submittedContexts.length, 1);
  assert.equal(submittedContexts[0].run_id, originalRun);
  assert.equal(submittedContexts[0].agent_prompt, first.message.text);
  let releaseSave;
  env.flushIntake = () => new Promise(resolve => { releaseSave = resolve; });
  const saving = run.submitQuestionnaire();
  assert.equal(transmitted.length, 2, 'START waits for durable input');
  currentProject = 'project-b';
  releaseSave();
  await saving;
  assert.equal(transmitted.length, 2, 'a project switch during save cannot dispatch the old START');
  currentProject = 'project-a';
  env.flushIntake = async () => { throw new Error('save unavailable'); };
  await run.submitQuestionnaire();
  assert.equal(transmitted.length, 2, 'a failed save never starts generation');
});

test('actual lifecycle hook preserves same-project settings, invalidates A-to-B-to-A, mode changes, and late unmount replies', async () => {
  const ui = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  const projectA = expandBrowserProjectId('20261126123456-ProjectA');
  const projectB = expandBrowserProjectId('20261126123457-ProjectB');
  const listeners = new Map();
  let activeProject = projectA;
  const ref = { current: 0 };
  const hookEnv = {
    projectId: projectA, mode: 'full', wizardStartLifecycleRef: ref, SETTINGS_EVENT: 'settings-changed',
    compactProjectId, readActiveProjectId: () => activeProject,
    window: {
      addEventListener(name, listener) { listeners.set(name, listener); },
      removeEventListener(name, listener) { if (listeners.get(name) === listener) listeners.delete(name); },
    },
  };
  const runHook = mode => actualLifecycleEffect(ui, { ...hookEnv, mode });
  const cleanupFull = runHook('full');
  const initial = ref.current;
  listeners.get('settings-changed')({ detail: { activeProject: compactProjectId(projectA), automaticModelSync: false } });
  listeners.get('settings-changed')({ detail: { automaticModelSync: true } });
  assert.equal(ref.current, initial, 'theme/settings-only changes in the same project do not invalidate START');
  activeProject = projectB;
  listeners.get('settings-changed')({ detail: { activeProject: compactProjectId(projectB) } });
  const afterLeavingA = ref.current;
  activeProject = projectA;
  listeners.get('settings-changed')({ detail: { activeProject: compactProjectId(projectA) } });
  assert.equal(ref.current, afterLeavingA, 'returning to A does not restore an old generation');
  const newAttempt = { generation: ref.current, projectId: projectA, mode: 'full' };
  let resolveLate;
  const heldReply = new Promise(resolve => { resolveLate = resolve; });
  const resultAfterReply = heldReply.then(() => wizardStartLifecycleMatches(newAttempt,
    { generation: ref.current, projectId: activeProject, mode: 'full' }));
  cleanupFull();
  resolveLate('late receipt');
  assert.equal(await resultAfterReply, false, 'unmount invalidates even a newer START submitted after A-B-A');
  assert.equal(listeners.has('settings-changed'), false);
  const cleanupMode = runHook('can');
  const modeAttempt = { generation: ref.current, projectId: projectA, mode: 'can' };
  cleanupMode();
  assert.equal(wizardStartLifecycleMatches(modeAttempt,
    { generation: ref.current, projectId: projectA, mode: 'can' }), false, 'mode lifetime cleanup blocks a late reply');
});


test('actual submit is held through a full-to-can mode cleanup without stale activation', async () => {
  const ui = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  let generated = 0;
  let activeProject = 'project-a';
  let resolveSend;
  const heldSend = new Promise(resolve => { resolveSend = resolve; });
  const transmitted = [];
  const activations = [];
  const busyTransitions = [];
  let isSubmitting = false;
  const listeners = new Map();
  const workflow = { context: { engineering_wizard_settings: { bus_participant_limits: { CAN: 4 } } } };
  const selectedArchitecture = { id: 'sensor_ecu_actuator', label: 'Direkt', rules: 'rules' };
  const env = {
    acceptWizardStart, retainWizardStartPacket, reuseWizardStartAttempt, wizardStartIntent, wizardStartLifecycleMatches,
    wizardTargets, wizardReceipt, wizardRequestRevision, normalizeEngineeringWizardSettings,
    projectId: 'project-a', runId: 'old-run', mode: 'full', startBlockers: [], effectiveBusy: false, selectedArchitecture,
    commandInFlightRef: { current: false }, setSubmitting(value) { isSubmitting = value; busyTransitions.push(value); }, setStatusError() {},
    technologyGroup: { options: [] }, selectedTechnologies: [], SCOPE_GROUP: { options: [] }, scope: ['engineering_model'],
    PROCESS_GROUP: { options: [] }, process: [], parameterMode: 'defaults', customParameters: {}, notes: '',
    primaryFiles: [], formatTaskAttachment: () => '', acceptedReference: null, taskText: 'Temperature controller task',
    resolvedSensorMeasurements: {}, selectSensorMeasurements: value => value, setTaskText() {}, referenceMarker: '',
    activeDocumentEquipment: null, DOCUMENT_EQUIPMENT_MARKER: '\n- equipment: ', taskFiles: [], projectName: 'Project Alpha',
    selectedDomain: { id: 'automotive', label: 'Automotive' }, selectedIndustry: 'automotive', networkArchitecture: 'sensor_ecu_actuator',
    architectureOption: () => selectedArchitecture, architectureAiProposal: '',
    equipmentCounts: { gateways: 0, ecus: 1, sensors: 1, actuators: 0 }, communicationSystemCounts: { CAN: 1 },
    plannedNetworkConnections: 0, equipmentClusterAssignments: [],
    topologyClusterKnowledgeSummary: () => ({ profile: 'none', ruleSummary: [], lessonSummary: [] }),
    workflow, learnedEquipmentAssignments: [], assignmentLearningCorpusSize: 0,
    equipmentClusterSummary: () => '', equipmentClusterGraphPrompt: () => '', selectedActuatorCommands: {}, previewDomain: 'automotive',
    startAttemptRef: { current: null }, wizardRunRef: { current: '' }, requestRevisionRef: { current: undefined },
    pendingCommandRef: { current: null }, acceptedOperationsRef: { current: new Set() }, workflowEpochRef: { current: 0 },
    workflowSignatureRef: { current: '' }, loggedQuestionRef: { current: '' }, missingResponseLogRef: { current: false },
    missingQuestionSignatureRef: { current: '' }, wizardStartLifecycleRef: { current: 0 },
    startSubmissionSequenceRef: { current: 0 },
    stepNavigationIntentRef: { current: 0 }, questionnaireSteps: [{ id: 'project' }, { id: 'equipment' }],
    traceWizardDiagnostic() {}, readActiveProjectId: () => activeProject,
    crypto: { randomUUID: () => `mode-${++generated}` }, performance: { now: () => generated },
    window: {
      sessionStorage: { removeItem() {} }, dispatchEvent() {},
      addEventListener(name, fn) { listeners.set(name, fn); },
      removeEventListener(name, fn) { if (listeners.get(name) === fn) listeners.delete(name); },
    },
    setRunId() {}, setWizardConversation() {}, setReviewProposal() {}, setSubmittedAt() {}, setSubmittedContext() {},
    setPhase() {}, setStep() {}, activateEngineeringAgentWizardSession(projectId) { activations.push(projectId); },
    projectIntakeKey: value => `intake:${value}`, agentErrorText: value => value, recordEquipmentAssignmentLearning: async () => {},
    readConversation: async () => {
      const command = transmitted.at(-1).body.wizard_command;
      return { data: { wizard_operations: { [command.operation_id]: {
        accepted: true, duplicate: false, run_id: command.run_id, operation_id: command.operation_id,
        request_revision: 'mode-receipt-revision', target: command.target,
      } } } };
    },
    sendWizardMessage: (message, options) => {
      transmitted.push(JSON.parse(JSON.stringify({ message, body: options.body })));
      return heldSend;
    },
    getWorkflowSummary: async () => workflow, setWorkflow() {}, WORKFLOW_CHANGED_EVENT: 'workflow-changed',
  };
  const run = actualWizardFunctions(ui)(env);
  const effectEnv = mode => ({ projectId: 'project-a', mode, wizardStartLifecycleRef: env.wizardStartLifecycleRef,
    SETTINGS_EVENT: 'settings-changed', compactProjectId, readActiveProjectId: () => activeProject, window: env.window });
  const cleanupFull = actualLifecycleEffect(ui, effectEnv('full'));
  const pendingSubmission = run.submitQuestionnaire();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(transmitted.length, 1, 'the actual START send is pending');
  assert.equal(isSubmitting, true);
  cleanupFull();
  env.mode = 'can';
  const cleanupCan = actualLifecycleEffect(ui, effectEnv('can'));
  resolveSend();
  await pendingSubmission;
  assert.equal(activations.length, 0, 'a late full-mode receipt cannot activate after the can-mode effect is installed');
  assert.equal(transmitted.length, 1);
  assert.equal(isSubmitting, false, 'the stale completion releases its own busy state');
  assert.deepEqual(busyTransitions, [true, false]);
  cleanupCan();
});

test('an older START completion cannot clear a newer submission owner', async () => {
  const ui = readFileSync(new URL('../ui/agent-chat-core.tsx', import.meta.url), 'utf8');
  let generated = 0;
  let isSubmitting = false;
  const busyTransitions = [];
  const workflow = { context: { engineering_wizard_settings: { bus_participant_limits: { CAN: 4 } } } };
  const selectedArchitecture = { id: 'sensor_ecu_actuator', label: 'Direkt', rules: 'rules' };
  const startSubmissionSequenceRef = { current: 0 };
  let resolveSend;
  const heldSend = new Promise(resolve => { resolveSend = resolve; });
  const transmitted = [];
  const env = {
    acceptWizardStart, retainWizardStartPacket, reuseWizardStartAttempt, wizardStartIntent, wizardStartLifecycleMatches,
    wizardTargets, wizardReceipt, wizardRequestRevision, normalizeEngineeringWizardSettings,
    projectId: 'project-a', runId: 'old-run', mode: 'full', startBlockers: [], effectiveBusy: false, selectedArchitecture,
    commandInFlightRef: { current: false }, setSubmitting(value) { isSubmitting = value; busyTransitions.push(value); }, setStatusError() {},
    technologyGroup: { options: [] }, selectedTechnologies: [], SCOPE_GROUP: { options: [] }, scope: ['engineering_model'],
    PROCESS_GROUP: { options: [] }, process: [], parameterMode: 'defaults', customParameters: {}, notes: '',
    primaryFiles: [], formatTaskAttachment: () => '', acceptedReference: null, taskText: 'Temperature controller task',
    resolvedSensorMeasurements: {}, selectSensorMeasurements: value => value, setTaskText() {}, referenceMarker: '',
    activeDocumentEquipment: null, DOCUMENT_EQUIPMENT_MARKER: '\n- equipment: ', taskFiles: [], projectName: 'Project Alpha',
    selectedDomain: { id: 'automotive', label: 'Automotive' }, selectedIndustry: 'automotive', networkArchitecture: 'sensor_ecu_actuator',
    architectureOption: () => selectedArchitecture, architectureAiProposal: '',
    equipmentCounts: { gateways: 0, ecus: 1, sensors: 1, actuators: 0 }, communicationSystemCounts: { CAN: 1 },
    plannedNetworkConnections: 0, equipmentClusterAssignments: [],
    topologyClusterKnowledgeSummary: () => ({ profile: 'none', ruleSummary: [], lessonSummary: [] }),
    workflow, learnedEquipmentAssignments: [], assignmentLearningCorpusSize: 0,
    equipmentClusterSummary: () => '', equipmentClusterGraphPrompt: () => '', selectedActuatorCommands: {}, previewDomain: 'automotive',
    startAttemptRef: { current: null }, wizardRunRef: { current: '' }, requestRevisionRef: { current: undefined },
    pendingCommandRef: { current: null }, acceptedOperationsRef: { current: new Set() }, workflowEpochRef: { current: 0 },
    workflowSignatureRef: { current: '' }, loggedQuestionRef: { current: '' }, missingResponseLogRef: { current: false },
    missingQuestionSignatureRef: { current: '' }, wizardStartLifecycleRef: { current: 0 }, startSubmissionSequenceRef,
    stepNavigationIntentRef: { current: 0 }, questionnaireSteps: [{ id: 'project' }, { id: 'equipment' }],
    traceWizardDiagnostic() {}, readActiveProjectId: () => 'project-a',
    crypto: { randomUUID: () => `owner-${++generated}` }, performance: { now: () => generated },
    window: { sessionStorage: { removeItem() {} }, dispatchEvent() {} },
    setRunId() {}, setWizardConversation() {}, setReviewProposal() {}, setSubmittedAt() {}, setSubmittedContext() {},
    setPhase() {}, setStep() {}, activateEngineeringAgentWizardSession() {},
    projectIntakeKey: value => `intake:${value}`, agentErrorText: value => value, recordEquipmentAssignmentLearning: async () => {},
    readConversation: async () => {
      const command = transmitted.at(-1).body.wizard_command;
      return { data: { wizard_operations: { [command.operation_id]: {
        accepted: true, duplicate: false, run_id: command.run_id, operation_id: command.operation_id,
        request_revision: 'owner-receipt-revision', target: command.target,
      } } } };
    },
    sendWizardMessage: (message, options) => { transmitted.push(JSON.parse(JSON.stringify({ message, body: options.body }))); return heldSend; },
    getWorkflowSummary: async () => workflow, setWorkflow() {}, WORKFLOW_CHANGED_EVENT: 'workflow-changed',
  };
  const run = actualWizardFunctions(ui)(env);
  const oldSubmission = run.submitQuestionnaire();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(isSubmitting, true);
  assert.equal(transmitted.length, 1);
  // Model a newer submit taking this component's sequence before the old await settles.
  startSubmissionSequenceRef.current += 1;
  env.wizardStartLifecycleRef.current += 1;
  isSubmitting = true;
  resolveSend();
  await oldSubmission;
  assert.equal(isSubmitting, true, 'the older finally block must not release the newer owner');
  assert.deepEqual(busyTransitions, [true]);
});
