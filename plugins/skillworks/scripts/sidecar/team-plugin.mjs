import { existsSync, readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join, resolve } from "node:path";
import { mainCheckoutOf } from "./sidecar.mjs";

const FOLDER = "plugins/team";

function shown(path) {
  return path.replaceAll("\\", "/");
}

function readJson(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return undefined;
  }
}

// The Marketplace names the Team plugin's id, and a Sidecar with no Marketplace is still named for its repo.
function teamPluginId(sidecar) {
  const name = readJson(join(sidecar, ".claude-plugin", "marketplace.json"))?.name;
  return `team@${typeof name === "string" && name !== "" ? name : basename(sidecar)}`;
}

// Claude Code names a project by the path it was opened in, and Windows does not tell letter case apart.
function pathKey(path) {
  const whole = resolve(path);
  return process.platform === "win32" ? whole.toLowerCase() : whole;
}

// Asking Claude Code for its plugin list would start a second claude in every Session, so its own record is read.
function isInstalled(pluginId, mainCheckout) {
  const configFolder = process.env.CLAUDE_CONFIG_DIR || join(homedir(), ".claude");
  const entries = readJson(join(configFolder, "plugins", "installed_plugins.json"))?.plugins?.[pluginId];
  if (!Array.isArray(entries)) return false;
  const here = pathKey(mainCheckout);
  return entries.some((entry) => typeof entry?.projectPath !== "string" || pathKey(entry.projectPath) === here);
}

function isFolder(path) {
  return existsSync(path) && statSync(path).isDirectory();
}

export function teamPluginFault(where, sidecar) {
  const folder = join(sidecar, FOLDER);
  if (!isFolder(folder)) {
    return `the Sidecar holds no Team plugin at ${shown(folder)}/, so this Session has none of the team's skills. ` +
      "Run /skillworks:skillworks-setup again to make it.";
  }
  const pluginId = teamPluginId(sidecar);
  if (!isInstalled(pluginId, mainCheckoutOf(where))) {
    return `${pluginId} is not installed on this machine, so this Session has none of the team's skills. Run: ` +
      `claude plugin install ${pluginId} --scope local, then start a new Session.`;
  }
  return undefined;
}
