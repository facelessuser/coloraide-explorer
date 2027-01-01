"""
Everything that a scene can contain, and what it can be.

Layers are described by `Layer`, and all of them are in `LAYERS` once `layers` was imported.
"""
import math
from typing import Any
from coloraide import harmonies
from coloraide.spaces import HSLish, HSVish, HWBish, Labish, LChish, Luminant, Prism
from coloraide.spaces.prismatic import Prismatic
from .color import Color
from . import chromaticity, curves, filters

# Number of cells around, outward, and upward. Hues are a multiple of 6 and lightness is even to land on RGB corners.
DETAIL = {'draft': (72, 12, 40), 'normal': (144, 16, 80), 'fine': (240, 24, 120)}

# Every field is a kind, a default, and, if it has them, the name of its choices.
SCENE: dict[str, Any] = {
    'title': ('text', ''),
    'view': ('choice', '3d', 'views'),
    'space': ('choice', 'oklch', 'spaces'),
    'theme': ('choice', 'dark', 'themes'),
    'background': ('color', ''),
    'display': ('choice', 'srgb', 'displays'),
    'fit': ('choice', 'raytrace', 'methods'),
    'fit-options': ('options', {}),
    'detail': ('choice', 'normal', 'details'),
    'projection': ('choice', 'perspective', 'projections'),
    'proportions': ('choice', 'cube', 'proportions'),
    'shading': ('bool', True),
    'walls': ('bool', True),
    'xray': ('bool', True),
    'legend': ('choice', 'inside', 'legends'),
    'thickness': ('times', 1),
    'casing': ('bool', False),
    'size': ('size', [800, 800]),
    'scale': ('number', 1),
}
CAMERA = {
    'azimuth': ('number', 35),
    'elevation': ('number', 25),
    'roll': ('number', 0),
    'distance': ('number', 5.6),
    'focus': ('color', ''),
    # How far away from there the camera looks, along every axis, in the same unit as the distance
    'offset': ('numbers', [])
}
CUT = {
    'channel': ('text', ''),
    'at': ('number?', None),
    'through': ('color', ''),
    # What is left in 3D, instead of only one side of a single cut
    'range': ('span', None),
    'flip': ('bool', False),
    # Whether slices and volumes are cut as well
    'all': ('bool', False)
}
# How the cut is laid out when it is all there is to see
PLANE = {
    'polar': ('bool', True),
    'opposite': ('bool', False),
    'even': ('bool', False),
    # Whether layers don't cover what the rings of a color wheel stand for
    'axis-on-top': ('bool', False),
    # The channel that is held as well, and its value, if there are four that don't depend on each other
    'fixed': ('options', {}),
    'x': ('range', None),
    'y': ('range', None),
    # Whether those ranges fill the plot, even if both axes would then no longer have the same scale
    'stretch': ('bool', False)
}
# How a CIE diagram looks, `white` being what looks white in it
DIAGRAM = {
    'chromaticity': ('choice', 'xy-1931', 'chromaticities'),
    'white': ('choice', 'D65', 'whites'),
    'fill': ('bool', True),
    'opacity': ('unit?', None),
    'border': ('bool', True),
    'wavelengths': ('bool', True)
}
# What every layer has, the title being what it is called in the window, and in legends
COMMON: dict[str, Any] = {'visible': ('bool', True), 'title': ('text', '')}
# What everything is looked at through
FILTER: dict[str, Any] = {'name': ('choice', '', 'filters'), 'amount': ('number?', None), 'options': ('options', {})}
# How there is to tone map, which older versions of ColorAide can't do
TONES = sorted(getattr(Color, 'TONEMAP_MAP', {}))
# What the views are called, and what those that are charts need
TITLES = {
    '3d': '3D', '2d': '2D', 'cie': 'a CIE diagram', 'channels': 'a channel chart', 'reflectance': 'a reflectance chart',
    'easing': 'an easing chart', 'mapping': 'a gamut mapping chart', 'contrast': 'a contrast chart'
}
CHARTS = {
    'channels': 'interpolate', 'reflectance': 'reflectance', 'easing': 'easing', 'mapping': 'gamut-sweep',
    'contrast': 'contrast'
}
if TONES:
    TITLES.update({'tone-curve': 'a tone curve chart', 'tone-mapping': 'a tone mapping chart'})
    CHARTS.update({'tone-curve': 'tone-curve', 'tone-mapping': 'tone-sweep'})
# Where colors are shown by where they are, which charts don't do
SOLID = ['3d', '2d', 'cie']
# Views that are the same in any color space
SPACELESS = ['cie', 'reflectance', 'easing', 'contrast', *(['tone-curve'] if TONES else [])]


class SceneError(ValueError):
    """Something in a scene does not make sense."""


# ---- Layers ----


class Layer:
    """
    Everything there is to know about a kind of layer.

    This is all that the rest of the code goes by, here as well as in the window, so nothing has to know a layer by name
    just because of what it has in common with others.
    """

    # Where lines have borders, unless a layer says otherwise. In 3D, there is no need for one.
    BORDERED = ['2d', 'cie']

    def __init__(
        self, plot, views, fields=None, *, only=None, lines=True, points=False, solid=False, surfaces=None,
        contours=False, fills=False, follows=False, through=None
    ):
        """
        Initialize.

        - `plot`: a function that is given a layer and the scene, and gets everything that is drawn.
        - `views`: where it is shown.
        - `fields`: what can be set. What layers have in common is added to it.
        - `only`: fields that are not in all of these views, and which ones they are in.
        - `lines`: whether it has lines, which can be thicker, and have a border and a color.
        - `points`: whether it has points, which have an edge that can be given a color.
        - `solid`: whether it is, or is cut out of, the solid that its fields `gamut` and `within` describe.
        - `surfaces`: a function that is given a layer and the scene, and gets what is needed to sample its surfaces.
        - `contours`: whether it has lines that need a color to tell them apart from those of other layers.
        - `fills`: whether it fills a slice, no matter what else is on it, and so follows it as well.
        - `follows`: whether what is drawn depends on where the slice is.
        - `through`: a function that is given a layer, and gets the colors that a slice goes through by default.
        """

        self.plot = plot
        self.views = views
        self.fields: dict[str, Any] = {**(fields or {})}
        self.only: dict[str, Any] = {}
        self.solid = solid
        self.surfaces = surfaces
        self.contours = contours
        self.fills = fills
        self.follows = follows or fills
        self.through = through

        drawn = [v for v in views if v not in CHARTS]
        if lines:
            self.fields['thickness'] = ('times', 1)
            if views != ['3d']:
                self.fields['casing'] = ('bool', False)
                self.only['casing'] = self.BORDERED
            # What charts draw has colors of its own, and so has what is given a `color`
            if drawn and self.fields.get('color', ('',))[0] != 'shade':
                self.fields['stroke'] = ('shade', '')
        if points:
            self.fields['edge'] = ('shade', '')
        if len(drawn) < len(views):
            self.only.update((name, drawn) for name in ('stroke', 'edge') if name in self.fields)
        self.only.update(only or {})

        unknown = [*(n for n in self.only if n not in self.fields), *(v for v in views if v not in TITLES)]
        if unknown:
            raise ValueError(f"There is no '{unknown[0]}'")


# ---- What color spaces look like ----


def layout(name):
    """Describe how a color space is arranged: which channels are x, y, and z, or hue, radius, and z."""

    known = Color.CS_MAP[name]
    cs: Any = known
    if len(cs.CHANNELS) == 4:
        # There is no way to show all of it, but there are slices, which are arranged by what they hold. See `laid`.
        names = [str(c) for c in cs.channels[:-1]]
        return {
            # Either one channel is what the others leave of 1, or they have nothing to do with each other
            'flat': 'sum' if isinstance(known, Prismatic) else 'free',
            'kind': 'rect', 'order': [*range(4)], 'names': names, 'turn': 360, 'cuts': {},
            'slices': dict.fromkeys(names if isinstance(known, Prismatic) else reversed(names), 2), 'shell': False,
            'limits': {n: [c.low, c.high] for n, c in zip(names, cs.channels)}
        }
    if isinstance(known, LChish):
        light, radius, hue = cs.indexes()
        kind, order = 'polar', [hue, radius, light]
    elif isinstance(known, (HSLish, HSVish, HWBish)):
        kind, order = 'polar', cs.indexes()
    elif cs.is_polar():
        hue, radius = cs.hue_index(), cs.radial_index()
        kind, order = 'polar', [hue, radius, 3 - hue - radius]
    elif isinstance(known, Labish):
        light, a, b = cs.indexes()
        kind, order = 'lab', [a, b, light]
    else:
        kind, order = 'rect', [0, 1, 2]

    names = [str(cs.channels[i]) for i in order]
    turn = cs.channels[order[0]].high if kind == 'polar' else 360

    # The ways that it can be cut open. A cut through hue (axis -1) stands upright and includes the opposite hue. One
    # through chroma, which has no axis either (3), is a tube.
    if kind == 'polar':
        cuts = {names[2]: 2, names[0]: -1, names[1]: 3}
    else:
        cuts = {names[2]: 2, names[0]: 0, names[1]: 1}
        if kind == 'lab':
            cuts.update({'hue': -1, 'chroma': 3})

    # All colors that are as colorful form a tube, which can only be shown by unrolling it
    slices = {**cuts, names[1]: 1} if kind == 'polar' else {k: v for k, v in cuts.items() if v != 3}

    return {
        'kind': kind,
        'order': order,
        'names': names,
        'turn': turn,
        'cuts': cuts,
        'slices': slices,
        # The achromatic colors of HWB are its shell, not its axis
        'shell': isinstance(known, HWBish)
    }


SPACES = {name: layout(name) for name, cs in sorted(Color.CS_MAP.items()) if len(cs.CHANNELS) in (3, 4)}

CHOICES = {
    'views': [*TITLES],
    'spaces': [*SPACES],
    'solid-spaces': [n for n, lay in SPACES.items() if 'flat' not in lay],
    'any-space': sorted(Color.CS_MAP),
    'gamuts': [
        *(
            name for name in SPACES
            if name == 'hpluv' or
            (isinstance(Color.CS_MAP[name], Prism) and not isinstance(Color.CS_MAP[name], Luminant))
        ),
        *sorted(Color.GAMUT_MAP)
    ],
    'methods': ['clip', *sorted(Color.FIT_MAP)],
    'differences': sorted(Color.DE_MAP),
    'contrasts': sorted(Color.CONTRAST_MAP),
    'tones': TONES,
    'applies': ['max', 'luminance', 'channels'],
    'interpolations': sorted(Color.INTERPOLATE_MAP),
    'hues': ['shorter', 'longer', 'increasing', 'decreasing', 'specified'],
    'harmonies': [*harmonies.SUPPORTED],
    'themes': ['light', 'dark'],
    'displays': ['srgb', 'display-p3'],
    'details': [*DETAIL],
    'projections': ['perspective', 'orthographic'],
    'proportions': ['fit', 'cube', 'true'],
    'legends': ['inside', 'above', 'side', 'none'],
    'styles': ['solid', 'wire', 'cloud'],
    'chromaticities': chromaticity.CHARTS,
    'filters': ['', *filters.NAMES],
    'whites': [*chromaticity.WHITES],
    'own-white': ['', *chromaticity.WHITES],
    'temperatures': [*Color.CCT_MAP],
}
CHOICES['easings'] = [*curves.EASINGS, 'cubic-bezier(0.68, -0.6, 0.32, 1.6)', 'hint(0.25)']
CHOICES['limits'] = ['', *CHOICES['gamuts']]


# ---- Checking fields ----


def is_number(value):
    """Check for a usable number."""

    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


KINDS = {
    'text': (lambda v: isinstance(v, str), 'text'),
    # Whether it is one that is known is only checked where it is used, as it can also be empty
    'color': (lambda v: isinstance(v, str), 'a color'),
    # What things are drawn in, which isn't what is being looked at, and may have to differ to stand out
    'shade': (
        lambda v: isinstance(v, str) or (
            isinstance(v, dict) and all(k in CHOICES['themes'] and isinstance(c, str) for k, c in v.items())
        ),
        'a color, or an object with a color for `dark` and `light`'
    ),
    'easing': (lambda v: isinstance(v, str), 'the name of an easing'),
    'bool': (lambda v: isinstance(v, bool), 'true or false'),
    'number': (is_number, 'a number'),
    'count': (lambda v: is_number(v) and v == int(v) and 0 <= v <= 100, 'a whole number from 0 to 100'),
    'times': (lambda v: is_number(v) and 0.25 <= v <= 10, 'a number from 0.25 to 10'),
    'number?': (lambda v: v is None or is_number(v), 'a number or null'),
    'steps?': (
        lambda v: v is None or (is_number(v) and v == int(v) and 6 <= v <= 100), 'a whole number from 6 to 100, or null'
    ),
    'range': (
        lambda v: v is None or (isinstance(v, list) and len(v) == 2 and all(is_number(n) for n in v) and v[0] < v[1]),
        'null, or a list with the lowest and the highest value'
    ),
    # Hues can go past where they start over, so only what they are used for knows which way is up
    'span': (
        lambda v: v is None or (isinstance(v, list) and len(v) == 2 and all(is_number(n) for n in v) and v[0] != v[1]),
        'null, or a list with two different values'
    ),
    'unit': (lambda v: is_number(v) and 0 <= v <= 1, 'a number from 0 to 1'),
    'unit?': (lambda v: v is None or (is_number(v) and 0 <= v <= 1), 'a number from 0 to 1, or null'),
    'weights': (
        lambda v: isinstance(v, list) and all(is_number(n) and n >= 0 for n in v),
        'a list of numbers that are 0 or more'
    ),
    'numbers': (lambda v: isinstance(v, list) and all(is_number(n) for n in v), 'a list of numbers'),
    'colors': (lambda v: isinstance(v, list) and all(isinstance(c, str) for c in v), 'a list of colors'),
    'options': (lambda v: isinstance(v, dict), 'an object'),
    'size': (
        lambda v: isinstance(v, list) and len(v) == 2 and all(is_number(n) and n >= 1 and n == int(n) for n in v),
        'a width and height in pixels'
    ),
}


def check(where, given, fields, others=()):
    """Check a part of the scene, filling in whatever was left out."""

    if not isinstance(given, dict):
        raise SceneError(f"{where} should be an object")
    unknown = [k for k in given if k not in fields]
    if unknown:
        raise SceneError(f"{where} does not have '{unknown[0]}', only: {', '.join([*fields, *others])}")

    result = {}
    for name, (kind, default, *choices) in fields.items():
        value = given.get(name, default)
        if choices:
            allowed = CHOICES[choices[0]]
            several = kind == 'choices'
            if several and not isinstance(value, list):
                raise SceneError(f"{where}: '{name}' should be a list")
            for v in value if several else [value]:
                if v not in allowed:
                    raise SceneError(f"{where}: '{name}' cannot be '{v}', only: {', '.join(allowed)}")
        else:
            test, expected = KINDS[kind]
            if not test(value):
                raise SceneError(f"{where}: '{name}' should be {expected}, not {value!r}")
        result[name] = value
    return result


def parse(text):
    """Parse a color."""

    try:
        return Color(text.strip())
    except ValueError as e:
        raise SceneError(f"'{text}' is not a recognized color") from e


# Every kind of layer, by its name
LAYERS: dict[str, Layer] = {}
