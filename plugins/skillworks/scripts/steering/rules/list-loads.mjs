// The Python scripts cannot import the modules, so they ask here and read no rule and no import themselves.

import { text } from "node:stream/consumers";
import { readImports } from "./imports.mjs";
import { matcherOf, rulesIn, steeringRules } from "./rule-files.mjs";
import { sizeWarning, tooManyWarning } from "./sent-text.mjs";

const [whose, where, claudeMd, home] = process.argv.slice(2);

const inSidecar = whose === "sidecar";

const isSteering = inSidecar || whose === "steering";

const imports = readImports(claudeMd, { home, inSidecar });

const rules = isSteering ? steeringRules(where, { imports }) : rulesIn(where, { imports, deep: true });

const files = (await text(process.stdin)).split("\0").filter(Boolean);

// Claude Code itself loads a rule outside the Steering, so no hook's limit holds for one.
const warningOfSize = (rule) => (isSteering ? sizeWarning(where, rule) : undefined) ?? null;

process.stdout.write(JSON.stringify({
  files: imports.files.map(({ path, fromHome }) => ({ path, from_home: fromHome })),
  rules: rules.map((rule) => ({ ...rule, matches: files.some(matcherOf(rule.globs)), size_warning: warningOfSize(rule) })),
  too_many_warning: (isSteering ? tooManyWarning(where, rules) : undefined) ?? null,
}));
