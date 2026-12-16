import test from 'node:test';
import assert from 'node:assert/strict';
import os from 'node:os';
import path from 'node:path';

import { buildAgents, parseStatusLines, readStatusFile } from '../lib/agents.js';

function line(offsetMs, card, agent, state, step) {
  return JSON.stringify({ ts: new Date(Date.now() - offsetMs).toISOString(), card, agent, state, step });
}

const CANDIDATES = [{ id: 'card:alpha-app/live-view', spaced: 'alpha-app / live-view', tight: 'alpha-app/live-view' }];

test('the status parser keeps good lines and skips bad ones', () => {
  const good = line(60_000, 'alpha-app / live-view', 'Worker', 'working', 'building');
  const text = [
    good,
    'not json at all',
    '[1,2]',
    JSON.stringify({ ts: 'nope', card: 'a / b', agent: 'Worker', state: 'working' }),
    JSON.stringify({ ts: new Date().toISOString(), card: 'a / b', agent: 'Worker', state: 'flying' }),
    JSON.stringify({ ts: new Date().toISOString(), card: '', agent: 'Worker', state: 'sent' }),
    '',
  ].join('\n');

  const entries = parseStatusLines(text);
  assert.equal(entries.length, 1);
  assert.equal(entries[0].agent, 'Worker');
  assert.equal(entries[0].state, 'working');
});

test('the latest line per agent and card wins, and a step is cut to 100 characters', () => {
  const entries = parseStatusLines([
    line(120_000, 'alpha-app / live-view', 'Worker', 'sent', 'brief'),
    line(60_000, 'alpha-app / live-view', 'Worker', 'verdict', 'x'.repeat(300)),
  ].join('\n'));
  assert.equal(entries[1].step.length, 100);

  const agents = buildAgents(entries, CANDIDATES, Date.now());
  assert.equal(agents.length, 1);
  assert.equal(agents[0].state, 'finished');
  assert.equal(agents[0].step.length, 100);
});

test('a missing status file means no entries and no error', async () => {
  const missing = path.join(os.tmpdir(), 'projects-reader-no-such-folder', 'agents.jsonl');
  assert.deepEqual(await readStatusFile(missing), []);
});
