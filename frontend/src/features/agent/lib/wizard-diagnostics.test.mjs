import assert from 'node:assert/strict';
import test from 'node:test';
import { wizardReadinessDiagnostic, wizardSourceFingerprint, writeWizardDiagnostic, traceWizardDiagnostic } from './wizard-diagnostics.ts';

const readiness = {
  phase: 'questionnaire', step: 'status', blockers: [], busyReasons: [],
  sourceSha256: 'bound-source', sourceCharacters: 50,
  documentReviewed: false, referenceAccepted: false,
  requested: { sensors: 2, ecus: 1, actuators: 2 }, identified: { sensors: 2, ecus: 1, actuators: 2 },
};

test('the final page records a remaining blocker even when all five devices are identified', () => {
  const result = wizardReadinessDiagnostic({ ...readiness,
    blockers: [{ step: 'equipment', text: 'Stellbefehl und Kodierung festlegen: Ventil.' }],
  });
  assert.equal(result.start_ready, false);
  assert.equal(result.blocker_count, 1);
  assert.equal(result.blockers[0].reason, 'Stellbefehl und Kodierung festlegen: Ventil.');
  assert.deepEqual(result.requested, result.identified);
  assert.equal(wizardReadinessDiagnostic(readiness).start_ready, true);
  assert.equal(wizardReadinessDiagnostic({ ...readiness, busyReasons: ['document-intake'] }).start_ready, false);
  assert.equal(wizardReadinessDiagnostic({ ...readiness, phase: 'status' }).start_ready, false);
});

test('logs identify source changes without exporting source text or arbitrary extra fields', async () => {
  const source = 'Privater Originalauftrag mit zwei Sensoren';
  const fingerprint = await wizardSourceFingerprint(source);
  assert.match(fingerprint, /^[a-f0-9]{64}$/);
  assert.equal(await wizardSourceFingerprint(source), fingerprint);
  assert.notEqual(await wizardSourceFingerprint(source + '.'), fingerprint);
  const result = wizardReadinessDiagnostic({ ...readiness, sourceSha256: fingerprint,
    sourceCharacters: source.length, task: source, token: 'not-a-log-field',
  });
  assert.equal(JSON.stringify(result).includes(source), false);
  assert.equal(JSON.stringify(result).includes('not-a-log-field'), false);
  assert.equal(result.source_sha256, fingerprint);
});

test('large unresolved scopes remain bounded and explicitly report omitted or truncated details', () => {
  const result = wizardReadinessDiagnostic({ ...readiness,
    blockers: Array.from({ length: 30 }, () => ({ step: 'equipment', text: 'x'.repeat(1000) })),
  });
  assert.equal(result.blocker_count, 30);
  assert.equal(result.blockers.length, 20);
  assert.equal(result.omitted_blockers, 10);
  assert.equal(result.blockers[0].reason.length, 240);
  assert.equal(result.blockers[0].truncated, true);
  assert.ok(JSON.stringify(result).length < 8000, 'the existing sink must retain valid structured details');
});

test('an unavailable hash on an HTTP LAN does not hide readiness or export source text', async t => {
  t.mock.method(globalThis.crypto.subtle, 'digest', async () => { throw new Error('not available'); });
  const hash = await wizardSourceFingerprint('private source');
  assert.equal(hash, null);
  const result = wizardReadinessDiagnostic({ ...readiness, sourceSha256: hash,
    blockers: [{ step: 'equipment', text: 'Anschlüsse festlegen.' }],
  });
  assert.equal(result.source_fingerprint_status, 'unavailable');
  assert.equal(result.start_ready, false);
  assert.equal(result.blockers[0].reason, 'Anschlüsse festlegen.');
  assert.equal(JSON.stringify(result).includes('private source'), false);
});

test('transport retains project/run/operation correlation and refuses failed writes', async t => {
  const requests = [];
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    requests.push({ url, init, body: JSON.parse(init.body) });
    return new Response(null, { status: requests.length === 1 ? 200 : 503 });
  });
  const context = { projectId: 'project-a', runId: 'run-a', step: 'command',
    event: 'wizard-command-accepted', details: { operation_id: 'operation-a', accepted_revision: 'rev-a' } };
  await writeWizardDiagnostic('workflow', context);
  assert.equal(requests[0].url, '/api/agent/diagnostics');
  assert.deepEqual(requests[0].body, { category: 'workflow', ...context });
  assert.equal(requests[0].init.signal.aborted, false);
  assert.equal(requests[0].init.keepalive, false, 'large legacy diagnostics keep ordinary fetch');
  await assert.rejects(writeWizardDiagnostic('workflow', context), /503/);
  assert.equal(requests.length, 2, 'diagnostics never replay wizard operations');
});

test('an unavailable logger reports only safe event metadata and never retries an operation', async t => {
  const warnings = [];
  const error = new Error('private payload that must not be echoed');
  t.mock.method(globalThis, 'fetch', async (_, init) => {
    assert.equal(init.keepalive, true, 'bounded transition traces survive navigation');
    throw error;
  });
  t.mock.method(console, 'warn', (...args) => warnings.push(args));
  const context = { projectId: 'project-b', runId: 'run-b', step: 'command', event: 'wizard-command-failed', details: {} };
  assert.equal(traceWizardDiagnostic('error', context), undefined);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(warnings.length, 1);
  assert.equal(JSON.stringify(warnings).includes(error.message), false);
  assert.equal(warnings[0][1].project, 'project-b');
});

test('a stalled diagnostic connection is aborted within its independent budget', async t => {
  t.mock.method(globalThis, 'fetch', (_, init) => new Promise((_, reject) => {
    init.signal.addEventListener('abort', () => reject(init.signal.reason), { once: true });
  }));
  // Keep the Node event loop alive; browser fetch owns its own active connection.
  const keepAlive = setInterval(() => {}, 100);
  try {
    await assert.rejects(writeWizardDiagnostic('workflow', {
      projectId: 'project-c', runId: 'none', step: 'status', event: 'wizard-readiness-changed',
    }), { name: 'TimeoutError' });
  } finally { clearInterval(keepAlive); }
});
