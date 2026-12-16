const CARD_NAME_CHAR = /[A-Za-z0-9-]/;

/**
 * The card named earliest in `text`, the longer name winning at the same
 * position. A match must end the text or be followed by a character outside
 * `[A-Za-z0-9-]`, so `show-screen` does not match inside `show-screen-2`.
 */
export function matchCard(text, candidates) {
  const source = String(text ?? '');
  if (!source || candidates.length === 0) return null;

  let best = null;
  for (const candidate of candidates) {
    for (const form of [candidate.spaced, candidate.tight]) {
      if (!form || !form.includes('/')) continue;
      let from = 0;
      for (;;) {
        const index = source.indexOf(form, from);
        if (index < 0) break;
        const next = source[index + form.length];
        if (next === undefined || !CARD_NAME_CHAR.test(next)) {
          if (!best || index < best.index || (index === best.index && form.length > best.length)) {
            best = { index, length: form.length, id: candidate.id };
          }
        }
        from = index + 1;
      }
    }
  }
  return best?.id ?? null;
}
