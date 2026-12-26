"""Filters, such as those that show what someone with a color vision deficiency sees, all of which ColorAide does."""
import json
from functools import lru_cache
from typing import Any
from coloraide import algebra as alg
from coloraide.everything import ColorAll as Color

VISION = ['protan', 'deutan', 'tritan']
# There is nothing to see behind a color, so making it transparent has no meaning
NAMES = [*VISION, *sorted(name for name in Color.FILTER_MAP if name not in (*VISION, 'opacity'))]
# How many steps a table has for red, green, and blue
STEPS = 33


def look(rgb, space, wanted):
    """Get what a color of a display looks like once it is filtered, which is also limited to the display."""

    if not wanted or not wanted['name']:
        return rgb
    c = Color(space, rgb).filter(wanted['name'], wanted['amount'], out_space=space, **wanted['options'])
    return [alg.clamp(v, 0.0, 1.0) for v in c.coords(nans=False)]


@lru_cache(maxsize=8)
def fill(space, wanted):
    """Fill a table."""

    wanted = json.loads(wanted)
    ends = [i / (STEPS - 1) for i in range(STEPS)]
    values: list[Any] = []
    for b in ends:
        for g in ends:
            for r in ends:
                c = Color(space, [r, g, b])
                c = c.filter(wanted['name'], wanted['amount'], out_space=space, **wanted['options'])
                values.extend(round(v, 6) for v in c.coords(nans=False))
    return values


def table(space, wanted):
    """
    Get what happens to light, for where every pixel has a color of its own.

    Filters mostly multiply light, for which a table is exact no matter what is between its steps.
    """

    return {'steps': STEPS, 'values': fill(space, json.dumps(wanted, sort_keys=True))} if wanted['name'] else None
