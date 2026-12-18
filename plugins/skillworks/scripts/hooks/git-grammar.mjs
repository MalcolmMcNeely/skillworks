// A commit hidden in a string is only ever read as text, so this spots one without parsing it.
export const COMMIT_IN_TEXT = /\bgit(?:\.exe)?(?:\s+-{1,2}[^\s'"]+(?:\s+[^\s'"-][^\s'"]*)?)*\s+commit\b/;

// These git options take their value as the next word, so that word is not the subcommand.
export const GIT_OPTIONS_WITH_VALUE = new Set(["-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"]);

const DIFF_HEADER = /^diff --git (a\/.* b\/.*)$/;

// A path may hold " b/", so a header whose two halves are the same path is split down its middle.
function newPathIn(paths) {
  const half = (paths.length - 1) / 2;
  if (Number.isInteger(half) && paths.slice(2, half) === paths.slice(half + 3)) return paths.slice(half + 3);
  return paths.slice(paths.lastIndexOf(" b/") + 3);
}

export function filesADiffChanges(shown) {
  return shown.split(/\r?\n/).map((line) => DIFF_HEADER.exec(line)?.[1]).filter(Boolean).map(newPathIn);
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
