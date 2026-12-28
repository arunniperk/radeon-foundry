'use strict';

const { app, BrowserWindow, ipcMain, Menu } = require('electron');
const fs = require('node:fs');
const { readFile, readdir, writeFile } = fs.promises;
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const index = path.join(__dirname, 'index.html');
const keyFile = path.join(app.getPath('home'), '.local/share/rf-launcher/key');
const capture = process.env.RF_LAB_CAPTURE;
const device = '/sys/bus/pci/devices/0000:0d:00.0';
let win;
let chatController;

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
  const response = await fetch(`http://127.0.0.1:11438${route}`, {
    method: payload ? 'POST' : 'GET', redirect: 'error', signal,
    headers: { Authorization: `Bearer ${key.trim()}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    await response.body?.cancel();
    throw new Error(`Foundry ${route} failed (HTTP ${response.status})`);
  }
  return response;
}

async function json(route, payload) {
  const response = await request(route, payload, AbortSignal.timeout(payload ? 300000 : 5000));
  return response.json();
}

async function snapshot() {
  const [catalog, monitor, gpu] = await Promise.all([json('/v1/models'), json('/monitor'), gpuStats()]);
  if (!Array.isArray(catalog.data) || !monitor || typeof monitor !== 'object') {
    throw new Error('Invalid Foundry snapshot');
  }
  return { models: catalog.data, monitor, gpu };
}

function modelId(model) {
  if (typeof model !== 'string' || !model.trim()) throw new Error('Model required');
  return model;
}

function load(model, windowK) {
  if (windowK !== undefined && ![32, 64, 128, 256].includes(windowK)) {
    throw new Error('Unsupported context size');
  }
  return json('/load', { model: modelId(model), window: windowK });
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

async function chat(frame, { model, messages, max_tokens, temperature }) {
  if (chatController) throw new Error('A chat is already running');
  if (!Array.isArray(messages) || !messages.length ||
      (max_tokens !== undefined && (!Number.isSafeInteger(max_tokens) || max_tokens < 1)) ||
      (temperature !== undefined && !Number.isFinite(temperature))) throw new Error('Invalid chat options');
  const payload = {
    model: modelId(model), max_tokens, temperature, stream: true,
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
  register('load', (_frame, model, windowK) => load(model, windowK));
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
  app.whenReady().then(start).catch(error => {
    console.error('Design Lab startup or capture failed:', error.message);
    app.exit(1);
  });
}
