import { existsSync, mkdirSync, readdirSync, readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join, resolve } from "node:path";
import { mainCheckoutOf } from "./sidecar.mjs";

export const FOLDER = "plugins/team";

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

function holdsAFile(folder) {
  if (!isFolder(folder)) return false;
  return readdirSync(folder, { recursive: true, withFileTypes: true }).some((entry) => entry.isFile());
}

function readObject(path) {
  const held = readJson(path);
  return held !== null && typeof held === "object" && !Array.isArray(held) ? held : {};
}

function namedStyles(team) {
  const named = readObject(join(team, ".claude-plugin", "plugin.json")).outputStyles;
  const places = Array.isArray(named) ? named : [named];
  return places.filter((place) => typeof place === "string" && place !== "")
    .map((place) => shown(join(team, place)));
}

// The texts match the preflight's word for word, so a person and the run read the same fix.
function partFault(team) {
  const at = shown(team);
  const styles = [...(holdsAFile(join(team, "output-styles")) ? [`${at}/output-styles/`] : []), ...namedStyles(team)];
  if (styles.length > 0) {
    return `the Team plugin holds an output style at ${styles[0]}, which never applies, because the Plugin forces ` +
      "its own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead.";
  }
  const agent = readObject(join(team, "settings.json")).agent;
  if (typeof agent === "string" && agent !== "") {
    return `the Team plugin's settings file ${at}/settings.json names the agent ${agent}, which would take over ` +
      `every Session. Take the agent key out, and keep the agent in ${at}/agents/ for a Session to call by name.`;
  }
  if (holdsAFile(join(team, "workflows"))) {
    return `the Team plugin holds a workflow at ${at}/workflows/, which never runs, because setup turns workflows ` +
      `off. Write its steps as a Team skill in ${at}/skills/ instead.`;
  }
  if (holdsAFile(join(team, "rules"))) {
    return `the Team plugin holds rules at ${at}/rules/, which Claude Code never reads from a plugin. Move them to ` +
      "the Sidecar's docs/skillworks/rules/ instead.";
  }
  return undefined;
}

// Claude Code looks for these folders only as it loads the plugin; git keeps no empty folder, so the Steering repo shows no change.
export function keepTeamFolders(sidecar) {
  const folder = join(sidecar, FOLDER);
  if (!isFolder(folder)) return;
  for (const part of ["skills", "commands"]) mkdirSync(join(folder, part), { recursive: true });
}

export function teamPluginFault(where, sidecar) {
  const folder = join(sidecar, FOLDER);
  if (!isFolder(folder)) {
    return `the Sidecar holds no Team plugin at ${shown(folder)}/, so this Session has none of the team's skills. ` +
      "Run /skillworks:skillworks-setup again to make it.";
  }
  const part = partFault(folder);
  if (part !== undefined) return part;
  const pluginId = teamPluginId(sidecar);
  if (!isInstalled(pluginId, mainCheckoutOf(where))) {
    return `${pluginId} is not installed on this machine, so this Session has none of the team's skills. Run: ` +
      `claude plugin install ${pluginId} --scope local, then start a new Session.`;
  }
  return undefined;
}
