import { readFileSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { text } from "node:stream/consumers";
import { checkoutOf } from "../checkouts/checkout.mjs";
import { realPath } from "../checkouts/real-path.mjs";
import { steeringRoot } from "../layers/steering-folder.mjs";
import { matches, RULES_FOLDER, steeringRules } from "../steering/rules/rule-files.mjs";
import { claimRule } from "./sent-rules.mjs";
import { fileReadBy } from "./shell-read.mjs";

// Node reads the /c/ of a Git Bash path as a folder of the current drive.
function withDrive(path) {
  return process.platform === "win32" ? path.replace(/^\/(?:cygdrive\/)?([a-z])\//i, "$1:/") : path;
}

function fileInRepo(path, repo) {
  const file = realPath(path);
  const checkout = checkoutOf(file);
  return checkout?.repo === repo ? relative(checkout.root, file).split(sep).join("/") : undefined;
}

function touchedPath({ tool_name: tool, tool_input: input }) {
  return tool === "Bash" || tool === "PowerShell" ? fileReadBy(tool, input?.command) : input?.file_path;
}

function matchingRules(payload) {
  const { cwd } = payload;
  const touched = touchedPath(payload);
  if (typeof touched !== "string") return [];
  // A command can move the Session to another folder, and its imported rules still come from where it started.
  const session = checkoutOf(process.env.CLAUDE_PROJECT_DIR || cwd);
  if (session === undefined) return [];
  const steering = steeringRoot(session.root);
  const pathRules = steeringRules(steering).filter(({ kind }) => kind === "path");
  if (pathRules.length === 0) return [];
  const file = fileInRepo(resolve(cwd, withDrive(touched)), session.repo);
  if (file === undefined) return [];
  return pathRules
    .filter(({ globs }) => matches(globs, file))
    .map(({ name }) => {
      const path = join(steering, RULES_FOLDER, name);
      return {
        name,
        said: `The team's rule ${path.replaceAll("\\", "/")} is about ${file}:\n\n${readFileSync(path, "utf8")}`,
      };
    });
}

try {
  const payload = JSON.parse(await text(process.stdin));
  const given = matchingRules(payload).filter(({ name }) => claimRule(payload, name));
  if (given.length > 0) {
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext: given.map(({ said }) => said).join("\n\n") },
    }));
  }
} catch (fault) {
  // Claude Code writes stderr to its debug log, and any exit code but zero would show the person an error.
  process.stderr.write(`The Path rules did not load: ${fault.message}\n`);
}
