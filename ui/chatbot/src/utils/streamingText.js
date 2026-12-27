// How text appears while an answer is being written.

export const REVEAL_INTERVAL_MS = 35;
const MAX_WORD_LENGTH = 40;

/**
 * Number of characters to show next while an answer is being written. Reveals whole
 * words, and more of them the further the display is behind, so that long answers
 * don't take long to finish.
 * @param {string} text - Everything received so far.
 * @param {number} shown - Characters already visible.
 * @returns {number}
 */
export function nextLength(text, shown) {
  const target = shown + Math.max(1, Math.ceil((text.length - shown) / 8));
  if (target >= text.length) return text.length;

  const rest = text.slice(target).match(/^\S*\s*/)[0].length;
  if (rest <= MAX_WORD_LENGTH) return target + rest;
  // A very long word: cut it, but not through the middle of an emoji
  return /[\uDC00-\uDFFF]/.test(text[target]) ? target + 1 : target;
}

/**
 * Closes or hides Markdown that is only half written, so that it does not show up as
 * symbols first and as formatting a moment later.
 * @param {string} text - The visible part of an unfinished answer.
 * @returns {string} Text that is safe to render.
 */
export function completeMarkdown(text) {
  const insideCodeBlock = (text.match(/^ {0,3}```/gm) ?? []).length % 2 === 1;
  if (insideCodeBlock) return text;

  // A line that is only a list, heading or quote marker so far
  let visible = text.replace(/(^|\n)[ \t]*(?:[-=*+#>`]+|\d+[.)]?)[ \t]*$/, '$1');

  // A link whose address is still being written: show only its text
  visible = visible.replace(/!?\[([^\]\n]+)\]\([^)\n]*$/, '$1');

  const start = visible.lastIndexOf('\n\n') + 1;
  let paragraph = visible.slice(start);
  for (const marker of ['`', '**']) {
    if (paragraph.split(marker).length % 2 === 0) {
      const open = paragraph.lastIndexOf(marker);
      const content = paragraph.slice(open + marker.length).trimEnd();
      paragraph = paragraph.slice(0, open) + (content && marker + content + marker);
    }
  }
  return visible.slice(0, start) + paragraph;
}
