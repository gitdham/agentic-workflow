import { readFile, readdir, stat } from 'node:fs/promises';
import path from 'node:path';

const WAITING_SECTIONS = new Set(['waiting for you', 'waiting for review']);
const HEADING = /^(#{1,6})\s+(.*)$/;
const TOP_LIST_ITEM = /^(?:[-*]|\d+\.)\s+(.*)$/;
const ON_HOLD = /\(on hold\)/i;

function hasOnHold(item) {
  return ON_HOLD.test(`${item.text}\n${item.body.join('\n')}`);
}

/**
 * Read the asks of one decision file. Only lines under `## Waiting for you`
 * or `## Waiting for review` count: all `###` headings of such a section when
 * it has any, otherwise its top-level list items. Items that mention
 * `(on hold)` in the heading or body are skipped. Pure; no I/O.
 */
export function parseDecisionAsks(text) {
  const source = String(text ?? '').replace(/^\uFEFF/, '');
  const asks = [];

  let section = null;
  let current = null;

  const finishSection = () => {
    if (!section) return;

    const headings = section.items.filter((item) => item.kind === 'heading');
    const chosen = headings.length > 0
      ? headings
      : section.items.filter((item) => item.kind === 'list');

    for (const item of chosen) {
      if (hasOnHold(item)) continue;
      const body = item.body.join('\n').trim();
      asks.push({
        text: item.text,
        body,
        fullText: body ? `${item.text}\n${body}` : item.text,
      });
    }

    section = null;
    current = null;
  };

  for (const line of source.split(/\r?\n/)) {
    const heading = HEADING.exec(line);
    if (heading) {
      const level = heading[1].length;
      const headingText = heading[2].trim();

      if (level <= 2) {
        finishSection();
        if (level === 2 && WAITING_SECTIONS.has(headingText.toLowerCase())) {
          section = { items: [] };
        }
        continue;
      }

      if (!section) continue;

      if (level === 3) {
        current = { kind: 'heading', text: headingText, body: [] };
        section.items.push(current);
      } else if (current) {
        current.body.push(line);
      }
      continue;
    }

    if (!section) continue;

    const listItem = TOP_LIST_ITEM.exec(line);
    if (listItem) {
      if (current && current.kind === 'heading') {
        current.body.push(line);
      } else {
        current = { kind: 'list', text: listItem[1].trim(), body: [] };
        section.items.push(current);
      }
      continue;
    }

    if (current) current.body.push(line);
  }

  finishSection();

  return asks;
}

async function readDirectory(directory) {
  try {
    return await readdir(directory, { withFileTypes: true });
  } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'ENOTDIR') return [];
    throw error;
  }
}

/**
 * The decision files of a workspace: `<workspace>/decisions/<product>.md`
 * and `<workspace>/products/<product>/docs/decisions.md`. Missing folders and
 * files are normal; the result is sorted by path so ask numbering is stable.
 */
export async function listDecisionFiles(workspace) {
  const root = path.resolve(workspace);
  const files = [];

  const decisionsDir = path.join(root, 'decisions');
  const decisionEntries = (await readDirectory(decisionsDir))
    .filter((entry) => entry.isFile() && /\.md$/i.test(entry.name))
    .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));

  for (const entry of decisionEntries) {
    files.push({
      product: entry.name.slice(0, -3),
      file: path.join(decisionsDir, entry.name),
    });
  }

  const productsDir = path.join(root, 'products');
  const productEntries = (await readDirectory(productsDir))
    .filter((entry) => entry.isDirectory())
    .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));

  for (const entry of productEntries) {
    const file = path.join(productsDir, entry.name, 'docs', 'decisions.md');
    try {
      const info = await stat(file);
      if (info.isFile()) files.push({ product: entry.name, file });
    } catch (error) {
      if (error.code !== 'ENOENT' && error.code !== 'ENOTDIR') throw error;
    }
  }

  return files.sort((a, b) => (a.file < b.file ? -1 : a.file > b.file ? 1 : 0));
}

/**
 * Load every decision file of the workspace and group its open asks by
 * product. Files that cannot be read add a plain-English error entry; missing
 * files are simply absent. Pure rule functions stay in parseDecisionAsks.
 */
export async function loadDecisionAsks(workspace, { readText = readFile } = {}) {
  const byProduct = new Map();
  const errors = [];

  let files;
  try {
    files = await listDecisionFiles(workspace);
  } catch {
    errors.push({
      source: 'decisions',
      message: 'The decisions folders could not be read.',
    });
    return { byProduct, errors };
  }

  for (const { product, file } of files) {
    let text;
    try {
      text = await readText(file, 'utf8');
    } catch (error) {
      if (error.code === 'ENOENT' || error.code === 'ENOTDIR') continue;
      errors.push({
        source: 'decisions',
        message: product
          ? `The decisions file for ${product} could not be read.`
          : 'A decisions file could not be read.',
      });
      continue;
    }

    const asks = parseDecisionAsks(text);
    if (asks.length === 0) continue;

    const existing = byProduct.get(product);
    if (existing) existing.push(...asks);
    else byProduct.set(product, asks);
  }

  return { byProduct, errors };
}
