import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { realPath } from "../../checkouts/real-path.mjs";

// Claude Code follows imports this many hops deep, so a file nested past it does not load.
const IMPORT_HOPS = 4;

// Claude Code reads an import with this pattern, so the two agree on what loads.
const IMPORT = /(?<=^|\s)@((?:[^\s\\]|\\ )+)/gm;

const CODE_SPAN = /(`+)(?:(?!\1)[^])+?\1/g;

function outsideCode(text) {
  const kept = [];
  let fence;
  for (const line of text.split(/\r\n|\n/)) {
    const opened = /^\s*(`{3,}|~{3,})/.exec(line)?.[1];
    if (fence !== undefined) {
      if (line.trim().startsWith(fence)) fence = undefined;
    } else if (opened !== undefined) fence = opened;
    else kept.push(line);
  }
  return kept.join("\n").replace(CODE_SPAN, " ");
}

// One file nobody can read must not hide what the other files say.
export function textOf(path) {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return "";
  }
}

function importsIn(holder, home) {
  return [...outsideCode(textOf(holder)).matchAll(IMPORT)].map(([, name]) => {
    const path = name.replaceAll("\\ ", " ").split("#")[0];
    const fromHome = path.startsWith("~/");
    return { path: fromHome ? join(home, path.slice(2)) : resolve(dirname(holder), path), fromHome };
  });
}

// A file that cannot be read stays in the walk, so a caller can say that an import names nothing.
export function readImports(claudeMd, { home = homedir(), inSidecar = false } = {}) {
  const files = [];
  const walked = new Set();
  const walk = (file, hops) => {
    const real = realPath(file.path);
    if (walked.has(real)) return;
    walked.add(real);
    files.push(file);
    if (hops > 0) for (const imported of importsIn(file.path, home)) walk(imported, hops - 1);
  };
  // The repo's CLAUDE.local.md imports the Sidecar's CLAUDE.md, and that import uses up one hop.
  walk({ path: claudeMd, fromHome: false }, inSidecar ? IMPORT_HOPS - 1 : IMPORT_HOPS);
  return { files, isImported: (path) => walked.has(realPath(path)) };
}
