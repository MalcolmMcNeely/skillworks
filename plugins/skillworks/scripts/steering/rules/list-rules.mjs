// The Python scripts cannot import the module, so they ask it here and read no rule themselves.

import { matches, rulesIn, steeringRules } from "./rule-files.mjs";

const [whose, where, ...rest] = process.argv.slice(2);

const rules = whose === "steering" ? steeringRules(where) : rulesIn(where, { claudeMd: rest.shift(), deep: true });

const [file] = rest;

process.stdout.write(JSON.stringify(
  rules.map((rule) => ({ ...rule, matches: file !== undefined && matches(rule.globs, file) }))));
