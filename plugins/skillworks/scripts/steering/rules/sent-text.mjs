// The one place that says what fits, so a rule that brings no warning can always be sent on its own.

import { join } from "node:path";
import { textOf } from "./imports.mjs";
import { RULES_FOLDER } from "./rule-files.mjs";

// Claude Code cuts a hook's text above this many characters and shows a preview in its place.
export const MOST_CHARACTERS = 10_000;

// The words name no path of this machine, because a longer one would make a rule fit in one checkout and not in another.
export function ruleAsSent(name, text) {
  return `The team's rule ${RULES_FOLDER}/${name} is about the file you touched:\n\n${text}`;
}

// Taking out the longest first keeps the most items whole.
export function fitText(items, write, most = MOST_CHARACTERS) {
  const longestFirst = items.toSorted((one, other) => other.text.length - one.text.length);
  for (let out = 0; ; out += 1) {
    const left = longestFirst.slice(0, out);
    const written = write(items.filter((item) => !left.includes(item)), items.filter((item) => left.includes(item)));
    if (written.length <= most || out === items.length) return { written, left };
  }
}

export function linesThatFit(opening, lines, sayMore, most) {
  return fitText(lines.map((text) => ({ text })), (kept, left) =>
    [...opening, ...kept.map(({ text }) => text), ...(left.length === 0 ? [] : [sayMore(left.length)])].join("\n"), most)
    .written;
}

export function sizeWarning(root, { name, kind }) {
  if (kind !== "path") return undefined;
  const { length } = textOf(join(root, RULES_FOLDER, name));
  const most = MOST_CHARACTERS - ruleAsSent(name, "").length;
  if (length <= most) return undefined;
  return `${RULES_FOLDER}/${name} is too big to send: it has ${length} characters, and at most ${most} fit. Claude ` +
    "gets its path to read in place of its text. Split the rule, or make it always load: delete its paths: and " +
    `add this line to CLAUDE.md: @${RULES_FOLDER}/${name}`;
}
