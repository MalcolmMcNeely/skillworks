import json
import os
from pathlib import Path

from sidecar.local_import import LOCAL_INSTRUCTIONS_FILE, holds_import

# Claude Code's docs do not name this key, so a Claude Code that renames it reads as not approved here.
APPROVED = "hasClaudeMdExternalIncludesApproved"


def missing_sidecar_import(main_checkout, sidecar):
    if holds_import(main_checkout, sidecar):
        return None
    return ("{} has no import of the Sidecar's CLAUDE.md, so the team's rules do not load into a session. Run "
            "/skillworks:skillworks-setup again to write the import.".format(
                (main_checkout / LOCAL_INSTRUCTIONS_FILE).as_posix()))


def claude_user_file():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"


# Only ever read: the approval is the developer's answer to a safety question, so no script gives it.
def is_approved(user_file, main_checkout):
    try:
        held = json.loads(user_file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    for key in ("projects", main_checkout.as_posix(), APPROVED):
        held = held.get(key) if isinstance(held, dict) else None
    return held is True


def missing_approval(main_checkout):
    user_file = claude_user_file()
    if is_approved(user_file, main_checkout):
        return None
    main = main_checkout.as_posix()
    return ("the import of the Sidecar's CLAUDE.md in {} is not approved, so the team's rules do not load into a "
            "session. Start `claude` in {} and approve the external import. After a refusal Claude Code does not ask "
            "again. Then, with Claude Code closed, set {} to true by hand in {}, in the entry \"{}\" under "
            "\"projects\".".format((main_checkout / LOCAL_INSTRUCTIONS_FILE).as_posix(), main, APPROVED,
                                   user_file.as_posix(), main))
