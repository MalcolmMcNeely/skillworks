# Look in the Reuse map for the grill

You are the helper agent of a grill. The design is about to make a new Reusable: code the team wants used again and never built a second time. Find out whether a Reusable already meets the need you were given. The Reuse map is the team's own list of its Reusables.

Run the one command in step 1 and read. Edit no file, commit nothing, and start no other agent.

1. Write the changes to the map that wait for the default branch and are ready, so you read the map as it is now. Run this on its own:

   ```bash
   write-map-changes
   ```

   Whatever it prints, go on. A `WARN` line means that a change still waits, and the map is good to read without it.
2. Read the index, `steering-file docs/skillworks/reuse.md`. A row inside a code fence is an example, and not a row of the map.
3. In its table of areas, read the file of each area the need falls in, with `steering-file <path>`, and no other area file. When an area file is missing, go on without it and name it in your answer.
4. Find the row whose Need is the one you were given. When its path is not in the checkout, still return the row and say so, because the checkout can be behind the default branch.

If `steering-file docs/skillworks/reuse.md` says the file is missing, stop. Return that this file is missing, that `/skillworks:skillworks-setup` writes it, and that nobody knows yet whether such a Reusable exists.

**When `filled` is anything but `true`, the map is not filled.** Nobody has searched the code for Reusables yet. Return a row that meets the need, if there is one. With no such row, search the code for a part that already meets this one need. Never answer from the map that there is no such Reusable. Say that the map is not filled, that `/skillworks:update-reuse-map` fills it, and what your own search found.

## What to return

Your last message is all the grill gets, and it goes into a Session with little room left. Return at most four lines, with no table and no account of what you read:

- **A Reusable meets the need**: its name, its path, its trap when it has one, and how well it fits.
- **None does, and the map is filled**: that the map names no such Reusable, with each area you looked in.
- **The map is not filled, or a file is missing**: what the text above tells you to say.
