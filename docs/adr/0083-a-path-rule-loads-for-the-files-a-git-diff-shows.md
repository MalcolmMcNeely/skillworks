# A Path rule Loads for the files a git diff shows

The review and sweep Sessions often see a change only through `git diff` or `git show`. ADR 0080 sent a
Path rule for a shell command that reads one file, so those Sessions got no rule, and the Sessions that
judge the code knew less than the Session that wrote it. Now the hook also reads the output of a `git`
command. Each file named in a `diff --git` line is touched, and so is each line of a bare
`--name-only` or `--name-status` list. This amends ADR 0080.

## Considered options

**Match a list of git commands and flags.** Rejected. A diff can come from `git diff`, `git show`,
`git log -p` and more flags than a list keeps up with. A `diff --git` line in the output says a diff was
shown, whatever made it. A `--name-only` list has no such mark, so it is the one case the command decides.

**Have the loop give each review Session the rules that match its diff at the start.** Rejected. It
reaches only the loop, and a review by hand would still judge the code without the rules.

## Consequences

A file the diff deletes brings no rule, because a deletion cannot break one, and every rule sent takes
room from the 10,000 characters a hook can send. A renamed file counts by its new path.

`--stat` brings no rule, because git cuts a long path short there.

A rule that many files in one diff match is sent once, and its record names the first of them.
