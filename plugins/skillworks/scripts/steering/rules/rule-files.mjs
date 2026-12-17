// The one place that says what a rule file is, so a hook and a command can never disagree on when a rule loads.

import { existsSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { realPath } from "../../checkouts/real-path.mjs";
import { STEERING_FOLDER } from "../../layers/steering-folder.mjs";
import { globsOf, titleOf } from "./frontmatter.mjs";
import { matcherOf, matches, namesEveryFile } from "./globs.mjs";
import { importedBy, textOf } from "./imports.mjs";

export { matcherOf, matches, titleOf };

export const RULES_FOLDER = `${STEERING_FOLDER}/rules`;

function namesIn(folder, deep) {
  if (!existsSync(folder)) return [];
  return readdirSync(folder, { recursive: deep })
    .filter((name) => name.endsWith(".md") && statSync(join(folder, name), { throwIfNoEntry: false })?.isFile())
    .map((name) => name.replaceAll("\\", "/"))
    .sort();
}

function kindOf(globs, isImported) {
  if (globs.length === 0) return "always";
  return isImported ? "both" : "path";
}

export function rulesIn(folder, { claudeMd, deep = false }) {
  const imported = importedBy(claudeMd);
  return namesIn(folder, deep).map((name) => {
    const file = join(folder, name);
    const named = globsOf(textOf(file));
    const globs = namesEveryFile(named) ? [] : named;
    return { name, kind: kindOf(globs, imported.has(realPath(file))), globs };
  });
}

export function steeringRules(root) {
  return rulesIn(join(root, RULES_FOLDER), { claudeMd: join(root, "CLAUDE.md") });
}
