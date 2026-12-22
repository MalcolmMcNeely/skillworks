# Only the last block counts, because a Steering file's settings sit at its end and a block above them is an example.
def last_yaml_span(lines):
    fences = [at for at, line in enumerate(lines) if line.strip().startswith("```")]
    opens = [at for at in fences if lines[at].strip() == "```yaml"]
    if not opens:
        return None
    start = opens[-1] + 1
    return start, next((at for at in fences if at > start), len(lines))


# None when the block says neither, so each caller decides what a file it cannot read means.
def true_or_false(text, setting):
    lines = text.replace("\r\n", "\n").split("\n")
    span = last_yaml_span(lines)
    if span is None:
        return None
    for line in lines[span[0]:span[1]]:
        key, _, value = line.partition(":")
        if key.strip() == setting and value.strip() in ("true", "false"):
            return value.strip() == "true"
    return None
