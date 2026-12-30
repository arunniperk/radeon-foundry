'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { readFileSync } = require('node:fs');
const { pathToFileURL } = require('node:url');
const vm = require('node:vm');
const { fakeCore, messages } = require('./fake-core.cjs');

// Only the Electron shell, device files and destination port are virtualized.
async function desktop(port, key = 'offline-fixture') {
  const handlers = new Map();
  const renderer = new EventEmitter();
  const frame = { url: pathToFileURL(`${__dirname}/index.html`).href,
    send: (name, data) => renderer.emit(name, {}, structuredClone(data)) };
  const noop = () => {};
  const contents = { mainFrame: frame, on: noop, setWindowOpenHandler: noop,
    session: { on: noop, setPermissionRequestHandler: noop, setPermissionCheckHandler: noop,
      webRequest: { onBeforeRequest: noop } } };
  let api;
  const electron = {
    app: { getPath: () => '/fixture', requestSingleInstanceLock: () => false, quit: noop },
    Menu: { setApplicationMenu: noop },
    BrowserWindow: class { webContents = contents; isDestroyed() { return false; } on() {} loadFile() {} },
    ipcMain: { handle: (name, fn) => handlers.set(name, fn) },
    ipcRenderer: Object.assign(renderer, { invoke: async (name, ...args) => structuredClone(
      await handlers.get(name)({ sender: contents, senderFrame: frame }, ...args)) }),
    contextBridge: { exposeInMainWorld(name, value) { assert.equal(name, 'foundry'); api = value; } }
  };
  const promises = { readdir: async () => [], readFile: async path =>
    path === '/fixture/.local/share/rf-core/service/key' ? key + '\n' : '' };
  const context = { __dirname, process: { env: { RF_CORE_STAGE: '1' } }, AbortSignal, AbortController,
    TextDecoderStream, require: name => name === 'electron' ? electron : name === 'node:fs' ? { promises } : require(name),
    fetch(url, options) {
      const target = new URL(url);
      assert.equal(target.origin, 'http://127.0.0.1:11440');
      return fetch(`http://127.0.0.1:${port}${target.pathname}`, options);
    } };
  await vm.runInNewContext(readFileSync(`${__dirname}/main.cjs`, 'utf8') + '\nstart()', context);
  vm.runInNewContext(readFileSync(`${__dirname}/preload.cjs`, 'utf8'), { require: context.require });
  return api;
}

test('isolated live Muse stream', {skip: !process.env.RF_TEST_KEY_FILE || !process.env.RF_TEST_PORT}, async () => {
  const api = await desktop(Number(process.env.RF_TEST_PORT), readFileSync(process.env.RF_TEST_KEY_FILE, 'utf8').trim());
  const model = 'muse-glimmer-30b';
  await api.load(model, 32);
  let visible = '';
  const unsubscribe = api.onDelta(({ text }) => { visible += text || ''; });
  try {
    assert.equal((await api.snapshot()).core.route, 'RF HIP Rapid');
    await api.chat({model, messages:[{role:'user',content:'What is 14 times 8? Reply with just the number.'}],
      temperature:0.2, rf_default_temperature:true, max_tokens:1024});
    assert.equal(visible.trim().replace(/\.$/, ''), '112');
  } finally {
    unsubscribe();
    await api.unload();
  }
  assert.equal((await api.snapshot()).core.active, null);
});

test('sampling is optional and malformed values stay out of RF Core', async t=>{
  const core=await fakeCore({sampling:true});t.after(core.close);
  const api=await desktop(core.port);
  const model='qwen4-35b';await api.load(model,32);
  const body={model,messages,max_tokens:128,temperature:0.7};
  for(const top_p of [NaN,0,1.1,'0.5'])await assert.rejects(api.chat({...body,top_p}),/Invalid chat/);
  await api.chat({...body,top_p:0.85});
});

test('preload → registered IPC → RF Core: catalog, guarded load, stream and unload', async t => {
  const core = await fakeCore();
  t.after(core.close);
  const api = await desktop(core.port);
  const idle = await api.snapshot();
  assert.equal(idle.core.active, null);
  const id = idle.models[0].id;
  assert.equal(id, 'qwen4-35b');
  const catalog = await api.downloads();
  assert.equal(catalog.models[0].id, id);
  assert.equal(catalog.engines[0].name, 'RF HIP Vector');
  assert.equal(catalog.error, '');
  assert.equal((await api.load(id, 32)).active, id);
  const loaded = await api.snapshot();
  assert.equal(loaded.core.route, 'RF HIP STQ');
  assert.equal(loaded.core.window, 32);
  assert.doesNotMatch(JSON.stringify([idle, loaded, catalog]), /caldera|basalt|strata|llama|tabbyapi|offline-fixture/i);
  await assert.rejects(api.load(id, 64), /Unload/);
  const deltas = [];
  const unsubscribe = api.onDelta(({ text, reasoning }) => deltas.push([text, reasoning]));
  await api.chat({ model: id, messages, max_tokens: 128, temperature: 0 });
  unsubscribe();
  assert.deepEqual(deltas, [['', 'thinking'], ['π', ''], ['!', '']]);
  await api.unload();
  assert.equal((await api.snapshot()).core.active, null);
  assert.deepEqual(core.calls.filter(c => c.startsWith('POST')), ['POST /load', 'POST /v1/chat/completions', 'POST /stop']);
});

test('Downloads validates profiles and refreshes through isolated IPC', async t => {
  const core = await fakeCore();
  t.after(core.close);
  const api = await desktop(core.port);
  const id = 'qwen4-35b';
  for (const args of [[id, 'fast'], [id, {}], [id, null], ['updates','long'], ['engines','speed'], [undefined,'quality'], ['../m','standard']])
    await assert.rejects(api.downloads(...args), /Invalid profile/);
  assert.equal(core.calls.length, 0);
  for (const profile of ['speed','quality','long','standard']) {
    const state = await api.downloads(id, profile);
    assert.equal(state.models[0].profile, profile);
    assert.equal((await api.downloads()).models[0].profile, profile);
    assert.equal(state.models[0].profiles[3].window, 128);
    assert.equal(state.models[0].upstream, 'changed');
    assert.doesNotMatch(JSON.stringify(state), /private|caldera/i);
  }
  const state = await api.downloads('updates');
  assert.equal(state.models[0].upstream, 'checking');
  assert.deepEqual(state.updates, {checking:true, checked_at:1700000000, changed_engines:1, unavailable:2, app:'current'});
});

test('Standard override is guarded and exclusive to 32K loads', async t => {
  const core = await fakeCore({standard:true});
  t.after(core.close);
  const api = await desktop(core.port);
  await assert.rejects(api.load('qwen4-35b',64,true),/Invalid profile/);
  await assert.rejects(api.load('qwen4-35b',32,2),/Invalid profile/);
  await assert.rejects(api.load('gemma4-26b',32,true),/Invalid profile/);
  assert.equal((await api.load('qwen4-35b',32,true)).active,'qwen4-35b');
  await api.unload();
  assert.deepEqual(core.calls.filter(c=>c.startsWith('POST')),['POST /load','POST /stop']);
});

test('Stop cancels an in-flight stream without unloading the model', { timeout: 5000 }, async t => {
  const core = await fakeCore({ holdStream: true });
  t.after(core.close);
  const api = await desktop(core.port);
  const { active: model } = await api.load('qwen4-35b', 32);
  const deltas = [];
  const unsubscribe = api.onDelta(({ reasoning }) => {
    deltas.push(reasoning);
    api.cancel();
  });
  await assert.rejects(api.chat({ model, messages, max_tokens: 128, temperature: 0 }), { name: 'AbortError' });
  unsubscribe();
  assert.deepEqual(deltas, ['thinking']);
  assert.equal((await api.snapshot()).core.active, model);
  assert.ok(!core.calls.includes('POST /stop'));
  await api.unload();
});
