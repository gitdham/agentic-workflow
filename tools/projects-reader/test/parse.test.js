import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

import { parseProjects } from '../lib/parse.js';

const fixture = await readFile(new URL('./fixtures/projects.md', import.meta.url), 'utf8');

test('parses products, cards and status from the existing format', () => {
  const model = parseProjects(fixture);

  assert.equal(model.title, 'Projects');
  assert.equal(model.products.length, 3);

  const [alpha, beta, gamma] = model.products;
  assert.equal(alpha.name, 'alpha-app');
  assert.equal(alpha.product, 'Alpha application for a quick look at the board.');
  assert.equal(alpha.productUnconfirmed, true);
  assert.equal(alpha.cards.length, 2);

  assert.equal(beta.name, 'beta-app');
  assert.deepEqual(beta.cards, []);

  const mixed = gamma.cards[0];
  assert.equal(mixed.status, 'blocked');
  assert.equal(mixed.product, 'gamma-app');
  assert.equal(mixed.project, 'mixed-status');
  assert.equal(mixed.title, 'gamma-app / mixed-status');
});

test('splits Now from Needs you and strips the unconfirmed mark from text', () => {
  const model = parseProjects(fixture);
  const active = model.products[0].cards[0];

  assert.equal(active.status, 'active');
  assert.equal(active.now, 'Parser and page are built.');
  assert.equal(active.needsYou, 'Should parked cards stay collapsed?');
  assert.equal(active.doneWhen, 'The page lists every card.');
  assert.equal(active.unconfirmed.doneWhen, true);
  assert.equal(active.unconfirmed.now, false);
  assert.equal(active.unconfirmed.needsYou, false);
  assert.equal(active.unconfirmed.goal, false);

  const product = model.products[0];
  assert.ok(!product.product.includes('[unconfirmed]'));
});

test('keeps a card missing a line and preserves unknown lines', () => {
  const model = parseProjects(fixture);
  const parked = model.products[0].cards[1];

  assert.equal(parked.status, 'parked');
  assert.equal(parked.goal, 'The old view stays available.');
  assert.equal(parked.why, '');
  assert.equal(parked.doneWhen, 'It still loads from disk.');
  assert.equal(parked.now, 'Parked after the redesign.');
  assert.equal(parked.updated, '');
  assert.equal(parked.needsYou, 'nothing');
  assert.deepEqual(parked.extra, ['Extra line: keep this line']);

  assert.deepEqual(model.products[1].extra, ['Owner: someone']);
});

test('reads Updated as its own card field, not as an extra line', () => {
  const model = parseProjects([
    '# Projects',
    '',
    '## sample-product',
    '',
    '### sample-product / alpha-project [parked]',
    'Goal: Goal.',
    'Now: Work.',
    'Updated: 2026-12-12',
    'Extra line: keep this line',
    '',
  ].join('\n'));

  const card = model.products[0].cards[0];
  assert.equal(card.updated, '2026-12-12');
  assert.deepEqual(card.extra, ['Extra line: keep this line']);
  assert.equal(card.unconfirmed.goal, false);
});
