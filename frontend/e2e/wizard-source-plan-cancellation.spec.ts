import { expect, test } from 'playwright/test';
import { createHash, randomUUID } from 'node:crypto';

test('original-source planning is cancellable on its initiating wizard step @document-cancellation', async ({ page }) => {
  // Controlled provider transport only; no native generation or model-write claim.
  await page.clock.install({ time: new Date('2026-11-29T00:00:00Z') });
  const source = '# Systemanforderung\n2 Controller\n2 Sensoren\n2 Aktoren\n1 Gateway\nRegelfunktion\nÜberwachungsfunktion';
  const facts = [
    ['2 Controller', 'INSTANCE', 'CONTROLLER', 2], ['2 Sensoren', 'INSTANCE', 'SENSOR', 2],
    ['2 Aktoren', 'INSTANCE', 'ACTUATOR', 2], ['1 Gateway', 'INSTANCE', 'GATEWAY', 1],
    ['Regelfunktion', 'FUNCTION', 'OTHER', null], ['Überwachungsfunktion', 'FUNCTION', 'OTHER', null],
  ].map(([name, kind, role, quantity]) => ({ name, kind, role, quantity, source_quote: name, source_context: [] }));
  let plans = 0;
  let starts = 0;
  let releasePlanner!: () => void;
  const holdPlanner = new Promise<void>(resolve => { releasePlanner = resolve; });
  page.on('request', request => {
    if (request.method() === 'POST' && /\/api\/agent\/chat(?:\?|$)/.test(request.url())) starts++;
  });
  await page.route('**/api/engineering/agent/document-intake', async route => {
    const request = route.request().postDataJSON();
    await route.fulfill({ json: { success: true, data: { status: 'REVIEW_REQUIRED', source_complete: true,
      canonical_writes: false, source_name: request.source_name,
      source_sha256: createHash('sha256').update(request.source).digest('hex'),
      source_request_id: request.source_request_id, source_chars: Array.from(request.source).length,
      model: 'contract-fixture', interpretation: { summary: 'Geprüfte neutrale Mengen und Funktionen',
        components: facts, technologies: [], proposed_task: 'Originalquelle verwenden.',
        assumptions: [], open_questions: [] } } } });
  });
  await page.route('**/api/engineering/agent/document-reference-design', async route => {
    plans++;
    expect(route.request().postDataJSON().mode).toBe('REAL_PROJECT');
    await holdPlanner;
    if (route.request().failure()) return;
    await route.fulfill({ status: 422, contentType: 'application/json',
      body: JSON.stringify({ success: false, error: 'Kontrollierter Transport wurde freigegeben.' }) });
  });
  try {
    await page.goto('/studio/engineering?assistant=project&project=nis-e2e-source-cancel-' + randomUUID());
    const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
    const projectName = dialog.locator('#engineering-project-name');
    await expect(projectName).toBeEnabled();
    await expect(page.locator('.engineering-workspace')).toBeVisible();
    await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1_000));
    await projectName.fill('Allgemeine Quellenplanung mit Abbruch');
    const description = dialog.getByLabel('Projektbeschreibung', { exact: true });
    await description.fill(source);
    await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
    await dialog.getByRole('button', { name: '4', exact: true }).click();
    await page.clock.runFor(700);
    await expect(dialog.getByText('Geprüfte neutrale Mengen und Funktionen', { exact: true })).toBeVisible();
    await dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true }).click();
    const mismatch = dialog.getByRole('button', { name: 'Custom / Proprietary bewusst beibehalten', exact: true });
    if (await mismatch.count()) await mismatch.click();
    await dialog.getByRole('button', { name: '1', exact: true }).click();
    await dialog.getByLabel('Weitere Hinweise', { exact: true }).focus();
    await page.clock.runFor(700);
    expect(plans).toBe(0);
    await dialog.getByRole('button', { name: 'Geräteplan aus Quelle erstellen', exact: true }).click();
    await expect.poll(() => plans).toBe(1);
    await expect(dialog.getByRole('button', { name: '1', exact: true })).toHaveClass(/active/);
    const optional = dialog.getByRole('region', { name: 'Ergänzungen zur Quelle', exact: true });
    await expect(optional.getByRole('checkbox')).not.toBeChecked();
    const cancel = optional.getByRole('button', { name: 'Abbrechen', exact: true });
    await expect(cancel).toBeVisible();
    await expect(cancel).toBeEnabled();
    const aborted = page.waitForEvent('requestfailed', {
      predicate: request => request.method() === 'POST' && /\/document-reference-design$/.test(request.url()),
      timeout: 10_000,
    });
    await cancel.click();
    await aborted;
    await expect(optional.getByRole('alert')).toContainText('Referenzprüfung abgebrochen.');
    await expect(description).toHaveValue(source);
    await page.clock.runFor(2_000);
    expect(plans).toBe(1);
    expect(starts).toBe(0);
  } finally {
    releasePlanner();
  }
});
