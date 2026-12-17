// The Python scripts cannot import the module, so they ask it here and read no rule themselves.

import { text } from "node:stream/consumers";
import { matcherOf, rulesIn, steeringRules } from "./rule-files.mjs";

const [whose, where, claudeMd] = process.argv.slice(2);

const rules = whose === "steering" ? steeringRules(where) : rulesIn(where, { claudeMd, deep: true });

const files = (await text(process.stdin)).split("\0").filter(Boolean);

process.stdout.write(JSON.stringify(
  rules.map((rule) => ({ ...rule, matches: files.some(matcherOf(rule.globs)) }))));
