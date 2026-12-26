"""
Chromaticity: where colors are when their lightness doesn't matter, which is what CIE diagrams show.

Everything here works with CIE 1931 xy, and is only turned into the coordinates of a diagram at the very end.
"""
import math
from functools import lru_cache
from itertools import pairwise, product
from typing import Any
from coloraide import algebra as alg
from coloraide import cat, util
from coloraide.cmfs import CIE_1931_2DEG
from coloraide.everything import ColorAll as Color
from coloraide.gamut import macadam_limits, pointer
from coloraide.spaces import Labish, RGBish

# The diagrams that the CIE made, by what they are called and what their axes are
STANDARD = {
    'xy-1931': ('CIE 1931', ['x', 'y']),
    'uv-1960': ('CIE 1960 UCS', ['u', 'v']),
    'uv-1976': ('CIE 1976 UCS', ["u'", "v'"])
}
# Any space with a lightness can be used in the same way: everything is placed as if it was as bright as white
CHARTS = [*STANDARD, *sorted(name for name, cs in Color.CS_MAP.items() if isinstance(cs, Labish))]
WHITES = cat.WHITES['2deg']
D65 = Color.CS_MAP['xyz-d65'].WHITE
LINEAR = {'srgb': 'srgb-linear', 'display-p3': 'display-p3-linear'}


def place(xy, chart, white):
    """Get where a chromaticity is in a diagram, there being no such place if there is no number for it."""

    try:
        if chart in STANDARD:
            return Color.convert_chromaticity('xy-1931', chart, xy)[:2]
        coords = Color.chromaticity(chart, xy, 'xy-1931', white=white).coords(nans=False)
        return [coords[i] for i in Color.CS_MAP[chart].indexes()[1:]]
    except (ValueError, ArithmeticError):
        return [math.nan] * 2


# ---- Color ----


@lru_cache(maxsize=32)
def light(white, display):
    """Get the matrix that turns XYZ into the light of a display, `white` being what looks white on it."""

    columns = [
        Color('xyz-d65', Color.chromatic_adaptation(white, D65, axis)).convert(LINEAR[display]).coords(nans=False)
        for axis in alg.eye(3)
    ]
    return alg.transpose(columns)


def aim(xy, chart, where):
    """
    Get the XYZ of a chromaticity at any brightness.

    In the diagrams of the CIE, this changes in proportion to the coordinates, so if it is known at the corners of a
    shape, whatever is in between is exact as well.
    """

    if chart == 'uv-1960':
        u, v = where
        return [3 * u, 2 * v, 4 - u - 10 * v]
    if chart == 'uv-1976':
        u, v = where
        return [9 * u, 4 * v, 12 - 3 * u - 20 * v]
    x, y = xy
    return [x, y, 1 - x - y]


def shade(xy, white, display):
    """Get the color to show for a chromaticity, being as bright as it can be."""

    c = Color.chromaticity(
        display, xy, 'xy-1931', white=white,
        scale=True, scale_space=LINEAR[display], clip_negative=True, max_saturation=True
    )
    return [alg.clamp(v, 0.0, 1.0) for v in c.coords(nans=False)]


# ---- Shapes ----


def split(start, stop, strays, depth):
    """Get where to split up a line, from the start up to but not including the end, so that no part of it strays."""

    middle = (start + stop) / 2
    if not depth or not strays(start, middle, stop):
        return [start]
    return [*split(start, middle, strays, depth - 1), *split(middle, stop, strays, depth - 1)]


def bend(points, center, chart, white):
    """
    Add points to an outline, and find how far apart rings should be, for a diagram in which straight lines are curves.

    Some spaces stretch a few colors enormously, so points are added wherever connecting them is off by too much.
    """

    known = [p for p in (place(xy, chart, white) for xy in points) if all(map(math.isfinite, p))]
    if not known:
        return points, [0, 1]
    limit = max(max(values) - min(values) for values in zip(*known)) * 0.0005

    def strays(a, b):
        def test(*parts):
            start, middle, stop = (place([alg.lerp(p, q, t) for p, q in zip(a, b)], chart, white) for t in parts)
            return math.dist(middle, [(p + q) / 2 for p, q in zip(start, stop)]) > limit
        return test

    result: list[Any] = []
    for a, b in pairwise([*points, points[0]]):
        count = max(1, math.ceil(math.dist(a, b) / 0.02))
        for n in range(count):
            parts = split(n / count, (n + 1) / count, strays(a, b), 6)
            result.extend([alg.lerp(p, q, t) for p, q in zip(a, b)] for t in parts)

    # All directions have the same rings, a few directions are enough to tell where those are needed
    tests = [strays(center, p) for p in result[::max(1, len(result) // 48)]]
    parts = []
    for n in range(8):
        parts.extend(split(n / 8, (n + 1) / 8, lambda *t: any(test(*t) for test in tests), 5))
    return result, [*parts, 1]


def shape(points, center, chart, white, display):
    """
    Get the outline of a closed shape, and rings of points that fill it in.

    A point is a position and the light that is there. Every direction from the center has to cross the outline once.
    """

    matrix = light(white, display)

    def vertex(xy):
        where = place(xy, chart, white)
        return [round(v, 7) for v in [*where, *alg.matmul(matrix, aim(xy, chart, where))]]

    parts = [0, 1]
    if chart not in STANDARD:
        # Straight lines are only straight in the diagrams of the CIE
        points, parts = bend(points, center, chart, white)
    spokes = []
    for p in points:
        spoke = [vertex([alg.lerp(a, b, t) for a, b in zip(center, p)]) for t in parts]
        if all(math.isfinite(v) for corner in spoke for v in corner):
            spokes.append(spoke)
    if len(spokes) < 3:
        raise ValueError(f'This cannot be shown in {chart}')
    return {'outline': [s[-1][:2] for s in spokes], 'rings': [list(ring) for ring in zip(*spokes)]}


@lru_cache(maxsize=32)
def locus(chart, white, display):
    """Get everything that can be seen, and where the wavelengths are."""

    waves = range(CIE_1931_2DEG.start, CIE_1931_2DEG.end + 1)
    points = [CIE_1931_2DEG.xy(w)[:2] for w in waves]
    return {
        **shape(points, D65, chart, white, display),
        'waves': [[w, *where] for w, where in ((w, place(p, chart, white)) for w, p in zip(waves, points))
                  if all(math.isfinite(v) for v in where)]
    }


@lru_cache(maxsize=1)
def edge():
    """Get the outline of all that can be seen."""

    return [CIE_1931_2DEG.xy(w)[:2] for w in range(CIE_1931_2DEG.start, CIE_1931_2DEG.end + 1)]


def visible(x, y):
    """Check whether a chromaticity can be seen."""

    points = edge()
    result = False
    for (ax, ay), (bx, by) in zip(points, [points[-1], *points]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            result = not result
    return result


def hull(points):
    """Get the smallest shape without any dents that has all points inside."""

    def half(ordered):
        chain: list[Any] = []
        for p in ordered:
            while len(chain) > 1:
                (ax, ay), (bx, by) = chain[-2:]
                if (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax) > 1e-12:
                    break
                chain.pop()
            chain.append(p)
        return chain[:-1]

    ordered = sorted(map(tuple, points))
    return [list(p) for p in [*half(ordered), *half(ordered[::-1])]]


def surface(gamut, hue, lightness):
    """Get the most saturated color of a gamut that isn't made by adding light."""

    cs = Color.CS_MAP[gamut]
    if cs.is_polar():
        return Color(gamut, [hue, cs.channels[1].high, lightness * cs.channels[2].high])
    values = Color.CS_MAP['hsl'].to_base([hue, 1, lightness])
    return Color(gamut, [alg.lerp(c.low, c.high, v) for c, v in zip(cs.channels, values)])


def crossing(gamut, hue, target):
    """Find the most saturated color of a hue that has a luminance."""

    low, high = 0.0, 1.0
    rising = surface(gamut, hue, 1).Y() > surface(gamut, hue, 0).Y()
    for _ in range(24):
        middle = (low + high) / 2
        if (surface(gamut, hue, middle).Y() < target) == rising:
            low = middle
        else:
            high = middle
    return surface(gamut, hue, low)


@lru_cache(maxsize=128)
def boundary(gamut, lightness=None):
    """
    Get the outline of a gamut and a point inside of it, relative to the gamut's own white.

    With a CIE lightness, it is the outline of only the colors that are that light.
    """

    if lightness is not None and not 0 < lightness < 100:
        raise ValueError(f'Lightness should be between 0 and 100, not {lightness:g}')
    target = None if lightness is None else Color('lab-d65', [lightness, 0, 0]).Y()

    if gamut == 'pointer-gamut':
        return [p[:2] for p in pointer.pointer_gamut_boundary(lightness)], pointer.WHITE_POINT_SC
    if gamut == 'macadam-limits':
        return [p[:2] for p in macadam_limits.macadam_limits(target)], D65
    if gamut == 'visible-spectrum':
        # As this only is about what is visible, and not about surfaces, it is the same for any lightness
        return [CIE_1931_2DEG.xy(w)[:2] for w in range(CIE_1931_2DEG.start, CIE_1931_2DEG.end + 1)], D65

    cs = Color.CS_MAP[gamut]
    base = cs.linear() or gamut
    if not cs.linear() and not isinstance(cs, RGBish):
        if target is None:
            colors = [surface(gamut, h * 5, l / 24) for h in range(72) for l in range(1, 24)]
        else:
            return [crossing(gamut, h * 2, target).xy() for h in range(180)], cs.WHITE
    elif target is None:
        colors = [Color(base, corner) for corner in alg.eye(3)]
    else:
        # Light simply adds up, so along an edge of the cube, luminance changes evenly
        colors = []
        for a, b in product(product((0, 1), repeat=3), repeat=2):
            if sum(b) - sum(a) == 1 and math.dist(a, b) == 1:
                start, end = Color(base, a).Y(), Color(base, b).Y()
                # Some primaries that aren't real have no luminance at all
                t = (target - start) / (end - start) if end != start else -1
                if 0 <= t <= 1:
                    colors.append(Color(base, [alg.lerp(p, q, t) for p, q in zip(a, b)]))
    # Black has no chromaticity. Luminance can't tell, as primaries that aren't real can have none, or even less.
    points = hull([c.xy() for c in colors if abs(sum(c.convert('xyz-d65').coords(nans=False))) > 1e-6])
    if len(points) < 3:
        raise ValueError(f'There is not enough of {gamut} to outline')
    return points, [sum(v) / len(points) for v in zip(*points)]


@lru_cache(maxsize=64)
def region(gamut, lightness, chart, white, display):
    """Get the shape of a gamut."""

    points, center = boundary(gamut, lightness)
    return shape(points, center, chart, white, display)


# ---- Looking something up ----


def describe(values, white, display):
    """Describe the chromaticity that has some light."""

    xyz = alg.solve(light(white, display), values)
    total = sum(xyz)
    xy = [xyz[0] / total, xyz[1] / total]
    text = ['xy {:.4f} {:.4f}'.format(*xy), "u'v' {:.4f} {:.4f}".format(*util.xy_to_uv(xy))]
    c = Color.chromaticity('xyz-d65', xy, 'xy-1931')
    # Without a point that is white, there is no direction
    wave = c.wavelength()[0]
    if math.isfinite(wave):
        text.append(f'{wave:.0f} nm' if wave > 0 else f'opposite of {-wave:.0f} nm')
    temperature, duv = c.cct()
    if abs(duv) <= 0.05 and 1000 <= temperature <= 100000:
        text.append(f'{temperature:.0f} K, Duv {duv:.4f}')
    return '\n'.join(text)
