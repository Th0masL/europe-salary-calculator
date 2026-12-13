"""Refine the base salary grid without breaking reverse lookup."""
from functools import lru_cache


def sample(grid, compute, rate, tolerance=35):
    """Probe every €100. Split at the worst safe point above tolerance.

    At a tax cliff there may be no monotone split. Keep the enclosing
    interpolation in that case so net and employer cost remain invertible.
    """
    @lru_cache(None)
    def point(gross):
        cost, net, social = compute(gross * rate)
        return dict(gross=gross, cost=round(cost / rate), net=round(net / rate),
                    social=None if social is None else round(social / rate))

    def refine(a, b):
        left, right = point(a), point(b)
        split, worst = None, tolerance
        for x in range(a + 100, b, 100):
            mid = point(x)
            if not all(left[k] < mid[k] < right[k] for k in ("cost", "net")):
                continue
            t = (x - a) / (b - a)
            error = max(abs(mid[k] - (left[k] + t * (right[k] - left[k])))
                        for k in ("cost", "net", "social") if mid[k] is not None)
            if error > worst:
                split, worst = x, error
        if split is None:
            yield left
        else:
            yield from refine(a, split)
            yield from refine(split, b)

    points = []
    for a, b in zip(grid, grid[1:]):
        points.extend(refine(a, b))
    points.append(point(grid[-1]))
    point.cache_clear()
    return points
