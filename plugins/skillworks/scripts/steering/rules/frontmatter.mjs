// Frontmatter this cannot read counts as no `paths:`, so a typing mistake never turns a rule off in silence.

import { splitOutsideBraces } from "./globs.mjs";

class Unreadable extends Error {}

const KEY = /^(?:"([^"]+)"|'([^']+)'|([^\s"'#&*!|>%@`[\]{},-][^:]*?))\s*:(?:\s+(.*))?$/;

const QUOTED = /^(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*')/;

// These values are no text in YAML, and Claude Code takes only text as a glob.
const NOT_TEXT = /^(?:~|null|true|false|[-+]?\d+(?:\.\d+)?)$/i;

function frontmatterLines(text) {
  const lines = text.replace(/^\ufeff/, "").split(/\r\n|\n/);
  if (lines[0].trimEnd() !== "---") return [];
  const end = lines.findIndex((line, at) => at > 0 && line.trimStart().startsWith("---"));
  return end === -1 ? [] : lines.slice(1, end);
}

function isBlank(line) {
  return line.trim() === "" || line.trimStart().startsWith("#");
}

function indentOf(line) {
  return line.length - line.trimStart().length;
}

function isItem(line) {
  return /^\s*-(?:\s|$)/.test(line);
}

// The last of two equal keys wins, because it does in Claude Code.
function entriesOf(lines) {
  const entries = new Map();
  let entry;
  for (const line of lines) {
    if (isBlank(line)) continue;
    const isBeneath = indentOf(line) > 0 || (isItem(line) && entry?.value === "") ||
      (line.startsWith("]") && entry?.value.startsWith("["));
    if (entry && isBeneath) {
      entry.beneath.push(line);
      continue;
    }
    const found = KEY.exec(line);
    if (!found) throw new Unreadable(line);
    const value = (found[4] ?? "").trim();
    entry = { value: value.startsWith("#") ? "" : value, beneath: [] };
    entries.set(found[1] ?? found[2] ?? found[3], entry);
  }
  return entries;
}

function withoutComment(text) {
  return text.replace(/\s+#.*$/, "").trim();
}

function unquoted(text) {
  const quoted = QUOTED.exec(text)?.[0];
  if (quoted === undefined || !/^(?:\s+#.*)?$/.test(text.slice(quoted.length).trimEnd())) throw new Unreadable(text);
  if (quoted.startsWith("'")) return quoted.slice(1, -1).replaceAll("''", "'");
  try {
    return JSON.parse(quoted);
  } catch {
    throw new Unreadable(text);
  }
}

function isQuoted(text) {
  return text.startsWith('"') || text.startsWith("'");
}

function plain(text) {
  const held = withoutComment(text);
  if (/^[*&!%@`|>{}[\],]|^[-?](?:\s|$)|:(?:\s|$)/.test(held)) throw new Unreadable(text);
  return NOT_TEXT.test(held) ? "" : held;
}

function bracketed(lines) {
  let rest = lines.join(" ").slice(1).trimStart();
  const items = [];
  while (!rest.startsWith("]")) {
    const item = QUOTED.exec(rest)?.[0] ?? /^[^,[\]{}"']*/.exec(rest)[0];
    if (item.trim() === "") throw new Unreadable(rest);
    items.push(isQuoted(item) ? unquoted(item) : plain(item));
    rest = rest.slice(item.length).trimStart();
    if (rest.startsWith(",")) rest = rest.slice(1).trimStart();
    else if (!rest.startsWith("]")) throw new Unreadable(rest);
  }
  if (withoutComment(` ${rest.slice(1)}`) !== "") throw new Unreadable(rest);
  return items;
}

function listed(lines) {
  const indent = indentOf(lines[0]);
  const items = [];
  for (const line of lines) {
    if (indentOf(line) === indent && isItem(line)) items.push([line.trimStart().slice(1).trim()]);
    else if (indentOf(line) > indent) items.at(-1).push(line.trim());
    else throw new Unreadable(line);
  }
  return items.flatMap((held) => valuesOf(held.filter(Boolean)));
}

function valuesOf(lines) {
  if (lines.length === 0) return [];
  if (lines[0].startsWith("[")) return bracketed(lines);
  const text = lines.length === 1 ? lines[0] : lines.map(withoutComment).join(" ");
  return [isQuoted(text) ? unquoted(text) : plain(text)];
}

// `paths: **/*.cs` is no YAML, and Claude Code reads it again as if the value had quotes.
function isReadAgain(value) {
  return /^[*%@`]/.test(value) || (value.startsWith("{") && !withoutComment(value).endsWith("}"));
}

// A value the key's own line starts can be broken in a way that makes Claude Code drop the whole frontmatter.
function assertReadable({ value, beneath }) {
  if (isQuoted(value)) valuesOf([value, ...beneath]);
}

function pathsOf({ value, beneath }) {
  if (value === "") {
    if (beneath.length > 0 && isItem(beneath[0])) return listed(beneath);
    return valuesOf(beneath.map((line) => line.trim()));
  }
  if (/^[>|][-+]?$/.test(value)) return [beneath.map((line) => line.trim()).join(value.startsWith(">") ? " " : "\n")];
  if (beneath.length === 0 && isReadAgain(value)) return [value];
  return valuesOf([value, ...beneath.map((line) => line.trim())]);
}

// A # line in the frontmatter is a YAML comment, and only one below it is a heading.
export function titleOf(text) {
  const held = frontmatterLines(text).length;
  const body = text.split(/\r\n|\n/).slice(held === 0 ? 0 : held + 2);
  return body.map((line) => /^#\s+(.*\S)/.exec(line)?.[1]).find(Boolean);
}

export function globsOf(text) {
  try {
    const entries = entriesOf(frontmatterLines(text));
    for (const [key, entry] of entries) if (key !== "paths") assertReadable(entry);
    return entries.has("paths") ? pathsOf(entries.get("paths")).flatMap(splitOutsideBraces) : [];
  } catch (fault) {
    if (fault instanceof Unreadable) return [];
    throw fault;
  }
}
