# Each repo owns a Marketplace named for it, and a client's pins one commit

Claude Code keeps one source for each Marketplace name on a machine. When every repo named its
Marketplace `skillworks`, the last repo to register won, and the other repos loaded the wrong
commit or no Plugin at all. So each repo now owns a `marketplace.json` named `<repo name>-skillworks`,
and that file pins the Plugin to one commit of Skillworks. It sits at the repo root, or in the
Sidecar under Sidecar Steering, so the developer's own Sessions and the loop read the same pin.
Skillworks's own Marketplace is its `plugins/` folder, named `skillworks-local`, so it always runs
the code on disk.

## Considered options

**One shared name, with a GitHub source pinned in each repo's settings.** Rejected. That was the old
layout. Two repos with two pins took the one name from each other.

**A git submodule of Skillworks in each repo, loaded with `--plugin-dir`.** Rejected. It needs no
Marketplace, but every Session needs the flag typed, and a submodule adds git steps a team must learn.

**Other repos load Skillworks's folder for the latest code.** Rejected. A path that belongs to one
machine cannot be shared, and a client runs a known commit.

## Consequences

The root `.claude-plugin/marketplace.json` is gone, so `claude plugin marketplace add
MalcolmMcNeely/skillworks` no longer works. Old pins still read it at their own commit.

Two clones of one repo on one machine share a name, and they clash if they pin different commits.

A pull that moves the pin does not move a member's installed Plugin. Each member runs `claude plugin
update`, and preflight stops the loop until they do.
