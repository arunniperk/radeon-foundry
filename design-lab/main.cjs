'use strict';

const { app, BrowserWindow, ipcMain, Menu } = require('electron');
const fs = require('node:fs');
const { readFile, readdir, writeFile } = fs.promises;
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const index = path.join(__dirname, 'index.html');
const staged = process.env.RF_CORE_STAGE === '1';
const keyFile = path.join(app.getPath('home'), staged ? '.local/share/rf-core/service/key' : '.local/share/rf-launcher/key');
const localPort = staged ? 11440 : 11438;
const capture = process.env.RF_LAB_CAPTURE;
const device = '/sys/bus/pci/devices/0000:0d:00.0';
const statusRoute = '/core/v1/status';
const downloadsRoute = '/core/v1/downloads';
let setupPending = true;
let win;
let chatController;

// Older services can return upstream labels in otherwise public metadata.
function display(value) {
  if (typeof value !== 'string') return value;
  return value.replace(/caldera(?: \/ basalt| STQ)?|basalt/gi, 'RF HIP STQ')
    .replace(/tempest/gi, 'RF HIP Coding')
    .replace(/saloqt(?: \/ rdna4-amd-infer)?|rdna4-amd-infer/gi, 'RF HIP DSpark')
    .replace(/rdna boosts(?: \/ llama\.cpp)?/gi, 'RF HIP Accelerated')
    .replace(/exllamav3(?: \/ tabbyapi)?|(?:RF HIP )?exl3/gi, 'RF HIP Vector')
    .replace(/tabbyapi/gi, 'RF Serving').replace(/llama\.cpp|llama-server/gi, 'RF HIP Standard')
    .replace(/polystrata/gi, 'RF HIP Unified').replace(/strata ncx/gi, 'RF HIP Streaming').replace(/strata/gi, 'RF HIP Hybrid')
    .replace(/valinor/gi, 'RF HIP Adaptive').replace(/octaquanta/gi, 'RF HIP Lattice')
    .replace(/mofumofu/gi, 'RF HIP MoE').replace(/kvmem/gi, 'RF Memory');
}

async function sensor(file, scale = 1) {
  const raw = await readFile(file, 'utf8').catch(() => '');
  return raw.trim() && Number.isFinite(Number(raw)) ? Number(raw) / scale : null;
}

async function gpuStats() {
  const monitors = await readdir(`${device}/hwmon`).catch(() => []);
  const hwmon = monitors.find(name => /^hwmon\d+$/.test(name));
  const hw = (name, scale) => hwmon ? sensor(`${device}/hwmon/${hwmon}/${name}`, scale) : null;
  const [used, total, temp, power, busy, memory] = await Promise.all([
    sensor(`${device}/mem_info_vram_used`, 1048576),
    sensor(`${device}/mem_info_vram_total`, 1048576),
    hw('temp1_input', 1000), hw('power1_average', 1e6),
    sensor(`${device}/gpu_busy_percent`), readFile('/proc/meminfo', 'utf8').catch(() => '')
  ]);
  const available = memory.match(/^MemAvailable:\s+(\d+)/m);
  return {
    vram_mib: used, total_mib: total, temp_c: temp,
    power_w: power ?? await hw('power1_input', 1e6), busy_pct: busy,
    ram_available_mib: available ? Number(available[1]) / 1024 : null
  };
}

async function request(route, payload, signal) {
  const key = await readFile(keyFile, 'utf8').catch(() => '');
  if (!key.trim()) throw new Error('Local Foundry authentication unavailable');
  const response = await fetch(`http://127.0.0.1:${localPort}${route}`, {
    method: payload ? 'POST' : 'GET', redirect: 'error', signal,
    headers: {
      Authorization: `Bearer ${key.trim()}`, 'Content-Type': 'application/json',
      ...(route === '/v1/chat/completions' ? { 'X-Foundry-Active-Only': '1' } : {})
    },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    await response.body?.cancel();
    if (route === statusRoute && [404, 405].includes(response.status)) return null;
    throw new Error(`Foundry ${route} failed (HTTP ${response.status})`);
  }
  return response;
}

async function json(route, payload) {
  const response = await request(route, payload, AbortSignal.timeout(payload ? 300000 : 5000));
  return response.json();
}

async function coreStatus() {
  const response = await request(statusRoute, undefined, AbortSignal.timeout(5000));
  if (!response) return null;
  const { version, active, route, policy, reason, window } = await response.json();
  if (version !== 1 || (active !== null && typeof active !== 'string') ||
      ![route, policy, reason].every(v => typeof v === 'string') ||
      !Number.isSafeInteger(window) || window < 0) throw new Error('Invalid Core status');
  return { active, route: display(route), policy: display(policy), reason: display(reason), window };
}

const profileIds = new Set(['standard', 'speed', 'quality', 'long']);
const validTarget = id => typeof id === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(id);

async function downloadState(id, profile) {
  const response = await request(downloadsRoute, id ? { id, profile } : undefined, AbortSignal.timeout(5000));
  const { engines, models, busy, active, message, error, updates } = await response.json();
  const strings = (...fields) => fields.every(v => typeof v === 'string');
  const bytes = n => Number.isSafeInteger(n) && n >= 0;
  if (!Array.isArray(engines) || !Array.isArray(models) || typeof busy !== 'boolean' ||
      !strings(active, message, error)) throw new Error('Invalid download status');
  let summary;
  if (updates !== undefined) {
    const { checking, checked_at, changed_engines, unavailable, app } = updates;
    if (typeof checking !== 'boolean' || ![checked_at, changed_engines, unavailable].every(bytes) || !strings(app))
      throw new Error('Invalid update summary');
    summary = { checking, checked_at, changed_engines, unavailable, app: display(app) };
  }
  return {
    busy, active, message: display(message), error: display(error), updates: summary,
    engines: engines.map(({ name, ready }) => {
      if (!strings(name) || typeof ready !== 'boolean') throw new Error('Invalid engine');
      return { name: display(name), ready };
    }),
    models: models.map(({ id, name, format, bytes: total, missing_bytes, ready, url, engine, engine_ready, profile, profiles, upstream }) => {
      if (!strings(id, name, format, url) || !validTarget(id) || ['engines','updates'].includes(id) ||
          (upstream !== undefined && !['current','changed','unknown','checking'].includes(upstream)) ||
          !bytes(total) || !bytes(missing_bytes) || typeof ready !== 'boolean') {
        throw new Error('Invalid download');
      }
      let options;
      if (profile !== undefined || profiles !== undefined) {
        const seen = new Set();
        if (!Array.isArray(profiles)) throw new Error('Invalid profiles');
        options = profiles.map(({ id, name, description, window }) => {
          if (!profileIds.has(id) || seen.has(id) || !strings(name, description) || !bytes(window))
            throw new Error('Invalid profile');
          seen.add(id);
          return { id, name: display(name), description: display(description), window };
        });
        if (!seen.has(profile)) throw new Error('Invalid saved profile');
      }
      return { id, profile, profiles: options, upstream, name: display(name), format: display(format), bytes: total, missing_bytes, ready, url,
        engine: display(typeof engine === 'string' ? engine : 'RF HIP'), engine_ready: engine_ready === true };
    })
  };
}

async function downloads(id, profile) {
  if (!staged) return null;
  if (profile !== undefined && (!profileIds.has(profile) || !validTarget(id) || ['engines','updates'].includes(id)))
    throw new Error('Invalid profile request');
  if (id !== undefined) {
    if (!validTarget(modelId(id))) throw new Error('Invalid download target');
    return downloadState(id, profile);
  }
  const state = await downloadState();
  // Wait for Core to accept work. Never replay a POST after an ambiguous failure.
  if (!setupPending || state.busy) return state;
  setupPending = false;
  if (state.engines.every(engine => engine.ready)) return state;
  try {
    return await downloadState('engines');
  } catch {
    return { ...state, error: 'Could not confirm engine setup. Check progress before retrying.' };
  }
}

async function snapshot() {
  const [catalog, monitor, gpu, status] = await Promise.all([
    json('/v1/models'), json('/monitor'), gpuStats(), coreStatus().catch(() => null)
  ]);
  if (!Array.isArray(catalog.data) || !monitor || typeof monitor !== 'object') {
    throw new Error('Invalid Foundry snapshot');
  }
  const core = status && status.active === monitor.active ? status : null;
  if (Array.isArray(monitor.events)) monitor.events = monitor.events.map(display);
  if (typeof monitor.current?.state === 'string') monitor.current.state = display(monitor.current.state);
  const models = catalog.data.map(model => ({ ...model, name: display(model.name),
    ...(typeof model.engine === 'string' && { engine: display(model.engine) }) }));
  return { models, monitor, gpu, core };
}

function modelId(model) {
  if (typeof model !== 'string' || !model.trim()) throw new Error('Model required');
  return model;
}

async function load(model, windowK, standard=false) {
  if (windowK !== undefined && ![32, 64, 128, 256].includes(windowK)) {
    throw new Error('Unsupported context size');
  }
  const payload = { model: modelId(model), window: windowK };
  const core = await coreStatus();
  if (standard) {
    if (standard !== true || !staged || !core || windowK !== 32 ||
        !['qwen4-35b','muse-glimmer-30b'].includes(model)) throw new Error('Invalid profile for this model or context');
    payload.standard = true;
  }
  const state = core ?? await json('/monitor');
  if (state?.active !== null) throw new Error('Unload the active model before switching model or context.');
  if (core) payload.idle_only = true;
  return json('/load', payload);
}

async function streamChat(frame, response, signal) {
  let finished = false;
  function emit(packet) {
    if (packet.error) throw new Error('Foundry reported a generation error');
    const choice = packet.choices?.[0];
    if (!choice) return; // Usage-only event
    if (choice.finish_reason === 'error') throw new Error('Generation failed');
    if (choice.finish_reason != null) finished = true;
    const delta = choice.delta ?? choice.message ?? {};
    const text = delta.content ?? '';
    const reasoning = delta.reasoning_content ?? delta.reasoning ?? '';
    if (typeof text !== 'string' || typeof reasoning !== 'string') throw new Error('Invalid chat delta');
    signal.throwIfAborted();
    if (text || reasoning) frame.send('foundry:delta', { text, reasoning });
  }

  if (response.headers.get('content-type')?.includes('application/json')) {
    const packet = await response.json();
    emit(packet);
    if (!packet.choices?.length) throw new Error('Invalid chat response');
    return;
  }

  let buffer = '';
  function event(block) {
    const data = block.split(/\r?\n/).filter(line => line.startsWith('data:'))
      .map(line => line.slice(5).trimStart()).join('\n').trim();
    if (data === '[DONE]') return true;
    if (data) emit(JSON.parse(data));
    return false;
  }
  for await (const chunk of response.body.pipeThrough(new TextDecoderStream())) {
    buffer += chunk;
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop();
    for (const block of blocks) if (event(block)) return;
  }
  signal.throwIfAborted();
  if (!event(buffer) && !finished) throw new Error('Chat stream ended unexpectedly');
}

async function chat(frame, { model, messages, max_tokens, temperature, top_p, rf_default_temperature }) {
  if (chatController) throw new Error('A chat is already running');
  if (!Array.isArray(messages) || !messages.length ||
      (top_p !== undefined && (!Number.isFinite(top_p) || top_p < 0.05 || top_p > 1)) ||
      (max_tokens !== undefined && (!Number.isSafeInteger(max_tokens) || max_tokens < 1)) ||
      (temperature !== undefined && !Number.isFinite(temperature))) throw new Error('Invalid chat options');
  const payload = {
    model: modelId(model), max_tokens, temperature, stream: true,
    ...(temperature > 0 && top_p !== undefined ? {top_p} : {}),
    ...(process.env.RF_CORE_STAGE === '1' && rf_default_temperature === true ? {rf_default_temperature:true} : {}),
    messages: messages.map(({ role, content }) => {
      if (!['system', 'user', 'assistant', 'developer'].includes(role) || typeof content !== 'string') {
        throw new Error('Invalid chat message');
      }
      return { role, content };
    })
  };
  chatController = new AbortController();
  const { signal } = chatController;
  try {
    const response = await request('/v1/chat/completions', payload, signal);
    await streamChat(frame, response, signal);
  } finally {
    chatController = undefined;
  }
}

async function localServer(action = 'status') {
  if (staged) {
    if (action === 'connect' && path.isAbsolute(process.env.RF_CONNECT_PANEL || '')) {
      const child = require('node:child_process').spawn('/usr/bin/python3', ['-B',process.env.RF_CONNECT_PANEL,'--settings'], {detached:true, stdio:'ignore'});
      child.unref();
    } else if (action !== 'status') throw new Error('Invalid server request');
    return {port:localPort,connect:true};
  }
  if (!['status', 'confirm-start', 'stop'].includes(action)) throw new Error('Invalid server request');
  const run = verb => new Promise(resolve => require('node:child_process').execFile(
    '/usr/bin/systemctl', ['--user', verb, 'rf-laptop.service'], { timeout: 8000 },
    (error, stdout) => resolve(error ? '' : stdout.trim() || 'ok')));
  if (action !== 'status' && !await run(action === 'stop' ? 'stop' : 'start'))
    throw new Error('Could not update the laptop bridge. Check the local service.');
  const status = await run('is-active');
  return { enabled: status === 'active', port: localPort };
}

function register(name, handler) {
  ipcMain.handle(`foundry:${name}`, (event, ...args) => {
    const frame = event.senderFrame;
    if (!win || win.isDestroyed() || event.sender !== win.webContents ||
        !frame || frame !== win.webContents.mainFrame || frame.url !== pathToFileURL(index).href) {
      throw new Error('Unauthorized Foundry request');
    }
    return handler(frame, ...args);
  });
}

async function start() {
  Menu.setApplicationMenu(null);
  win = new BrowserWindow({
    width: 1420, height: 880, minWidth: 1050, minHeight: 700, frame: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'), sandbox: true, contextIsolation: true,
      nodeIntegration: false, devTools: false, webSecurity: true, webviewTag: false
    }
  });
  const contents = win.webContents;
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  for (const name of ['will-navigate', 'will-frame-navigate', 'will-redirect', 'will-attach-webview']) {
    contents.on(name, event => event.preventDefault());
  }
  contents.session.setPermissionRequestHandler((_wc, _permission, reply) => reply(false));
  contents.session.setPermissionCheckHandler(() => false);
  contents.session.on('will-download', event => event.preventDefault());
  const assets = new Set([pathToFileURL(index).href, pathToFileURL(path.join(__dirname, 'app.js')).href]);
  contents.session.webRequest.onBeforeRequest((details, reply) => {
    reply({ cancel: !assets.has(details.url) && !details.url.startsWith('data:') });
  });
  const cancel = () => chatController?.abort();
  contents.on('did-start-navigation', cancel);
  contents.on('render-process-gone', cancel);
  win.on('closed', cancel);
  register('snapshot', snapshot);
  register('server', (_frame, action) => localServer(action));
  register('downloads', (_frame, id, profile) => downloads(id, profile));
  register('load', (_frame, model, windowK, standard) => load(model, windowK, standard));
  register('unload', () => json('/stop', {}));
  register('chat', chat);
  register('cancel', cancel);
  await win.loadFile(index);
  if (capture) {
    await new Promise(resolve => setTimeout(resolve, 2000));
    const image = await contents.capturePage();
    if (image.isEmpty()) throw new Error('Empty window capture');
    await writeFile(capture, image.toPNG());
    app.quit();
  }
}

// A separate session without the Design Lab preload or any RF Core IPC.
const webPort = Number(process.env.RF_WEBUI_PORT);
async function openWebUI() {
  if (!Number.isInteger(webPort) || webPort < 1024 || webPort > 65535) throw Error('Invalid local port');
  const origin = `http://127.0.0.1:${webPort}`;
  Menu.setApplicationMenu(null);
  win = new BrowserWindow({width:1320,height:850,title:'Radeon Foundry · Open WebUI',
    webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false,webSecurity:true,webviewTag:false}});
  const contents = win.webContents;
  contents.setWindowOpenHandler(() => ({ action:'deny' }));
  for (const name of ['will-navigate','will-redirect']) {
    contents.on(name, (event,url) => { if (new URL(url).origin !== origin) event.preventDefault(); });
  }
  contents.session.setPermissionRequestHandler((_wc,_permission,reply)=>reply(false));
  contents.session.setPermissionCheckHandler(()=>false);
  await win.loadURL(origin);
  if (capture) {
    await new Promise(resolve => setTimeout(resolve, 2500));
    await writeFile(capture,(await contents.capturePage()).toPNG());
    app.quit();
  }
}
if (webPort && !capture) {
  const dir=path.join(app.getPath('appData'),`rf-open-webui-${webPort}`);
  fs.mkdirSync(dir,{recursive:true,mode:0o700});
  app.setPath('userData',dir);
}
// Give captures their own Chromium profile and singleton lock.
if (capture) {
  if (!path.isAbsolute(capture) || !/\.png$/i.test(capture)) throw new Error('Expected an absolute PNG path');
  const profile = fs.mkdtempSync(path.join(app.getPath('temp'), 'rf-lab-'));
  app.setPath('userData', profile);
  app.once('quit', () => fs.rmSync(profile, { recursive: true, force: true }));
}
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!win || win.isDestroyed()) return;
    if (win.isMinimized()) win.restore();
    win.show();
    win.focus();
  });
  app.on('window-all-closed', () => app.quit());
  app.whenReady().then(webPort ? openWebUI : start).catch(error => {
    console.error('Design Lab startup or capture failed:', error.message);
    app.exit(1);
  });
}
