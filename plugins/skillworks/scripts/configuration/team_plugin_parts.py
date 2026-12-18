from configuration.team_plugin import manifest_part
from seeds.team_plugin import FOLDER, TEAM


def names_in(folder, suffix):
    if not folder.is_dir():
        return []
    return sorted(path.stem for path in folder.iterdir() if path.is_file() and path.suffix == suffix)


def skills(team):
    folder = team / "skills"
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if (path / "SKILL.md").is_file())


def scripts(team):
    folder = team / "bin"
    return sorted(path.name for path in folder.iterdir() if path.is_file()) if folder.is_dir() else []


def server_names(team, key, default):
    found = []
    for _, held in manifest_part(team, key, default):
        named = held.get(key, held)
        for name in named if isinstance(named, dict) else {}:
            if name not in found:
                found.append(name)
    return found


def hook_events(team):
    found = []
    for _, held in manifest_part(team, "hooks", "hooks/hooks.json"):
        events = held.get("hooks")
        for event in events if isinstance(events, dict) else {}:
            if event not in found:
                found.append(event)
    return found


def team_plugin_parts(sidecar):
    team = sidecar / FOLDER
    return ([("skill", "/{}:{}".format(TEAM, name)) for name in skills(team)]
            + [("command", "/{}:{}".format(TEAM, name)) for name in names_in(team / "commands", ".md")]
            + [("agent", name) for name in names_in(team / "agents", ".md")]
            + [("bin script", name) for name in scripts(team)]
            + [("hook", event) for event in hook_events(team)]
            + [("MCP server", name) for name in server_names(team, "mcpServers", ".mcp.json")]
            + [("LSP server", name) for name in server_names(team, "lspServers", ".lsp.json")])


def team_plugin_section(sidecar):
    if not (sidecar / FOLDER).is_dir():
        return ("\nThe Team plugin in the Sidecar's {}/ is missing. Run /skillworks:skillworks-setup again to make "
                "it.\n".format(FOLDER))
    parts = team_plugin_parts(sidecar)
    listed = "".join("  {:<10}  {}\n".format(kind, name) for kind, name in parts) or "  no part yet\n"
    return "\nThe Team plugin in the Sidecar's {}/ serves every step, and no step in particular:\n\n{}".format(
        FOLDER, listed)
