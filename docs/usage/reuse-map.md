# The Reuse map

A **Reusable** is code your team wants used again and never built a second time, such as a component,
a service or a helper that serves more than one feature. The **Reuse map** is your team's own list of
its Reusables. Each row names a need and the Reusable that meets it. It is not a full list of your code.

The map is [Steering](steering.md), so your team owns it. It is not a rule: `CLAUDE.md` does not import
it and no hook loads it, so it costs a Session nothing until the Session reads it. No step of the loop
reads it yet.

## The index

Setup writes one file, `docs/skillworks/reuse.md`. It is the index of the map, and it holds:

- **How to read the map.**
- **Areas:** a table with one row for each area. A row names the area, the work it covers, and its file
  as a full path from the repo root. Your team picks the areas, so the map fits a front end, a back end
  or any other repo.
- **Leave out:** a list of the parts that never go in the map.
- **State:** a YAML block at the end that says whether the map has been filled.

Setup names no area. Under [Sidecar Steering](steering.md#steering-in-the-sidecar) the map sits in the
Sidecar, at the same paths.

## An area file

The rows sit in one file for each area, in `docs/skillworks/reuse/`. Setup writes none of these files,
because the areas are yours to pick. Each file holds one table, with one row for each Reusable:

| Column | What it holds |
|---|---|
| Need | What a person who writes code is looking for. |
| Use | The name of the Reusable that meets the need. |
| Path | Where it lives, as one full path from the repo root. |
| Trap | What goes wrong when it is used without care. It may be empty. |

An area file's table looks like this:

```markdown
| Need | Use | Path | Trap |
|---|---|---|---|
| Show a date in the reader's own time zone | `LocalDate` | `src/shared/local-date.ts` | It takes a time in UTC only. |
```

Text outside a table belongs to your team, in the index and in each area file. Use it to explain what a
row cannot hold.

## A map that is not filled

The index ends with the state of the map. Setup writes `filled: false`.

| State | What it means |
|---|---|
| `filled: false` | Nobody has searched the code for Reusables yet. |
| `filled: true` | The code has been searched. A filled map with no row means the search found none. |

An unfilled map never means "there are no Reusables". Set `filled` to `true` once you have searched the
code and written the rows.

## When the index is missing

The index always exists, like every file setup seeds. When it is missing, the loop stops at its
preflight, before any ticket runs:

```
ABORT docs/skillworks/reuse.md is missing, and setup seeds it. Run /skillworks:skillworks-setup to write it again.
```

A team set up before the Reuse map existed has its loop stopped at the preflight until it runs
`/skillworks:skillworks-setup` again. That run writes the index and keeps your edits to every other
Steering file. [Run setup again](setup.md#run-setup-again) says how.
