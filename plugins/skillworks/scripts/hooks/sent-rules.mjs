import { createHash } from "node:crypto";
import { closeSync, mkdirSync, openSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

// Claude Code names a folder for the Plugin's own state, and a version that does not still needs one outside the repo.
function stateFolder() {
  const held = process.env.CLAUDE_PLUGIN_DATA ||
    join(process.env.CLAUDE_CONFIG_DIR || join(homedir(), ".claude"), "plugins", "data", "skillworks");
  return join(held, "sent-rules");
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
    closeSync(openSync(join(folder, name), "wx"));
    return true;
  } catch (fault) {
    if (fault.code === "EEXIST") return false;
    throw fault;
  }
}
