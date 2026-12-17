import { readFileSync } from "node:fs";
import { join } from "node:path";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { steeringRoot } from "../layers/steering-folder.mjs";
import { RULES_FOLDER, steeringRules, titleOf } from "../steering/rules/rule-files.mjs";

// A real model read the rule before its first write in every run with these words, so a new wording needs new runs.
const SENTENCE =
  "The team has a rule for some files. Before you write a file that a rule below names, read that rule.";

export function sessionPathRules(cwd) {
  // A command can move the Session to another folder, and its imported rules still come from where it started.
  const session = checkoutOf(process.env.CLAUDE_PROJECT_DIR || cwd);
  if (session === undefined) return { rules: [] };
  const steering = steeringRoot(session.root);
  const rules = steeringRules(steering)
    .filter(({ kind }) => kind === "path")
    .map(({ name, globs }) => ({ name, globs, path: join(steering, RULES_FOLDER, name).replaceAll("\\", "/") }));
  return { repo: session.repo, rules };
}

export function pathRuleList(cwd) {
  const { rules } = sessionPathRules(cwd);
  if (rules.length === 0) return undefined;
  const lines = rules.map(({ name, globs, path }) =>
    `- ${titleOf(readFileSync(path, "utf8")) ?? name}: ${path} (${globs.join(", ")})`);
  return `${SENTENCE}\n\n${lines.join("\n")}`;
}
