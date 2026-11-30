import { test, expect } from 'playwright/test';
import { randomUUID } from 'node:crypto';

test('source editing and blur are passive until explicit analysis @wizard-explicit-source', async ({page}) => {
  const calls: string[] = [];
  await page.route('**/api/engineering/agent/document-intake', async route => { calls.push(route.request().url()); await route.abort('connectionreset'); });
  await page.route('**/api/engineering/agent/document-reference-design', async route => { calls.push(route.request().url()); await route.abort('connectionreset'); });
  await page.goto(`/studio/engineering?assistant=project&project=nis-explicit-${randomUUID()}`);
  const dialog=page.getByRole('dialog',{name:'Engineering-Auftrag erstellen'});
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill('Funktion: Messung\nDie Quelle beschreibt eine vollständige Messanlage.');
  await dialog.getByPlaceholder('Optional: besondere Protokolle, Safety, Timing oder Herstellerlogik ...').focus();
  await page.waitForTimeout(1000); expect(calls).toEqual([]);
  await dialog.getByRole('button',{name:'Quelle übernehmen und analysieren',exact:true}).click();
  await expect.poll(()=>calls.length).toBe(1);
  await dialog.getByPlaceholder('Was soll dieses Projekt leisten?').fill('Funktion: Messung\nDie geänderte Quelle bleibt vollständig.');
  await dialog.getByPlaceholder('Optional: besondere Protokolle, Safety, Timing oder Herstellerlogik ...').focus();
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
