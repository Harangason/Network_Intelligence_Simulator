import { expectIntakeStartReady, startReviewedIntake } from './support/wizard-intake';
import { test, expect } from 'playwright/test';
import { createHash, randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { readFileSync } from 'node:fs';

for (const sourceName of ['document-preview-example.txt', 'neu 9.txt']) {
test(`raw sample ${sourceName} retains the complete review UI without inventing devices @document-preview`, async ({ page }) => {
  const requests: string[] = [];
  // Transport failure is controlled; this checks automatic UI startup, not native inference.
  await page.route('**/api/engineering/agent/document-intake', route => route.abort('connectionreset'));
  page.on('request', request => {
    if (request.method() === 'POST' && /\/api\/engineering\/agent\/(?:chat|document-intake|document-reference-design)(?:\?|$)/.test(request.url())) requests.push(request.url());
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-source-preview-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Ungeprüfte Beispieldatei');
  await dialog.locator('fieldset.agent-project-name-step input[type=file]').setInputFiles({
    name: sourceName, mimeType: 'text/plain',
    buffer: readFileSync(new URL('./fixtures/document-preview-example.txt', import.meta.url)),
  });
  await dialog.getByRole('button', { name: 'Ausgewählte Dateien einlesen', exact: true }).click();
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await expect(dialog.getByText(/vollständig gelesen \(11\.578 Zeichen\)/)).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  const review = dialog.getByRole('region', { name: 'Dokumentprüfung erforderlich' });
  await expect(review.getByRole('heading', { name: 'Geräte und Funktionen aus der Quelle übernehmen' })).toBeVisible();
  await expect(review).toContainText('vollständige angegebene Quelle ist verbindlich');
  await expect(dialog).not.toContainText('Beispieldokument');
  await expect(review.getByLabel('Genannter Sollumfang')).toBeVisible();
  await expect(review).toContainText('100');
  await expect(review).toContainText('50');
  await expect(dialog.getByRole('region', { name: 'Funktionen zuordnen' })).toHaveCount(0);
  await expect(dialog.getByRole('spinbutton', { name: 'Controller: verbindliche Anzahl', exact: true })).toHaveValue('50');
  await expect(dialog.getByRole('spinbutton', { name: 'Sensoren: verbindliche Anzahl', exact: true })).toHaveValue('100');
  await expect(dialog.getByRole('table', { name: 'Kommunikationssysteme prüfen' })).toBeVisible();
  await expect(dialog.getByRole('region', { name: 'Intelligente Systemcluster' })).toContainText('Noch keine konkreten Teilnehmer');
  await expect(dialog.getByRole('region', { name: 'Ergänzungen zur Quelle' })).toHaveCount(0);
  await dialog.getByRole('button', { name: '1', exact: true }).click();
  const reference = dialog.getByRole('region', { name: 'Ergänzungen zur Quelle' });
  await expect(reference).toBeVisible();
  await expect(reference.getByRole('checkbox')).not.toBeChecked();
  const geometry = await reference.evaluate(element => {
    const box = element.querySelector('input')!.getBoundingClientRect();
    const text = element.querySelector('label > span')!.getBoundingClientRect();
    const card = element.getBoundingClientRect();
    return { checkboxWidth: box.width, checkboxHeight: box.height, textRight: text.right, cardRight: card.right,
      horizontalOverflow: element.scrollWidth - element.clientWidth };
  });
  expect(geometry.checkboxWidth).toBeLessThan(24);
  expect(geometry.checkboxHeight).toBeLessThan(24);
  expect(geometry.textRight).toBeLessThanOrEqual(geometry.cardRight);
  expect(geometry.horizontalOverflow).toBeLessThanOrEqual(1);
  await reference.getByRole('checkbox').check();
  const options = reference.locator('details.agent-reference-options');
  const clarification = reference.getByLabel('Ergänzende Nutzeranforderung', { exact: true });
  await expect(options).not.toHaveAttribute('open');
  await expect(clarification).not.toBeVisible();
  await expect(reference.getByRole('button', { name: 'NIS-Referenzentwurf erstellen', exact: true })).toBeVisible();
  await options.locator(':scope > summary').click();
  const additionalRequirement = 'Alle 19 Funktionsbereiche erhalten.\nVerbindlich: 25 LIN-Netze. Ergänzungen bleiben Annahmen.';
  await clarification.fill(additionalRequirement);
  await options.locator(':scope > summary').click();
  await expect(clarification).not.toBeVisible();
  await expect(options.locator(':scope > summary')).toContainText('Anforderung vorhanden');
  await options.locator(':scope > summary').click();
  await expect(clarification).toHaveValue(additionalRequirement);
  await options.locator(':scope > summary').click();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeVisible();
  await expect(dialog.getByRole('region', { name: 'Offene Geräteangaben' })).toHaveCount(0);
  await expect(dialog.getByLabel(/Funktion \[1\. Systemumfang\]: Anschluss/)).toHaveCount(0);
  await expect(dialog.getByLabel(/Motor \[6\. 50 Funktions-ECUs\]: Anschluss/)).toHaveCount(0);
  await expect(dialog.getByRole('tree', { name: /Controller-Struktur/ })).toHaveCount(0);
  await dialog.getByRole('button', { name: '1', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeVisible();
  await expect(dialog.getByText(/vollständig gelesen \(11\.578 Zeichen\)/)).toBeVisible();
  await dialog.getByRole('button', { name: '5', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Auftrag starten', exact: true })).toBeDisabled();
  const blocker = dialog.getByRole('listitem').filter({ hasText: 'Die angegebene Quelle vollständig auswerten' });
  await expect(blocker).toBeVisible();
  await expect(dialog).not.toContainText('Anschlüsse festlegen:');
  await blocker.getByRole('button', { name: 'Angabe ergänzen', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeVisible();
  await expect(dialog.getByText(/vollständig gelesen \(11\.578 Zeichen\)/)).toBeVisible();
  expect(requests).toHaveLength(1);
  expect(requests[0]).toContain('/document-intake');
  await dialog.getByRole('button', { name: '1', exact: true }).click();
  await expect(options).not.toHaveAttribute('open');
  await options.locator(':scope > summary').click();
  await expect(clarification).toHaveValue(additionalRequirement);
  await options.locator(':scope > summary').click();
  await page.screenshot({ path: test.info().outputPath('complete-equipment-review.png') });
});
}

test('document network failure retains the complete attachment and permits only explicit retry @document-transport', async ({ page }) => {
  // Transport contract only. Abort before backend inference; no native extraction PASS.
  const line = '# Vollständige Prüfquelle\nAnforderungen bleiben unverändert erhalten.\n';
  const source = line.repeat(Math.ceil(419634 / line.length)).slice(0, 419634);
  const requests: { source: string; source_request_id: string }[] = [];
  await page.route('**/api/engineering/agent/document-intake', async route => {
    requests.push(route.request().postDataJSON());
    await route.abort('connectionreset');
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-document-network-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Dokument mit Transportabbruch');
  const description = dialog.getByPlaceholder('Was soll dieses Projekt leisten?');
  const notes = dialog.getByRole('textbox', { name: 'Weitere Hinweise', exact: true });
  await description.fill('Vollständige Anlage prüfen.');
  await notes.fill('Freigaben erst nach vollständiger Prüfung.');
  await dialog.locator('fieldset.agent-project-name-step input[type=file]').setInputFiles({
    name: 'vollstaendige-pruefquelle.md', mimeType: 'text/markdown', buffer: Buffer.from(source),
  });
  await dialog.getByRole('button', { name: 'Ausgewählte Dateien einlesen', exact: true }).click();
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await expect(dialog.getByText(/vollständig gelesen \(419\.634 Zeichen\)/)).toBeVisible();
  const error = dialog.locator('fieldset.agent-project-name-step').getByRole('alert');
  await expect(error).toContainText('Verbindung zur lokalen Dokumentauswertung wurde unterbrochen');
  await expect(error).toContainText('kein vollständiges Prüfergebnis empfangen');
  await expect(error).not.toContainText('network error');
  await expect(description).toHaveValue('Vollständige Anlage prüfen.');
  await expect(notes).toHaveValue('Freigaben erst nach vollständiger Prüfung.');
  await expect(dialog.getByText(/vollständig gelesen \(419\.634 Zeichen\)/)).toBeVisible();
  await expect(dialog.getByRole('region', { name: 'KI-Dokumentvorschlag' })).toHaveCount(0);
  expect(requests).toHaveLength(1);
  expect(requests[0].source).toContain(source);
  await dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true }).click();
  await expect(error).toContainText('Verbindung zur lokalen Dokumentauswertung wurde unterbrochen');
  expect(requests).toHaveLength(2);
  expect(requests[1].source).toBe(requests[0].source);
  expect(requests[1].source_request_id).not.toBe(requests[0].source_request_id);
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  await expect(dialog.getByRole('spinbutton', { name: 'Gateways: verbindliche Anzahl', exact: true })).toBeVisible();
  const navigationProjectId = new URL(page.url()).searchParams.get('project');
  let equipmentStepRevision = 0;
  await expect.poll(async () => {
    if (!navigationProjectId) return null;
    const response = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {
      headers: { 'X-Project-ID': navigationProjectId },
    });
    if (!response.ok()) return { status: response.status() };
    const result = await response.json();
    const revision = result.data?.revision;
    if (result.data?.step === 3 && Number.isInteger(revision)) equipmentStepRevision = revision;
    return { status: response.status(), step: result.data?.step, revision };
  }, { timeout: 15000, message: 'The equipment view is saved before returning to project description' })
    .toMatchObject({ status: 200, step: 3, revision: expect.any(Number) });
  await dialog.getByRole('button', { name: '1', exact: true }).click();
  await expect(description).toBeVisible();
  await expect(notes).toBeVisible();
  await expect.poll(async () => {
    if (!navigationProjectId) return false;
    const response = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {
      headers: { 'X-Project-ID': navigationProjectId },
    });
    if (!response.ok()) return false;
    const result = await response.json();
    return result.data?.step === 0 && Number.isInteger(result.data?.revision)
      && result.data.revision > equipmentStepRevision;
  }, { timeout: 15000, message: 'Reload waits for the newer project-description step acknowledgement' }).toBe(true);
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  expect(requests).toHaveLength(2);
  await expect.poll(async () => page.evaluate(async () => {
    const projectId = new URL(location.href).searchParams.get('project');
    return new Promise<number>((resolve, reject) => {
      const database = indexedDB.open('networkis-wizard', 1);
      database.onerror = () => reject(database.error);
      database.onsuccess = () => {
        const db = database.result;
        const cursor = db.transaction('intake').objectStore('intake').get([projectId!, 'full']);
        cursor.onsuccess = () => {
          const state = cursor.result?.state;
          db.close();
          resolve(state?.documentIntakeError ? state.taskFiles[0]?.content?.length ?? 0 : 0);
        };
        cursor.onerror = () => { db.close(); reject(cursor.error); };
      };
    });
  })).toBe(source.length);
  const projectId = new URL(page.url()).searchParams.get('project');
  const sourceSha256 = createHash('sha256').update(source, 'utf8').digest('hex');
  await expect.poll(async () => {
    if (!projectId) return null;
    const response = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {
      headers: { 'X-Project-ID': projectId },
    });
    if (!response.ok()) return { status: response.status() };
    const result = await response.json();
    const state = result.data?.state;
    const file = state?.taskFiles?.[0];
    return {
      status: response.status(), projectId: result.data?.project_id, mode: result.data?.mode,
      taskText: state?.taskText, notes: state?.notes, error: state?.documentIntakeError,
      fileLength: typeof file?.content === 'string' ? file.content.length : 0,
      fileSha256: typeof file?.content === 'string' ? createHash('sha256').update(file.content, 'utf8').digest('hex') : '',
    };
  }, { timeout: 15000, message: 'The exact failed-intake state is acknowledged by the project draft before reload' }).toEqual({
    status: 200, projectId, mode: 'full', taskText: 'Vollständige Anlage prüfen.',
    notes: 'Freigaben erst nach vollständiger Prüfung.',
    error: expect.stringContaining('Verbindung zur lokalen Dokumentauswertung wurde unterbrochen'),
    fileLength: source.length, fileSha256: sourceSha256,
  });
  await page.reload();
  await expect(description).toHaveValue('Vollständige Anlage prüfen.');
  await expect(notes).toHaveValue('Freigaben erst nach vollständiger Prüfung.');
  await expect(dialog.getByText(/vollständig gelesen \(419\.634 Zeichen\)/)).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  expect(requests).toHaveLength(2);
  await description.fill('Geänderte vollständige Anlage prüfen.');
  await notes.focus();
  await page.waitForTimeout(1100);
  expect(requests).toHaveLength(2);
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await expect.poll(() => requests.length).toBe(3);
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  expect(requests[2].source).toContain(source);
  expect(requests[2].source).toContain('Geänderte vollständige Anlage prüfen.');
  await page.screenshot({ path: test.info().outputPath('network-recovery.png') });
});

test('document intake preserves complete requirements and reports unresolved scope @parser', async ({ page }) => {
  await page.route('**/api/engineering/agent/document-intake', route => route.abort('connectionreset'));
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-document-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await expect(dialog).toBeVisible();
  await dialog.locator('#engineering-project-name').fill('Dokumentaufnahme Fahrzeug');
  await dialog.locator('fieldset.agent-project-name-step input[type=file]').setInputFiles(
    fileURLToPath(new URL('./fixtures/document-intake-vehicle.txt', import.meta.url)));
  await dialog.getByRole('button', { name: 'Ausgewählte Dateien einlesen', exact: true }).click();
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  await expect(dialog.getByText(/vollständig gelesen \(19\.088 Zeichen\)/)).toBeVisible();
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  await expect(dialog.getByRole('heading', { name: 'Geräteumfang aus dem Dokument noch offen' })).toBeVisible();
  await expect(dialog.getByRole('spinbutton', { name: 'Anzahl Kamera', exact: true })).toHaveValue('');
  await expect(dialog.getByRole('spinbutton', { name: 'Anzahl IMU', exact: true })).toHaveValue('');
  await expect(dialog.getByRole('spinbutton', { name: 'Controller: verbindliche Anzahl', exact: true })).toHaveValue('5');
  await expect(dialog.getByRole('spinbutton', { name: 'Anzahl Bremsaktuator', exact: true })).toHaveValue('');
  await expect(dialog.getByRole('spinbutton', { name: 'Aktoren: verbindliche Anzahl', exact: true })).toHaveValue('0');
  await expectIntakeStartReady(dialog, false);
  await expect(dialog.getByRole('table', { name: 'Kommunikationssysteme prüfen' })).not.toContainText('embedded_systems · adc');
  await expect(dialog).not.toContainText('degradieren /');
});

test('document scope answers enter inventory without hiding unanswered sensor types @parser', async ({ page }) => {
  await page.route('**/api/engineering/agent/document-intake', route => route.abort('connectionreset'));
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-clarification-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Dokument-Rückfragen');
  await dialog.locator('fieldset.agent-project-name-step input[type=file]').setInputFiles(
    fileURLToPath(new URL('./fixtures/document-intake-vehicle.txt', import.meta.url)));
  await dialog.getByRole('button', { name: 'Ausgewählte Dateien einlesen', exact: true }).click();
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  await dialog.getByRole('spinbutton', { name: 'Anzahl Kamera', exact: true }).fill('2');
  await dialog.getByRole('checkbox', { name: /Angaben sind ein Mindestumfang/ }).check();
  await dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true }).click();
  await expect(dialog.getByRole('spinbutton', { name: 'Sensoren: verbindliche Anzahl', exact: true })).toHaveValue('2');
  await expect(dialog.getByRole('alert', { name: 'Offene Gerätegruppen' })).toContainText('IMU');
  await expect(dialog.getByRole('alert', { name: 'Offene Gerätegruppen' })).toContainText('Radar');
  await expectIntakeStartReady(dialog, false);
  await expect(dialog.getByRole('spinbutton', { name: 'Anzahl Kamera', exact: true })).toHaveValue('2');
});


test('typed document handoff retains source facts and asks for a function host @document-contract', async ({ page }) => {
  // Deterministic response contract test, not evidence of native Qwen extraction.
  const source = '# Test robot\n## Architecture\nHauptrechner\nEncoder\n## Functions\nMotion Control\n## Requirements\nREQ-TEST-001: The system shall detect a sensor fault.';
  await page.route('**/api/engineering/agent/document-intake', async route => {
    const request = route.request().postDataJSON();
    const components = [
      { name: 'Hauptrechner', kind: 'INSTANCE', role: 'CONTROLLER', quantity: 1, source_quote: 'Hauptrechner', source_context: ['Test robot', 'Architecture'] },
      { name: 'Encoder', kind: 'CATEGORY', role: 'SENSOR', quantity: null, source_quote: 'Encoder', source_context: ['Test robot', 'Architecture'] },
      { name: 'Motion Control', kind: 'FUNCTION', role: 'OTHER', quantity: null, source_quote: 'Motion Control', source_context: ['Test robot', 'Functions'] },
      { name: 'REQ-TEST-001', kind: 'REQUIREMENT', role: 'OTHER', quantity: null, source_quote: 'REQ-TEST-001: The system shall detect a sensor fault.', source_context: ['Test robot', 'Requirements'] },
    ];
    await route.fulfill({ json: { success: true, data: { status: 'REVIEW_REQUIRED', source_name: request.source_name,
      source_sha256: createHash('sha256').update(request.source).digest('hex'), source_request_id: request.source_request_id,
      source_chars: Array.from(request.source).length, source_complete: true, canonical_writes: false,
      model: 'contract-fixture', provider: 'local_ollama', interpretation: { summary: 'Controlled handoff contract',
        components, technologies: [], proposed_task: 'This summary must not replace the original.', assumptions: [], open_questions: [] } } } });
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-typed-document-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Typed document contract');
  const description = dialog.getByPlaceholder('Was soll dieses Projekt leisten?');
  await description.fill(source);
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  await expect(dialog.getByRole('region', { name: 'Funktionen zuordnen' })).toHaveCount(0);
  await expect(dialog.getByText('Controlled handoff contract')).toBeVisible();
  await dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true }).click();
  await dialog.getByRole('button', { name: '1', exact: true }).click();
  await expect(description).toHaveValue(source);
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  const evidence = dialog.getByRole('region', { name: 'Übernommene Dokumentbefunde' });
  await expect(evidence).toContainText('4 Befunde übernommen');
  await expect(evidence).toContainText('1 Funktionsbefunde');
  await expect(evidence).toContainText('1 Anforderungs-IDs');
  await evidence.getByText('Übernommene Aussagen und Quellen', { exact: true }).click();
  await expect(evidence.locator('[data-document-kind="REQUIREMENT"] blockquote')).toHaveText('REQ-TEST-001: The system shall detect a sensor fault.');
  await expect(dialog.getByRole('spinbutton', { name: 'Controller: verbindliche Anzahl', exact: true })).toHaveValue('1');
  await expect(dialog.getByRole('spinbutton', { name: 'Sensoren: verbindliche Anzahl', exact: true })).toHaveValue('0');
  const host = dialog.getByRole('combobox', { name: 'Controller für Funktion Motion Control', exact: true });
  await expect(host).toHaveValue('');
  await host.selectOption('Hauptrechner');
  await dialog.getByRole('button', { name: 'Funktionszuordnungen übernehmen', exact: true }).click();
  await expect(host).toHaveValue('Hauptrechner');
  await expect(dialog.getByRole('spinbutton', { name: 'Anzahl Encoder', exact: true })).toHaveValue('');
  await expectIntakeStartReady(dialog, false);
});

test('source totals reach a reviewable plan through explicit actions and retain named I/O clusters @document-contract', async ({ page }) => {
  // Controlled UI lifecycle only: neither native inference, durable acceptance nor simulation evidence.
  const source = '# Quellenanforderungen\n2 Controller\n2 Sensoren\n2 Aktoren\n1 Gateway\nMotorregelung\nKarosseriesteuerung';
  const facts = [
    ['2 Controller','INSTANCE','CONTROLLER',2], ['2 Sensoren','INSTANCE','SENSOR',2],
    ['2 Aktoren','INSTANCE','ACTUATOR',2], ['1 Gateway','INSTANCE','GATEWAY',1],
    ['Motorregelung','FUNCTION','OTHER',null], ['Karosseriesteuerung','FUNCTION','OTHER',null],
  ].map(([name,kind,role,quantity]) => ({name,kind,role,quantity,source_quote:name,source_context:[]}));
  const identities = facts.map(fact => JSON.stringify([fact.kind,fact.source_context,fact.source_quote,fact.name]));
  const ids = identities.map(identity => 'F'+createHash('sha256').update(identity).digest('hex').slice(0,12));
  let analyses = 0, plans = 0, accepts = 0;
  let record: any;
  await page.route('**/api/engineering/agent/document-intake', async route => {
    analyses++;
    const request = route.request().postDataJSON();
    await route.fulfill({json:{success:true,data:{status:'REVIEW_REQUIRED',source_complete:true,canonical_writes:false,
      source_name:request.source_name,source_sha256:createHash('sha256').update(request.source).digest('hex'),
      source_request_id:request.source_request_id,source_chars:Array.from(request.source).length,model:'contract-fixture',
      interpretation:{summary:'Geprüfte Mengen und Funktionen',components:facts,technologies:[],proposed_task:'Originalquelle verwenden.',assumptions:[],open_questions:[]}}}});
  });
  await page.route('**/api/engineering/agent/document-reference-design', async route => {
    plans++;
    const request = route.request().postDataJSON();
    expect(request.mode).toBe('REAL_PROJECT');
    const equipment = JSON.parse(request.prompt.split('- Dokument-Geräte: ')[1].split('\n')[0]);
    const devices = [
      ['C1','Motorsteuerung','CONTROLLER',0,null],['C2','BodyControl','CONTROLLER',0,null],
      ['S1','MotorTemperatur','SENSOR',1,'C1'],['S2','Türposition','SENSOR',1,'C2'],
      ['A1','MotorVentil','ACTUATOR',2,'C1'],['A2','Türantrieb','ACTUATOR',2,'C2'],
      ['GW','Zentrales Gateway','GATEWAY',3,null],
    ].map(([id,name,kind,fact,owner]) => ({id,name,kind,quantity:1,source_fact_ids:[ids[Number(fact)]],owner_device_id:owner,rationale:'Prüfbarer Quellenplan'}));
    record = {schema_version:1,design_id:'ui-source-plan',revision:1,source_sha256:equipment.source_sha256,
      request_sha256:createHash('sha256').update(JSON.stringify(request)).digest('hex'),status:'REVIEW_REQUIRED',canonical_writes:false,
      project_id:route.request().headers()['x-project-id'],request,qualification:'UNVERIFIED',hardware_evidence:false,
      fact_id_map:Object.fromEntries(ids.map((id,i)=>[id,identities[i]])),decision_evidence:[],protected_fields:{},
      proposal:{devices,ports:devices.map(device=>({id:'P'+device.id,device_id:device.id,technology:'can_fd',network_scope:'bus',role:'LOCAL',parameters:{},rationale:'Virtueller Entwurf'})),
        functions:[{source_fact_id:ids[4],realization:'ATOMIC',executor_device_ids:['C1'],realized_by_fact_ids:[],rationale:'Quellenplan'},
          {source_fact_id:ids[5],realization:'ATOMIC',executor_device_ids:['C2'],realized_by_fact_ids:[],rationale:'Quellenplan'}],
        measurements:[],commands:[],communication:[],functional_dependencies:[],unresolved:[]}};
    await route.fulfill({json:{success:true,data:record}});
  });
  await page.route('**/api/engineering/agent/document-reference-design/accept', async route => {
    accepts++;
    expect(route.request().postDataJSON()).toEqual({design_id:record.design_id,revision:record.revision,request_sha256:record.request_sha256, value_origin_decisions:[],value_origin_sources:[]});
    await route.fulfill({json:{success:true,data:{...record,status:'ACCEPTED'}}});
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-source-clusters-${randomUUID()}`);
  const dialog = page.getByRole('dialog', {name:'Engineering-Auftrag erstellen'});
  await dialog.locator('#engineering-project-name').fill('Quellenplan-Cluster');
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill(source);
  const sensorBasis = dialog.getByRole('region', {name:'Basisangaben',exact:true})
    .getByRole('spinbutton',{name:'Sensoren: Basisanzahl',exact:true});
  const basis = dialog.getByRole('region', {name:'Basisangaben',exact:true});
  await expect(basis.getByRole('spinbutton')).toHaveCount(4);
  await expect(basis.locator('.agent-basis-card')).toHaveCount(4);
  await expect(basis).not.toContainText(/optional/i);
  await expect(basis.getByRole('table')).toHaveCount(0);
  await expect(basis.getByRole('combobox')).toHaveCount(0);
  // The parsed source already proposes 2; cause an actual human edit before saving.
  await sensorBasis.fill('3');
  await sensorBasis.fill('2');
  const basisProject = new URL(page.url()).searchParams.get('project');
  expect(basisProject).toBeTruthy();
  await expect.poll(async () => {
    const response = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {
      headers: {'X-Project-ID': basisProject!},
    });
    if (!response.ok()) return null;
    const draft = (await response.json()).data;
    return { sensors: draft?.state?.equipmentEdits?.values?.sensors,
      source: draft?.state?.equipmentEdits?.source, taskText: draft?.state?.taskText };
  }, {timeout: 15000, message: 'Explicit source-bound sensor basis is saved before analysis'}).toEqual({
    sensors: '2', source: source.trim(), taskText: source,
  });
  const beforeSourceConfirmation = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {headers:{'X-Project-ID':basisProject!}});
  expect(beforeSourceConfirmation.ok()).toBe(true);
  const unchangedNetworkBasis = (await beforeSourceConfirmation.json()).data.state.communicationSystemEdits;
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await dialog.getByRole('button', {name:'4',exact:true}).click();
  await expect(dialog.getByText('Geprüfte Mengen und Funktionen', {exact:true})).toBeVisible();
  await expect.poll(async()=>{
    const response=await page.request.get('/api/engineering/agent/wizard-intake?mode=full',{headers:{'X-Project-ID':basisProject!}});
    if(!response.ok())return null;
    const state=(await response.json()).data?.state;
    return state?.documentIntake?.proposal ? state.communicationSystemEdits : null;
  },{timeout:15000,message:'Step 1 source confirmation does not rebind unseen step 2 network choices'}).toEqual(unchangedNetworkBasis);
  expect(analyses).toBe(1);
  expect(plans).toBe(0);
  await dialog.getByRole('button', {name:'Geprüfte Dokumentangaben übernehmen',exact:true}).click();
  const mismatch = dialog.getByRole('button', {name:'Custom / Proprietary bewusst beibehalten',exact:true});
  if (await mismatch.count()) await mismatch.click();
  const planning = dialog.getByRole('region', {name:'Geräteplan aus Originalquelle',exact:true});
  await planning.getByRole('button', {name:'Geräteplan aus Quelle erstellen',exact:true}).click();
  await expect(planning.getByText(/Geräteplan zur Prüfung/)).toBeVisible();
  expect(plans).toBe(1); expect(accepts).toBe(0);
  await expect(dialog.getByRole('region', {name:'Funktionen zuordnen',exact:true})).toHaveCount(0);
  await expect(dialog.getByRole('combobox', {name:/^Sensor \d+: Messgröße$/})).toHaveCount(0);
  await expect(dialog.getByRole('spinbutton', {name:'Sensoren: verbindliche Anzahl',exact:true})).toHaveValue('2');
  await expect(dialog.getByRole('region', {name:'Intelligente Systemcluster'})).not.toContainText('Systemgruppe · 1 Teilnehmer');
  await planning.getByRole('button', {name:'Geprüften Geräteplan übernehmen',exact:true}).click();
  await expect(planning.getByText(/Geräteplan übernommen/)).toBeVisible();
  await expect(dialog.getByRole('spinbutton', {name:'Sensoren: verbindliche Anzahl',exact:true})).toHaveValue('2');
  await expect(dialog.getByRole('spinbutton', {name:'Sensoren: verbindliche Anzahl',exact:true})).not.toHaveAttribute('readonly');
  const clusters = dialog.getByRole('region', {name:'Intelligente Systemcluster'});
  const selector = clusters.locator('.agent-cluster-selector select');
  const options = await selector.locator('option').evaluateAll(elements=>elements.map(element=>(element as HTMLOptionElement).value));
  const branchTexts: string[] = [];
  for (const option of options) {
    await selector.selectOption(option);
    branchTexts.push(await clusters.getByRole('tree').innerText());
  }
  expect(branchTexts.some(text=>text.includes('Motorsteuerung') && text.includes('MotorTemperatur') && text.includes('MotorVentil') && text.includes('Motorregelung'))).toBe(true);
  expect(branchTexts.some(text=>text.includes('BodyControl') && text.includes('Türposition') && text.includes('Türantrieb') && text.includes('Karosseriesteuerung'))).toBe(true);
  await dialog.getByRole('button', {name:'1',exact:true}).click();
  await dialog.getByRole('button', {name:'4',exact:true}).click();
  await expect(planning.getByText(/Geräteplan übernommen/)).toBeVisible();
  expect([analyses,plans,accepts]).toEqual([1,1,1]);
  await expect(dialog.getByText('Entwurf im Projekt gesichert.', {exact:true})).toBeVisible();
  await page.reload();
  const restored=page.getByRole('dialog',{name:'Engineering-Auftrag erstellen'});
  await expect(restored.getByText(/Gespeicherten Wizard wiederhergestellt/)).toBeVisible();
  await expect(restored.getByRole('region',{name:'Geräteplan aus Originalquelle',exact:true}).getByText(/Geräteplan übernommen/)).toBeVisible();
  await page.waitForTimeout(1100);
  expect([analyses,plans,accepts]).toEqual([1,1,1]);

  // Compatibility fixture through the normal revisioned draft API: older
  // clients included accepted proposal metadata in the quantity source key.
  // This is a draft migration contract, never a native/model/simulation PASS.
  await restored.getByRole('button',{name:'Wizard schließen',exact:true}).click();
  // Closing flushes the revisioned draft asynchronously; do not race that write.
  await expect(restored).toHaveCount(0);
  const projectId = new URL(page.url()).searchParams.get('project')!;
  const beforeMigration = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {
    headers:{'X-Project-ID':projectId},
  });
  expect(beforeMigration.ok()).toBe(true);
  const draft = (await beforeMigration.json()).data;
  expect(draft.state.equipmentEdits.values.sensors).toBe('2');
  const legacyState = structuredClone(draft.state);
  legacyState.step = 0;
  legacyState.equipmentEdits.source += '\n- Dokument-Referenzentwurf: {"old-client-binding":true}';
  const review = await page.request.get('/api/engineering/agent/review-session');
  expect(review.ok()).toBe(true);
  const csrf = (await review.json()).csrf_token;
  const migrated = await page.request.put('/api/engineering/agent/wizard-intake', {
    headers:{'X-Project-ID':projectId,'X-Human-Review':'confirmed','X-Review-CSRF':csrf},
    data:{mode:'full',operation_id:randomUUID(),revision:draft.revision,state:legacyState,request_revision:draft.request_revision ?? null},
  });
  expect(migrated.ok()).toBe(true);
  await page.goto('/projects');
  await page.getByRole('link').filter({hasText:'Quellenplan-Cluster'}).click();
  const migratedDialog = page.getByRole('dialog',{name:'Engineering-Auftrag erstellen'});
  await expect(migratedDialog.getByRole('button',{name:'Basisangaben für diese Quelle bestätigen',exact:true})).toBeVisible();
  expect([analyses,plans,accepts]).toEqual([1,1,1]);
  await migratedDialog.getByRole('button',{name:'Basisangaben für diese Quelle bestätigen',exact:true}).click();
  await expect(migratedDialog.getByRole('button',{name:'Basisangaben für diese Quelle bestätigen',exact:true})).toHaveCount(0);
  await expect(migratedDialog.getByText('Entwurf im Projekt gesichert.', {exact:true})).toBeVisible();
  await page.waitForTimeout(1100);
  expect([analyses,plans,accepts]).toEqual([1,1,1]);
  const afterMigration = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', {
    headers:{'X-Project-ID':projectId},
  });
  expect(afterMigration.ok()).toBe(true);
  const recoveredState = (await afterMigration.json()).data.state;
  expect(recoveredState.equipmentEdits.values.sensors).toBe('2');
  expect(recoveredState.equipmentEdits.source).toBe(draft.state.equipmentEdits.source);
});

test('Gateway is a selectable function host without becoming another ECU @document-contract', async ({ page }) => {
  // Typed handoff/UI contract only; native ownership is checked separately.
  const plans: Record<string, unknown>[] = [];
  await page.route('**/api/engineering/agent/document-reference-design', async route => {
    plans.push(route.request().postDataJSON());
    await route.fulfill({ status: 422, json: { success: false, error: 'Quellenplan-Vertragsprüfung: fehlende fachliche Angaben bleiben offen.' } });
  });
  const source = '# Host contract\n## Architecture\n1 Controller C1\n1 Gateway GW1\n## Functions\nRouting';
  await page.route('**/api/engineering/agent/document-intake', async route => {
    const request = route.request().postDataJSON();
    const components = [
      { name: 'Controller C1', kind: 'INSTANCE', role: 'CONTROLLER', quantity: 1, source_quote: '1 Controller C1', source_context: ['Host contract', 'Architecture'] },
      { name: 'Gateway GW1', kind: 'INSTANCE', role: 'GATEWAY', quantity: 1, source_quote: '1 Gateway GW1', source_context: ['Host contract', 'Architecture'] },
      { name: 'Routing', kind: 'FUNCTION', role: 'OTHER', quantity: null, source_quote: 'Routing', source_context: ['Host contract', 'Functions'] },
    ];
    await route.fulfill({ json: { success: true, data: { status: 'REVIEW_REQUIRED', source_name: request.source_name,
      source_sha256: createHash('sha256').update(request.source).digest('hex'), source_request_id: request.source_request_id,
      source_chars: Array.from(request.source).length, source_complete: true, canonical_writes: false,
      model: 'contract-fixture', provider: 'local_ollama', interpretation: { summary: 'Gateway host contract',
        components, technologies: [], proposed_task: 'Review the original host facts.', assumptions: [], open_questions: [] } } } });
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-gateway-host-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Gateway host contract');
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill(source);
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  await expect(dialog.getByText('Gateway host contract', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true }).click();
  const host = dialog.getByRole('combobox', { name: 'Controller für Funktion Routing', exact: true });
  const gateway = host.getByRole('option', { name: /GW1/ });
  await expect(gateway).toHaveCount(1);
  const value = await gateway.getAttribute('value');
  expect(value).toBeTruthy();
  await host.selectOption(value!);
  await dialog.getByRole('button', { name: 'Funktionszuordnungen übernehmen', exact: true }).click();
  await expect(host).toHaveValue(value!);
  await expect(dialog.getByRole('spinbutton', { name: 'Controller: verbindliche Anzahl', exact: true })).toHaveValue('1');
  await expect(dialog.getByRole('spinbutton', { name: 'Gateways: verbindliche Anzahl', exact: true })).toHaveValue('1');
  await expectIntakeStartReady(dialog, false);
  await dialog.getByRole('button', { name: '2', exact: true }).click();
  for (const name of [/^Ethernet IMPLEMENTED/, /^CAN-FD IMPLEMENTED/, /^LIN IMPLEMENTED/]) {
    await dialog.getByRole('checkbox', { name }).check();
  }
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  for (const [technology, count] of [['lin', '25'], ['can_fd', '10'], ['ethernet', '5']]) {
    await dialog.getByRole('spinbutton', { name: `generic_networking · ${technology}: verbindliche Anzahl`, exact: true }).fill(count);
  }
  const planning = dialog.getByRole('region', { name: 'Geräteplan aus Originalquelle', exact: true });
  await expect(planning).toBeVisible();
  await expect(planning).toContainText('eine Beispielvorlage wird nicht verwendet');
  await expect(dialog.getByRole('checkbox', { name: 'Fehlende Angaben als prüfbare Referenzannahmen ergänzen lassen' })).toHaveCount(0);
  expect(plans).toEqual([]);
  await planning.getByRole('button', { name: 'Geräteplan aus Quelle erstellen', exact: true }).click();
  await expect(planning.getByRole('alert')).toContainText('fehlende fachliche Angaben bleiben offen');
  expect(plans).toHaveLength(1);
  expect(plans[0].mode).toBe('REAL_PROJECT');
  expect(plans[0].prompt).toContain(source);
  expect(String(plans[0].prompt).startsWith('- Generierungsmodus: REAL_PROJECT\n')).toBe(true);
  const equipment = JSON.parse(String(plans[0].prompt).split('- Dokument-Geräte: ')[1].split('\n')[0]);
  expect(Object.values(equipment.function_assignments)).toContain(value);
  expect(equipment.facts.some((fact: { name: string }) => fact.name === 'Routing')).toBe(true);
  const networks = JSON.parse(String(plans[0].prompt).split('- Kommunikationssystem-Sollwerte: ')[1]);
  for (const [id, count] of [['lin', 25], ['can_fd', 10], ['ethernet', 5]]) {
    expect(networks.find((network: { id: string }) => network.id === id)?.count).toBe(count);
  }
  const clarification = (plans[0].reference_sources as { id: string; text: string; allowed_fields: string[] }[])
    .find(item => item.id === 'wizard-network-requirements');
  expect(clarification?.allowed_fields).toEqual(['ports', 'communication']);
  expect(clarification?.text).toContain('25');
  await expect(planning.getByRole('button', { name: 'Geprüften Geräteplan übernehmen', exact: true })).toHaveCount(0);
  await expectIntakeStartReady(dialog, false);
});

test('wizard lists the complete registry and Boolean fuzzy filtering preserves selection @document-preview', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-technology-search-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Technology search');
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill('Controller: C1');
  const response = await page.request.get('/api/technologies');
  expect(response.ok()).toBe(true);
  const catalog = await response.json();
  const payload = catalog.data ?? catalog;
  const all = new Map<string, any>();
  for (const domain of payload.domains) for (const technology of domain.technologies) if (!all.has(technology.id)) all.set(technology.id, technology);
  await dialog.getByRole('button', { name: '2', exact: true }).click();
  const choices = dialog.locator('.agent-choice input[type=checkbox]');
  await expect(choices).toHaveCount(all.size);
  const shown = await choices.evaluateAll(elements => elements.map(element => (element as HTMLInputElement).value).sort());
  expect(shown).toEqual([...all.keys()].sort());
  for (const technology of all.values()) {
    if (['PLANNED', 'NOT_SUPPORTED'].includes(technology.implementation_status)) {
      await expect(dialog.locator(`.agent-choice input[value="${technology.id}"]`)).toBeDisabled();
    }
  }
  const search = dialog.getByRole('searchbox', { name: 'Technologien suchen' });
  await search.fill('profnet');
  await expect(choices).toHaveCount(1);
  await expect(dialog.locator('.agent-choice input[value="profinet"]')).toBeVisible();
  await search.fill('(Ethernet ODER CANFD) UND NICHT Generic');
  const can = dialog.locator('.agent-choice input[value="can_fd"]');
  await can.check();
  await search.fill('LIN');
  await expect(dialog.locator('.agent-choice strong').first()).toHaveText('LIN');
  await expect(can).toHaveCount(0);
  await search.fill('CANFD UND');
  await expect(dialog.getByRole('alert')).toContainText('Suchbegriff');
  await expect(choices).toHaveCount(0);
  await search.fill('');
  await expect(choices).toHaveCount(all.size);
  await expect(can).toBeChecked();
  await dialog.getByRole('button', { name: '3', exact: true }).click();
  await dialog.getByRole('button', { name: '2', exact: true }).click();
  await expect(can).toBeChecked();
});

test('questionnaire navigation remains available while automatic document review is pending @document-navigation', async ({ page }) => {
  const project = 'nis-e2e-document-navigation-' + randomUUID();
  const source = [
    'Erzeuge ein Automotive CAN-FD Netzwerk mit einem Gateway System, den ECUs Motorsteuerung und Anzeige, einem Sensor MotorTemperature und einem Aktor MotorValve.',
    'CAN-FD: 500 kbit/s arbitration, 2 Mbit/s data',
  ].join('\n');
  const requests: { source: string; source_request_id: string }[] = [];
  const starts: string[] = [];
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/agent/chat') starts.push(request.url());
  });
  let signalRequest!: () => void;
  const intakeStarted = new Promise<void>(resolve => { signalRequest = resolve; });
  let releaseIntake!: () => void;
  const negativeResponseGate = new Promise<void>(resolve => { releaseIntake = resolve; });
  await page.route('**/api/engineering/agent/document-intake', async route => {
    requests.push(route.request().postDataJSON());
    signalRequest();
    await negativeResponseGate;
    await route.fulfill({ status: 503, contentType: 'application/json',
      body: JSON.stringify({ success: false, error: 'Die lokale Dokumentauswertung ist im Test nicht verfügbar.' }) });
  });
  await page.goto(`/studio/engineering?assistant=project&project=${project}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Dokumentnavigation während Intake');
  const description = dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true });
  await description.fill(source);
  await dialog.getByRole('textbox', { name: 'Weitere Hinweise', exact: true }).fill('Manuelle Angaben bleiben getrennt von der Quellenprüfung.');
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await intakeStarted;
  const equipmentStep = dialog.getByTitle('Geräteumfang', { exact: true });
  try {
    await expect(equipmentStep).toBeEnabled();
    await equipmentStep.click();
    await expect(equipmentStep).toHaveClass(/active/);
    const gatewayCount = dialog.getByLabel('Gateways: verbindliche Anzahl', { exact: true });
    await expect(gatewayCount).toBeVisible();
    await expect(gatewayCount).toBeDisabled();
    const heldRequestSnapshot = { ...requests[0] };
    await expectIntakeStartReady(dialog, false);
    await expect(gatewayCount).toBeDisabled();
    await expect(dialog.getByRole('button', { name: 'Weiter', exact: true })).toBeEnabled();
    expect(requests).toHaveLength(1);
    expect(requests[0]).toEqual(heldRequestSnapshot);
    expect(heldRequestSnapshot.source).toContain(source);
    expect(heldRequestSnapshot.source_request_id).toBeTruthy();
    expect(starts).toEqual([]);
  } finally {
    releaseIntake();
  }
  await expect(dialog.getByTitle('Projektname', { exact: true })).toBeEnabled();
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await expect(description).toHaveValue(source);
  const error = dialog.locator('fieldset.agent-project-name-step').getByRole('alert');
  await expect(error).toContainText('Die lokale Dokumentauswertung ist im Test nicht verfügbar.');
  await expect(dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true })).toBeEnabled();
  await expect(dialog.getByRole('region', { name: 'KI-Dokumentvorschlag' })).toHaveCount(0);
  expect(requests).toHaveLength(1);
  expect(requests[0].source).toContain(source);
  expect(starts).toEqual([]);
});

test('project-name write failure keeps the source step active and blocks forward navigation @document-navigation', async ({ page }) => {
  const project = 'nis-e2e-document-navigation-name-failure-' + randomUUID();
  const source = 'Ein Controller steuert einen Aktor.';
  const failedWrites: unknown[] = [];
  const starts: string[] = [];
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/agent/chat') starts.push(request.url());
  });
  await page.route('**/api/engineering/workflow/context**', async route => {
    if (route.request().method() === 'PATCH') {
      const payload = route.request().postDataJSON();
      if (payload?.engineering_wizard_settings?.project_name === 'Nicht gespeicherter Projektname') {
        failedWrites.push(payload);
        await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: 'Name write rejected for this regression.' }) });
        return;
      }
    }
    await route.continue();
  });
  await page.goto(`/studio/engineering?assistant=project&project=${project}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await dialog.locator('#engineering-project-name').fill('Nicht gespeicherter Projektname');
  const description = dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true });
  await description.fill(source);
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expect(dialog.locator('label[for="engineering-project-name"] small[aria-live="polite"]')).toContainText('Projektname konnte nicht gespeichert werden');
  await expect(dialog.getByTitle('Projektname', { exact: true })).toHaveClass(/active/);
  await expect(dialog.getByTitle('Geräteumfang', { exact: true })).not.toHaveClass(/active/);
  await expect(description).toHaveValue(source);
  await expect(dialog.getByLabel('Gateways: verbindliche Anzahl', { exact: true })).toHaveCount(0);
  expect(failedWrites.length).toBeGreaterThan(0);
  expect(failedWrites.every((payload: any) => payload.engineering_wizard_settings?.project_name === 'Nicht gespeicherter Projektname')).toBe(true);
  expect(starts).toEqual([]);
});


test('newer questionnaire step selection wins over a pending project-name save @document-navigation', async ({ page }) => {
  const projectName = 'Navigation intent remains current';
  const descriptionText = 'Auftrag für einen verzögerten Namensspeicher.';
  let releaseNamePatch!: () => void;
  let signalNamePatchStarted!: () => void;
  const namePatchStarted = new Promise<void>(resolve => { signalNamePatchStarted = resolve; });
  const namePatchGate = new Promise<void>(resolve => { releaseNamePatch = resolve; });
  let matchingPatches = 0;

  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-step-navigation-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  const projectNameInput = dialog.locator('#engineering-project-name');
  const description = dialog.getByPlaceholder('Was soll dieses Projekt leisten?');
  await projectNameInput.fill(projectName);
  await description.fill(descriptionText);
  const projectNameStatus = dialog.locator('label[for="engineering-project-name"] small[aria-live="polite"]');
  await expect(projectNameStatus).toContainText('Projektname im Projektkontext übernommen.');

  await page.route('**/api/engineering/workflow/context**', async route => {
    const request = route.request();
    let payload: { engineering_wizard_settings?: { project_name?: string } } = {};
    try { payload = request.postDataJSON(); } catch { /* Non-JSON workflow patches pass through unchanged. */ }
    if (request.method() === 'PATCH' && payload.engineering_wizard_settings?.project_name === projectName) {
      matchingPatches += 1;
      signalNamePatchStarted();
      await namePatchGate;
    }
    await route.continue();
  });
  const namePatchResponse = page.waitForResponse(response => {
    const request = response.request();
    if (request.method() !== 'PATCH' || !response.url().includes('/api/engineering/workflow/context')) return false;
    try {
      const payload = JSON.parse(request.postData() ?? '{}') as { engineering_wizard_settings?: { project_name?: string } };
      return payload.engineering_wizard_settings?.project_name === projectName;
    } catch { return false; }
  });

  try {
    await dialog.getByRole('button', { name: '4', exact: true }).click();
    await namePatchStarted;
    await dialog.getByRole('button', { name: '1', exact: true }).click();
    await expect(description).toBeVisible();
    releaseNamePatch();
    const response = await namePatchResponse;
    expect(response.ok()).toBe(true);
    expect(response.status()).toBe(200);
    expect(matchingPatches).toBe(1);
    await description.fill('Neuere Schrittwahl bleibt aktiv.');
    await expect.poll(() => page.evaluate(async expected => {
      const projectId = new URL(location.href).searchParams.get('project');
      return new Promise<boolean>((resolve, reject) => {
        const database = indexedDB.open('networkis-wizard', 1);
        database.onerror = () => reject(database.error);
        database.onsuccess = () => {
          const db = database.result;
          const cursor = db.transaction('intake').objectStore('intake').get([projectId!, 'full']);
          cursor.onsuccess = () => {
            const state = cursor.result?.state;
            db.close();
            resolve(state?.step === 0 && state?.taskText === expected);
          };
          cursor.onerror = () => { db.close(); reject(cursor.error); };
        };
      });
    }, 'Neuere Schrittwahl bleibt aktiv.')).toBe(true);
    await page.reload();
    await expect(description).toHaveValue('Neuere Schrittwahl bleibt aktiv.');
    await expect(projectNameInput).toHaveValue(projectName);
  } finally {
    releaseNamePatch();
  }
});


test('catalog readiness does not move the equipment step under an in-flight click @document-navigation', async ({ page }) => {
  const deadline = Date.now() + 30_000;
  const waitBounded = async <T,>(promise: Promise<T>, label: string): Promise<T> => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      return await Promise.race([
        promise,
        new Promise<T>((_, reject) => {
          const remaining = deadline - Date.now();
          if (remaining <= 0) reject(new Error(`${label} exceeded the existing 30-second test boundary`));
          else timer = setTimeout(() => reject(new Error(`${label} exceeded the existing 30-second test boundary`)), remaining);
        }),
      ]);
    } finally {
      if (timer !== undefined) clearTimeout(timer);
    }
  };
  let releaseCatalog!: () => void;
  let signalCatalogResponse!: () => void;
  let signalCatalogFulfilled!: () => void;
  const catalogGate = new Promise<void>(resolve => { releaseCatalog = resolve; });
  const catalogResponseReady = new Promise<void>(resolve => { signalCatalogResponse = resolve; });
  const catalogResponseFulfilled = new Promise<void>(resolve => { signalCatalogFulfilled = resolve; });
  let catalogRequests = 0;
  let catalogStatus = 0;
  let catalogBodySha256 = '';
  let catalogBodyBytes = 0;
  let catalogRouteError: string | null = null;

  await page.addInitScript(() => {
    const observation: any = { settled: false, status: null, bytes: null, sha256: null, error: null };
    (window as any).__catalogFetchObservation = observation;
    const originalFetch = window.fetch;
    window.fetch = function (...args: Parameters<typeof window.fetch>) {
      let isCatalog = false;
      try {
        const [input, init] = args;
        const request = input instanceof Request ? input : undefined;
        const url = new URL(request?.url ?? String(input), location.href);
        const method = String(init?.method ?? request?.method ?? 'GET').toUpperCase();
        isCatalog = method === 'GET' && url.origin === location.origin && url.pathname === '/api/technologies';
      } catch {
        // Native fetch below remains responsible for input validation and rejection.
      }
      const pending = Reflect.apply(originalFetch, this, args) as ReturnType<typeof window.fetch>;
      if (isCatalog) {
        const observed = pending.then(async response => {
          const clone = response.clone();
          const status = response.status;
          const bytes = await clone.arrayBuffer();
          const hash = await crypto.subtle.digest('SHA-256', bytes);
          return { status, bytes: bytes.byteLength, sha256: Array.from(new Uint8Array(hash), value => value.toString(16).padStart(2, '0')).join('') };
        });
        let timer: ReturnType<typeof setTimeout>;
        const timeout = new Promise<never>((_, reject) => {
          timer = setTimeout(() => reject(new Error('Browser catalog body observation exceeded 30000 ms')), 30_000);
        });
        void Promise.race([observed, timeout]).then(result => {
          observation.status = result.status;
          observation.bytes = result.bytes;
          observation.sha256 = result.sha256;
        }, error => {
          observation.error = { name: error instanceof Error ? error.name : 'Error', message: String(error) };
        }).finally(() => {
          observation.settled = true;
          clearTimeout(timer);
        });
      }
      return pending;
    };
  });

  await page.route('**/api/technologies', async route => {
    if (route.request().method() !== 'GET') {
      await route.continue();
      return;
    }
    catalogRequests += 1;
    try {
      const response = await route.fetch();
      const body = await response.body();
      catalogStatus = response.status();
      catalogBodySha256 = createHash('sha256').update(body).digest('hex');
      catalogBodyBytes = body.byteLength;
      signalCatalogResponse();
      await catalogGate;
      await route.fulfill({ response });
      signalCatalogFulfilled();
    } catch (error) {
      catalogRouteError = error instanceof Error ? error.message : String(error);
      signalCatalogResponse();
      signalCatalogFulfilled();
      await route.abort().catch(() => {});
    }
  });

  try {
    await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-catalog-click-${randomUUID()}`, { waitUntil: 'domcontentloaded' });
    await waitBounded(catalogResponseReady, 'real catalog GET');
    expect(catalogRouteError).toBeNull();
    const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    const projectName = 'Katalogwechsel während Geräteklick';
    await dialog.locator('#engineering-project-name').fill(projectName);
    await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true })
      .fill('Ein kleines Projekt mit einem Raspberry Pi, drei Temperatursensoren und drei Ventilen.');
    await expect(dialog.locator('label[for="engineering-project-name"] small[aria-live="polite"]'))
      .toContainText('Projektname im Projektkontext übernommen.');
    const loading = dialog.getByText('Vollständiger Technologiekatalog wird geladen …', { exact: true });
    await expect(loading).toBeVisible();
    const equipment = dialog.getByTitle('Geräteumfang', { exact: true });
    await expect(equipment).toBeEnabled();
    const before = await equipment.boundingBox();
    expect(before).not.toBeNull();
    const point = { x: before!.x + before!.width / 2, y: before!.y + before!.height / 2 };

    await page.evaluate(() => {
      const events: Array<{ type: string; title: string | null; x: number; y: number }> = [];
      (window as any).__catalogStepEvents = events;
      for (const type of ['pointerdown', 'pointerup', 'click']) {
        document.addEventListener(type, event => {
          const target = event.target instanceof Element ? event.target.closest('button[title="Geräteumfang"]') : null;
          const pointer = event as MouseEvent;
          events.push({ type, title: target?.getAttribute('title') ?? null, x: pointer.clientX, y: pointer.clientY });
        }, true);
      }
    });

    await page.mouse.move(point.x, point.y);
    await page.mouse.down();
    releaseCatalog();
    await waitBounded(catalogResponseFulfilled, 'catalog response fulfillment');
    expect(catalogRouteError).toBeNull();
    await waitBounded(page.waitForFunction(() => (window as any).__catalogFetchObservation?.settled === true, null, { timeout: Math.max(1, deadline - Date.now()) }), 'browser catalog body observer');
    const browserCatalog = await page.evaluate(() => (window as any).__catalogFetchObservation as { settled: boolean; status: number | null; bytes: number | null; sha256: string | null; error: string | null });
    expect(browserCatalog.error).toBeNull();
    await expect(loading).toHaveCount(0);
    const after = await equipment.boundingBox();
    expect(after).not.toBeNull();
    expect(Math.abs(after!.x - before!.x)).toBeLessThanOrEqual(0.5);
    expect(Math.abs(after!.y - before!.y)).toBeLessThanOrEqual(0.5);
    const hit = await page.evaluate(({ x, y }) => {
      const element = document.elementFromPoint(x, y);
      return element instanceof Element ? element.closest('button')?.getAttribute('title') ?? null : null;
    }, point);
    expect(hit).toBe('Geräteumfang');
    await page.mouse.up();

    await expect(equipment).toHaveClass(/active/);
    const sensorCountCard = dialog.locator('.agent-basis-card').filter({ has: page.getByRole('heading', { name: 'Sensoren', exact: true }) });
  await expect(sensorCountCard).toContainText('Erkannt');
  await expect(sensorCountCard.locator('dd')).toHaveText('3');
  await expect(sensorCountCard.getByRole('spinbutton', { name: 'Sensoren: verbindliche Anzahl', exact: true })).toHaveValue('3');
    const cluster = dialog.locator('.agent-equipment-clusters');
    await expect(cluster.getByRole('listitem').filter({ hasText: /Temperatursensor/ })).toHaveCount(3);
    for (let index = 1; index <= 3; index++) {
      await expect(cluster.getByRole('listitem').filter({ hasText: `Temperatursensor${index}` })).toBeVisible();
    }
    const events = await page.evaluate(() => (window as any).__catalogStepEvents as Array<{ type: string; title: string | null; x: number; y: number }>);
    expect(events.map(event => event.type)).toEqual(['pointerdown', 'pointerup', 'click']);
    expect(events.every(event => event.title === 'Geräteumfang')).toBe(true);
    expect(events.every(event => Math.abs(event.x - point.x) <= 1 && Math.abs(event.y - point.y) <= 1)).toBe(true);
    expect(catalogRequests).toBe(1);
    expect(catalogStatus).toBe(200);
    expect(catalogBodyBytes).toBeGreaterThan(0);
    expect(catalogBodySha256).toMatch(/^[a-f0-9]{64}$/);
    expect(browserCatalog.status).toBe(catalogStatus);
    expect(browserCatalog.bytes).toBe(catalogBodyBytes);
    expect(browserCatalog.sha256).toBe(catalogBodySha256);
  } finally {
    releaseCatalog();
    if (page.isClosed() === false) await page.mouse.up().catch(() => {});
  }
});

test('S09-A keeps review navigation available during a real pending explicit analysis and START blocked @s09-primary-navigation-busy', async ({ page }) => {
  const project = `nis-e2e-s09-primary-busy-${randomUUID()}`;
  const input = `4 Zone Controller
20 Sensoren:
- Temperatur
- CO2
- Feuchtigkeit
- Präsenz

12 Aktoren:
- Ventile
- Klappen
- Lüfter

Kommunikation:
- BACnet MS/TP lokal
- BACnet/IP zum Gateway
- Ethernet Backbone

1 Building Gateway

Zyklus:
Präsenz 100 ms
Klima 1 s`;
  const counts = { sensors: 20, actuators: 12, ecus: 4, gateways: 1 };
  const startRequests: string[] = [];
  let releaseResponse!: () => void;
  const release = new Promise<void>(resolve => { releaseResponse = resolve; });
  let received = false;
  let delivered = false;
  let routeError: Error | undefined;
  let deadline = 0;
  let calls = 0;
  let armed = false;
  let allIntakePosts = 0;
  let realResponse: { status: number; bytes: number; sha256: string } | undefined;
  let responseFailure: { success: boolean; status: string; error: string } | undefined;
  let browserResponseWaitError: string | undefined;
  const isHeld = () => received && !delivered && !routeError && Date.now() < deadline;
  const requireHeld = () => expect(isHeld()).toBe(true);

  await page.addInitScript(() => {
    const probe: any = { calls: 0 };
    const originalFetch = window.fetch;
    window.fetch = function (...args: Parameters<typeof window.fetch>) {
      let targeted = false;
      try {
        const [input, init] = args;
        const request = input instanceof Request ? input : undefined;
        const url = new URL(request?.url ?? String(input), location.href);
        const method = String(init?.method ?? request?.method ?? 'GET').toUpperCase();
        targeted = url.origin === location.origin && method === 'POST'
          && url.pathname === '/api/engineering/agent/document-intake';
      } catch { /* Keep native fetch validation and errors authoritative. */ }
      const pending = Reflect.apply(originalFetch, this, args) as ReturnType<typeof window.fetch>;
      if (targeted) {
        probe.calls += 1;
        void pending.then(async response => {
          const bytes = await response.clone().arrayBuffer();
          const digest = await crypto.subtle.digest('SHA-256', bytes);
          probe.response = { status: response.status, bytes: bytes.byteLength,
            sha256: Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('') };
        }).catch(error => { probe.error = error instanceof Error ? error.name : 'Error'; });
      }
      return pending;
    };
    (window as any).__nisReviewSessionProbe = probe;
  });
  const expectedOrigin = new URL(process.env.NIS_E2E_URL!).origin;
  const browserResponsePromise = page.waitForResponse(response => {
    const request = response.request();
    const url = new URL(response.url());
    return request.method() === 'POST' && url.origin === expectedOrigin
      && url.pathname === '/api/engineering/agent/document-intake';
  }).catch(error => {
    browserResponseWaitError = error instanceof Error ? error.name : 'Error';
    return undefined;
  });
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/engineering/agent/document-intake') allIntakePosts += 1;
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/agent/chat') {
      try {
        if (request.postDataJSON()?.wizard_command?.action === 'START') startRequests.push(request.url());
      } catch { /* Record only START requests; do not retain request contents. */ }
    }
  });
  await page.route('**/api/engineering/agent/document-intake', async route => {
    const request = route.request();
    const requestUrl = new URL(request.url());
    if (!armed || request.method() !== 'POST' || requestUrl.origin !== expectedOrigin
      || requestUrl.pathname !== '/api/engineering/agent/document-intake') {
      await route.continue();
      return;
    }
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      calls += 1;
      expect(calls).toBe(1);
      expect(route.request().method()).toBe('POST');
      expect(new URL(route.request().url()).origin).toBe(expectedOrigin);
      const actual = await route.fetch({ maxRedirects: 0, timeout: 30_000 });
      const body = await actual.body();
      expect(actual.status()).toBe(200);
      const events = body.toString('utf8').split(/\r?\n/).filter(Boolean).map(line => JSON.parse(line));
      const results = events.filter(event => event.type === 'RESULT');
      expect(results).toHaveLength(1);
      expect(results[0].result).toMatchObject({ success: false, status: 'INTERNAL_ERROR' });
      const result = results[0].result;
      responseFailure = { success: result.success, status: result.status,
        error: result.error ?? result.findings?.[0]?.message ?? 'Die vollständige lokale Dokumentauswertung ist fehlgeschlagen.' };
      expect(responseFailure!.error).toBeTruthy();
      realResponse = { status: actual.status(), bytes: body.length, sha256: createHash('sha256').update(body).digest('hex') };
      received = true;
      deadline = Date.now() + 12_000;
      await Promise.race([release, new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error('Held real document-intake POST exceeded 12000 ms')), 12_000);
      })]);
      await route.fulfill({ response: actual });
      delivered = true;
    } catch (error) {
      routeError = new Error(error instanceof Error ? error.name : 'Review session transport failure');
      await route.abort('failed').catch(() => undefined);
    } finally {
      if (timer) clearTimeout(timer);
    }
  });

  try {
    await page.goto(`/studio/engineering?assistant=project&project=${project}`);
    const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    await dialog.getByTitle('Projektname', { exact: true }).click();
    await dialog.locator('#engineering-project-name').fill('Inventar S09-A');
    await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill(input);
    await expect.poll(async () => {
      const saved = await page.request.get('/api/engineering/agent/wizard-intake?mode=full', { headers: { 'X-Project-ID': project } });
      if (!saved.ok()) return false;
      const state = (await saved.json()).data?.state;
      return state?.taskText === input;
    }, { timeout: 15000, message: 'Initial project source is saved before arming the analysis hold' }).toBe(true);
    expect(allIntakePosts).toBe(0);
    armed = true;
    await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
    await expect.poll(() => received || Boolean(routeError), { timeout: 12000, message: 'The real explicit document-intake response is held' }).toBe(true);
    if (routeError) throw routeError;
    requireHeld();
    await dialog.getByTitle('Geräteumfang', { exact: true }).click();

    const labels = { sensors: 'Sensoren', actuators: 'Aktoren', ecus: 'Controller', gateways: 'Gateways' };
    for (const [key, count] of Object.entries(counts))
      await expect(dialog.getByLabel(`${labels[key as keyof typeof labels]}: verbindliche Anzahl`, { exact: true })).toHaveValue(String(count));
    await expect(dialog.getByTitle('Geräteumfang', { exact: true })).toHaveClass(/active/);
    await expect(dialog.getByRole('group', { name: 'Geräteumfang prüfen', exact: true })).toBeVisible();

    await expect.poll(() => received || Boolean(routeError), { message: 'The real explicit document-intake POST arrives or reports failure' }).toBe(true);
    if (routeError) throw routeError;
    requireHeld();
    await expect(dialog.getByRole('status').filter({ hasText: 'Lokale KI startet' })).toBeVisible();
    requireHeld();
    expect(realResponse).toBeDefined();
    expect(realResponse!.status).toBe(200);
    expect(realResponse!.bytes).toBeGreaterThan(0);
    expect(realResponse!.sha256).toMatch(/^[a-f0-9]{64}$/);
    expect(calls).toBe(1);
    expect(allIntakePosts).toBe(1);
    expect(startRequests).toHaveLength(0);

    const next = dialog.locator('.eng-agent-questionnaire-head').getByRole('button');
    await expect(next).toHaveText('Weiter');
    requireHeld();
    expect(await next.isEnabled()).toBe(true);
    requireHeld();
    await expectIntakeStartReady(dialog, false);
    requireHeld();
    expect(startRequests).toHaveLength(0);
  } finally {
    releaseResponse();
  }

  await expect.poll(() => delivered || Boolean(routeError), { message: 'The unchanged real document-intake response is released' }).toBe(true);
  if (routeError) throw routeError;
  expect(calls).toBe(1);
  expect(allIntakePosts).toBe(1);
  expect(realResponse).toBeDefined();
  const browserResponse = await browserResponsePromise;
  expect(browserResponseWaitError).toBeUndefined();
  expect(browserResponse).toBeDefined();
  expect(browserResponse!.status()).toBe(realResponse!.status);
  expect(responseFailure).toMatchObject({ success: false, status: 'INTERNAL_ERROR' });
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await expect(dialog.getByRole('alert').filter({ hasText: responseFailure!.error })).toBeVisible();
  await expect(dialog.getByRole('status').filter({ hasText: 'Lokale KI startet' })).toHaveCount(0);
  await expectIntakeStartReady(dialog, false);
  await expect.poll(async () => await page.evaluate(() => {
    const probe = (window as any).__nisReviewSessionProbe;
    return probe.response ?? (probe.error ? { error: probe.error } : null);
  }), { timeout: 30_000, message: 'Browser clone either completes or is aborted by the normal app error path' }).not.toBeNull();
  const browserFacts = await page.evaluate(() => (window as any).__nisReviewSessionProbe);
  expect(browserFacts.calls).toBe(1);
  if (browserFacts.error) {
    expect(browserFacts.error).toBe('AbortError');
    expect(browserFacts.response).toBeUndefined();
  } else {
    expect(browserFacts.response).toEqual(realResponse);
  }
  expect(delivered).toBe(true);
  expect(startRequests).toHaveLength(0);
});
test('source planning timer respects task focus after accepted source findings @document-focus @source-plan', async ({ page }) => {
  // Controlled read-only interpretation and a failed planner request; no native/model-write claim.
  await page.clock.install({ time: new Date('2026-11-27T00:00:00Z') });
  const source = '# Quellenanforderungen\n2 Controller\n2 Sensoren\n2 Aktoren\n1 Gateway\nMotorregelung\nKarosseriesteuerung';
  const facts = [
    ['2 Controller','INSTANCE','CONTROLLER',2], ['2 Sensoren','INSTANCE','SENSOR',2],
    ['2 Aktoren','INSTANCE','ACTUATOR',2], ['1 Gateway','INSTANCE','GATEWAY',1],
    ['Motorregelung','FUNCTION','OTHER',null], ['Karosseriesteuerung','FUNCTION','OTHER',null],
  ].map(([name,kind,role,quantity]) => ({name,kind,role,quantity,source_quote:name,source_context:[]}));
  let analyses = 0;
  const plans: { mode: string; prompt: string }[] = [];
  await page.route('**/api/engineering/agent/document-intake', async route => {
    analyses++;
    const request = route.request().postDataJSON();
    await route.fulfill({ json: { success: true, data: { status: 'REVIEW_REQUIRED', source_complete: true,
      canonical_writes: false, source_name: request.source_name,
      source_sha256: createHash('sha256').update(request.source).digest('hex'),
      source_request_id: request.source_request_id, source_chars: Array.from(request.source).length,
      model: 'contract-fixture', interpretation: { summary: 'Geprüfte Mengen und Funktionen',
        components: facts, technologies: [], proposed_task: 'Originalquelle verwenden.',
        assumptions: [], open_questions: [] } } } });
  });
  await page.route('**/api/engineering/agent/document-reference-design', async route => {
    const request = route.request().postDataJSON();
    plans.push({ mode: request.mode, prompt: request.prompt });
    await route.fulfill({ status: 422, contentType: 'application/json',
      body: JSON.stringify({ success: false, error: 'Kontrollierte Quellenplanung bleibt ungeklärt.' }) });
  });
  await page.goto('/studio/engineering?assistant=project&project=nis-e2e-source-plan-focus-' + randomUUID());
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await expect(dialog).toBeVisible();
  const projectName = dialog.locator('#engineering-project-name');
  await expect(projectName).toBeVisible();
  await expect(projectName).toBeEnabled();
  const workbench = page.locator('.engineering-workspace');
  await expect(workbench).toBeVisible();
  await expect(workbench.locator('.empty-result, .eng-table-scroll')).toBeVisible();
  await expect(page.getByText('Engineering-API nicht erreichbar', { exact: true })).toHaveCount(0);
  // Let the real app finish loading first, then pause close to the browser's current clock.
  const pauseAt = await page.evaluate(() => Date.now() + 1_000);
  await page.clock.pauseAt(pauseAt);
  await projectName.fill('Quellenplan Fokusprüfung');
  const description = dialog.getByLabel('Projektbeschreibung', { exact: true });
  const notes = dialog.getByLabel('Weitere Hinweise', { exact: true });
  await description.fill(source);
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await dialog.getByRole('button', { name: '4', exact: true }).click();
  await expect(dialog.getByTitle('Geräteumfang', { exact: true })).toHaveClass(/active/);
  await expect(dialog.getByRole('group', { name: 'Geräteumfang prüfen', exact: true })).toBeVisible();
  await page.clock.runFor(700);
  await expect(dialog.getByText('Geprüfte Mengen und Funktionen', { exact: true })).toBeVisible();
  expect(analyses).toBe(1);
  await dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true }).click();
  const mismatch = dialog.getByRole('button', { name: 'Custom / Proprietary bewusst beibehalten', exact: true });
  if (await mismatch.count()) await mismatch.click();
  const sourcePlan = dialog.getByRole('region', { name: 'Geräteplan aus Originalquelle', exact: true });
  await expect(sourcePlan).toBeVisible();
  await dialog.getByRole('button', { name: '1', exact: true }).click();
  await description.focus();
  await expect(description).toBeFocused();
  await expect(description).toHaveValue(source);
  await page.clock.runFor(1000);
  expect(plans).toHaveLength(0);

  await notes.focus();
  await expect(notes).toBeFocused();
  await expect(description).not.toBeFocused();
  await page.clock.runFor(699);
  expect(plans).toHaveLength(0);
  await description.focus();
  await expect(description).toBeFocused();
  await page.clock.runFor(1000);
  expect(plans).toHaveLength(0);

  await notes.focus();
  await expect(notes).toBeFocused();
  await expect(description).not.toBeFocused();
  await page.clock.runFor(699);
  expect(plans).toHaveLength(0);
  await page.clock.runFor(1);
  expect(plans).toHaveLength(0);
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await sourcePlan.getByRole('button', { name: 'Geräteplan aus Quelle erstellen', exact: true }).click();
  await expect.poll(() => plans.length).toBe(1);
  expect(plans[0].mode).toBe('REAL_PROJECT');
  expect(plans[0].prompt).toContain(source);
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expect(sourcePlan.getByRole('alert')).toContainText('Kontrollierte Quellenplanung bleibt ungeklärt.');
  await expectIntakeStartReady(dialog, false);
  expect(plans).toHaveLength(1);
});
