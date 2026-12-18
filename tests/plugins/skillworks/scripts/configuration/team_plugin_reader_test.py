import json

from configuration.team_plugin_reader import Hook, read_team_plugin


def write(team, files):
    for name, text in files.items():
        path = team / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def a_sidecar(tmp_path, files):
    sidecar = tmp_path / "work-skillworks"
    write(sidecar / "plugins" / "team", {".claude-plugin/plugin.json": '{"name": "team"}', **files})
    return sidecar


def test_a_sidecar_with_no_team_plugin_reads_as_none(tmp_path):
    assert read_team_plugin(tmp_path / "work-skillworks") is None


def test_skills_commands_and_agents_are_read_by_name_in_order(tmp_path):
    sidecar = a_sidecar(tmp_path, {
        "skills/write-sql/SKILL.md": "---\nname: write-sql\n---\n",
        "skills/review-sql/SKILL.md": "---\nname: review-sql\n---\n",
        "skills/draft/notes.md": "No SKILL.md here.\n",
        "commands/deploy.md": "Deploy.\n",
        "commands/notes.txt": "Not a command.\n",
        "agents/checker.md": "---\nname: checker\n---\n",
    })

    team = read_team_plugin(sidecar)

    assert (team.skills, team.commands, team.agents) == (["review-sql", "write-sql"], ["deploy"], ["checker"])


def test_bin_scripts_are_the_files_in_bin_in_order(tmp_path):
    sidecar = a_sidecar(tmp_path, {"bin/lint-sql": "#!/bin/sh\n", "bin/a-report": "#!/bin/sh\n",
                                   "bin/lib/helper.sh": "#!/bin/sh\n"})

    team = read_team_plugin(sidecar)

    assert [script.name for script in team.bin_scripts] == ["a-report", "lint-sql"]


def test_each_hook_entry_is_read_with_its_event_and_the_file_it_came_from(tmp_path):
    lint = {"type": "command", "command": "lint-sql"}
    greet = {"type": "command", "command": "greet", "timeout": 5}
    sidecar = a_sidecar(tmp_path, {
        "hooks/hooks.json": json.dumps({"hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [lint]}]}}),
        ".claude-plugin/plugin.json": json.dumps({"name": "team", "hooks": {"hooks": {"SessionStart": [
            {"hooks": [greet]}]}}}),
    })
    folder = sidecar / "plugins" / "team"

    team = read_team_plugin(sidecar)

    assert team.hooks == [Hook("PostToolUse", lint, folder / "hooks/hooks.json"),
                          Hook("SessionStart", greet, folder / ".claude-plugin/plugin.json")]


def test_a_hooks_key_naming_another_file_reads_that_file(tmp_path):
    lint = {"type": "command", "command": "lint-sql"}
    sidecar = a_sidecar(tmp_path, {
        ".claude-plugin/plugin.json": '{"name": "team", "hooks": "./more/hooks.json"}',
        "more/hooks.json": json.dumps({"hooks": {"Stop": [{"hooks": [lint]}]}}),
    })

    team = read_team_plugin(sidecar)

    assert team.hooks == [Hook("Stop", lint, sidecar / "plugins" / "team" / "more/hooks.json")]


def test_mcp_and_lsp_servers_are_read_once_each_from_their_file_and_the_manifest(tmp_path):
    sidecar = a_sidecar(tmp_path, {
        ".mcp.json": '{"mcpServers": {"db": {"command": "db-server"}}}',
        ".lsp.json": '{"sql": {"command": "sql-lsp"}}',
        ".claude-plugin/plugin.json": json.dumps({"name": "team", "mcpServers": {
            "db": {"command": "db-server"}, "docs": {"command": "docs-server"}}}),
    })

    team = read_team_plugin(sidecar)

    assert (team.mcp_servers, team.lsp_servers) == (["db", "docs"], ["sql"])


def test_output_styles_are_the_folder_and_each_place_the_manifest_names(tmp_path):
    sidecar = a_sidecar(tmp_path, {
        "output-styles/terse.md": "Say little.\n",
        ".claude-plugin/plugin.json": '{"name": "team", "outputStyles": ["./styles/plain.md"]}',
    })
    folder = (sidecar / "plugins" / "team").as_posix()

    team = read_team_plugin(sidecar)

    assert team.output_styles == [folder + "/output-styles/", folder + "/styles/plain.md"]


def test_the_settings_agent_workflows_and_rules_are_read(tmp_path):
    sidecar = a_sidecar(tmp_path, {"settings.json": '{"agent": "reviewer"}', "workflows/release.md": "Ship.\n",
                                   "rules/sql.md": "Name every column.\n"})
    folder = sidecar / "plugins" / "team"

    team = read_team_plugin(sidecar)

    assert (team.settings_agent, team.workflows, team.rules) == (
        "reviewer", [folder / "workflows/release.md"], [folder / "rules/sql.md"])


def test_an_empty_team_plugin_reads_as_holding_no_part(tmp_path):
    team = read_team_plugin(a_sidecar(tmp_path, {}))

    assert (team.skills, team.commands, team.agents, team.bin_scripts, team.hooks, team.mcp_servers,
            team.lsp_servers, team.output_styles, team.settings_agent, team.workflows, team.rules) == (
        [], [], [], [], [], [], [], [], None, [], [])
