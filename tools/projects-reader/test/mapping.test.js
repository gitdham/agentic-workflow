import test from 'node:test';
import assert from 'node:assert/strict';

import { parseDecisionAsks } from '../lib/decisions.js';
import {
  REASONS,
  cardSortKey,
  compareCards,
  decideColumn,
  firstDate,
  isValidDate,
  machineFor,
  mapBoard,
  newestDate,
  questionSortKey,
} from '../lib/mapping.js';
import { parseProjects } from '../lib/parse.js';
function parseOneCard({ now = 'Work.', status = 'parked', needsYou = undefined } = {}) {
  const needs = needsYou === undefined ? '' : ` · Needs you: ${needsYou}`;
  const text = [
    '# Projects',
    '',
    '## alpha-app',
    '',
    `### alpha-app / alpha-project [${status}]`,
    'Goal: Goal.',
    `Now: ${now}${needs}`,
    '',
  ].join('\n');
  return parseProjects(text).products[0].cards[0];
}

function syntheticBoard(products) {
  const lines = ['# Projects', ''];
  for (const [product, cards] of Object.entries(products)) {
    lines.push(`## ${product}`, '');
    for (const card of cards) {
      lines.push(
        `### ${product} / ${card.project} [${card.status ?? 'parked'}]`,
        `Now: ${card.now ?? 'Unreviewed.'}`,
      );
      if (card.updated !== undefined) lines.push(`Updated: ${card.updated}`);
      lines.push('');
    }
  }
  return parseProjects(lines.join('\n'));
}

function localMidday(year, month, day) {
  return new Date(year, month - 1, day, 12).toISOString();
}

test('a card sort key takes Updated, its shown agents, Now, then the file', () => {
  const agent = [{ state: 'running', lastEventAt: localMidday(2026, 12, 11) }];

  assert.deepEqual(
    cardSortKey({ updated: '2026-12-12', now: 'Unreviewed since 2026-12-01.' }, agent),
    { updatedAt: '2026-12-12', updatedFrom: 'updated' },
  );
  assert.deepEqual(
    cardSortKey({ updated: '', now: 'Unreviewed since 2026-12-01.' }, agent),
    { updatedAt: '2026-12-11', updatedFrom: 'agent' },
  );
  assert.deepEqual(
    cardSortKey({ updated: '', now: 'Unreviewed since 2026-11-04.' }),
    { updatedAt: '2026-11-04', updatedFrom: 'now' },
  );
  assert.deepEqual(
    cardSortKey({ updated: '', now: 'Unreviewed.' }),
    { updatedAt: null, updatedFrom: 'file' },
  );
  assert.deepEqual(
    cardSortKey({ updated: '2026-02-30', now: 'Unreviewed 2026-12-03.' }),
    { updatedAt: '2026-12-03', updatedFrom: 'now' },
  );
});

test('a card shows its sort day as age, and a column never ages upward', () => {
  const model = syntheticBoard({
    'sample-product': [
      { project: 'updated-wins', status: 'active', now: 'Work, seen 2026-12-01.', updated: '2026-12-12' },
      { project: 'agent-day', status: 'active', now: 'Work, seen 2026-12-01.' },
      { project: 'now-day', status: 'active', now: 'Work, seen 2026-12-05 and 2026-12-08, plus 2026-02-30.' },
      { project: 'undated', status: 'active', now: 'Work.' },
    ],
  });
  const board = mapBoard({
    model,
    agentsByCard: new Map([
      ['card:sample-product/agent-day', [{ state: 'running', lastEventAt: localMidday(2026, 12, 10) }]],
    ]),
  });

  const items = board.columns.in_progress;
  assert.deepEqual(items.map((item) => item.id), [
    'card:sample-product/updated-wins',
    'card:sample-product/agent-day',
    'card:sample-product/now-day',
    'card:sample-product/undated',
  ]);
  assert.deepEqual(items.map((item) => item.age), ['2026-12-12', '2026-12-10', '2026-12-08', null]);
  for (const item of items) assert.equal(item.age, item.updatedAt);

  const ages = items.map((item) => item.age).filter((age) => age !== null);
  for (let i = 1; i < ages.length; i += 1) {
    assert.ok(ages[i - 1] >= ages[i], `${ages[i - 1]} then ${ages[i]}`);
  }
});

test('date helpers accept only real calendar days and find the newest or first valid one', () => {
  assert.equal(isValidDate('2026-12-13'), true);
  assert.equal(isValidDate('2024-02-29'), true);
  assert.equal(isValidDate('2026-02-30'), false);
  assert.equal(isValidDate('2026-13-01'), false);
  assert.equal(isValidDate('2026-11-31'), false);

  assert.deepEqual(cardSortKey({ now: 'Done 2026-12-12' }), {
    updatedAt: '2026-12-12',
    updatedFrom: 'now',
  });
  assert.deepEqual(cardSortKey({ now: 'Unreviewed on 2026-11-26' }), {
    updatedAt: '2026-11-26',
    updatedFrom: 'now',
  });
  assert.deepEqual(cardSortKey({ now: 'since 2026-11-04' }), {
    updatedAt: '2026-11-04',
    updatedFrom: 'now',
  });
  assert.equal(
    cardSortKey({ now: 'Done 2026-12-01, checked 2026-12-09, older 2025-01-01' }).updatedAt,
    '2026-12-09',
  );
  assert.deepEqual(cardSortKey({ now: 'Done 2026-02-30 and 2026-13-01' }), {
    updatedAt: null,
    updatedFrom: 'file',
  });
  assert.equal(cardSortKey({ now: 'Done 2026-02-30, later 2026-12-01' }).updatedAt, '2026-12-01');

  assert.deepEqual(questionSortKey('Ask 2026-12-06 and 2026-12-02.'), {
    updatedAt: '2026-12-06',
    updatedFrom: 'ask',
  });
  assert.deepEqual(questionSortKey('Bad 2026-02-30, real 2026-12-04.'), {
    updatedAt: '2026-12-04',
    updatedFrom: 'ask',
  });
  assert.deepEqual(questionSortKey('No date.'), { updatedAt: null, updatedFrom: 'file' });
});

test('the comparator puts the newest day first and undated entries last in sequence order', () => {
  const sorted = [
    { updatedAt: null, seq: 2 },
    { updatedAt: '2026-12-12', seq: 1 },
    { updatedAt: '2026-12-13', seq: 0 },
    { updatedAt: '2026-12-12', seq: 3 },
  ].sort(compareCards);

  assert.deepEqual(sorted.map((entry) => entry.seq), [0, 1, 3, 2]);
});

test('a mixed column runs every source newest first, with undated items last', () => {
  const model = syntheticBoard({
    'sample-product': [
      { project: 'alpha', now: 'Unreviewed.', updated: '2026-12-12' },
      { project: 'beta', now: 'Unreviewed.' },
      { project: 'gamma', now: 'Unreviewed since 2026-12-10.' },
      { project: 'delta', now: 'Unreviewed.' },
    ],
  });
  const asks = parseDecisionAsks([
    '## Waiting for you',
    '### A question dated 2026-12-09?',
    '### A question with no date?',
  ].join('\n'));

  const board = mapBoard({
    model,
    decisionAsks: new Map([['sample-product', asks]]),
    agentsByCard: new Map([
      ['card:sample-product/alpha', [{ state: 'running', lastEventAt: localMidday(2026, 12, 13) }]],
      ['card:sample-product/beta', [{ state: 'finished', lastEventAt: localMidday(2026, 12, 11) }]],
    ]),
  });

  const items = board.columns.needs_review;
  assert.deepEqual(items.map((item) => item.id), [
    'card:sample-product/alpha',
    'card:sample-product/beta',
    'card:sample-product/gamma',
    'q:sample-product:1',
    'card:sample-product/delta',
    'q:sample-product:2',
  ]);
  assert.deepEqual(items.map((item) => item.updatedFrom), [
    'updated',
    'agent',
    'now',
    'ask',
    'file',
    'file',
  ]);
  assert.deepEqual(items.map((item) => item.updatedAt), [
    '2026-12-12',
    '2026-12-11',
    '2026-12-10',
    '2026-12-09',
    null,
    null,
  ]);
});

test('same-day items keep file order across products and cards before questions', () => {
  const model = syntheticBoard({
    zeta: [
      { project: 'one', now: 'Unreviewed.', updated: '2026-12-12' },
      { project: 'undated', now: 'Unreviewed.' },
    ],
    alpha: [
      { project: 'two', now: 'Unreviewed.', updated: '2026-12-12' },
    ],
  });
  const alphaAsks = parseDecisionAsks([
    '## Waiting for you',
    '### Dated ask 2026-12-12?',
  ].join('\n'));
  const zetaAsks = parseDecisionAsks([
    '## Waiting for you',
    '### Another dated ask 2026-12-12?',
    '### Undated ask?',
  ].join('\n'));

  const board = mapBoard({
    model,
    decisionAsks: new Map([['zeta', zetaAsks], ['alpha', alphaAsks]]),
  });

  assert.deepEqual(board.columns.needs_review.map((item) => item.id), [
    'card:zeta/one',
    'card:alpha/two',
    'q:alpha:1',
    'q:zeta:1',
    'card:zeta/undated',
    'q:zeta:2',
  ]);
});

test('the Backlog cards and the resting list use the same newest-first order', () => {
  const model = syntheticBoard({
    zeta: [
      { project: 'older', now: 'Work.', updated: '2026-12-01' },
      { project: 'undated', now: 'Work.' },
      { project: 'live-old', now: 'Work.', updated: '2026-12-02' },
      { project: 'live-new', now: 'Work.', updated: '2026-12-04' },
    ],
    alpha: [
      { project: 'newer', now: 'Work.', updated: '2026-12-03' },
    ],
  });

  const board = mapBoard({
    model,
    agentsByCard: new Map([
      ['card:zeta/live-old', [{ state: 'running', lastEventAt: localMidday(2026, 12, 5) }]],
      ['card:zeta/live-new', [{ state: 'quiet', lastEventAt: localMidday(2026, 12, 6) }]],
    ]),
  });

  assert.deepEqual(board.columns.backlog.map((item) => item.id), [
    'card:zeta/live-new',
    'card:zeta/live-old',
  ]);
  assert.deepEqual(board.resting.map((item) => item.id), [
    'card:alpha/newer',
    'card:zeta/older',
    'card:zeta/undated',
  ]);
});

test('rule 1: a Needs you value other than nothing wins over every later rule', () => {
  const card = parseOneCard({ now: 'Done 2026-12-09', status: 'active', needsYou: 'Approve the copy' });
  assert.deepEqual(decideColumn(card), { column: 'needs_review', reason: 'Needs your answer' });

  const withAsk = parseOneCard({ now: 'Done 2026-12-09', status: 'active', needsYou: 'Approve the copy' });
  assert.equal(decideColumn(withAsk, [{ text: 'question' }]).reason, 'Needs your answer');
});

test('rule 1: absent, empty, or nothing (with a trailing dot) falls through', () => {
  assert.equal(decideColumn(parseOneCard({ status: 'active' })).column, 'in_progress');
  assert.equal(decideColumn(parseOneCard({ status: 'active', needsYou: '' })).column, 'in_progress');
  assert.equal(decideColumn(parseOneCard({ status: 'parked', needsYou: 'Nothing.' })).column, 'backlog');
  assert.equal(decideColumn(parseOneCard({ status: 'parked', needsYou: 'nothing' })).reason, 'Resting');
});

test('a status other than active or parked is treated as parked', () => {
  const card = parseOneCard({ status: 'blocked', now: 'Waits for a dependency.' });
  assert.deepEqual(decideColumn(card), { column: 'backlog', reason: 'Resting' });
});

test('rule 3 waits phrases win over an active status', () => {
  const card = parseOneCard({ status: 'active', now: 'Unreviewed result is ready.' });
  assert.deepEqual(decideColumn(card), {
    column: 'needs_review',
    reason: 'Waiting for you to check the result',
  });

  for (const phrase of [
    'waiting for you', 'waits for you', 'waiting for the user', 'waits for the user',
    'ready for you', 'in review', 'unreviewed', 'not yet confirmed', 'still to try',
    'ready to review',
  ]) {
    const phraseCard = parseOneCard({ now: `Text ${phrase} text.` });
    assert.equal(decideColumn(phraseCard).reason, 'Waiting for you to check the result', phrase);
  }
});

test('rule 5 matches whole words in the first clause only', () => {
  assert.equal(decideColumn(parseOneCard({ now: 'The undone checkbox stays.' })).column, 'backlog');
  assert.equal(decideColumn(parseOneCard({ now: 'Work accepted; done later.' })).column, 'done');
  assert.equal(decideColumn(parseOneCard({ now: 'Done. More text after.' })).column, 'done');
  assert.equal(decideColumn(parseOneCard({ now: 'Parked; accepted earlier.' })).column, 'backlog');
  assert.equal(decideColumn(parseOneCard({ now: 'Work (accepted later).' })).column, 'backlog');

  for (const word of ['done', 'accepted', 'closed', 'retired', 'frozen', 'dropped']) {
    const card = parseOneCard({ now: `${word} on 2026-12-09` });
    assert.equal(decideColumn(card).column, 'done', word);
  }
});

test('an active card whose Now says done stays in progress', () => {
  const card = parseOneCard({ status: 'active', now: 'Done 2026-12-09: everything works.' });
  assert.deepEqual(decideColumn(card), { column: 'in_progress', reason: 'Being worked on' });
});

test('rule 2: a card with its own ask is in needs review before the status rules', () => {
  const card = parseOneCard({ status: 'active', now: 'Work.' });
  assert.deepEqual(decideColumn(card, [{ text: 'alpha-project: Is it ready?' }]), {
    column: 'needs_review',
    reason: 'A question waits in the decisions file',
  });
});

test('links project-prefixed asks to their card and turns unmatched asks into questions', () => {
  const model = parseProjects([
    '# Projects',
    '',
    '## sample-product',
    '',
    '### sample-product / alpha [parked]',
    'Now: Work.',
    '',
    '### sample-product / beta [parked]',
    'Now: Work.',
    '',
    '### sample-product / beta-two [parked]',
    'Now: Work.',
    '',
    '### sample-product / gamma [parked]',
    'Now: Work.',
    '',
  ].join('\n'));
  const asks = parseDecisionAsks([
    '## Waiting for you',
    '### alpha: can it ship?',
    '### **beta** · can beta ship?',
    '### `beta-two` - can beta-two ship?',
    '### `gamma` - can gamma ship?',
    '### alpha-suffix: this is not a project prefix',
    '### A product-wide ask?',
  ].join('\n'));

  const board = mapBoard({
    model,
    decisionAsks: new Map([['sample-product', asks]]),
  });

  assert.deepEqual(board.columns.needs_review.map((item) => item.id), [
    'card:sample-product/alpha',
    'card:sample-product/beta',
    'card:sample-product/beta-two',
    'card:sample-product/gamma',
    'q:sample-product:1',
    'q:sample-product:2',
  ]);
  assert.ok(board.columns.needs_review.every((item) => item.reason === REASONS.question));
  const questions = board.columns.needs_review.filter((item) => item.type === 'question');
  assert.deepEqual(questions[0].details, {
    heading: 'alpha-suffix: this is not a project prefix',
    body: '',
    headingLong: false,
  });
  assert.deepEqual(questions[1].details, {
    heading: 'A product-wide ask?',
    body: '',
    headingLong: false,
  });
  assert.equal(questions[0].updatedFrom, 'file');
  assert.equal(questions[0].updatedAt, null);
});

test('question cards strip markdown, keep the full heading and take the first date', () => {
  const model = parseProjects('# Projects\n\n## sample-product\n');
  const heading = 'alpha: 2026-12-05 with code and bold text that runs on and on until the title is very long';
  const asks = parseDecisionAsks([
    '## Waiting for you',
    '### alpha: 2026-12-05 with `code` and **bold** text that runs on and on until the title is very long',
    'Body follows on 2026-12-06.',
  ].join('\n'));

  const board = mapBoard({ model, decisionAsks: new Map([['sample-product', asks]]) });
  const question = board.columns.needs_review[0];

  assert.equal(question.id, 'q:sample-product:1');
  assert.equal(question.age, '2026-12-05');
  assert.equal(question.updatedAt, '2026-12-05');
  assert.equal(question.updatedFrom, 'ask');
  assert.equal(question.title, heading);
  assert.equal(question.details.heading, heading);
  assert.equal(question.details.headingLong, true);
  assert.equal(question.details.body, 'Body follows on 2026-12-06.');
});

test('a resting card with a live agent sits at the top of the backlog cards', () => {
  const model = parseProjects([
    '# Projects',
    '',
    '## alpha-app',
    '',
    '### alpha-app / alpha-project [parked]',
    'Now: Work.',
    '',
    '### alpha-app / beta-project [parked]',
    'Now: Work.',
    '',
  ].join('\n'));

  const board = mapBoard({
    model,
    agentsByCard: new Map([
      ['card:alpha-app/beta-project', [{ state: 'running' }]],
    ]),
  });

  assert.deepEqual(board.resting.map((item) => item.id), ['card:alpha-app/alpha-project']);
  assert.deepEqual(board.columns.backlog.map((item) => item.id), ['card:alpha-app/beta-project']);
  assert.equal(board.columns.backlog[0].reason, 'Resting, but an agent is working on it');
});

test('date and machine helpers read the real-format text', () => {
  assert.equal(newestDate('Parked 2026-12-01; looked 2026-12-09, older 2025-01-01.'), '2026-12-09');
  assert.equal(newestDate('No date here.'), null);
  assert.equal(firstDate('dated 2026-12-02 and 2026-12-03.'), '2026-12-02');
  assert.equal(firstDate('No date here.'), null);
  assert.equal(machineFor('Verified on work-pc and the laptop.'), 'Work PC');
  assert.equal(machineFor('Verified on the laptop.'), 'Laptop');
});
