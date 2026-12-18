// A commit hidden in a string is only ever read as text, so this spots one without parsing it.
export const COMMIT_IN_TEXT = /\bgit(?:\.exe)?(?:\s+-{1,2}[^\s'"]+(?:\s+[^\s'"-][^\s'"]*)?)*\s+commit\b/;

// These git options take their value as the next word, so that word is not the subcommand.
export const GIT_OPTIONS_WITH_VALUE = new Set(["-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"]);

const DIFF_HEADER = /^diff --git ("?a\/.* "?b\/.*)$/;

// Git quotes each half on its own, and a half it leaves bare holds no quote mark, so a quoted half ends where its mark does.
const QUOTED_NEW = /^(?:"(?:[^"\\]|\\.)*"|[^"]*) ("b\/(?:[^"\\]|\\.)*")$/;

const QUOTED_OLD = /^"a\/(?:[^"\\]|\\.)*" (b\/.*)$/;

function newPathInHeader(paths) {
  const quotedNew = QUOTED_NEW.exec(paths)?.[1];
  if (quotedNew !== undefined) return unquoted(quotedNew).slice(2);
  const afterQuotedOld = QUOTED_OLD.exec(paths)?.[1];
  if (afterQuotedOld !== undefined) return afterQuotedOld.slice(2);
  // A path may hold " b/", so a header whose two halves are the same path is split down its middle.
  const half = (paths.length - 1) / 2;
  if (Number.isInteger(half) && paths.slice(2, half) === paths.slice(half + 3)) return paths.slice(half + 3);
  return paths.slice(paths.lastIndexOf(" b/") + 3);
}

// The lines between a header and its first --- or @@ say what happened to the file.
const ENTRY_END = /^(?:diff |--- |@@ |Binary files )/;

function entriesIn(lines) {
  const entries = [];
  let open = false;
  for (const line of lines) {
    const header = DIFF_HEADER.exec(line);
    if (header !== null) entries.push({ paths: header[1], extended: [] });
    if (header !== null || ENTRY_END.test(line)) open = header !== null;
    else if (open) entries.at(-1).extended.push(line);
  }
  return entries;
}

// A deletion cannot break a rule, and every rule sent takes room from the size limit.
function isDeletion({ extended }) {
  return extended.some((line) => line.startsWith("deleted file mode "));
}

const ESCAPES = { a: 7, b: 8, t: 9, n: 10, v: 11, f: 12, r: 13 };

// Git writes each byte of a mark it quotes as an octal escape, so the bytes are joined before they are read as UTF-8.
function unquoted(path) {
  if (!/^".*"$/.test(path)) return path;
  const bytes = [];
  for (const [, octal, letter, plain] of path.slice(1, -1).matchAll(/\\([0-7]{3})|\\(.)|([^\\]+)/gs)) {
    if (octal !== undefined) bytes.push(parseInt(octal, 8));
    else if (letter !== undefined) bytes.push(ESCAPES[letter] ?? letter.charCodeAt(0));
    else bytes.push(...Buffer.from(plain, "utf8"));
  }
  return Buffer.from(bytes).toString("utf8");
}

const RENAMED_TO = /^(?:rename|copy) to (.*)$/;

// The header can hold a path two ways, and a rename line holds only the new one.
function newPathOf({ paths, extended }) {
  const renamedTo = extended.map((line) => RENAMED_TO.exec(line)?.[1]).find((path) => path !== undefined);
  if (renamedTo !== undefined) return unquoted(renamedTo);
  return newPathInHeader(paths);
}

export function filesADiffChanges(shown) {
  return entriesIn(shown.split(/\r?\n/)).filter((entry) => !isDeletion(entry)).map(newPathOf);
}

// Git quotes a path that holds a tab, so a tab on a status line always parts two fields.
const STATUS_LINE = /^([A-Z])[0-9]*\t(.*)$/;

export function filesAListNames(shown, format) {
  const lines = shown.split(/\r?\n/).filter((line) => line !== "");
  if (format === "--name-only") return lines.map(unquoted);
  return lines
    .map((line) => STATUS_LINE.exec(line))
    .filter((status) => status !== null && status[1] !== "D")
    .map(([, , paths]) => unquoted(paths.split("\t").at(-1)));
}

export function baseName(value) {
  return value.split(/[\\/]/).pop().replace(/\.exe$/i, "").toLowerCase();
}

// An allow rule matches the command's start, and git reads any word after a -- as a path.
export function placeAfterCommit(words, commit) {
  const endOfOptions = words.findIndex((word, i) => i > commit && !word.redirect && word.raw === "--");
  if (endOfOptions >= 0) return { at: words[endOfOptions].start, beforeEndOfOptions: true };
  return { at: words[words.length - 1].end, beforeEndOfOptions: false };
}
