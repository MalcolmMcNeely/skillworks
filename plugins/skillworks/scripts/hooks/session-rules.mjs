import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { sidecarSteering } from "../layers/steering-folder.mjs";
import { RULES_FOLDER, steeringRules, titleOf } from "../steering/rules/rule-files.mjs";
import { linesThatFit, sizeWarning } from "../steering/rules/sent-text.mjs";

// A real model read the rule before its first write in every run with these words, so a new wording needs new runs.
const SENTENCE =
  "The team has a rule for some files. Before you write a file that a rule below names, read that rule.";

export function sessionPathRules(cwd) {
  // A command can move the Session to another folder, and its imported rules still come from where it started.
  const session = checkoutOf(process.env.CLAUDE_PROJECT_DIR || cwd);
  if (session === undefined) return { rules: [] };
  const sidecar = sidecarSteering(session.root);
  const steering = sidecar ?? session.root;
  const rules = steeringRules(steering, { inSidecar: sidecar !== undefined })
    .filter(({ kind }) => kind === "path")
    .map((rule) => ({ ...rule, path: join(steering, RULES_FOLDER, rule.name).replaceAll("\\", "/") }));
  return { repo: session.repo, steering, rules };
}

export function pathRuleList({ rules }, most) {
  if (rules.length === 0) return undefined;
  const lines = rules.map(({ name, globs, path }) =>
    `- ${titleOf(readFileSync(path, "utf8")) ?? name}: ${path} (${globs.join(", ")})`);
  const sayMore = (count) => `- And ${count} more in ${dirname(rules[0].path)}, too long to list here. ` +
    "The paths: at the top of each rule there names its files.";
  return linesThatFit([SENTENCE, ""], lines, sayMore, most);
}

export function sizeWarnings({ steering, rules }, most) {
  const warnings = rules.map((rule) => sizeWarning(steering, rule)).filter(Boolean);
  if (warnings.length === 0) return undefined;
  const sayMore = (count) =>
    `WARNING: ${count} more Path rules are too big to send. Run skillworks-preflight --check-only to see each one.`;
  return linesThatFit([], warnings.map((warning) => `WARNING: ${warning}`), sayMore, most);
}
