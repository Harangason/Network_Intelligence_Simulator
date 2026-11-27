import assert from 'node:assert/strict';
import test from 'node:test';
import { WizardIntakeStore, wizardProjectDestination } from './wizard-intake-client.ts';

function fakeServer(t) {
  let stored = null, failRead = false, loseResponse = false, sessionRevision = 0, currentSession = '';
  let rejectedWrites = 0, failedSessions = 0;
  const writes = [], attempts = [];
  t.mock.method(globalThis, 'fetch', async (url, init = {}) => {
    const reply = (data, status = 200) => new Response(JSON.stringify({ success: status === 200, data,
      error: status === 403 ? 'forbidden' : undefined, status: status === 409 ? 'CONFLICT' : undefined }), { status });
    if (url.includes('review-session')) {
      if (failedSessions) { failedSessions -= 1; return reply(null, 503); }
      currentSession = 'session-' + (++sessionRevision);
      return new Response(JSON.stringify({ csrf_token: currentSession }));
    }
    if (init.method !== 'PUT') {
      if (failRead) throw new Error('offline');
      return reply(stored);
    }
    const body = JSON.parse(init.body); writes.push(body);
    const attempt = { body, csrf: init.headers['X-Review-CSRF'], project: init.headers['X-Project-ID'], status: 0 };
    attempts.push(attempt);
    if (rejectedWrites) { rejectedWrites -= 1; attempt.status = 403; return reply(null, 403); }
    if (attempt.csrf !== currentSession) { attempt.status = 403; return reply(null, 403); }
    if (stored?.operation_id !== body.operation_id && body.revision !== (stored?.revision ?? 0)) {
      attempt.status = 409; return reply(null, 409);
    }
    stored = { schema_version: 1, project_id: attempt.project, mode: body.mode,
      revision: body.revision + 1, operation_id: body.operation_id, state: body.state, status: 'EDITING' };
    attempt.status = 200;
    if (loseResponse) { loseResponse = false; throw new Error('lost response'); }
    return reply(stored);
  });
  return { writes, attempts, get stored() { return stored; }, set stored(value) { stored = value; },
    failRead() { failRead = true; }, loseResponse() { loseResponse = true; },
    rotateSession() { currentSession = 'session-' + (++sessionRevision); },
    rejectNextWrites(count) { rejectedWrites = count; }, failNextSession() { failedSessions += 1; },
    get sessionRevision() { return sessionRevision; } };
}

test('a rotated CSRF session retries the identical pending save once', async t => {
  const server = fakeServer(t);
  const store = new WizardIntakeStore('project-a', 'full', false);
  await store.read();
  store.bindRequest('request-revision-7');
  await store.save({ taskText: 'Gespeicherte Quelle', step: 1 });
  server.rotateSession();
  const prior = server.attempts.at(-1);
  await store.save({ taskText: 'Gespeicherte Quelle', step: 2 });
  const retry = server.attempts.slice(-2);
  assert.deepEqual(retry.map(item => item.status), [403, 200]);
  assert.equal(retry[0].csrf, prior.csrf);
  assert.notEqual(retry[1].csrf, prior.csrf);
  assert.deepEqual(retry[0].body, retry[1].body);
  assert.equal(retry[0].body.operation_id, retry[1].body.operation_id);
  assert.equal(retry[0].body.revision, retry[1].body.revision);
  assert.equal(retry[0].body.request_revision, 'request-revision-7');
  assert.equal(retry[1].body.request_revision, 'request-revision-7');
  assert.equal(retry[0].project, retry[1].project);
  assert.equal(server.stored.operation_id, retry[0].body.operation_id);
  assert.equal(server.stored.state.step, 2);
});

test('a second CSRF rejection stops after one identical retry', async t => {
  const server = fakeServer(t);
  const store = new WizardIntakeStore('project-a', 'full', false);
  await store.read();
  server.rejectNextWrites(2);
  await assert.rejects(store.save({ step: 2 }), /forbidden/);
  assert.deepEqual(server.attempts.map(item => item.status), [403, 403]);
  assert.deepEqual(server.attempts[0].body, server.attempts[1].body);
  assert.equal(server.attempts[0].body.operation_id, server.attempts[1].body.operation_id);
  assert.equal(server.attempts.length, 2);
  assert.equal(server.stored, null);
});

test('a failed session refresh does not repeat the rejected save', async t => {
  const server = fakeServer(t);
  const store = new WizardIntakeStore('project-a', 'full', false);
  await store.read();
  await store.save({ step: 1 });
  server.rotateSession();
  server.failNextSession();
  await assert.rejects(store.save({ step: 2 }), /Projektsitzung/);
  assert.equal(server.attempts.at(-1).status, 403);
  assert.equal(server.attempts.length, 2);
  assert.equal(server.stored.state.step, 1);
});

test('fresh browser restores saved step, sources and choices from the project', async t => {
  fakeServer(t);
  const first = new WizardIntakeStore('project-a', 'full', false);
  assert.equal(await first.read(), null);
  const state = { taskText: 'Unveränderte Quelle', taskFiles: [], step: 3, selectedTechnologies: ['I2C'] };
  await first.save(state);
  assert.deepEqual(await new WizardIntakeStore('project-a', 'full', false).read(), state);
});

test('serial saves retain CAS revisions and a lost response is reconciled by operation ID', async t => {
  const server = fakeServer(t);
  const store = new WizardIntakeStore('project-a', 'full', false);
  await store.read(); server.loseResponse();
  await Promise.all([store.save({ step: 1 }), store.save({ step: 2 })]);
  assert.deepEqual(server.writes.map(item => item.revision), [0, 1]);
  assert.equal(server.stored.state.step, 2);
  await store.save({ step: 2 });
  assert.equal(server.writes.length, 2, 'identical state does not cause another write');
  await store.save({ b: 2, a: 1 });
  await store.save({ a: 1, b: 2 });
  assert.equal(server.writes.length, 3, 'JSON property order is not a new revision');
});

test('a stale browser cannot overwrite another tab and retains its local input', async t => {
  const server = fakeServer(t);
  const a = new WizardIntakeStore('project-a', 'full', false);
  const b = new WizardIntakeStore('project-a', 'full', false);
  await a.read(); await b.read();
  await a.save({ step: 2 });
  await assert.rejects(b.save({ step: 3 }));
  await assert.rejects(b.save({ step: 4 }));
  assert.equal(server.stored.state.step, 2);
  assert.equal(server.writes.length, 2);
});

test('unavailable or wrong-scope state never becomes an empty writable draft', async t => {
  const server = fakeServer(t);
  server.failRead();
  const store = new WizardIntakeStore('project-a', 'full', false);
  await assert.rejects(store.read(), /offline/);
  await assert.rejects(store.save({ step: 0 }), /nicht erfolgreich geladen/);
  assert.equal(server.writes.length, 0);
});

test('a different project or mode returned by the server is rejected', async t => {
  const server = fakeServer(t);
  server.stored = { schema_version: 1, project_id: 'project-b', mode: 'full', revision: 1, state: {} };
  await assert.rejects(new WizardIntakeStore('project-a', 'full', false).read(), /passt nicht/);
  server.stored.project_id = 'project-a'; server.stored.mode = 'can';
  await assert.rejects(new WizardIntakeStore('project-a', 'full', false).read(), /passt nicht/);
});

test('gallery entry resumes the wizard and preserves project/mode; finished projects open the model', () => {
  assert.equal(wizardProjectDestination('project-a', { phase: 'intake', mode: 'full', step: 3, status: 'EDITING' }),
    '/studio/engineering?project=project-a&assistant=project');
  assert.match(wizardProjectDestination('project-a', { phase: 'execution', mode: 'can', status: 'BLOCKED' }), /wizard_mode=can/);
  assert.equal(wizardProjectDestination('project-a', null), '/studio/engineering?project=project-a');
});

test('local migration uses CAS, server drafts win and divergent recovery stays available', async t => {
  const local = { taskText: 'Original aus dem Browser', taskFiles: [], step: 3 };
  const entries = new Map([[JSON.stringify(['project-a', 'full']), { schema: 1, projectId: 'project-a', mode: 'full', state: local }]]);
  const database = { transaction() {
    const transaction = { objectStore() { return {
      get(key) { const request = {}; queueMicrotask(() => { request.result = entries.get(JSON.stringify(key)); request.onsuccess(); }); return request; },
      put(value, key) { entries.set(JSON.stringify(key), value); queueMicrotask(() => transaction.oncomplete()); },
    }; } }; return transaction;
  } };
  const original = Object.getOwnPropertyDescriptor(globalThis, 'indexedDB');
  Object.defineProperty(globalThis, 'indexedDB', { configurable: true, value: { open() {
    const request = {}; queueMicrotask(() => { request.result = database; request.onsuccess(); }); return request;
  } } });
  t.after(() => { if (original) Object.defineProperty(globalThis, 'indexedDB', original); else delete globalThis.indexedDB; });
  const server = fakeServer(t);
  const first = new WizardIntakeStore('project-a', 'full');
  assert.deepEqual(await first.read(), local);
  assert.equal(server.writes.length, 1);
  const canonical = { ...local, taskText: 'Neuer Stand aus anderem Fenster', step: 4 };
  server.stored = { ...server.stored, state: canonical, revision: 2 };
  const second = new WizardIntakeStore('project-a', 'full');
  assert.deepEqual(await second.read(), canonical);
  assert.deepEqual(second.recovery, local);
  assert.equal(server.writes.length, 1, 'reading never overwrites a newer server draft');
  server.stored = { ...server.stored, state: { taskText: '', taskFiles: [], step: 0 }, status: 'NEW', revision: 1 };
  const initial = new WizardIntakeStore('project-a', 'full');
  assert.deepEqual(await initial.read(), local);
  assert.equal(server.writes.at(-1).revision, 1, 'an empty project placeholder is migrated under CAS too');
});
