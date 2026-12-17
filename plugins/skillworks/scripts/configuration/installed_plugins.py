import json
import os
import sys


# Claude Code names a project by the path it was opened in, and Windows does not tell letter case apart.
def path_key(path):
    whole = os.path.abspath(path)
    return whole.lower() if sys.platform == "win32" else whole


def listed_plugins(runner, top):
    listed = runner.run(["claude", "plugin", "list", "--json"], top)
    if listed.status != 0:
        return None
    try:
        entries = json.loads(listed.out)
    except (ValueError, TypeError):
        return None
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return None
    return entries


# A project or local install names the checkout it was made in, and a user install names none.
def plugins_for(entries, checkout):
    if entries is None:
        return None
    here = path_key(checkout)
    try:
        return [entry for entry in entries
                if not entry.get("projectPath") or path_key(entry["projectPath"]) == here]
    except TypeError:
        return None


def installed_plugins(runner, top):
    return plugins_for(listed_plugins(runner, top), top)
