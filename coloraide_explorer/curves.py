"""Curves: what a channel does along an interpolation, and how much light a color reflects at every wavelength."""
import math
import re
from typing import Any
from coloraide import algebra as alg
from coloraide import easing, interpolate
from coloraide.interpolate import spectral
from .color import Color

# The wavelengths that ColorAide has reflectance for
START, STEP = 380, 10
END = START + STEP * (spectral.SIZE - 1)
# How many points to draw for each of those
FINE = 10
WAVES = [START + STEP * i / FINE for i in range((spectral.SIZE - 1) * FINE + 1)]

# Easings that have a name, as CSS calls them
EASINGS = {
    'linear': easing.linear,
    'ease': easing.ease,
    'ease-in': easing.ease_in,
    'ease-out': easing.ease_out,
    'ease-in-out': easing.ease_in_out
}
CALL = re.compile(r'(cubic-bezier|hint)\(([^()]*)\)')


# ---- Easing ----


def ease(text):
    """Get an easing function from its name, or from how it is made."""

    name = text.strip().lower().replace('_', '-')
    if name in EASINGS:
        return EASINGS[name]
    found = CALL.fullmatch(name)
    try:
        values = [float(v) for v in found[2].split(',')] if found else []
    except ValueError:
        values = []
    if not found or len(values) != (1 if found[1] == 'hint' else 4) or not all(map(math.isfinite, values)):
        raise ValueError(
            f"'{text}' is not an easing, only: {', '.join(EASINGS)}, cubic-bezier(x1, y1, x2, y2), and hint(middle)"
        )
    return interpolate.hint(*values) if found[1] == 'hint' else easing.cubic_bezier(*values)


def handles(function):
    """Get the points that a curve is pulled toward, if it has any."""

    known = getattr(function, 'keywords', None) or {}
    return [list(known[k]) for k in ('p1', 'p2')] if 'p1' in known else []


# ---- Reflectance ----


def smooth(curve):
    """Draw a smooth line through a curve that goes through every value, and never past them."""

    through = alg.interpolate([[v] for v in curve], method='monotone')
    return [v[0] for v in through.steps(len(WAVES))]


def light(color):
    """Get the light of an opaque color."""

    return color.convert('xyz-d65').coords(nans=False)


def reflectance(color):
    """Get the curve of a color, just as spectral mixing does."""

    return spectral.single_constant_xyz_to_reflectance(light(color))[0]


def parts(color):
    """Get how much each of the curves for red, green, and blue adds to that of a color."""

    amounts = spectral.xyz_to_concentration(light(color))
    return [[amount * v for v in curve] for amount, curve in zip(amounts, spectral.REFLECTANCE)]


def blend(a, b, t):
    """Get the curve of a mix of two colors, and the color that it is."""

    first, second = light(a), light(b)
    c1, c2 = spectral.calculate_mixing_concentration(t, first[1], second[1])
    curve = [
        spectral.km_to_r(spectral.km_to_ks(r1) * c1 + spectral.km_to_ks(r2) * c2)
        for r1, r2 in zip(reflectance(a), reflectance(b))
    ]
    return curve, Color('xyz-d65', spectral.spectral_mix(first, second, t))


# ---- Channels ----


class Path:
    """An interpolation, the first color being at 0 and the last at 1."""

    def __init__(self, colors, options):
        """Initialize."""

        options = dict(options)
        if options.get('domain'):
            # The same as when getting steps
            options['domain'] = interpolate.normalize_domain(options['domain'])
        self.domain = options.get('domain')
        padding = options.get('padding') or 0
        padding = padding if isinstance(padding, list) else [padding]
        self.padding = padding[0], 1 - padding[-1]
        self.at = Color.interpolate(colors, **options)

    def progress(self, t):
        """Get how far along the colors a position is."""

        if self.domain:
            t = self.at.handle_domain(t)
        return alg.lerp(*self.padding, t)

    def stops(self, start=0.0, end=1.0):
        """Get the position of every color, nothing for those that are not reached."""

        found: list[Any] = []
        for stop in self.at.stops.values():
            low, high = start, end
            if not self.progress(low) - 1e-9 <= stop <= self.progress(high) + 1e-9:
                found.append(None)
                continue
            for _ in range(50):
                middle = (low + high) / 2
                low, high = (middle, high) if self.progress(middle) < stop else (low, middle)
            found.append(high)
        return found


def shifts(colors, others, space):
    """Get how much every channel changes from one list of colors to the other, hues going the shorter way."""

    cs: Any = Color.CS_MAP[space]
    hue = cs.hue_index() if cs.is_polar() else None
    rows = []
    for a, b in zip(colors, others):
        row = [q - p for p, q in zip(a.convert(space)[:-1], b.convert(space)[:-1])]
        if hue is not None and not math.isnan(row[hue]):
            turn = cs.channels[hue].high
            row[hue] -= round(row[hue] / turn) * turn
        rows.append([None if math.isnan(v) else v for v in row])
    return [list(values) for values in zip(*rows)]


def channels(colors, space):
    """
    Get the values of every channel, and of alpha.

    Hues are kept from jumping from one end to the other, unless they already are what was interpolated. Undefined
    channels have no value.
    """

    cs: Any = Color.CS_MAP[space]
    hue = cs.hue_index() if cs.is_polar() else None
    rows = []
    last = None
    for color in colors:
        same = color.space() == space
        row = [*(color if same else color.convert(space))]
        if hue is not None and not same and not math.isnan(row[hue]):
            turn = cs.channels[hue].high
            if last is not None:
                row[hue] -= round((row[hue] - last) / turn) * turn
            last = row[hue]
        rows.append([None if math.isnan(v) else v for v in row])
    return [list(values) for values in zip(*rows)]
