export type WizardStartAttempt = { intent: string; runId: string; confirmedAt: string; packet?: unknown };

/** Compare the complete draft while ignoring only locally generated start stamps. */
export function wizardStartIntent(context: object, source: string, target?: string): string {
  const draft = { ...context } as Record<string, unknown>;
  delete draft.run_id;
  delete draft.confirmed_at;
  delete draft.agent_prompt;
  if (draft.network_architecture && typeof draft.network_architecture === 'object') {
    const architecture = { ...draft.network_architecture } as Record<string, unknown>;
    delete architecture.approved_at;
    draft.network_architecture = architecture;
  }
  return JSON.stringify([draft, source, target ?? null]);
}

/** A failed or uncertain retry keeps the same run, prompt stamps and operation. */
export function reuseWizardStartAttempt(intent: string, previous: WizardStartAttempt | null,
  identity: { runId: string; confirmedAt: string }): WizardStartAttempt {
  return previous?.intent === intent ? previous : { intent, ...identity };
}

/** Only a server-acknowledged dispatch may activate the submitted status view. */
/** Freeze the complete first START payload so an uncertain retry cannot absorb refreshed settings. */
export function retainWizardStartPacket<TPacket>(attempt: WizardStartAttempt, proposed: TPacket): TPacket {
  if (attempt.packet === undefined) attempt.packet = proposed;
  return attempt.packet as TPacket;
}

export type WizardStartLifecycle = { generation: number; projectId: string; mode: string };

/** An accepted response may update this view only in the project/mode lifetime that sent it. */
export function wizardStartLifecycleMatches(expected: WizardStartLifecycle, current: WizardStartLifecycle): boolean {
  return expected.generation === current.generation
    && expected.projectId === current.projectId
    && expected.mode === current.mode;
}

export async function acceptWizardStart(dispatch: () => Promise<boolean>, activate: () => void): Promise<void> {
  if (await dispatch() !== true)
    throw new Error('Der Auftrag wurde noch nicht übermittelt, weil ein anderes Kommando läuft. Eingaben bleiben erhalten; bitte erneut starten.');
  activate();
}
