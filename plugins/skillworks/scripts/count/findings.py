# Pure, so each way a Simplify report can write its Findings list is proved on a string and never on a run.

from steering.yaml_block import true_or_false

from count.verdicts import lines_under

FINDINGS = "### Findings"

ENABLED = "enabled"


def read_findings(report):
    return lines_under(report, FINDINGS)


# None when the block says neither true nor false, so a file the loop cannot read stops it before a Session.
def enabled_in(text):
    return true_or_false(text, ENABLED)
