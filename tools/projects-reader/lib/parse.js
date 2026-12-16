const UNCONFIRMED_MARK = /\[unconfirmed\]\s*$/i;
const FIELD_LINE = /^(Goal|Why|Done when|Now|Updated)\s*:\s?(.*)$/i;
const PRODUCT_LINE = /^Product\s*:\s?(.*)$/i;
const NEEDS_SEPARATOR = /^(.*?)\s*·\s*Needs you\s*:\s*(.*)$/i;
const HEADING = /^(#{1,6})\s+(.*)$/;

const FIELD_KEYS = {
  goal: 'goal',
  why: 'why',
  'done when': 'doneWhen',
  now: 'now',
  updated: 'updated',
};

/**
 * Read the PROJECTS.md format without throwing on missing or unfamiliar
 * lines. Cards and products stay in file order. Every product, card and
 * unreadable line also records its 1-based line number so the reader can
 * point at it in a warning.
 */
export function parseProjects(text) {
  const model = { title: 'Projects', extra: [], products: [] };
  const source = String(text ?? '').replace(/^\uFEFF/, '');

  let product = null;
  let card = null;
  let lineNumber = 0;

  for (const rawLine of source.split(/\r?\n/)) {
    lineNumber += 1;
    const trimmed = rawLine.trim();
    if (!trimmed) continue;

    const heading = HEADING.exec(trimmed);
    if (heading) {
      const level = heading[1].length;
      const headingText = heading[2].trim();

      if (level === 1) {
        model.title = headingText || model.title;
        product = null;
        card = null;
      } else if (level === 2) {
        product = createProduct(headingText, lineNumber);
        model.products.push(product);
        card = null;
      } else if (level === 3) {
        if (!product) {
          product = createProduct('', lineNumber);
          model.products.push(product);
        }
        card = createCard(headingText, product.name, lineNumber);
        product.cards.push(card);
      } else {
        preserve(rawLine, lineNumber, product, card, model);
      }
      continue;
    }

    if (card) {
      if (!readCardLine(card, trimmed, lineNumber)) preserve(rawLine, lineNumber, product, card, model);
      continue;
    }

    if (product) {
      if (!readProductLine(product, trimmed)) preserve(rawLine, lineNumber, product, card, model);
      continue;
    }

    preserve(rawLine, lineNumber, product, card, model);
  }

  return model;
}

function createProduct(name, line) {
  return {
    name,
    product: '',
    productUnconfirmed: false,
    line,
    extra: [],
    extraAt: [],
    cards: [],
  };
}

function createCard(titleText, productName, line) {
  let rest = titleText.trim();
  let status = '';

  const statusMatch = /\s*\[([^\]]+)\]\s*$/.exec(rest);
  if (statusMatch) {
    status = normalizeStatus(statusMatch[1].trim());
    rest = rest.slice(0, statusMatch.index).trim();
  }

  let product = productName || '';
  let project = rest;
  let hasSeparator = false;
  const separator = rest.indexOf(' / ');
  if (separator >= 0) {
    hasSeparator = true;
    product = rest.slice(0, separator).trim();
    project = rest.slice(separator + 3).trim();
  }

  return {
    title: rest,
    heading: titleText.trim(),
    product,
    project,
    hasSeparator,
    status,
    goal: '',
    why: '',
    doneWhen: '',
    now: '',
    updated: '',
    needsYou: '',
    line,
    fieldLines: {},
    needsYouText: null,
    unconfirmed: {
      goal: false,
      why: false,
      doneWhen: false,
      now: false,
      needsYou: false,
    },
    extra: [],
    extraAt: [],
  };
}

function normalizeStatus(value) {
  const lower = value.toLowerCase();
  return lower === 'active' || lower === 'parked' ? lower : value;
}

function readProductLine(product, trimmed) {
  const match = PRODUCT_LINE.exec(trimmed);
  if (!match) return false;

  const parsed = stripMark(match[1].trim());
  product.product = parsed.value;
  product.productUnconfirmed = parsed.unconfirmed;
  return true;
}

function readCardLine(card, trimmed, lineNumber) {
  const match = FIELD_LINE.exec(trimmed);
  if (!match) return false;

  const key = FIELD_KEYS[match[1].toLowerCase()];
  card.fieldLines[key] = lineNumber;
  if (key === 'updated') {
    card.updated = match[2].trim();
    return true;
  }
  if (key === 'now') {
    const needs = NEEDS_SEPARATOR.exec(match[2]);
    if (needs) {
      const now = stripMark(needs[1].trim());
      const needsYou = stripMark(needs[2].trim());
      card.now = now.value;
      card.needsYou = needsYou.value;
      card.needsYouText = needsYou.value;
      card.unconfirmed.now = now.unconfirmed;
      card.unconfirmed.needsYou = needsYou.unconfirmed;
    } else {
      const now = stripMark(match[2].trim());
      card.now = now.value;
      card.unconfirmed.now = now.unconfirmed;
    }
    return true;
  }

  const parsed = stripMark(match[2].trim());
  card[key] = parsed.value;
  card.unconfirmed[key] = parsed.unconfirmed;
  return true;
}

function stripMark(value) {
  const match = UNCONFIRMED_MARK.exec(value);
  if (!match) return { value, unconfirmed: false };
  return { value: value.slice(0, match.index).trimEnd(), unconfirmed: true };
}

function preserve(rawLine, line, product, card, model) {
  const entry = { line, text: rawLine.trim() };
  if (card) {
    card.extra.push(rawLine);
    card.extraAt.push(entry);
  } else if (product) {
    product.extra.push(rawLine);
    product.extraAt.push(entry);
  } else {
    model.extra.push(rawLine);
  }
}
