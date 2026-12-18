import { readFileSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { withDrive } from "../checkouts/drive-path.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { matches } from "../steering/rules/rule-files.mjs";
import { fitText, linesThatFit, ruleAsSent } from "../steering/rules/sent-text.mjs";
import { gitShownFiles } from "./git-output/git-shown-files.mjs";
import { claimRule } from "./given-rules.mjs";
import { sendRuleRecords } from "./records/rule-records.mjs";
import { sessionPathRules } from "./session-rules.mjs";
import { fileReadBy } from "./shell-read.mjs";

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

function claimRulesToSend(payload) {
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
  const matched = rules
    .map((rule) => ({ rule, by: files.find(({ file }) => matches(rule.globs, file)) }))
    .filter(({ by }) => by !== undefined);
  return matched
    .map(({ rule, by }) => ({ ...rule, triggerFilePath: by.path, text: ruleAsSent(rule.name, readFileSync(rule.path, "utf8")) }))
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
