#!/usr/bin/env node
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { readWorkspace } from './lib/reader.js';

/**
 * Card output for OpenBot's Dashboard `refresh` command.
 * Usage: node tools/projects-reader/dashboard-cards.js <board|columns|needs|agents>
 *        [--root <dir>] [--now <ISO time>]
 * Everything is built from the reader's JSON; this file has no reading rules.
 */

const MODES = ['board', 'columns', 'needs', 'agents'];
const COLUMN_NAMES = [
  ['backlog', 'Backlog'],
  ['in_progress', 'In progress'],
  ['needs_review', 'Needs review'],
  ['done', 'Done'],
];
const DEFAULT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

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

function parseFlags(argv) {
  const options = {};
  for (let index = 0; index < argv.length; index += 2) {
    const flag = argv[index];
    if (flag !== '--root' && flag !== '--now') throw new Error(`Unknown option: ${flag}`);
    if (argv[index + 1] === undefined) throw new Error(`Missing value for ${flag}`);
    options[flag.slice(2)] = argv[index + 1];
  }
  return options;
}

async function main() {
  const [mode, ...flags] = process.argv.slice(2);
  if (!MODES.includes(mode)) {
    console.error(`Usage: dashboard-cards.js <${MODES.join('|')}>`);
    process.exitCode = 2;
    return;
  }

  const options = parseFlags(flags);
  const now = options.now ? new Date(options.now) : new Date();
  if (Number.isNaN(now.getTime())) throw new Error(`Invalid --now: ${options.now}`);

  const doc = await readWorkspace(options.root ?? DEFAULT_ROOT, { now });
  console.log(RENDER[mode](doc));
}

main().catch((error) => {
  console.error(`dashboard-cards failed: ${error.message}`);
  process.exitCode = 1;
});
