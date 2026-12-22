# Change the Reuse map

Write into the Reuse map what this ticket did to the team's Reusables, in the same change as the code, so the map and the code never disagree. It ends when each row the ticket owes says what the code now holds, and `git diff` shows no other change to the map.

**Under Sidecar Steering, stop here and change nothing.** It is on when the Session's start says that the Steering sits in the Sidecar. The map then sits outside your worktree, and this ticket's code is not yet where the team can use it, so write no row in the Sidecar and none in the repo.

## What the ticket owes

| What the change did | What to write |
|---|---|
| Built a Reusable that a line marked **New** plans | A new row in the area the line names |
| Moved a Reusable the map names | The new path, in its row |
| Renamed a Reusable the map names | The new name in Use, and the new path when that changed too |
| Removed a Reusable the map names, with nothing that takes its place under a new name or path | Its row is taken out |

Write nothing else. A part you built that no line marked **New** plans gets no row, however useful it looks, because the team decides what goes in the map. A Reusable the map does not name gets no row when you move or rename it. Leave a row that was already wrong before this ticket, because a person mends it.

## Find the rows

1. Read the index, `steering-file docs/skillworks/reuse.md`. A row in a code fence is an example, and not a row of the map.
2. For a line marked **New**, read the file of its area with `steering-file <path>`.
3. For code that was moved, renamed or removed, read the file of every area the index names, because the row may sit in an area you would not guess. The row is the one whose Path is the old path, or whose Use is the old name at that path. When a folder moved, it is each row whose Path is that folder or sits in it.

An area file that is missing never stops the work. When no row names the code you moved, renamed or removed, the ticket owes nothing for it.

## Write the rows

The index is `docs/skillworks/reuse.md`, and the area files go in `docs/skillworks/reuse/`, both in your worktree. The edit tool may ask you to open a file with the read tool first. Change a file that exists with small edits, and never write the whole file again: every other row, and all text around the tables, stays as the team wrote it.

**A new row** goes at the end of its area's table. Take Need from the line. Take Use and Path from the code as you built it, also when they differ from the plan, because the row has to lead to code that is there. Path is one full path from the repo root. Take Trap from the line, and correct it where the code you built shows another. It may be empty. Write `\|` for a `|` inside a cell. When the map already has a row for this Reusable, correct that row in place of adding a second.

**An area with no file yet** gets one, in the folder of the area files, named for the area in lower case with hyphens. When the index already names a file for the area, use that name. The file is a heading and the table:

```markdown
# <Area>

| Need | Use | Path | Trap |
|---|---|---|---|
| <need> | `<name>` | `<path from the repo root>` | <trap, or nothing> |
```

When the index does not name the area, add one row to its table under Areas: the area, the work it covers, and its file. When that is the table's first row, take out the line `This table names no area yet.`, which setup wrote.

**A row that is taken out** leaves its area as it is, also when the table is then empty.

**Leave `filled` as it is**, in the YAML block at the end of the index. A map that is not filled gets the row too, and still reads `filled: false`, because one row does not mean that anybody has searched the code.

If `steering-file docs/skillworks/reuse.md` says the file is missing, stop. Tell the user that it is missing, that `/skillworks:skillworks-setup` writes it, and that the map was not changed. Begin that report with the `BLOCKED` line, as Blocked in `SKILL.md` says.
