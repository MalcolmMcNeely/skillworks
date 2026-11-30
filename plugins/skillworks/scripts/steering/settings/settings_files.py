from pathlib import Path

from sidecar.locator import main_checkout_of

SETTINGS_FILE = ".claude/settings.json"

# Sessions never load the Sidecar's settings, and git ignores this file, so every worktree reads the main checkout's copy.
LOCAL_SETTINGS_FILE = ".claude/settings.local.json"


def settings_files(runner, top, sidecar):
    if sidecar is None:
        return [(Path(top) / SETTINGS_FILE, SETTINGS_FILE)]
    return [(sidecar / SETTINGS_FILE, (sidecar / SETTINGS_FILE).as_posix()),
            (main_checkout_of(runner, top) / LOCAL_SETTINGS_FILE, LOCAL_SETTINGS_FILE)]
