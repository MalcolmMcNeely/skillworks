import { readFileSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { matches } from "../steering/rules/rule-files.mjs";
import { fitText, linesThatFit, ruleAsSent } from "../steering/rules/sent-text.mjs";
import { claimRule } from "./given-rules.mjs";
import { sendRuleRecords } from "./records/rule-records.mjs";
import { sessionPathRules } from "./session-rules.mjs";
import { filesADiffChanges, filesAListNames } from "./git-grammar.mjs";
import { fileReadBy, gitCommandIn } from "./shell-read.mjs";

// Node reads the /c/ of a Git Bash path as a folder of the current drive.
function withDrive(path) {
  return process.platform === "win32" ? path.replace(/^\/(?:cygdrive\/)?([a-z])\//i, "$1:/") : path;
}

function fileInRepo(file, repo) {
  const checkout = checkoutOf(file);
  return checkout?.repo === repo ? relative(checkout.root, file).split(sep).join("/") : undefined;
}

// Git writes its paths from the root of the checkout it ran in, wherever that is.
function rootGitRanIn(cwd, folders) {
  const ranIn = folders.reduce((from, folder) => resolve(from, withDrive(folder)), cwd);
  return checkoutOf(ranIn)?.root;
}

// A diff touches only the files whose headers reached Claude. A list of files has no headers, so its format comes from the command.
function filesShownBy({ cwd, tool_response: response }, { folders, listFormat }) {
  const root = rootGitRanIn(cwd, folders);
  const shown = response?.stdout;
  if (root === undefined || typeof shown !== "string") return [];
  const listed = listFormat === undefined ? [] : filesAListNames(shown, listFormat);
  return [...filesADiffChanges(shown), ...listed].map((file) => join(root, file));
}

function touchedPaths(payload) {
  const { tool_name: tool, tool_input: input } = payload;
  if (tool !== "Bash" && tool !== "PowerShell") return typeof input?.file_path === "string" ? [input.file_path] : [];
  const git = gitCommandIn(tool, input?.command);
  if (git !== undefined) return filesShownBy(payload, git);
  const read = fileReadBy(tool, input?.command);
  return read === undefined ? [] : [read];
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
  const touched = touchedPaths(payload);
  if (touched.length === 0) return [];
  const { repo, rules } = sessionPathRules(cwd);
  if (rules.length === 0) return [];
  const paths = touched.map((path) => realPath(resolve(cwd, withDrive(path))));
  for (const path of paths) {
    // The list makes Claude read the rule first, and a later match would then send it a second time.
    const touchedRule = rules.find((rule) => realPath(rule.path) === path);
    if (touchedRule !== undefined && showsAllOf(path, payload)) claimRule(payload, touchedRule.name);
  }
  const files = paths.map((path) => ({ path, file: fileInRepo(path, repo) })).filter(({ file }) => file !== undefined);
  const matched = rules
    .map((rule) => ({ rule, by: files.find(({ file }) => matches(rule.globs, file)) }))
    .filter(({ by }) => by !== undefined);
  return matched
    .map(({ rule, by }) => ({ ...rule, triggerFile: by.path, text: ruleAsSent(rule.name, readFileSync(rule.path, "utf8")) }))
    .filter(({ name }) => claimRule(payload, name));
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
  const rules = claimRulesToSend(payload);
  if (rules.length > 0) {
    const { written, left } = fitRules(rules);
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext: written },
    }));
    sendRuleRecords(payload, rules.map((rule) => ({ ...rule, given: left.includes(rule) ? "named" : "sent" })));
  }
} catch (fault) {
  // Claude Code writes stderr to its debug log, and any exit code but zero would show the person an error.
  process.stderr.write(`The Path rules did not load: ${fault.message}\n`);
}
