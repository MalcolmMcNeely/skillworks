# A Plugin hook loads a Path rule when a Session touches its files

Every rule in the Steering loaded at the start of every Session, whether the Session needed it or not. We
want a Session to get a rule when it needs it, and a short line about the rule before that. Claude Code has
rules with `paths:`, but it applies `paths:` only to a rule in a `.claude/rules/` folder it finds itself. It
loads an imported rule whole at the start, and it never loads a rule with `paths:` from an added folder or
through a link that leaves the repo. So a rule in the Sidecar, or in `docs/skillworks/rules/`, cannot use it.

Now a rule in `docs/skillworks/rules/` with `paths:` is a Path rule, and it has no import. The SessionStart
hook lists each Path rule in one line: its title, its file and its globs. A hook on the file tools, and on a
shell command that reads one file, sends the rule's text the first time a Session touches a matching file.
It works the same when the Steering sits in the repo and when it sits in the Sidecar. A rule with no `paths:`
still loads through its import.

This amends ADR 0079, which made the import the only route for a rule. It stays the only route for a rule
that always loads.

## Considered options

**Copy the Path rules into `.claude/rules/` in each checkout, and let git ignore them.** Rejected. Claude
Code would then do the matching, but the copies sit in the client's folder, go stale, and have to be made
again in each worktree. A copy can also take the name of a rule the client already has.

**Link the user's own `~/.claude/rules/` to the Sidecar.** Rejected. It loads on a match, but the globs then
apply in every repo on the machine.

**Only list the rules, and let Claude read each one.** Rejected as the whole design, because nothing makes
Claude read the rule. The list is kept as the first half of this one.

**Refuse the first write until Claude has the rule.** Rejected for now. It costs a turn for each rule, and
every write sent in the same batch has to be refused too. Claude Code's own rules with `paths:` also arrive
after the write. The rule files would not change if we add it later.

**Send every rule of a match in one text.** This was the first design. Three rules that each fit went over the
limit together, so the longest came only as a path on about half of the matches in one repo, and Claude did
not always read it.

**Let each team set how many texts the hook sends.** Rejected. Claude Code starts one process for each entry
in the Plugin's `hooks.json`, and one process can send only one text. So a setting could turn entries off,
and never add one. The rules themselves say how many texts they need.

## Consequences

A rule can arrive after the first write to a new file, so a rule Claude needs before it makes a file, such
as where the file goes, stays a rule that always loads.

Claude Code cuts a hook's text at 10,000 characters, and it measures the text of each hook alone. So
`hooks.json` starts the hook four times, and each one sends its own share of the rules that match. Each works
out the same shares from the same rules, so they need no word from each other, and one with no share ends. A
rule too big for one text, or left over when all four are full, comes as a path that Claude is told to read,
so a Session never holds a piece of a rule. The preflight and the loop warn when all the Path rules together
need more than four texts. ADR 0079 turned down several hooks for the rules that always load, because rules
can outgrow a fixed number. Here the path still catches a rule that does.

A shell command that changes a file, such as `sed -i`, does not bring the rule.

Each call of a file tool or a shell starts four more processes, at the same time. On Windows one took about
80 ms in a prototype.

If Claude Code comes to apply `paths:` to a rule outside the repo, the hook can go and the rule files stay
as they are.
