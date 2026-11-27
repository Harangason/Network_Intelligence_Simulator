import { test, expect } from 'playwright/test';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';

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
      if (request.method() !== 'GET' && /\/api\/(?:engineering\/)?agent\/(document-intake|reference-design|chat)(?:\/|$)/.test(new URL(request.url()).pathname))
        analysisRequests.push(request.url());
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
  } finally { await context.close(); }
});
