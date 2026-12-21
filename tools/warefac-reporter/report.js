#!/usr/bin/env node
// Send what changed in this workspace to the warefac monitor. It never blocks
// workspace work: the command always exits 0, and unsent events wait in the
// outbox inside data/state.json until the next run.
import { createHash, randomUUID } from 'node:crypto';
import { mkdir, readFile, rename, rm, stat, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SOURCE = 'workspace';
const BATCH = 100;
const BUDGET_MS = 30_000;
const REQUEST_MS = 30_000;

function parseArgs(argv) {
  const options = {};
  for (let index = 0; index < argv.length; index += 2) {
    const name = argv[index].replace(/^--/, '');
    if (!['url', 'root', 'data', 'event', 'seed'].includes(name) || argv[index + 1] === undefined) {
      if (name === 'event' || name === 'seed') throw new Error(`Missing value for ${argv[index]}`);
      throw new Error(`Unknown option or missing value: ${argv[index]}`);
    }
    if (name === 'event') (options.events ??= []).push(JSON.parse(argv[index + 1]));
    else if (name === 'seed') (options.seeds ??= []).push(argv[index + 1]);
    else options[name] = argv[index + 1];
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

function cleanKeyValue(value) {
  return String(value ?? '').replace(/^\uFEFF/, '').trim();
}

function configured(name) {
  const value = process.env[name];
  return typeof value === 'string' && value.trim() !== '';
}

export function defaultCliKeyFile({ platform = process.platform, env = process.env, home = os.homedir() } = {}) {
  const pathApi = platform === 'win32' ? path.win32 : path.posix;
  if (platform === 'win32') {
    const appData = env.APPDATA || pathApi.join(home, 'AppData', 'Roaming');
    return pathApi.join(appData, 'warefac', 'cli.key');
  }
  const configHome = env.XDG_CONFIG_HOME || pathApi.join(home, '.config');
  return pathApi.join(configHome, 'warefac', 'cli.key');
}

/** Mirror the CLI key source order, with the old reporter key as a last fallback. */
async function findKey(data) {
  const legacyFile = path.join(data, 'key');
  const paths = [];
  if (configured('WAREFAC_CLI_KEY_FILE')) {
    const file = process.env.WAREFAC_CLI_KEY_FILE;
    paths.push(path.resolve(file));
    const text = await readOptional(file);
    return { key: text === null ? null : cleanKeyValue(text), paths };
  }

  if (configured('WAREFAC_CLI_KEY')) {
    return { key: cleanKeyValue(process.env.WAREFAC_CLI_KEY), paths };
  }

  const defaultFile = defaultCliKeyFile();
  paths.push(path.resolve(defaultFile));
  const text = await readOptional(defaultFile);
  if (text !== null) return { key: cleanKeyValue(text), paths };

  paths.push(legacyFile);
  const legacyText = await readOptional(legacyFile);
  return { key: legacyText === null ? null : cleanKeyValue(legacyText), paths };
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

/** Queue explicitly supplied events and unseen agent activity. */
async function collect(root, state, options) {
  const now = new Date().toISOString();
  const add = (project, type, data, { id = randomUUID(), at = now } = {}) => {
    state.outbox.push({ id, source: SOURCE, project, type, at, data });
  };
  for (const event of options.events ?? []) {
    if (!event || typeof event.project !== 'string' || typeof event.type !== 'string' || !event.data || typeof event.data !== 'object') {
      throw new Error('Each --event must be JSON with project, type, and data fields');
    }
    add(event.project, event.type, event.data, { id: event.id ?? randomUUID(), at: event.at ?? now });
  }
  for (const seed of options.seeds ?? []) {
    const file = path.resolve(HERE, 'seed', seed);
    const card = JSON.parse(await readFile(file, 'utf8'));
    add(card.project, 'project.created', card.data, { id: card.id ?? randomUUID(), at: card.at ?? now });
  }

  const backlogText = await readOptional(path.join(root, 'products', 'omboard', 'data', 'backlog.json'));
  if (backlogText !== null) {
    const backlog = JSON.parse(backlogText);
    for (const item of backlog.items ?? []) {
      const id = typeof item?.id === 'string' ? item.id.trim() : '';
      if (item?.column !== 'backlog' || item.card !== null || !id || id.length > 184
        || typeof item.title !== 'string' || !item.title.trim()) continue;
      const eventId = `omboard-backlog:${id}`;
      if (state.outbox.some((event) => event.id === eventId)) continue;
      add(`warefac / backlog-${id}`, 'project.created', {
        goal: item.title,
        ...(typeof item.note === 'string' ? { why: item.note } : {}),
        needsYou: 'nothing',
        status: 'backlog',
      }, { id: eventId });
    }
  }

  const seen = new Set(state.lines);
  const text = await readOptional(path.join(root, '.omboard', 'agents.jsonl'));
  for (const line of String(text ?? '').split(/\r?\n/)) {
    let entry;
    try { entry = JSON.parse(line); } catch { continue; }
    if (!entry || typeof entry.ts !== 'string' || typeof entry.card !== 'string'
      || typeof entry.agent !== 'string' || !['sent', 'working', 'verdict', 'done'].includes(entry.state)) continue;
    const timestamp = Date.parse(entry.ts);
    if (!Number.isFinite(timestamp)) continue;
    const activity = { ts: new Date(timestamp).toISOString(), card: entry.card.trim(), agent: entry.agent.trim(), state: entry.state,
      step: typeof entry.step === 'string' ? entry.step.trim().slice(0, 100) : '' };
    if (!activity.card || !activity.agent) continue;
    const id = createHash('sha256')
      .update(JSON.stringify([activity.ts, activity.card, activity.agent, activity.state, activity.step])).digest('hex');
    if (seen.has(id)) continue;
    seen.add(id);
    add(activity.card, 'agent.activity', { agent: activity.agent, state: activity.state, step: activity.step }, { id, at: activity.ts });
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
        headers: { Accept: 'application/json', Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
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
  const url = options.url ?? process.env.WAREFAC_URL ?? 'https://warefac.dammweb.com';
  await mkdir(data, { recursive: true });
  const lockFile = path.join(data, 'lock');
  if (!await lock(lockFile)) return 'another run is active; nothing done';
  try {
    const stateFile = path.join(data, 'state.json');
    const state = await loadState(stateFile);
    await collect(root, state, options);
    const save = () => saveState(stateFile, state);
    await save();
    const { key, paths } = await findKey(data);
    if (!key) return `sent 0, waiting ${state.outbox.length} (no key; checked paths: ${paths.join(', ')}; run warefac auth)`;
    const { sent, rejected, problem } = await flush(url, key, state, save);
    return `sent ${sent}, waiting ${state.outbox.length}${problem ? ` (${problem})` : ''}`
      + `${rejected.length ? `, rejected ${rejected.length} (${rejected[0]})` : ''}`;
  } finally {
    await rm(lockFile, { force: true });
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    console.log(`warefac-reporter: ${await main()}`);
  } catch (error) {
    console.log(`warefac-reporter: skipped (${error.code ?? error.name})`);
  }
}
