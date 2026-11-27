import { test, expect, type Route } from 'playwright/test';
import { randomUUID } from 'node:crypto';

// These tests inject failed transport only. The backend, persisted operations,
// proposal generation and accepted responses are real; no success is mocked.
test('AMEND survives HTTP failure and recovers an accepted response loss @recovery', async ({ page }, testInfo) => {
  const project = 'nis-e2e-recovery-' + randomUUID();
  const runId = randomUUID();
  const prompt = `Strukturierte Vorgaben fuer den Engineering-Agenten:
- Lauf-ID: ${runId}
- Industrie: Automotive
- Netzwerktechnologien: CAN-FD (can_fd)
- Hardware-Sollwerte: {"gateways":1,"ecus":2,"sensors":0,"actuators":0}
- Systemcluster-Graph: [{"cluster_id":"drive","label":"Motor","network_id":"can_fd","network_label":"CAN-FD","bus_name":"Drive","controllers":[{"ecu":"Motorsteuerung","sensors":[],"actuators":[]},{"ecu":"Anzeige","sensors":[],"actuators":[]}]}]
Konkrete Aufgabe des Nutzers, per Wizard-Uebernehmen bestaetigt:
Erzeuge Motorsteuerung und Anzeige mit einem Gateway System.`;
  const started = await page.request.post('/api/engineering/agent/chat', {
    headers: { 'X-Project-ID': project }, timeout: 120_000,
    data: { prompt, wizard_command: { action: 'START', run_id: runId, operation_id: randomUUID(),
      target: 'engineering_model', wizard_context: { project_id: project, run_id: runId,
        project_name: 'E2E transport recovery', scope_ids: ['engineering_model'], mode: 'full',
        process_ids: ['defaults', 'review_gate'], task: 'Motorsteuerung und Anzeige an System' } } },
  });
  if (!started.ok()) throw new Error(`HTTP ${started.status()}: ${(await started.text()).slice(0, 4000)}`);
  await page.goto(`/studio/engineering?assistant=project&project=${project}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  const operations: string[] = [];
  page.on('request', request => {
    if (!request.url().endsWith('/api/agent/chat') || request.method() !== 'POST') return;
    const command = request.postDataJSON()?.wizard_command;
    if (command?.action === 'AMEND') operations.push(command.operation_id);
  });
  const input = dialog.getByRole('region', { name: 'Engineering-Auftrag ergänzen', exact: true }).getByRole('textbox');
  const submit = dialog.getByRole('button', { name: 'Ergänzung analysieren', exact: true });
  await dialog.getByRole('button', { name: 'Ergänzen', exact: true }).click();
  const addition = 'Beschreibung ergänzen: Der Status der Motorsteuerung dient der Anzeige.';
  await input.fill(addition);
  const outage = async (route: Route) => {
    if (route.request().postDataJSON()?.wizard_command?.action === 'AMEND') {
      await route.fulfill({ status: 503, contentType: 'application/json', body: '{"error":"E2E transport outage"}' });
    } else await route.continue();
  };
  await page.route('**/api/agent/chat', outage);
  await submit.click();
  await expect(submit).toBeEnabled();
  await expect(input).toHaveValue(addition);
  expect(operations).toHaveLength(1);
  await page.unroute('**/api/agent/chat', outage);
  await submit.click();
  await expect(input).not.toBeVisible({ timeout: 120_000 });
  expect(operations).toHaveLength(2);
  expect(operations[1]).toBe(operations[0]);

  await dialog.getByRole('button', { name: 'Ergänzen', exact: true }).click();
  await input.fill('Beschreibung ergänzen: Die Anzeige zeigt ausschließlich ausgewählte Funktionsausgänge.');
  const lostResponse = async (route: Route) => {
    if (route.request().postDataJSON()?.wizard_command?.action !== 'AMEND') return route.continue();
    const response = await route.fetch({ timeout: 120_000 });
    if (!response.ok()) throw new Error(`HTTP ${response.status()}: ${(await response.text()).slice(0, 4000)}`);
    // The operation committed, but its response never reaches the UI.
    await route.abort('connectionreset');
  };
  await page.route('**/api/agent/chat', lostResponse);
  await submit.click();
  await expect(input).not.toBeVisible({ timeout: 120_000 });
  await page.unroute('**/api/agent/chat', lostResponse);
  expect(operations).toHaveLength(3);
  expect(operations[2]).not.toBe(operations[1]);
  const saved = await page.request.get('/api/engineering/agent/conversation', { headers: { 'X-Project-ID': project } });
  expect(saved.ok()).toBe(true);
  const history = (await saved.json()).data;
  expect(history.wizard_request.run_id).toBe(runId);
  expect(history.wizard_operations[operations[2]].accepted).toBe(true);

  // A second client commits between the browser's revision read and its write.
  // The resulting real 409 must preserve text, then retry with a NEW operation
  // against the fresh revision, never replay the permanently rejected command.
  await dialog.getByRole('button', { name: 'Ergänzen', exact: true }).click();
  const conflictingText = 'Beschreibung ergänzen: Anzeigezustände sind nachvollziehbar dokumentiert.';
  await input.fill(conflictingText);
  let conflictEvent: string | undefined;
  const competingClient = async (route: Route) => {
    const command = route.request().postDataJSON()?.wizard_command;
    if (command?.action !== 'AMEND') return route.continue();
    const competing = await page.request.post('/api/engineering/agent/chat', {
      headers: { 'X-Project-ID': project }, timeout: 120_000,
      data: { prompt: 'Beschreibung ergänzen: Zweiter Bearbeiter dokumentiert den Statuspfad.',
        wizard_command: { ...command, operation_id: randomUUID() } },
    });
    if (!competing.ok()) throw new Error(`HTTP ${competing.status()}: ${(await competing.text()).slice(0, 4000)}`);
    const stale = await page.request.post('/api/engineering/agent/chat', {
      headers: { 'X-Project-ID': project }, timeout: 120_000,
      data: route.request().postDataJSON(),
    });
    expect(stale.status()).toBe(409);
    await testInfo.attach('backend-revision-conflict', { body: await stale.body(), contentType: 'application/json' });
    // Read the actual SDK response before delivering it to the browser. Chromium
    // may discard its response body during the UI's subsequent navigation.
    // Forward the unchanged server response; no successful write is fabricated.
    const response = await route.fetch({ timeout: 120_000 });
    conflictEvent = await response.text();
    await route.fulfill({ response });
  };
  await page.route('**/api/agent/chat', competingClient);
  // The UI SDK transport wraps backend failures in an HTTP-200 SSE error event.
  await submit.click();
  await expect.poll(() => conflictEvent, { timeout: 120_000 }).toBeDefined();
  expect(conflictEvent).toContain('"type":"error"');
  expect(conflictEvent).toContain('Auftragsrevision');
  await expect(submit).toBeEnabled();
  await expect(input).toHaveValue(conflictingText);
  await page.unroute('**/api/agent/chat', competingClient);
  expect(operations).toHaveLength(4);
  await submit.click();
  await expect(input).not.toBeVisible({ timeout: 120_000 });
  expect(operations).toHaveLength(5);
  expect(operations[4]).not.toBe(operations[3]);
});

// Additive boundary tests: real START/receipts; only transport failures are injected.
import type { Page, Request as BrowserRequest } from 'playwright/test';
import { execFileSync } from 'node:child_process';
import { expectPrestartOverview } from './support/wizard-intake';

const boundaryTask = 'Erzeuge ein Automotive CAN-FD Netzwerk mit einem Gateway System, den ECUs Motorsteuerung und Anzeige, einem Sensor MotorTemperature und einem Aktor MotorValve. MotorTemperature wird von Motorsteuerung ausgewertet. Motorsteuerung steuert MotorValve. Controllerstatus bleibt bis zur Auswahl konkreter Empfänger und Signale intern. Prüfe und arbeite bis Data Science & Intelligence.\nCAN-FD: 500 kbit/s arbitration, 2 Mbit/s data';

async function readyBoundaryStart(page: Page, project: string) {
  await page.goto(`/studio/engineering?assistant=project&project=${project}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await expect(dialog).toBeVisible();
  await expect(page.getByText('Engineering-API nicht erreichbar', { exact: true })).not.toBeVisible();
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('E2E START boundary');
  await dialog.getByLabel('Projektbeschreibung', { exact: true }).fill(boundaryTask);
  await dialog.getByLabel('Weitere Hinweise', { exact: true }).fill('- Aktor-Befehle: {"MotorValve":{"length_bits":1,"data_type":"boolean","factor":1,"unit":"code","min_value":0,"max_value":1,"semantic":{"semantic_type":"BOOLEAN"},"data":{"enum_values":{"CLOSE":0,"OPEN":1}}}}');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  for (const [label, value] of [['Gateways', '1'], ['Controller', '2'], ['Sensoren', '1'], ['Aktoren', '1']])
    await dialog.getByLabel(`${label}: verbindliche Anzahl`, { exact: true }).fill(value);
  await expect(dialog.getByTitle('Geräteumfang', { exact: true })).toHaveClass(/active/);
  await expect(dialog.getByRole('group', { name: 'Geräteumfang prüfen', exact: true })).toBeVisible();
  const next = dialog.locator('.eng-agent-questionnaire-head').getByRole('button', { name: 'Weiter', exact: true });
  await expect(next).toBeEnabled();
  await next.click();
  await expectPrestartOverview(dialog);
  const start = dialog.locator('.eng-agent-questionnaire-head').getByRole('button', { name: 'Auftrag starten', exact: true });
  await expect(start).toBeEnabled();
  return { dialog, start };
}

type BoundaryCommand = { action: string; run_id: string; operation_id: string;
  wizard_context: { engineering_wizard_settings: { bus_participant_limits: Record<string, number> };
    [field: string]: unknown }; [field: string]: unknown };
type BoundaryStart = { text: string; input: unknown; command: BoundaryCommand };

function startSemantic(request: BrowserRequest): BoundaryStart {
  const body = request.postDataJSON() as { messages: Array<{ role: string; parts: Array<{ type: string; text?: string }> }>;
    input?: unknown; wizard_command: BoundaryCommand };
  const user = [...body.messages].reverse().find(message => message.role === 'user');
  if (!user || body.wizard_command?.action !== 'START') throw new Error('Expected a real UI START message');
  return JSON.parse(JSON.stringify({
    text: user.parts.filter(part => part.type === 'text').map(part => part.text ?? '').join('\n').trim(),
    input: body.input ?? null,
    command: body.wizard_command,
  }));
}

async function observeWizardSessions(page: Page) {
  await page.evaluate(() => {
    const target = window as Window & { __nisBoundarySessions?: Array<{ projectId: string; activatedAt: number }> };
    target.__nisBoundarySessions = [];
    window.addEventListener('engineering-agent:wizard-session', event => {
      const detail = (event as CustomEvent<{ projectId?: string; activatedAt?: number }>).detail;
      if (detail?.projectId && typeof detail.activatedAt === 'number')
        target.__nisBoundarySessions!.push({ projectId: detail.projectId, activatedAt: detail.activatedAt });
    });
  });
}

async function wizardSessions(page: Page) {
  return page.evaluate(() => (window as Window & {
    __nisBoundarySessions?: Array<{ projectId: string; activatedAt: number }>;
  }).__nisBoundarySessions ?? []);
}

// Local bounded read of only this isolated test's command-accepted metadata.
// No source/details body or unrelated log record crosses the container boundary.
function ownAcceptedDiagnostic(project: string, run: string, operation: string) {
  const app = process.env.NIS_E2E_APP_CONTAINER ?? '';
  const docker = process.env.NIS_TEST_DOCKER;
  if (process.env.NIS_E2E_ISOLATED !== '1' || !/^nis-e2e-app-[0-9a-f]{12}$/.test(app) || !docker)
    throw new Error('A real canonical isolated app and Docker binding are required for sink evidence');
  const script = String.raw`
import json, os, stat, sys
project, run, operation = sys.argv[1:]
path = '/app/backend/runtime/agent-diagnostics/workflow-status.txt'
limit = 8 * 1024 * 1024
try:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
except FileNotFoundError:
    print(json.dumps({'status':'MISSING','matches':[]}))
    raise SystemExit(0)
with os.fdopen(fd, 'rb') as stream:
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode): raise RuntimeError('Diagnostic source is not a regular file')
    begin = max(0, info.st_size - limit)
    stream.seek(begin)
    payload = stream.read(info.st_size - begin)
if begin:
    split = payload.find(bytes([10]))
    if split < 0: raise RuntimeError('No complete diagnostic record within bounded tail')
    payload = payload[split + 1:]
rows = []
lines = payload.split(bytes([10]))
if lines[-1]: lines = lines[:-1]  # An in-progress append is not a complete JSONL record.
for line in lines:
    if project.encode() not in line: continue
    if len(line) > 65536: raise RuntimeError('Own diagnostic record exceeds bound')
    row = json.loads(line)
    if row.get('project') != project or row.get('run') != run or row.get('event') != 'wizard-command-accepted': continue
    detail = json.loads(row['details'])
    if detail.get('operation_id') != operation: continue
    rows.append({key:row[key] for key in ('timestamp','project','run','step','event')} | {'operation_id':operation})
if len(rows) > 20: raise RuntimeError('Too many matching own diagnostic records')
result = json.dumps({'status':'BOUNDED_OWN_METADATA_ONLY','tail_start':begin,'tail_end':info.st_size,'matches':rows})
if len(result.encode()) > 16384: raise RuntimeError('Diagnostic evidence exceeds output bound')
print(result)
`;
  return JSON.parse(execFileSync(docker, ['exec', app, 'python', '-c', script, project, run, operation],
    { encoding: 'utf8', timeout: 10_000, maxBuffer: 16_384 }));
}

test('START retries its real committed lost response with original settings and survives diagnostic outage @start-boundary', async ({ page }, testInfo) => {
  const project = 'nis-e2e-start-retry-' + randomUUID();
  const { dialog, start } = await readyBoundaryStart(page, project);
  await observeWizardSessions(page);
  const sent: ReturnType<typeof startSemantic>[] = [];
  let dropReceiptRead = false;
  let receiptReadFailures = 0;
  let committed = false;
  let diagnosticFailures = 0;
  let holdSummary = false;
  let releaseSummary!: () => void;
  const summaryGate = new Promise<void>(resolve => { releaseSummary = resolve; });
  let observedChangedLimit: number | undefined;
  const realConversation = '/api/engineering/agent/conversation';
  await page.route('**/api/agent/diagnostics', async route => {
    if (route.request().method() !== 'POST' || route.request().postDataJSON()?.projectId !== project || sent.length > 1) return route.continue();
    diagnosticFailures++;
    await route.fulfill({ status: 503, contentType: 'application/json', body: '{"error":"controlled diagnostics outage"}' });
  });
  await page.route('**/api/engineering/agent/conversation', async route => {
    if (!dropReceiptRead || route.request().headers()['x-project-id'] !== project) return route.continue();
    dropReceiptRead = false;
    receiptReadFailures++;
    await route.fulfill({ status: 503, contentType: 'application/json', body: '{"error":"controlled receipt read outage"}' });
  });
  await page.route('**/api/engineering/workflow?view=summary', async route => {
    if (!holdSummary || route.request().method() !== 'GET' || route.request().headers()['x-project-id'] !== project) return route.continue();
    await summaryGate;
    const response = await route.fetch();
    expect(response.ok()).toBe(true);
    observedChangedLimit = (await response.json()).context.engineering_wizard_settings.bus_participant_limits.can_fd;
    await route.fulfill({ response });
  });
  await page.route('**/api/agent/chat', async route => {
    if (route.request().postDataJSON()?.wizard_command?.action !== 'START') return route.continue();
    sent.push(startSemantic(route.request()));
    if (sent.length !== 1) return route.continue();
    const response = await route.fetch({ timeout: 120_000 });
    expect(response.ok()).toBe(true);
    const history = await page.request.get(realConversation, { headers: { 'X-Project-ID': project } });
    expect(history.ok()).toBe(true);
    const data = (await history.json()).data;
    expect(data.wizard_operations[sent[0].command.operation_id].accepted).toBe(true);
    committed = true;
    dropReceiptRead = true;
    holdSummary = true;
    await route.abort('connectionreset');
  });
  try {
    await start.click();
    await expect.poll(() => committed, { timeout: 120_000 }).toBe(true);
    await expect.poll(() => receiptReadFailures).toBe(1);
    await expect(start).toBeEnabled();
    await expect(dialog.getByRole('region', { name: 'Auftrag vor dem Start prüfen', exact: true })).toBeVisible();
    expect(await wizardSessions(page)).toEqual([]);
    const first = sent[0];
    const current = await page.request.get('/api/engineering/workflow?view=summary', { headers: { 'X-Project-ID': project } });
    expect(current.ok()).toBe(true);
    const settings = (await current.json()).context.engineering_wizard_settings;
    const previous = first.command.wizard_context.engineering_wizard_settings.bus_participant_limits.can_fd;
    const changed = previous === 20 ? 21 : 20;
    const updated = await page.request.patch('/api/engineering/workflow/context?view=summary', {
      headers: { 'X-Project-ID': project }, data: { engineering_wizard_settings: {
        ...settings, bus_participant_limits: { ...settings.bus_participant_limits, can_fd: changed },
      } },
    });
    expect(updated.ok()).toBe(true);
    expect((await updated.json()).context.engineering_wizard_settings.bus_participant_limits.can_fd).toBe(changed);
    releaseSummary();
    await expect.poll(() => observedChangedLimit).toBe(changed);
    await start.click();
    await expect(dialog.getByRole('region', { name: 'Statusübersicht des Engineering-Auftrags', exact: true })).toBeVisible({ timeout: 120_000 });
    expect(sent).toHaveLength(2);
    expect(sent[1]).toEqual(first);
    expect(diagnosticFailures).toBeGreaterThan(0);
    expect(await wizardSessions(page)).toHaveLength(1);
    const saved = await page.request.get(realConversation, { headers: { 'X-Project-ID': project } });
    expect(saved.ok()).toBe(true);
    const history = (await saved.json()).data;
    expect(history.wizard_request.run_id).toBe(first.command.run_id);
    expect(Object.keys(history.wizard_operations)).toEqual([first.command.operation_id]);
    expect(history.wizard_operations[first.command.operation_id].accepted).toBe(true);
    await expect.poll(() => ownAcceptedDiagnostic(project, first.command.run_id, first.command.operation_id).matches.length).toBe(1);
    await testInfo.attach('start-idempotency-and-diagnostic-metadata', {
      body: JSON.stringify({ project, run: first.command.run_id, operation: first.command.operation_id,
        receipt_read_failures: receiptReadFailures, diagnostic_failures: diagnosticFailures,
        settings_before: previous, settings_after: changed,
        diagnostic: ownAcceptedDiagnostic(project, first.command.run_id, first.command.operation_id) }),
      contentType: 'application/json',
    });
  } finally {
    releaseSummary();
  }
});

test('closing a wizard with a real held START receipt prevents late session activation and restores its stored run @start-lifecycle', async ({ page }, testInfo) => {
  const project = 'nis-e2e-start-unmount-' + randomUUID();
  const { dialog, start } = await readyBoundaryStart(page, project);
  await observeWizardSessions(page);
  let command: ReturnType<typeof startSemantic>['command'];
  let committed = false;
  let delivered = false;
  let observedAbort = false;
  let deliveryOutcome = 'pending';
  let release!: () => void;
  const hold = new Promise<void>(resolve => { release = resolve; });
  page.on('requestfailed', request => {
    if (request.url().endsWith('/api/agent/chat') && request.method() === 'POST'
      && request.postDataJSON()?.wizard_command?.operation_id === command?.operation_id
      && request.failure()?.errorText === 'net::ERR_ABORTED') observedAbort = true;
  });
  await page.route('**/api/agent/chat', async route => {
    if (route.request().postDataJSON()?.wizard_command?.action !== 'START') return route.continue();
    command = startSemantic(route.request()).command;
    const response = await route.fetch({ timeout: 120_000 });
    expect(response.ok()).toBe(true);
    const saved = await page.request.get('/api/engineering/agent/conversation', { headers: { 'X-Project-ID': project } });
    expect(saved.ok()).toBe(true);
    expect((await saved.json()).data.wizard_operations[command.operation_id].accepted).toBe(true);
    committed = true;
    await hold;
    try {
      await route.fulfill({ response });
      deliveryOutcome = 'real_response_forwarded';
    } catch (error) {
      if (!observedAbort) throw error;
      deliveryOutcome = 'browser_cancelled_after_real_server_commit';
    }
    delivered = true;
  });
  try {
    await start.click();
    await expect.poll(() => committed, { timeout: 120_000 }).toBe(true);
    expect(await wizardSessions(page)).toEqual([]);
    await dialog.getByRole('button', { name: 'Wizard schließen', exact: true }).click();
    await expect(dialog).not.toBeVisible();
    release();
    await expect.poll(() => delivered, { timeout: 120_000 }).toBe(true);
    // The old async sender must actually observe its receipt before its stale activation is assessed.
    await expect.poll(() => ownAcceptedDiagnostic(project, command!.run_id, command!.operation_id).matches.length).toBe(1);
    await expect.poll(async () => (await page.request.get('/api/engineering/agent/conversation', {
      headers: { 'X-Project-ID': project },
    })).json()).toMatchObject({ data: { wizard_request: { run_id: command!.run_id } } });
    expect(await wizardSessions(page)).toEqual([]);
    await expect(dialog).not.toBeVisible();
    await page.reload(); // Normal recovery through persisted context, no new START.
    await expect(dialog.getByRole('region', { name: 'Statusübersicht des Engineering-Auftrags', exact: true })).toBeVisible();
    const restored = await page.request.get('/api/engineering/agent/conversation', { headers: { 'X-Project-ID': project } });
    const data = (await restored.json()).data;
    expect(data.wizard_request.run_id).toBe(command!.run_id);
    expect(Object.keys(data.wizard_operations)).toEqual([command!.operation_id]);
    await testInfo.attach('held-start-unmount-recovery', { body: JSON.stringify({ project, run: command!.run_id,
      operation: command!.operation_id, real_commit_observed: committed, real_response_delivered: delivered,
      delivery_outcome: deliveryOutcome, browser_abort_observed: observedAbort,
      recovery: 'normal reload reads persisted context; no new START; no cross-project or mode claim' }),
      contentType: 'application/json' });
  } finally { release(); }
});
