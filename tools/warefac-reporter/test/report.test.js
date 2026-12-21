import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';


const run = promisify(execFile);
const ROOT = fileURLToPath(new URL('../../..', import.meta.url));
const REPORT = fileURLToPath(new URL('../report.js', import.meta.url));
const README = fileURLToPath(new URL('../README.md', import.meta.url));
const MONITOR = path.resolve(process.env.WAREFAC_DIR ?? path.join(ROOT, 'products', 'warefac'));

async function setup(t) {
  const dir = await mkdtemp(path.join(os.tmpdir(), 'warefac-reporter-test-'));
  const running = [];
  t.after(async () => {
    for (const stop of running) await stop();
    await rm(dir, { recursive: true, force: true });
  });
  const root = path.join(dir, 'root');
  await mkdir(path.join(root, '.omboard'), { recursive: true });
  const data = path.join(dir, 'reporter');
  const monitorData = path.join(dir, 'monitor');
  await run(process.execPath, [path.join(MONITOR, 'src', 'add-source.js'),
    '--name', 'workspace', '--key-file', path.join(data, 'key'), '--data', monitorData]);
  const key = (await readFile(path.join(data, 'key'), 'utf8')).trim();

  const start = async (port) => {
    const child = spawn(process.execPath,
      [path.join(MONITOR, 'src', 'server.js'), '--port', String(port), '--data', monitorData],
      { env: { ...process.env, WAREFAC_PUBLIC_BOARD: '1', WAREFAC_BOARD_PASSWORD: '' } });
    const exited = once(child, 'exit');
    running.push(async () => { child.kill(); await exited; });
    await once(child.stdout, 'data');
  };
  const report = async (port, args = [], env = {}) => {
    const began = Date.now();
    const urlArgs = env.WAREFAC_URL ? [] : ['--url', `http://127.0.0.1:${port}`];
    const { stdout, stderr } = await run(process.execPath,
      [REPORT, '--root', root, '--data', data, ...urlArgs, ...args], { env: { ...process.env, ...env } });
    assert.ok(!`${stdout}${stderr}`.includes(key), 'the key was printed');
    return { text: stdout.trim(), ms: Date.now() - began };
  };
  const get = async (port, url) => (await fetch(`http://127.0.0.1:${port}${url}`)).json();
  const state = async () => JSON.parse(await readFile(path.join(data, 'state.json'), 'utf8'));
  return { root, data, start, report, get, state };
}

test('the hosted board is the documented default monitor URL', async () => {
  const source = await readFile(REPORT, 'utf8');
  const readme = await readFile(README, 'utf8');
  assert.match(source, /process\.env\.WAREFAC_URL \?\? 'https:\/\/warefac\.dammweb\.com'/);
  assert.match(readme, /WAREFAC_URL` \(default `https:\/\/warefac\.dammweb\.com`\)/);
});

test('WAREFAC_URL override reaches its configured port', async (t) => {
  const space = await setup(t);
  await space.start(4635);
  const event = JSON.stringify({ project: 'alpha / override', type: 'project.created', data: { goal: 'g' } });
  assert.match((await space.report(4635, ['--event', event], { WAREFAC_URL: 'http://127.0.0.1:4635' })).text, /sent 1, waiting 0$/);
  const board = await space.get(4635, '/api/v1/board');
  assert.ok(board.cards.some((item) => item.title === 'alpha / override'));
});

test('the seed card and agent activity reach the Warefac board without a local card file', async (t) => {
  const space = await setup(t);
  await space.start(4635);
  await mkdir(path.join(space.root, '.omboard'), { recursive: true });
  await writeFile(path.join(space.root, '.omboard', 'agents.jsonl'), `${JSON.stringify({
    ts: new Date().toISOString(), card: 'echocraft-web / projects-page-concept', agent: 'Worker', state: 'working', step: 'reporter slice',
  })}\n`);
  assert.match((await space.report(4635, ['--seed', 'projects-page-concept.json'])).text, /sent 2, waiting 0$/);
  const board = await space.get(4635, '/api/v1/board');
  const shown = board.cards.find((item) => item.title === 'echocraft-web / projects-page-concept');
  assert.ok(shown);
  assert.match(shown.goal, /ultra-creative concept redesign/);
  assert.equal(shown.status, 'active');
  assert.equal(board.agents.length, 1);
  assert.equal(board.agents[0].agent, 'Worker');
  assert.match((await space.report(4635)).text, /sent 0, waiting 0$/);
});

test('explicit event options are queued and delivered', async (t) => {
  const space = await setup(t);
  await space.start(4636);
  const created = JSON.stringify({ project: 'alpha / one', type: 'project.created', data: { goal: 'g' } });
  const decision = JSON.stringify({ project: 'alpha / one', type: 'decision.added', data: { decision: 'use seed' } });
  assert.match((await space.report(4636, ['--event', created, '--event', decision])).text, /sent 2, waiting 0$/);
  const { events } = await space.get(4636, '/projects/1/history');
  assert.equal(events[1].type, 'decision.added');
});

test('monitor off: exit 0 fast and keep events; monitor on: send them once', async (t) => {
  const space = await setup(t);
  const event = JSON.stringify({ project: 'alpha / one', type: 'project.created', data: { goal: 'g' } });
  const off = await space.report(4637, ['--event', event]);
  assert.match(off.text, /sent 0, waiting 1 \(the monitor is not reachable\)$/);
  assert.ok(off.ms < 5000);
  assert.match((await space.report(4637)).text, /waiting 1 /);
  assert.equal((await space.state()).outbox.length, 1);
  await space.start(4637);
  assert.match((await space.report(4637)).text, /sent 1, waiting 0$/);
  assert.match((await space.report(4637)).text, /sent 0, waiting 0$/);
});

test('a refused key keeps the events and still exits 0', async (t) => {
  const space = await setup(t);
  await space.start(4638);
  await writeFile(path.join(space.data, 'key'), `${'x'.repeat(43)}\n`);
  const event = JSON.stringify({ project: 'alpha / one', type: 'project.created', data: { goal: 'g' } });
  assert.match((await space.report(4638, ['--event', event])).text, /sent 0, waiting 1 \(the monitor answered 401\)$/);
  assert.deepEqual((await space.get(4638, '/api/v1/board')).cards, []);
});
