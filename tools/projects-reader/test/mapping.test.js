import test from 'node:test';
import assert from 'node:assert/strict';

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
