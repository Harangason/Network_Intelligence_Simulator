import { expectIntakeStartReady, expectPrestartOverview, startReviewedIntake } from './support/wizard-intake';
import { test, expect, type Page } from 'playwright/test';
import { readFile } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { WizardProgressWatchdog, WIZARD_STEPS, WIZARD_DONE } from './support/wizard-progress-watchdog';
import { reviewVirtualTransports } from './support/native-transport-fixtures';

const steps = WIZARD_STEPS;
const done = WIZARD_DONE;

async function openSimulationRun(page: Page) {
  const controls = page.locator('[aria-controls="simulation-controls"]');
  if (await controls.getAttribute('aria-expanded') === 'false') await controls.click();
  const panel = page.locator('.simulation-command-panel');
  if (await panel.getAttribute('open') === null) await panel.locator(':scope > summary').click();
}
type WriteTiming = { url: string; started: number; duration_ms?: number; status?: number; failure?: string };
const writeTimings = new Map<string, WriteTiming[]>();
const workflowPageFailures = new WeakMap<Page, string[]>();
const progressMilestones = new Map<string, unknown[]>();

test.beforeEach(async ({ page }, info) => {
  const rows: WriteTiming[] = [];
  writeTimings.set(info.testId, rows);
  workflowPageFailures.set(page, []);
  progressMilestones.set(info.testId, []);
  const requests = new Map<object, WriteTiming>();
  page.on('request', request => {
    if (!['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method())) return;
    const row = { url: request.url(), started: Date.now() };
    rows.push(row); requests.set(request, row);
  });
  page.on('response', response => {
    const row = requests.get(response.request());
    if (row) row.status = response.status();
    if (response.status() === 413 && /^\/api\/engineering\/workflow(?:\/|$)/.test(new URL(response.url()).pathname)) {
      workflowPageFailures.get(page)!.push(`HTTP 413: ${response.url()}`);
    }
  });
  page.on('requestfinished', request => {
    const row = requests.get(request);
    if (row) row.duration_ms = Date.now() - row.started;
  });
  page.on('requestfailed', request => {
    const row = requests.get(request);
    if (row) { row.duration_ms = Date.now() - row.started; row.failure = request.failure()?.errorText; }
  });
});

test.afterEach(async ({ page }, info) => {
  await info.attach('write-request-timings', { body: JSON.stringify(writeTimings.get(info.testId) || []), contentType: 'application/json' });
  await info.attach('workflow-progress-boundaries', { body: JSON.stringify(progressMilestones.get(info.testId) || []), contentType: 'application/json' });
  await info.attach('workflow-page-failures', { body: JSON.stringify(workflowPageFailures.get(page) || []), contentType: 'application/json' });
  writeTimings.delete(info.testId);
  progressMilestones.delete(info.testId);
  expect(workflowPageFailures.get(page), 'The underlying engineering page must remain readable throughout reload and recovery.').toEqual([]);
  await expect(page.getByRole('heading', {name: 'Die Ansicht konnte nicht geladen werden.', exact: true}),
    'A crashed parameter or engineering page must never count as a successful wizard detour.').not.toBeVisible();
});

async function assertEngineeringPageHealthy(page: Page) {
  expect(workflowPageFailures.get(page), 'A working wizard overlay must not conceal a workflow HTTP 413.').toEqual([]);
  expect(await page.getByText('Engineering-API nicht erreichbar', { exact: true }).isVisible(),
    'The underlying engineering page must not show its API error view.').toBe(false);
  await expect(page.getByRole('heading', {name: 'Die Ansicht konnte nicht geladen werden.', exact: true})).not.toBeVisible();
}

async function readProject(page: Page, project: string, path: string) {
  // Recover only a peer connection reset on this idempotent read. HTTP errors,
  // malformed data and all continuity assertions remain failures within 60s.
  const result = await page.request.get(path, { headers: { 'X-Project-ID': project }, timeout: 60_000, maxRetries: 2 });
  try {
    if (!result.ok()) throw new Error(`${path}: HTTP ${result.status()} ${(await result.text()).slice(0, 4000)}`);
    return await result.json();
  } finally {
    // Playwright otherwise retains every polled response until context teardown.
    // Keep the parsed evidence, release its duplicate transport body immediately.
    await result.dispose();
  }
}

async function readWarningReviewState(page: Page, project: string) {
  const authority = await readProject(page, project, '/api/engineering/workflow?view=summary');
  const parameters = await readProject(page, project, '/api/engineering/workflow/parameters');
  const verified = await readProject(page, project, '/api/engineering/workflow?view=summary');
  expect(parameters.project_id).toBe(project);
  expect(authority.project_id).toBe(project);
  expect(verified.project_id).toBe(project);
  for (const field of ['run_id', 'request_revision'])
    expect(verified.context.agent_execution?.[field]).toBe(authority.context.agent_execution?.[field]);
  return { project_id: verified.project_id, statuses: verified.statuses,
    context: { agent_execution: { run_id: verified.context.agent_execution?.run_id,
      request_revision: verified.context.agent_execution?.request_revision } },
    parameters: { preflight_warning_approval: parameters.parameters.preflight_warning_approval } };
}

async function openWizard(page: Page, project: string) {
  await page.goto(`/studio/engineering?assistant=project&project=${project}`, { waitUntil: 'load' });
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await expect(dialog).toBeVisible();
  await assertEngineeringPageHealthy(page);
  return dialog;
}

test('project naming form cards use the full wizard width @layout', async ({ page }) => {
  const dialog = await openWizard(page, 'nis-e2e-project-name-layout-' + randomUUID());
  const step = dialog.locator('fieldset.agent-project-name-step');
  await expect(step).toBeVisible();
  const stepWidth = await step.evaluate(element => element.getBoundingClientRect().width);
  const cards = await step.locator(':scope > label').all();
  expect(cards).toHaveLength(4);
  for (const card of cards) {
    const width = await card.evaluate(element => element.getBoundingClientRect().width);
    expect(width).toBeGreaterThan(stepWidth * 0.85);
  }
});

async function allObjects(page: Page, project: string, resource: string) {
  const items: any[] = [];
  for (let offset = 0; ; offset += 500) {
    const response = await readProject(page, project, `/api/engineering/${resource}?limit=500&offset=${offset}`);
    items.push(...response.items);
    if (response.items.length < 500) return items;
  }
}

async function restartApplication(page: Page, crash = false) {
  const container = process.env.NIS_E2E_APP_CONTAINER!;
  expect(container).toMatch(/^nis-e2e-app-[a-f0-9]+$/);
  const docker = process.env.NIS_TEST_DOCKER || 'docker';
  const label = execFileSync(docker, ['inspect', container, '--format', '{{index .Config.Labels "networkis.test"}}'], { encoding: 'utf8' }).trim();
  expect(label).toBe('disposable');
  execFileSync(docker, ['restart', ...(crash ? ['-t', '0'] : []), container], { timeout: 60_000 });
  await expect.poll(async () => {
    try { return (await page.request.get('/api/ready', { timeout: 2000 })).ok(); } catch { return false; }
  }, { timeout: 120_000 }).toBe(true);
}

async function verifySignalContracts(page: Page, project: string, expected: Record<string, unknown>) {
  const [hardware, functions, messages, signals] = await Promise.all(
    ['hardware-nodes', 'functions', 'messages', 'signals'].map(resource => allObjects(page, project, resource)));
  const nodes = new Map(hardware.map(item => [item.id, item]));
  const functionsById = new Map(functions.map(item => [item.id, item]));
  const messagesById = new Map(messages.map(item => [item.id, item]));
  const contracts: Record<string, unknown> = {};
  for (const signal of signals) {
    const message = messagesById.get(signal.message_id);
    expect(message).toBeTruthy();
    const reference = message.configuration.communication_contract.producer_ref;
    const fn = functionsById.get(reference);
    const owner = nodes.get(reference) || (fn && nodes.get(fn.hardware_node_id));
    const producer = owner?.device_type === 'Gateway' ? '$gateway' : (nodes.get(reference) || fn)?.name;
    expect(producer).toBeTruthy();
    const key = [producer, message.name, signal.name].join(' :: ');
    expect(contracts[key], 'Semantic signal identity must be unique: ' + key).toBeUndefined();
    contracts[key] = {
      ...Object.fromEntries(['start_bit', 'length_bits', 'data_type', 'factor', 'offset_value',
        'unit', 'min_value', 'max_value', 'byte_order'].map(field => [field, signal[field] ?? null])),
      enum_values: signal.data?.enum_values ?? null,
      semantic_type: signal.semantic?.semantic_type ?? null,
      generation_role: signal.configuration?.generation_role ?? null,
    };
  }
  expect(contracts, 'Every original signal and its explicit encoding must survive generation.').toEqual(expected);
}

async function verifyArtifacts(page: Page, project: string, minimumCanonicalSignals: number, internalController?: string,
  expectedParameters?: Record<string, unknown>, expectedNativeRates?: Record<string, Record<string, number>>) {
  // The completed model is stable; these independent reads need no serial waits.
  const [workflow, jobList, snapshots, signals, messages] = await Promise.all([
    readProject(page, project, '/api/engineering/workflow?view=summary'),
    readProject(page, project, '/api/simulations'),
    readProject(page, project, '/api/engineering/workflow/snapshots'),
    allObjects(page, project, 'signals'),
    allObjects(page, project, 'messages'),
  ]);
  expect(Object.keys(workflow.statuses).sort()).toEqual([...steps].sort());
  for (const step of steps) expect(done.has(workflow.statuses[step]), `${step}: ${workflow.statuses[step]}`).toBeTruthy();
  const jobs = jobList.jobs;
  expect(jobs).toHaveLength(1);
  expect(jobs[0].status).toBe('completed');
  const snapshot = snapshots.simulations.find((item: { job_id: string }) => item.job_id === jobs[0].id);
  expect(snapshot).toBeTruthy();
  const full = await readProject(page, project, `/api/engineering/workflow/simulation-snapshots/${snapshot.id}`);
  if (expectedParameters) {
    const { data_bitrate, can_fd_data_prescaler, ...runtimeParameters } = expectedParameters;
    expect(full.configuration.parameters).toMatchObject(runtimeParameters);
    const canFdNetworks = full.configuration.networks.filter((network: any) => network.technology === 'can_fd');
    expect(canFdNetworks.length, 'The edited CAN-FD configuration must reach a physical simulation network.').toBeGreaterThan(0);
    for (const network of canFdNetworks) expect(network).toMatchObject({ data_bitrate, can_fd_data_prescaler });
  }
  if (expectedNativeRates) {
    for (const [technology, rates] of Object.entries(expectedNativeRates)) {
      const networks = full.configuration.networks.filter((network: any) => network.technology === technology);
      expect(networks.length, `Saved ${technology} rates must reach the frozen simulation.`).toBeGreaterThan(0);
      for (const network of networks) expect(network).toMatchObject(rates);
    }
  }
  const assessment = full.result.assessment;
  expect(assessment.scope_coverage.scope_mode).toBe('ALL');
  expect(assessment.scope_coverage.complete).toBe(true);
  expect(assessment.conformance).toBe('PASS');
  expect(assessment.failed_route_count).toBe(0);
  expect(signals.length, 'The full canonical signal inventory must survive generation.').toBeGreaterThanOrEqual(minimumCanonicalSignals);
  const excluded = assessment.scope_coverage.transport_exclusions ?? [];
  for (const item of excluded) {
    const message = messages.find(row => row.id === item.message_id);
    expect(message, `Excluded message ${item.message_id} must exist.`).toBeTruthy();
    expect(message.configuration.routing.enabled).toBe(false);
    const contract = message.configuration.communication_contract;
    expect(contract.consumer_refs).toEqual([]);
    expect(item.reason_code).toBe(contract.role === 'INTERNAL_STATE'
      ? 'INTERNAL_STATE_NOT_ROUTED' : 'EXPLICIT_FUNCTION_OUTPUT_NOT_ROUTED');
  }
  if (internalController) {
    const nodes = await allObjects(page, project, 'hardware-nodes');
    const controller = nodes.find(item => item.name === internalController);
    expect(excluded.length).toBeGreaterThan(0);
    for (const item of excluded) {
      const message = messages.find(row => row.id === item.message_id);
      expect(message.configuration.communication_contract).toMatchObject({ role: 'INTERNAL_STATE', scope: 'INTERNAL', producer_ref: controller.id, consumer_refs: [] });
    }
  }
  const excludedSignals = new Set(excluded.flatMap((item: { signal_ids: string[] }) => item.signal_ids));
  expect(assessment.observed_signal_count, 'ALL must observe every canonical signal with a transport obligation.').toBe(signals.length - excludedSignals.size);
  for (const key of ['missing_observed_signal_ids', 'missing_observed_route_ids', 'missing_observed_network_ids']) expect(assessment[key]).toEqual([]);
  const trace = await readProject(page, project, `/api/simulations/${jobs[0].id}/trace-window?limit=10`);
  expect(trace.count).toBeGreaterThan(0);
  expect(trace.events.some((item: { signals?: unknown[] }) => item.signals && Object.keys(item.signals).length)).toBeTruthy();
  return { workflow, job: jobs[0].id, snapshot: snapshot.id, trace_events: full.result.trace.events, assessment, parameter_proof: expectedParameters ? {
    saved: expectedParameters, simulation_rates: full.configuration.networks.map((network: any) => ({
      technology: network.technology, bitrate: network.bitrate,
      arbitration_bitrate: network.arbitration_bitrate, data_bitrate: network.data_bitrate,
      hardware_evidence: network.hardware_evidence,
    })),
  } : undefined };
}

type RestoredWizardExecution = { projectId: string; runId: string; requestRevision: string };

type ParameterReturnScenario = {
  technology: string;
  fields: Record<string, string>;
  native: Record<string, number>;
  editFields?: string[];
};

// Exercise the user's detour, including repeated saves in an existing run.
// Reads inspect real persisted state; writes and return navigation use the UI.
async function repeatParameterReturn(page: Page, project: string, proposalId: string,
  scenarios: ParameterReturnScenario[], seeds = [41, 43, 42]): Promise<RestoredWizardExecution> {
  expect(scenarios.length).toBeGreaterThan(0);
  expect(seeds.length).toBeGreaterThan(0);
  const before = await readProject(page, project, '/api/engineering/workflow?view=summary');
  expect(before.project_id).toBe(project);
  const identity = before.context.agent_execution;
  expect(identity.run_id).toBeTruthy();
  expect(identity.request_revision).toBeTruthy();
  const nodeIds = (await allObjects(page, project, 'hardware-nodes')).map(item => item.id).sort();
  const starts: unknown[] = [];
  const trackStarts = (request: import('playwright/test').Request) => {
    if (request.url().endsWith('/api/agent/chat') && request.method() === 'POST'
      && request.postDataJSON()?.wizard_command?.action === 'START') starts.push(request.postDataJSON());
  };
  const evidence: unknown[] = [];
  page.on('request', trackStarts);
  try {
    const wizard = page.getByRole('dialog', {name: 'Engineering-Auftrag erstellen'});
    if (await wizard.isVisible()) {
      // A captured API START does not activate a browser wizard session. Enter
      // parameters through the actual workflow card, just as a user does.
      await wizard.locator('.agent-wizard-progress-card[href*="mode=parameters"]').click();
      await expect(page.getByRole('button', {name: 'Zurück zum Auftrag', exact: true})).toBeVisible();
    }
    for (const [cycle, seed] of seeds.entries()) {
      for (const scenario of scenarios) {
        await page.goto(`/studio?mode=parameters&project=${encodeURIComponent(project)}&technology=${scenario.technology}&proposal=${proposalId}#parameter-findings`);
        await assertEngineeringPageHealthy(page);
        const common = page.locator('.parameter-group-common');
        for (const [field, value] of Object.entries(scenario.fields)) {
          const input = page.locator(`#${field}`);
          const details = input.locator('xpath=ancestor::details[1]');
          if (await details.count() && await details.getAttribute('open') === null)
            await details.locator(':scope > summary').click();
          if (scenario.editFields?.includes(field)) await input.fill(value);
          else await expect(input).toHaveValue(value);
        }
        await common.locator('#seed').fill(String(seed));
        const parameterWriteStarted = performance.now();
        const parameterWrite = page.waitForResponse(response =>
          new URL(response.url()).pathname === '/api/engineering/workflow/parameters'
          && response.request().method() === 'PATCH'
          && response.request().headers()['x-project-id'] === project, {timeout: 180_000});
        await page.getByRole('button', {name: 'Parameter speichern →', exact: true}).click();
        const parameterCommitResponse = await parameterWrite;
        if (!parameterCommitResponse.ok()) throw new Error(
          `Parameter write HTTP ${parameterCommitResponse.status()}: ${(await parameterCommitResponse.text()).slice(0, 4000)}`);
        const parameterCommit = await parameterCommitResponse.json();
        const parameterWriteMs = performance.now() - parameterWriteStarted;
        expect(parameterCommit.project_id).toBe(project);
        expect(parameterWriteMs, 'The real manual parameter write retains its separate 180-second bound.').toBeLessThanOrEqual(180_000);
        await expect(page.getByText('Technologie- und Timing-Parameter gespeichert.')).toBeVisible();
        const saved = await readProject(page, project, '/api/engineering/workflow/parameters');
        expect(saved.project_id).toBe(project);
        expect(saved.parameters.parameter_provenance.duration_s).toEqual({source:'TECHNOLOGY_DEFAULT',value:1});
        const scoped = saved.parameters.technology_parameters[scenario.technology];
        const assumed = saved.parameters.simulation_parameter_assumptions?.[scenario.technology];
        expect(scoped.values.seed).toBe(seed);
        const nativeValues = {...assumed?.values, ...scoped.values};
        expect(nativeValues).toMatchObject(scenario.native);
        for (const [key, value] of Object.entries(scenario.native)) {
          const confirmed = Object.hasOwn(scoped.values, key);
          expect((confirmed ? scoped : assumed).provenance[key]).toMatchObject(confirmed
            ? {source: 'USER_CONFIRMED', status: 'CONFIRMED', value}
            : {source: 'NIS_SIMULATION_ASSUMPTION', status: 'ASSUMED', technology: scenario.technology, hardware_evidence: false, value});
        }
        const userValues = await readProject(page, project, '/api/engineering/workflow/parameters/user-defined-values');
        expect(userValues.project_id).toBe(project);
        expect(userValues.value_origin).toBe('USER_DEFINED_VALUE');
        expect(userValues.parameters.technology_defaults).toBeUndefined();
        expect(userValues.parameters.technology_parameters[scenario.technology]).toEqual(scoped);
        const stale = await readProject(page, project, `/api/engineering/agent/proposals/${proposalId}?view=status`);
        expect(stale.data.status).toBe('OUTDATED');
        const canonicalIds = stale.data.canonical_ids;
        // Observe only the new document's real UI review: an old review can
        // finish during reload, after its response body has been discarded.
        let reloadedDocumentAt = Infinity;
        const markReloadedDocument = (frame: import('playwright/test').Frame) => {
          if (frame === page.mainFrame()) reloadedDocumentAt = Date.now();
        };
        page.on('framenavigated', markReloadedDocument);
        const reviewResponse = page.waitForResponse(response => {
          const url = new URL(response.url());
          return url.pathname === '/api/engineering/workflow/parameters/review'
            && url.searchParams.get('proposal') === proposalId
            && response.request().method() === 'GET'
            && response.request().headers()['x-project-id'] === project
            && response.request().timing().startTime >= reloadedDocumentAt;
        }, {timeout: 60_000});
        try {
          await page.reload();
        } finally {
          page.off('framenavigated', markReloadedDocument);
        }
        const actualReviewResponse = await reviewResponse;
        expect(actualReviewResponse.ok(), await actualReviewResponse.text()).toBe(true);
        const review = await actualReviewResponse.json();
        expect(review.edit_token).toBe(saved.edit_token);
        await expect(common.locator('#seed')).toHaveValue(String(seed));
        for (const [field, value] of Object.entries(scenario.fields)) {
          const input = page.locator(`#${field}`);
          const details = input.locator('xpath=ancestor::details[1]');
          if (await details.count() && await details.getAttribute('open') === null)
            await details.locator(':scope > summary').click();
          await expect(input).toHaveValue(value);
        }
        const selectedFindings = review.findings.filter((finding: {technology:string}) => finding.technology === scenario.technology);
        if (selectedFindings.length && selectedFindings.every((finding: {code:string}) => finding.code === 'CAPACITY_DEVICE_EVIDENCE_MISSING')) {
          await expect(page.locator('#parameter-findings form')).toHaveCount(0);
          await expect(page.locator('#parameter-findings [role="alert"]')).toHaveCount(0);
          await expect(page.locator('#parameter-findings')).toContainText('kein Simulationsblocker');
        }
        // Keep the existing delayed-restore regression, using real responses.
        let resumeRestore!: () => void;
        const restorePause = new Promise<void>(resolve => { resumeRestore = resolve; });
        const delayRestore = async (route: import('playwright/test').Route) => {
          await restorePause; await route.continue();
        };
        const delayed = cycle === 0 && scenario === scenarios[0];
        if (delayed) await page.route('**/api/engineering/workflow?view=summary', delayRestore);
        const dialog = page.getByRole('dialog', {name: 'Engineering-Auftrag erstellen'});
        try {
          await page.getByRole('button', {name: 'Zurück zum Auftrag', exact: true}).click();
          if (delayed) {
            await expect(dialog.getByRole('region', {name: 'Gespeicherten Auftrag wiederherstellen'})).toBeVisible();
            await expect(dialog).not.toContainText('Projektname: Schritt 1');
          }
        } finally {
          resumeRestore();
          if (delayed) await page.unrouteAll({behavior: 'wait'});
        }
        // Match the existing proposal-review readiness budget below. The new
        // return assertion must not impose a shorter limit on the large model.
        await expect(dialog.getByRole('region', {name: 'Engineering-Vorschlag'}))
          .toContainText('Geprüft · Freigabe offen', {timeout: 60_000});
        await expect(dialog).toContainText('Statusübersicht: Schritt 5 von 5');
        const restored = await readProject(page, project, '/api/engineering/workflow?view=summary');
        expect(restored.project_id).toBe(project);
        expect(restored.context.agent_execution.run_id).toBe(identity.run_id);
        expect(restored.context.agent_execution.request_revision).toBe(identity.request_revision);
        expect(restored.context.agent_execution.state).toBe('REVIEW_REQUIRED');
        expect(restored.context.agent_execution.step).toBe(identity.step);
        for (const step of steps) if (done.has(before.statuses[step]))
          expect(done.has(restored.statuses[step]), `Returning must preserve completed stage ${step}.`).toBe(true);
        const conversation = await readProject(page, project, '/api/engineering/agent/conversation');
        expect(conversation.data.active_proposal).toBe(proposalId);
        const fresh = await readProject(page, project, `/api/engineering/agent/proposals/${proposalId}?view=status`);
        expect(fresh.data.status).toBe('VALIDATED');
        expect(fresh.data.canonical_ids).toEqual(canonicalIds);
        expect((await allObjects(page, project, 'hardware-nodes')).map(item => item.id).sort()).toEqual(nodeIds);
        const after = await readProject(page, project, '/api/engineering/workflow/parameters');
        expect(after.parameters).toEqual(saved.parameters);
        expect(starts, 'Returning from parameters must never restart this run.').toEqual([]);
        evidence.push({cycle: cycle + 1, technology: scenario.technology, seed, run_id: identity.run_id,
          parameter_write_ms: parameterWriteMs, parameter_write_status: parameterCommitResponse.status(),
          proposal_id: proposalId, saved_values: scoped, assumptions: assumed,
          restored_status: fresh.data.status, canonical_ids: canonicalIds});
      }
    }
  } finally {
    page.off('request', trackStarts);
    await test.info().attach('repeated-parameter-return', {body: JSON.stringify(evidence), contentType: 'application/json'});
  }
  return { projectId: project, runId: identity.run_id, requestRevision: identity.request_revision };
}

async function completeThroughWizard(page: Page, project: string, restart: boolean, expectedHardware: string[] = [], crashSimulation = false,
  expectedSignals?: Record<string, unknown>, afterFirstModelApplied?: () => Promise<void>, stopOnEvidenceBlock = false,
  beforeProposalReview?: (proposalId: string, proposalType: string) => Promise<void | 'STOP_AFTER_REVIEW' | RestoredWizardExecution>) {
  let reviewCount = 0;
  let runId: string | undefined;
  const reviewed = new Set<string>();
  let restartedJobId: string | undefined;
  let restoredExecution: RestoredWizardExecution | undefined;
  const reopenWizardForSameExecution = async (before: any) => {
    expect(before.project_id).toBe(project);
    const expected = before.context.agent_execution;
    expect(expected?.run_id).toBeTruthy();
    expect(expected?.request_revision).toBeTruthy();
    await openWizard(page, project);
    const restored = await readProject(page, project, '/api/engineering/workflow?view=summary');
    expect(restored.project_id).toBe(before.project_id);
    expect(restored.context.agent_execution?.run_id).toBe(expected.run_id);
    expect(restored.context.agent_execution?.request_revision).toBe(expected.request_revision);
    restoredExecution = { projectId: project, runId: expected.run_id, requestRevision: expected.request_revision };
  };
  let watchdog = new WizardProgressWatchdog(performance.now());
  for (let checkpoint = 0; checkpoint < 16; checkpoint++) {
    let workflow: any;
    let proposalId = '';
    let readyVersion = '';
    let readySince = 0;
    const isCheckpoint = async () => {
      watchdog.remaining(performance.now());
      await assertEngineeringPageHealthy(page);
      workflow = await readProject(page, project, '/api/engineering/workflow?view=summary');
      const progress = watchdog.observe(workflow, performance.now());
      const execution = workflow.context.agent_execution;
      const restoredExecutionMatches = Boolean(restoredExecution
        && workflow.project_id === restoredExecution.projectId
        && execution?.run_id === restoredExecution.runId
        && execution?.request_revision === restoredExecution.requestRevision);
      if (restoredExecution && (!restoredExecutionMatches || !['RUNNING', 'READY_TO_CONTINUE', 'REVIEW_REQUIRED'].includes(execution?.state))) restoredExecution = undefined;
      if (progress.advanced) progressMilestones.get(test.info().testId)!.push({
        at: new Date().toISOString(), frontier: progress.frontier,
        completedThrough: steps[progress.frontier - 1],
        project: workflow.project_id, execution: workflow.context.agent_execution,
      });
      if (crashSimulation && !restartedJobId && done.has(workflow.statuses.validation)) {
        const jobs = (await readProject(page, project, '/api/simulations')).jobs;
        const running = jobs.find((job: { status: string }) => job.status === 'running');
        if (running) {
          restartedJobId = running.id;
          await restartApplication(page, true);
          await reopenWizardForSameExecution(workflow);
          return false;
        }
      }
      if (steps.every(step => done.has(workflow.statuses[step]))) return true;
      if (execution?.state === 'REVIEW_REQUIRED') {
        const conversation = await readProject(page, project, '/api/engineering/agent/conversation');
        proposalId = conversation.data.active_proposal;
        // Polling may still expose the just-applied review while the UI starts
        // its durable continuation. Wait for a distinct proposal, not its label.
        return Boolean(proposalId) && !reviewed.has(proposalId);
      }
      if (execution?.state === 'READY_TO_CONTINUE' || (execution?.state === 'BLOCKED' && execution.recoverable === true)) {
        if (readyVersion !== execution.updated_at) {
          readyVersion = execution.updated_at; readySince = Date.now();
        }
        // While a large continuation is generating, the last committed server
        // checkpoint can still be READY. Act only when the UI offers it too.
        const buttonName = execution?.state === 'READY_TO_CONTINUE' && restoredExecutionMatches ? 'Auswertung fortsetzen' : 'Auftrag fortsetzen';
        const button = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' })
          .getByRole('button', { name: buttonName, exact: true });
        return Date.now() - readySince > 5000 && await button.evaluateAll(buttons => buttons.some(button => !(button as HTMLButtonElement).disabled && button.getClientRects().length > 0 && getComputedStyle(button).visibility !== "hidden"));
      }
      return ['BLOCKED', 'FAILED', 'INCOMPLETE'].includes(execution?.state);
    };
    // A single poll previously timed all of Capacity -> Intelligence together.
    // Bound each genuine stage advance, while retries and restarts retain their
    // remaining deadline. The independent 20-minute test timeout is unchanged.
    let attempt = 0;
    while (!await isCheckpoint()) {
      const remaining = watchdog.remaining(performance.now());
      await page.waitForTimeout(Math.min([500, 1000, 2000][Math.min(attempt++, 2)], remaining));
    }
    runId ??= workflow.context.agent_execution?.run_id;
    expect(workflow.context.agent_execution?.run_id).toBe(runId);
    if (steps.every(step => done.has(workflow.statuses[step]))) {
      if (crashSimulation) expect(restartedJobId, 'A real running simulation must be observed and interrupted.').toBeTruthy();
      return { runId, reviewed: [...reviewed], restartedJobId };
    }
    const execution = workflow.context.agent_execution;
    const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    if (stopOnEvidenceBlock && execution?.state === 'BLOCKED' && execution.blocking_findings?.length) {
      throw new Error(`Wizard BLOCKED at ${execution.step}: ${execution.message}`);
    }
    if (execution?.state === 'BLOCKED' && execution.message?.includes('READY_WITH_WARNINGS')) {
      const beforeReview = await readWarningReviewState(page, project);
      const preflight = await readProject(page, project, '/api/engineering/preflight');
      const warnings = dialog.getByRole('region', { name: 'Preflight-Warnungen' });
      await expect(warnings.getByRole('listitem').first()).toBeVisible();
      const started = performance.now(), startedWall = Date.now();
      watchdog.remaining(started);
      const approvalResponse = page.waitForResponse(response => new URL(response.url()).pathname === '/api/engineering/preflight/warnings/approve'
        && response.request().method() === 'POST', { timeout: 180_000 });
      await warnings.getByRole('button', { name: 'Warnungen freigeben und fortsetzen' }).click();
      const approved = await approvalResponse;
      const receipt = await approved.json();
      const afterReview = await readWarningReviewState(page, project);
      const proof = { before: beforeReview, after: afterReview, snapshotId: preflight.id,
        requestProject: approved.request().headers()['x-project-id'], submitted: approved.request().postDataJSON(),
        status: approved.status(), response: receipt, started, startedWall, finishedWall: Date.now() };
      const committedAt = performance.now();
      const committed = watchdog.commitWarningReview(proof, committedAt);
      await test.info().attach('verified-warning-review-proof', { body: JSON.stringify({ proof, committedAt, committed }), contentType: 'application/json' });
      progressMilestones.get(test.info().testId)!.push({ at: new Date().toISOString(), manualWarningApproval: committed.approvalIdentity,
        frontier: committed.frontier, project, execution: afterReview.context.agent_execution, approval: receipt.approval });
      await expect.poll(async () => (await readProject(page, project, '/api/engineering/workflow?view=summary')).context.agent_execution?.updated_at,
        { timeout: expectedHardware.length > 100 ? 180_000 : 60_000 }).not.toBe(execution.updated_at);
      continue;
    }
    if (['BLOCKED', 'FAILED', 'INCOMPLETE'].includes(execution?.state) && execution.recoverable !== true) {
      const conversation = await readProject(page, project, '/api/engineering/agent/conversation');
      const id = conversation.data?.active_proposal;
      const proposal = id ? await readProject(page, project, `/api/engineering/agent/proposals/${id}`) : null;
      await test.info().attach('wizard-blocker', { body: JSON.stringify({ execution,
        proposal: proposal?.data?.validation_result, visible: await dialog.innerText() }), contentType: 'application/json' });
      throw new Error(`Wizard ${execution.state} at ${execution.step}: ${execution.message}`);
    }
    if (execution?.state === 'READY_TO_CONTINUE' || (execution?.state === 'BLOCKED' && execution.recoverable === true)) {
      const restoredResume = execution?.state === 'READY_TO_CONTINUE' && restoredExecution
        && workflow.project_id === restoredExecution.projectId
        && execution?.run_id === restoredExecution.runId
        && execution?.request_revision === restoredExecution.requestRevision;
      const buttonName = restoredResume ? 'Auswertung fortsetzen' : 'Auftrag fortsetzen';
      const button = dialog.getByRole('button', { name: buttonName, exact: true });
      const continuationStarted = performance.now();
      const continuationDeadline = continuationStarted + Math.min(60_000, watchdog.remaining(continuationStarted));
      const restoredContinueRequest = restoredResume ? page.waitForRequest(request => request.url().endsWith('/api/agent/chat')
        && request.method() === 'POST' && request.postDataJSON()?.wizard_command?.action === 'CONTINUE', { timeout: Math.max(1, continuationDeadline - performance.now()) }) : undefined;
      if (restoredContinueRequest) void restoredContinueRequest.catch(() => undefined);
      try {
        await button.click({ timeout: 2000 });
        if (restoredResume) {
          const request = await restoredContinueRequest!;
          const command = request.postDataJSON()?.wizard_command;
          expect(new URL(page.url()).searchParams.get('project')).toBe(project);
          expect(command?.run_id).toBe(runId);
          expect(command?.request_revision).toBe(execution.request_revision);
        }
      } catch (error) {
        const latest = await readProject(page, project, '/api/engineering/workflow?view=summary');
        if (restoredResume) throw error;
        if (latest.context.agent_execution?.updated_at === execution.updated_at && await button.evaluateAll(buttons => buttons.some(button => !(button as HTMLButtonElement).disabled && button.getClientRects().length > 0 && getComputedStyle(button).visibility !== "hidden"))) throw error;
        continue;
      }
      await expect.poll(async () => {
        const latest = await readProject(page, project, '/api/engineering/workflow?view=summary');
        if (restoredResume) {
          expect(performance.now(), 'Restored continuation must remain inside the existing operation deadline.').toBeLessThan(continuationDeadline);
          expect(latest.project_id).toBe(project);
          expect(latest.context.agent_execution?.run_id).toBe(runId);
          expect(latest.context.agent_execution?.request_revision).toBe(execution.request_revision);
        }
        return latest.context.agent_execution?.updated_at !== execution.updated_at
          || latest.context.agent_execution?.state === 'RUNNING'
          || latest.statuses?.[execution.step] === 'IN_PROGRESS';
      }, { timeout: restoredResume ? Math.max(1, continuationDeadline - performance.now()) : 60_000 }).toBe(true);
      if (restoredResume) restoredExecution = undefined;
      continue;
    }
    // Only the first explicitly named hardware review consumes change rows.
    // Other checkpoints need the authoritative type/status, not the full model.
    const includeChanges = reviewCount === 0 && expectedHardware.length > 0;
    const candidate = await readProject(page, project,
      `/api/engineering/agent/proposals/${proposalId}${includeChanges ? "" : "?view=status"}`);
    if (candidate.data.proposal_type === 'WIZARD_ENGINEERING_MODEL' && reviewCount === 0 && expectedHardware.length) {
      const hardware = candidate.data.changes
        .filter((change: { object_type: string }) => change.object_type === 'HardwareNode')
        .map((change: { data: { name: string } }) => change.data.name);
      expect(hardware, 'The UI must preserve the hardware explicitly named in the user request.')
        .toEqual(expect.arrayContaining(expectedHardware));
    }
    expect(reviewed.has(proposalId), 'The same proposal must not request review twice.').toBe(false);
    const reviewAction = await beforeProposalReview?.(proposalId, candidate.data.proposal_type);
    if (reviewAction === 'STOP_AFTER_REVIEW') {
      // Explicit targeted coverage: the selected pending proposal has been
      // exercised but is not applied and this is not nine-stage completion.
      return { runId, reviewed: [...reviewed], restartedJobId,
        reviewOnly: { proposalId, proposalType: candidate.data.proposal_type } };
    }
    if (reviewAction && typeof reviewAction === 'object') {
      // Parameter navigation reloads the document too. Bind its verified
      // identity before approval so the later passive resume is explicit.
      expect(reviewAction.projectId).toBe(project);
      expect(reviewAction.runId).toBe(execution.run_id);
      expect(reviewAction.requestRevision).toBe(execution.request_revision);
      const restored = await readProject(page, project, '/api/engineering/workflow?view=summary');
      expect(restored.project_id).toBe(reviewAction.projectId);
      expect(restored.context.agent_execution?.run_id).toBe(reviewAction.runId);
      expect(restored.context.agent_execution?.request_revision).toBe(reviewAction.requestRevision);
      restoredExecution = reviewAction;
    }
    const applyResponse = page.waitForResponse(response => response.url().includes(`/proposals/${proposalId}/approve-apply`) && response.request().method() === 'POST', { timeout: 180_000 });
    const approval = dialog.getByRole('button', { name: /^(Freigeben, übernehmen & fortfahren|Übernehmen & fortfahren)$/ });
    await expect(approval).toBeEnabled({ timeout: 60_000 });
    await approval.click();
    const applied = await applyResponse;
    if (!applied.ok()) throw new Error(`HTTP ${applied.status()}: ${(await applied.text()).slice(0, 4000)}`);
    expect((await applied.json()).data.status).toBe('APPLIED');
    reviewed.add(proposalId); reviewCount++;
    // A distinct, actually committed manual review starts the next automatic
    // section. Its write still has the separate unchanged 180-second limit.
    watchdog = new WizardProgressWatchdog(performance.now(), workflow);
    if (candidate.data.proposal_type === 'WIZARD_ENGINEERING_MODEL' && expectedSignals) {
      await verifySignalContracts(page, project, expectedSignals);
    }
    if (reviewCount === 1 && afterFirstModelApplied) {
      await afterFirstModelApplied();
      // This one test explicitly submits AMEND and waits for its receipt. Only
      // that deliberate action permits binding its new request revision.
      const amended = await readProject(page, project, '/api/engineering/workflow?view=summary');
      expect(amended.context.agent_execution?.run_id).toBe(runId);
      watchdog = new WizardProgressWatchdog(performance.now(), amended);
    }
    if (reviewCount === 1) {
      const beforeRestore = await readProject(page, project, '/api/engineering/workflow?view=summary');
      expect(beforeRestore.context.agent_execution?.run_id).toBe(runId);
      await reopenWizardForSameExecution(beforeRestore); // Explicit restore path after a real commit.
    }
    if (restart && reviewCount === 2) {
      const beforeRestart = await readProject(page, project, '/api/engineering/workflow?view=summary');
      expect(beforeRestart.context.agent_execution?.run_id).toBe(runId);
      await restartApplication(page);
      await reopenWizardForSameExecution(beforeRestart);
    }
    await expect.poll(async () => {
      const current = await readProject(page, project, '/api/engineering/workflow?view=summary');
      return current.context.agent_execution?.updated_at !== execution.updated_at;
    }, { timeout: 60_000 }).toBe(true);
  }
  throw new Error('Wizard exceeded 16 review/continuation checkpoints.');
}

test('wizard refuses an unavailable catalog and recovers using the real registry @catalog-recovery', async ({page}) => {
  const project = 'nis-e2e-catalog-recovery-' + randomUUID();
  await page.route('**/api/technologies', route => route.fulfill({status:503,
    contentType:'application/json',body:JSON.stringify({error:'Der vollständige Technologiekatalog ist derzeit nicht erreichbar.'})}));
  const dialog = await openWizard(page, project);
  await expect(dialog.getByRole('alert')).toContainText('Technologiekatalog');
  await dialog.getByTitle('Projektname', {exact:true}).click();
  await dialog.locator('#engineering-project-name').fill('Catalog retry');
  await dialog.getByLabel('Projektbeschreibung', {exact:true}).fill('ein Aktor zum proportional schließen eines Ventil');
  await expect(dialog.locator('.eng-agent-questionnaire-head').getByRole('button')).toBeDisabled();
  expect((await readProject(page, project, '/api/simulations')).jobs).toHaveLength(0);
  await page.unroute('**/api/technologies');
  await dialog.getByRole('button',{name:'Technologiekatalog erneut laden'}).click();
  await expect(dialog.getByRole('alert')).toHaveCount(0);
  await expect(dialog.locator('.eng-agent-questionnaire-head').getByRole('button')).toBeEnabled();
  const catalog = await (await page.request.get('/api/technologies')).json();
  expect(catalog.technology_count).toBe(125);
});

test('new small wizard traverses all nine stages and survives reload/restart @small', async ({ page, browser }, testInfo) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message));
  const project = 'nis-e2e-small-' + randomUUID();
  const dialog = await openWizard(page, project);
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('E2E small');
  await dialog.getByLabel('Projektbeschreibung', { exact: true }).fill('Erzeuge ein Automotive CAN-FD Netzwerk mit einem Gateway System, den ECUs Motorsteuerung und Anzeige, einem Sensor MotorTemperature und einem Aktor MotorValve. MotorTemperature wird von Motorsteuerung ausgewertet. Motorsteuerung steuert MotorValve. Controllerstatus bleibt bis zur Auswahl konkreter Empfänger und Signale intern. Prüfe und arbeite bis Data Science & Intelligence.\nCAN-FD: 500 kbit/s arbitration, 2 Mbit/s data');
  await dialog.getByLabel('Weitere Hinweise', { exact: true }).fill('- Aktor-Befehle: {"MotorValve":{"length_bits":1,"data_type":"boolean","factor":1,"unit":"code","min_value":0,"max_value":1,"semantic":{"semantic_type":"BOOLEAN"},"data":{"enum_values":{"CLOSE":0,"OPEN":1}}}}');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  for (const [label, value] of [['Gateways', '1'], ['Controller', '2'], ['Sensoren', '1'], ['Aktoren', '1']]) await dialog.getByLabel(`${label}: verbindliche Anzahl`, { exact: true }).fill(value);
  const startRequest = page.waitForRequest(request => request.url().endsWith('/api/agent/chat')
    && request.method() === 'POST' && request.postDataJSON()?.wizard_command?.action === 'START');
  // Use named controls so an asynchronous step change cannot turn this click into START.
  const next = dialog.locator('.eng-agent-questionnaire-head').getByRole('button', { name: 'Weiter', exact: true });
  await expect(next).toBeEnabled();
  await next.click();
  await expectPrestartOverview(dialog);
  await testInfo.attach('prestart-overview', { body: await dialog.screenshot(), contentType: 'image/png' });
  const start = dialog.getByRole('button', { name: 'Auftrag starten', exact: true });
  await expect(start).toBeEnabled();
  await start.click();
  const requested = (await startRequest).postDataJSON().wizard_command.wizard_context;
  expect(requested.technologies, 'An explicit CAN-FD task must not silently request LIN and SOME/IP.').toEqual(['CAN-FD (can_fd)']);
  // Preserve a real pending model through parameter save and renewed review.
  await expect.poll(async () => (await readProject(page,project,'/api/engineering/workflow?view=summary')).context.agent_execution?.state,
    {timeout:180000}).toBe('REVIEW_REQUIRED');
  const pending = (await readProject(page,project,'/api/engineering/agent/conversation')).data.active_proposal;
  await page.goto(`/studio?mode=parameters&project=${project}&technology=can_fd&proposal=${pending}#parameter-findings`);
  await expect(page.getByRole('region',{name:'Aktuelle Parameterbefunde'})).toContainText('noch nicht übernommenen Vorschlags');
  const common = page.locator('.parameter-group-common');
  await expect(common.locator('#arbitration_bitrate')).toHaveValue('500 kbit/s');
  await expect(common.locator('#data_bitrate')).toHaveValue('2 Mbit/s');
  await expect(page.locator('.parameter-details[open]')).toHaveCount(0);
  await repeatParameterReturn(page, project, pending, [{technology: 'can_fd',
    fields: {arbitration_bitrate: '500 kbit/s', data_bitrate: '1 Mbit/s', can_fd_data_prescaler: '2'},
    native: {arbitration_bitrate: 500_000, data_bitrate: 1_000_000, can_fd_data_prescaler: 2},
    editFields: ['data_bitrate', 'can_fd_data_prescaler']}]);
  expect((await readProject(page,project,`/api/engineering/agent/proposals/${pending}?view=status`)).data.canonical_ids).toEqual([]);
  expect((await allObjects(page,project,'hardware-nodes'))).toHaveLength(0);
  const continuity = await completeThroughWizard(page, project, true,
    ['System', 'Motorsteuerung', 'Anzeige', 'MotorTemperature', 'MotorValve']);
  const artifacts = await verifyArtifacts(page, project, 5, undefined, {
    seed: 42, data_bitrate: 1_000_000, can_fd_data_prescaler: 2,
  });
  expect(artifacts.assessment.observed_signal_count).toBeGreaterThanOrEqual(3);
  expect(artifacts.assessment.scope_coverage.transport_exclusions).toHaveLength(3);
  const finished = page.waitForResponse(response => response.url().includes(`/runs/${continuity.runId}/finish`)
    && response.request().method() === 'POST');
  await dialog.getByRole('button', { name: 'Fertig stellen', exact: true }).click();
  expect((await finished).ok()).toBe(true);
  await expect(dialog).not.toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/studio/results\\?snapshot=${artifacts.snapshot}&project=${project}$`));
  const selectedRun = page.locator(`.result-run-list button[data-snapshot-id="${artifacts.snapshot}"]`);
  await expect(selectedRun).toHaveClass('active');
  await expect(page.getByText('Anforderungserfüllung: Bestanden', { exact: true })).toBeVisible();
  await expect(page.locator('.metric').filter({ has: page.getByText('Trace Events', { exact: true }) }))
    .toContainText(artifacts.trace_events.toLocaleString('de-DE'));
  await page.reload();
  await expect(selectedRun).toHaveClass('active');
  await expect(page.getByText('Anforderungserfüllung: Bestanden', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Simulation öffnen', exact: true }).click();
  const runner = page.locator('.model-simulation-runner');
  await expect(runner).toHaveAttribute('data-job-id', artifacts.job);
  await expect(runner).toHaveAttribute('data-snapshot-id', artifacts.snapshot);
  await expect(page.getByRole('heading', { name: 'Simulation abgeschlossen', exact: true })).toBeVisible();
  await page.reload();
  await expect(runner).toHaveAttribute('data-job-id', artifacts.job);
  // A new browser context has no session key from either wizard or simulation UI.
  const freshContext = await browser.newContext({ baseURL: new URL(page.url()).origin });
  let restartedJob: string | null = null;
  try {
    const fresh = await freshContext.newPage();
    await fresh.goto(`/studio/simulation?project=${project}`);
    const freshRunner = fresh.locator('.model-simulation-runner');
    await expect(freshRunner).toHaveAttribute('data-job-id', artifacts.job);
    await expect(freshRunner).toHaveAttribute('data-snapshot-id', artifacts.snapshot);
    await expect(fresh.getByRole('heading', { name: 'Simulation abgeschlossen', exact: true })).toBeVisible();
    // A completed historical run must not block the current approved preflight.
    await openSimulationRun(fresh);
    await expect(fresh.getByRole('button', { name: 'Lauf starten', exact: true })).toBeEnabled();
    await fresh.locator('.simulation-command-bar').getByRole('button', { name: 'Ansicht zurücksetzen', exact: true }).click();
    await fresh.getByRole('alertdialog').getByRole('button', { name: 'Ansicht zurücksetzen', exact: true }).click();
    await expect(freshRunner).not.toHaveAttribute('data-job-id');
    await fresh.reload();
    await openSimulationRun(fresh);
    await expect(fresh.getByRole('button', { name: 'Lauf starten', exact: true })).toBeEnabled();
    await expect(freshRunner).not.toHaveAttribute('data-job-id');
    await fresh.goto(`/studio/results?project=${project}&snapshot=${artifacts.snapshot}`);
    await expect(fresh.locator('.result-run-list button.active')).toHaveAttribute('data-snapshot-id', artifacts.snapshot);
    await expect(fresh.getByText('Anforderungserfüllung: Bestanden', { exact: true })).toBeVisible();
    await testInfo.attach('wizard-result-restoration', { body: await fresh.screenshot(), contentType: 'image/png' });
    // Actual normal START, without resetting/deleting the restored completed run.
    await fresh.goto(`/studio/simulation?project=${project}&snapshot=${artifacts.snapshot}`);
    await expect(freshRunner).toHaveAttribute('data-job-id', artifacts.job);
    await openSimulationRun(fresh);
    await fresh.getByRole('button', { name: 'Lauf starten', exact: true }).click();
    await expect.poll(async () => {
      restartedJob = await freshRunner.getAttribute('data-job-id');
      return Boolean(restartedJob && restartedJob !== artifacts.job);
    }).toBe(true);
    await expect.poll(async () => (await readProject(fresh, project, `/api/simulations/${restartedJob}`)).status,
      { timeout: 180_000 }).toBe('completed');
    const preserved = await readProject(fresh, project, `/api/engineering/workflow/simulation-snapshots/${artifacts.snapshot}`);
    expect(preserved.job_id).toBe(artifacts.job);
    expect(preserved.result.trace.events).toBe(artifacts.trace_events);
    await fresh.reload();
    await expect(freshRunner).toHaveAttribute('data-job-id', restartedJob!);
    await fresh.goto(`/studio/results?project=${project}-other&snapshot=${artifacts.snapshot}`);
    await expect(fresh.getByText('Dieser Simulationslauf ist in diesem Projekt nicht verfügbar.', { exact: true })).toBeVisible();
    await expect(fresh.locator('.result-run-list button.active')).toHaveCount(0);
  } finally {
    await freshContext.close();
  }
  await openWizard(page, project);
  expect((await readProject(page, project, '/api/simulations')).jobs.map((job: { id: string }) => job.id).sort())
    .toEqual([artifacts.job, restartedJob].sort());
  expect(errors).toEqual([]);
  await testInfo.attach('evidence', { body: JSON.stringify({ project, ...continuity, ...artifacts }), contentType: 'application/json' });
});

for (const technology of ['I2C', 'Modbus RTU']) {
  test(`Raspberry Pi ${technology} project retains model and blocks inconsistent native parameters @nonautomotive`, async ({ page }, testInfo) => {
    const project = 'nis-e2e-embedded-' + randomUUID();
    const dialog = await openWizard(page, project);
    await dialog.getByTitle('Projektname', { exact: true }).click();
    await dialog.locator('#engineering-project-name').fill('Temperaturregelung');
    await dialog.getByLabel('Projektbeschreibung', { exact: true }).fill(technology === 'I2C'
      ? '2 Aktoren für Ventile, 4 Sensoren für Temperaturen, und ein RaspberryPi'
      : `2 Aktoren für Ventile, 4 Sensoren für Temperaturen, und ein RaspberryPi. Embedded Systems. Alle Geräte kommunizieren über ${technology}. Prüfe und arbeite bis Data Science & Intelligence.`);
    await dialog.getByTitle('Netzarchitektur', { exact: true }).click();
    await dialog.getByRole('radio', { name: /Variante 0/ }).check();
    await dialog.getByTitle('Geräteumfang', { exact: true }).click();
    if (technology === 'I2C') {
      await expectIntakeStartReady(dialog, false);
      await dialog.getByLabel('RaspberryPi: Anschluss', { exact: true }).selectOption('I2C');
      await expect(dialog.getByLabel('Temperatursensor1: Anschluss', { exact: true })).toHaveValue('');
      await expectIntakeStartReady(dialog, false);
      for (const name of ['RaspberryPi', 'Temperatursensor1', 'Temperatursensor2', 'Temperatursensor3', 'Temperatursensor4', 'Ventilaktor1', 'Ventilaktor2']) {
        await dialog.getByLabel(`${name}: Anschluss`, { exact: true }).selectOption('I2C');
      }
      await dialog.getByLabel('Sensor 1: Messgröße', { exact: true }).selectOption('speed');
      await expect(dialog.getByLabel('Temperatursensor1: Anschluss', { exact: true })).toHaveValue('I2C');
      await dialog.getByLabel('Sensor 1: Messgröße', { exact: true }).selectOption('temperature');
    }
    await expectIntakeStartReady(dialog, false);
    await dialog.getByLabel('Ventilaktor1: Stellbefehl', { exact: true }).selectOption('OPEN_CLOSE');
    await expect(dialog.getByLabel('Ventilaktor2: Stellbefehl', { exact: true })).toHaveValue('');
    await expectIntakeStartReady(dialog, false);
    await dialog.getByLabel('Ventilaktor2: Stellbefehl', { exact: true }).selectOption('OPEN_CLOSE');
    await startReviewedIntake(dialog);
    await expect(completeThroughWizard(page, project, true, ['RaspberryPi', 'Temperatursensor1', 'Temperatursensor2', 'Temperatursensor3', 'Temperatursensor4', 'Ventilaktor1', 'Ventilaktor2'], false, undefined, undefined, true))
      .rejects.toThrow(/Wizard BLOCKED at parameters:.*bestätigte Angaben/);
    const workflow = await readProject(page, project, '/api/engineering/workflow');
    const findings = workflow.context.agent_execution.blocking_findings as { code: string }[];
    expect(findings.map(item => item.code)).toContain('TECHNOLOGY_PARAMETER_DEPENDENCY_MISMATCH');
    expect(workflow.statuses.parameters).toBe('IN_PROGRESS');
    expect(workflow.artifact_checks.parameters.complete).toBe(false);
    const required = workflow.artifact_checks.parameters.required;
    expect(required.profile_values).toBe(false);
    const deviceSource = technology === 'I2C' ? 'i2c_device_source' : 'mr_device_source';
    // These scenarios remain blocked by real native dependencies, not by the
    // absence of a real device qualification or fabricated source identifier.
    expect(required).not.toHaveProperty(deviceSource, false);
    const nativeTechnology = technology === 'I2C' ? 'i2c' : 'modbus_rtu';
    expect(workflow.parameters.simulation_parameter_assumptions[nativeTechnology].values)
      .not.toHaveProperty(deviceSource);
    expect(workflow.artifact_checks.parameters.profile_findings.some((finding: {code: string}) =>
      finding.code === 'TECHNOLOGY_PARAMETER_DEPENDENCY_MISMATCH')).toBe(true);
    const evidenceReview = dialog.getByRole('region', {name: 'Blockierende Preflight-Befunde'});
    await expect(evidenceReview).toContainText(technology === 'I2C' ? 'i2c_pullup_ohms' : 'mr_pdu_bytes');
    await expect(evidenceReview.getByRole('link', {name: 'Betroffene Angaben bearbeiten'}).first())
      .toHaveAttribute('href', new RegExp(`mode=parameters.*project=${project}`));
    // Rechecking persisted findings must use the existing request, and must
    // never release unchanged invalid native values or invent device evidence.
    const continued = page.waitForRequest(request => new URL(request.url()).pathname === '/api/agent/chat'
      && request.method() === 'POST' && request.postDataJSON()?.wizard_command?.action === 'CONTINUE');
    await evidenceReview.getByRole('button', {name: 'Gespeicherte Angaben erneut prüfen & fortsetzen', exact: true}).click();
    const command = (await continued).postDataJSON().wizard_command;
    expect(command.run_id).toBe(workflow.context.agent_execution.run_id);
    expect(command.request_revision).toBe(workflow.context.agent_execution.request_revision);
    await expect.poll(async () => {
      const next = await readProject(page, project, '/api/engineering/workflow?view=summary');
      return next.context.agent_execution.state === 'BLOCKED'
        && next.context.agent_execution.updated_at !== workflow.context.agent_execution.updated_at;
    }, {timeout: 60_000}).toBe(true);
    const rechecked = await readProject(page, project, '/api/engineering/workflow');
    expect(rechecked.context.agent_execution.run_id).toBe(command.run_id);
    expect(rechecked.context.agent_execution.request_revision).toBe(command.request_revision);
    expect(rechecked.context.agent_execution.blocking_findings.map((item: {code: string}) => item.code))
      .toContain('TECHNOLOGY_PARAMETER_DEPENDENCY_MISMATCH');
    expect(rechecked.parameters).toEqual(workflow.parameters);
    expect(rechecked.statuses.parameters).toBe('IN_PROGRESS');
    await expect(dialog.getByRole('button', {name: 'Fertig stellen', exact: true})).toBeDisabled();
    expect(workflow.statuses.simulation).toBe('EMPTY');
    if (technology === 'I2C') {
      expect(workflow.parameters.rate_review_proposals.i2c.status).toBe('REVIEW_REQUIRED');
      expect(workflow.parameters.parameter_provenance.bitrate.source).toBe('TECHNOLOGY_PROFILE_REVIEW_PROPOSAL');
    }
    const interfaces = await allObjects(page, project, 'hardware-interfaces');
    expect(interfaces.length).toBeGreaterThanOrEqual(7);
    expect(interfaces.every(item => !/automotive|can|lin/i.test(item.technology))).toBe(true);
    const hardware = await allObjects(page, project, 'hardware-nodes');
    expect(hardware.every(item => item.domain !== 'automotive')).toBe(true);
    if (technology === 'I2C') {
      const signals = await allObjects(page, project, 'signals');
      expect(signals.some(item => item.name === 'Temperatur_Temperatursensor1' && item.unit === 'degC')).toBe(true);
    }
    expect((await readProject(page, project, '/api/simulations')).jobs).toHaveLength(0);
    await testInfo.attach('nonautomotive-evidence', { body: JSON.stringify({ project, technology, findings }), contentType: 'application/json' });
  });
}

async function startCapturedLargeWizard(page: Page, project: string) {
  const runId = randomUUID();
  const original = await readFile(new URL('./fixtures/wizard-large-50-250-250.txt', import.meta.url), 'utf8');
  const metadata = JSON.parse(await readFile(new URL('./fixtures/wizard-large-50-250-250.json', import.meta.url), 'utf8'));
  const baseline = JSON.parse(await readFile(new URL('./fixtures/wizard-large-signal-contracts.json', import.meta.url), 'utf8'));
  const prompt = original.replace(/^- Lauf-ID:.*$/m, '- Lauf-ID: ' + runId);
  await reviewVirtualTransports(page, project, true);
  // Replay the captured, already confirmed input through the normal START API.
  // All proposal inspection, approval, continuation and reloads below use UI.
  const started = await page.request.post('/api/engineering/agent/chat', {
    headers: { 'X-Project-ID': project }, timeout: 240_000,
    data: { prompt, wizard_command: { action: 'START', run_id: runId, operation_id: randomUUID(),
      target: 'data_science_intelligence', wizard_context: { ...metadata.wizard_context, project_id: project, run_id: runId } } },
  });
  if (!started.ok()) throw new Error(`HTTP ${started.status()}: ${(await started.text()).slice(0, 4000)}`);
  await openWizard(page, project);
  return { runId, metadata, baseline };
}

function largeParameterScenarios(): ParameterReturnScenario[] {
  return [
    {technology: 'lin', fields: {lin_bitrate_bps: '19,2 kbit/s'}, native: {lin_bitrate_bps: 19_200}},
    {technology: 'can_fd', fields: {arbitration_bitrate: '500 kbit/s', data_bitrate: '2 Mbit/s'},
      native: {arbitration_bitrate: 500_000, data_bitrate: 2_000_000}},
    // Match the unchanged captured 100-Mbit/s request and genuinely change
    // the 1-Gbit/s profile seed, so saving exercises user-value provenance.
    {technology: 'ethernet', fields: {bitrate: '100 Mbit/s'}, native: {bitrate: 100_000_000}, editFields: ['bitrate']},
  ];
}

test('exact confirmed 50/250/250 request completes through real wizard review @large', async ({ page }, testInfo) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message));
  const project = 'nis-e2e-large-' + randomUUID();
  const { runId, metadata, baseline } = await startCapturedLargeWizard(page, project);
  const parameterReturnReviews: string[] = [];
  const continuity = await completeThroughWizard(page, project, false, [], true, baseline.signals,
    undefined, false, async (proposalId, proposalType) => {
      if (!['WIZARD_ENGINEERING_MODEL', 'WIZARD_ROUTING', 'WIZARD_NETWORK_TOPOLOGY'].includes(proposalType)) return;
      // One full three-bus cycle remains integrated at every review stage.
      // Repeated three-seed coverage has its own real large cases below,
      // preserving the contractual 20-minute whole-workflow case limit.
      // Each phase must really edit the seed: an identical save correctly
      // leaves the existing proposal VALIDATED instead of making it OUTDATED.
      const reviewSeed = proposalType === 'WIZARD_ENGINEERING_MODEL' ? 41
        : proposalType === 'WIZARD_ROUTING' ? 43 : 42;
      const restored = await repeatParameterReturn(page, project, proposalId, largeParameterScenarios(), [reviewSeed]);
      parameterReturnReviews.push(proposalType);
      return restored;
    });
  expect(parameterReturnReviews).toEqual(['WIZARD_ENGINEERING_MODEL', 'WIZARD_ROUTING', 'WIZARD_NETWORK_TOPOLOGY']);
  expect(continuity.runId).toBe(runId);
  const hardware = await allObjects(page, project, 'hardware-nodes');
  expect(hardware.filter(item => item.device_type === 'SensorController')).toHaveLength(250);
  expect(hardware.filter(item => item.device_type === 'ActuatorController')).toHaveLength(250);
  expect(hardware.filter(item => item.device_type === 'ECU').length).toBeGreaterThanOrEqual(50);
  const artifacts = await verifyArtifacts(page, project, 1404, undefined, undefined, {
    lin: {bitrate: 19_200}, can_fd: {arbitration_bitrate: 500_000, data_bitrate: 2_000_000},
    ethernet: {bitrate: 100_000_000},
  });
  const excludedSignalIds = new Set(artifacts.assessment.scope_coverage.transport_exclusions
    .flatMap((item: { signal_ids: string[] }) => item.signal_ids));
  expect(excludedSignalIds.size).toBe(235);
  expect(artifacts.assessment.observed_signal_count).toBe(1169);
  await verifySignalContracts(page, project, baseline.signals);
  expect(artifacts.job).toBe(continuity.restartedJobId);
  expect(errors).toEqual([]);
  await testInfo.attach('evidence', { body: JSON.stringify({ project, fixture: metadata.request_sha256, ...continuity, ...artifacts }), contentType: 'application/json' });
});

for (const target of [
  { label: 'model', type: 'WIZARD_ENGINEERING_MODEL', step: 'engineering_model' },
  { label: 'routing', type: 'WIZARD_ROUTING', step: 'routing' },
  { label: 'topology', type: 'WIZARD_NETWORK_TOPOLOGY', step: 'network_editor' },
]) {
  test(`exact confirmed 50/250/250 ${target.label} parameter return review only @large-return`, async ({ page }, testInfo) => {
    const errors: string[] = []; page.on('pageerror', error => errors.push(error.message));
    const project = `nis-e2e-large-return-${target.label}-` + randomUUID();
    const { runId, metadata, baseline } = await startCapturedLargeWizard(page, project);
    const continuity = await completeThroughWizard(page, project, false, [], false, baseline.signals,
      undefined, false, async (proposalId, proposalType) => {
        if (proposalType !== target.type) return;
        await repeatParameterReturn(page, project, proposalId, largeParameterScenarios());
        return 'STOP_AFTER_REVIEW';
      });
    expect(continuity.runId).toBe(runId);
    expect(continuity.reviewOnly?.proposalType).toBe(target.type);
    const workflow = await readProject(page, project, '/api/engineering/workflow?view=summary');
    expect(workflow.context.agent_execution).toMatchObject({ run_id: runId, state: 'REVIEW_REQUIRED', step: target.step });
    expect(done.has(workflow.statuses.simulation)).toBe(false);
    const proposal = await readProject(page, project, `/api/engineering/agent/proposals/${continuity.reviewOnly!.proposalId}?view=status`);
    expect(proposal.data.status).toBe('VALIDATED');
    expect(errors).toEqual([]);
    await testInfo.attach('review-only-evidence', { body: JSON.stringify({ project, fixture: metadata.request_sha256,
      coverage: 'REVIEW_CONTINUITY_ONLY', cycles: 3, technologies: ['lin', 'can_fd', 'ethernet'], ...continuity }), contentType: 'application/json' });
  });
}

test('a real AMEND after model approval adds the requested sensor and reuses its networks @amend', async ({ page }, testInfo) => {
  const project = 'nis-e2e-amend-' + randomUUID();
  await reviewVirtualTransports(page, project);
  const runId = randomUUID();
  const graph = [
    { cluster_id: 'drive', network_id: 'can_fd', network_label: 'CAN-FD', bus_name: 'Drive',
      controllers: [{ ecu: 'Motorsteuerung', sensors: [] as string[], actuators: [] }],
      hmi_routes: [{ source: 'Motorsteuerung', target: 'Anzeige' }, { source: 'Anzeige', target: 'Motorsteuerung' },
        { source: 'System', target: 'Anzeige' }] },
    { cluster_id: 'display', network_id: 'ethernet', network_label: 'Ethernet', bus_name: 'Display',
      controllers: [{ ecu: 'Anzeige', sensors: [] as string[], actuators: [] }] },
  ];
  const prompt = `Strukturierte Vorgaben fuer den Engineering-Agenten:
- Lauf-ID: ${runId}
- Industrie: Automotive
- Netzwerktechnologien: CAN-FD (can_fd); Ethernet (ethernet)
CAN-FD: 500 kbit/s arbitration, 2 Mbit/s data
CAN: 500 kbit/s
Ethernet: 100 Mbit/s
- Hardware-Sollwerte: {"gateways":1,"ecus":2,"sensors":0,"actuators":0}
- Systemcluster-Graph: ${JSON.stringify(graph)}
Konkrete Aufgabe des Nutzers, per Wizard-Uebernehmen bestaetigt:
Motorsteuerung und Anzeige mit einem zentralen Gateway System verbinden.`;
  const started = await page.request.post('/api/engineering/agent/chat', {
    headers: { 'X-Project-ID': project }, timeout: 120_000,
    data: { prompt, wizard_command: { action: 'START', run_id: runId, operation_id: randomUUID(),
      target: 'data_science_intelligence', wizard_context: { project_id: project, run_id: runId,
        project_name: 'E2E amendment', scope_ids: steps, mode: 'full',
        process_ids: ['defaults', 'review_gate', 'approve_after_allow'], task: 'Motorsteuerung und Anzeige an System' } } },
  });
  if (!started.ok()) throw new Error(`HTTP ${started.status()}: ${(await started.text()).slice(0, 4000)}`);
  await openWizard(page, project);
  let originalNetworks: string[] = [];
  const amend = async () => {
    originalNetworks = (await readProject(page, project, '/api/engineering/workflow')).parameters.networks
      .map((item: { id: string }) => item.id).sort();
    expect(originalNetworks).toHaveLength(2);
    graph[0].controllers[0].sensors.push('MotorTemperature');
    const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    const expand = dialog.getByRole('button', { name: 'Ergänzen', exact: true });
    await expect(expand).toBeEnabled({ timeout: 120_000 });
    await expand.click();
    const field = dialog.getByRole('region', { name: 'Engineering-Auftrag ergänzen', exact: true }).getByRole('textbox');
    await field.fill('Ergänze MotorTemperature als Sensor der Motorsteuerung. Die vollständige aktualisierte Freigabe lautet:\n'
      + '- Hardware-Sollwerte: {"gateways":1,"ecus":2,"sensors":1,"actuators":0}\n'
      + '- Systemcluster-Graph: ' + JSON.stringify(graph));
    await dialog.getByRole('button', { name: 'Ergänzung analysieren', exact: true }).click();
    await expect(field).not.toBeVisible({ timeout: 120_000 });
  };
  const continuity = await completeThroughWizard(page, project, false, ['Motorsteuerung', 'Anzeige'], false, undefined, amend);
  const hardware = await allObjects(page, project, 'hardware-nodes');
  const owner = hardware.find(item => item.name === 'Motorsteuerung');
  const sensors = hardware.filter(item => item.name === 'MotorTemperature');
  expect(sensors).toHaveLength(1);
  expect(sensors[0].identity.system_owner_id).toBe(owner.id);
  const sensorNetwork = 'Drive-IO-motorsteuerung-can-fd-S01';
  const networks = (await readProject(page, project, '/api/engineering/workflow')).parameters.networks;
  expect(networks.map((item: { id: string }) => item.id).sort()).toEqual([...originalNetworks, sensorNetwork].sort());
  expect(new Set(networks.map((item: { name: string }) => item.name)).size).toBe(networks.length);
  const topology = (await readProject(page, project, '/api/engineering/workflow/network-view')).topology;
  const localEdge = topology.edges.find((edge: any) => edge.physicalNetworkId === sensorNetwork);
  expect(localEdge).toBeTruthy();
  expect(localEdge.bus).toBe('can_fd');
  expect(Object.values(localEdge.routingMetadata)).toContainEqual(expect.objectContaining({
    source: sensors[0].id, target: owner.id, approvalState: 'APPROVED', protocol: 'CAN_FD',
  }));
  for (const [side, hardwareId] of [['source', sensors[0].id], ['target', owner.id]]) {
    const node = topology.nodes.find((item: any) => item.id === localEdge[side]);
    expect(node.engineeringId).toBe(hardwareId);
    expect(node.ports).toContainEqual(expect.objectContaining({ id: localEdge[side + 'Port'],
      bus: 'can_fd', physicalNetworkId: sensorNetwork }));
  }
  const artifacts = await verifyArtifacts(page, project, 1);
  await testInfo.attach('amendment-evidence', { body: JSON.stringify({ project, ...continuity, ...artifacts }), contentType: 'application/json' });
});

// Real isolated UI -> persisted model boundary regression, not nine-stage completion proof.
test('reviewable functional TX/RX OFF survives request reload and canonical model adoption @txrx', async ({ page }, testInfo) => {
  const project = 'nis-e2e-txrx-' + randomUUID();
  const dialog = await openWizard(page, project);
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('TX RX functional partners');
  await dialog.getByLabel('Projektbeschreibung', { exact: true }).fill('Erzeuge ein Automotive CAN-FD Netzwerk mit einem Gateway System und den ECUs Motorsteuerung, Getriebesteuerung und Elektromotorsteuerung. Die berechneten Funktionsausgänge dienen der Antriebskoordination. Controllerstatus bleibt intern.\nCAN-FD: 500 kbit/s arbitration, 2 Mbit/s data');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await dialog.getByRole('button', { name: 'Automotive / Vehicle übernehmen', exact: true }).click();
  for (const [label, value] of [['Gateways', '1'], ['Controller', '3'], ['Sensoren', '0'], ['Aktoren', '0']]) await dialog.getByLabel(`${label}: verbindliche Anzahl`, { exact: true }).fill(value);
  const txrx = dialog.locator('details').filter({ has: page.locator('summary').filter({ hasText: /^TX\/RX/ }) }).first();
  await expect(txrx).toBeVisible();
  await txrx.locator('summary').click();
  const selected = txrx.getByRole('switch', { name: 'MotorDrehmomentIst → Getriebesteuerung', exact: true });
  await expect(selected).toBeChecked(); await selected.uncheck();
  const startRequest = page.waitForRequest(request => request.url().endsWith('/api/agent/chat') && request.method() === 'POST' && request.postDataJSON()?.wizard_command?.action === 'START');
  // Leave the reviewed equipment step through the shared explicit prestart
  // review. Do not infer a successful START from a racing button label.
  await startReviewedIntake(dialog);
  const context = (await startRequest).postDataJSON().wizard_command.wizard_context;
  const submitted = context.system_cluster_assignments.flatMap((cluster: any) => cluster.functional_routes ?? []);
  const off = submitted.find((route: any) => route.source === 'Motorsteuerung' && route.target === 'Getriebesteuerung');
  expect(off.signals).toEqual([]); expect(off.excluded_signals).toEqual(['MotorDrehmomentIst']);
  let proposal: any;
  await expect.poll(async () => {
    const conversation = await readProject(page, project, '/api/engineering/agent/conversation');
    if (!conversation.data.active_proposal) return false;
    proposal = (await readProject(page, project, `/api/engineering/agent/proposals/${conversation.data.active_proposal}`)).data;
    return proposal.proposal_type === 'WIZARD_ENGINEERING_MODEL';
  }, { timeout: 180_000 }).toBe(true);
  await page.reload(); await openWizard(page, project);
  const findings = proposal.validation_result.findings.filter((item: any) => item.code === 'CAPACITY_UNVERIFIED');
  if (findings.length) {
    const review = page.getByRole('region', { name: 'Prüfbefunde des Vorschlags' });
    await expect(review).toContainText(`${proposal.validation_result.findings.length} Prüfbefunde`);
    await expect(review.getByRole('link', { name: 'Technologieparameter bearbeiten und bestätigen' }).first()).toHaveAttribute('href', new RegExp(`project=${project}`));
    await review.locator('summary').first().click(); await expect(review.getByRole('navigation', { name: 'Befunde durchblättern' }).first()).toBeVisible();
  }
  const apply = page.waitForResponse(response => response.url().includes(`/proposals/${proposal.proposal_id}/approve-apply`) && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Freigeben, übernehmen & fortfahren', exact: true }).click(); expect((await apply).ok()).toBe(true);
  const nodes = await allObjects(page, project, 'hardware-nodes');
  const messages = await allObjects(page, project, 'messages'); const signals = await allObjects(page, project, 'signals');
  const signal = signals.find(item => item.name === 'MotorDrehmomentIst'); expect(signal).toBeTruthy();
  const message = messages.find(item => item.id === signal.message_id);
  const gearbox = nodes.find(item => item.name === 'Getriebesteuerung');
  const emotor = nodes.find(item => item.name === 'Elektromotorsteuerung');
  expect(message.configuration.communication_contract.scope).toBe('FUNCTION_OUTPUT');
  expect(message.configuration.communication_contract.consumer_refs).not.toContain(gearbox.id);
  expect(message.configuration.communication_contract.consumer_refs).toContain(emotor.id);
  await testInfo.attach('functional-txrx-evidence', { body: JSON.stringify({ project, off, message }), contentType: 'application/json' });
});
