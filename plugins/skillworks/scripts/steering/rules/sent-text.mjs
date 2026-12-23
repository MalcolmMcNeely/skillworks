// The one place that says what fits, so a rule that brings no warning can always be sent on its own.

import { join } from "node:path";
import { textOf } from "./imports.mjs";
import { RULES_FOLDER } from "./rule-files.mjs";

// Claude Code cuts a hook's text above this many characters and shows a preview in its place.
export const MOST_CHARACTERS = 10_000;

// One hook can send one text, and Claude Code cuts each text alone, so hooks.json starts path-rules.mjs this many times.
export const MOST_TEXTS = 4;

// The words name no path of this machine, because a longer one would make a rule fit in one checkout and not in another.
export function ruleAsSent(name, text) {
  return `The team's rule ${RULES_FOLDER}/${name} is about the file you touched:\n\n${text}`;
}

const longestFirst = (one, other) => other.text.length - one.text.length;

// Taking out the longest first keeps the most lines whole.
export function linesThatFit(opening, lines, sayMore, most = MOST_CHARACTERS) {
  const items = lines.map((text) => ({ text }));
  const sorted = items.toSorted(longestFirst);
  for (let out = 0; ; out += 1) {
    const left = sorted.slice(0, out);
    const kept = items.filter((item) => !left.includes(item)).map(({ text }) => text);
    const written = [...opening, ...kept, ...(out === 0 ? [] : [sayMore(out)])].join("\n");
    if (written.length <= most || out === items.length) return written;
  }
}

export function joinParts(texts) {
  return texts.join("\n\n");
}

function packed(parts) {
  const texts = [];
  for (const part of parts.toSorted(longestFirst)) {
    const open = texts.find((held) => joinParts([...held, part].map(({ text }) => text)).length <= MOST_CHARACTERS);
    if (open === undefined) texts.push([part]);
    else open.push(part);
  }
  return texts;
}

const fitsAlone = ({ text }) => text.length <= MOST_CHARACTERS;

// Each hook works this out for itself, so the same rules always give the same texts.
export function shareOut(rules, { nameTooBig, nameTooMany }) {
  const partOf = (given, of, write) => (of.length === 0 ? [] : [{ given, rules: of, write, text: write(of) }]);
  const fitting = rules.filter(fitsAlone).toSorted(longestFirst);
  const tooBig = partOf("named", rules.filter((rule) => !fitsAlone(rule)), nameTooBig);
  for (let out = 0; ; out += 1) {
    const sent = fitting.slice(out).flatMap((rule) => partOf("sent", [rule], ([{ text }]) => text));
    const texts = packed([...sent, ...tooBig, ...partOf("named", fitting.slice(0, out), nameTooMany)]);
    if (texts.length <= MOST_TEXTS) return texts;
  }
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

// One diff can touch a file of every rule, so the rules are judged as if all of them came at once.
export function tooManyWarning(root, rules) {
  const sent = rules.filter(({ kind }) => kind === "path")
    .map(({ name }) => ({ text: ruleAsSent(name, textOf(join(root, RULES_FOLDER, name))) }))
    .filter(fitsAlone);
  const { length } = packed(sent);
  if (length <= MOST_TEXTS) return undefined;
  return `${RULES_FOLDER}/ holds more Path rules than fit together: they need ${length} texts of ${MOST_CHARACTERS} ` +
    `characters, and at most ${MOST_TEXTS} are sent at once. When one change touches files of all of them, Claude gets ` +
    "the path of each rule left over in place of its text. Shorten the longest rules, or join rules that say the same.";
}
