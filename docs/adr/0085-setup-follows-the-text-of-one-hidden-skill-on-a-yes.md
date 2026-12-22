# Setup follows the text of one Hidden skill on a yes

Setup ends by asking the developer whether to fill the Reuse map now. On a yes it reads the text of
`update-reuse-map`, a Hidden skill, and follows it in the same Session, because the Skill tool refuses to
start a Hidden skill and the steps are kept in one copy. This amends ADR 0044, which rejected a skill that
reads a Hidden skill's file and follows it. That still holds for every other skill. Here a person has just
said yes, so the skill still runs only when a person asks, which is what the flag is for.

## Considered options

**Setup only names the command.** Rejected for a yes, and kept for a no. The developer would have to type
a second command to get what they just agreed to, and could forget it.

**Copy the steps into setup.** Rejected. Two copies of the steps would drift apart.

## Consequences

The read works only where a read rule opens the Plugin's folder. When the read is refused, setup says so
and names the command. A later version of Claude Code could close this route, and the same answer serves
then.

A test names setup and this one path as the only exception. Another skill that reaches into a Hidden
skill's folder still fails it.
