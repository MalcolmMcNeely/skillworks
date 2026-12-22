# The Compiler server stays open, and MSBuild helpers close

This supersedes the part of ADR 0081 that gives both kinds of Build helper one setting, and the part
that closes the Compiler server. A real loop's telemetry showed the Compiler server at about 2 GB,
and every loop on the PC shares the one server, so its memory does not grow with each loop. That is
a fair price for faster builds. MSBuild helpers still close, because each build can leave many open.

`docs/skillworks/loop.json` holds a key for each kind, `"msbuild-helpers"` and `"compiler-server"`,
and each is `"close"` or `"keep"`. A file without them means MSBuild helpers close and the Compiler
server stays, so a team that already runs the loop gets the faster builds with no edit.

## Considered options

**One key with a third value, `"keep-compiler"`.** No key would be retired. Rejected: two keys are
simpler to read, one for each kind.

**Close the Compiler server unless a team asks to keep it.** Nothing would change for a team until it
acts. Rejected: a team that does not read the docs would keep the slow builds.

**Obey an old `"build-helpers": "keep"`.** Rejected: it holds a rule for a dead key.

## Consequences

The Plugin ignores `"build-helpers"`. A team that set it to `"keep"` has its MSBuild helpers closed
until it sets `"msbuild-helpers"`, and a team that chose `"close"` has the Compiler server kept until
it sets `"compiler-server"`.

A real `dotnet build` and a real `dotnet test` on this repo, on Windows with SDK 11.0.101, checked what
these defaults leave open. The check looked for MSBuild helpers and for the MSBuild server, a separate
process that `dotnet` can hand a whole build to and that starts MSBuild helpers of its own. With
`MSBUILDDISABLENODEREUSE=1` and no other Build helper variable, neither command left an MSBuild helper
or an MSBuild server of its own open, and neither used the MSBuild server that other work had left
open. The Compiler server compiled the build and stayed open after it. So `"close"` for MSBuild helpers
does not set `DOTNET_CLI_USE_MSBUILD_SERVER=0`.
