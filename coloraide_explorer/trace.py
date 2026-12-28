"""
Watch ray tracing as it maps a color.

Nothing is simulated here. ColorAide does the mapping, and the functions that it calls along the way are noted, so what
is shown is what happened, even when the algorithm changes.

Those functions are not something that ColorAide promises to keep. If they are not what they used to be, colors are
still mapped, there is just nothing to show about how.
"""
import threading
from functools import wraps
from typing import Any
from coloraide import algebra as alg
from coloraide.gamut import fit_raytrace
from .color import Color

# How many points to draw curves with
COUNT = 48
# Every thread that is watching has a list of what it saw
WATCHING = threading.local()
# Functions that ColorAide doesn't have anymore, without which there is no telling what happens
MISSING: list[str] = []


class Run:
    """All the rays that were cast to map one color."""

    def __init__(self, color, rspace, cs, pspace, coerced):
        """Initialize."""

        self.color = color.clone()
        self.rspace = rspace
        self.cs = cs
        self.pspace = pspace
        self.coerced = coerced
        # The lightness that chroma reduction ends at, if not that of the color
        self.light = None
        # Where each ray starts, what it is aimed at, and what it hits
        self.rays = []
        self.solved = None

    def at(self, coords):
        """Get the color at a position in the box that rays are cast in."""

        return Color(self.rspace, self.cs.to_base(list(coords)) if self.coerced else list(coords))

    def ray(self, start, aim, hit):
        """Get a ray, which is only straight in the box, up to whatever is further away."""

        def length(p):
            return sum((a - b) ** 2 for a, b in zip(p, start))

        end = max(aim, hit or aim, key=length)
        return [self.at([alg.lerp(a, b, i / COUNT) for a, b in zip(start, end)]) for i in range(COUNT + 1)]

    def between(self, a, b):
        """Get a line that is straight in the perceptual space."""

        a, b = (c.convert(self.pspace, norm=False) for c in (a, b))
        cs: Any = Color.CS_MAP[self.pspace]
        first, last = a.coords(nans=False), b.coords(nans=False)
        if cs.is_polar():
            # The shortest way around
            hue = cs.hue_index()
            turn = cs.channels[hue].high
            last[hue] -= round((last[hue] - first[hue]) / turn) * turn
        return [Color(self.pspace, [alg.lerp(x, y, i / COUNT) for x, y in zip(first, last)]) for i in range(COUNT + 1)]

    def path(self):
        """Get the path that chroma should be reduced along, all the way until there is none left."""

        start = self.color.convert(self.pspace, norm=False)
        end = Color(self.pspace, start.coords(nans=False))
        cs = Color.CS_MAP[self.pspace]
        light, *others = cs.indexes()
        for i in others[:1] if cs.is_polar() else others:
            end[i] = 0.0
        if self.light is not None:
            end[light] = self.light
        return self.between(start, end)


def watch(name, note):
    """Have a function that ray tracing uses tell what it was given, and what it came up with."""

    function = getattr(fit_raytrace, name, None)
    if function is None:
        MISSING.append(name)
        return

    @wraps(function)
    def wrapper(*args, **kwargs):
        runs = getattr(WATCHING, 'runs', None)
        if runs is None:
            return function(*args, **kwargs)
        return note(runs, function, *args, **kwargs)

    setattr(fit_raytrace, name, wrapper)


def note_fast(runs, function, color, cs, pspace, *args, **kwargs):
    """Note that a color is about to be mapped with a linear RGB space and Oklab."""

    runs.append(Run(color, cs.NAME, cs, pspace, False))
    return function(color, cs, pspace, *args, **kwargs)


def note_generic(runs, function, color, rspace, cs, pspace, gamut, adaptive, rays, mn, mx, coerced, **kwargs):
    """Note that a color is about to be mapped with any other spaces."""

    runs.append(Run(color, rspace, cs, pspace, coerced))
    return function(color, rspace, cs, pspace, gamut, adaptive, rays, mn, mx, coerced, **kwargs)


def note_light(runs, function, *args, **kwargs):
    """Note the lightness that is aimed for."""

    light = function(*args, **kwargs)
    if runs:
        runs[-1].light = light
    return light


def note_ray(runs, function, start, end, *args, **kwargs):
    """Note a ray."""

    hit = function(start, end, *args, **kwargs)
    if runs:
        runs[-1].rays.append((list(start), list(end), list(hit)))
    return hit


def note_solved(runs, function, *args, **kwargs):
    """Note that rays did not get there, so that it was solved instead."""

    found = function(*args, **kwargs)
    if runs:
        runs[-1].solved = list(found)
    return found


watch('css_fast_path', note_fast)
watch('generic_path', note_generic)
watch('adaptive_lightness', note_light)
watch('raytrace_box', note_ray)
watch('solve_path', note_solved)


def fit(color, gamut, **options):
    """
    Map a color, returning it together with how it went.

    That is an empty list if no rays were cast, and `None` if there is no telling.
    """

    if not MISSING:
        WATCHING.runs = []
        try:
            mapped = color.clone().fit(gamut, **options)
            return mapped, [r for r in WATCHING.runs if r.rays]
        except Exception:
            # Either there is something wrong with the options, which shows again below, or with watching
            pass
        finally:
            WATCHING.runs = None
    return color.clone().fit(gamut, **options), None
