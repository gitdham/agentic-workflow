import { readFile } from 'node:fs/promises';

import { matchCard } from './match.js';

/**
 * Agents from `<root>/.omboard/agents.jsonl`. A worker appends one JSON line
 * per step:
 *   {"ts":"2026-12-16T10:00:00Z","card":"omboard / x","agent":"Worker",
 *    "state":"sent|working|verdict|done","step":"<= 100 chars"}
 * One agent per (agent, card); the newest line wins. Bad lines are skipped.
 * The state and age rules are the omboard rules.
 */

export const STATUS_STATES = Object.freeze(['sent', 'working', 'verdict', 'done']);
export const QUIET_AFTER_MS = 30 * 60 * 1000;
export const SHOW_FINISHED_MS = 30 * 60 * 1000;
export const DROP_QUIET_AFTER_MS = 24 * 60 * 60 * 1000;
const STEP_MAX_CHARS = 100;
const RUNNING = new Set(['sent', 'working']);

function cleanText(value, max) {
  return typeof value === 'string' ? value.trim().slice(0, max) : '';
}

export function parseStatusLines(text) {
  const entries = [];
  for (const line of String(text ?? '').split(/\r?\n/)) {
    if (!line.trim()) continue;
    let value;
    try {
      value = JSON.parse(line);
    } catch {
      continue;
    }
    if (!value || typeof value !== 'object' || Array.isArray(value)) continue;

    const ms = Date.parse(value.ts);
    const card = cleanText(value.card, 200);
    const agent = cleanText(value.agent, 60);
    if (!Number.isFinite(ms) || !card || !agent) continue;
    if (!STATUS_STATES.includes(value.state)) continue;

    entries.push({
      ts: new Date(ms).toISOString(),
      ms,
      card,
      agent,
      state: value.state,
      step: cleanText(value.step, STEP_MAX_CHARS),
    });
  }
  return entries;
}

export async function readStatusFile(file) {
  try {
    return parseStatusLines(await readFile(file, 'utf8'));
  } catch {
    return [];
  }
}

/**
 * The shown agents with their card id. `candidates` come from cardCandidates.
 * An agent that names no known card is left out, as on the omboard page.
 */
export function buildAgents(entries, candidates, nowMs) {
  const latest = new Map();
  for (const entry of entries) {
    const key = `${entry.agent}|${entry.card}`;
    const known = latest.get(key);
    if (!known || entry.ms >= known.ms) latest.set(key, entry);
  }

  const agents = [];
  for (const entry of latest.values()) {
    const cardId = matchCard(entry.card, candidates);
    if (!cardId) continue;

    const age = nowMs - entry.ms;
    let state = RUNNING.has(entry.state) ? 'running' : 'finished';
    if (state === 'running' && age > QUIET_AFTER_MS) state = 'quiet';

    const live = state === 'running' || state === 'quiet';
    if (live ? age > DROP_QUIET_AFTER_MS : age >= SHOW_FINISHED_MS) continue;

    agents.push({
      cardId,
      agent: entry.agent,
      state,
      step: entry.step || null,
      lastEventAt: entry.ts,
    });
  }

  const rank = { running: 0, quiet: 1, finished: 2 };
  return agents.sort((a, b) => (
    rank[a.state] - rank[b.state]
      || (a.cardId < b.cardId ? -1 : a.cardId > b.cardId ? 1 : 0)
      || (a.agent < b.agent ? -1 : a.agent > b.agent ? 1 : 0)
  ));
}
