"""Drop road points that nobody could see are missing."""

TOLERANCE_DEGREES = 0.0005  # about 50 metres


def simplify(line, tolerance=TOLERANCE_DEGREES):
    """The Douglas-Peucker method: keep a point only if the line bends there.

    Start with a straight line between the ends. If some point is too far from
    it, keep the furthest one and repeat on both halves. Points are (x, y, ...).
    """
    keep = {0, len(line) - 1}
    pending = [(0, len(line) - 1)]
    while pending:
        first, last = pending.pop()
        furthest, index = tolerance**2, None
        for i in range(first + 1, last):
            gap = _squared_distance(line[i], line[first], line[last])
            if gap > furthest:
                furthest, index = gap, i
        if index is not None:
            keep.add(index)
            pending += [(first, index), (index, last)]
    return [line[i] for i in sorted(keep)]


def _squared_distance(point, start, end):
    """From a point to the nearest place on the line between two others."""
    (x, y), (x1, y1), (x2, y2) = point[:2], start[:2], end[:2]
    dx, dy = x2 - x1, y2 - y1
    length = dx * dx + dy * dy
    share = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / length)) if length else 0
    return (x - x1 - share * dx) ** 2 + (y - y1 - share * dy) ** 2
