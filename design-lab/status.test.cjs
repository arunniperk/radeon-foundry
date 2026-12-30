'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(`${__dirname}/main.cjs`, 'utf8');
const idle = { version: 1, active: null, route: 'idle', reason: '', policy: 'auto', window: 0 };

// Exercise the main-process handlers without desktop, device or network access.
function fixture(status, active = null, downloadResponses) {
  const calls = [];
  const app = { getPath: () => '/fixture', requestSingleInstanceLock: () => false, quit() {} };
  const promises = { readdir: async () => [], readFile: async file => file.endsWith('/key') ? 'fixture' : '' };
  const client = vm.runInNewContext(`${source}\n;({ snapshot, load, downloads, localServer })`, {
    process: { env: { RF_CORE_STAGE: downloadResponses ? '1' : '0' } }, __dirname, AbortSignal,
    require: name => name === 'node:child_process' ? {execFile: (cmd,args,opts,cb)=>{
      calls.push([cmd,...args]); cb(null,'active');
    }} : name === 'electron' ? { app } : name === 'node:fs' ? { promises } : require(name),
    fetch: async (url, options) => {
      const path = new URL(url).pathname;
      calls.push({ path, url, ...options });
      const value = path === '/core/v1/downloads' ? downloadResponses.shift() :
        { '/core/v1/status': status, '/monitor': { active }, '/v1/models': { data: [] }, '/load': {} }[path];
      assert.ok(value);
      return { ok: typeof value !== 'number', status: value, json: async () => value };
    }
  });
  return { ...client, calls };
}

const catalog = {
  busy: false, active: '', message: '', error: '', extra: 'private',
  engines: [{name: 'CPU', ready: false}],
  models: [{id: 'm', name: 'Model', format: 'GGUF', bytes: 1024, missing_bytes: 512,
    ready: false, url: 'https://huggingface.co/example/model', extra: 'private'}]
};

test('Local Server reads status and requires a confirmed start for the fixed laptop service', async () => {
  const staged=fixture(idle,null,[]);
  assert.equal((await staged.localServer()).port,11440);
  await assert.rejects(staged.localServer('confirm-start'), /Invalid server request/);
  assert.equal(staged.calls.length,0);
  const f=fixture(idle);
  await f.localServer();
  await assert.rejects(f.localServer('start'), /Invalid server request/);
  await f.localServer('confirm-start');
  await f.localServer('stop');
  assert.deepEqual(f.calls.map(c=>c[2]),['is-active','start','is-active','stop','is-active']);
  assert.ok(f.calls.every(c=>c[3]==='rf-laptop.service'));
});

test('legacy client never contacts downloads, even for an explicit request', async () => {
  const f = fixture(idle);
  assert.equal(await f.downloads(), null);
  assert.equal(await f.downloads('m'), null);
  assert.equal(f.calls.length, 0);
});

test('staged startup waits for availability, starts engines once, and requires explicit model selection', async () => {
  const busy = { ...catalog, busy: true, active: 'm' };
  const f = fixture(idle, null, [404, busy, catalog, catalog, catalog, busy]);
  await assert.rejects(f.downloads(), /404/);
  assert.equal((await f.downloads()).active, 'm');
  const state = await f.downloads();
  assert.equal(state.models[0].missing_bytes, 512);
  assert.doesNotMatch(JSON.stringify(state), /private|fixture/);
  await f.downloads();
  assert.deepEqual(f.calls.map(c => c.method), ['GET','GET','GET','POST','GET']);
  assert.deepEqual(JSON.parse(f.calls[3].body), { id: 'engines' });
  await assert.rejects(f.downloads({id: 'm'}), /Model required/);
  assert.equal((await f.downloads('m')).busy, true);
  assert.deepEqual(JSON.parse(f.calls.at(-1).body), { id: 'm' });
  for (const call of f.calls) {
    assert.equal(call.url, 'http://127.0.0.1:11440/core/v1/downloads');
    assert.equal(call.headers.Authorization, 'Bearer fixture');
  }
});

test('failed engine POST requires explicit retry', async () => {
  const f = fixture(idle, null, [catalog, 500, catalog, catalog]);
  assert.match((await f.downloads()).error, /setup/);
  await f.downloads();
  await f.downloads('engines');
  assert.deepEqual(f.calls.map(c => c.method), ['GET','POST','GET','POST']);
});

test('authenticated status exposes only display fields', async () => {
  const f = fixture({ ...idle, active: 'm', window: 32, route: 'cpu', reason: 'GPU busy', extra: 'private' }, 'm');
  const { core } = await f.snapshot();
  const get = f.calls.find(c => c.path === '/core/v1/status');
  assert.equal(get.method, 'GET');
  assert.equal(get.headers.Authorization, 'Bearer fixture');
  assert.deepEqual({ ...core }, { active: 'm', window: 32, route: 'cpu', reason: 'GPU busy', policy: 'auto' });
  await assert.rejects(f.load('other', 32), /Unload/);
  assert.ok(f.calls.every(c => c.method === 'GET'));
});

test('loads request idle_only on v1; missing endpoint preserves legacy payload', async () => {
  for (const status of [idle, 404, 405]) {
    const f = fixture(status);
    await f.load('m', 32);
    const post = f.calls.at(-1);
    assert.equal(post.path, '/load');
    assert.deepEqual(JSON.parse(post.body), { model: 'm', window: 32, ...(status === idle && { idle_only: true }) });
  }
});

test('stale status stays out of the UI; errors never retry an unguarded load', async () => {
  assert.equal((await fixture(idle, 'other').snapshot()).core, null);
  for (const status of [401, 500, 404, { ...idle, version: 2 }, { ...idle, window: '32' }]) {
    const f = fixture(status, 'other');
    assert.equal((await f.snapshot()).core, null);
    await assert.rejects(f.load('m', 32));
    assert.ok(f.calls.every(c => c.method === 'GET'));
  }
});
