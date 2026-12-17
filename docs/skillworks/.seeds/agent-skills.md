## Agent skills

### Issue tracker

GitHub Issues, driven by the `gh` CLI. A spec is a parent issue; its tickets are its sub-issues. See `docs/skillworks/issue-tracker.md`.

### Domain docs

Multi-context: `CONTEXT-MAP.md` and `docs/adr/` at the repo root, and one `CONTEXT.md` per context. See `docs/skillworks/domain.md`.

### Steering

The rules in `docs/skillworks/rules/`, the review files in `docs/skillworks/`, and the Suite in `docs/skillworks/suite.json`. The team owns them.

### Rules

Each rule lives in `docs/skillworks/rules/`. Each rule with no `paths:` loads into every session through its import below. A rule with `paths:` has no import, and loads when Claude touches a file that matches.

@docs/skillworks/rules/comments.md
@docs/skillworks/rules/file-placement.md
@docs/skillworks/rules/testing.md
@docs/skillworks/rules/words.md
