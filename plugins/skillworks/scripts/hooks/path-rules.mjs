import { readFileSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { withDrive } from "../checkouts/drive-path.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { matches } from "../steering/rules/rule-files.mjs";
import { joinParts, ruleAsSent, shareOut } from "../steering/rules/sent-text.mjs";
import { gitShownFiles } from "./git-output/git-shown-files.mjs";
import { claimRule, givenEarlier } from "./given-rules.mjs";
import { sendRuleRecords } from "./records/rule-records.mjs";
import { sessionPathRules } from "./session-rules.mjs";
import { fileReadBy, steeringFileReadBy } from "./shell-read.mjs";

// Each checkoutOf call walks up the folders and reads .git, so the files of one git output reuse the one checkout git ran in.
function fileInRepo({ path, file, checkout = checkoutOf(path) }, repo) {
  if (checkout?.repo !== repo) return undefined;
  return file ?? relative(checkout.root, path).split(sep).join("/");
}

function touchedFiles({ tool_name: tool, tool_input: input, tool_response: response, cwd }) {
  const onlyFile = (path) => [{ path: realPath(resolve(cwd, withDrive(path))) }];
  if (tool !== "Bash" && tool !== "PowerShell") return typeof input?.file_path === "string" ? onlyFile(input.file_path) : [];
  const shown = gitShownFiles({ tool, command: input?.command, cwd, output: response?.stdout });
  if (shown !== undefined) {
    const { checkout, files } = shown;
    return files.map((file) => ({ path: realPath(join(checkout.root, file)), file, checkout }));
  }
  const steeringFile = steeringFileReadBy(tool, input?.command);
  if (steeringFile !== undefined) return onlyFile(join(sessionPathRules(cwd).steering ?? cwd, steeringFile));
  const read = fileReadBy(tool, input?.command);
  return read === undefined ? [] : onlyFile(read);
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

function matchedRules(payload) {
  const { cwd } = payload;
  const touched = touchedFiles(payload);
  if (touched.length === 0) return [];
  const { repo, rules } = sessionPathRules(cwd);
  if (rules.length === 0) return [];
  const rulePaths = rules.map((rule) => realPath(rule.path));
  for (const { path } of touched) {
    // The list makes Claude read the rule first, and a later match would then send it a second time.
    const touchedRule = rules[rulePaths.indexOf(path)];
    if (touchedRule !== undefined && showsAllOf(path, payload)) claimRule(payload, touchedRule.name);
  }
  const files = touched.map((touch) => ({ path: touch.path, file: fileInRepo(touch, repo) })).filter(({ file }) => file !== undefined);
  return rules
    .map((rule) => ({ rule, by: files.find(({ file }) => matches(rule.globs, file)) }))
    .filter(({ by }) => by !== undefined)
    .map(({ rule, by }) => ({ ...rule, triggerFilePath: by.path, text: ruleAsSent(rule.name, readFileSync(rule.path, "utf8")) }));
}

// The hooks running beside this one must share out the same set, so a rule this same call claimed stays in it.
function textsFor(payload) {
  const matched = matchedRules(payload);
  const all = shareOut(matched);
  // Another call can claim a rule between two of these hooks, so the set shrinks only where it has to.
  return all.leavesOut ? shareOut(matched.filter(({ name }) => !givenEarlier(payload, name))).texts : all.texts;
}

function claimShare(payload, number) {
  return (textsFor(payload)[number - 1] ?? [])
    .map((part) => ({ ...part, rules: part.rules.filter(({ name }) => claimRule(payload, name)) }))
    .filter(({ rules }) => rules.length > 0);
}

try {
  const payload = JSON.parse(await text(process.stdin));
  const parts = claimShare(payload, Number(process.argv[2]));
  if (parts.length > 0) {
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: {
        hookEventName: "PostToolUse", additionalContext: joinParts(parts.map(({ rules, write }) => write(rules))),
      },
    }));
    sendRuleRecords(payload, parts.flatMap(({ rules, given }) => rules.map((rule) => ({ ...rule, given }))));
  }
} catch (fault) {
  // Claude Code writes stderr to its debug log, and any exit code but zero would show the person an error.
  process.stderr.write(`The Path rules did not load: ${fault.message}\n`);
}
