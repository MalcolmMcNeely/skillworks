import json
from pathlib import Path

from configuration.checks import SETTINGS_FILE, ok, path_key
from stop import refusal

MARKETPLACE_FILE = ".claude-plugin/marketplace.json"
LOCAL_SETTINGS_FILE = ".claude/settings.local.json"
PLUGIN = "skillworks"
OLD_PLUGIN = "skillworks@skillworks"
LOCAL_PLUGIN = "skillworks@skillworks-local"


def read_json(path):
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def pinned_sha(marketplace):
    for plugin in marketplace.get("plugins") or []:
        if isinstance(plugin, dict) and plugin.get("name") == PLUGIN:
            return (plugin.get("source") or {}).get("sha")
    return None


# A project or local install names the checkout it was made in, and a user install names none.
def installed_sha(runner, top, plugin_id):
    listed = runner.run(["claude", "plugin", "list", "--json"], top)
    try:
        if listed.status != 0:
            raise ValueError(listed.err)
        entries = [entry for entry in json.loads(listed.out) if entry.get("id") == plugin_id
                   and (not entry.get("projectPath") or path_key(entry["projectPath"]) == path_key(top))]
    except (ValueError, TypeError, AttributeError):
        raise refusal("could not read which commit of {} is installed, because claude plugin list --json gave "
                      "nothing the preflight could read.".format(plugin_id))
    return entries[0].get("gitCommitSha") if entries else None


def settings_files(top, sidecar):
    if sidecar is None:
        return [(Path(top) / SETTINGS_FILE, SETTINGS_FILE)]
    return [(sidecar / SETTINGS_FILE, (sidecar / SETTINGS_FILE).as_posix()),
            (Path(top) / LOCAL_SETTINGS_FILE, LOCAL_SETTINGS_FILE)]


def turned_on(path):
    plugins = read_json(path).get("enabledPlugins")
    return {plugin for plugin, on in plugins.items() if on} if isinstance(plugins, dict) else set()


def check_plugin_pin(runner, top, out, sidecar=None):
    settings = [(named, turned_on(path)) for path, named in settings_files(top, sidecar)]
    if any(LOCAL_PLUGIN in plugins for _, plugins in settings):
        ok(out, "{} loads the Plugin from this checkout, so no pin is checked".format(LOCAL_PLUGIN))
        return
    path = (sidecar or Path(top)) / MARKETPLACE_FILE
    marketplace = read_json(path)
    if not marketplace:
        for named, plugins in settings:
            if OLD_PLUGIN in plugins:
                raise refusal("{} turns on {}, and the repo has no Marketplace of its own. Run "
                              "/skillworks:skillworks-setup again to move it over.".format(named, OLD_PLUGIN))
        return
    name = marketplace.get("name")
    sha = pinned_sha(marketplace)
    if not isinstance(sha, str) or not sha:
        raise refusal("{} pins no commit of {}. Write all 40 characters of one in its sha.".format(
            path.as_posix(), PLUGIN))
    plugin_id = "{}@{}".format(PLUGIN, name)
    held = installed_sha(runner, top, plugin_id)
    scope = "local" if sidecar else "project"
    if held is None:
        raise refusal("{} is not installed for this checkout, and its Marketplace pins {}. Run: claude plugin "
                      "install {} --scope {}".format(plugin_id, sha[:12], plugin_id, scope))
    if held != sha:
        raise refusal("{} is installed at {}, and its Marketplace pins {}. Run: claude plugin update {} --scope {}"
                      .format(plugin_id, held[:12], sha[:12], plugin_id, scope))
    ok(out, "{} at {}, the commit its Marketplace pins".format(plugin_id, sha[:12]))
