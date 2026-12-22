# Look in the Reuse map

Find out whether a Reusable already meets a need the ticket's `## Reusables` section does not cover. Do this before you write the part. It ends when you know which Reusable meets the need, or that the map names none.

1. Read the index, `steering-file docs/skillworks/reuse.md`.
2. In its table of areas, read the file of each area that need falls in, with `steering-file <path>`, and no other area file. An area file that is missing never stops the work: go on without it.
3. Find the row whose Need is yours. Skip a row whose path is not in the checkout, because a person mends it.

A Reusable you find is treated as a line of the section is: use it, else extend it, else build what the ticket needs and write the `CHOSE` line. When no row meets the need, build the part.

**When `filled` is anything but `true`, the map is not filled.** Nobody has searched the code yet, so whether a Reusable exists is unknown. Never take it to mean that there are no Reusables. Use a row that meets the need. With no such row, search the code for a part that already meets it before you build one.

If `steering-file docs/skillworks/reuse.md` says the file is missing, stop. Tell the user that it is missing, that `/skillworks:skillworks-setup` writes it, and that the ticket is not built. Begin that report with the `BLOCKED` line, as Blocked in `SKILL.md` says.
