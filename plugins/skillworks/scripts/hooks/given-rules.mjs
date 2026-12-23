import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

// Claude Code deletes a Session's history after 30 days unless told otherwise, and then nobody can resume it.
const OLD_MS = 30 * 24 * 60 * 60 * 1000;

// Claude Code names a folder for the Plugin's own state, and a version that does not still needs one outside the repo.
function stateFolder() {
  const held = process.env.CLAUDE_PLUGIN_DATA ||
    join(process.env.CLAUDE_CONFIG_DIR || join(homedir(), ".claude"), "plugins", "data", "skillworks");
  return join(held, "given-rules");
}

// An id comes from outside, so it is hashed and can never name a folder of its own choice.
function contextFolder({ session_id: session, agent_id: agent }) {
  if (typeof session !== "string" || session === "") throw new Error("the hook was handed no Session id");
  return join(stateFolder(), createHash("sha256").update(JSON.stringify([session, agent ?? null])).digest("hex"));
}

export function claimRule(context, name) {
  const folder = contextFolder(context);
  mkdirSync(folder, { recursive: true });
  try {
    // Tool calls run at the same time, and only a create that fails on an old file lets just one of them win.
    writeFileSync(join(folder, name), context.tool_use_id ?? "", { flag: "wx" });
    return true;
  } catch (fault) {
    if (fault.code === "EEXIST") return false;
    throw fault;
  }
}

// A claim with no id may be one that a hook beside this one is still writing, so it never counts as earlier.
export function givenEarlier(context, name) {
  const claim = join(contextFolder(context), name);
  const claimedBy = existsSync(claim) ? readFileSync(claim, "utf8") : "";
  return claimedBy !== "" && claimedBy !== context.tool_use_id;
}

export function forgetGivenRules(context) {
  rmSync(contextFolder(context), { recursive: true, force: true });
}

export function removeOldState(context) {
  if (!existsSync(stateFolder())) return;
  const now = Date.now();
  const own = contextFolder(context);
  // A resumed Session still holds its rules, so its state starts a new life and no Session removes it.
  if (existsSync(own)) utimesSync(own, now / 1000, now / 1000);
  for (const name of readdirSync(stateFolder())) {
    const folder = join(stateFolder(), name);
    const changed = statSync(folder, { throwIfNoEntry: false })?.mtimeMs;
    if (now - changed > OLD_MS) rmSync(folder, { recursive: true, force: true });
  }
}
