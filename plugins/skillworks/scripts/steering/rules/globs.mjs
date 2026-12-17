// Claude Code matches `paths:` by the rules of a .gitignore file, so this does too, and not by those of a shell.

import { isAbsolute, win32 } from "node:path";

// A comma inside braces belongs to the glob, as in src/**/*.{ts,tsx}.
export function splitOutsideBraces(text) {
  const parts = [];
  let depth = 0;
  let start = 0;
  for (let at = 0; at < text.length; at += 1) {
    if (text[at] === "{") depth += 1;
    else if (text[at] === "}") depth -= 1;
    else if (text[at] === "," && depth === 0) {
      parts.push(text.slice(start, at));
      start = at + 1;
    }
  }
  return [...parts, text.slice(start)].map((part) => part.trim()).filter(Boolean);
}

function closingBrace(text, open) {
  let depth = 0;
  for (let at = open; at < text.length; at += 1) {
    if (text[at] === "{") depth += 1;
    else if (text[at] === "}") depth -= 1;
    if (depth === 0) return at;
  }
  return -1;
}

function withoutBraces(glob) {
  const open = glob.indexOf("{");
  const close = open === -1 ? -1 : closingBrace(glob, open);
  const choices = close === -1 ? [] : splitOutsideBraces(glob.slice(open + 1, close));
  if (choices.length === 0) return [glob];
  return choices.flatMap((choice) => withoutBraces(glob.slice(0, open) + choice + glob.slice(close + 1)));
}

// Claude Code drops a last /**, so src/** means a folder named src at any depth, and not only at the root.
function patternsOf(globs) {
  return globs.flatMap(withoutBraces).map((glob) => glob.replace(/\/\*\*$/, "")).filter(Boolean);
}

// Claude Code loads a rule at the start when its globs name every file.
export function namesEveryFile(globs) {
  return patternsOf(globs).every((pattern) => pattern === "**");
}

function escaped(text) {
  return text.replace(/[\\^$.*+?()[\]{}|/-]/g, "\\$&");
}

function segmentSource(segment) {
  let source = "";
  for (let at = 0; at < segment.length; at += 1) {
    const mark = segment[at];
    if (mark === "*") source += "[^/]*";
    else if (mark === "?") source += "[^/]";
    else if (mark === "\\") source += escaped(segment[(at += 1)] ?? "\\");
    else if (mark === "[") {
      const close = segment.indexOf("]", at + 1);
      if (close === -1) return undefined;
      const held = segment.slice(at + 1, close);
      source += `[${held.replace(/[\\[\]^]/g, "\\$&")}]`;
      at = close;
    } else source += escaped(mark);
  }
  return source;
}

function expressionOf(pattern) {
  // A slash before the end ties a pattern to the root, and a pattern with none matches at any depth.
  const tied = pattern.slice(0, -1).includes("/");
  const segments = pattern.replace(/^\//, "").replace(/\/$/, "").split("/");
  let source = tied ? "" : "(?:.*/)?";
  for (const [at, segment] of segments.entries()) {
    const last = at === segments.length - 1;
    if (segment === "**") {
      source += last ? ".+" : "(?:.*/)?";
      continue;
    }
    const one = segment === "" ? undefined : segmentSource(segment);
    if (one === undefined) return undefined;
    source += last ? one : `${one}/`;
  }
  try {
    return new RegExp(`^${source}$`, "i");
  } catch {
    return undefined;
  }
}

function ruleOf(pattern) {
  if (pattern.startsWith("#")) return undefined;
  const refuses = pattern.startsWith("!");
  const body = refuses ? pattern.slice(1) : pattern;
  const expression = expressionOf(body);
  // A last /**/ takes a file as well as a folder in Claude Code's matcher.
  return expression && { refuses, expression, foldersOnly: body.endsWith("/") && !body.endsWith("/**/") };
}

function isOutside(file) {
  return file === "" || file.split("/").includes("..") || isAbsolute(file) || win32.isAbsolute(file);
}

// The globs are read once, because a check can put every file of a large repo to them.
export function matcherOf(globs) {
  const rules = patternsOf(globs).map(ruleOf).filter(Boolean);
  return (file) => {
    if (isOutside(file)) return false;
    const parts = file.split("/");
    // A folder that matches takes every file beneath it, and no later ! gives one of them back.
    return parts.some((_, at) => {
      const path = parts.slice(0, at + 1).join("/");
      const isFolder = at < parts.length - 1;
      return rules.reduce((matched, { refuses, expression, foldersOnly }) =>
        (isFolder || !foldersOnly) && expression.test(path) ? !refuses : matched, false);
    });
  };
}

export function matches(globs, file) {
  return matcherOf(globs)(file);
}
