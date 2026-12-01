import json
from pathlib import Path

from configuration.checks import ok
from steering.settings.settings_files import settings_files
from stop import refusal

MARKETPLACE_FILE = ".claude-plugin/marketplace.json"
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


def installed_sha(plugins, plugin_id):
    if plugins is None:
        raise refusal("could not read which commit of {} is installed, because claude plugin list --json gave "
                      "nothing the preflight could read.".format(plugin_id))
    entries = [entry for entry in plugins if entry.get("id") == plugin_id]
    if not entries:
        return None
    # A user install loads only where this checkout has no install of its own.
    entry = min(entries, key=lambda listed: not listed.get("projectPath"))
    # Some Claude Code versions list no gitCommitSha, and start the version with the commit's first characters.
    return entry.get("gitCommitSha") or str(entry.get("version") or "").split("-")[0]


def turned_on(path):
    plugins = read_json(path).get("enabledPlugins")
    return {plugin for plugin, on in plugins.items() if on} if isinstance(plugins, dict) else set()


# The list is read only once a pin is found, because asking Claude Code for it is a process of its own.
def check_plugin_pin(runner, read_plugins, top, out, sidecar=None):
    settings = [(named, turned_on(path)) for path, named in settings_files(runner, top, sidecar)]
    if any(LOCAL_PLUGIN in turned for _, turned in settings):
        ok(out, "{} loads the Plugin from this checkout, so no pin is checked".format(LOCAL_PLUGIN))
        return
    path = (sidecar or Path(top)) / MARKETPLACE_FILE
    marketplace = read_json(path)
    if not marketplace:
        for named, turned in settings:
            if OLD_PLUGIN in turned:
                raise refusal("{} turns on {}, and the repo has no Marketplace of its own. Run "
                              "/skillworks:skillworks-setup again to move it over.".format(named, OLD_PLUGIN))
        return
    name = marketplace.get("name")
    sha = pinned_sha(marketplace)
    if not isinstance(sha, str) or not sha:
        raise refusal("{} pins no commit of {}. Write all 40 characters of one in its sha.".format(
            path.as_posix(), PLUGIN))
    plugin_id = "{}@{}".format(PLUGIN, name)
    held = installed_sha(read_plugins(), plugin_id)
    scope = "local" if sidecar else "project"
    if held is None:
        raise refusal("{} is not installed for this checkout, and its Marketplace pins {}. Run: claude plugin "
                      "install {} --scope {}".format(plugin_id, sha[:12], plugin_id, scope))
    if not held or not sha.startswith(held):
        raise refusal("{} is installed at {}, and its Marketplace pins {}. Run: claude plugin update {} --scope {}"
                      .format(plugin_id, held[:12], sha[:12], plugin_id, scope))
    ok(out, "{} at {}, the commit its Marketplace pins".format(plugin_id, sha[:12]))
