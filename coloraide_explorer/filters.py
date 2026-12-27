"""Filters, such as those that show what someone with a color vision deficiency sees, all of which ColorAide does."""
import json
from functools import lru_cache
from typing import Any
from coloraide import algebra as alg
from .color import Color

VISION = ['protan', 'deutan', 'tritan']
# There is nothing to see behind a color, so making it transparent has no meaning
NAMES = [*VISION, *sorted(name for name in Color.FILTER_MAP if name not in (*VISION, 'opacity'))]
# How many steps a table has for red, green, and blue
STEPS = 33


def chain(wanted):
    """Get all the filters that do something, as there can be none, one, or a list of them."""

    return [f for f in (wanted if isinstance(wanted, list) else [wanted]) if f and f['name']]


def apply(rgb, space, wanted):
    """Apply one filter."""

    return Color(space, rgb).filter(wanted['name'], wanted['amount'], out_space=space, **wanted['options']).coords(
        nans=False
    )


def limit(rgb):
    """Limit a color to what a display can show."""

    return [alg.clamp(v, 0.0, 1.0) for v in rgb]


def look(rgb, space, wanted):
    """
    Get what a color of a display looks like once it is filtered, which is also limited to the display.

    If there are several filters, that goes for each of them, as something has to be shown to be seen.
    """

    for f in chain(wanted):
        rgb = limit(apply(rgb, space, f))
    return rgb


@lru_cache(maxsize=8)
def fill(space, wanted):
    """Fill a table."""

    wanted = json.loads(wanted)
    ends = [i / (STEPS - 1) for i in range(STEPS)]
    values: list[Any] = []
    for b in ends:
        for g in ends:
            for r in ends:
                rgb = apply([r, g, b], space, wanted[0])
                for f in wanted[1:]:
                    rgb = apply(limit(rgb), space, f)
                values.extend(round(v, 6) for v in rgb)
    return values


def table(space, wanted):
    """
    Get what happens to light, for where every pixel has a color of its own.

    Filters mostly multiply light, for which a table is exact no matter what is between its steps. With several, it is
    only close where one of them went past what the display can show.
    """

    wanted = chain(wanted)
    return {'steps': STEPS, 'values': fill(space, json.dumps(wanted, sort_keys=True))} if wanted else None
