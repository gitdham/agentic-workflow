#!/usr/bin/env node
// Send what changed in this workspace to the warefac monitor. It never blocks
// workspace work: the command always exits 0, and unsent events wait in the
// outbox inside data/state.json until the next run.
import { createHash, randomUUID } from 'node:crypto';
import { mkdir, readFile, rename, rm, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SOURCE = 'workspace';
const FIELDS = ['goal', 'why', 'doneWhen', 'now', 'needsYou', 'status', 'updated'];
const BATCH = 100;
const BUDGET_MS = 4000;
const REQUEST_MS = 1500;

function parseArgs(argv) {
  const options = {};
  for (let index = 0; index < argv.length; index += 2) {
    const name = argv[index].replace(/^--/, '');
    if (!['url', 'root', 'data'].includes(name) || argv[index + 1] === undefined) {
      throw new Error(`Unknown option or missing value: ${argv[index]}`);
    }
    options[name] = argv[index + 1];
  }
  return options;
}

async function readOptional(file) {
  try {
    return await readFile(file, 'utf8');
  } catch (error) {
    if (error.code === 'ENOENT') return null;
    throw error;
  }
}

async function loadState(file) {
  const text = await readOptional(file);
  if (text === null) return { cards: {}, lines: [], outbox: [] };
  // A damaged state file stops the run: starting over would report everything twice.
  return JSON.parse(text);
}

async function saveState(file, state) {
  await writeFile(`${file}.tmp`, `${JSON.stringify(state)}\n`);
  await rename(`${file}.tmp`, file);
}

/** Add the differences between the workspace and the last run to the outbox. */
async function collect(root, state) {
  const { readWorkspace } = await import('../projects-reader/lib/reader.js');
  const { parseStatusLines } = await import('../projects-reader/lib/agents.js');
  const now = new Date().toISOString();
  const add = (project, type, data, { id = randomUUID(), at = now } = {}) => {
    state.outbox.push({ id, source: SOURCE, project, type, at, data });
  };

  const doc = await readWorkspace(root);
  // An unreadable PROJECTS.md must not look like every card was removed.
  if (!doc.warnings.some((warning) => warning.code === 'projects_unreadable')) {
    const current = Object.fromEntries(doc.cards.map((card) => [
      card.title, Object.fromEntries(FIELDS.map((key) => [key, card[key] ?? null])),
    ]));
    for (const [project, card] of Object.entries(current)) {
      if (!Object.hasOwn(state.cards, project)) {
        add(project, 'project.created', card);
        continue;
      }
      const old = state.cards[project];
      const changed = FIELDS.filter((key) => old[key] !== card[key]);
      if (changed.includes('needsYou')) add(project, 'needs.changed', { needsYou: card.needsYou ?? '' });
      if (changed.includes('status')) add(project, 'status.changed', { status: card.status });
      const rest = changed.filter((key) => key !== 'needsYou' && key !== 'status');
      if (rest.length) {
        const pick = (from) => Object.fromEntries(rest.map((key) => [key, from[key]]));
        add(project, 'project.changed', { before: pick(old), after: pick(card) });
      }
    }
    for (const project of Object.keys(state.cards)) {
      if (!Object.hasOwn(current, project)) {
        add(project, 'project.changed', { before: { removed: false }, after: { removed: true } });
      }
    }
    state.cards = current;
  }

  const seen = new Set(state.lines);
  const text = await readOptional(path.join(root, '.omboard', 'agents.jsonl'));
  for (const line of parseStatusLines(text)) {
    const id = createHash('sha256')
      .update(JSON.stringify([line.ts, line.card, line.agent, line.state, line.step])).digest('hex');
    if (seen.has(id)) continue;
    seen.add(id);
    add(line.card, 'agent.activity', { agent: line.agent, state: line.state, step: line.step }, { id, at: line.ts });
  }
  state.lines = [...seen];
}

/** Send the outbox in order. Returns how many left it and why sending stopped. */
async function flush(url, key, state, save) {
  const deadline = Date.now() + BUDGET_MS;
  const done = { sent: 0, rejected: [], problem: null };
  while (state.outbox.length) {
    const left = deadline - Date.now();
    if (left <= 0) return { ...done, problem: 'out of time' };
    const batch = state.outbox.slice(0, BATCH);
    let results;
    try {
      const response = await fetch(new URL('/api/v1/reports', url), {
        method: 'POST',
        headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(batch),
        redirect: 'error',
        signal: AbortSignal.timeout(Math.min(left, REQUEST_MS)),
      });
      ({ results } = await response.json());
      if (!Array.isArray(results) || results.length !== batch.length) {
        return { ...done, problem: `the monitor answered ${response.status}` };
      }
    } catch {
      return { ...done, problem: 'the monitor is not reachable' };
    }
    for (const result of results) {
      if (result.status === 202) done.sent += 1;
      else done.rejected.push(result.reason);
    }
    state.outbox.splice(0, batch.length);
    await save();
  }
  return done;
}

/** One run at a time; a lock older than a minute is left over from a crash. */
async function lock(file) {
  try {
    await writeFile(file, '', { flag: 'wx' });
  } catch (error) {
    if (error.code !== 'EEXIST') throw error;
    if (Date.now() - (await stat(file)).mtimeMs < 60_000) return false;
    await writeFile(file, '');
  }
  return true;
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  const root = path.resolve(options.root ?? path.join(HERE, '..', '..'));
  const data = path.resolve(options.data ?? path.join(HERE, 'data'));
  const url = options.url ?? process.env.WAREFAC_URL ?? 'http://127.0.0.1:4630';
  await mkdir(data, { recursive: true });
  const lockFile = path.join(data, 'lock');
  if (!await lock(lockFile)) return 'another run is active; nothing done';
  try {
    const stateFile = path.join(data, 'state.json');
    const state = await loadState(stateFile);
    await collect(root, state);
    const save = () => saveState(stateFile, state);
    await save();
    const key = (await readOptional(path.join(data, 'key')))?.trim();
    if (!key) return `sent 0, waiting ${state.outbox.length} (no key file at ${path.join(data, 'key')})`;
    const { sent, rejected, problem } = await flush(url, key, state, save);
    return `sent ${sent}, waiting ${state.outbox.length}${problem ? ` (${problem})` : ''}`
      + `${rejected.length ? `, rejected ${rejected.length} (${rejected[0]})` : ''}`;
  } finally {
    await rm(lockFile, { force: true });
  }
}

try {
  console.log(`warefac-reporter: ${await main()}`);
} catch (error) {
  console.log(`warefac-reporter: skipped (${error.code ?? error.name})`);
}
