import { expect, type Locator } from 'playwright/test';

/** The draft has the complete layout but never claims execution evidence. */
export async function expectPrestartOverview(dialog: Locator) {
  const review = dialog.getByRole('region', { name: 'Auftrag vor dem Start prüfen', exact: true });
  await expect(review.locator('.agent-wizard-status-summary')).toBeVisible();
  await expect(review.getByLabel('Geplanter Geräteumfang', { exact: true })).toBeVisible();
  const counts = review.getByLabel('Geplanter Geräteumfang', { exact: true }).locator(':scope > span');
  await expect(counts).toHaveCount(10);
  await expect(review.locator('[title="Wird erst nach dem Start ermittelt"]')).toHaveCount(0);
  for (const value of await counts.locator('b').all()) await expect(value).toHaveText(/^(?:\d+|offen)$/);
  const communication = review.getByRole('region', { name: 'Funktionen Nachrichten und Signale im Entwurf', exact: true });
  await expect(communication).toBeVisible();
  await expect(communication.getByText(/Diese Angaben bestätigen keine gespeicherten Modellobjekte/)).toBeVisible();
  for (const label of ['Funktionen', 'Nachrichten', 'Signale'])
    await expect(communication.locator('summary').filter({ hasText: new RegExp('^' + label + ' · \\d+') }).first()).toBeVisible();
  await expect(review.getByLabel('Erkannte Geräte im Entwurf', { exact: true }).locator('details')).toHaveCount(4);
  await expect(review.getByLabel('Eckdaten des Entwurfs', { exact: true }).locator('dt')).toHaveText([
    'Projektname', 'Industrie', 'Technologien', 'Netzarchitektur', 'Geplante Netzverbindungen',
  ]);
  const cards = review.locator('.agent-wizard-progress-card');
  await expect(cards).toHaveCount(9);
  await expect(cards.locator('small')).toHaveText(Array(9).fill(/Noch nicht gestartet · (im Auftrag|nicht gewählt)/));
  await expect(cards.locator('b')).toHaveText(Array(9).fill('0 %'));
  for (const progress of await review.getByRole('progressbar').all()) await expect(progress).toHaveAttribute('value', '0');
}

/** Review navigation remains available while the actual START gate stays strict. */
export async function expectIntakeStartReady(dialog: Locator, ready: boolean) {
  const equipmentStep = dialog.getByTitle('Geräteumfang', { exact: true });
  const equipmentGroup = dialog.getByRole('group', { name: 'Geräteumfang prüfen', exact: true });
  await expect(equipmentStep).toHaveClass(/active/);
  await expect(equipmentGroup).toBeVisible();
  const next = dialog.locator('.eng-agent-questionnaire-head').getByRole('button');
  await expect(next).toHaveText('Weiter');
  await expect(next).toBeEnabled();
  await next.click();
  await expectPrestartOverview(dialog);
  const start = dialog.getByRole('button', { name: 'Auftrag starten', exact: true });
  if (ready) await expect(start).toBeEnabled();
  else await expect(start).toBeDisabled();
  await equipmentStep.click();
  await expect(equipmentStep).toHaveClass(/active/);
  await expect(equipmentGroup).toBeVisible();
}

export async function startReviewedIntake(dialog: Locator) {
  await dialog.locator('.eng-agent-questionnaire-head').getByRole('button', { name: 'Weiter', exact: true }).click();
  await expectPrestartOverview(dialog);
  await dialog.getByRole('button', { name: 'Auftrag starten', exact: true }).click();
}
