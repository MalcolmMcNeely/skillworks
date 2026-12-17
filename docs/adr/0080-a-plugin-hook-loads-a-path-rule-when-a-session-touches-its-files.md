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

## Consequences

A rule can arrive after the first write to a new file, so a rule Claude needs before it makes a file, such
as where the file goes, stays a rule that always loads.

Claude Code cuts a hook's text at 10,000 characters. The hook sends whole rules up to that size and tells
Claude to read the files of the rest, so a Session never holds a piece of a rule.

A shell command that changes a file, such as `sed -i`, does not bring the rule.

Each file tool call starts one more process. On Windows that took about 80 ms in a prototype.

If Claude Code comes to apply `paths:` to a rule outside the repo, the hook can go and the rule files stay
as they are.
