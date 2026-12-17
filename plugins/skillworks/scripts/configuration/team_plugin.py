from configuration.installed_plugins import plugins_for
from configuration.plugin_pin import MARKETPLACE_FILE, read_json
from seeds.team_plugin import FOLDER, TEAM


# The Marketplace names the Team plugin's id, and a Sidecar with no Marketplace is still named for its repo.
def team_plugin_id(sidecar):
    return "{}@{}".format(TEAM, read_json(sidecar / MARKETPLACE_FILE).get("name") or sidecar.name)


# The list is read only once the Team plugin is there, because asking Claude Code for it is a process of its own.
# Setup installs the Team plugin for the main checkout, and a worktree inside it loads that install.
def missing_team_plugin(sidecar, main_checkout, read_listed):
    if not (sidecar / FOLDER).is_dir():
        return ("the Sidecar holds no Team plugin at {}/, so no Session of the run would have the team's skills. "
                "Run /skillworks:skillworks-setup again to make it.".format((sidecar / FOLDER).as_posix()))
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
