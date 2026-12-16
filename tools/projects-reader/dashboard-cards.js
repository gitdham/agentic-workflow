#!/usr/bin/env node
/**
 * Card output for OpenBot's Dashboard `refresh` command.
 * Usage: node tools/projects-reader/dashboard-cards.js <server|board|needs|warnings|agents|cards|projects|columns> [part] [parts]
 * Everything is built from the data server's JSON (GET /api/v1/board and /health); this file
 * reads no files and has no reading rules. PROJECTS_SERVER_URL overrides the address.
 * A text card keeps about 2000 characters, so long output is split into parts: `cards 2 6`
 * prints part 2 of the card details, one of 6 dashboard cards (the second number is how many
 * such cards exist). Parts are packed full, so one may end mid-card. Nothing is cut silently.
 * When the server is down or answers badly, it prints one clear line and exits 0.
 */

const DEFAULT_URL = 'http://127.0.0.1:4620';
const TIMEOUT_MS = 3000;
const PART_LIMIT = 1850; // leaves room for the part heading and the "not shown" note
const MIN_PART = Math.floor(PART_LIMIT * 0.8); // an earlier line break or space wastes too much
const NO_MORE_CARDS = 'No more card details';
const NOT_RUNNING =
  'Data server not running. Start it: node tools/projects-server/server.js (in C:\\Users\\xx\\workspace)';
// The Board card is a chart card and rejects plain text, so its down state is a valid
// one-row chart. Otherwise the card would keep showing old numbers as if they were current.
const BOARD_DOWN = [
  'type: bar',
  `title: ${NOT_RUNNING}`,
  'unit: cards',
  'column,count',
  'Data server not running,0',
].join('\n');

const MODES = ['server', 'board', 'needs', 'warnings', 'agents', 'cards', 'projects', 'columns'];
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

const LABEL = Object.fromEntries(COLUMN_NAMES);

function mark(unconfirmed) {
  return unconfirmed ? ' [unconfirmed]' : '';
}

function server(doc, health) {
  const count = (key) => `${LABEL[key]} ${doc.columns[key].length}`;
  return [
    `Data server: running (health ok: ${health.ok}, API version ${health.version})`,
    `Board format version: ${doc.version}`,
    `Fetched: ${new Date().toLocaleString('sv-SE')}`,
    `Columns: ${COLUMN_NAMES.map(([key]) => count(key)).join(', ')}`,
    `Needs you: ${doc.needs.length}`,
    `Warnings: ${doc.warnings.length}`,
    `Cards: ${doc.cards.length} · Projects: ${doc.projects.length} · Agents: ${doc.agents.length}`,
  ].join('\n');
}

function needs(doc) {
  if (doc.needs.length === 0) return 'Nothing needs you';
  return doc.needs.map((item) => [
    `- ${oneLine(item.title)}: ${oneLine(item.ask)}`,
    ...(item.body ? [`  ${oneLine(item.body)}`] : []),
    `  ${item.type} · from ${item.source} · product ${item.product ?? 'none'} · changed ${item.updatedAt ?? 'unknown'} (${item.updatedFrom})`,
  ].join('\n')).join('\n');
}

function warnings(doc) {
  if (doc.warnings.length === 0) return 'No warnings (0)';
  return [
    `Warnings: ${doc.warnings.length}`,
    ...doc.warnings.map((w) => `- ${w.file} line ${w.line} (${w.code}): ${oneLine(w.reason)}\n  Text: ${oneLine(w.text)}`),
  ].join('\n');
}

function agents(doc) {
  if (doc.agents.length === 0) return 'No live agents';
  const byCard = new Map();
  for (const agent of doc.agents) {
    const list = byCard.get(agent.card) ?? [];
    list.push(agent);
    byCard.set(agent.card, list);
  }
  return [...byCard].map(([card, list]) => [
    `${oneLine(card)} (${LABEL[list[0].column] ?? list[0].column})`,
    ...list.map((a) => `- ${oneLine(a.agent)} [${a.state}]${a.step ? `: ${oneLine(a.step)}` : ''} · ${a.lastEventAt}`),
  ].join('\n')).join('\n\n');
}

function reviewLines(review) {
  if (!review) return [];
  const lines = [];
  const shown = new Set();
  const add = (label, text) => {
    lines.push(`  ${label}: ${oneLine(text)}`);
    shown.add(oneLine(text));
  };
  if (review.needsYou) add('Review needs you', review.needsYou);
  for (const body of review.needsYouBodies) add('Detail', body);
  for (const ask of review.asks) {
    add('Decision ask', ask.heading);
    for (const body of ask.bodies) add('Detail', body);
  }
  if (review.preview) {
    const text = oneLine(review.preview.text);
    lines.push(`  Preview (${review.preview.kind}): ${shown.has(text) ? 'shown above' : text}`);
  }
  lines.push(`  More asks: ${review.moreAsks}`);
  return lines;
}

function cardBlock(card) {
  const u = card.unconfirmed;
  return [
    `${oneLine(card.title)} [${card.status ?? 'no status'}] · PROJECTS.md line ${card.line ?? 'unknown'}`,
    `  Why here: ${oneLine(card.reason)}`,
    `  Goal: ${oneLine(card.goal)}${mark(u.goal)}`,
    `  Why: ${oneLine(card.why)}${mark(u.why)}`,
    `  Done when: ${oneLine(card.doneWhen)}${mark(u.doneWhen)}`,
    `  Now: ${oneLine(card.now)}${mark(u.now)}`,
    `  Needs you: ${oneLine(card.needsYou)}${mark(u.needsYou)}`,
    `  Updated: ${card.updated ?? 'not written'} · changed ${card.updatedAt ?? 'unknown'} (${card.updatedFrom}) · ${card.machine}`,
    ...reviewLines(card.review),
  ].join('\n');
}

function cards(doc) {
  const byId = new Map(doc.cards.map((card) => [card.id, card]));
  const questions = new Map(doc.needs.map((need) => [need.id, need.title]));
  return COLUMN_NAMES.map(([key, label]) => {
    const ids = doc.columns[key];
    const blocks = ids.map((id) => (byId.has(id) ? cardBlock(byId.get(id)) : `Question: ${oneLine(questions.get(id) ?? id)}`));
    return [`== ${label} (${ids.length}) ==`, ...(blocks.length > 0 ? blocks : ['(none)'])].join('\n\n');
  }).join('\n\n');
}

function projects(doc) {
  if (doc.projects.length === 0) return 'No projects';
  const titles = new Map(doc.cards.map((card) => [card.id, card.title]));
  return doc.projects.map((p) => [
    `${oneLine(p.name)} · PROJECTS.md line ${p.line}`,
    `  ${oneLine(p.description) || 'No description'}${mark(p.descriptionUnconfirmed)}`,
    `  Cards (${p.cardIds.length}): ${p.cardIds.map((id) => oneLine(titles.get(id) ?? id)).join(', ') || 'none'}`,
  ].join('\n')).join('\n\n');
}

const RENDER = { server, board, needs, warnings, agents, cards, projects, columns };

/** Where to end a part: after a line break, else a space, near the limit; else exactly at it. */
function cutAt(text) {
  for (const separator of ['\n', ' ']) {
    const at = text.lastIndexOf(separator, PART_LIMIT - 1) + 1;
    if (at >= MIN_PART) return at;
  }
  // Never cut a two-unit character (an emoji) in half.
  return /[\uD800-\uDBFF]/.test(text[PART_LIMIT - 1]) ? PART_LIMIT - 1 : PART_LIMIT;
}

/** Split text into tightly packed parts of at most PART_LIMIT. Joined, they are the text again. */
function split(text) {
  const parts = [];
  let rest = text;
  while (rest.length > PART_LIMIT) {
    const at = cutAt(rest);
    parts.push(rest.slice(0, at));
    rest = rest.slice(at);
  }
  parts.push(rest);
  return parts;
}

function paginate(text, part, slots, emptyText) {
  const parts = split(text);
  if (part === 1 && parts.length === 1) return text;
  if (part > parts.length) return emptyText ?? `Nothing more to show (${parts.length} part(s) in total)`;
  const hidden = part === slots ? parts.length - slots : 0;
  return [
    `(part ${part} of ${parts.length})`,
    parts[part - 1],
    ...(hidden > 0 ? [`... ${hidden} more part(s) not shown`] : []),
  ].join('\n');
}

async function getJson(path) {
  const base = (process.env.PROJECTS_SERVER_URL || DEFAULT_URL).replace(/\/+$/, '');
  try {
    const res = await fetch(`${base}${path}`, { signal: AbortSignal.timeout(TIMEOUT_MS) });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

async function fetchBoard() {
  const doc = await getJson('/api/v1/board');
  return doc && Array.isArray(doc.cards) && doc.columns ? doc : null;
}

async function main() {
  const [mode, ...extra] = process.argv.slice(2);
  if (!MODES.includes(mode)) {
    console.error(`Usage: dashboard-cards.js <${MODES.join('|')}>`);
    process.exitCode = 2;
    return;
  }

  const [part = 1, slots = part] = extra.map(Number);
  const badNumber = [part, slots].some((n) => !Number.isInteger(n) || n < 1);
  if (extra.length > 2 || badNumber || (mode === 'board' && extra.length > 0)) {
    console.error(`Unknown option: ${extra[0]}`);
    process.exitCode = 2;
    return;
  }

  const doc = await fetchBoard();
  const health = doc && mode === 'server' ? await getJson('/api/v1/health') : null;
  const up = doc && (mode !== 'server' || health);
  if (!up) console.log(mode === 'board' ? BOARD_DOWN : NOT_RUNNING);
  else if (mode === 'board') console.log(board(doc));
  else console.log(paginate(RENDER[mode](doc, health), part, slots, mode === 'cards' ? NO_MORE_CARDS : undefined));
}

main().catch((error) => {
  console.error(`dashboard-cards failed: ${error.message}`);
  process.exitCode = 1;
});
