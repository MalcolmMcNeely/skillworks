import json
import re
from pathlib import Path

from configuration.checks import SETTINGS_FILE
from configuration.installed_plugins import plugins_for
from configuration.plugin_pin import MARKETPLACE_FILE, read_json
from seeds.team_plugin import FOLDER, TEAM

PLUGIN_COMMANDS = Path(__file__).resolve().parents[2] / "bin"


# The Marketplace names the Team plugin's id, and a Sidecar with no Marketplace is still named for its repo.
def team_plugin_id(sidecar):
    return "{}@{}".format(TEAM, read_json(sidecar / MARKETPLACE_FILE).get("name") or sidecar.name)


# The list is read only once the Team plugin is there, because asking Claude Code for it is a process of its own.
# Setup installs the Team plugin for the main checkout, and a worktree inside it loads that install.
def team_plugin_fault(sidecar, main_checkout, read_listed):
    if not (sidecar / FOLDER).is_dir():
        return ("the Sidecar holds no Team plugin at {}/, so no Session of the run would have the team's skills. "
                "Run /skillworks:skillworks-setup again to make it.".format((sidecar / FOLDER).as_posix()))
    part = part_fault(sidecar / FOLDER) or clashing_command(sidecar / FOLDER)
    if part:
        return part
    plugin_id = team_plugin_id(sidecar)
    plugins = plugins_for(read_listed(), main_checkout)
    if plugins is None:
        return ("could not read whether {} is installed, because claude plugin list --json gave nothing the "
                "preflight could read. Run claude plugin list --json in {} and fix the fault it shows.".format(
                    plugin_id, main_checkout.as_posix()))
    if any(entry.get("id") == plugin_id for entry in plugins):
        return None
    return ("{} is not installed on this machine, so no Session of the run would have the team's skills. Run: "
            "claude plugin install {} --scope local".format(plugin_id, plugin_id))


def holds_a_file(folder):
    return folder.is_dir() and any(path.is_file() for path in folder.rglob("*"))


def read_object(path):
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def named_styles(team):
    named = read_object(team / ".claude-plugin" / "plugin.json").get("outputStyles")
    places = named if isinstance(named, list) else [named]
    return [(team / place).as_posix() for place in places if isinstance(place, str) and place]


# Each text is said word for word by the SessionStart hook too, so a person and the run read the same fix.
def part_fault(team):
    shown = team.as_posix()
    styles = ([shown + "/output-styles/"] if holds_a_file(team / "output-styles") else []) + named_styles(team)
    if styles:
        return ("the Team plugin holds an output style at {}, which never applies, because the Plugin forces its "
                "own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead.".format(
                    styles[0]))
    agent = read_object(team / "settings.json").get("agent")
    if isinstance(agent, str) and agent:
        return ("the Team plugin's settings file {0}/settings.json names the agent {1}, which would take over every "
                "Session. Take the agent key out, and keep the agent in {0}/agents/ for a Session to call by "
                "name.".format(shown, agent))
    if holds_a_file(team / "workflows"):
        return ("the Team plugin holds a workflow at {0}/workflows/, which never runs, because setup turns workflows "
                "off. Write its steps as a Team skill in {0}/skills/ instead.".format(shown))
    if holds_a_file(team / "rules"):
        return ("the Team plugin holds rules at {}/rules/, which Claude Code never reads from a plugin. Move them to "
                "the Sidecar's docs/skillworks/rules/ instead.".format(shown))
    return None


# A team may keep a tool for people and away from the loop on purpose, so these only warn.
def team_plugin_warnings(sidecar):
    team = sidecar / FOLDER
    if not team.is_dir():
        return []
    # Every loop Session is handed the Sidecar's settings file, so its allow rules are the ones the loop runs under.
    settings = sidecar / SETTINGS_FILE
    permissions = read_object(settings).get("permissions")
    allow = permissions.get("allow") if isinstance(permissions, dict) else None
    allowed = [rule for rule in allow if isinstance(rule, str)] if isinstance(allow, list) else []
    shown = settings.as_posix()
    return (unallowed_servers(team, allowed, shown) + unallowed_scripts(team, allowed, shown)
            + hooks_with_no_timeout(team))


def manifest_part(team, key, default):
    manifest = team / ".claude-plugin" / "plugin.json"
    named = read_object(manifest).get(key)
    places = [default] + (named if isinstance(named, list) else [named])
    held = []
    for place in places:
        if isinstance(place, dict):
            held.append((manifest, place))
        elif isinstance(place, str) and place and (team / place).is_file():
            held.append((team / place, read_object(team / place)))
    return held


# A server's tools are named mcp__plugin_team_<server>__<tool>, so a rule naming only the plugin matches none of them.
def unallowed_servers(team, allowed, settings_shown):
    said = []
    for _, held in manifest_part(team, "mcpServers", ".mcp.json"):
        servers = held.get("mcpServers", held)
        for server in servers if isinstance(servers, dict) else {}:
            rule = "mcp__plugin_{}_{}".format(TEAM, server)
            if not any(given == rule or given.startswith(rule + "__") for given in allowed):
                said.append("the Team plugin's MCP server {} has no allow rule in {}, so a loop Session is denied its "
                            "tools. If the loop should use it, add {} to permissions.allow there.".format(
                                server, settings_shown, rule))
    return said


def unallowed_scripts(team, allowed, settings_shown):
    bin_folder = team / "bin"
    if not bin_folder.is_dir():
        return []
    said = []
    for script in sorted(path for path in bin_folder.iterdir() if path.is_file()):
        if not any(re.match(r"Bash\({}([: *)]|$)".format(re.escape(script.name)), given) for given in allowed):
            said.append("the Team plugin's bin script {} has no Bash allow rule in {}, so a loop Session is denied "
                        "it. If the loop should run it, add Bash({}:*) to permissions.allow there.".format(
                            script.as_posix(), settings_shown, script.name))
    return said


def hooks_with_no_timeout(team):
    said = []
    for path, held in manifest_part(team, "hooks", "hooks/hooks.json"):
        events = held.get("hooks")
        for event, groups in (events.items() if isinstance(events, dict) else []):
            for group in groups if isinstance(groups, list) else []:
                for hook in (group.get("hooks") if isinstance(group, dict) else None) or []:
                    if isinstance(hook, dict) and "timeout" not in hook:
                        said.append("the Team plugin's {} hook {} in {} has no timeout, so one slow run of it holds "
                                    "up every step it fires on. Set \"timeout\" on it, in seconds.".format(
                                        event, hook.get("command") or hook.get("prompt") or hook.get("type"),
                                        path.as_posix()))
    return said


def clashing_command(team):
    bin_folder = team / "bin"
    if not bin_folder.is_dir():
        return None
    commands = {path.name for path in PLUGIN_COMMANDS.iterdir()}
    for script in sorted(bin_folder.iterdir()):
        name = script.name if script.name in commands else script.stem
        if name in commands:
            return ("the Team plugin's bin script {} has the same name as the Plugin command {}, so one of the two "
                    "would run in place of the other. Rename the Team script.".format(script.as_posix(), name))
    return None
