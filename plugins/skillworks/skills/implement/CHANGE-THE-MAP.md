# Change the Reuse map

Write into the Reuse map what this ticket did to the team's Reusables, in the same change as the code, so the map and the code never disagree. It ends when each row the ticket owes says what the code now holds, and `git diff` shows no other change to the map.

**Under Sidecar Steering, do not touch the map.** It is on when the Session's start says that the Steering sits in the Sidecar. The whole team reads the map there, and the default branch does not hold this ticket's code yet, so write no row in the Sidecar and none in the repo. The ticket owes the same changes. Do "What the ticket owes" and "Find the rows" below, then skip "Write the rows" and write the change file, as the section after it says. When the ticket Lands, its changes go on a waiting list.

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

## Write the change file, under Sidecar Steering

Write every change the ticket owes to `.spec-loop/reuse-map-changes.json` in your worktree, with the Write tool. Git ignores `.spec-loop/`, so the file is never part of the commit. It holds one entry for each row, of one of three kinds:

```json
{
  "changes": [
    {
      "kind": "added",
      "area": "Dates",
      "covers": "Reading, showing and picking dates",
      "need": "Show a date in the reader's own time zone",
      "use": "LocalDate",
      "path": "src/shared/local-date.ts",
      "trap": "It takes a time in UTC only."
    },
    {
      "kind": "moved",
      "old-use": "Mailer",
      "old-path": "src/mail/mailer.ts",
      "use": "Post",
      "path": "src/shared/post.ts"
    },
    {
      "kind": "removed",
      "use": "OldForm",
      "path": "src/forms/old-form.ts"
    }
  ]
}
```

- **`added`** is a new row. Take each value as "A new row" above says, but write a `|` as it is, because `\|` breaks the JSON. `area` is the area the ticket's line names. Give `covers`, the work the area covers, when the index does not name that area, and leave it out when it does. Leave out `trap` when there is none.
- **`moved`** is a row whose Reusable was moved, renamed or both. `old-use` and `old-path` are what the row says now. `use` and `path` are what the code now holds, and one of them may be the same as before. When the map already has a row for a Reusable that a line marked **New** plans, and its name or path is wrong now, write this kind and not `added`.
- **`removed`** is a row to take out. `use` and `path` are what the row says now.

A Reusable an earlier ticket of this spec made may have no row yet, because its own change is still waiting. When this ticket moves, renames or removes such a Reusable, and the ticket's `## Reusables` section names it, write the change all the same, with the name and the path that line gives as the old ones.

The file holds this ticket's changes and no others, so write it whole, over any file an earlier ticket left there. Write no file when the ticket owes the map nothing. When a file is there all the same, such as after a fix took the Reusable out again, write it with an empty `changes` list, because what it holds goes on the waiting list as this ticket's.

## When the index is missing

If `steering-file docs/skillworks/reuse.md` says the file is missing, stop. Tell the user that it is missing, that `/skillworks:skillworks-setup` writes it, and that the map was not changed. Begin that report with the `BLOCKED` line, as Blocked in `SKILL.md` says.
