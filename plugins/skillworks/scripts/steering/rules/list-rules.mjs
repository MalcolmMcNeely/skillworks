// The Python scripts cannot import the module, so they ask it here and read no rule themselves.

import { text } from "node:stream/consumers";
import { matcherOf, rulesIn, steeringRules } from "./rule-files.mjs";
import { sizeWarning } from "./sent-text.mjs";

const [whose, where, claudeMd] = process.argv.slice(2);

const rules = whose === "steering" ? steeringRules(where) : rulesIn(where, { claudeMd, deep: true });

const files = (await text(process.stdin)).split("\0").filter(Boolean);

// Claude Code itself loads a rule outside the Steering, so no hook's limit holds for one.
const warningOfSize = (rule) => (whose === "steering" ? sizeWarning(where, rule) : undefined) ?? null;

process.stdout.write(JSON.stringify(
  rules.map((rule) => ({ ...rule, matches: files.some(matcherOf(rule.globs)), size_warning: warningOfSize(rule) }))));
