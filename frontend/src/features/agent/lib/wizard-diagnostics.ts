/** Client events use the existing NIS diagnostic sink; never a second run state. */
export type WizardDiagnosticCategory = 'error' | 'performance' | 'question' | 'workflow';
export type WizardDiagnosticContext = {
  projectId: string; runId: string; step: string; event: string; details?: unknown;
};

export async function writeWizardDiagnostic(
  category: WizardDiagnosticCategory, context: WizardDiagnosticContext, options: { keepalive?: boolean } = {},
) {
  const response = await fetch('/api/agent/diagnostics', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category, ...context }),
    // Diagnostics must not leave a wizard operation awaiting a silent connection.
    signal: AbortSignal.timeout(2500),
    // Only the new bounded trace records use the browser's shared keepalive budget.
    // Legacy diagnostics may contain larger objects and retain ordinary fetch.
    keepalive: options.keepalive === true,
  });
  if (!response.ok) throw new Error(`Diagnoseprotokoll konnte nicht geschrieben werden (${response.status}).`);
}

export function traceWizardDiagnostic(category: WizardDiagnosticCategory, context: WizardDiagnosticContext) {
  // A failed diagnostic is observable, but never grants/denies a command or retries it.
  void writeWizardDiagnostic(category, context, { keepalive: true }).catch(() => {
    console.warn('NIS_WIZARD_DIAGNOSTIC_UNAVAILABLE', {
      project: context.projectId, run: context.runId, step: context.step, event: context.event,
    });
  });
}

export async function wizardSourceFingerprint(source: string) {
  // Plain HTTP LAN access may lack Web Crypto. Keep diagnostics available and
  // mark the missing hash explicitly instead of falling back to logging the text.
  try {
    const digest = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(source));
    return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
  } catch { return null; }
}

export function wizardReadinessDiagnostic(input: {
  phase: string; step: string; blockers: Array<{ step: string; text: string }>;
  busyReasons: string[]; sourceSha256: string | null; sourceCharacters: number;
  documentReviewed: boolean; referenceAccepted: boolean;
  requested: Record<string, number>; identified: Record<string, number>;
}) {
  return {
    schema_version: 1,
    client_at: new Date().toISOString(),
    phase: input.phase, step: input.step,
    source_sha256: input.sourceSha256, source_characters: input.sourceCharacters,
    source_fingerprint_status: input.sourceSha256 ? 'available' : 'unavailable',
    start_ready: input.phase === 'questionnaire' && input.blockers.length === 0 && input.busyReasons.length === 0,
    busy_reasons: input.busyReasons,
    blocker_count: input.blockers.length,
    // Bound the existing text log entry without silently claiming all objects were logged.
    blockers: input.blockers.slice(0, 20).map(blocker => ({
      step: blocker.step, reason: blocker.text.slice(0, 240), truncated: blocker.text.length > 240,
    })),
    omitted_blockers: Math.max(0, input.blockers.length - 20),
    document_reviewed: input.documentReviewed, reference_accepted: input.referenceAccepted,
    requested: input.requested, identified: input.identified,
  };
}
