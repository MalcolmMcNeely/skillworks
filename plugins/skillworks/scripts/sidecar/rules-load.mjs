import { readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { basename, isAbsolute, join, relative, sep } from "node:path";
import { mainCheckoutOf } from "./sidecar.mjs";

const LOCAL_INSTRUCTIONS_FILE = "CLAUDE.local.md";

// Claude Code's docs do not name this key, so a Claude Code that renames it reads as not approved here.
const APPROVED = "hasClaudeMdExternalIncludesApproved";

function shown(path) {
  return path.replaceAll("\\", "/");
}

// Windows cannot resolve a path on some virtual drives, and a throw would lose the hook's whole text.
function real(path) {
  try {
    return realpathSync.native(path);
  } catch {
    return path;
  }
}

// Claude Code looks for CLAUDE.local.md only in the folders above a Session.
function isInside(where, folder) {
  // Either path can run through a link, and only the real paths compare.
  const below = relative(real(folder), real(where));
  return below !== ".." && !below.startsWith(`..${sep}`) && !isAbsolute(below);
}

function holdsImport(localInstructions, sidecar) {
  // Claude Code ends an import at a bare space.
  const line = `@../${basename(sidecar).replaceAll(" ", "\\ ")}/CLAUDE.md`;
  try {
    // The developer's own notes may not be UTF-8, and Preflight still finds the import among them.
    return readFileSync(localInstructions, "utf8").split(/\r\n|\r|\n/).some((held) => held.trim() === line);
  } catch {
    return false;
  }
}

// The approval is the developer's answer to a safety question, so no script gives it.
function isApproved(userFile, mainCheckout) {
  try {
    // Preflight turns down a user file that is not UTF-8, and the two must give one answer for one file.
    const held = new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(userFile));
    return JSON.parse(held).projects[shown(mainCheckout)][APPROVED] === true;
  } catch {
    return false;
  }
}

export function rulesFault(where, sidecar) {
  const mainCheckout = mainCheckoutOf(where);
  const main = shown(mainCheckout);
  if (!isInside(where, mainCheckout)) {
    return `the team's rules did not load, because this Session is in ${shown(where)}, outside the main checkout. ` +
      `Make the worktree inside ${main}/.claude/worktrees/ and start the Session there.`;
  }
  const localInstructions = join(mainCheckout, LOCAL_INSTRUCTIONS_FILE);
  if (!holdsImport(localInstructions, sidecar)) {
    return `the team's rules did not load, because ${shown(localInstructions)} has no import of the Sidecar's CLAUDE.md. ` +
      "Run /skillworks:skillworks-setup again to write the import.";
  }
  const userFile = join(process.env.CLAUDE_CONFIG_DIR || homedir(), ".claude.json");
  if (!isApproved(userFile, mainCheckout)) {
    return `the team's rules did not load, because the import of the Sidecar's CLAUDE.md in ${shown(localInstructions)} ` +
      `is not approved. Start \`claude\` in ${main} and approve the external import. After a refusal Claude Code does ` +
      `not ask again. Then, with Claude Code closed, set ${APPROVED} to true by hand in ${shown(userFile)}, in the ` +
      `entry "${main}" under "projects".`;
  }
  return undefined;
}
