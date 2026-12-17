import { readFileSync } from "node:fs";
import { dirname, relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { matches } from "../steering/rules/rule-files.mjs";
import { fitText, linesThatFit, ruleAsSent } from "../steering/rules/sent-text.mjs";
import { claimRule } from "./given-rules.mjs";
import { sendRuleRecords } from "./records/rule-records.mjs";
import { sessionPathRules } from "./session-rules.mjs";
import { fileReadBy } from "./shell-read.mjs";

// Node reads the /c/ of a Git Bash path as a folder of the current drive.
function withDrive(path) {
  return process.platform === "win32" ? path.replace(/^\/(?:cygdrive\/)?([a-z])\//i, "$1:/") : path;
}

function fileInRepo(file, repo) {
  const checkout = checkoutOf(file);
  return checkout?.repo === repo ? relative(checkout.root, file).split(sep).join("/") : undefined;
}

function touchedPath({ tool_name: tool, tool_input: input }) {
  return tool === "Bash" || tool === "PowerShell" ? fileReadBy(tool, input?.command) : input?.file_path;
}

function linesOf(held) {
  return held.replace(/^\ufeff/, "").trimEnd().split(/\r\n|\n/);
}

// What Claude was shown decides, because a tool can cut a file that nobody asked it to cut.
function showsAllOf(path, { tool_response: response }) {
  const shown = response?.file?.content ?? response?.stdout;
  if (typeof shown !== "string") return false;
  const lines = linesOf(shown);
  const whole = linesOf(readFileSync(path, "utf8"));
  // cat -n puts a number before each line, so only the end of a line compares.
  return lines.length === whole.length && whole.every((line, at) => lines[at].endsWith(line));
}

function claimRulesToSend(payload) {
  const { cwd } = payload;
  const touched = touchedPath(payload);
  if (typeof touched !== "string") return { rules: [] };
  const { repo, rules } = sessionPathRules(cwd);
  if (rules.length === 0) return { rules: [] };
  const path = realPath(resolve(cwd, withDrive(touched)));
  // The list makes Claude read the rule first, and a later match would then send it a second time.
  const touchedRule = rules.find((rule) => realPath(rule.path) === path);
  if (touchedRule !== undefined && showsAllOf(path, payload)) claimRule(payload, touchedRule.name);
  const file = fileInRepo(path, repo);
  if (file === undefined) return { rules: [] };
  const claimed = rules
    .filter(({ globs }) => matches(globs, file))
    .map((rule) => ({ ...rule, text: ruleAsSent(rule.name, readFileSync(rule.path, "utf8")) }))
    .filter(({ name }) => claimRule(payload, name));
  return { file: path, rules: claimed };
}

function namesToRead(rules) {
  return linesThatFit(
    ["These rules of the team are about the file you touched, and they are too big to send here. " +
      "Read each of these files now, before you do anything else:"],
    rules.map(({ path }) => `- ${path}`),
    (count) => `- And ${count} more in ${dirname(rules[0].path)}, each with paths: that name the file you touched.`,
  );
}

function fitRules(rules) {
  return fitText(rules, (kept, left) =>
    [...kept.map(({ text: said }) => said), ...(left.length === 0 ? [] : [namesToRead(left)])].join("\n\n"));
}

try {
  const payload = JSON.parse(await text(process.stdin));
  const { file, rules } = claimRulesToSend(payload);
  if (rules.length > 0) {
    const { written, left } = fitRules(rules);
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext: written },
    }));
    sendRuleRecords(payload, file, rules.map((rule) => ({ ...rule, given: left.includes(rule) ? "named" : "sent" })));
  }
} catch (fault) {
  // Claude Code writes stderr to its debug log, and any exit code but zero would show the person an error.
  process.stderr.write(`The Path rules did not load: ${fault.message}\n`);
}
