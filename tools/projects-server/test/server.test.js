import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import http from 'node:http';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

import { createServer } from '../server.js';

const run = promisify(execFile);
const SERVER = fileURLToPath(new URL('../server.js', import.meta.url));
const READER_CLI = fileURLToPath(new URL('../../projects-reader/cli.js', import.meta.url));
const LIVE_ROOT = fileURLToPath(new URL('../../../', import.meta.url));
// Spare ports for tests. Never 4611 or 4612 (owner's omboard).
const PORT_LIVE = 4621;
const PORT_FIXTURE = 4622;
const PORT_SECURITY = 4623;
const PORT_CLI = 4624;

const card = (now) => `# Projects

## alpha
Product: Alpha application.

### alpha / live-view   [active]
Goal: See every project.
Why: One page.
Done when: The page lists every card.
Now: ${now} \u00b7 Needs you: nothing
Updated: 2026-12-16
`;

function request(port, { method = 'GET', url = '/api/v1/board', headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request({ host: '127.0.0.1', port, method, path: url, headers }, (res) => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', (chunk) => { body += chunk; });
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body }));
    });
    req.on('error', reject);
    req.end();
  });
}

async function start(options) {
  const server = createServer(options);
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(options.port, '127.0.0.1', resolve);
  });
  return server;
}

const stop = (server) => new Promise((resolve) => server.close(resolve));

test('D2: /api/v1/board deep-equals the reader CLI on the live workspace', async () => {
  const server = await start({ root: LIVE_ROOT, port: PORT_LIVE });
  try {
    const { stdout } = await run(process.execPath, [READER_CLI]);
    const res = await request(PORT_LIVE);
    assert.equal(res.status, 200);
    assert.match(res.headers['content-type'], /^application\/json/);
    assert.deepEqual(JSON.parse(res.body), JSON.parse(stdout));
  } finally {
    await stop(server);
  }
});

test('health returns ok and the schema version', async () => {
  const server = await start({ root: LIVE_ROOT, port: PORT_LIVE });
  try {
    const res = await request(PORT_LIVE, { url: '/api/v1/health' });
    assert.equal(res.status, 200);
    assert.deepEqual(JSON.parse(res.body), { ok: true, version: 1 });
  } finally {
    await stop(server);
  }
});

test('D3: an edit to PROJECTS.md shows on the next request without a restart', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'projects-server-'));
  await writeFile(path.join(root, 'PROJECTS.md'), card('First text.'));
  const server = await start({ root, port: PORT_FIXTURE });
  try {
    const first = JSON.parse((await request(PORT_FIXTURE)).body);
    assert.equal(first.cards.length, 1);
    assert.match(JSON.stringify(first), /First text\./);
    await writeFile(path.join(root, 'PROJECTS.md'), card('Second text.'));
    const second = JSON.parse((await request(PORT_FIXTURE)).body);
    assert.match(JSON.stringify(second), /Second text\./);
    assert.doesNotMatch(JSON.stringify(second), /First text\./);
  } finally {
    await stop(server);
    await rm(root, { recursive: true, force: true });
  }
});

test('D4: Host, method, path and CORS rules', async () => {
  const origins = new Set(['http://localhost:5173']);
  const server = await start({ root: LIVE_ROOT, port: PORT_SECURITY, origins });
  try {
    const goodHosts = [`127.0.0.1:${PORT_SECURITY}`, `localhost:${PORT_SECURITY}`];
    for (const host of goodHosts) {
      assert.equal((await request(PORT_SECURITY, { url: '/api/v1/health', headers: { Host: host } })).status, 200);
    }
    for (const host of ['evil.example', `evil.example:${PORT_SECURITY}`, '127.0.0.1:1', 'localhost']) {
      const res = await request(PORT_SECURITY, { url: '/api/v1/health', headers: { Host: host } });
      assert.ok(res.status >= 400 && res.status < 500, `Host ${host} gave ${res.status}`);
    }

    const post = await request(PORT_SECURITY, { method: 'POST' });
    assert.equal(post.status, 405);
    assert.equal(post.headers.allow, 'GET');
    assert.equal((await request(PORT_SECURITY, { url: '/nope' })).status, 404);
    assert.equal((await request(PORT_SECURITY, { url: '/api/v1/boards' })).status, 404);

    const none = await request(PORT_SECURITY);
    assert.equal(none.headers['access-control-allow-origin'], undefined);
    const unlisted = await request(PORT_SECURITY, { headers: { Origin: 'http://evil.example' } });
    assert.equal(unlisted.headers['access-control-allow-origin'], undefined);
    const prefix = await request(PORT_SECURITY, { headers: { Origin: 'http://localhost:51730' } });
    assert.equal(prefix.headers['access-control-allow-origin'], undefined);
    const listed = await request(PORT_SECURITY, { headers: { Origin: 'http://localhost:5173' } });
    assert.equal(listed.headers['access-control-allow-origin'], 'http://localhost:5173');
    assert.notEqual(listed.headers['access-control-allow-origin'], '*');
  } finally {
    await stop(server);
  }
});

test('a wildcard in the origin list is ignored, so * is never sent', async () => {
  const { parseOrigins } = await import('../server.js');
  const server = await start({ root: LIVE_ROOT, port: PORT_SECURITY, origins: parseOrigins('*, http://a.example') });
  try {
    const res = await request(PORT_SECURITY, { headers: { Origin: 'http://b.example' } });
    assert.equal(res.headers['access-control-allow-origin'], undefined);
    const ok = await request(PORT_SECURITY, { headers: { Origin: 'http://a.example' } });
    assert.equal(ok.headers['access-control-allow-origin'], 'http://a.example');
  } finally {
    await stop(server);
  }
});

test('the start command listens on 127.0.0.1 with --port and stops cleanly', async () => {
  const child = spawn(process.execPath, [SERVER, '--port', String(PORT_CLI), '--root', LIVE_ROOT], { stdio: 'pipe' });
  try {
    await new Promise((resolve, reject) => {
      child.once('error', reject);
      child.once('exit', (code) => reject(new Error(`server exited early: ${code}`)));
      child.stdout.on('data', (chunk) => { if (String(chunk).includes('listening')) resolve(); });
    });
    const res = await request(PORT_CLI, { url: '/api/v1/health' });
    assert.equal(res.status, 200);
  } finally {
    child.removeAllListeners('exit');
    child.kill();
    await new Promise((resolve) => (child.exitCode !== null ? resolve() : child.once('exit', resolve)));
  }
});
