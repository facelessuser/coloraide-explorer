"""
Contours: lines along which something is the same, such as how different everything is from a color.

They are followed step by step, and every point is solved for, instead of being estimated from a grid. That is exact no
matter how small or stretched they are.
"""
import math
from itertools import pairwise
from typing import Any
from coloraide import algebra as alg

# How far to look ahead for where a contour goes, and how much it may turn from one step to the next, both as angles
AHEAD, TURN = 0.2, 0.08
# The longest and the shortest step, relative to the size of the contour
LONGEST, SHORTEST = 0.08, 0.0005
# When to give up
LIMIT = 3000


def lowest(f, start, size):
    """Find where the lowest value is, by looking around in smaller and smaller steps."""

    best, at = f(*start), list(start)
    step = 0.1
    for _ in range(300):
        if step < 1e-7:
            break
        spots = [
            [at[0] + size[0] * step * x, at[1] + size[1] * step * y]
            for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))
        ]
        value, spot = min((f(*s), s) for s in spots)
        # Getting only a little closer is not worth another look with steps as large
        better = value < best * (1 - step / 100)
        if value < best:
            best, at = value, spot
        if not better:
            step /= 2
    return at, best


def reach(f, level, start, way, size):
    """Get how far it is to where a level is first reached in a direction, if it ever is."""

    def off(r):
        return f(start[0] + way[0] * size[0] * r, start[1] + way[1] * size[1] * r) - level

    near, far = 0.0, 1e-4
    while off(far) < 0:
        near, far = far, far * 1.3
        if far > 1:
            return None
    r = solve(off, near, far)
    # Where there is nothing to compare with is not where it is reached
    return None if off(r + (far - near) * 1e-6) == math.inf else r


def solve(f, a, b, args=()):
    """Find where a value changes its sign, which can also be a jump."""

    x, _ = alg.solve_illinois(a, b, f, args, atol=1e-10)
    return x if math.isfinite(x) else alg.lerp(a, b, 0.5)


def walk(f, level, start, heading, side, size):
    """
    Follow a contour until it is back at its start, or leaves the area, also giving which of the two it was.

    What is lower is on the left if the side is 1, and on the right if it is -1.
    """

    def off(a, x, y, step):
        return f(
            start[0] + (x + step * math.cos(a)) * size[0],
            start[1] + (y + step * math.sin(a)) * size[1]
        ) - level

    points = [start]
    x, y = 0.0, 0.0
    step, bend, gone = 0.03, 0.0, 0.0
    while len(points) < LIMIT:
        aim = heading + bend * 0.5
        found, corner = None, False
        if off(aim + AHEAD * side, x, y, step) < 0 <= off(aim - AHEAD * side, x, y, step):
            found = solve(off, aim - AHEAD * side, aim + AHEAD * side, (x, y, step))
        elif step <= SHORTEST:
            # There is a corner. Look all around, from where it came from, over what is higher, to what is lower. Where
            # there are jumps, it may take a larger step to get past the very tip.
            for far in (1, 4, 16, 64):
                angles = [heading + side * math.pi * (n / 36 - 1) for n in range(1, 72)]
                values = [off(a, x, y, step * far) for a in angles]
                n = next((n for n in range(1, 71) if values[n] < 0 <= values[n - 1]), 0)
                if n:
                    step *= far
                    corner = True
                    found = solve(off, angles[n - 1], angles[n], (x, y, step))
                    break
            else:
                return points, False
        if found is None or (abs(found - heading) > TURN and step > SHORTEST and not corner):
            step = max(step / 2, SHORTEST)
            bend = 0.0
            continue
        if off(found - side * 1e-5, x, y, step) == math.inf:
            # This is only the end of the area
            return points, False
        dx, dy = math.cos(found), math.sin(found)
        # The start is right ahead
        if gone > step * 2 and math.hypot(x, y) <= step and x * dx + y * dy < 0:
            return [*points, start], True
        bend = found - heading
        x, y, heading = x + step * dx, y + step * dy, found
        gone += step
        points.append([start[0] + x * size[0], start[1] + y * size[1]])
        if abs(bend) < TURN / 2:
            # It can turn out to be much larger than it seemed
            step = min(step * 1.5, LONGEST * max(1, math.hypot(x, y)))
        if not math.isfinite(f(*points[-1])):
            return points[:-1], False
    return points, False


def apart(point, lines, size):
    """Get how far a point is from lines."""

    best = math.inf
    for a, b in (pair for points in lines for pair in pairwise(points)):
        (ax, ay), (bx, by) = ([(v - p) / s for v, p, s in zip(end, point, size)] for end in (a, b))
        dx, dy = bx - ax, by - ay
        t = alg.clamp(-(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1), 0, 1)
        best = min(best, math.hypot(ax + dx * t, ay + dy * t))
    return best


def follow(f, level, start, size):
    """Get the contours that are around a position, which has to be lower than the level."""

    ways = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    found = [reach(f, level, start, way, size) for way in ways]
    if not any(found):
        return []
    # Walk as if it was as wide as it is tall
    most = max(r for r in found if r)
    wide, tall = (
        max([r for r in found[i::2] if r], default=most) * size[i] for i in range(2)
    )
    lines: list[Any] = []
    for (dx, dy), r in zip(ways, found):
        spot = [start[0] + dx * size[0] * (r or 0), start[1] + dy * size[1] * (r or 0)]
        if not r or apart(spot, lines, (wide, tall)) < 0.02:
            continue
        # Set off to where lower values are on the left, first finding out which way that is
        away = math.atan2(dy, dx) + math.pi / 2

        def off(a, spot=spot):
            tiny = SHORTEST
            return f(spot[0] + math.cos(a) * tiny * wide, spot[1] + math.sin(a) * tiny * tall) - level

        heading = solve(off, away - math.pi / 2, away + math.pi / 2)
        points, closed = walk(f, level, spot, heading, 1, (wide, tall))
        if not closed:
            back, _ = walk(f, level, spot, heading + math.pi, -1, (wide, tall))
            points = [*back[:0:-1], *points]
        lines.append(points)
    return lines


def clip(points, keep):
    """Leave out the parts of a line that shouldn't be there, ending the others right where those begin."""

    lines: list[Any] = []
    run: list[Any] = []
    for a, b in pairwise(points):
        inside, other = keep(*a), keep(*b)
        if inside:
            run = run or [a]
        if inside != other:
            low, high = (a, b) if inside else (b, a)
            for _ in range(30):
                middle = [(p + q) / 2 for p, q in zip(low, high)]
                low, high = (middle, high) if keep(*middle) else (low, middle)
            run.append(low)
            if inside:
                lines.append(run)
                run = []
        if other:
            run.append(b)
    if run:
        if lines and points[0] == points[-1] and keep(*points[0]):
            # It started in the middle
            lines[0] = [*run, *lines[0][1:]]
        else:
            lines.append(run)
    return lines
