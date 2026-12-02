import { expectIntakeStartReady, startReviewedIntake } from './support/wizard-intake';
import { test, expect, type Locator } from 'playwright/test';
import { randomUUID } from 'node:crypto';

async function expectEquipmentCount(dialog: Locator, label: string, recognized: number, confirmed: number, textTarget?: number) {
  const card = dialog.locator('.agent-basis-card').filter({
    has: dialog.page().getByRole('heading', { name: label, exact: true }),
  });
  await expect(card).toHaveCount(1);
  await expect(card).toBeVisible();
  const rows = card.locator('dl > div');
  await expect(rows).toHaveCount(textTarget === undefined ? 1 : 2);
  await expect(rows.nth(0).locator('dt')).toHaveText('Erkannt');
  await expect(rows.nth(0).locator('dd')).toHaveText(String(recognized));
  if (textTarget !== undefined) {
    await expect(rows.nth(1).locator('dt')).toHaveText('Laut Text');
    await expect(rows.nth(1).locator('dd')).toHaveText(String(textTarget));
  }
  await expect(card.getByRole('spinbutton', { name: `${label}: verbindliche Anzahl`, exact: true }))
    .toHaveValue(String(confirmed));
}

test('description keeps individual space and Enter keystrokes and preserves its draft on reload', async ({ page }) => {
  const retrievals = new Map<string, number>();
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/engineering/generation-experience/retrieve') {
      const body = request.postData() ?? '';
      retrievals.set(body, (retrievals.get(body) ?? 0) + 1);
    }
  });
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-description-spaces-${randomUUID()}`);
  const description = page.locator('.engineering-agent-wizard-dialog').getByRole('textbox', { name: 'Projektbeschreibung', exact: true });
  await expect(description).toBeEnabled();
  await description.press('Space');
  await description.pressSequentially('Ein');
  await description.press('Space');
  await expect(description).toHaveValue(' Ein ');
  await description.pressSequentially('Temperatursensor');
  await description.press('Space');
  await description.press('Space');
  await description.press('Enter');
  await description.press('Enter');
  await description.pressSequentially('misst ');
  const draft = ' Ein Temperatursensor  \n\nmisst ';
  await expect(description).toHaveValue(draft);
  await page.reload();
  await expect(description).toHaveValue(draft);
  // At most one identical scope per mount; typing must not saturate the backend
  // with duplicate work and prevent the real persisted draft from reopening.
  for (const count of retrievals.values()) expect(count).toBeLessThanOrEqual(2);
});

test('proportional valve actuator and unsubmitted description survive wizard reload', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-proportional-${randomUUID()}`);
  const dialog = page.locator('.engineering-agent-wizard-dialog');
  const request = 'ein Sensor misst Temperatur, eine ECU regelt und ein Aktor zum proportional schließen eines Ventil mit I2C';
  await dialog.locator('#engineering-project-name').fill('Proportionalventil');
  await expect(dialog.getByText(/Projektname im Projektkontext übernommen/)).toBeVisible();
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill(request);
  await page.reload();
  await expect(dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true })).toHaveValue(request);
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expectEquipmentCount(dialog, 'Aktoren', 1, 1);
  await expect(dialog.getByRole('region', { name: 'Intelligente Systemcluster' }).getByRole('listitem').filter({ hasText: 'Ventilaktor1' })).toBeVisible();
  await dialog.getByRole('button', { name: 'Geprüfte Entwurfsvorschläge übernehmen' }).click();
  await expect(dialog.getByLabel('Ventilaktor1: Stellbefehl', { exact: true })).toHaveValue('POSITION');
});

test('generic ECU and reviewed I2C choices survive returning to the project description', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-ecu-${randomUUID()}`);
  const dialog = page.locator('.engineering-agent-wizard-dialog');
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('Temperatur und Ventil');
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill('ein sensor temperatur mess , eine ECU, ein Aktor Ventil schließen');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expectEquipmentCount(dialog, 'Controller', 1, 1);
  await expect(dialog.getByRole('region', { name: 'Controller ergänzen', exact: true })).toHaveCount(0);
  await dialog.getByLabel('ECU: Anschluss', { exact: true }).selectOption('I2C');
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await expect(dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true })).toHaveValue('ein sensor temperatur mess , eine ECU, ein Aktor Ventil schließen');
  const description = dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true });
  await description.press('ControlOrMeta+End');
  await description.press('Space');
  await expect(description).toHaveValue('ein sensor temperatur mess , eine ECU, ein Aktor Ventil schließen ');
  await description.pressSequentially('mit Regelung ');
  await expect(description).toHaveValue('ein sensor temperatur mess , eine ECU, ein Aktor Ventil schließen mit Regelung ');
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill('ein sensor temperatur misst, eine ECU steuert ein Ventil');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expect(dialog.getByLabel('ECU: Anschluss', { exact: true })).toHaveValue('I2C');
});

test('generic sensors expose separate measurement and connection choices without losing slot identity', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-measurement-${randomUUID()}`);
  const dialog = page.locator('.engineering-agent-wizard-dialog');
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('Sensorfunktionen');
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill('3 Sensoren und ein RaspberryPi');
  await dialog.getByTitle('Netzarchitektur', { exact: true }).click();
  await dialog.getByRole('radio', { name: /Variante 0/ }).check();
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expect(dialog.getByLabel('Sensor1: Anschluss', { exact: true })).toBeDisabled();
  await dialog.getByLabel('Sensor 2: Messgröße', { exact: true }).selectOption('torque');
  await dialog.getByLabel('Sensor2: Anschluss', { exact: true }).selectOption('I2C');
  await dialog.getByLabel('Sensor 1: Messgröße', { exact: true }).selectOption('temperature');
  await dialog.getByLabel('Sensor 3: Messgröße', { exact: true }).selectOption('speed');
  await expect(dialog.getByLabel('Sensor 2: Messgröße', { exact: true })).toHaveValue('torque');
  await expect(dialog.getByLabel('Sensor2: Anschluss', { exact: true })).toHaveValue('I2C');
  await dialog.getByLabel('Sensor 2: Messgröße', { exact: true }).selectOption('pressure');
  await expect(dialog.getByLabel('Sensor2: Anschluss', { exact: true })).toHaveValue('I2C');
  for (const name of ['Sensor1', 'Sensor3']) await dialog.getByLabel(`${name}: Anschluss`, { exact: true }).selectOption('I2C');
  await expectEquipmentCount(dialog, 'Sensoren', 3, 3);
  await expect(dialog.getByRole('region', { name: 'Intelligente Systemcluster' }).getByRole('listitem').filter({ hasText: 'Sensor2' })).toBeVisible();
  await expectIntakeStartReady(dialog, false);
  await dialog.getByLabel('RaspberryPi: Anschluss', { exact: true }).selectOption('I2C');
  await expectIntakeStartReady(dialog, true);
});

test('temperature purpose inventory permits review without a spurious controller repair', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-temperature-${randomUUID()}`);
  const dialog = page.locator('.engineering-agent-wizard-dialog');
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('Temperaturregelung');
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill('2 Aktoren für Ventile, 4 Sensoren für Temperaturen, und ein RaspberryPi');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expectEquipmentCount(dialog, 'Sensoren', 4, 4);
  await expect(dialog.getByRole('alert').filter({ hasText: 'Geräteumfang noch unvollständig' })).toHaveCount(0);
  await expect(dialog.getByRole('region', { name: 'Controller ergänzen', exact: true })).toHaveCount(0);
  await expect(dialog.locator('.agent-equipment-clusters').getByRole('listitem').filter({ hasText: /Temperatursensor/ })).toHaveCount(4);
  await expectIntakeStartReady(dialog, false);
  for (let index = 1; index <= 4; index++) {
    await expect(dialog.getByLabel(`Sensor ${index}: Messgröße`, { exact: true })).toHaveValue('temperature');
  }
  for (const name of ['RaspberryPi', 'Temperatursensor1', 'Temperatursensor2', 'Temperatursensor3', 'Temperatursensor4', 'Ventilaktor1', 'Ventilaktor2']) {
    await dialog.getByLabel(`${name}: Anschluss`, { exact: true }).selectOption('I2C');
  }
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await expect(dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true })).toHaveValue('2 Aktoren für Ventile, 4 Sensoren für Temperaturen, und ein RaspberryPi');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expectIntakeStartReady(dialog, false);
  await dialog.getByLabel('Ventilaktor1: Stellbefehl', { exact: true }).selectOption('OPEN_CLOSE');
  await expect(dialog.getByLabel('Ventilaktor2: Stellbefehl', { exact: true })).toHaveValue('');
  await expectIntakeStartReady(dialog, false);
  await dialog.getByLabel('Ventilaktor2: Stellbefehl', { exact: true }).selectOption('POSITION');
  await expectIntakeStartReady(dialog, true);
});

test('equipment inventory distinguishes requested sensors from identified devices and recovers after clarification', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-inventory-${randomUUID()}`);
  const dialog = page.locator('.engineering-agent-wizard-dialog');
  await expect(dialog.getByRole('heading', { name: 'Engineering-Auftrag erstellen' })).toBeVisible();
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.locator('#engineering-project-name').fill('Sensorinventar prüfen');
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill('Ein kleines Projekt mit einem Raspberry Pi, drei Sensoren und drei Ventilen.');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expectEquipmentCount(dialog, 'Sensoren', 0, 3, 3);
  await expect(dialog.getByRole('alert').filter({ hasText: 'Geräteumfang noch unvollständig' })).toContainText('Sensoren: 0 erkannt, 3 vorgegeben');
  await expect(dialog.locator('.agent-questionnaire-nav')).toContainText('Anzahlen, erkannte Geräte, Anschlüsse, Busse und Controller-Zuordnung prüfen');
  await expect(dialog.locator('.agent-questionnaire-nav')).not.toContainText('Sollzahlen, Busse und Controller-Zuordnung bereit');
  await dialog.getByTitle('Projektname', { exact: true }).click();
  await dialog.getByRole('textbox', { name: 'Projektbeschreibung', exact: true }).fill('Ein kleines Projekt mit einem Raspberry Pi, drei Temperatursensoren und drei Ventilen.');
  await dialog.getByTitle('Geräteumfang', { exact: true }).click();
  await expectEquipmentCount(dialog, 'Sensoren', 3, 3);
  await expect(dialog.getByRole('alert').filter({ hasText: 'Geräteumfang noch unvollständig' })).toHaveCount(0);
  const cluster = dialog.locator('.agent-equipment-clusters');
  await expect(cluster.getByRole('listitem').filter({ hasText: /Temperatursensor/ })).toHaveCount(3);
  for (let index = 1; index <= 3; index++) await expect(cluster.getByRole('listitem').filter({ hasText: `Temperatursensor${index}` })).toBeVisible();
});


test('system reviews and manual counts survive connection edits and step five remains reachable @review-persistence', async ({ page }) => {
  await page.goto(`/studio/engineering?assistant=project&project=nis-e2e-review-persistence-${randomUUID()}`);
  const dialog = page.locator('.engineering-agent-wizard-dialog');
  await dialog.locator('#engineering-project-name').fill('Systemprüfung erhalten');
  await dialog.getByRole('textbox', {name:'Projektbeschreibung',exact:true}).fill('Automotive CAN-FD\n- Motor-ECU\n- Klima-ECU\n- MotorTemperature-Sensor\n- AmbientTemperature-Sensor');
  await dialog.getByTitle('Geräteumfang',{exact:true}).click();
  const clusters = dialog.locator('.agent-cluster-selector select');
  await expect(clusters).toBeVisible();
  await expect.poll(() => clusters.locator('option').count()).toBeGreaterThanOrEqual(2);
  const options = await clusters.locator('option').evaluateAll(items => items.map(item => ({value:item.value,label:item.textContent})));
  expect(options.length).toBeGreaterThanOrEqual(2);
  await clusters.selectOption(options[0].value);
  const bus = dialog.locator('.agent-cluster-bus-grid input');
  await dialog.getByLabel('Sensoren: verbindliche Anzahl',{exact:true}).fill('3');
  await bus.fill('Erstes_System_geprüft');
  const connection = dialog.locator('.agent-cluster-tree').getByRole('combobox', {name:'Klima: Anschluss',exact:true});
  await expect(connection).toBeEnabled();
  const connectionLabel = await connection.getAttribute('aria-label');
  expect(connectionLabel).toMatch(/Anschluss/);
  await connection.selectOption('I2C');
  await expect(bus).toHaveValue('Erstes_System_geprüft');
  await expect(dialog.getByLabel('Sensoren: verbindliche Anzahl',{exact:true})).toHaveValue('3');
  await clusters.selectOption(options[1].value);
  await bus.fill('Zweites_System_geprüft');
  await clusters.selectOption(options[0].value);
  await expect(bus).toHaveValue('Erstes_System_geprüft');
  await expectIntakeStartReady(dialog,false);
  await expect(bus).toHaveValue('Erstes_System_geprüft');
  await clusters.selectOption(options[1].value);
  await expect(bus).toHaveValue('Zweites_System_geprüft');
});
