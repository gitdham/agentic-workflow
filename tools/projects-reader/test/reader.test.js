import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const run = promisify(execFile);
const CLI = fileURLToPath(new URL('../cli.js', import.meta.url));
const KEYS = ['version', 'projects', 'cards', 'columns', 'needs', 'agents', 'warnings'];

const PROJECTS = `# Projects

## alpha
Product: Alpha application.

### alpha / live-view   [active]
Goal: See every project.
Why: One page.
Done when: The page lists every card.
Now: Page is built. · Needs you: nothing
Updated: 2026-12-16

### alpha / ask-view   [active]
Goal: Ask something.
Why: Test.
Done when: Answered.
Now: Waiting. · Needs you: Pick a colour
Updated: 2026-12-16

### alpha / old-view   [parked]
Goal: Old.
Why: Old.
Done when: Done.
Now: Done and accepted. · Needs you: nothing
Updated: 2026-12-15
`;

async function workspace({ projects = PROJECTS, agents = [], decisions = null } = {}) {
  const root = await mkdtemp(path.join(os.tmpdir(), 'projects-reader-'));
  await writeFile(path.join(root, 'PROJECTS.md'), projects);
  if (agents.length > 0) {
    await mkdir(path.join(root, '.omboard'), { recursive: true });
    await writeFile(path.join(root, '.omboard', 'agents.jsonl'), `${agents.join('\n')}\nnot json\n`);
  }
  if (decisions) {
    await mkdir(path.join(root, 'decisions'), { recursive: true });
    await writeFile(path.join(root, 'decisions', 'alpha.md'), decisions);
  }
  return root;
}

function status(card, agent, state, step, ageMs = 60_000) {
  return JSON.stringify({ ts: new Date(Date.now() - ageMs).toISOString(), card, agent, state, step });
}

async function read(root) {
  const { stdout } = await run(process.execPath, [CLI, '--root', root]);
  return JSON.parse(stdout);
}

test('the CLI exits 0 and prints all seven top-level keys', async () => {
  const root = await workspace();
  try {
    const doc = await read(root);
    assert.deepEqual(Object.keys(doc), KEYS);
    assert.equal(doc.version, 1);
    assert.deepEqual(doc.columns, {
      backlog: [],
      in_progress: ['card:alpha/live-view'],
      needs_review: ['card:alpha/ask-view'],
      done: ['card:alpha/old-view'],
    });
    assert.equal(doc.cards.length, 3);
    assert.deepEqual(doc.warnings, []);
    assert.equal(doc.needs[0].ask, 'Pick a colour');
    assert.equal(doc.needs[0].source, 'needs_you');
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('"Needs you: nothing yet" gives a warning with file, line, text and reason', async () => {
  const root = await workspace({
    projects: PROJECTS.replace('Needs you: nothing\nUpdated: 2026-12-16', 'Needs you: nothing yet\nUpdated: 2026-12-16'),
  });
  try {
    const doc = await read(root);
    const warning = doc.warnings.find((entry) => entry.code === 'needs_you_not_exact');
    assert.ok(warning, 'expected a needs_you_not_exact warning');
    assert.equal(warning.file, 'PROJECTS.md');
    assert.equal(warning.line, 10);
    assert.equal(warning.text, 'Needs you: nothing yet');
    assert.match(warning.reason, /not exactly "nothing"/);
    // The strict rule still decides the column.
    assert.ok(doc.columns.needs_review.includes('card:alpha/live-view'));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('a lone dash after "Needs you:" gives a warning; the card stays in needs_review', async () => {
  for (const dash of ['-', '\u2014']) {
    const root = await workspace({
      projects: PROJECTS.replace('Needs you: nothing\nUpdated: 2026-12-16', `Needs you: ${dash}\nUpdated: 2026-12-16`),
    });
    try {
      const doc = await read(root);
      const warning = doc.warnings.find((entry) => entry.code === 'needs_you_not_exact');
      assert.ok(warning, `expected a warning for "${dash}"`);
      assert.equal(warning.text, `Needs you: ${dash}`);
      assert.ok(doc.columns.needs_review.includes('card:alpha/live-view'));
    } finally {
      await rm(root, { recursive: true, force: true });
    }
  }
});

test('"Nothing" and "nothing." count as nothing and give no warning', async () => {
  const root = await workspace({
    projects: PROJECTS.replace('Needs you: nothing\nUpdated: 2026-12-16', 'Needs you: Nothing.\nUpdated: 2026-12-16'),
  });
  try {
    const doc = await read(root);
    assert.deepEqual(doc.warnings, []);
    assert.ok(doc.columns.in_progress.includes('card:alpha/live-view'));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('other unreadable lines each give a warning', async () => {
  const root = await workspace({
    projects: `# Projects

## beta
Product: Beta.
stray product line

### beta / odd   [paused]
Goal: g
Now: working
random card line
Updated: 2026-02-30
`,
  });
  try {
    const doc = await read(root);
    const codes = doc.warnings.map((entry) => entry.code).sort();
    assert.deepEqual(codes, [
      'bad_updated',
      'missing_needs_you',
      'unknown_line',
      'unknown_line',
      'unknown_status',
    ]);
    assert.ok(doc.warnings.every((entry) => entry.file === 'PROJECTS.md' && entry.line > 0 && entry.reason));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('an agent on a Done card is absent; agents on other cards stay', async () => {
  const root = await workspace({
    agents: [
      status('alpha / live-view', 'Worker', 'working', 'building'),
      status('alpha / old-view', 'Planner', 'working', 'old line'),
      status('alpha / ask-view', 'Reviewer', 'done', 'finished', 5 * 60_000),
    ],
  });
  try {
    const doc = await read(root);
    assert.deepEqual(
      doc.agents.map((agent) => [agent.cardId, agent.agent, agent.state, agent.column]),
      [
        ['card:alpha/live-view', 'Worker', 'running', 'in_progress'],
        ['card:alpha/ask-view', 'Reviewer', 'finished', 'needs_review'],
      ],
    );
    assert.equal(doc.agents[0].step, 'building');
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('a decision-file ask becomes a needs entry and a missing PROJECTS.md warns', async () => {
  const root = await workspace({
    decisions: '# Decisions\n\n## Waiting for you\n\n### live-view: pick one\nOption A or B.\n',
  });
  try {
    const doc = await read(root);
    const entry = doc.needs.find((item) => item.id === 'card:alpha/live-view');
    assert.equal(entry.source, 'decision');
    assert.equal(entry.ask, 'pick one');
  } finally {
    await rm(root, { recursive: true, force: true });
  }

  const empty = await mkdtemp(path.join(os.tmpdir(), 'projects-reader-empty-'));
  try {
    const doc = await read(empty);
    assert.deepEqual(Object.keys(doc), KEYS);
    assert.equal(doc.warnings[0].code, 'projects_unreadable');
  } finally {
    await rm(empty, { recursive: true, force: true });
  }
});

test('an unknown option exits non-zero', async () => {
  await assert.rejects(run(process.execPath, [CLI, '--nope']), (error) => error.code === 1);
});

test('needs_review cards carry review details and every needs entry carries its change day', async () => {
  const root = await workspace({
    decisions: '# Decisions\n\n## Waiting for you\n\n### alpha-extra: 2026-12-05 a product-wide ask\nBody text.\n',
  });
  try {
    const doc = await read(root);
    const ask = doc.cards.find((card) => card.id === 'card:alpha/ask-view');
    assert.equal(ask.review.needsYou, 'Pick a colour');
    assert.deepEqual(ask.review.preview, { kind: 'needs-you', text: 'Pick a colour' });
    assert.deepEqual(ask.review.asks, []);
    assert.equal(ask.review.moreAsks, 0);
    assert.equal(doc.cards.find((card) => card.id === 'card:alpha/live-view').review, null);

    const card = doc.needs.find((item) => item.id === 'card:alpha/ask-view');
    assert.equal(card.updatedAt, '2026-12-16');
    assert.equal(card.updatedFrom, 'updated');

    const question = doc.needs.find((item) => item.type === 'question');
    assert.equal(question.updatedAt, '2026-12-05');
    assert.equal(question.updatedFrom, 'ask');
    assert.equal(question.body, 'Body text.');
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
