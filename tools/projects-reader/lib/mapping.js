const WAITING_PHRASES = [
  'waiting for you',
  'waits for you',
  'waiting for the user',
  'waits for the user',
  'ready for you',
  'in review',
  'unreviewed',
  'not yet confirmed',
  'still to try',
  'ready to review',
];

const DONE_WORDS = /\b(?:done|accepted|closed|retired|frozen|dropped)\b/i;
const DATE = /\b\d{4}-\d{2}-\d{2}\b/g;
const FULL_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const FIRST_CLAUSE_END = /[;:(]/;

export const REASONS = Object.freeze({
  needsAnswer: 'Needs your answer',
  waiting: 'Waiting for you to check the result',
  inProgress: 'Being worked on',
  done: 'Finished',
  resting: 'Resting',
  restingWorking: 'Resting, but an agent is working on it',
});

export function isNothingNeedsYou(value) {
  const text = String(value ?? '').trim();
  return text === '' || /^nothing\.?$/i.test(text);
}

export function hasWaitingPhrase(nowText) {
  const text = String(nowText ?? '').toLowerCase();
  return WAITING_PHRASES.some((phrase) => text.includes(phrase));
}

export function firstClause(nowText) {
  const text = String(nowText ?? '');
  const index = text.search(FIRST_CLAUSE_END);
  return index < 0 ? text : text.slice(0, index);
}

export function hasDoneWord(nowText) {
  return DONE_WORDS.test(firstClause(nowText));
}

export function newestDate(text) {
  const matches = String(text ?? '').match(DATE);
  if (!matches) return null;
  return matches.reduce((newest, date) => (date > newest ? date : newest), matches[0]);
}

export function firstDate(text) {
  const match = String(text ?? '').match(DATE);
  return match ? match[0] : null;
}

/** A real calendar date in `YYYY-MM-DD` form; `2026-02-30` is not one. */
export function isValidDate(value) {
  const match = FULL_DATE.exec(String(value ?? '').trim());
  if (!match) return false;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  return date.getUTCFullYear() === year
    && date.getUTCMonth() === month - 1
    && date.getUTCDate() === day;
}

/** The newest valid date in the text, or null when none is a real date. */
export function newestValidDate(text) {
  const matches = String(text ?? '').match(DATE) ?? [];
  let newest = null;
  for (const date of matches) {
    if (!isValidDate(date)) continue;
    if (newest === null || date > newest) newest = date;
  }
  return newest;
}

/** The first valid date in the text, or null when none is a real date. */
export function firstValidDate(text) {
  const matches = String(text ?? '').match(DATE) ?? [];
  for (const date of matches) {
    if (isValidDate(date)) return date;
  }
  return null;
}

function localDay(value) {
  const ms = typeof value === 'number' ? value : Date.parse(String(value ?? ''));
  if (!Number.isFinite(ms)) return null;

  const date = new Date(ms);
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

function newestAgentDay(agents) {
  let newestMs = -Infinity;
  let newest = null;
  for (const agent of agents ?? []) {
    const ms = Date.parse(String(agent?.lastEventAt ?? ''));
    if (!Number.isFinite(ms)) continue;
    if (ms < newestMs) continue;
    const day = localDay(ms);
    if (!day) continue;
    newestMs = ms;
    newest = day;
  }
  return newest;
}

/**
 * The change day of a card, first match wins: its `Updated:` line, the newest
 * `lastEventAt` among its shown agents as a local calendar day, the newest
 * valid date in `Now`, or no day at all.
 */
export function cardSortKey(card, agents = []) {
  const updated = String(card?.updated ?? '').trim();
  if (isValidDate(updated)) return { updatedAt: updated, updatedFrom: 'updated' };

  const agentDay = newestAgentDay(agents);
  if (agentDay) return { updatedAt: agentDay, updatedFrom: 'agent' };

  const nowDay = newestValidDate(card?.now);
  if (nowDay) return { updatedAt: nowDay, updatedFrom: 'now' };

  return { updatedAt: null, updatedFrom: 'file' };
}

/** A question's change day is the first valid date in its ask text. */
/**
 * Newest day first, undated after every dated item, and ties keep `seq` in
 * PROJECTS.md card order.
 */
export function compareCards(a, b) {
  if (a.updatedAt && b.updatedAt) {
    if (a.updatedAt !== b.updatedAt) return a.updatedAt < b.updatedAt ? 1 : -1;
  } else if (a.updatedAt) {
    return -1;
  } else if (b.updatedAt) {
    return 1;
  }
  return a.seq - b.seq;
}

export function machineFor(nowText) {
  return /work-pc/i.test(String(nowText ?? '')) ? 'Work PC' : 'Laptop';
}

/**
 * Rule 1 to 6 of the contract, first match wins.
 */
export function decideColumn(card) {
  if (!isNothingNeedsYou(card.needsYou)) {
    return { column: 'needs_review', reason: REASONS.needsAnswer };
  }
  if (hasWaitingPhrase(card.now)) {
    return { column: 'needs_review', reason: REASONS.waiting };
  }
  if (card.status === 'active') {
    return { column: 'in_progress', reason: REASONS.inProgress };
  }
  if (hasDoneWord(card.now)) {
    return { column: 'done', reason: REASONS.done };
  }
  return { column: 'backlog', reason: REASONS.resting };
}

export function cardIdFor(productName, card) {
  const productForId = card.product || productName;
  const project = card.project || card.title || '';
  return `card:${productForId}/${project}`;
}

/**
 * Every parsed card as its id plus the two task-text forms an agent may name.
 * Pure; the session linking uses these candidates.
 */
export function cardCandidates(model) {
  const candidates = [];
  for (const product of model?.products ?? []) {
    const productName = product.name || '';
    for (const card of product.cards ?? []) {
      const id = cardIdFor(productName, card);
      const productForId = card.product || productName;
      const project = card.project || card.title || '';
      candidates.push({ id, spaced: `${productForId} / ${project}`, tight: `${productForId}/${project}` });
    }
  }
  return candidates;
}

export function stripMarkdown(text) {
  return String(text ?? '')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function cardToItem(product, card, { agents = [] } = {}) {
  const productName = card.product || product.name || '';
  const projectName = card.project || card.title || '';
  const placement = decideColumn(card);
  const { updatedAt, updatedFrom } = cardSortKey(card, agents);
  const details = { goal: card.goal, now: card.now };
  if (placement.column === 'needs_review') {
    const needsYou = stripMarkdown(card.needsYou);
    details.needsYou = isNothingNeedsYou(needsYou) ? null : needsYou;
    details.needsYouBodies = [];
    details.asks = [];
    details.preview = details.needsYou
      ? { kind: 'needs-you', text: details.needsYou }
      : { kind: 'status', text: stripMarkdown(card.now) };
    details.moreAsks = 0;
  }

  return {
    column: placement.column,
    item: {
      id: `card:${productName}/${projectName}`,
      type: 'card',
      title: projectName,
      product: productName || null,
      kind: 'Project',
      reason: placement.reason,
      age: updatedAt,
      updatedAt,
      updatedFrom,
      machine: machineFor(card.now),
      details,
      agents,
      fromBacklog: null,
    },
  };
}

function hasLiveAgent(agents) {
  return agents.some((agent) => agent.state === 'running' || agent.state === 'quiet');
}

/**
 * Build the four columns and the folded resting group from parsed cards.
 * Pure; no I/O.
 */
export function mapBoard({ model, agentsByCard = new Map() } = {}) {
  const columns = { backlog: [], in_progress: [], needs_review: [], done: [] };
  const resting = [];
  const entries = [];
  let nextSeq = 0;

  for (const product of model.products ?? []) {
    const productName = product.name || '';
    for (const card of product.cards ?? []) {
      const cardId = cardIdFor(productName, card);
      const { column, item } = cardToItem(product, card, {
        agents: agentsByCard.get(cardId) ?? [],
      });
      entries.push({ seq: nextSeq, updatedAt: item.updatedAt, column, item });
      nextSeq += 1;
    }

  }

  entries.sort(compareCards);

  for (const entry of entries) {
    if (entry.column === 'backlog') {
      if (hasLiveAgent(entry.item.agents)) {
        entry.item.reason = REASONS.restingWorking;
        columns.backlog.push(entry.item);
      } else {
        resting.push(entry.item);
      }
      continue;
    }
    columns[entry.column].push(entry.item);
  }

  return { columns, resting };
}
