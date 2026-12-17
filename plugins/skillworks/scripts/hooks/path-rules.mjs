import { readFileSync } from "node:fs";
import { relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { matches } from "../steering/rules/rule-files.mjs";
import { claimRule } from "./sent-rules.mjs";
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
  if (typeof touched !== "string") return [];
  const { repo, rules } = sessionPathRules(cwd);
  if (rules.length === 0) return [];
  const path = realPath(resolve(cwd, withDrive(touched)));
  // The list makes Claude read the rule first, and a later match would then send it a second time.
  const touchedRule = rules.find((rule) => realPath(rule.path) === path);
  if (touchedRule !== undefined && showsAllOf(path, payload)) claimRule(payload, touchedRule.name);
  const file = fileInRepo(path, repo);
  if (file === undefined) return [];
  return rules
    .filter(({ globs }) => matches(globs, file))
    .map((rule) => ({
      name: rule.name,
      said: `The team's rule ${rule.path} is about ${file}:\n\n${readFileSync(rule.path, "utf8")}`,
    }))
    .filter(({ name }) => claimRule(payload, name));
}

try {
  const given = claimRulesToSend(JSON.parse(await text(process.stdin)));
  if (given.length > 0) {
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext: given.map(({ said }) => said).join("\n\n") },
    }));
  }
} catch (fault) {
  // Claude Code writes stderr to its debug log, and any exit code but zero would show the person an error.
  process.stderr.write(`The Path rules did not load: ${fault.message}\n`);
}
