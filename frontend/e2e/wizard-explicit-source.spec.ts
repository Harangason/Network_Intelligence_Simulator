import { test, expect } from 'playwright/test';
import { createHash, randomUUID } from 'node:crypto';

test('source editing and blur are passive until explicit analysis @wizard-explicit-source', async ({page}) => {
  const calls: string[] = [];
  await page.route('**/api/engineering/agent/document-intake', async route => { calls.push(route.request().url()); await route.abort('connectionreset'); });
  await page.route('**/api/engineering/agent/document-reference-design', async route => { calls.push(route.request().url()); await route.abort('connectionreset'); });
  await page.goto(`/studio/engineering?assistant=project&project=nis-explicit-${randomUUID()}`);
  const dialog=page.getByRole('dialog',{name:'Engineering-Auftrag erstellen'});
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill('Funktion: Messung\nDie Quelle beschreibt eine vollständige Messanlage.');
  await dialog.getByRole('textbox', { name: 'Weitere Hinweise', exact: true }).focus();
  await page.waitForTimeout(1000); expect(calls).toEqual([]);
  await dialog.getByRole('button',{name:'Quelle übernehmen und analysieren',exact:true}).click();
  await expect.poll(()=>calls.length).toBe(1);
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill('Funktion: Messung\nDie geänderte Quelle bleibt vollständig.');
  await dialog.getByRole('textbox', { name: 'Weitere Hinweise', exact: true }).focus();
  await page.waitForTimeout(1000); expect(calls).toHaveLength(1);
});

test('binary selection makes no extraction request before explicit read @wizard-explicit-source', async ({page}) => {
  let extractions=0;
  await page.route('**/api/engineering/agent/attachments/wizard-source', async route => { extractions++; await route.abort('connectionreset'); });
  await page.goto(`/studio/engineering?assistant=project&project=nis-explicit-file-${randomUUID()}`);
  const dialog=page.getByRole('dialog',{name:'Engineering-Auftrag erstellen'});
  await dialog.locator('fieldset.agent-project-name-step input[type=file]').setInputFiles({name:'sample.png',mimeType:'image/png',buffer:Buffer.from([137,80,78,71])});
  await page.waitForTimeout(1000);expect(extractions).toBe(0);
  await expect(dialog.getByText(/Dateiauswahl noch nicht eingelesen und nicht gespeichert/)).toBeVisible();
  await dialog.getByRole('button',{name:'Wizard schließen',exact:true}).click();
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('alert').filter({hasText:'Ausgewählte Dateien zuerst einlesen'}).first()).toBeVisible();
  await dialog.getByRole('button',{name:'Ausgewählte Dateien einlesen',exact:true}).click();
  await expect.poll(()=>extractions).toBe(1);
});

test('a saved source review can be explicitly replaced without changing source @wizard-explicit-source', async ({ page }) => {
  // UI contract with controlled replies; no native inference or simulation proof.
  const source = '1 Controller C1\nAnforderungen:\nDas System muss die Temperatur überwachen.';
  const requests: { source: string; source_request_id: string }[] = [];
  await page.route('**/api/engineering/agent/document-intake', async route => {
    const request = route.request().postDataJSON();
    requests.push(request);
    await route.fulfill({ json: { success: true, data: {
      status: 'REVIEW_REQUIRED', source_complete: true, canonical_writes: false,
      source_name: request.source_name, source_request_id: request.source_request_id,
      source_sha256: createHash('sha256').update(request.source).digest('hex'),
      source_chars: Array.from(request.source).length, model: 'controlled-ui-fixture', provider: 'local_ollama',
      interpretation: { summary: `Quellenprüfung ${requests.length}`, proposed_task: 'Quelle unverändert prüfen.',
        components: [
          { name: 'Controller C1', kind: 'INSTANCE', role: 'CONTROLLER', quantity: 1,
            source_quote: '1 Controller C1', source_context: [] },
          { name: 'Temperatur überwachen', kind: 'REQUIREMENT', role: 'OTHER', quantity: null,
            source_quote: 'Das System muss die Temperatur überwachen.', source_context: ['Anforderungen:'] },
        ], technologies: [], assumptions: [], open_questions: [] },
    } } });
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-explicit-rereview-${randomUUID()}`);
  const dialog = page.getByRole('dialog', { name: 'Engineering-Auftrag erstellen' });
  const description = dialog.getByPlaceholder('Was soll dieses Projekt leisten?');
  await description.fill(source);
  await dialog.getByRole('button', { name: 'Quelle übernehmen und analysieren', exact: true }).click();
  await expect(dialog.getByText('Quellenprüfung 1', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true }).click();
  await expect(dialog.getByRole('region', { name: 'KI-Dokumentvorschlag' })).toHaveCount(0);
  await description.focus();
  await dialog.getByRole('textbox', { name: 'Weitere Hinweise', exact: true }).focus();
  await page.waitForTimeout(1000);
  expect(requests).toHaveLength(1);
  const retry = dialog.getByRole('button', { name: 'Dokument erneut prüfen', exact: true });
  await expect(retry).toBeEnabled();
  await retry.click();
  await expect(dialog.getByText('Quellenprüfung 2', { exact: true })).toBeVisible();
  expect(requests).toHaveLength(2);
  expect(requests[1].source).toBe(requests[0].source);
  expect(requests[1].source_request_id).not.toBe(requests[0].source_request_id);
  await expect(description).toHaveValue(source);
  await expect(dialog.getByRole('region', { name: 'KI-Dokumentvorschlag' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Geprüfte Dokumentangaben übernehmen', exact: true })).toBeVisible();
  await page.waitForTimeout(1000);
  expect(requests).toHaveLength(2);
});
