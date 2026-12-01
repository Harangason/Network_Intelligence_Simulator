import { test, expect } from 'playwright/test';
import { execFileSync } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

test('unfinished wizard resumes from gallery and a clean browser after app restart @wizard-persistence', async ({ page, browser }) => {
  const name = 'Gesicherter Wizard ' + randomUUID().slice(0, 8);
  const original = 'Controller: Regelung; Sensor: Temperatur1; Sensor: Temperatur2; Aktor: Ventil1; Aktor: Ventil2';
  await page.goto('/projects');
  await page.getByRole('button', { name: /Neues Projekt/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  await expect(dialog).toBeVisible();
  const project = new URL(page.url()).searchParams.get('project')!;
  expect(project).toBeTruthy();
  await dialog.locator('#engineering-project-name').fill(name);
  await dialog.getByLabel('Projektbeschreibung', { exact: true }).fill(original);
  await dialog.getByLabel('Weitere Hinweise', { exact: true }).fill('Originaler Bedienweg; keine Ersatzmodelle.');
  await dialog.getByTitle('Netzarchitektur', { exact: true }).click();
  await expect(dialog.getByTitle('Netzarchitektur', { exact: true })).toHaveClass(/active/);
  await expect(dialog.getByText('Entwurf im Projekt gesichert.', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Wizard schließen', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await page.goto('/projects');
  const card = page.getByRole('link').filter({ hasText: name });
  await expect(card).toContainText('Wizard fortsetzen · Schritt 3');
  await card.click();
  await expect(dialog.getByTitle('Netzarchitektur', { exact: true })).toHaveClass(/active/);
  await dialog.getByRole('button', { name: 'Wizard schließen', exact: true }).click();

  // Only the canonical disposable application may be restarted by this case.
  const container = process.env.NIS_E2E_APP_CONTAINER!;
  expect(container).toMatch(/^nis-e2e-app-[a-f0-9]+$/);
  const docker = process.env.NIS_TEST_DOCKER || 'docker';
  expect(execFileSync(docker, ['inspect', container, '--format', '{{index .Config.Labels "networkis.test"}}'], { encoding: 'utf8' }).trim()).toBe('disposable');
  execFileSync(docker, ['restart', container], { timeout: 60_000 });
  await expect.poll(async () => {
    try { return (await page.request.get('/api/ready', { timeout: 2000 })).ok(); } catch { return false; }
  }, { timeout: 120_000 }).toBe(true);
  const context = await browser.newContext({ baseURL: process.env.NIS_E2E_URL });
  try {
    const fresh = await context.newPage();
    const analysisRequests: string[] = [];
    fresh.on('request', request => {
      const pathname = new URL(request.url()).pathname;
      if (request.method() === 'POST' && (
        pathname === '/api/engineering/agent/document-intake' ||
        pathname === '/api/engineering/agent/document-reference-design' ||
        pathname === '/api/engineering/agent/document-reference-design/accept' ||
        pathname === '/api/agent/chat'
      )) analysisRequests.push(request.url());
    });
    // A plain bookmark must resume too, without sessionStorage/IndexedDB/query hints.
    await fresh.goto(`/studio/engineering?project=${encodeURIComponent(project)}`);
    const restored = fresh.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    await expect(restored.getByTitle('Netzarchitektur', { exact: true })).toHaveClass(/active/);
    await expect(restored.getByText(/Es wurde keine neue Auswertung gestartet/)).toBeVisible();
    await restored.getByTitle('Projektname', { exact: true }).click();
    await expect(restored.getByLabel('Projektbeschreibung', { exact: true })).toHaveValue(original);
    await expect(restored.getByLabel('Weitere Hinweise', { exact: true })).toHaveValue('Originaler Bedienweg; keine Ersatzmodelle.');
    await expect(restored.locator('#engineering-project-name')).toHaveValue(name);
    await expect(restored.getByText('Entwurf im Projekt gesichert.', { exact: true })).toBeVisible();
    expect(analysisRequests).toEqual([]);
    const workflow = await fresh.request.get('/api/engineering/workflow?view=summary', { headers: { 'X-Project-ID': project } });
    const saved = await workflow.json();
    expect(saved.context.wizard_request).toBeUndefined();
    expect(saved.artifact_checks.engineering_model.counts.hardware_nodes).toBe(0);
    await restored.getByRole('button', { name: 'Wizard schließen', exact: true }).click();

    // Editing and optional counts never start analysis, including after blur.
    // No analysis response or model output is mocked.
    const nativeName = 'Gesicherter Quellen-Wizard ' + randomUUID().slice(0, 8);
    const nativeSourcePath = new URL('./fixtures/document-intake-vehicle.txt', import.meta.url);
    const nativeSource = readFileSync(fileURLToPath(nativeSourcePath), 'utf8');
    const nativeSourceRawSha256 = createHash('sha256').update(nativeSource, 'utf8').digest('hex');
    const nativeSourceInput = nativeSource.replace(/\r\n?/g, '\n');
    const nativeSourceSha256 = createHash('sha256').update(nativeSourceInput, 'utf8').digest('hex');
    expect(nativeSourceRawSha256).toBe('86865975c689643d9b07ea73e21d68fa6f4a3a8770402ffb537dba2d7ecdf4d7');
    type ProtectedPost = { kind: string; path: string; action?: string };
    const classifyProtectedPost = (request: import('playwright').Request): ProtectedPost | undefined => {
      if (request.method() !== 'POST') return undefined;
      const path = new URL(request.url()).pathname;
      if (path === '/api/engineering/agent/document-intake') return { kind: 'document-intake', path };
      if (path === '/api/engineering/agent/document-reference-design'
        || path === '/api/engineering/agent/document-reference-design/accept') return { kind: 'reference-planning', path };
      if (path === '/api/engineering/agent/project-draft/workflow-request') return { kind: 'workflow-request', path };
      if (/^\/api\/engineering\/agent\/proposals\/[^/]+\/(?:apply|approve-apply)$/.test(path)) return { kind: 'proposal-apply', path };
      if (path === '/api/agent/chat') {
        let action: string | undefined;
        try { action = request.postDataJSON()?.wizard_command?.action; } catch { /* Still monitor the chat endpoint. */ }
        return { kind: action === 'START' ? 'wizard-start' : 'agent-chat', path, action };
      }
      return undefined;
    };
    const attachProtectedPostMonitor = async (targetPage: import('playwright').Page, events: ProtectedPost[]) =>
      targetPage.route('**/api/**', async route => {
        const event = classifyProtectedPost(route.request());
        if (!event) { await route.continue(); return; }
        events.push(event);
        // Any unexpected model/planning/START/Apply request is captured, then
        // aborted so the test cannot invoke a real operation unnoticed.
        await route.abort('connectionreset');
      });
    const hashText = (value: string) => createHash('sha256').update(value, 'utf8').digest('hex');
    const readServerDraft = async (targetPage: import('playwright').Page) => {
      const response = await targetPage.request.get('/api/engineering/agent/wizard-intake?mode=full', {
        headers: { 'X-Project-ID': nativeProject },
      });
      if (!response.ok()) return { status: response.status(), success: false, projectName: '', sourceSha256: '', step: -1, error: 'http-error' };
      const result = await response.json();
      const state = result.data?.state;
      return { status: response.status(), success: result.success, projectName: state?.projectName ?? '',
        sourceSha256: typeof state?.taskText === 'string' ? hashText(state.taskText) : '',
        step: state?.step ?? -1, error: state?.documentIntakeError ?? '',
        sensors: state?.equipmentEdits?.values?.sensors ?? '',
        networks: state?.communicationSystemEdits?.values ?? {} };
    };

    await fresh.goto('/projects');
    await fresh.getByRole('button', { name: /Neues Projekt/ }).click();
    const nativeDialog = fresh.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    await expect(nativeDialog).toBeVisible();
    const nativeProject = new URL(fresh.url()).searchParams.get('project')!;
    expect(nativeProject).toBeTruthy();
    await nativeDialog.locator('#engineering-project-name').fill(nativeName);
    const initialEvents: ProtectedPost[] = [];
    await attachProtectedPostMonitor(fresh, initialEvents);
    const basis = nativeDialog.getByRole('region', { name: 'Basisangaben', exact: true });
    await basis.getByRole('spinbutton', { name: 'Sensoren: Basisanzahl', exact: true }).fill('101');
    const description = nativeDialog.getByLabel('Projektbeschreibung', { exact: true });
    await description.focus();
    await description.fill(nativeSourceInput);
    await expect(description).toBeFocused();
    await expect(basis.getByRole('spinbutton', { name: 'Sensoren: Basisanzahl', exact: true })).toHaveValue('101');
    await nativeDialog.getByRole('button', { name: '2', exact: true }).click();
    const basisNetworkRow = nativeDialog.getByRole('region', { name: 'Kommunikationsmengen', exact: true }).getByRole('table', { name: 'Kommunikationssysteme festlegen', exact: true }).locator('tr[data-communication-system-id=\"lin\"], tr[data-communication-system-id=\"detected:lin\"]');
    const basisNetworkId = await basisNetworkRow.getAttribute('data-communication-system-id');
    expect(['lin', 'detected:lin']).toContain(basisNetworkId);
    await basisNetworkRow.getByRole('spinbutton').fill('4');
    await nativeDialog.getByTitle('Projektname', { exact: true }).click();
    await nativeDialog.getByLabel('Weitere Hinweise', { exact: true }).fill('Basisangaben bleiben ausdrückliche Nutzerangaben.');
    await fresh.waitForTimeout(1100);
    expect(initialEvents).toEqual([]);
    await expect(nativeDialog.locator('label[for="engineering-project-name"] small[aria-live="polite"]'))
      .toContainText('Projektname im Projektkontext übernommen.');
    await expect(nativeDialog.getByText('Entwurf im Projekt gesichert.', { exact: true })).toBeVisible();
    expect(initialEvents).toEqual([]);
    await expect.poll(() => readServerDraft(fresh)).toEqual({
      status: 200, success: true, projectName: nativeName, sourceSha256: nativeSourceSha256, step: 0, error: '',
      sensors: '101', networks: { [basisNetworkId!]: '4' },
    });
    // Normal blur and autosave above must remain passive until confirmation.
    await fresh.close();

    const galleryEvents: ProtectedPost[] = [];
    const galleryPage = await context.newPage();
    await attachProtectedPostMonitor(galleryPage, galleryEvents);
    await galleryPage.goto('/projects');
    const nativeCard = galleryPage.getByRole('link').filter({ hasText: nativeName });
    await expect(nativeCard).toContainText('Wizard fortsetzen');
    await nativeCard.click();
    const galleryDialog = galleryPage.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    await expect(galleryDialog.getByText(/Gespeicherten Wizard wiederhergestellt\. Es wurde keine neue Auswertung gestartet\./)).toBeVisible();
    await expect(galleryDialog.getByText('Entwurf im Projekt gesichert.', { exact: true })).toBeVisible();
    const galleryDescription = galleryDialog.getByLabel('Projektbeschreibung', { exact: true });
    await expect(galleryDescription).toBeVisible();
    await expect(galleryDialog.locator('#engineering-project-name')).toHaveValue(nativeName);
    expect(hashText(await galleryDescription.inputValue())).toBe(nativeSourceSha256);
    await expect(galleryDialog.getByRole('spinbutton', { name: 'Sensoren: Basisanzahl', exact: true })).toHaveValue('101');
    await galleryDialog.getByRole('button', { name: '2', exact: true }).click();
      await expect(galleryDialog.getByRole('region', { name: 'Kommunikationsmengen', exact: true }).locator(`tr[data-communication-system-id="lin"]`).getByRole('spinbutton')).toHaveValue('4');
    await galleryDialog.getByTitle('Netzarchitektur', { exact: true }).click();
    await expect(galleryDialog.getByTitle('Netzarchitektur', { exact: true })).toHaveClass(/active/);
    await galleryPage.waitForTimeout(1000);
    expect(galleryEvents).toEqual([]);
    const galleryWorkflowResponse = await galleryPage.request.get('/api/engineering/workflow?view=summary', {
      headers: { 'X-Project-ID': nativeProject },
    });
    expect(galleryWorkflowResponse.ok()).toBe(true);
    const galleryWorkflow = await galleryWorkflowResponse.json();
    expect(galleryWorkflow.context.wizard_request).toBeUndefined();
    expect(galleryWorkflow.artifact_checks.engineering_model.counts.hardware_nodes).toBe(0);
    await galleryDialog.getByRole('button', { name: 'Wizard schließen', exact: true }).click();

    const nativePlainContext = await browser.newContext({ baseURL: process.env.NIS_E2E_URL });
    try {
      const nativePlainPage = await nativePlainContext.newPage();
      const plainRestoreEvents: ProtectedPost[] = [];
      await attachProtectedPostMonitor(nativePlainPage, plainRestoreEvents);
      // A separate browser context reaches the saved state only through the
      // normal project link; it has no gallery tab/session state.
      await nativePlainPage.goto(`/studio/engineering?project=${encodeURIComponent(nativeProject)}`);
      const plainDialog = nativePlainPage.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
      await expect(plainDialog.getByTitle('Netzarchitektur', { exact: true })).toHaveClass(/active/);
      await expect(plainDialog.getByText(/Gespeicherten Wizard wiederhergestellt\. Es wurde keine neue Auswertung gestartet\./)).toBeVisible();
      await expect(plainDialog.getByText('Entwurf im Projekt gesichert.', { exact: true })).toBeVisible();
      await plainDialog.getByTitle('Projektname', { exact: true }).click();
      await expect(plainDialog.getByTitle('Projektname', { exact: true })).toHaveClass(/active/);
      const plainDescription = plainDialog.getByLabel('Projektbeschreibung', { exact: true });
      await expect(plainDescription).toBeVisible();
      await expect(plainDialog.locator('#engineering-project-name')).toHaveValue(nativeName);
      expect(hashText(await plainDescription.inputValue())).toBe(nativeSourceSha256);
      await expect(plainDialog.getByRole('spinbutton', { name: 'Sensoren: Basisanzahl', exact: true })).toHaveValue('101');
      await plainDialog.getByRole('button', { name: '2', exact: true }).click();
      await expect(plainDialog.getByRole('region', { name: 'Kommunikationsmengen', exact: true }).locator(`tr[data-communication-system-id="lin"]`).getByRole('spinbutton')).toHaveValue('4');
      await plainDialog.getByTitle('Netzarchitektur', { exact: true }).click();
      await expect(plainDialog.getByTitle('Netzarchitektur', { exact: true })).toHaveClass(/active/);
      await nativePlainPage.waitForTimeout(1000);
      expect(plainRestoreEvents).toEqual([]);
      const plainWorkflowResponse = await nativePlainPage.request.get('/api/engineering/workflow?view=summary', {
        headers: { 'X-Project-ID': nativeProject },
      });
      expect(plainWorkflowResponse.ok()).toBe(true);
      const plainWorkflow = await plainWorkflowResponse.json();
      expect(plainWorkflow.context.wizard_request).toBeUndefined();
      expect(plainWorkflow.artifact_checks.engineering_model.counts.hardware_nodes).toBe(0);
      await plainDialog.getByRole('button', { name: 'Wizard schließen', exact: true }).click();
    } finally { await nativePlainContext.close(); }
  } finally { await context.close(); }
});
