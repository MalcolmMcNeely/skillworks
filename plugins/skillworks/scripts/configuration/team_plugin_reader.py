import json
from dataclasses import dataclass
from pathlib import Path

from seeds.team_plugin import FOLDER


@dataclass(frozen=True)
class Hook:
    event: str
    entry: dict
    source: Path


@dataclass(frozen=True)
class TeamPlugin:
    folder: Path
    skills: list
    commands: list
    agents: list
    bin_scripts: list
    hooks: list
    mcp_servers: list
    lsp_servers: list
    output_styles: list
    settings_agent: str | None
    workflows: list
    rules: list


def read_team_plugin(sidecar):
    team = sidecar / FOLDER
    if not team.is_dir():
        return None
    manifest = team / ".claude-plugin" / "plugin.json"
    manifest_object = read_object(manifest)
    agent = read_object(team / "settings.json").get("agent")
    return TeamPlugin(
        folder=team,
        skills=sorted(path.name for path in held_in(team / "skills") if (path / "SKILL.md").is_file()),
        commands=stems_in(team / "commands", ".md"),
        agents=stems_in(team / "agents", ".md"),
        bin_scripts=sorted(path for path in held_in(team / "bin") if path.is_file()),
        hooks=hooks_in(team, manifest, manifest_object),
        mcp_servers=servers_in(team, manifest, manifest_object, "mcpServers", ".mcp.json"),
        lsp_servers=servers_in(team, manifest, manifest_object, "lspServers", ".lsp.json"),
        output_styles=([team.as_posix() + "/output-styles/"] if files_in(team / "output-styles") else [])
        + [(team / place).as_posix() for place in as_list(manifest_object.get("outputStyles"))
           if isinstance(place, str) and place],
        settings_agent=agent if isinstance(agent, str) and agent else None,
        workflows=files_in(team / "workflows"),
        rules=files_in(team / "rules"),
    )


def read_object(path):
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else [value]


def held_in(folder):
    return list(folder.iterdir()) if folder.is_dir() else []


def stems_in(folder, suffix):
    return sorted(path.stem for path in held_in(folder) if path.is_file() and path.suffix == suffix)


def files_in(folder):
    return sorted(path for path in folder.rglob("*") if path.is_file()) if folder.is_dir() else []


def manifest_part(team, manifest, manifest_object, key, default):
    held = []
    for place in [default] + as_list(manifest_object.get(key)):
        if isinstance(place, dict):
            held.append((manifest, place))
        elif isinstance(place, str) and place and (team / place).is_file():
            held.append((team / place, read_object(team / place)))
    return held


def hooks_in(team, manifest, manifest_object):
    found = []
    for source, held in manifest_part(team, manifest, manifest_object, "hooks", "hooks/hooks.json"):
        events = held.get("hooks")
        for event, groups in (events.items() if isinstance(events, dict) else []):
            for group in groups if isinstance(groups, list) else []:
                for entry in (group.get("hooks") if isinstance(group, dict) else None) or []:
                    if isinstance(entry, dict):
                        found.append(Hook(event, entry, source))
    return found


# A servers file may hold its servers under the key, or hold them bare at its top level.
def servers_in(team, manifest, manifest_object, key, default):
    found = []
    for _, held in manifest_part(team, manifest, manifest_object, key, default):
        servers = held.get(key, held)
        for name in servers if isinstance(servers, dict) else {}:
            if name not in found:
                found.append(name)
    return found
