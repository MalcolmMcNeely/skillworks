# Claude Code loads the Sidecar's rules through CLAUDE.local.md

Under Sidecar Steering the SessionStart hook sent the Sidecar's `CLAUDE.md` and every rule it imports as
one text. Claude Code cuts a hook's text at 10,000 characters and gives the Session a preview, so a team
whose rules ran past that worked without them, and nothing said so. The loop's second route, `--add-dir`
with `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD`, brought the Sidecar's `CLAUDE.md` and none of the
rules, because Claude Code skips an import from outside the working folder until a person approves it.

Now Claude Code loads the rules itself. Setup writes one import of the Sidecar's `CLAUDE.md` into
`CLAUDE.local.md` in the main checkout, and names that file in the repo's git exclude file, so the client
never sees it. The developer approves the import once for each repo, when Claude Code asks. The loop's
worktrees sit inside the main checkout, so their Sessions find the same file and need the same one
approval. It is the only route: the hook sends no rule, and the loop no longer sets the variable.

The hook still pulls the Steering repo. Claude Code reads the instruction files again after the
SessionStart hooks end, so the rules a pull brings reach the Session that pulled them. ADR 0074's promise
that a Session's texts come from one commit still holds.

This amends ADR 0064 and ADR 0074.

## Considered options

**Send the rules from several hooks, each under the cap.** Rejected. The cap is for each hook, so it
works, and it needs no approval. But `hooks.json` fixes the number of parts, the parts have to wait for
the one that pulls, and rules that outgrow the parts bring the fault back.

**Keep the hook's text as a fallback when the import is not approved.** Rejected. Past the cap it is the
same preview, so a Session looks as if it has the rules and holds a piece of them.

**Let the hook write a missing import.** Rejected. A hook would then change a file in the client's repo
folder unasked, and could do it before git ignores the file.

**Let setup write the approval.** Rejected. The approval is the developer's answer to a safety question,
and it sits in a file Claude Code writes all the time.

## Consequences

A Session without the rules says so, and Preflight stops a run. Both read the approval from
`hasClaudeMdExternalIncludesApproved` in Claude Code's own `~/.claude.json`, which its docs do not name. A
Claude Code that renames it stops every run under Sidecar Steering until Skillworks follows, and that is
better than a run with no rules.

A worktree made outside the main checkout does not find `CLAUDE.local.md`, so its Sessions are warned and
get no rules.

Each developer already under Sidecar Steering runs setup once more and approves the import.

The design rests on how Claude Code loads files, so one test starts the real `claude`, at a version the
script tests' image pins, and checks that rules past the cap arrive in full. A newer Claude Code is tested
only when someone raises that version.
