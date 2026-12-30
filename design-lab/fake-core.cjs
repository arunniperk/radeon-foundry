'use strict';
// One disposable, stateful HTTP service per client test. No desktop or model dependencies.
const http = require('node:http');
const assert = require('node:assert/strict');
const model = { id: 'qwen4-35b', name: 'Qwen4 35B A3B', engine: 'Caldera' };
const messages = [{ role: 'user', content: 'Hello π' }];

async function fakeCore({ holdStream = false, standard = false, sampling = false } = {}) {
  let active = null;
  let profile = 'standard', checking = false;
  const calls = [];
  const server = http.createServer(async (req, res) => {
    const json = value => {
      res.setHeader('Content-Type', 'application/json');
      res.end(JSON.stringify(value));
    };
    try {
      assert.equal(req.headers.authorization, 'Bearer offline-fixture');
      let raw = '';
      for await (const chunk of req.setEncoding('utf8')) raw += chunk;
      const body = raw ? JSON.parse(raw) : undefined;
      const route = `${req.method} ${req.url}`;
      calls.push(route);
      switch (route) {
        case 'GET /v1/models': return json({ data: [model] });
        case 'GET /monitor': return json({ active, contexts: { [model.id]: 32768 }, events: ['Strata idle'],
          current: active ? { state: 'Caldera ready' } : null });
        case 'GET /core/v1/status': return json({ version: 1, active, window: active ? 32 : 0,
          route: active ? 'Caldera / Basalt' : 'idle', policy: 'auto', reason: 'llama.cpp unavailable' });
        case 'POST /core/v1/downloads':
        case 'GET /core/v1/downloads':
          if (body?.id === 'updates') {
            assert.deepEqual(body, {id: 'updates'});
            checking = true;
          } else if (body) {
            assert.deepEqual(body, {id: model.id, profile: body.profile});
            profile = body.profile;
          }
          return json({ busy: false, active: '', message: '', error: '',
          updates: { checking, checked_at: 1700000000, changed_engines: 1, unavailable: 2, app: 'current', extra: 'private' },
          engines: [{ name: 'ExLlamaV3 / TabbyAPI', ready: true }], models: [{ ...model,
            profile, upstream: checking ? 'checking' : 'changed',
            profiles: Object.entries({standard:'Standard', speed:'Maximum Speed', quality:'Maximum Quality', long:'Long Context'})
              .map(([id,name]) => ({id, name, description: 'Caldera', window: id === 'long' ? 128 : 32, extra: 'private'})),
            format: 'GGUF', ready: true, bytes: 128, missing_bytes: 0, url: 'https://huggingface.co/example/m' }] });
        case 'POST /load':
          assert.equal(active, null);
          assert.deepEqual(body, { model: model.id, idle_only: true, window: 32, ...(standard && {standard:true}) });
          active = model.id;
          return json({ active });
        case 'POST /v1/chat/completions': {
          assert.equal(active, model.id);
          assert.equal(req.headers['x-foundry-active-only'], '1');
          assert.deepEqual(body, { model: active, messages, stream: true, max_tokens: 128, temperature: 0, ...(sampling && {temperature:0.7,top_p:0.85}) });
          res.writeHead(200, { 'Content-Type': 'text/event-stream' });
          res.write('data: {"choices":[{"delta":{"reasoning_content":"thinking"}}]}\r\n\r\n');
          if (holdStream) return;
          const packet = Buffer.from('data: {"choices":[{"delta":{"content":"π"}}]}\n\n');
          const split = packet.indexOf('π') + 1;
          res.write(packet.subarray(0, split));
          setImmediate(() => {
            res.write(packet.subarray(split));
            res.end('data: {"choices":[{"delta":{"content":"!"},"finish_reason":"stop"}]}\n\n' +
              'data: {"choices":[],"usage":{"completion_tokens":2}}\n\ndata: [DONE]\n\n');
          });
          return;
        }
        case 'POST /stop':
          assert.equal(active, model.id);
          assert.deepEqual(body, {});
          active = null;
          return json({ active });
        default: assert.fail(`Unexpected request: ${route}`);
      }
    } catch (error) {
      res.statusCode = 400;
      json({ error: { message: error.message } });
    }
  });
  await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
  return { calls, port: server.address().port, close() { server.close(); server.closeAllConnections(); } };
}

module.exports = { fakeCore, messages };
// Rust holds stdin open for the lifetime of the test, including panic cleanup.
if (require.main === module) fakeCore().then(core => {
  process.stdin.on('end', core.close).resume();
  console.log(core.port);
});
