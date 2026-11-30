# The Sidecar's specs are plain files, and the Sidecar commits nothing

The files Tracker reads its specs and tickets from the files in `.specs/` on disk, and never from git.
The Sidecar's own writes, the specs, the tickets and the Landed list, change files under the Sidecar's
lock and run no git. Every read takes the same lock, so a reader never sees half of a write, such as
three of the five tickets of a spec.

A Sidecar under a Steering repo ignores `.specs/` and the Landed list, so a push sends only Steering.
When the Tracker read from `HEAD` and committed its writes, that ignore left every spec out of every
commit, and the Tracker could not find a spec it had just written. A spec that exists only on disk is
still a spec, so a developer can keep a client's specs on one machine and still share the Steering.

## Considered options

**A second git repo inside `.specs/`, local and never pushed.** Rejected. Reads could stay on its
`HEAD`, but a spec written by hand would not be found until someone committed it, which is the same
fault one folder down.

**Write each file whole, by a temp file and a rename, and read with no lock.** Rejected. One file is
never half written that way, but a reader can still see part of a set of tickets.

## Consequences

The history of a spec's changes is gone. What a reader needs to know about a closed ticket, its
Closing note and the reports, sits in the files themselves.

The Sidecar's git holds Steering alone, and a person commits it by hand. A Sidecar with no Steering
repo needs no git at all.

A Sidecar made before its `.gitignore` can still track `.specs/` in git, and a push of its Steering
would then send them. Nothing cleans that up: the developer untracks them by hand.
