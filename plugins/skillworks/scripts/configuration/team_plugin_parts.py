from configuration.team_plugin_reader import read_team_plugin
from seeds.team_plugin import FOLDER, TEAM


def team_plugin_parts(team):
    events = []
    for hook in team.hooks:
        if hook.event not in events:
            events.append(hook.event)
    return ([("skill", "/{}:{}".format(TEAM, name)) for name in team.skills]
            + [("command", "/{}:{}".format(TEAM, name)) for name in team.commands]
            + [("agent", name) for name in team.agents]
            + [("bin script", script.name) for script in team.bin_scripts]
            + [("hook", event) for event in events]
            + [("MCP server", name) for name in team.mcp_servers]
            + [("LSP server", name) for name in team.lsp_servers])


def team_plugin_section(sidecar):
    team = read_team_plugin(sidecar)
    if team is None:
        return ("\nThe Team plugin in the Sidecar's {}/ is missing. Run /skillworks:skillworks-setup again to make "
                "it.\n".format(FOLDER))
    listed = ("".join("  {:<10}  {}\n".format(kind, name) for kind, name in team_plugin_parts(team))
              or "  no part yet\n")
    return "\nThe Team plugin in the Sidecar's {}/ serves every step, and no step in particular:\n\n{}".format(
        FOLDER, listed)
