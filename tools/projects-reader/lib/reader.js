import { readFile } from 'node:fs/promises';
import path from 'node:path';

import { buildAgents, readStatusFile } from './agents.js';
import { loadDecisionAsks } from './decisions.js';
import { cardCandidates, cardIdFor, mapBoard } from './mapping.js';
import { parseProjects } from './parse.js';
import { collectWarnings } from './warnings.js';

export const VERSION = 1;
const COLUMN_KEYS = ['backlog', 'in_progress', 'needs_review', 'done'];

function askFor(item) {
  if (item.type === 'question') return item.details?.heading || item.title;
  const details = item.details ?? {};
  return details.needsYou || details.asks?.[0]?.heading || item.reason;
}

function reviewFor(item) {
  const { goal, now, ...review } = item.details ?? {};
  return Object.keys(review).length > 0 ? review : null;
}

function needsEntry(item) {
  const details = item.details ?? {};
  const when = { updatedAt: item.updatedAt, updatedFrom: item.updatedFrom };
  if (item.type === 'question') {
    return {
      id: item.id,
      type: 'question',
      product: item.product,
      title: item.title,
      ask: askFor(item),
      body: details.body || null,
      source: 'decision',
      ...when,
    };
  }
  let source = 'status';
  if (details.needsYou) source = 'needs_you';
  else if (details.asks?.length > 0) source = 'decision';
  return {
    id: item.id,
    type: 'card',
    product: item.product,
    title: `${item.product} / ${item.title}`,
    ask: askFor(item),
    body: details.needsYouBodies?.[0] ?? details.asks?.[0]?.bodies?.[0] ?? null,
    source,
    ...when,
  };
}

/**
 * Read the workspace at `root` and return the reader document. Read-only:
 * PROJECTS.md, the decision files and .omboard/agents.jsonl are only read.
 */
export async function readWorkspace(root, { now = new Date() } = {}) {
  const workspace = path.resolve(root);
  const nowDate = now instanceof Date ? now : new Date(now);
  const warnings = [];

  let model = { products: [] };
  try {
    const text = await readFile(path.join(workspace, 'PROJECTS.md'), 'utf8');
    model = parseProjects(text);
    warnings.push(...collectWarnings(model, 'PROJECTS.md'));
  } catch (error) {
    warnings.push({
      code: 'projects_unreadable',
      file: 'PROJECTS.md',
      line: 0,
      text: '',
      reason: error.code === 'ENOENT' ? 'PROJECTS.md was not found.' : 'PROJECTS.md could not be read.',
    });
  }

  const { byProduct, errors } = await loadDecisionAsks(workspace);
  for (const error of errors) {
    warnings.push({ code: 'decisions_unreadable', file: 'decisions', line: 0, text: '', reason: error.message });
  }

  const candidates = cardCandidates(model);
  const entries = await readStatusFile(path.join(workspace, '.omboard', 'agents.jsonl'));
  const agentList = buildAgents(entries, candidates, nowDate.getTime());
  const agentsByCard = new Map();
  for (const agent of agentList) {
    const list = agentsByCard.get(agent.cardId) ?? [];
    list.push({ lastEventAt: agent.lastEventAt, state: agent.state });
    agentsByCard.set(agent.cardId, list);
  }

  const board = mapBoard({ model, decisionAsks: byProduct, agentsByCard });

  const rawCards = new Map();
  const projects = [];
  for (const product of model.products) {
    const ids = [];
    for (const card of product.cards) {
      const id = cardIdFor(product.name, card);
      rawCards.set(id, card);
      ids.push(id);
    }
    projects.push({
      name: product.name,
      description: product.product,
      descriptionUnconfirmed: product.productUnconfirmed,
      line: product.line,
      cardIds: ids,
    });
  }

  const columns = { backlog: [], in_progress: [], needs_review: [], done: [] };
  const columnOf = new Map();
  const cards = [];
  const needs = [];

  const place = (items, column) => {
    for (const item of items) {
      columns[column].push(item.id);
      columnOf.set(item.id, column);
      if (item.type === 'question') {
        needs.push(needsEntry(item));
        continue;
      }
      const raw = rawCards.get(item.id);
      cards.push({
        id: item.id,
        product: item.product,
        project: item.title,
        title: `${item.product} / ${item.title}`,
        status: raw?.status || null,
        column,
        reason: item.reason,
        goal: raw?.goal ?? '',
        why: raw?.why ?? '',
        doneWhen: raw?.doneWhen ?? '',
        now: raw?.now ?? '',
        needsYou: raw?.needsYou ?? '',
        updated: raw?.updated || null,
        updatedAt: item.updatedAt,
        updatedFrom: item.updatedFrom,
        machine: item.machine,
        review: reviewFor(item),
        line: raw?.line ?? null,
        unconfirmed: raw ? { ...raw.unconfirmed } : {},
      });
      if (column === 'needs_review') needs.push(needsEntry(item));
    }
  };

  for (const key of COLUMN_KEYS) {
    const items = key === 'backlog' ? [...board.columns.backlog, ...board.resting] : board.columns[key];
    place(items, key);
  }

  const agents = agentList
    .filter((agent) => columnOf.get(agent.cardId) && columnOf.get(agent.cardId) !== 'done')
    .map((agent) => ({
      cardId: agent.cardId,
      card: agent.cardId.replace(/^card:/, '').replace('/', ' / '),
      column: columnOf.get(agent.cardId),
      agent: agent.agent,
      state: agent.state,
      step: agent.step,
      lastEventAt: agent.lastEventAt,
    }));

  return { version: VERSION, projects, cards, columns, needs, agents, warnings };
}
