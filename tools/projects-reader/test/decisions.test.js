import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

import { listDecisionFiles, loadDecisionAsks, parseDecisionAsks } from '../lib/decisions.js';

const waitingForYou = await readFile(
  new URL('./fixtures/decisions/waiting-for-you.md', import.meta.url),
  'utf8',
);

test('reads heading asks and ignores list items when a waiting section has ### items', () => {
  const asks = parseDecisionAsks(waitingForYou);

  assert.deepEqual(asks.map((ask) => ask.text), [
    'alpha: Should alpha ship? 2026-12-01',
    '**beta** · Try the beta build?',
    '`gamma` - Review gamma with the user',
    'alpha: Review alpha? 2026-12-02',
    'A product-wide ask?',
    'gamma: An ordered list item',
  ]);
  assert.equal(asks[0].fullText, 'alpha: Should alpha ship? 2026-12-01\nBody of the alpha ask.');
});

test('reads top-level list items when a waiting section has no ### items', () => {
  const asks = parseDecisionAsks([
    '# Decisions',
    '',
    '## Waiting for review',
    '',
    '- first ask',
    '* second ask',
    '1. third ask',
    '  - indented, not an ask',
    '',
    '## Status notes',
    '- not read',
  ].join('\n'));

  assert.deepEqual(asks.map((ask) => ask.text), ['first ask', 'second ask', 'third ask']);
});

test('skips (on hold) in a heading, its body, or a list item and ignores other sections', () => {
  const asks = parseDecisionAsks([
    '## Open questions',
    '- alpha: design note with (on hold)',
    '',
    '## Waiting for you',
    '### alpha: heading (on hold)',
    '### beta: body holds',
    'Body says (on hold).',
    '### gamma: real ask',
    '',
    '## Waiting for review',
    '- delta: list holds (on hold)',
    '- epsilon: real list ask',
  ].join('\n'));

  assert.deepEqual(asks.map((ask) => ask.text), ['gamma: real ask', 'epsilon: real list ask']);
});

test('only reads waiting sections; a later ## heading closes the section', () => {
  const asks = parseDecisionAsks([
    '## Waiting for you',
    '### alpha: asked',
    '## Status notes',
    '### beta: not asked',
  ].join('\n'));

  assert.deepEqual(asks.map((ask) => ask.text), ['alpha: asked']);
});

test('lists both decision-file locations and merges their asks per product', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'board-decisions-'));
  try {
    await mkdir(path.join(root, 'decisions'), { recursive: true });
    await mkdir(path.join(root, 'products', 'alpha', 'docs'), { recursive: true });
    await mkdir(path.join(root, 'products', 'beta', 'docs'), { recursive: true });
    await writeFile(
      path.join(root, 'decisions', 'alpha.md'),
      '## Waiting for you\n- alpha: workspace ask\n',
    );
    await writeFile(
      path.join(root, 'products', 'alpha', 'docs', 'decisions.md'),
      '## Waiting for review\n- alpha: product ask\n',
    );
    await writeFile(
      path.join(root, 'products', 'beta', 'docs', 'decisions.md'),
      '## Waiting for you\n### beta: product ask\n',
    );

    const files = await listDecisionFiles(root);
    assert.deepEqual(files.map((entry) => [entry.product, path.relative(root, entry.file)]), [
      ['alpha', path.join('decisions', 'alpha.md')],
      ['alpha', path.join('products', 'alpha', 'docs', 'decisions.md')],
      ['beta', path.join('products', 'beta', 'docs', 'decisions.md')],
    ]);

    const { byProduct, errors } = await loadDecisionAsks(root);
    assert.deepEqual(errors, []);
    assert.deepEqual(byProduct.get('alpha').map((ask) => ask.text), [
      'alpha: workspace ask',
      'alpha: product ask',
    ]);
    assert.deepEqual(byProduct.get('beta').map((ask) => ask.text), ['beta: product ask']);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('a missing workspace has no asks and no errors', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'board-missing-'));
  try {
    const { byProduct, errors } = await loadDecisionAsks(path.join(root, 'nowhere'));
    assert.equal(byProduct.size, 0);
    assert.deepEqual(errors, []);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('an unreadable decision file adds a plain-English error entry', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'board-unreadable-'));
  try {
    const file = path.join(root, 'products', 'broken', 'docs', 'decisions.md');
    await mkdir(path.dirname(file), { recursive: true });
    await writeFile(file, '## Waiting for you\n- broken: ask\n');

    const { byProduct, errors } = await loadDecisionAsks(root, {
      readText: async (target) => {
        if (target === file) {
          const error = new Error('denied');
          error.code = 'EACCES';
          throw error;
        }
        return readFile(target, 'utf8');
      },
    });

    assert.equal(byProduct.size, 0);
    assert.deepEqual(errors, [{
      source: 'decisions',
      message: 'The decisions file for broken could not be read.',
    }]);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
