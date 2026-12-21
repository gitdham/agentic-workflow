import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { defaultCliKeyFile } from '../report.js';


const run = promisify(execFile);
const ROOT = fileURLToPath(new URL('../../..', import.meta.url));
const REPORT = fileURLToPath(new URL('../report.js', import.meta.url));
const README = fileURLToPath(new URL('../README.md', import.meta.url));
const MONITOR = path.resolve(process.env.WAREFAC_DIR ?? path.join(ROOT, 'products', 'warefac'));

async function setup(t, { legacyKey = true } = {}) {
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
  const isolatedConfigHome = path.join(dir, 'default-config');
  const isolatedConfigEnv = process.platform === 'win32'
    ? { APPDATA: isolatedConfigHome }
    : { XDG_CONFIG_HOME: isolatedConfigHome };
  await mkdir(data, { recursive: true });
  let key = null;
  if (legacyKey) {
    await run(process.execPath, [path.join(MONITOR, 'src', 'add-source.js'),
      '--name', 'workspace', '--key-file', path.join(data, 'key'), '--data', monitorData]);
    key = (await readFile(path.join(data, 'key'), 'utf8')).trim();
  }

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
    const childEnv = { ...process.env, ...isolatedConfigEnv };
    delete childEnv.WAREFAC_CLI_KEY_FILE;
    delete childEnv.WAREFAC_CLI_KEY;
    Object.assign(childEnv, env);
    const { stdout, stderr } = await run(process.execPath,
      [REPORT, '--root', root, '--data', data, ...urlArgs, ...args], { env: childEnv });
    if (key) assert.ok(!`${stdout}${stderr}`.includes(key), 'the legacy key was printed');
    return { text: stdout.trim(), ms: Date.now() - began };
  };
  const get = async (port, url) => (await fetch(`http://127.0.0.1:${port}${url}`)).json();
  const state = async () => JSON.parse(await readFile(path.join(data, 'state.json'), 'utf8'));
  return { root, data, key, start, report, get, state };
}

async function captureReports(t, port) {
  const received = [];
  const server = createServer(async (request, response) => {
    let raw = '';
    for await (const chunk of request) raw += chunk;
    const events = JSON.parse(raw);
    received.push({ authorization: request.headers.authorization, accept: request.headers.accept, events });
    response.writeHead(200, { 'Content-Type': 'application/json' });
    response.end(JSON.stringify({ results: events.map(() => ({ status: 202 })) }));
  });
  server.listen(port, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve())));
  return received;
}

function defaultKeyEnvironment(directory) {
  if (process.platform === 'win32') {
    return { env: { APPDATA: directory }, file: path.join(directory, 'warefac', 'cli.key') };
  }
  return { env: { XDG_CONFIG_HOME: directory }, file: path.join(directory, 'warefac', 'cli.key') };
}

test('matches warefac auth default cli.key paths on Windows, macOS, and Linux', () => {
  const windowsHome = 'C:\\Users\\test';
  assert.equal(defaultCliKeyFile({
    platform: 'win32', env: { APPDATA: 'D:\\Users\\test\\Roaming' }, home: windowsHome,
  }), path.win32.join('D:\\Users\\test\\Roaming', 'warefac', 'cli.key'));
  assert.equal(defaultCliKeyFile({
    platform: 'win32', env: { APPDATA: '' }, home: windowsHome,
  }), path.win32.join(windowsHome, 'AppData', 'Roaming', 'warefac', 'cli.key'));

  for (const platform of ['darwin', 'linux']) {
    const home = '/home/test';
    assert.equal(defaultCliKeyFile({
      platform, env: { XDG_CONFIG_HOME: '/tmp/warefac-config' }, home,
    }), path.posix.join('/tmp/warefac-config', 'warefac', 'cli.key'));
    assert.equal(defaultCliKeyFile({
      platform, env: { XDG_CONFIG_HOME: '' }, home,
    }), path.posix.join(home, '.config', 'warefac', 'cli.key'));
  }
});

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

test('unlinked omboard backlog items create one Backlog card and preserve existing cards', async (t) => {
  const space = await setup(t);
  await space.start(4635);
  const active = {
    project: 'warefac / cli-update-command', type: 'project.created',
    data: { goal: 'existing active goal', why: 'existing active why', now: 'building', needsYou: 'nothing', status: 'active' },
  };
  const done = {
    project: 'warefac / released-work', type: 'project.created',
    data: { goal: 'existing done goal', why: 'existing done why', now: 'done: shipped', needsYou: 'nothing', status: 'parked' },
  };
  const existing = [active, done];
  assert.match((await space.report(4635, existing.flatMap((event) => ['--event', JSON.stringify(event)]) )).text, /sent 2, waiting 0$/);
  const before = await space.get(4635, '/api/v1/board');
  const existingCards = before.cards.filter((card) => existing.some((event) => event.project === card.title));

  const backlog = [
    {
      id: 'wfsuicab', title: 'warefac: UI improvement (settings layout and shadcn)',
      note: '1. Warefac settings page should have the same container layout as the CLI setup page. 2. Transform the UI, just use shadcn.',
      column: 'backlog', card: null,
    },
    { id: 'skip-linked', title: 'linked item', column: 'backlog', card: 'warefac / linked-project' },
    { id: 'skip-active', title: 'active queue item', column: 'in_progress', card: null },
    { id: 'skip-done', title: 'finished queue item', column: 'done', card: null },
  ];
  const backlogFile = path.join(space.root, 'products', 'omboard', 'data', 'backlog.json');
  await mkdir(path.dirname(backlogFile), { recursive: true });
  await writeFile(backlogFile, `${JSON.stringify({ version: 1, items: backlog })}\n`);

  assert.match((await space.report(4635)).text, /sent 1, waiting 0$/);
  const first = await space.get(4635, '/api/v1/board');
  const backlogCards = first.cards.filter((card) => card.title === 'warefac / backlog-wfsuicab');
  assert.equal(backlogCards.length, 1);
  assert.equal(backlogCards[0].column, 'backlog');
  assert.equal(backlogCards[0].goal, backlog[0].title);
  assert.equal(backlogCards[0].why, backlog[0].note);
  assert.deepEqual(first.cards.filter((card) => existing.some((event) => event.project === card.title)), existingCards);
  assert.equal(first.cards.length, existingCards.length + 1);

  assert.match((await space.report(4635)).text, /sent 1, waiting 0$/);
  const second = await space.get(4635, '/api/v1/board');
  const repeated = second.cards.filter((card) => card.title === 'warefac / backlog-wfsuicab');
  assert.equal(repeated.length, 1);
  assert.deepEqual(second.cards.filter((card) => existing.some((event) => event.project === card.title)), existingCards);
  const history = await space.get(4635, `/projects/${repeated[0].line}/history`);
  assert.equal(history.events.length, 1);
  assert.equal(history.events[0].id, 'omboard-backlog:wfsuicab');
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

test('uses WAREFAC_CLI_KEY_FILE ahead of legacy data/key', async (t) => {
  const space = await setup(t);
  const received = await captureReports(t, 4639);
  const keyFile = path.join(path.dirname(space.data), 'saved-cli.key');
  const fileKey = `wfc_${'A'.repeat(43)}`;
  const inlineKey = `wfc_${'B'.repeat(43)}`;
  await writeFile(keyFile, `\uFEFF ${fileKey} \n`);
  const event = JSON.stringify({ project: 'alpha / file key', type: 'project.created', data: { goal: 'g' } });
  const result = await space.report(4639, ['--event', event], {
    WAREFAC_URL: 'http://127.0.0.1:4639',
    WAREFAC_CLI_KEY_FILE: keyFile,
    WAREFAC_CLI_KEY: inlineKey,
  });
  assert.match(result.text, /sent 1, waiting 0$/);
  assert.equal(received.length, 1);
  assert.equal(received[0].accept, 'application/json');
  assert.equal(received[0].authorization, `Bearer ${fileKey}`);
  assert.equal(received[0].events.length, 1);
});

test('uses WAREFAC_CLI_KEY ahead of legacy data/key', async (t) => {
  const space = await setup(t);
  const received = await captureReports(t, 4639);
  const key = `wfc_${'C'.repeat(43)}`;
  const event = JSON.stringify({ project: 'alpha / inline key', type: 'project.created', data: { goal: 'g' } });
  const result = await space.report(4639, ['--event', event], {
    WAREFAC_URL: 'http://127.0.0.1:4639', WAREFAC_CLI_KEY: key,
  });
  assert.match(result.text, /sent 1, waiting 0$/);
  assert.equal(received[0].authorization, `Bearer ${key}`);
});

test('uses the saved CLI key default path when no explicit key source is configured', async (t) => {
  const space = await setup(t, { legacyKey: false });
  const received = await captureReports(t, 4639);
  const defaults = defaultKeyEnvironment(path.join(path.dirname(space.data), 'config'));
  const key = `wfc_${'D'.repeat(43)}`;
  await mkdir(path.dirname(defaults.file), { recursive: true });
  await writeFile(defaults.file, `${key}\n`);
  const event = JSON.stringify({ project: 'alpha / default key', type: 'project.created', data: { goal: 'g' } });
  const result = await space.report(4639, ['--event', event], {
    ...defaults.env, WAREFAC_URL: 'http://127.0.0.1:4639',
  });
  assert.match(result.text, /sent 1, waiting 0$/);
  assert.equal(received[0].authorization, `Bearer ${key}`);
});

test('prefers the saved CLI key over legacy data/key and ignores empty key overrides', async (t) => {
  const space = await setup(t);
  const received = await captureReports(t, 4639);
  const defaults = defaultKeyEnvironment(path.join(path.dirname(space.data), 'config'));
  const key = `wfc_${'G'.repeat(43)}`;
  await mkdir(path.dirname(defaults.file), { recursive: true });
  await writeFile(defaults.file, `${key}\n`);
  const event = JSON.stringify({ project: 'alpha / default over legacy', type: 'project.created', data: { goal: 'g' } });
  const result = await space.report(4639, ['--event', event], {
    ...defaults.env,
    WAREFAC_URL: 'http://127.0.0.1:4639',
    WAREFAC_CLI_KEY_FILE: ' ',
    WAREFAC_CLI_KEY: '',
  });
  assert.match(result.text, /sent 1, waiting 0$/);
  assert.ok(received[0].authorization === `Bearer ${key}`, 'the saved CLI key must take precedence over legacy data/key');
});

test('uses legacy data/key when no CLI key source is available', async (t) => {
  const space = await setup(t);
  const received = await captureReports(t, 4639);
  const event = JSON.stringify({ project: 'alpha / legacy key', type: 'project.created', data: { goal: 'g' } });
  const result = await space.report(4639, ['--event', event], {
    WAREFAC_URL: 'http://127.0.0.1:4639',
  });
  assert.match(result.text, /sent 1, waiting 0$/);
  assert.equal(received[0].authorization, `Bearer ${space.key}`);
});

test('reports checked key paths and warefac auth when no key is found', async (t) => {
  const space = await setup(t, { legacyKey: false });
  const defaults = defaultKeyEnvironment(path.join(path.dirname(space.data), 'empty-config'));
  const result = await space.report(4639, [], defaults.env);
  assert.match(result.text, /no key/);
  assert.ok(result.text.includes(path.join(space.data, 'key')));
  assert.ok(result.text.includes(defaults.file));
  assert.match(result.text, /run warefac auth/);
});
