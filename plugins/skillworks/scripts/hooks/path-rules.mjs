import { readFileSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { withDrive } from "../checkouts/drive-path.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { matches } from "../steering/rules/rule-files.mjs";
import { joinParts, linesThatFit, ruleAsSent, shareOut } from "../steering/rules/sent-text.mjs";
import { gitShownFiles } from "./git-output/git-shown-files.mjs";
import { claimRule } from "./given-rules.mjs";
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

function namesToRead(rules, why) {
  return linesThatFit(
    [`These rules of the team are about the file you touched, and ${why}. ` +
      "Read each of these files now, before you do anything else:"],
    rules.map(({ path }) => `- ${path}`),
    (count) => `- And ${count} more in ${dirname(rules[0].path)}, each with paths: that name the file you touched.`,
  );
}

const NAMING = {
  nameTooBig: (rules) => namesToRead(rules, "each is too big to send here"),
  nameTooMany: (rules) => namesToRead(rules, "the other rules left no room for them here"),
};

// The rules are shared out before any is claimed, or the hooks running beside this one would share out other sets.
function claimShare(payload, number) {
  const parts = shareOut(matchedRules(payload), NAMING)[number - 1] ?? [];
  return parts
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
