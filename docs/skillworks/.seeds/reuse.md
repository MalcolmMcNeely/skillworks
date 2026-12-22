# Reuse map

The Reuse map is your team's own list of its Reusables. A Reusable is code the team wants used again and never built a second time, such as a component, a service or a helper that serves more than one feature. The map is not a full list of the code.

This file is the index of the map. The rows sit in one file for each area, in `docs/skillworks/reuse/`. The map is not a rule, so nothing loads it. A step reads it when it needs it.

The YAML block at the end holds the state of the map.

## How to read the map

1. Read `filled` in the YAML block at the end. An unfilled map never means "there are no Reusables". It means that nobody has searched the code for them yet. A filled map with no row means the search found none.
2. Find each area your work touches in the table under Areas, and read its file with `steering-file <path>`. Read no other area file.
3. In that file, find the row whose need is yours, and use what it names.

An area file holds one table, with one row for each Reusable:

- **Need:** what a person who writes code is looking for.
- **Use:** the name of the Reusable that meets the need.
- **Path:** where it lives, as one full path from the repo root.
- **Trap:** what goes wrong when it is used without care. It may be empty.

This is an example, and not a row of the map:

```markdown
| Need | Use | Path | Trap |
|---|---|---|---|
| Show a date in the reader's own time zone | `LocalDate` | `src/shared/local-date.ts` | It takes a time in UTC only. |
```

Text outside a table belongs to your team, here and in each area file. Use it to explain what a row cannot hold.

## Areas

Your team picks the areas. Each row names one area, the work it covers, and its file as a full path from the repo root.

| Area | What it covers | File |
|---|---|---|

This table names no area yet.

## Leave out

The parts that never go in the map go here, one bullet for each, such as a helper your team is taking away.

This list is empty.

## State

`filled` says whether the map has been filled. It starts as `false`. Set it to `true` once the code has been searched for Reusables, also when the search found none.

```yaml
filled: false
```
