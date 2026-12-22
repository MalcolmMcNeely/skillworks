# A wrong answer falls back to its key's default, so a typing mistake never stops a run.

from steering.steering_file import loop_setting


# Each build can leave many open, so a team that says nothing gets that memory back.
def msbuild_helper_changes(top):
    return {} if loop_setting(top, "msbuild-helpers") == "keep" else {"MSBUILDDISABLENODEREUSE": "1"}


# Every build on the PC shares the one server, so a team that says nothing keeps it for faster builds.
def compiler_server_changes(top):
    return {"UseSharedCompilation": "false"} if loop_setting(top, "compiler-server") == "close" else {}


def build_helper_changes(top):
    return {**msbuild_helper_changes(top), **compiler_server_changes(top)}
