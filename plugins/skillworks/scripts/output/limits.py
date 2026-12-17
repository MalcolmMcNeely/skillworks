# A prompt of some million characters makes a Session do nothing.
ONE_CHECK = 20_000
ALL_CHECKS = 100_000


def missing_line(count):
    return "\n[{} characters are missing here]\n".format(count)


# The end keeps more than the start, because test tools put their summary last.
def held_to(limit, said):
    if len(said) <= limit:
        return said
    # Measured with the longest count, so the line never pushes the rest past the limit.
    room = max(limit - len(missing_line(len(said))), 0)
    start = room // 4
    end = room - start
    return said[:start] + missing_line(len(said) - room) + said[len(said) - end:]


def held_to_the_limits(each_said):
    limit = ONE_CHECK
    if sum(min(len(said), ONE_CHECK) for said in each_said) > ALL_CHECKS:
        limit = min(ONE_CHECK, ALL_CHECKS // len(each_said))
    return [held_to(limit, said) for said in each_said]
