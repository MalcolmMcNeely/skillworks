---
name: update-reuse-map
description: Fill the team's Reuse map from the code, or bring it up to date, and list each row that was added, mended or removed.
disable-model-invocation: true
---

# Update Reuse Map

Find the team's Reusables in the code and write a row for each one into the Reuse map. A Reusable is code the team wants used again and never built a second time. The map is an index and one file for each area, and the index says how to read them.

The skill takes no argument. It writes the files of the map, and under Sidecar Steering the list of changes that wait for them, and nothing else. It commits nothing, because a person reads the result first. It asks for no yes on a row or an area, so work through every section below in one turn and end with the report.

The map belongs to the team. Change only the lines a section below tells you to change. Leave every other line as the team wrote it, uncommitted edits among them. So change a file that exists with small edits, and never write the whole file again.

## Before you start

Read `steering-file docs/skillworks/reuse.md`, the index of the map. If `steering-file docs/skillworks/reuse.md` says the file is missing, stop. Tell the user that this file is missing, that `/skillworks:skillworks-setup` writes it, and that nothing was done.

The index is `docs/skillworks/reuse.md`, and the area files go in `docs/skillworks/reuse/`. Both paths start at the repo root, unless Sidecar Steering is on. It is on when the Steering sits in the Sidecar, the folder beside the repo's main checkout with `-skillworks` on the end of its name. The Session's start then says so, and gives the Sidecar's full path. Under Sidecar Steering, write every file of the map in the Sidecar, and never in the repo. Both paths then start at the Sidecar's root. The paths inside the map stay the same: the index still names an area's file with no Sidecar in its path, and a Reusable's path still starts at the root of the repo that holds the code.

`steering-file` is how you read the map. The edit tool may ask you to open a file with the read tool before it changes it. Open the same file at the place this section names, just before the edit.

## Clear the waiting changes of a dropped branch

Do this section only under Sidecar Steering. With the Steering in the repo no change waits, so skip it and say nothing about waiting changes, in the report too.

A change the loop made to the map waits in the Sidecar until the default branch holds its code. When the branch was dropped, that never happens. Run this from the repo that holds the code, and never change the list by hand:

```bash
write-map-changes --clear-dropped
```

It first writes each waiting change whose code the default branch holds, so a merge that deleted its branch loses no row. Then it clears each change whose branch is gone from `origin` and whose code the default branch does not hold. Keep what it prints for the report:

- **`ok`**: a change it wrote to the map.
- **`clear`**: a change it cleared, with its branch.
- **`wait`**: a change that keeps waiting. Leave it out of the report.
- **`WARN`**: what it could not do. When `origin` cannot be reached, the command clears nothing and says so here.

Whatever it prints, go on to the next section.

## Read the map

1. Read the index: the areas, the "Leave out" list, and `filled` in the YAML block at the end. A row inside a code fence is an example, and not a row of the map.
2. Read the file of each area the index names, each with `steering-file <path>`.
3. List the folder with `steering-file docs/skillworks/reuse/`, and read each file there that no area names. It says the folder is missing while the map has no area file, and that is no reason to stop.

When an area's file is missing, keep the area. Write the file if the search finds a row for it. If it finds none, name the area in the report.

## Put an older list in the table shape

A team may hold an older list of its Reusables, such as bullets, or a table with other columns. Look for one in the files of the map, and in each rule `steering-file docs/skillworks/rules/` lists.

- **In a file of the map**, rewrite each entry of the list as a row with the columns Need, Use, Path and Trap, in place of the old entry, and keep its meaning. What the entry warns about goes in Trap. What does not fit in a row stays as text beside the table. Text that is no list of Reusables is not in an older shape, so leave it.
- **In a rule**, add the rows to the map in the same way, and leave the rule as it is. Say in the report that the team can now take the old list out of the rule, or take away the rule and its import if it holds nothing else.

Put rows that came from the index into an area file. When an entry gives no path, find the part in the code and write its path. When you cannot find it, leave the entry as it is and name it in the report.

The team chose these entries, so keep one that the search would not have picked. The exception is a part the "Leave out" list names: write no row for it from a rule.

## Mend the rows whose path is gone

Check that each row's path is a file or a folder in the checkout. Change or remove a row only when its path points to no file and no folder. A row whose path is there stays as it is, even when you would word it another way or would not have added it. Leave a row that `write-map-changes` wrote in this run, even when its path is not in the checkout: the default branch holds the path, and the checkout is behind it.

For a row whose path is gone, find the commit that took the path away, and what that commit did with it:

```bash
git log -1 --format=%h -- <old path>
git show -M --name-status --format= <commit>
```

A line that starts with `R` gives the old path and then the new one. When the old path was a folder, read where its files went. For a move that is not committed yet, read `git diff -M --name-status HEAD`. A clone with a short history may not hold the commit, so look too for the code that the row's Use names.

- **Git shows a rename, or the code the Use names now sits in one other place and does the same job.** Then follow the rename: write the new path, and the new name in Use when the name changed too. If the new path is gone as well, look that one up in the same way.
- **The part is gone:** git shows no rename, and nothing in the code has the name in Use. Remove the row.
- **You cannot tell which**, such as when two places hold the name. Leave the row as it is and name it in the report, because a good row removed by a wrong guess is hard to see.

## Search the code

Helper agents do the search, because reading the code here would fill this Session. Each one searches its own region and returns rows. Do not search the code for Reusables yourself.

First split the code into regions, each a set of folders, from its folder names alone: one region for each area the map has, and one for each piece of the code no area covers. Take in every folder of source code that git tracks. Leave out generated code and other people's code, such as installed packages. Use from one to eight regions, and join small ones. When the repo holds no code, there is no region to search, so go on to Write the map.

Start one `Explore` agent for each region, all in one message, and wait for every one to answer. That agent type can read and cannot write, so this Session stays the one writer of the map. An agent sees none of this conversation, so write all of this into each brief:

- The full path of the repo, and the folders of its region. It searches those folders for Reusables, and searches the whole repo for what uses them.
- What a Reusable is: code the team wants used again and never built a second time, such as a component, a service or a helper.
- The bar. A part goes in the map only when more than one feature uses it or is meant to. A search for its name shows who uses it. "Meant to" needs a sign in the repo, such as a comment, a doc, or a place in a folder of shared code. A helper that serves one feature stays out, however good it is, because the map is worth reading only while it is short.
- The rows the map already has for its region, and the whole "Leave out" list, pasted in. It returns none of these.
- What it returns: rows, and no account of the search. Each row is one line, `Need | Use | Path | Trap | Used by`. Need is what a person who writes code is looking for, in the words they would use, and not the name of the code. Use is the name in the code. Path is one full path from the repo root. Trap is what goes wrong when it is used without care, as the code or a comment shows it, and is empty when nothing shows one. Used by names two of the features that use it, or the sign that it is meant for more than one.
- That it says "no Reusable found" when it finds none, and names any folder of its region it did not search.

When an agent fails or leaves a folder out, start one more agent for what is left. If that one fails too, name the folders in the report.

## Pick the areas

Pick the areas from the rows the helper agents returned. An area is one kind of work, such as forms, or access to data. A step reads only the areas its work touches, so a row belongs where a person who does that work would look.

Keep each area the map has, with its name and its file. Add an area only for rows that fit none of them. When all the rows are one kind of work, one area is enough.

## Write the map

Weigh each returned row before you write it:

- Add only a row that is missing. A row is not missing when the map already names the same part, in any area and in any words.
- Add nothing the "Leave out" list names.
- Add no row whose Used by does not meet the bar.
- Add no row whose path is not a file or a folder in the checkout. Mend the path first when the right one is plain.
- Add no row for a part that `write-map-changes` took out in this run, or for the old path of one it moved. A checkout behind the default branch can still hold that code.
- When two agents returned the same part, write one row.

Then write, in this order:

1. **The area files.** Add each row at the end of its area's table. The columns are Need, Use, Path and Trap, and Used by is not written. A new area file is a heading with the area's name and the table:

   ```markdown
   # <Area>

   | Need | Use | Path | Trap |
   |---|---|---|---|
   | <need> | `<name>` | `<path from the repo root>` | <trap, or nothing> |
   ```

2. **The areas in the index.** Add one row to the table under Areas for each area file it does not name: the area, the work it covers, and its file. When the table gets its first row, take out the line `This table names no area yet.`, which setup wrote.
3. **The state.** Set `filled` to `true` in the YAML block at the end of the index. A search that found no Reusable sets it to `true` too, because the state says that the code was searched. Write it last, so that a run that stops halfway does not read as a filled map. When folders are left that no agent searched, leave `filled` as it was and say so in the report.

## Report

Write every row in the report, because the user judges the result from this list. Leave out a heading with nothing under it.

- **Added**: each new row, with its Use, its path and its area.
- **Mended**: each row that changed, with its old path and its new one. List here too each entry of an older list that is now a row.
- **Removed**: each row that was taken out, with the path that is gone.
- **Cleared**: each waiting change the command cleared, with its branch, which is gone from `origin`.
- **Left for you**: each row, entry, area or folder that a section above told you to name in the report, with what is wrong with it. Put each `WARN` line of `write-map-changes` here too.

A row that `write-map-changes` wrote goes under Added, Mended or Removed with the others, with the ticket its `ok` line names.

When nothing changed, say that the map was up to date. When the search found no Reusable, say so, and say that the map now reads as filled.

End with what the user does next. Say where the files are, and that nothing is committed. They read the change, take out any row they do not want, and commit the rest. A part they take out goes in the "Leave out" list, or the next run adds it back. Under Sidecar Steering the files are in the Sidecar, and where it is a clone of the team's Steering repo, they commit and push there.
