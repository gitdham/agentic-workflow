import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

import { createServer } from '../../projects-server/server.js';

const run = promisify(execFile);
const SCRIPT = fileURLToPath(new URL('../dashboard-cards.js', import.meta.url));
// Spare ports. Never 4611 or 4612 (owner's omboard), never 4620 (the real server).
const PORT_SERVER = 4625;
const PORT_DOWN = 4626;
const NOT_RUNNING =
  'Data server not running. Start it: node tools/projects-server/server.js (in C:\\Users\\xx\\workspace)';
// The Board card is a chart card, so its down state is a valid one-row chart.
const BOARD_DOWN = [
  'type: bar',
  `title: ${NOT_RUNNING}`,
  'unit: cards',
  'column,count',
  'Data server not running,0',
].join('\n');
const downText = (mode) => (mode === 'board' ? BOARD_DOWN : NOT_RUNNING);

const PROJECTS = `# Projects

## alpha-app
Product: Alpha application.

### alpha-app / live-view   [active]
Goal: See every project.
Why: One page.
Done when: The page lists every card.
Now: Page is built. · Needs you: nothing

### alpha-app / ask-view   [active]
Goal: Ask something.
Why: Test.
Done when: Answered.
Now: Waiting. · Needs you: Pick a colour

### alpha-app / old-view   [parked]
Goal: Old.
Why: Old.
Done when: Done.
Now: Done 2026-01-01. · Needs you: nothing
`;

function status(card, agent, state, step) {
  return JSON.stringify({ ts: new Date(Date.now() - 30_000).toISOString(), card, agent, state, step });
}

async function setup({ agents = true } = {}) {
  const root = await mkdtemp(path.join(os.tmpdir(), 'reader-cards-'));
  await writeFile(path.join(root, 'PROJECTS.md'), PROJECTS);
  if (agents) {
    await mkdir(path.join(root, '.omboard'), { recursive: true });
    await writeFile(path.join(root, '.omboard', 'agents.jsonl'), `${[
      status('alpha-app / live-view', 'Worker', 'working', 'building the page'),
      status('alpha-app / old-view', 'Planner', 'working', 'stale line on a Done card'),
    ].join('\n')}\n`);
  }
  return root;
}

// Runs the cards script against a data server started on a spare port for this fixture.
async function card(root, mode, ...extra) {
  const server = createServer({ root, port: PORT_SERVER });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(PORT_SERVER, '127.0.0.1', resolve);
  });
  try {
    const { stdout } = await run(process.execPath, [SCRIPT, mode, ...extra], {
      env: { ...process.env, PROJECTS_SERVER_URL: `http://127.0.0.1:${PORT_SERVER}` },
    });
    return stdout.trimEnd();
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
}

test('board prints a bar chart with the four column counts', async () => {
  const root = await setup();
  try {
    const lines = (await card(root, 'board')).split('\n');
    assert.deepEqual(lines.slice(0, 4), ['type: bar', 'title: omboard board', 'unit: cards', 'column,count']);
    assert.deepEqual(lines.slice(4), ['Backlog,0', 'In progress,1', 'Needs review,1', 'Done,1']);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('columns lists the card names per column', async () => {
  const root = await setup();
  try {
    assert.equal(await card(root, 'columns'), [
      'Backlog (0)', '- (none)', '',
      'In progress (1)', '- alpha-app / live-view', '',
      'Needs review (1)', '- alpha-app / ask-view', '',
      'Done (1)', '- alpha-app / old-view',
    ].join('\n'));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('needs lists the ask, or says nothing needs you', async () => {
  const root = await setup();
  try {
    const [first, meta] = (await card(root, 'needs')).split('\n');
    assert.equal(first, '- alpha-app / ask-view: Pick a colour');
    assert.match(meta, /^  card · from needs_you · product alpha-app · changed .+ \(\w+\)$/);
    await writeFile(path.join(root, 'PROJECTS.md'), PROJECTS.replace('Pick a colour', 'nothing'));
    assert.equal(await card(root, 'needs'), 'Nothing needs you');
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('agents groups live agents by card and leaves out Done cards', async () => {
  const root = await setup();
  try {
    const [title, line, ...rest] = (await card(root, 'agents')).split('\n');
    assert.equal(title, 'alpha-app / live-view (In progress)');
    assert.match(line, /^- Worker \[running\]: building the page · \d{4}-\d\d-\d\dT/);
    assert.deepEqual(rest, []);
  } finally {
    await rm(root, { recursive: true, force: true });
  }

  const none = await setup({ agents: false });
  try {
    assert.equal(await card(none, 'agents'), 'No live agents');
  } finally {
    await rm(none, { recursive: true, force: true });
  }
});

test('an unknown mode exits 2', async () => {
  await assert.rejects(run(process.execPath, [SCRIPT, 'nope']), (error) => error.code === 2);
});

async function cardAt(url, mode) {
  const { stdout } = await run(process.execPath, [SCRIPT, mode], {
    env: { ...process.env, PROJECTS_SERVER_URL: url },
  });
  return stdout.trimEnd();
}

test('with no server, every mode exits 0 and prints its down state (a chart for board)', async () => {
  for (const mode of ['server', 'board', 'needs', 'warnings', 'agents', 'cards', 'projects', 'columns']) {
    assert.equal(await cardAt(`http://127.0.0.1:${PORT_DOWN}`, mode), downText(mode), mode);
  }
});

test('a server that answers with an error gets the same line and exit 0', async () => {
  const http = await import('node:http');
  const broken = http.createServer((req, res) => {
    res.writeHead(500, { 'Content-Type': 'application/json' });
    res.end('{"error":"boom"}');
  });
  await new Promise((resolve) => broken.listen(PORT_DOWN, '127.0.0.1', resolve));
  try {
    for (const mode of ['server', 'board', 'needs', 'warnings', 'agents', 'cards', 'projects', 'columns']) {
      assert.equal(await cardAt(`http://127.0.0.1:${PORT_DOWN}`, mode), downText(mode), mode);
    }
  } finally {
    await new Promise((resolve) => broken.close(resolve));
  }
});

test('dashboard-cards.js does not import the reader or read files', async () => {
  const source = await readFile(SCRIPT, 'utf8');
  assert.doesNotMatch(source, /lib\/reader/);
  assert.doesNotMatch(source, /node:fs/);
});

// Keys that are not printed: internal ids, shown by name instead (and product/project, part of the title).
const NOT_PRINTED = new Set(['id', 'cardId', 'cardIds', 'project', 'columns']);
const COLUMN_LABELS = { backlog: 'Backlog', in_progress: 'In progress', needs_review: 'Needs review', done: 'Done' };

test('every value the server returns appears on some card', async () => {
  const root = await setup();
  try {
    await writeFile(path.join(root, 'PROJECTS.md'), `${PROJECTS.replace('Goal: Ask something.', 'Goal: Ask something. [unconfirmed]')}
### alpha-app / odd-view
Goal: Odd.
Why: Odd.
Done when: Odd.
Now: Idle.
Mystery: line the reader cannot read
Updated: 2026-01-02
`);
    const server = createServer({ root, port: PORT_SERVER });
    await new Promise((resolve) => server.listen(PORT_SERVER, '127.0.0.1', resolve));
    let doc;
    try {
      doc = await (await fetch(`http://127.0.0.1:${PORT_SERVER}/api/v1/board`)).json();
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
    assert.ok(doc.warnings.length > 0 && doc.agents.length > 0 && doc.needs.length > 0);

    let shown = '';
    for (const mode of ['server', 'board', 'needs', 'warnings', 'agents', 'cards', 'projects']) {
      shown += `${await card(root, mode)}\n`;
    }
    const missing = [];
    const walk = (value, key, where) => {
      if (NOT_PRINTED.has(key) || value === null || value === '' || typeof value === 'boolean') return;
      if (Array.isArray(value)) return value.forEach((item) => walk(item, key, where));
      if (typeof value === 'object') {
        return Object.entries(value).forEach(([k, v]) => walk(v, k, `${where}.${k}`));
      }
      const text = key === 'column' ? COLUMN_LABELS[value] : String(value).replace(/\s+/g, ' ').trim();
      if (!shown.includes(text)) missing.push(`${where}=${text}`);
    };
    walk(doc, '', 'doc');
    assert.deepEqual(missing, []);
    assert.match(shown, /Goal: Ask something\. \[unconfirmed\]/);
    assert.match(shown, /health ok: true/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('long output is split into parts that fit a card, with nothing lost or cut silently', async () => {
  const root = await setup();
  try {
    const many = Array.from({ length: 12 }, (_, i) => `### alpha-app / bulk-${i}
Goal: ${`goal ${i} `.repeat(30)}
Why: Bulk.
Done when: end-marker-${i}
Now: Idle. · Needs you: nothing
`).join('\n');
    await writeFile(path.join(root, 'PROJECTS.md'), `${PROJECTS}\n${many}`);
    const first = await card(root, 'cards', '1', '20');
    const total = Number(first.match(/^\(part 1 of (\d+)\)/)[1]);
    let all = '';
    for (let part = 1; part <= total; part += 1) {
      const text = await card(root, 'cards', String(part), '20');
      assert.ok(text.length <= 2000, `part ${part} has ${text.length} characters`);
      all += text;
    }
    for (let i = 0; i < 12; i += 1) assert.match(all, new RegExp(`end-marker-${i}\\b`));
    assert.match(await card(root, 'cards', '2', '2'), /more part\(s\) not shown$/);
    assert.match(await card(root, 'cards'), /more part\(s\) not shown$/);
    assert.equal(await card(root, 'cards', String(total + 1), '20'), `Nothing more to show (${total} part(s) in total)`);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
