"""Tell how ray tracing maps a color, which ColorAide keeps track of when it is asked to."""
from typing import Any
from coloraide import algebra as alg
from coloraide.gamut import coerce_to_rgb
from coloraide.gamut.fit_raytrace import RayTrace
from .color import Color

# How many points to draw curves with
COUNT = 48


class Run:
    """All the rays that were cast to map a color."""

    def __init__(self, color, entry):
        """Initialize with the color, and what ColorAide has to tell about it."""

        self.color = color.clone()
        self.rspace = entry['space']
        self.pspace = entry['pspace']
        # Spaces that aren't RGB can be treated as if they were, and then that is what positions are in
        self.cs: Any = coerce_to_rgb(Color.CS_MAP[self.rspace]) if entry['coerced'] else None
        # The lightness that chroma reduction ends at
        self.light = entry['lightness']
        # Where each ray starts, what it is aimed at, and what it hits
        self.rays = entry['rays']
        self.solved = entry['solved']

    def at(self, coords):
        """Get the color at a position in the box that rays are cast in."""

        return Color(self.rspace, self.cs.to_base(list(coords)) if self.cs else list(coords))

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
        end[light] = self.light
        return self.between(start, end)


def fit(color, gamut, method, **options):
    """Map a color, returning it together with how it went, which is an empty list if no rays were cast."""

    entries: list[dict[str, Any]] = []
    if isinstance(Color.FIT_MAP.get(method), RayTrace):
        # Others may not accept what they don't know
        options['trace'] = entries
    mapped = color.clone().fit(gamut, method=method, **options)
    return mapped, [Run(color, entry) for entry in entries if entry['rays']]
