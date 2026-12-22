# The loop's builds close their Build helpers

A .NET build leaves Build helpers open so that the next build starts faster. A loop builds more often
than they expire, so they stayed open all night, and two loops on one PC ran it short of memory. So
every build the loop or `skillworks-suite` starts closes its Build helpers when it ends, and builds
slower on purpose. `"build-helpers"` in `docs/skillworks/loop.json` is `"close"` or `"keep"`, and a
file without it means `"close"`, so a team that already runs the loop gets the memory back with no
edit.

On one large .NET repo, 3 to 5 GB stayed open after a build and now none does. A small build took
39 s in place of 26 s, at the median of four, which comes to about 3 minutes a ticket. The peak while
a build runs drops only a little.

The setting is the team's and wins over a variable on one developer's PC, so every run of the loop
builds the same way. A build a developer types, or starts from an editor, is untouched.

## Considered options

**Private Build helpers for each Step, closed when the Step ends.** It keeps builds fast inside a
Step. Rejected: in a test with two loops its peak was 4.6 GB, against 3.8 GB with nothing changed,
because a loop that is not building still holds its own. It also needs different code on each
operating system to find and end what a Step started.

**One queue for every build on the machine.** With the Build helpers closed too, it had the lowest
peak, 2.3 GB against 3.3 GB without the queue. Rejected for now: builds of two loops overlapped for
65 minutes in five weeks, and it needs a lock, and a hook that turns away a build Claude starts
itself. It earns its place if teams often run three or more loops on one PC, and nothing here stands
in its way.

**An MCP tool that runs builds.** Rejected: the driver builds too and speaks no MCP, Claude can still
build from its shell, and each Session starts a server of its own, so it would need the same queue.

**`dotnet build-server shutdown` after each build.** Rejected: it reaches every idle Build helper of
the user, another loop's included.

**Close the MSBuild ones and keep the compiler's.** It costs about 5 s a build in place of 13 s.
Rejected: 1.5 to 2 GB stays open.

**Each developer sets the variables on their own PC.** No new setting. Rejected: the team could not
see the choice or share it.

## Consequences

The Plugin holds one more fact about .NET: the variables that close its Build helpers. They sit with
the Check maker and the Rerun in the Plugin's `dotnet` folder, as
[ADR 0071](0071-checks-can-share-a-prebuild-and-a-check-maker-prints-them-at-each-run.md) has it, and
the Suite still knows nothing of .NET. The key names no toolchain, so another one can join it.

A check with an `image` is not given them, because its container is removed when the check ends, and
its Build helpers go with it.

_The one setting for both kinds, and the closing of the Compiler server, are superseded by
[ADR 0086](0086-the-compiler-server-stays-open-and-msbuild-helpers-close.md). Each kind now has a key
of its own, and the Compiler server stays open unless a team closes it._
