#!/usr/bin/env node
/**
 * Card output for OpenBot's Dashboard `refresh` command.
 * Usage: node tools/projects-reader/dashboard-cards.js <board|columns|needs|agents>
 * Everything is built from the data server's JSON (GET /api/v1/board); this file
 * reads no files and has no reading rules. PROJECTS_SERVER_URL overrides the address.
 * When the server is down or answers badly, it prints one clear line and exits 0.
 */

const DEFAULT_URL = 'http://127.0.0.1:4620';
const TIMEOUT_MS = 3000;
const NOT_RUNNING =
  'Data server not running. Start it: node tools/projects-server/server.js (in C:\\Users\\xx\\workspace)';
// The Board card is a chart card and rejects plain text, so its down state is a valid
// one-row chart. Otherwise the card would keep showing old numbers as if they were current.
const BOARD_DOWN = [
  'type: bar',
  'title: Data server not running - start: node tools/projects-server/server.js',
  'unit: cards',
  'column,count',
  'Data server not running,0',
].join('\n');

const MODES = ['board', 'columns', 'needs', 'agents'];
const COLUMN_NAMES = [
  ['backlog', 'Backlog'],
  ['in_progress', 'In progress'],
  ['needs_review', 'Needs review'],
  ['done', 'Done'],
];

function oneLine(text) {
  return String(text ?? '').replace(/\s+/g, ' ').trim();
}

function board(doc) {
  return [
    'type: bar',
    'title: omboard board',
    'unit: cards',
    'column,count',
    ...COLUMN_NAMES.map(([key, label]) => `${label},${doc.columns[key].length}`),
  ].join('\n');
}

function columns(doc) {
  const names = new Map();
  for (const card of doc.cards) names.set(card.id, card.title);
  for (const need of doc.needs) if (!names.has(need.id)) names.set(need.id, need.title);

  const blocks = [];
  for (const [key, label] of COLUMN_NAMES) {
    const ids = doc.columns[key];
    const lines = ids.length > 0 ? ids.map((id) => `- ${oneLine(names.get(id) ?? id)}`) : ['- (none)'];
    blocks.push(`${label} (${ids.length})`, ...lines, '');
  }
  return blocks.join('\n').trimEnd();
}

function needs(doc) {
  if (doc.needs.length === 0) return 'Nothing needs you';
  return doc.needs.map((item) => `- ${oneLine(item.title)}: ${oneLine(item.ask)}`).join('\n');
}

function agents(doc) {
  const live = doc.agents.filter((agent) => agent.state === 'running' || agent.state === 'quiet');
  const byCard = new Map();
  for (const agent of live) {
    const list = byCard.get(agent.cardId) ?? [];
    list.push(agent);
    byCard.set(agent.cardId, list);
  }

  const groups = [];
  for (const card of doc.cards) {
    const list = byCard.get(card.id);
    if (!list) continue;
    groups.push(
      oneLine(card.title),
      ...list.map((agent) => `- ${oneLine(agent.agent)}${agent.step ? `: ${oneLine(agent.step)}` : ''}`),
      '',
    );
  }
  return groups.length === 0 ? 'No live agents' : groups.join('\n').trimEnd();
}

const RENDER = { board, columns, needs, agents };

async function fetchBoard() {
  const base = (process.env.PROJECTS_SERVER_URL || DEFAULT_URL).replace(/\/+$/, '');
  try {
    const res = await fetch(`${base}/api/v1/board`, { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!res.ok) return null;
    const doc = await res.json();
    return doc && Array.isArray(doc.cards) && doc.columns ? doc : null;
  } catch {
    return null;
  }
}

async function main() {
  const [mode, ...extra] = process.argv.slice(2);
  if (!MODES.includes(mode)) {
    console.error(`Usage: dashboard-cards.js <${MODES.join('|')}>`);
    process.exitCode = 2;
    return;
  }

  if (extra.length > 0) {
    console.error(`Unknown option: ${extra[0]}`);
    process.exitCode = 2;
    return;
  }

  const doc = await fetchBoard();
  console.log(doc ? RENDER[mode](doc) : mode === 'board' ? BOARD_DOWN : NOT_RUNNING);
}

main().catch((error) => {
  console.error(`dashboard-cards failed: ${error.message}`);
  process.exitCode = 1;
});
