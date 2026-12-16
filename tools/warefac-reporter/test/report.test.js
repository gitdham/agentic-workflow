import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

import { readWorkspace } from '../../projects-reader/lib/reader.js';

const run = promisify(execFile);
const ROOT = fileURLToPath(new URL('../../..', import.meta.url));
const REPORT = fileURLToPath(new URL('../report.js', import.meta.url));
const MONITOR = path.resolve(process.env.WAREFAC_DIR ?? path.join(ROOT, 'products', 'warefac'));

const card = (now, needs) => `# Projects

## alpha
Product: Alpha.

### alpha / one   [active]
Goal: g
Why: w
Done when: d
Now: ${now} · Needs you: ${needs}
Updated: 2026-12-10
`;

async function setup(t) {
  const dir = await mkdtemp(path.join(os.tmpdir(), 'warefac-reporter-test-'));
  const running = [];
  t.after(async () => {
    for (const stop of running) await stop();
    await rm(dir, { recursive: true, force: true });
  });
  const root = path.join(dir, 'root');
  await mkdir(path.join(root, '.omboard'), { recursive: true });
  await writeFile(path.join(root, 'PROJECTS.md'), card('starting', 'nothing'));
  await writeFile(path.join(root, '.omboard', 'agents.jsonl'), `${JSON.stringify({
    ts: '2026-12-16T10:00:00Z', card: 'alpha / one', agent: 'Worker', state: 'working', step: 's',
  })}\n`);
  const data = path.join(dir, 'reporter');
  const monitorData = path.join(dir, 'monitor');
  await run(process.execPath, [path.join(MONITOR, 'src', 'add-source.js'),
    '--name', 'workspace', '--key-file', path.join(data, 'key'), '--data', monitorData]);
  const key = (await readFile(path.join(data, 'key'), 'utf8')).trim();

  const start = async (port) => {
    const child = spawn(process.execPath,
      [path.join(MONITOR, 'src', 'server.js'), '--port', String(port), '--data', monitorData]);
    const exited = once(child, 'exit');
    running.push(async () => { child.kill(); await exited; });
    await once(child.stdout, 'data');
  };
  const report = async (port, from = root) => {
    const began = Date.now();
    const { stdout, stderr } = await run(process.execPath,
      [REPORT, '--root', from, '--data', data, '--url', `http://127.0.0.1:${port}`]);
    assert.ok(!`${stdout}${stderr}`.includes(key), 'the key was printed');
    return { text: stdout.trim(), ms: Date.now() - began };
  };
  const get = async (port, url) => (await fetch(`http://127.0.0.1:${port}${url}`)).json();
  const state = async () => JSON.parse(await readFile(path.join(data, 'state.json'), 'utf8'));
  return { root, data, start, report, get, state };
}

test('first run sends every real card; a second run sends nothing', async (t) => {
  const space = await setup(t);
  await space.start(4635);
  const { cards } = await readWorkspace(ROOT);
  assert.match((await space.report(4635, ROOT)).text, /sent \d+, waiting 0$/);
  const board = await space.get(4635, '/board');
  assert.deepEqual(board.projects.map((item) => item.project).sort(), cards.map((item) => item.title).sort());
  for (const expected of cards) {
    const shown = board.projects.find((item) => item.project === expected.title);
    assert.deepEqual([shown.goal, shown.now, shown.needsYou], [expected.goal, expected.now, expected.needsYou]);
  }
  assert.match((await space.report(4635, ROOT)).text, /sent 0, waiting 0$/);
});

test('a changed card shows in the history with before and after', async (t) => {
  const space = await setup(t);
  await space.start(4636);
  await space.report(4636);
  await writeFile(path.join(space.root, 'PROJECTS.md'), card('built', 'Look?'));
  assert.match((await space.report(4636)).text, /sent 2, waiting 0$/);
  const { events } = await space.get(4636, '/projects/1/history');
  const changed = events.find((event) => event.type === 'project.changed');
  assert.deepEqual([changed.before, changed.after], [{ now: 'starting' }, { now: 'built' }]);
  const needs = events.find((event) => event.type === 'needs.changed');
  assert.deepEqual([needs.before, needs.after], [{ needsYou: 'nothing' }, { needsYou: 'Look?' }]);
});

test('monitor off: exit 0 fast and keep events; monitor on: send them once', async (t) => {
  const space = await setup(t);
  const off = await space.report(4637);
  assert.match(off.text, /sent 0, waiting 2 \(the monitor is not reachable\)$/);
  assert.ok(off.ms < 5000);
  await writeFile(path.join(space.root, 'PROJECTS.md'), card('built', 'nothing'));
  assert.match((await space.report(4637)).text, /waiting 3 /);
  assert.equal((await space.state()).outbox.length, 3);
  await space.start(4637);
  assert.match((await space.report(4637)).text, /sent 3, waiting 0$/);
  assert.match((await space.report(4637)).text, /sent 0, waiting 0$/);
  const { events } = await space.get(4637, '/projects/1/history');
  assert.deepEqual(events.map((event) => event.type), ['project.created', 'agent.activity', 'project.changed']);
});

test('a refused key keeps the events and still exits 0', async (t) => {
  const space = await setup(t);
  await space.start(4638);
  await writeFile(path.join(space.data, 'key'), `${'x'.repeat(43)}\n`);
  assert.match((await space.report(4638)).text, /sent 0, waiting 2 \(the monitor answered 401\)$/);
  assert.deepEqual((await space.get(4638, '/board')).projects, []);
});
