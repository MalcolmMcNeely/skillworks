import re
from pathlib import Path

from configuration.checks import SETTINGS_FILE
from configuration.installed_plugins import plugins_for
from configuration.plugin_pin import MARKETPLACE_FILE, read_json
from configuration.team_plugin_reader import read_object, read_team_plugin
from seeds.team_plugin import FOLDER, TEAM

PLUGIN_COMMANDS = Path(__file__).resolve().parents[2] / "bin"


# The Marketplace names the Team plugin's id, and a Sidecar with no Marketplace is still named for its repo.
def team_plugin_id(sidecar):
    return "{}@{}".format(TEAM, read_json(sidecar / MARKETPLACE_FILE).get("name") or sidecar.name)


# The list is read only once the Team plugin is there, because asking Claude Code for it is a process of its own.
# Setup installs the Team plugin for the main checkout, and a worktree inside it loads that install.
def team_plugin_fault(sidecar, main_checkout, read_listed):
    team = read_team_plugin(sidecar)
    if team is None:
        return ("the Sidecar holds no Team plugin at {}/, so no Session of the run would have the team's skills. "
                "Run /skillworks:skillworks-setup again to make it.".format((sidecar / FOLDER).as_posix()))
    part = part_fault(team) or clashing_command(team)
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


# Each text is said word for word by the SessionStart hook too, so a person and the run read the same fix.
def part_fault(team):
    shown = team.folder.as_posix()
    if team.output_styles:
        return ("the Team plugin holds an output style at {}, which never applies, because the Plugin forces its "
                "own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead.".format(
                    team.output_styles[0]))
    if team.settings_agent:
        return ("the Team plugin's settings file {0}/settings.json names the agent {1}, which would take over every "
                "Session. Take the agent key out, and keep the agent in {0}/agents/ for a Session to call by "
                "name.".format(shown, team.settings_agent))
    if team.workflows:
        return ("the Team plugin holds a workflow at {0}/workflows/, which never runs, because setup turns workflows "
                "off. Write its steps as a Team skill in {0}/skills/ instead.".format(shown))
    if team.rules:
        return ("the Team plugin holds rules at {}/rules/, which Claude Code never reads from a plugin. Move them to "
                "the Sidecar's docs/skillworks/rules/ instead.".format(shown))
    return None


def clashing_command(team):
    commands = {path.name for path in PLUGIN_COMMANDS.iterdir()}
    for script in team.bin_scripts:
        name = script.name if script.name in commands else script.stem
        if name in commands:
            return ("the Team plugin's bin script {} has the same name as the Plugin command {}, so one of the two "
                    "would run in place of the other. Rename the Team script.".format(script.as_posix(), name))
    return None


# A team may keep a tool for people and away from the loop on purpose, so these only warn.
def team_plugin_warnings(sidecar):
    team = read_team_plugin(sidecar)
    if team is None:
        return []
    # Every loop Session is handed the Sidecar's settings file, so its allow rules are the ones the loop runs under.
    settings = sidecar / SETTINGS_FILE
    permissions = read_object(settings).get("permissions")
    allow = permissions.get("allow") if isinstance(permissions, dict) else None
    allowed = [rule for rule in allow if isinstance(rule, str)] if isinstance(allow, list) else []
    shown = settings.as_posix()
    return (unallowed_servers(team, allowed, shown) + unallowed_scripts(team, allowed, shown)
            + hooks_with_no_timeout(team))


# A server's tools are named mcp__plugin_team_<server>__<tool>, so a rule naming only the plugin matches none of them.
def unallowed_servers(team, allowed, settings_shown):
    said = []
    for server in team.mcp_servers:
        rule = "mcp__plugin_{}_{}".format(TEAM, server)
        if not any(given == rule or given.startswith(rule + "__") for given in allowed):
            said.append("the Team plugin's MCP server {} has no allow rule in {}, so a loop Session is denied its "
                        "tools. If the loop should use it, add {} to permissions.allow there.".format(
                            server, settings_shown, rule))
    return said


def unallowed_scripts(team, allowed, settings_shown):
    said = []
    for script in team.bin_scripts:
        if not any(re.match(r"Bash\({}([: *)]|$)".format(re.escape(script.name)), given) for given in allowed):
            said.append("the Team plugin's bin script {} has no Bash allow rule in {}, so a loop Session is denied "
                        "it. If the loop should run it, add Bash({}:*) to permissions.allow there.".format(
                            script.as_posix(), settings_shown, script.name))
    return said


def hooks_with_no_timeout(team):
    return ["the Team plugin's {} hook {} in {} has no timeout, so one slow run of it holds up every step it fires "
            "on. Set \"timeout\" on it, in seconds.".format(
                hook.event, hook.entry.get("command") or hook.entry.get("prompt") or hook.entry.get("type"),
                hook.source.as_posix())
            for hook in team.hooks if "timeout" not in hook.entry]
