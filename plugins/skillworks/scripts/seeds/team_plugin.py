# The Team plugin is the team's from the day it is written, so setup never weighs it against its Seed again.

import json
from pathlib import Path

from seeds.outcome import Outcome

TEAM = "team"

FOLDER = "plugins/team"

SETUP = Path(__file__).resolve().parents[2] / "skills" / "skillworks-setup"

SEED = SETUP / "team"

FILES = (".claude-plugin/plugin.json", "README.md")

MARKETPLACE = ".claude-plugin/marketplace.json"


def seed_the_team_plugin(sidecar):
    return written(sidecar) + added_to_the_marketplace(sidecar)


def written(sidecar):
    if (sidecar / FOLDER).exists():
        return []
    named = "the Team plugin to {}/".format(FOLDER)
    return [Outcome("wrote {}\n".format(named), "would write {}\n".format(named),
                    writes=[(sidecar / FOLDER / name, (SEED / name).read_text(encoding="utf-8")) for name in FILES])]


# A new Sidecar has no Marketplace yet, and the settings step copies the Seed, which already lists the Team plugin.
def added_to_the_marketplace(sidecar):
    path = sidecar / MARKETPLACE
    if not path.is_file():
        return []
    marketplace = json.loads(path.read_text(encoding="utf-8"))
    if any(plugin.get("name") == TEAM for plugin in marketplace.get("plugins", [])):
        return []
    marketplace["plugins"] = marketplace.get("plugins", []) + [team_entry()]
    named = "the Team plugin to the Sidecar's Marketplace"
    return [Outcome("added {}\n".format(named), "would add {}\n".format(named),
                    writes=[(path, json.dumps(marketplace, indent=2, ensure_ascii=False) + "\n")])]


def team_entry():
    seeded = json.loads((SETUP / MARKETPLACE).read_text(encoding="utf-8"))
    return next(plugin for plugin in seeded["plugins"] if plugin["name"] == TEAM)
