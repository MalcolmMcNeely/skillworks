import { readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";

// Claude Code follows imports this many hops deep, so a file nested past it does not load.
const IMPORT_HOPS = 5;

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

// One file can be named through a link or in another letter case, and only its real path compares.
export function realPath(path) {
  try {
    return realpathSync.native(path);
  } catch {
    return resolve(path);
  }
}

// One file nobody can read must not hide what the other files say.
export function textOf(path) {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return "";
  }
}

export function importedBy(file) {
  const imported = new Set();
  let holders = [file];
  for (let hop = 0; hop < IMPORT_HOPS; hop += 1) {
    const found = holders.flatMap((holder) =>
      [...outsideCode(textOf(holder)).matchAll(IMPORT)].map(([, name]) => {
        const path = name.replaceAll("\\ ", " ").split("#")[0];
        return path.startsWith("~/") ? join(homedir(), path.slice(2)) : resolve(dirname(holder), path);
      }));
    holders = found.filter((path) => !imported.has(realPath(path)));
    for (const path of holders) imported.add(realPath(path));
  }
  return imported;
}
