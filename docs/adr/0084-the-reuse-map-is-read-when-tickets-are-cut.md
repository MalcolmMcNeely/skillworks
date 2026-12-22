# The Reuse map is read when tickets are cut

A team wants Claude to use its Reusables from the first build, and not after a judge at the end of the
loop finds a copy. So the Cut reads the Reuse map once for the spec, and writes into each ticket the
Reusables that ticket uses. The map is an on-demand Steering file and not a rule. In one repo that kept
its map behind a rule, the Cut opened it in 0 of 9 specs and the build in 25 of 86 tickets, though the
rule loaded in every Session. The Cut also has the most room in its context: about half of what a grill
holds when it starts to write its spec, and less than half of what a build reaches.

The grill reads the map only when the design is about to make a new Reusable, and through a helper agent
that returns a few lines, because a grill already ends close to the Dumb zone.

The loop keeps the map up to date and asks nobody anything. It adds only a Reusable the spec or a ticket
planned, and it mends the rows its own tickets move or remove. With the Steering in the repo, the ticket
changes the map with the code. Under a Steering repo the row waits in the Sidecar until the default
branch holds the code, so no teammate reads a row for code that is not there. A script then writes the
row and leaves it uncommitted, because no script pushes Steering.

## Considered options

**A rule that loads in every Session.** Rejected. It costs every step its share of context, and the
steps that settle the design did not act on it.

**A full lookup in the grill.** Rejected. A person would see every choice, but it adds work at the point
where a grill has the least room.

**Only a check at the end.** Rejected. The Simplify check stays as the net, but each copy it finds has
already been built, reviewed and Landed once.

**The loop adds Reusables it finds by itself.** Rejected. It costs a Session for each spec, and small
helpers would fill a map that is worth reading only while it is short.

**A script that mends a row a hand change broke.** Rejected. It cannot tell a rename from a deletion or
a typing mistake, and a good row removed by a wrong guess is hard to see. The loop reports the row, and
a person runs the skill that fills the map.
