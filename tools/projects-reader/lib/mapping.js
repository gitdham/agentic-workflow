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
const QUESTION_TITLE_PREVIEW = 80;

export const REASONS = Object.freeze({
  needsAnswer: 'Needs your answer',
  question: 'A question waits in the decisions file',
  waiting: 'Waiting for you to check the result',
  inProgress: 'Being worked on',
  done: 'Finished',
  resting: 'Resting',
  restingWorking: 'Resting, but an agent is working on it',
});

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function projectPrefixPattern(project) {
  const escaped = escapeRegExp(project);
  return new RegExp(
    `^(?:\\*\\*|__|\`)?${escaped}(?:\\*\\*|__|\`)?(?:\\s*[:·]\\s*|\\s+-\\s+|\\s+)`,
  );
}

function askStartsWithProject(text, project) {
  if (!project) return false;
  return projectPrefixPattern(project).test(text);
}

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
export function questionSortKey(askText) {
  const day = firstValidDate(askText);
  return day
    ? { updatedAt: day, updatedFrom: 'ask' }
    : { updatedAt: null, updatedFrom: 'file' };
}

/**
 * Newest day first, undated after every dated item, and ties keep `seq`: the
 * PROJECTS.md order across products for cards, then product/number order for
 * questions.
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
 * Rule 1 to 6 of the contract, first match wins. `asks` are the open asks
 * that belong to this card.
 */
export function decideColumn(card, asks = []) {
  if (!isNothingNeedsYou(card.needsYou)) {
    return { column: 'needs_review', reason: REASONS.needsAnswer };
  }
  if (asks.length > 0) {
    return { column: 'needs_review', reason: REASONS.question };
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

export function findCardForAsk(askText, cards) {
  const candidates = cards
    .map((card) => ({ card, project: card.project || card.title || '' }))
    .filter((candidate) => candidate.project)
    .sort((a, b) => b.project.length - a.project.length);

  for (const candidate of candidates) {
    if (askStartsWithProject(String(askText ?? ''), candidate.project)) {
      return candidate.card;
    }
  }

  return null;
}

export function stripMarkdown(text) {
  return String(text ?? '')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Markdown-reduced text that keeps authored line breaks, such as options. */
export function stripMarkdownBlock(text) {
  return String(text ?? '')
    .replace(/\r\n?/g, '\n')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`]/g, '')
    .trim();
}

function stripAskProjectPrefix(text, project) {
  const source = String(text ?? '');
  if (!project) return stripMarkdown(source);
  return stripMarkdown(source.replace(projectPrefixPattern(project), ''));
}

function normalizeAskHeading(heading) {
  return stripMarkdown(heading).toLowerCase();
}

/**
 * The usable matched asks in file order. A heading with no text after its
 * project prefix is not a question; equivalent headings collapse after
 * formatting, whitespace, and case normalization, and every distinct body is
 * kept under the first such heading.
 */
function reviewAsksFor(asks, project) {
  const entries = [];
  const byHeading = new Map();

  for (const ask of asks ?? []) {
    const heading = stripAskProjectPrefix(ask?.text, project);
    const key = normalizeAskHeading(heading);
    if (!heading || !key) continue;

    const body = stripMarkdownBlock(ask?.body);
    let entry = byHeading.get(key);
    if (!entry) {
      entry = { heading, bodies: [] };
      byHeading.set(key, entry);
      entries.push(entry);
    }
    if (body && !entry.bodies.includes(body)) entry.bodies.push(body);
  }

  return entries;
}

/**
 * The reviewed card's first explicit item, in the existing rule precedence:
 * a readable `Needs you`, the first distinct matched ask, then `Now` as status
 * context only. Returns null when the card has nothing readable to add.
 */
function reviewContextFor(card, asks, project) {
  const needsYouText = stripMarkdown(card.needsYou);
  const needsYou = isNothingNeedsYou(needsYouText) ? '' : needsYouText;
  const askEntries = reviewAsksFor(asks, project);
  const now = stripMarkdown(card.now);

  // A decision heading that normalizes to the displayed `Needs you` text is
  // the same explicit ask, not an additional one. Its distinct authored body
  // belongs under that ask; the remaining asks keep their file order.
  let needsYouBodies = [];
  let remainingAsks = askEntries;
  if (needsYou) {
    const needsYouKey = normalizeAskHeading(needsYou);
    const duplicateIndex = askEntries.findIndex(
      (entry) => normalizeAskHeading(entry.heading) === needsYouKey,
    );
    if (duplicateIndex >= 0) {
      needsYouBodies = askEntries[duplicateIndex].bodies;
      remainingAsks = askEntries.filter((entry, index) => index !== duplicateIndex);
    }
  }

  let preview = null;
  if (needsYou) preview = { kind: 'needs-you', text: needsYou };
  else if (remainingAsks.length > 0) preview = { kind: 'ask', text: remainingAsks[0].heading };
  else if (now) preview = { kind: 'status', text: now };

  if (!needsYou && remainingAsks.length === 0 && !preview) return null;

  return {
    needsYou: needsYou || null,
    needsYouBodies,
    asks: remainingAsks,
    preview,
    moreAsks: Math.max(0, remainingAsks.length - (preview?.kind === 'ask' ? 1 : 0)),
  };
}

export function cardToItem(product, card, { asks = [], agents = [] } = {}) {
  const productName = card.product || product.name || '';
  const projectName = card.project || card.title || '';
  const decision = decideColumn(card, asks);
  const { updatedAt, updatedFrom } = cardSortKey(card, agents);
  const details = { goal: card.goal, now: card.now };
  if (decision.column === 'needs_review') {
    const review = reviewContextFor(card, asks, projectName);
    if (review) Object.assign(details, review);
  }

  return {
    column: decision.column,
    item: {
      id: `card:${productName}/${projectName}`,
      type: 'card',
      title: projectName,
      product: productName || null,
      kind: 'Project',
      reason: decision.reason,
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

export function questionToItem(productName, ask, index) {
  const askText = ask.fullText ?? ask.text;
  const { updatedAt, updatedFrom } = questionSortKey(askText);
  const heading = stripMarkdown(ask.text);
  const body = stripMarkdownBlock(ask.body);

  return {
    id: `q:${productName}:${index}`,
    type: 'question',
    title: heading,
    product: productName || null,
    kind: 'Question',
    reason: REASONS.question,
    age: updatedAt,
    updatedAt,
    updatedFrom,
    machine: null,
    details: {
      heading,
      body,
      headingLong: Array.from(heading).length > QUESTION_TITLE_PREVIEW,
    },
    agents: [],
    fromBacklog: null,
  };
}

function hasLiveAgent(agents) {
  return agents.some((agent) => agent.state === 'running' || agent.state === 'quiet');
}

/**
 * Build the four columns and the folded resting group from the parsed cards
 * and the open asks of their decision files. Pure; no I/O.
 */
export function mapBoard({ model, decisionAsks = new Map(), agentsByCard = new Map() } = {}) {
  const columns = { backlog: [], in_progress: [], needs_review: [], done: [] };
  const resting = [];
  const entries = [];
  const questions = [];
  const knownProducts = new Set();
  let nextSeq = 0;

  for (const product of model.products ?? []) {
    const productName = product.name || '';
    knownProducts.add(productName);

    const asks = decisionAsks.get(productName) ?? [];
    const cardAsks = new Map();
    const unmatched = [];

    for (const ask of asks) {
      const card = findCardForAsk(ask.text, product.cards ?? []);
      if (!card) {
        unmatched.push(ask);
        continue;
      }
      const existing = cardAsks.get(card);
      if (existing) existing.push(ask);
      else cardAsks.set(card, [ask]);
    }

    for (const card of product.cards ?? []) {
      const cardId = cardIdFor(productName, card);
      const { column, item } = cardToItem(product, card, {
        asks: cardAsks.get(card) ?? [],
        agents: agentsByCard.get(cardId) ?? [],
      });
      entries.push({ seq: nextSeq, updatedAt: item.updatedAt, column, item });
      nextSeq += 1;
    }

    unmatched.forEach((ask, index) => {
      const item = questionToItem(productName, ask, index + 1);
      questions.push({
        index: index + 1,
        product: productName,
        column: 'needs_review',
        item,
      });
    });
  }

  for (const [productName, asks] of decisionAsks) {
    if (knownProducts.has(productName)) continue;
    asks.forEach((ask, index) => {
      const item = questionToItem(productName, ask, index + 1);
      questions.push({
        index: index + 1,
        product: productName,
        column: 'needs_review',
        item,
      });
    });
  }

  questions.sort((a, b) => {
    if (a.product !== b.product) return a.product < b.product ? -1 : 1;
    return a.index - b.index;
  });
  for (const question of questions) {
    entries.push({
      seq: nextSeq,
      updatedAt: question.item.updatedAt,
      column: question.column,
      item: question.item,
    });
    nextSeq += 1;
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
