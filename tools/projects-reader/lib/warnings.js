import { isNothingNeedsYou, isValidDate } from './mapping.js';

const NOTHING_LOOKALIKE = /^(?:(?:nothing|none|no|n\/a|nil)\b|-+$|\u2014+$)/i;

/**
 * Lines the reader cannot read exactly. Each warning is
 * { code, file, line, text, reason }. The card keeps the place the strict
 * rules give it; the warning only makes the problem visible.
 */
export function collectWarnings(model, file) {
  const warnings = [];
  const add = (code, line, text, reason) => warnings.push({ code, file, line, text, reason });

  for (const product of model.products) {
    for (const extra of product.extraAt) {
      add('unknown_line', extra.line, extra.text, 'This line is not a known product line, so it is ignored.');
    }

    for (const card of product.cards) {
      const heading = `### ${card.heading}`;
      if (!card.hasSeparator) {
        add('card_title', card.line, heading, 'The card title should look like "product / project".');
      }
      if (card.status !== 'active' && card.status !== 'parked') {
        add(
          'unknown_status',
          card.line,
          heading,
          card.status
            ? `The status "${card.status}" does not count as active, so the other placement rules still apply.`
            : 'The card has no [active] or [parked] status, so it does not count as active and the other placement rules still apply.',
        );
      }

      const nowLine = card.fieldLines.now;
      if (!nowLine) {
        add('missing_now', card.line, heading, 'The card has no Now line.');
      } else if (card.needsYouText === null) {
        add(
          'missing_needs_you',
          nowLine,
          `Now: ${card.now}`,
          'The Now line has no "Â· Needs you:" part, so nothing is asked of you.',
        );
      } else if (card.needsYouText === '') {
        add('empty_needs_you', nowLine, `Needs you:`, 'Needs you is empty, so it is treated as nothing.');
      } else if (!isNothingNeedsYou(card.needsYouText) && NOTHING_LOOKALIKE.test(card.needsYouText)) {
        add(
          'needs_you_not_exact',
          nowLine,
          `Needs you: ${card.needsYouText}`,
          'It reads like "nothing" but is not exactly "nothing", so the card is placed in Needs review.',
        );
      }

      if (card.updated && !isValidDate(card.updated)) {
        add('bad_updated', card.fieldLines.updated, `Updated: ${card.updated}`, 'Updated is not a real YYYY-MM-DD date.');
      }

      for (const extra of card.extraAt) {
        add('unknown_line', extra.line, extra.text, 'This line is not a known card field, so it is ignored.');
      }
    }
  }

  return warnings;
}
