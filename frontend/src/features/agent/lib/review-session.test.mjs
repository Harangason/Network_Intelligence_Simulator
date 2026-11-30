import test from 'node:test';
import assert from 'node:assert/strict';
import { requestReviewSession, fetchReviewMutation, createReviewLeaseSlot, createReviewBusySlot } from './review-session.ts';

const deferred = () => { let resolve, reject; const promise = new Promise((a,b) => { resolve=a; reject=b; }); return { promise, resolve, reject }; };
const json = (value, status=200) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type':'application/json' } });

test('concurrent actions share fetch and independently consume responses in reverse order', async () => {
  const old=globalThis.fetch; const gate=deferred(); let count=0; globalThis.fetch=()=>{count++;return gate.promise;};
  try { const a=requestReviewSession(), b=requestReviewSession(); assert.equal(count,1); gate.resolve(json({csrf_token:'fixture'}));
    const [ra,rb]=await Promise.all([a,b]); assert.notEqual(ra,rb); assert.deepEqual(await rb.json(),{csrf_token:'fixture'}); assert.deepEqual(await ra.json(),{csrf_token:'fixture'}); }
  finally { globalThis.fetch=old; }
});

test('one consumer abort does not cancel another or shared fetch', async () => {
  const old=globalThis.fetch, gate=deferred(), controller=new AbortController(); let count=0; globalThis.fetch=()=>{count++;return gate.promise;};
  try { const a=requestReviewSession({signal:controller.signal}), b=requestReviewSession(); controller.abort(); await assert.rejects(a,{name:'AbortError'}); gate.resolve(json({csrf_token:'ok'})); assert.equal((await (await b).json()).csrf_token,'ok'); assert.equal(count,1); }
  finally {globalThis.fetch=old;}
});

test('network failure resets in-flight and permits fresh retry', async () => {
  const old=globalThis.fetch; let count=0; globalThis.fetch=async()=>{if (++count===1) throw new Error('offline');return json({csrf_token:'retry'});};
  try { await assert.rejects(requestReviewSession(),/offline/); assert.equal((await (await requestReviewSession()).json()).csrf_token,'retry'); assert.equal(count,2); } finally {globalThis.fetch=old;}
});

test('HTTP failures retain status and fresh call is not cached', async () => {
  const old=globalThis.fetch; let count=0; globalThis.fetch=async()=>json({},++count===1?503:200);
  try {const first=await requestReviewSession();assert.equal(first.ok,false);assert.equal(first.status,503);assert.equal((await requestReviewSession()).status,200);assert.equal(count,2);}finally{globalThis.fetch=old;}
});

test('already aborted consumer never starts a fetch', async () => {
  const old=globalThis.fetch; let count=0; globalThis.fetch=()=>{count++;return Promise.resolve(json({}));}; const controller=new AbortController();controller.abort();
  try { await assert.rejects(requestReviewSession({signal:controller.signal}),{name:'AbortError'});assert.equal(count,0); }finally{globalThis.fetch=old;}
});


// Recovery requires a real browser origin; this is synthetic test setup.
Object.defineProperty(globalThis, 'location', { configurable: true, value: { origin: 'http://localhost' } });

const protectedInit = () => ({ method:'POST', headers:{'X-Human-Review':'confirmed','X-Review-CSRF':'old','X-Project-ID':'project-a'}, body:JSON.stringify({operation_id:'same-op',revision:1}) });

test('403 after crossed first-tab sessions refreshes once and preserves operation', async () => {
  const old=globalThis.fetch, seen=[]; globalThis.fetch=async (url,init={})=>{ seen.push({url,init}); if(url.endsWith('/review-session')) return json({csrf_token:'fresh'}); return new Response('',{status:seen.filter(x=>x.url.endsWith('/project-draft')).length===1?403:200}); };
  try {const init=protectedInit(), res=await fetchReviewMutation('/api/engineering/agent/project-draft',init,{isCurrent:()=>true});assert.equal(res.status,200);const writes=seen.filter(x=>x.url.endsWith('/project-draft'));assert.equal(writes.length,2);assert.equal(writes[1].init.body,init.body);assert.equal(new Headers(writes[1].init.headers).get('X-Project-ID'),'project-a');assert.equal(new Headers(writes[1].init.headers).get('X-Review-CSRF'),'fresh');}finally{globalThis.fetch=old;}
});

test('second 403 and unchanged token never cause another write', async () => {
  const old=globalThis.fetch; let writes=0,token='fresh';globalThis.fetch=async url=>url.endsWith('/review-session')?json({csrf_token:token}):(writes++,new Response('',{status:403}));
  try {assert.equal((await fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),{isCurrent:()=>true})).status,403);assert.equal(writes,2);writes=0;token='old';assert.equal((await fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),{isCurrent:()=>true})).status,403);assert.equal(writes,1);}finally{globalThis.fetch=old;}
});

test('abort or project change during refresh prevents retry', async () => {
  const old=globalThis.fetch;let writes=0,active=true;const gate=deferred(),controller=new AbortController();globalThis.fetch=async url=>url.endsWith('/review-session')?gate.promise:(writes++,new Response('',{status:403}));
  try {const pending=fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),{isCurrent:()=>active,signal:controller.signal});await Promise.resolve();active=false;gate.resolve(json({csrf_token:'fresh'}));assert.equal((await pending).status,403);assert.equal(writes,1);}finally{globalThis.fetch=old;}
});

test('non-403, missing human intent, missing token or foreign URL do not refresh', async () => {
  const old=globalThis.fetch;let calls=0,status=401;globalThis.fetch=async()=>{calls++;return new Response('',{status});};
  try {const guard={isCurrent:()=>true};await fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),guard);assert.equal(calls,1);status=403;const noHuman=protectedInit();delete noHuman.headers['X-Human-Review'];await fetchReviewMutation('/api/engineering/agent/project-draft',noHuman,guard);const noToken=protectedInit();delete noToken.headers['X-Review-CSRF'];await fetchReviewMutation('/api/engineering/agent/project-draft',noToken,guard);await fetchReviewMutation('https://foreign.invalid/api/engineering/agent/project-draft',protectedInit(),guard);assert.equal(calls,4);}finally{globalThis.fetch=old;}
});


test('aborting during refresh never sends a second write', async () => {
  const old=globalThis.fetch, gate=deferred(), controller=new AbortController(); let writes=0;
  globalThis.fetch=async url=>url.endsWith('/review-session')?gate.promise:(writes++,new Response('',{status:403}));
  try { const operation=fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),{isCurrent:()=>true,signal:controller.signal});
    await Promise.resolve(); await Promise.resolve(); controller.abort(); await assert.rejects(operation,{name:'AbortError'}); gate.resolve(json({csrf_token:'fresh'})); await Promise.resolve(); assert.equal(writes,1);
  } finally {globalThis.fetch=old;}
});


test('missing project and changed mutable body or project never retry', async () => {
  const old=globalThis.fetch;let writes=0;let gate;
  globalThis.fetch=async url=>url.endsWith('/review-session')?gate.promise:(writes++,new Response('',{status:403}));
  try {
    let init=protectedInit();delete init.headers['X-Project-ID'];assert.equal((await fetchReviewMutation('/api/engineering/agent/project-draft',init,{isCurrent:()=>true})).status,403);assert.equal(writes,1);
    for (const kind of ['form','params','project']) {
      writes=0;gate=deferred();init=protectedInit();
      if(kind==='form'){init.body=new FormData();init.body.append('operation_id','same-op');}
      if(kind==='params')init.body=new URLSearchParams({operation_id:'same-op'});
      const pending=fetchReviewMutation('/api/engineering/agent/project-draft',init,{isCurrent:()=>true});await Promise.resolve();await Promise.resolve();
      if(kind==='form'||kind==='params')init.body.append('operation_id','changed'); else init.headers['X-Project-ID']='project-b';
      gate.resolve(json({csrf_token:'fresh'}));assert.equal((await pending).status,403);assert.equal(writes,1);
    }
  } finally {globalThis.fetch=old;}
});

test('recovery never assumes origin outside browser context', async () => {
  const oldFetch=globalThis.fetch, original=globalThis.location;let calls=0;
  globalThis.fetch=async()=>{calls++;return new Response('',{status:403});};
  try { delete globalThis.location;assert.equal((await fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),{isCurrent:()=>true})).status,403);assert.equal(calls,1);}
  finally {Object.defineProperty(globalThis,'location',{configurable:true,value:original});globalThis.fetch=oldFetch;}
});


test('lease changes only on commit and never resurrects after A to B to A or unmount', () => {
  const slot=createReviewLeaseSlot('A:proposal1');
  assert.equal(slot.isCurrent(slot.capture(),'A:proposal1'),false);
  const cleanup=slot.mount('A:proposal1');const a=slot.capture();
  // A hypothetical B render performs no slot operation and cannot create authority.
  const uncommittedRenderKey='B:proposal1';assert.notEqual(uncommittedRenderKey,'A:proposal1');
  assert.equal(slot.isCurrent(a,'A:proposal1'),true);
  cleanup();const cleanupB=slot.mount('B:proposal1');assert.equal(slot.isCurrent(a,'A:proposal1'),false);
  cleanupB();const cleanupAgain=slot.mount('A:proposal1');const again=slot.capture();
  assert.notEqual(again,a);assert.equal(slot.isCurrent(a,'A:proposal1'),false);
  cleanupAgain();assert.equal(slot.isCurrent(again,'A:proposal1'),false);
});

test('committed A to B to A during refresh cannot replay a write', async () => {
  const old=globalThis.fetch;let writes=0;const gate=deferred();const slot=createReviewLeaseSlot('A:proposal1');const cleanup=slot.mount('A:proposal1');const lease=slot.capture();
  globalThis.fetch=async url=>url.endsWith('/review-session')?gate.promise:(writes++,new Response('',{status:403}));
  try {const pending=fetchReviewMutation('/api/engineering/agent/project-draft',protectedInit(),{isCurrent:()=>slot.isCurrent(lease,'A:proposal1')});
    await Promise.resolve();await Promise.resolve();cleanup();const cleanupB=slot.mount('B:proposal1');cleanupB();slot.mount('A:proposal1');gate.resolve(json({csrf_token:'fresh'}));
    assert.equal((await pending).status,403);assert.equal(writes,1);
  }finally{globalThis.fetch=old;}
});

test('busy cleanup releases only its own scoped lease across remount and A to B to A', () => {
  const leases=createReviewLeaseSlot('A');const busy=createReviewBusySlot();
  const cleanupA=leases.mount('A'), a=leases.capture();busy.claim(a);
  assert.equal(busy.release(a),true);cleanupA();
  const strictCleanup=leases.mount('A'), strict=leases.capture();assert.notEqual(strict,a);
  busy.claim(strict);assert.equal(busy.release(strict),true);strictCleanup();
  const cleanupB=leases.mount('B'), b=leases.capture();busy.claim(b);
  assert.equal(busy.release(b),true);cleanupB();const cleanupNew=leases.mount('A'), again=leases.capture();busy.claim(again);
  assert.equal(busy.release(a),false);assert.equal(busy.release(strict),false);assert.equal(busy.release(b),false);
  assert.equal(leases.isCurrent(a,'A'),false);assert.equal(leases.isCurrent(again,'A'),true);
  assert.equal(busy.release(again),true);cleanupNew();
});


test('shared session timeout releases hung fetch without letting one consumer abort others', async t => {
  const timer = new AbortController();
  t.mock.method(AbortSignal, 'timeout', milliseconds => { assert.equal(milliseconds, 15000); return timer.signal; });
  let calls = 0;
  t.mock.method(globalThis, 'fetch', async (_url, init) => {
    calls += 1;
    if (calls === 1) return new Promise((_resolve, reject) => {
      init.signal?.addEventListener('abort', () => reject(init.signal.reason), { once: true });
    });
    return new Response(JSON.stringify({ csrf_token: 'fresh-session' }));
  });
  const consumer = new AbortController();
  const abandoned = requestReviewSession({ signal: consumer.signal });
  const survivor = requestReviewSession();
  consumer.abort();
  await assert.rejects(abandoned, { name: 'AbortError' });
  assert.equal(calls, 1);
  timer.abort(new DOMException('Shared timeout', 'TimeoutError'));
  const outcome = await Promise.race([survivor.then(() => 'resolved', error => error.name),
    new Promise(resolve => setImmediate(() => resolve('still pending')))]);
  assert.equal(outcome, 'TimeoutError');
  const fresh = await requestReviewSession();
  assert.equal((await fresh.json()).csrf_token, 'fresh-session');
  assert.equal(calls, 2);
});
