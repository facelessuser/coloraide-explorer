"""
Scenes: what can be described, and how a description is turned into geometry.

A scene is plain JSON. Everything it can contain is declared in `SCENE` and `LAYERS`. Descriptions are checked against
these, and the window builds its controls from them, so a new kind of layer only needs a function that plots it, and an
entry in `LAYERS`.
"""
import json
import math
from array import array
from functools import lru_cache
from itertools import combinations, cycle, pairwise, product
from typing import Any
from coloraide import algebra as alg
from coloraide import harmonies, util
from coloraide.cmfs import CIE_1931_2DEG
from coloraide.gamut import pointer
from coloraide.spaces import HSLish, HSVish, HWBish, Labish, LChish, Luminant, Prism, RGBish
from coloraide.spaces.munsell import HUE_FAMILIES
from coloraide.spaces.prismatic import Prismatic
from coloraide.spectrum import wavelength_to_color
from .color import Color
from . import chromaticity, contours, curves, filters, trace

# Hue and saturation are lost at the very ends of a solid, so stay a hair away from them
EPS = 1e-7
WHITE = Color.CS_MAP['xyz-d65'].WHITE
# Number of cells around, outward, and upward. Hues are a multiple of 6 and lightness is even to land on RGB corners.
DETAIL = {'draft': (72, 12, 40), 'normal': (144, 16, 80), 'fine': (240, 24, 120)}

# Number of steps from top to bottom of a surface that has everything that is just as different from a color
STEPS = {'draft': 16, 'normal': 28, 'fine': 48}
# Its cells outward. Colors hardly change on the way, so a few are enough to fill in a cut.
SHELLS = 4

# Every field is a kind, a default, and, if it has them, the name of its choices.
SCENE: dict[str, Any] = {
    'title': ('text', ''),
    'view': ('choice', '3d', 'views'),
    'space': ('choice', 'oklch', 'spaces'),
    'theme': ('choice', 'dark', 'themes'),
    'background': ('text', ''),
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
# What decides how colors are shown
SHOWN = ('space', 'display', 'fit', 'fit-options', 'filter')
CAMERA = {'azimuth': ('number', 35), 'elevation': ('number', 25), 'distance': ('number', 5.6), 'focus': ('text', '')}
CUT = {'channel': ('text', ''), 'at': ('number?', None), 'through': ('text', ''), 'flip': ('bool', False)}
# How the cut is laid out when it is all there is to see
PLANE = {
    'polar': ('bool', True),
    'opposite': ('bool', False),
    'even': ('bool', False),
    # The channel that is held as well, and its value, if there are four that don't depend on each other
    'fixed': ('options', {}),
    'x': ('range', None),
    'y': ('range', None)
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
# What everything is looked at through
FILTER: dict[str, Any] = {'name': ('choice', '', 'filters'), 'amount': ('number?', None), 'options': ('options', {})}
# What the views are called, and what those that are charts need
TITLES = {
    '3d': '3D', '2d': '2D', 'cie': 'a CIE diagram', 'channels': 'a channel chart', 'reflectance': 'a reflectance chart',
    'easing': 'an easing chart', 'mapping': 'a gamut mapping chart'
}
CHARTS = {'channels': 'interpolate', 'reflectance': 'reflectance', 'easing': 'easing', 'mapping': 'gamut-sweep'}
# Where colors are shown by where they are, which charts don't do
SOLID = ['3d', '2d', 'cie']
# How far interpolations go if they are extrapolated, which is the same as what easings show
BEYOND = (-0.5, 1.5)
# How many colors there are in a row
SWEEP = 240
# How many steps there are across and up if all of a slice is mapped
GRID = {'draft': (120, 90), 'normal': (320, 240), 'fine': (400, 300)}
# What ray tracing does: the rays, and bringing what they hit back to where it should be
RAYS = {'dark': {'ray': '#ff9a3c', 'fix': '#4cc9f0'}, 'light': {'ray': '#b8480f', 'fix': '#1b64be'}}
# Tells gamuts, contours, and curves apart when there are several, and none of them was given a color. Hues are similar
# in both themes. The first six are also distinct with color vision deficiencies.
# Dark is based on the palette by Okabe and Ito, https://jfly.uni-koeln.de/color/.
PALETTE = {
    'dark': [
        '#56b4e9', '#e69f00', '#f0e442', '#cc79a7', '#009e73', '#d55e00', '#b7a5ff', '#ffffff', '#0072b2', '#999999'
    ],
    'light': [
        '#2363ea', '#b2661e', '#59530f', '#c20195', '#1c884b', '#b9100c', '#6529d0', '#161616', '#1d19ba', '#707070'
    ]
}
# Curves do without white, black, and gray, as those are used for text, and for what others are compared to
CURVES = {theme: [c for c in colors if not Color(c).is_achromatic()] for theme, colors in PALETTE.items()}

# What to show when there is nothing to open
STARTER = {
    'layers': [
        {'type': 'gamut', 'gamut': 'srgb'},
        {'type': 'gamut', 'gamut': 'display-p3', 'style': 'wire'}
    ]
}


class SceneError(ValueError):
    """Something in a scene does not make sense."""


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

    # The ways that it can be cut open. A cut through hue (axis -1) stands upright and includes the opposite hue.
    if kind == 'polar':
        cuts = {names[2]: 2, names[0]: -1}
    else:
        cuts = {names[2]: 2, names[0]: 0, names[1]: 1}
        if kind == 'lab':
            cuts['hue'] = -1

    # All colors that are as colorful form a tube, which can only be shown by unrolling it
    slices = {**cuts, names[1]: 1} if kind == 'polar' else cuts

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


# ---- Checking descriptions ----


def is_number(value):
    """Check for a usable number."""

    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


KINDS = {
    'text': (lambda v: isinstance(v, str), 'text'),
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


def check_filter(given):
    """Check a filter, or a list of them. It is only still a list if there are several that do something."""

    several = isinstance(given, list)
    found = []
    for i, one in enumerate(given if several else [given], 1):
        where = f'Filter {i}' if several else 'Filter'
        checked = check(where, one, FILTER)
        try:
            filters.look([0.5] * 3, 'srgb', checked)
        except (ValueError, TypeError) as e:
            raise SceneError(f'{where}: {e}') from e
        found.append(checked)
    if several:
        found = filters.chain(found) or [check('Filter', {}, FILTER)]
    return found if len(found) > 1 else found[0]


def check_fit(scene):
    """Check that colors can be brought into the display, which otherwise fails for each of them."""

    try:
        Color('oklch', [0.7, 0.4, 150]).fit(scene['display'], method=scene['fit'], **scene['fit-options'])
    except (ValueError, TypeError, LookupError, ArithmeticError) as e:
        raise SceneError(f"Scene: 'fit-options' do not work with {scene['fit']}: {e}") from e


def modernize(scene):
    """Turn what older scenes have into what it is now, as only CIE diagrams used to have a legend that could be off."""

    diagram = scene.get('diagram')
    if not isinstance(diagram, dict) or not isinstance(diagram.get('legend'), bool):
        return scene
    left = {k: v for k, v in diagram.items() if k != 'legend'}
    result = {'legend': 'inside' if diagram['legend'] else 'none', **scene, 'diagram': left}
    if not left:
        del result['diagram']
    return result


def normalize(scene):
    """Check a scene and fill in the defaults."""

    if not isinstance(scene, dict):
        raise SceneError('A scene should be an object')
    scene = modernize(scene)
    parts = ('camera', 'cut', 'plane', 'diagram', 'filter', 'layers')
    result = check('Scene', {k: v for k, v in scene.items() if k not in parts}, SCENE, parts)
    if 'fit-options' not in scene and result['fit'] != SCENE['fit'][1]:
        # The default ones are for the default method
        result['fit-options'] = {}
    check_fit(result)
    if not 0 < result['scale'] <= 8:
        raise SceneError("Scene: 'scale' should be more than 0 and no more than 8")
    if result['background']:
        parse(result['background'])

    result['camera'] = check('Camera', scene.get('camera', {}), CAMERA)
    if result['camera']['distance'] < 0.3:
        raise SceneError("Camera: 'distance' should be at least 0.3")
    if result['camera']['focus']:
        parse(result['camera']['focus'])

    space, lay = result['space'], SPACES[result['space']]
    if result['view'] == '3d' and 'flat' in lay:
        raise SceneError(f"Scene: {space} has too many channels for 3D, but it can be shown in 2D and in charts")

    cut = result['cut'] = check('Cut', scene.get('cut', {}), CUT)
    cuts = SPACES[result['space']]['cuts' if result['view'] == '3d' else 'slices']
    if cut['channel'] and cut['channel'] not in cuts:
        raise SceneError(f"Cut: {result['space']} cannot be cut along '{cut['channel']}', only: {', '.join(cuts)}")

    if cut['through']:
        parse(cut['through'])
    if result['view'] == '2d' and not cut['channel']:
        # There is always something to lay flat
        cut['channel'] = next(iter(cuts))
    plane = result['plane'] = check('Plane', scene.get('plane', {}), PLANE)
    if result['view'] == '2d':
        free = [n for n in lay['names'] if n != cut['channel']] if lay.get('flat') == 'free' else []
        fixed = plane['fixed']
        if len(fixed) > 1 or any(n not in free or not is_number(v) for n, v in fixed.items()):
            raise SceneError(
                f"Plane: 'fixed' should be one of {', '.join(free)}, and its value" if free else
                f"Plane: {space} has nothing that can be 'fixed'"
            )
        if free and not fixed:
            plane['fixed'] = {free[-1]: 0}
    result['diagram'] = check('Diagram', scene.get('diagram', {}), DIAGRAM)
    result['filter'] = check_filter(scene.get('filter', {}))

    layers = scene.get('layers', [])
    if not isinstance(layers, list):
        raise SceneError("Scene: 'layers' should be a list")
    result['layers'] = []
    for i, layer in enumerate(layers, 1):
        kind = layer.get('type') if isinstance(layer, dict) else None
        if kind not in LAYERS:
            raise SceneError(f"Layer {i}: 'type' cannot be {kind!r}, only: {', '.join(LAYERS)}")
        fields = {'visible': ('bool', True), **LAYERS[kind].fields}
        given = {k: v for k, v in layer.items() if k != 'type'}
        checked = check(f'Layer {i} ({kind})', given, fields)
        if kind == 'slice':
            cuts = SPACES[result['space']]['cuts']
            # The first is across what goes up, such as lightness
            checked['channel'] = channel = checked['channel'] or next(iter(cuts), '')
            if cuts and channel not in cuts:
                raise SceneError(
                    f"Layer {i} (slice): {result['space']} cannot be cut along '{channel}', only: {', '.join(cuts)}"
                )
        result['layers'].append({'type': kind, **checked})
    return result


def trim(scene, base):
    """Leave out of a complete scene what the one it is based on left out, unless it is something else by now."""

    def keep(new, given, filled):
        return {k: v for k, v in new.items() if k in given or v != filled[k]}

    parts = ('camera', 'cut', 'plane', 'diagram', 'filter', 'layers')
    base = modernize(base)
    complete = normalize(base)
    result = keep({k: v for k, v in scene.items() if k not in parts}, base, complete)
    several = isinstance(scene['filter'], list) or isinstance(base.get('filter'), list)
    if several:
        # There is no telling which one was which, so it is either all the same, or all new
        left = [
            {k: v for k, v in f.items() if v != FILTER[k][1]} for f in filters.chain(scene['filter'])
        ]
        if scene['filter'] == complete['filter']:
            result['filter'] = base['filter']
        elif left:
            result['filter'] = left if len(left) > 1 else left[0]
    for name in ('camera', 'cut', 'plane', 'diagram', *([] if several else ['filter'])):
        part = keep(scene[name], base.get(name, {}), complete[name])
        if part or name in base:
            result[name] = part
    result['layers'] = []
    for i, layer in enumerate(scene['layers']):
        same = i < len(complete['layers']) and complete['layers'][i]['type'] == layer['type']
        result['layers'].append(keep(layer, base['layers'][i], complete['layers'][i]) if same else layer)
    return result


def takes_text(parents, target, name):
    """Check if something in a scene can only be text, `parents` being the names that lead to what it is in."""

    fields: Any
    if not parents:
        fields = SCENE
    elif parents[0] == 'layers':
        fields = LAYERS[target['type']].fields if target.get('type') in LAYERS else {}
    else:
        parts: dict[str, Any] = {'camera': CAMERA, 'cut': CUT, 'plane': PLANE, 'diagram': DIAGRAM, 'filter': FILTER}
        fields = parts.get(parents[0], {})
    return name in fields and fields[name][0] in ('text', 'choice', 'easing')


def set_defaults(given):
    """Change what scenes use when they leave something out."""

    checked = check('Defaults', given, SCENE)
    for name in given:
        kind, _, *choices = SCENE[name]
        SCENE[name] = (kind, checked[name], *choices)
    # Some values are only checked as part of a scene
    normalize({})


# ---- Colors to geometry ----


def parse(text):
    """Parse a color."""

    try:
        return Color(text.strip())
    except ValueError as e:
        raise SceneError(f"'{text}' is not a recognized color") from e


@lru_cache(maxsize=64)
def lay_flat(space, held, other, value):
    """Arrange the slice of a space with four channels, `other` being held at a value as well if it can be."""

    lay = SPACES[space]
    names = lay['names']
    if lay['flat'] == 'sum':
        light, first, second, third = names
        # Any two of them will do, as long as what is held is one of them
        shown = [first, third if held == third else second, light]
        rest = next(n for n in names if n not in shown)
    else:
        shown, rest = [*(n for n in names if n not in (held, other)), held], other
    slices = {n: i for i, n in enumerate(shown)}
    return {
        **lay, 'order': [names.index(n) for n in shown], 'names': shown, 'cuts': slices, 'slices': slices,
        'all': names, 'rest': names.index(rest), 'fixed': value
    }


def laid(scene):
    """Get how the space of a scene is arranged, which depends on the slice if it has too many channels."""

    lay = scene.get('lay') or SPACES[scene['space']]
    if 'flat' not in lay or 'rest' in lay:
        return lay
    held, other, value = scene['cut']['channel'], '', None
    if lay['flat'] == 'free':
        (other, value), = scene['plane']['fixed'].items()
        through = aim(scene)
        if through:
            # A slice only goes through a color if everything that it holds does
            value = parse(through).convert(scene['space']).coords(nans=False)[lay['names'].index(other)]
    return lay_flat(scene['space'], held, other, value)


def place(color, space, lay=None):
    """Get the position of a color, treating polar spaces as cylinders."""

    lay = lay or SPACES[space]
    coords = color.convert(space, norm=False).coords(nans=False)
    x, y, z = (coords[i] for i in lay['order'])
    if lay['kind'] == 'polar':
        a = x / lay['turn'] * math.tau
        x, y = y * math.cos(a), y * math.sin(a)
    return [x, y, z]


def unplace(position, space, lay=None):
    """Get the color at a position."""

    lay = lay or SPACES[space]
    x, y, z = position
    if lay['kind'] == 'polar':
        x, y = (math.atan2(y, x) % math.tau) / math.tau * lay['turn'], math.hypot(x, y)
    coords = [0.0] * len(Color.CS_MAP[space].CHANNELS)
    for i, v in zip(lay['order'], (x, y, z)):
        coords[i] = v
    if 'rest' in lay:
        coords[lay['rest']] = 1 - x - y if lay['fixed'] is None else lay['fixed']
    return Color(space, coords)


def aim(scene):
    """Get the color that the cut has to go through, if any."""

    through = scene['cut']['through']
    if not through and scene['cut']['at'] is None and scene['view'] == '2d':
        # Differences are from a color, and Munsell has a value. Without being told otherwise, that is what to look at.
        layers = [la for la in scene['layers'] if la['visible']]
        # Those that are not a color are reported by their layer
        given = ((LAYERS[la['type']].through, la) for la in layers)
        colors = (c for get, la in given if get for c in get(la))
        through = next((c for c in colors if Color.match(c.strip(), fullmatch=True)), '')
    return through


def locate(scene):
    """Get where the cut has to be to go through the color it was given."""

    channel, through = scene['cut']['channel'], aim(scene)
    if not channel or scene['view'] not in ('3d', '2d'):
        return None
    if through:
        return reach(channel, through, scene['space'], laid(scene))
    if scene['cut']['at'] is None and any(la['visible'] and LAYERS[la['type']].fills for la in scene['layers']):
        # Usually, this is up to the gamuts, but here there is more than those
        lay = laid(scene)
        axis = lay['slices'][channel]
        c = Color.CS_MAP[scene['space']].channels[lay['order'][axis]]
        return 0.0 if axis < 0 else (c.low + c.high) / 2
    return None


def reach(channel, through, space, lay=None):
    """Get where a cut along a channel goes through a color."""

    lay = lay or SPACES[space]
    position = place(parse(through), space, lay)
    axis = lay['slices'][channel]
    if axis < 0:
        return (math.atan2(position[1], position[0]) % math.tau) / math.tau * lay['turn']
    return math.hypot(*position[:2]) if lay['kind'] == 'polar' and axis == 1 else position[axis]


def show(color, scene):
    """Get the color as the display can show it."""

    c = color.convert(scene['display'])
    if not c.in_gamut(tolerance=0):
        c.fit(method=scene['fit'], **scene['fit-options'])
    return filters.look([alg.clamp(v, 0.0, 1.0) for v in c.coords(nans=False)], scene['display'], scene['filter'])


def tell(color, scene):
    """Get a color that only tells things apart, which it wouldn't anymore if it was filtered."""

    return show(color, {**scene, 'filter': None})


def shine(xy, scene):
    """Get the color to show for a chromaticity."""

    white = chromaticity.WHITES[scene['diagram']['white']]
    return filters.look(chromaticity.shade(xy, white, scene['display']), scene['display'], scene['filter'])


def point(color, scene):
    """Get a color's position and appearance."""

    if scene.get('view') == 'cie':
        return spot(color.xy(), scene, show(color, scene))
    return [*place(color, scene['space'], laid(scene)), *show(color, scene)]


def spot(xy, scene, rgb=None):
    """Get the position and appearance of a chromaticity."""

    diagram = scene['diagram']
    white = chromaticity.WHITES[diagram['white']]
    where = chromaticity.place(xy, diagram['chromaticity'], white)
    return [*where, 0.0, *(rgb or shine(xy, scene))]


def alike(colors, other, scene):
    """
    Give colors the same white point as another, if it matters.

    Chromaticities are relative to the white point of a color's space, so a path starts next to the colors it is between
    if it is in a space that has another.
    """

    return [c.convert(other.space()) for c in colors] if scene['view'] == 'cie' else colors


def describe(color, scene):
    """Describe a color with text and a swatch."""

    return {'text': color.to_string(fit=False, precision=4), 'rgb': show(color, scene)}


def probe(space, position, lay=None):
    """Describe the color at a position."""

    c = unplace(position, space, lay)
    s = c.convert('srgb')
    second = s.to_string(hex=True) if s.in_gamut(tolerance=0.001) else 'outside srgb'
    return f'{c.to_string(fit=False, precision=4)}\n{second}'


# ---- Solids ----


@lru_cache(maxsize=8)
def spectrum_outline(count):
    """Evenly space points along the spectral locus and the line of purples that closes it."""

    points = [util.xyz_to_xyY(wavelength_to_color(w))[:2] for w in range(360, 781)]
    points.append(points[0])
    lengths = [0.0]
    for a, b in pairwise(points):
        lengths.append(lengths[-1] + math.dist(a, b))
    outline = []
    i = 0
    for n in range(count):
        at = lengths[-1] * n / count
        while lengths[i + 1] <= at:
            i += 1
        t = (at - lengths[i]) / (lengths[i + 1] - lengths[i])
        outline.append([alg.lerp(a, b, t) for a, b in zip(points[i], points[i + 1])])
    return outline


def seed(gamut, h, r, l, count):
    """Get the color at a position in a gamut's lattice. All positions are from 0 to 1, `count` being the hues."""

    hue = h * 360
    l = alg.clamp(l, EPS, 1 - EPS)

    if gamut == 'visible-spectrum':
        x, y = spectrum_outline(count)[round(h * count) % count]
        return Color('xyy', [alg.lerp(WHITE[0], x, r), alg.lerp(WHITE[1], y, r), l])

    if gamut == 'macadam-limits':
        limits: Any = Color.GAMUT_MAP[gamut]
        x, y = alg.polar_to_rect(limits.get_chroma_limit(l, hue) * r, hue)
        return Color('xyy', [WHITE[0] + x, WHITE[1] + y, l])

    if gamut == 'pointer-gamut':
        light = alg.lerp(pointer.LIGHTNESS[0], pointer.LIGHTNESS[-1], l)
        g: Any = Color.GAMUT_MAP[gamut]
        return g.from_lch(Color('xyz-d65', [0, 0, 0]), [light, g.get_chroma_limit(light, hue) * r, hue])

    cs = Color.CS_MAP[gamut]
    if cs.is_polar():
        return Color(gamut, [hue, r * cs.channels[1].high, l * cs.channels[2].high])

    # Any cube shaped gamut can be walked with HSL
    rgb = Color.CS_MAP['hsl'].to_base([hue, r, l])
    if not isinstance(cs, RGBish):
        rgb = [alg.lerp(c.low, c.high, v) for c, v in zip(cs.channels, rgb)]
    return Color(gamut, rgb)


def sample(options, start, stop):
    """
    Sample a gamut's lattice for a range of hues, returning the bytes of the positions and the colors.

    Points that are not wanted, or that a color space cannot resolve, are NaN.
    """

    hues, radii, lights = DETAIL[options['detail']]
    space, gamut, full, within = options['space'], options['gamut'], options['full'], options.get('within')
    shell = SPACES[space]['shell']
    nothing = [math.nan] * 6
    lay = laid(options)
    whole = lay.get('flat') == 'free'
    bounds = [Color.CS_MAP[space].channels[i] for i in lay['order']]

    def resolve(h, r, l):
        r = max(r / radii, 1e-4) if shell else r / radii
        if whole:
            # Channels that have nothing to do with each other form a cube, whatever the gamut
            cube = Color.CS_MAP['hsl'].to_base([h / hues * 360, r, alg.clamp(l / lights, EPS, 1 - EPS)])
            spot = [alg.lerp(c.low, c.high, v) for c, v in zip(bounds, cube)]
            return point(unplace(spot, space, lay), options)
        try:
            color = seed(gamut, h / hues, r, l / lights, hues)
            if within in Color.GAMUT_MAP:
                # These are relative to the white of the color, which has to be the one that they are shown with
                color = color.convert('xyz-d65', norm=False)
            if within and not color.in_gamut(within, tolerance=0):
                color.fit(within, method=options['fit'], **options['fit-options'])
            values = point(color, options)
        except (ValueError, ArithmeticError):
            return nothing
        return values if all(abs(v) < 1e6 for v in values) else nothing

    # The axis is the same for every hue
    axis = None if shell else [resolve(0, 0, l) for l in range(lights + 1)]
    positions, colors = array('f'), array('f')
    for h in range(start, stop):
        for r in range(radii + 1):
            for l in range(lights + 1):
                if r == 0 and axis:
                    values = axis[l]
                elif full or r in (0, radii) or l in (0, lights):
                    values = resolve(h, r, l)
                else:
                    values = nothing
                positions.extend(values[:3])
                colors.extend(values[3:])
    return positions.tobytes(), colors.tobytes()


def lattice(layer, scene):
    """
    Decide which colors of a slice are mapped.

    Everything in the range that is shown, or if there is none, as far as channels usually go. A color wheel is walked
    by hue and radius, unless only a part of it is shown.
    """

    lay, cut, plane = laid(scene), scene['cut'], scene['plane']
    axis, polar = lay['slices'][cut['channel']], lay['kind'] == 'polar'
    at = locate(scene)
    limits = [[c.low, c.high] for c in (Color.CS_MAP[scene['space']].channels[i] for i in lay['order'])]
    far = max(abs(v) for v in (limits[1] if polar else [*limits[0], *limits[1]]))
    hues = [0.0, lay['turn']]
    wheel = False
    if axis < 0:
        x, y = [-far if not polar or plane['opposite'] else 0.0, far], limits[2]
        lowest = -math.inf if x[0] else 0.0
    elif polar:
        wheel = axis == 2 and plane['polar'] and (plane['even'] or not (plane['x'] and plane['y']))
        x, y = hues, limits[2] if axis == 1 else [0.0, far]
        if axis == 2 and plane['polar'] and not wheel:
            x = y = [-far, far]
        lowest = -math.inf
    else:
        x, y = (limits[n] for n in range(3) if n != axis)
        lowest = -math.inf
    whole = [x, y]

    if not wheel:
        flat = axis == 2 and (lay['kind'] == 'lab' or (polar and plane['polar']))
        x, y = plane['x'] or x, plane['y'] or y
        if plane['x'] and plane['y'] and (flat or (scene['proportions'] == 'true' and not (polar and axis >= 0))):
            # Both have the same scale, so one of them shows more than it was asked to
            half = max(b - a for a, b in (x, y)) * max(scene['size']) / min(scene['size']) * 0.6
            x, y = ([(a + b) / 2 - half, (a + b) / 2 + half] for a, b in (x, y))
        # Nothing has less chroma than gray, goes around more than once, or is darker than black
        x = [max(x[0], lowest), max(x[1], lowest)]
        if polar and axis >= 0 and not flat:
            x = [alg.clamp(v, *hues) for v in x]
            if axis == 2:
                y = [max(v, 0.0) for v in y]
        if lay['kind'] != 'rect' and axis != 2:
            y = [alg.clamp(v, *limits[2]) for v in y]

    return {
        **{k: scene[k] for k in SHOWN},
        **{k: layer[k] for k in ('gamut', 'method', 'options')},
        'lay': lay, 'channel': cut['channel'], 'at': cut['at'] if at is None else at, 'wheel': wheel,
        'unrolled': polar and (axis == 1 or (axis == 2 and not plane['polar'])),
        'x': [*x], 'y': [*y], 'whole': [[*v] for v in whole], 'grid': [*GRID[scene['detail']]]
    }


def spread(options, u, v):
    """Get the position of what is somewhere on a slice."""

    lay, at = options['lay'], options['at']
    axis = lay['slices'][options['channel']]
    if axis < 0:
        a = at / lay['turn'] * math.tau
        return [u * math.cos(a), u * math.sin(a), v]
    if options['wheel'] or options['unrolled']:
        a = u / lay['turn'] * math.tau
        r, z = (at, v) if axis == 1 else (v, at)
        return [r * math.cos(a), r * math.sin(a), z]
    p = [u, v]
    p.insert(axis, at)
    return p


def sample_mapped(options, start, stop):
    """
    Map the colors of some rows of a slice, returning the bytes of where they are on it, and of the colors.

    Colors that a color space cannot resolve are NaN.
    """

    (x0, x1), (y0, y1), (cols, rows) = options['x'], options['y'], options['grid']
    gamut = options['gamut']
    places, colors = array('f'), array('f')
    for r in range(start, stop):
        v = alg.lerp(y0, y1, r / rows)
        for c in range(cols + 1):
            u = alg.lerp(x0, x1, c / cols)
            places.extend((u, v))
            try:
                color = unplace(spread(options, u, v), options['space'], options['lay'])
                if gamut in Color.CS_MAP:
                    color.convert(gamut, in_place=True)
                rgb = show(color.fit(gamut, method=options['method'], **options['options']), options)
            except (ValueError, ArithmeticError):
                rgb = [math.nan] * 3
            colors.extend(rgb)
    return places.tobytes(), colors.tobytes()


# ---- Everything that is drawn with points and lines ----


def mark(color, scene, size=11, label='', shape='circle'):
    """
    Mark a color.

    A `circle` is a color that is where it is shown, a `diamond` is one that is outside of a gamut, and a `pentagon` is
    one that is not on the slice. What is `hollow` is only aimed at.
    """

    return {'point': point(color, scene), 'size': size, 'shape': shape, 'label': label}


def line(colors, scene, width=2, plain=False):
    """Connect colors. Plain lines are drawn in the color of the text."""

    return {'points': [point(c, scene) for c in colors], 'width': width, 'plain': plain}


def shade(layer, name, scene):
    """Get the color to draw something in, if it was given one for the theme."""

    given = layer.get(name, '')
    if isinstance(given, str):
        given = {scene['theme']: given}
    # Don't wait for the other theme to find out that something is wrong with its color
    colors = {theme: tell(parse(text), scene) for theme, text in given.items() if text}
    return colors.get(scene['theme'])


@lru_cache(maxsize=64)
def holds(gamut, space):
    """Check if a gamut has everything that the channels of a space can make."""

    ends = [(c.low, c.high) for c in Color.CS_MAP[space].channels[:-1]]
    return all(Color(space, corner).in_gamut(gamut, tolerance=1e-4) for corner in product(*ends))


def plot_gamut(layer, scene):
    """Solids are sampled separately, all that is needed is their color, if they were given one."""

    tint = shade(layer, 'color', scene)
    if scene['view'] != 'cie':
        for name in (layer['gamut'], layer['within']):
            if name and SPACES[scene['space']].get('flat') == 'free' and not holds(name, scene['space']):
                raise SceneError(f"Only gamuts that have all of {scene['space']} can be shown in it, not {name}")
        return {'tint': tint}
    diagram = scene['diagram']
    looks = diagram['chromaticity'], chromaticity.WHITES[diagram['white']], scene['display']
    levels = [(lightness, f' L*={lightness:g}') for lightness in layer['lightness']]
    for luminance in layer['luminance']:
        if not 0 < luminance < 1:
            raise SceneError(f'Luminance should be between 0 and 1, not {luminance:g}')
        levels.append((Color('xyz-d65', [0, luminance, 0]).convert('lab-d65')['lightness'], f' Y={luminance:g}'))
    return {
        'tint': tint,
        'regions': [
            {
                **chromaticity.region(layer['gamut'], lightness, *looks),
                'label': layer['gamut'] + label,
                'color': tint,
                'style': layer['style'],
                'opacity': layer['opacity']
            } for lightness, label in levels or [(None, '')]
        ]
    }


def plot_slice(layer, scene):
    """Slices are cut out of a gamut that is sampled separately, all that is needed is where, and their color."""

    through = layer['through']
    return {
        'tint': shade(layer, 'color', scene),
        'slice': {
            'channel': layer['channel'],
            'at': reach(layer['channel'], through, scene['space']) if through else layer['at']
        }
    }


def plot_colors(layer, scene):
    """Plot colors."""

    colors = [parse(c) for c in layer['colors']]
    return {
        'marks': [mark(c, scene, label=t if layer['labels'] else '') for c, t in zip(colors, layer['colors'])],
        'lines': [line(colors, scene, plain=True)] if layer['connect'] else [],
        'report': [describe(c.convert(scene['space']), scene) for c in colors]
    }


def spots(layer, low=0, high=1):
    """Get the exact positions to mark."""

    for t in layer['at']:
        if not low <= t <= high:
            raise SceneError(f"There is nothing at {t:g}, 'at' can only have positions from {low:g} to {high:g}")
    return layer['at']


def along(low, high, count):
    """Get positions to draw a path at, `count` being how many steps there are from 0 to 1, within reason."""

    steps = max(count, math.ceil(count * min(high - low, 10)))
    return [alg.lerp(low, high, i / steps) for i in range(steps + 1)]


def plot_interpolate(layer, scene):
    """Plot the path of an interpolation."""

    colors = [parse(c) for c in layer['colors']]
    if len(colors) < 2:
        raise SceneError('Interpolation needs at least two colors')
    options = {
        'space': layer['space'], 'method': layer['method'], 'hue': layer['hue'], 'extrapolate': layer['extrapolate'],
        **layer['options']
    }
    if layer['easing'].strip():
        options['progress'] = curves.ease(layer['easing'])
    low, high = (layer['range'] or BEYOND) if options['extrapolate'] else (0, 1)
    marked = spots(layer, low, high)
    if scene['view'] == 'channels':
        return plot_channels(colors, options, (low, high), int(layer['steps']), marked, scene)
    count = 100 * (len(colors) - 1)
    if options['extrapolate']:
        path = curves.Path(colors, options)
        steps = [path.at(t) for t in along(low, high, count)]
    else:
        steps = Color.steps(colors, steps=count + 1, **options)
    # Evenly spaced along the interpolation, which is not to say that they look that way
    between = Color.steps(colors, steps=int(layer['steps']) + 2, **options)[1:-1]
    outside = sum(not c.in_gamut(scene['display']) for c in steps) / len(steps)
    return {
        'marks': [
            *(mark(c, scene) for c in between),
            *(
                mark(c, scene, label=f'{t:g}' if layer['labels'] else '')
                for t, c in zip(marked, map(curves.Path(colors, options).at, marked) if marked else [])
            ),
            *(
                mark(c, scene, label=t if layer['labels'] else '')
                for c, t in zip(alike(colors, steps[0], scene), layer['colors'])
            )
        ],
        'lines': [line(steps, scene, 6)],
        'report': [{
            'text': f"{math.ceil(outside * 100)}% of the path is outside {scene['display']}"
            if outside else f"The whole path is inside {scene['display']}"
        }]
    }


def plot_channels(colors, options, span, steps, places, scene):
    """Plot every channel of the scene's space along an interpolation."""

    path = curves.Path(colors, options)
    low, high = span
    across = along(low, high, 200 * (len(colors) - 1))
    found = [path.at(t) for t in across]
    values = curves.channels(found, scene['space'])
    outside = [not c.in_gamut(scene['display']) for c in found]

    dots = []
    marked = [
        *(((i + 1) / (steps + 1), None, 7) for i in range(steps)),
        *((t, None, 9) for t in places),
        *((t, c, 11) for t, c in zip(path.stops(low, high), colors) if t is not None)
    ]
    for t, color, size in marked:
        # Hues can only be told apart from those that are a turn away by what is around them
        i = round((t - low) / (high - low) * (len(across) - 1))
        here = path.at(t)
        exact = curves.channels([found[i], here], scene['space'])
        for panel, (near, own) in enumerate(zip(values, exact)):
            if near[i] is not None and None not in own:
                dots.append({
                    'panel': panel, 'x': t, 'y': near[i] + own[1] - own[0],
                    'color': show(color or here, scene), 'size': size
                })
    return {
        'curves': [{'panel': i, 'x': across, 'y': v, 'width': 2.5} for i, v in enumerate(values)],
        'dots': dots,
        'strips': [{'x': across, 'colors': [show(c, scene) for c in found], 'outside': outside}],
        'report': [{
            'text': f"{math.ceil(sum(outside) / len(outside) * 100)}% of the path is outside {scene['display']}"
            if any(outside) else f"The whole path is inside {scene['display']}"
        }]
    }


@lru_cache(maxsize=16)
def sweep(text, space, channel, low, high):
    """Get a row of colors that only differ in one channel."""

    start = parse(text).convert(space, norm=False)
    colors = []
    for i in range(SWEEP + 1):
        c = start.clone()
        c[channel] = alg.lerp(low, high, i / SWEEP)
        colors.append(c)
    return colors


@lru_cache(maxsize=64)
def map_row(row, gamut, method, options):
    """Map a row of colors, some methods taking a while."""

    return [c.clone().fit(gamut, method=method, **json.loads(options)) for c in sweep(*row)]


def get_row(layer):
    """Get what tells rows of colors apart."""

    channels = [str(c) for c in Color.CS_MAP[layer['space']].channels[:-1]]
    if layer['channel'] not in channels:
        raise SceneError(f"{layer['space']} does not have a channel '{layer['channel']}', only: {', '.join(channels)}")
    channel = Color.CS_MAP[layer['space']].channels[channels.index(layer['channel'])]
    return (layer['color'], layer['space'], layer['channel'], *(layer['range'] or (channel.low, channel.high)))


def name_rows(scene):
    """Name everything that rows are mapped with, layers by what is different about them."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == 'gamut-sweep']
    differ = [n for n in ('gamut', 'color', 'options') if any(la[n] != layers[0][1][n] for _, la in layers)]
    names, count = {}, 0
    for i, layer in layers:
        extra = [
            ', '.join(f'{k}: {v}' for k, v in layer[n].items()) if n == 'options' else layer[n] for n in differ
        ]
        for method in layer['methods']:
            # Colors stay with a method when other layers are hidden
            names[i, method] = count, ', '.join([method, *(e for e in extra if e)])
            count += 1
    return names


def plot_gamut_sweep(layer, scene):
    """Plot what each method makes of a row of colors."""

    shown = [la for la in scene['layers'] if la['type'] == 'gamut-sweep' and la['visible']]
    first = shown[0]
    row = get_row(layer)
    if row[1:] != get_row(first)[1:]:
        raise SceneError('Every row needs the same space, channel, and range as the first')
    if not layer['methods']:
        raise SceneError('There needs to be at least one method')
    names = name_rows(scene)
    index = next(n for n, la in enumerate(scene['layers']) if la is layer)
    space, gamut = scene['space'], layer['gamut']
    colors = sweep(*row)
    across = [c[layer['channel']] for c in colors]
    before = curves.channels(colors, space)[:-1]
    lines: list[Any] = []
    strips, report = [], []
    cs: Any = Color.CS_MAP[space]
    hue = cs.hue_index() if cs.is_polar() else None

    # Nothing is gained from showing colors that a display has none of
    away = [not c.in_gamut(scene['display']) for c in colors]
    new = not any(get_row(la) == row for la in shown[:next(n for n, la in enumerate(shown) if la is layer)])
    if new and not all(away):
        strips.append({
            # Bringing those in that are outside would make it look as if one of the methods was perfect
            'x': across, 'colors': [None if out else show(c, scene) for c, out in zip(colors, away)],
            'outside': away, 'label': 'original', 'series': -1
        })
    if new and not first['shift']:
        lines.extend(
            {
                'panel': n, 'x': across, 'y': v, 'series': -1, 'label': 'original', 'row': f'{index}', 'width': 2,
                'dash': True
            } for n, v in enumerate(before)
        )
    outside = sum(not c.in_gamut(gamut) for c in colors) / len(colors)
    report.append({'text': f'{outside:.0%} of the colors are outside {gamut}'})
    for method in layer['methods']:
        series, label = names[index, method]
        mapped = map_row(row, gamut, method, json.dumps(layer['options'], sort_keys=True))
        moved = curves.shifts(colors, mapped, space)
        apart = [a.delta_e(b, method=first['difference']) for a, b in zip(colors, mapped)]
        values = moved
        if not first['shift']:
            values = curves.channels(mapped, space)[:-1]
            if hue is not None:
                # Stay next to the original instead of jumping to the other end
                values[hue] = [
                    v if None in (a, b) else a + b for v, a, b in zip(values[hue], before[hue], moved[hue])
                ]
        values = [*values, apart]
        lines.extend(
            {
                'panel': n, 'x': across, 'y': v, 'series': series, 'label': label, 'row': f'{index}|{method}',
                'width': 2.5
            } for n, v in enumerate(values)
        )
        strips.append({
            'x': across, 'colors': [show(c, scene) for c in mapped],
            'outside': [not c.in_gamut(scene['display']) for c in mapped], 'label': label, 'series': series
        })
        text = f"{method}: ΔE {first['difference']} {sum(apart) / len(apart):.3g} on average, {max(apart):.3g} at most"
        if hue is not None:
            most = max((abs(v) for v in moved[hue] if v is not None), default=0)
            text += f'\n{space} hue shifts by up to {most / Color.CS_MAP[space].channels[hue].high * 360:.3g}°'
        report.append({'text': text})
    return {'curves': lines, 'strips': strips, 'report': report}


def plot_reflectance(layer, scene):
    """Plot how much light colors reflect, what that is made of, and what is in between when they are mixed."""

    colors = [parse(c) for c in layer['colors']]
    if not colors:
        raise SceneError('Reflectance needs at least one color')
    lines, keys, report = [], [], []
    marked = spots(layer)

    def add(curve, color, label, width=4.5, dash=False, key=True):
        lines.append({
            'panel': 0, 'x': curves.WAVES, 'y': curves.smooth(curve), 'color': color, 'label': label,
            'width': width, 'dash': dash
        })
        if key:
            keys.append({'label': label, 'color': color, 'dash': dash})

    for a, b in pairwise(colors):
        for i in range(int(layer['steps'])):
            t = (i + 1) / (layer['steps'] + 1)
            curve, color = curves.blend(a, b, t)
            add(curve, show(color, scene), f'mix {t:.0%}', 3, key=False)
    for (a, first), (b, second) in pairwise(zip(colors, layer['colors'])):
        between = f' of {first} and {second}' if len(colors) > 2 else ''
        for t in marked:
            curve, color = curves.blend(a, b, t)
            add(curve, show(color, scene), f'mix {t * 100:.3g}%{between}')
    for color, text in zip(colors, layer['colors']):
        if layer['parts']:
            for curve, name in zip(curves.parts(color), ('red', 'lime', 'blue')):
                own = '' if len(colors) == 1 else f' in {text}'
                add(curve, show(Color(name), scene), {'lime': 'green'}.get(name, name) + own, 3.5, True)
        add(curves.reflectance(color), show(color, scene), text)
        if not color.in_gamut('srgb'):
            report.append({'text': f'{text} is outside srgb, so its curve only comes close', 'rgb': show(color, scene)})
    return {'curves': lines, 'keys': keys, 'report': report}


def plot_easing(layer, scene):
    """Plot how far along an easing is over time."""

    function = curves.ease(layer['easing'])
    low, high = (-0.5, 1.5) if layer['extrapolate'] else (0, 1)
    count = 400 * (high - low)
    across = [low + i / 400 for i in range(int(count) + 1)]
    pulls = curves.handles(function)
    ends = [[0, 0], [1, 1]]
    dots = [{'panel': 0, 'x': x, 'y': y, 'color': None, 'size': 9} for x, y in ends]
    guides = []
    if layer['handles']:
        guides = [{'panel': 0, 'points': [end, pull]} for end, pull in zip(ends, pulls) if end != pull]
        dots = [*({'panel': 0, 'x': x, 'y': y, 'color': None, 'size': 9, 'pull': True} for x, y in pulls), *dots]
    text = f"cubic-bezier({', '.join(f'{v:g}' for p in pulls for v in p)})" if pulls else layer['easing'].strip()
    return {
        'curves': [{'panel': 0, 'x': across, 'y': [function(x) for x in across], 'width': 3}],
        'dots': dots,
        'guides': guides,
        'report': [{'text': text}]
    }


def name_easings(scene):
    """Name easings, which is all there is to tell them apart."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == 'easing']
    return {i: (n if len(layers) > 1 else None, layer['easing'].strip()) for n, (i, layer) in enumerate(layers)}


def tell_apart(scene):
    """Name interpolations by what is different about them."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == 'interpolate']
    if len(layers) < 2:
        return {i: (None, '') for i, _ in layers}

    def words(layer, name):
        value = layer[name]
        if name == 'colors':
            return ', '.join(value)
        if name == 'options':
            return ', '.join(f'{k}: {v}' for k, v in value.items())
        if name == 'easing':
            return value.strip() or 'linear'
        if name == 'extrapolate':
            return 'extrapolated' if value else 'not extrapolated'
        if name == 'range':
            return '{:g} to {:g}'.format(*(value or BEYOND)) if layer['extrapolate'] else ''
        return f'{value} hue' if name == 'hue' else value

    differ = [
        name for name in ('method', 'space', 'hue', 'colors', 'easing', 'extrapolate', 'range', 'options')
        if any(layer[name] != layers[0][1][name] for _, layer in layers)
    ] or ['method']
    # Colors stay with a layer when others are hidden
    return {
        i: (n, ', '.join(filter(None, (words(layer, name) for name in differ))) or f'interpolation {n + 1}')
        for n, (i, layer) in enumerate(layers)
    }


def overlap(a, b):
    """Check if curves are the same."""

    return len(a) == len(b) and all(
        x is y if None in (x, y) else math.isclose(x, y, rel_tol=1e-6, abs_tol=1e-6) for x, y in zip(a, b)
    )


def describe_sweep(plots, scene):
    """Describe the axes of a gamut mapping chart."""

    drawn = [la for la, p in zip(scene['layers'], plots) if la['type'] == 'gamut-sweep' and p.get('curves')]
    if not drawn:
        return {'name': '', 'x': {'name': '', 'unit': '', 'range': [0, 1]}, 'panels': [
            {'name': '', 'turn': None, 'least': 1, 'range': None}
        ]}
    first = drawn[0]
    space, channel = first['space'], first['channel']
    *_, low, high = get_row(first)
    own: Any = Color.CS_MAP[space]
    turn = own.channels[own.hue_index()] if own.is_polar() else None
    whole = turn.high if turn is not None and str(turn) == channel else None
    if all(la['color'] == first['color'] for la in drawn):
        start = parse(first['color']).convert(space, norm=False)
        parts = [channel if str(c) == channel else f'{start[str(c)]:.4g}' for c in own.channels[:-1]]
        name = f"{space}({' '.join(parts)})"
    else:
        name = f'{channel} of {space}'
    gamuts = {la['gamut'] for la in drawn}
    if len(gamuts) == 1:
        name += f' mapped into {gamuts.pop()}'
    if any(any(s['outside']) for p in plots for s in p.get('strips', [])):
        name += f" · underlined colors are outside {scene['display']}"
    cs: Any = Color.CS_MAP[scene['space']]
    hue = cs.hue_index() if cs.is_polar() else None
    shift = first['shift']
    panels = [
        {
            'name': f'{c} shift' if shift else str(c), 'turn': c.high if i == hue else None,
            'least': (c.high - c.low) * (0.01 if shift else 0.05), 'range': None, 'zero': shift
        } for i, c in enumerate(cs.channels[:-1])
    ]
    panels.append({'name': f"ΔE {first['difference']}", 'turn': None, 'least': 0.01, 'range': None, 'zero': True})
    return {
        'name': name,
        'x': {
            'name': f'{channel} ({space})', 'unit': '', 'range': [low, high],
            'turn': whole
        },
        'panels': panels,
        'beside': True,
        'guides': [
            {'panel': i, 'points': [[low, 0], [high, 0]], 'series': -1, 'width': 1}
            for i, p in enumerate(panels) if p['zero']
        ]
    }


def graph(plots, scene):
    """Put together everything that is in a chart."""

    result: dict[str, Any] = {
        'curves': [], 'dots': [], 'guides': [], 'strips': [], 'keys': [], 'equal': False,
        'empty': f"Add a layer: {CHARTS[scene['view']]}",
        # What a `series` is the position in
        'palette': [tell(parse(c), scene) for c in CURVES[scene['theme']]]
    }
    if scene['view'] == 'reflectance':
        waves = range(curves.START, curves.END + 1, 2)
        result.update(
            name='how much light is reflected, as used by spectral mixing',
            x={'name': 'wavelength (nm)', 'unit': ' nm', 'range': [curves.START, curves.END]},
            panels=[{'name': 'reflectance', 'turn': None, 'least': 1, 'range': [-0.03, 1.05]}]
        )
        plain = {**scene, 'diagram': {'white': 'D65'}}
        colors = [shine(util.xyz_to_xyY(wavelength_to_color(w))[:2], plain) for w in waves]
        result['strips'].append({'x': [*waves], 'colors': colors, 'outside': None, 'label': '', 'series': None})
        names = {}
    elif scene['view'] == 'easing':
        names = name_easings(scene)
        far = any(c['x'][0] < 0 for p in plots for c in p.get('curves', []))
        shown = [name for i, (_, name) in names.items() if plots[i].get('curves')]
        result.update(
            name=shown[0] if len(shown) == 1 else 'progress over time',
            x={'name': 'time', 'unit': '', 'range': [-0.55, 1.55] if far else [-0.05, 1.05]},
            panels=[{'name': 'progress', 'turn': None, 'least': 1.1, 'range': None}],
            equal=True
        )
        if len(names) > 1:
            result['keys'] = [
                {'label': name, 'color': None, 'series': n, 'dash': False, 'casing': False}
                for i, (n, name) in names.items() if plots[i].get('curves')
            ]
    elif scene['view'] == 'mapping':
        result.update(describe_sweep(plots, scene))
        names = {}
    else:
        cs: Any = Color.CS_MAP[scene['space']]
        hue = cs.hue_index() if cs.is_polar() else None
        # Whatever changes less than this is flat
        panels = [
            {
                'name': str(c), 'turn': c.high if i == hue else None, 'least': (c.high - c.low) * 0.05, 'range': None
            } for i, c in enumerate(cs.channels)
        ]
        if all(v == 1 for p in plots for c in p.get('curves', []) if c['panel'] == len(panels) - 1 for v in c['y']):
            panels.pop()
        ends = [v for p in plots for c in p.get('curves', []) for v in (c['x'][0], c['x'][-1])] or [0, 1]
        away = any(any(s['outside']) for p in plots for s in p.get('strips', []))
        result.update(
            name=scene['space'] + (f" · underlined colors are outside {scene['display']}" if away else ''),
            x={'name': 'position', 'unit': '', 'range': [min(ends), max(ends)]},
            panels=panels
        )
        names = tell_apart(scene)

    for i, p in enumerate(plots):
        series, label = names.get(i, (None, ''))
        shared = {'color': None, 'series': series, 'label': label, 'dash': False, 'casing': p['casing']}
        for n, c in enumerate(p.pop('curves', [])):
            if c['panel'] < len(result['panels']):
                # Curves of the same path are read together
                width = c['width'] * p['thickness']
                result['curves'].append({**shared, 'row': f'{i}' if names else f'{i}|{n}', **c, 'width': width})
        result['dots'].extend(
            {'series': series, **d} for d in p.pop('dots', []) if d['panel'] < len(result['panels'])
        )
        result['guides'].extend({'series': series, 'width': 2 * p['thickness'], **g} for g in p.pop('guides', []))
        result['strips'].extend({'series': series, 'label': label, **s} for s in p.pop('strips', []))
        result['keys'].extend({**k, 'casing': p['casing']} for k in p.pop('keys', []))

    # Paths often share some of their channels, and all but the last would be hidden
    for i, c in enumerate(result['curves'] if names or scene['view'] == 'mapping' else []):
        if 'turns' not in c:
            same = [o for o in result['curves'][i:] if o['panel'] == c['panel'] and overlap(c['y'], o['y'])]
            for n, o in enumerate(same):
                o['turns'] = [n, len(same)]
    return result


def shares(weights, count):
    """Get how much of the whole each weight is. Those that are missing are as large as the largest."""

    weights = [*weights[:count], *([max(weights, default=1)] * (count - len(weights)))]
    total = sum(weights)
    return [w / total for w in weights] if total else weights


def plot_mix(layer, scene):
    """Plot a weighted mix, with colors as large as their share of it."""

    colors = [parse(c) for c in layer['colors']]
    count = len(colors)
    if not colors:
        raise SceneError('Mixing needs at least one color')
    parts = shares(layer['weights'], count)
    if not any(parts):
        raise SceneError('At least one weight needs to be more than 0')
    options = {'space': layer['space'], 'method': layer['method'], 'hue': layer['hue'], **layer['options']}

    def mix(weights):
        return Color.weighted_mix(colors, weights, **options)

    # Where the mix goes as each color takes over, up until it is all that is left
    lines = []
    for i in range(count):
        alone = [float(i == n) for n in range(count)]
        lines.append(line([mix(alg.lerp(a, b, t / 50) for a, b in zip(parts, alone)) for t in range(51)], scene, 4))
    if layer['pairs'] and count > 2:
        # Everything that only two of the colors can make
        for a, b in combinations(range(count), 2):
            lines.append(line(
                [mix([1 - t / 50 if n == a else t / 50 if n == b else 0 for n in range(count)]) for t in range(51)],
                scene
            ))

    mixed = mix(parts)
    labels = [f'{text} {part:.0%}' for text, part in zip(layer['colors'], parts)]
    marks = [
        mark(c, scene, 7 + 15 * math.sqrt(part), label=label if layer['labels'] else '')
        for c, part, label in zip(alike(colors, mixed, scene), parts, labels)
    ]
    marks.append(mark(mixed, scene, 20, label='mix' if layer['labels'] else ''))
    return {'marks': marks, 'lines': lines, 'report': [describe(mixed, scene), {'text': ', '.join(labels)}]}


def plot_average(layer, scene):
    """Plot colors and their average."""

    colors = [parse(c) for c in layer['colors']]
    if not colors:
        raise SceneError('Averaging needs at least one color')
    average = Color.average(colors, layer['weights'] or None, **{'space': layer['space'], **layer['options']})
    labels = layer['labels']
    colors = alike(colors, average, scene)
    return {
        'marks': [
            *(mark(c, scene, label=t if labels else '') for c, t in zip(colors, layer['colors'])),
            mark(average, scene, 18, label='average' if labels else '')
        ],
        'lines': [line([c, average], scene, plain=True) for c in colors],
        'report': [describe(average, scene)]
    }


def plot_harmony(layer, scene):
    """Plot a color harmony."""

    colors = parse(layer['color']).harmony(layer['name'], **{'space': layer['space'], **layer['options']})
    if layer['within']:
        colors = [c.fit(layer['within'], method=scene['fit'], **scene['fit-options']) for c in colors]
    closed = layer['name'] in ('wheel', 'rectangle', 'square', 'triad')
    lines = [line([*colors, colors[0]] if closed else colors, scene, plain=True)]
    if layer['spokes'] and scene['view'] == 'cie':
        center = spot(colors[0].white('xy-1931'), scene)
        lines = [{'points': [center, point(c, scene)], 'width': 2, 'plain': True} for c in colors]
    elif layer['spokes'] and SPACES[scene['space']]['kind'] != 'rect':
        # Connect them to where there is no color, instead of to each other
        ends = [point(c, scene) for c in colors]
        lines = [{'points': [[0.0, 0.0, *e[2:]], e], 'width': 2, 'plain': True} for e in ends]
    return {
        'marks': [mark(c, scene, label=str(i) if layer['labels'] else '') for i, c in enumerate(colors, 1)],
        'lines': lines,
        'report': [describe(c, scene) for c in colors]
    }


def plot_rays(runs, labels, scene):
    """Plot every ray, what it hits, and how that is corrected before casting the next one."""

    marks, lines, report = [], [], []
    colors = {name: tell(Color(c), scene) for name, c in RAYS[scene['theme']].items()}
    for run in runs:
        # What is already there goes below everything else
        lines.append(line(run.path(), scene, plain=True))
        last = None
        for n, (start, aim, hit) in enumerate(run.rays, 1):
            target = run.at(aim)
            if last:
                lines.append({**line(run.between(last, target), scene, 4), 'tint': colors['fix']})
                marks.append(mark(target, scene, 7, shape='hollow'))
            lines.append({**line(run.ray(start, aim, hit), scene, 4), 'tint': colors['ray']})
            marks.append(mark(run.at(start), scene, 6))
            if not hit:
                report.append({'text': f'ray {n}: hit nothing, so the last hit is used'})
                break
            last = run.at(hit)
            marks.append(mark(last, scene, 9, label=f'hit {n}' if labels else ''))
            text = last.convert(run.pspace).to_string(fit=False, precision=4)
            report.append({'text': f'hit {n}: {text}', 'rgb': show(last, scene)})
        if run.solved:
            report.append({'text': 'Rays did not get there, so the surface was solved for'})
    report.extend([
        {'text': 'rays, which start at a color without chroma', 'rgb': colors['ray']},
        {'text': 'corrections, back to the path', 'rgb': colors['fix']}
    ])
    return {'marks': marks, 'lines': lines, 'report': report}


def plot_mapped(layer, scene):
    """All colors are mapped separately, all that is needed is which ones, and how far they usually go."""

    options = lattice(layer, scene)
    x, y = options['whole']
    if options['wheel']:
        x = [options['lay']['turn'] * v for v in (0, 0.25, 0.5, 0.75)]
    # This is also how far the slice can be moved
    corners = [spread(options, u, v) for u in x for v in y]
    # Later on, a color that fails is only a hole. If the method, or its options, are at fault, this fails right away.
    Color('oklch', [0.7, 0.4, 150]).fit(layer['gamut'], method=layer['method'], **layer['options'])
    return {'field': {'options': options, 'corners': corners}}


def plot_gamut_map(layer, scene):
    """Plot where each method takes a color. Lines connect the start and the end, unless rays are to be shown."""

    marks, lines, report = [], [], []
    for text in layer['colors']:
        color = parse(text)
        # What is inside of the gamut is already where it ends up
        outside = not color.in_gamut(layer['gamut'])
        marks.append(mark(color, scene, shape='diamond' if outside else 'circle'))
        for method in layer['methods']:
            mapped, runs = trace.fit(color, layer['gamut'], method=method, **layer['options'])
            steps = plot_rays(runs, layer['labels'], scene) if runs and layer['trace'] else None
            if steps:
                marks.extend(steps['marks'])
                lines.extend(steps['lines'])
            elif runs and layer['path']:
                lines.extend(line(run.path(), scene, plain=True) for run in runs)
            else:
                lines.append(line([color, mapped], scene, plain=True))
            marks.append(mark(mapped, scene, label=method if layer['labels'] else ''))
            entry = describe(mapped, scene)
            entry['text'] = f"{method}: ΔE2000 {color.delta_e(mapped, method='2000'):.2f}\n{entry['text']}"
            report.append(entry)
            if layer['trace']:
                nothing = 'no rays were cast'
                if runs is None:
                    nothing = 'this version of ColorAide does not tell its steps'
                report.extend(steps['report'] if steps else [{'text': f'{method}: {nothing}'}])
    return {'marks': marks, 'lines': lines, 'report': report}


def seen(color):
    """Check whether there is anyone who could see a color."""

    c = color.convert('xyz-d65')
    # Black has no chromaticity of its own, and there is no such thing as less light than none
    return min(c.coords(nans=False)) > -1e-9 and chromaticity.visible(*c.xy())


def flatten(color, scene):
    """
    Get what there is to know about the flat area that a color is shown on.

    That is where the color is, how large the area is, where a position is in the scene, which color it has, and whether
    it should be shown.
    """

    if scene['view'] == 'cie':
        # Everything else is as bright as the color
        white = color._space.WHITE
        x, y, bright = color.split_chromaticity('xy-1931')

        def find(x, y):
            return Color.chromaticity('xyz-d65', [x, y, bright], 'xy-1931', white=white) if y > 1e-4 else None

        return [x, y], [1.0, 1.0], lambda x, y: spot((x, y), scene, [0.5] * 3)[:3], find, chromaticity.visible

    space, lay = scene['space'], laid(scene)
    axis, at = lay['slices'][scene['cut']['channel']], locate(scene)
    if at is None:
        at = scene['cut']['at'] or 0.0
    channels = [Color.CS_MAP[space].channels[i] for i in lay['order']]
    spans = [max(abs(c.low), abs(c.high)) * 3 for c in channels]
    x, y, z = place(color, space, lay)
    polar = lay['kind'] == 'polar'
    # Nothing is darker than black
    low = -math.inf if lay['kind'] == 'rect' else channels[2].low

    if axis < 0:
        a = at / lay['turn'] * math.tau
        both = not polar or scene['plane']['opposite']
        start, size = [x * math.cos(a) + y * math.sin(a), z], spans[1:]

        def where(u, v):
            return [u * math.cos(a), u * math.sin(a), v]

        def keep(u, v):
            return v >= low and (both or u >= 0)
    elif polar and axis == 1:
        # Unrolled, going around no more than once
        middle = math.atan2(y, x)
        start, size = [middle, z], [math.pi, spans[2]]

        def where(u, v):
            return [at * math.cos(u), at * math.sin(u), v]

        def keep(u, v):
            return v >= low
    else:
        i, k = (n for n in range(3) if n != axis)
        start, size = [(x, y, z)[i], (x, y, z)[k]], [spans[1]] * 2 if polar else [spans[i], spans[k]]

        def where(u, v):
            p = [at] * 3
            p[i], p[k] = u, v
            return p

        def keep(u, v):
            return k != 2 or v >= low

    def get(u, v):
        return unplace(where(u, v), space, lay)

    def real(u, v):
        # Differences can hardly grow anymore far out, so contours may go on well past any color that can be seen
        if not keep(u, v):
            return False
        return seen(get(u, v))

    return start, size, where, get, real


def compare(color, other, options):
    """Get how different two colors are, anything that has no answer being infinitely different."""

    try:
        value = color.delta_e(other, **options) if other else math.inf
    except ArithmeticError:
        return math.inf
    except ValueError:
        # Practically the same color can come out as less than no difference, which there is no root of
        return 0.0 if color.distance(other) < 1e-6 else math.inf
    return value if isinstance(value, float) and math.isfinite(value) else math.inf


def gauge(color, get, middle, size, options):
    """Get what tells how different from a color the one at a position is."""

    def differ(u, v):
        # Too far away is as good as infinitely different
        if any(abs(p - q) > s * 1.0001 for p, q, s in zip((u, v), middle, size)):
            return math.inf
        return compare(color, get(u, v), options)

    return differ


class Surface:
    """
    Everything that is just as different from a color, in all directions.

    Directions are those in `lab-d65`, which has all colors, and no hue that starts over. Colors that nobody can see are
    left out, as differences can hardly grow anymore far out, and might never get there.
    """

    # How far to go, for what has no end in sight, such as colors that are brighter than white
    LIMIT = 300.0

    def __init__(self, color, distance, options):
        """Initialize, `options` being those of the difference."""

        self.color = color
        self.distance = distance
        self.options = options
        self.middle = color.convert('lab-d65').coords(nans=False)
        self.shape = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]

    def at(self, way, far):
        """Get the color that is so far away in some direction."""

        a, b, l = way
        m = self.middle
        return Color('lab-d65', [m[0] + l * far, m[1] + a * far, m[2] + b * far])

    def reach(self, way, guess):
        """Get how far it goes in a direction."""

        goal = self.distance
        low, below, high = 0.0, 0.0, min(max(guess, 1e-3), self.LIMIT)
        above = compare(self.color, self.at(way, high), self.options)
        while above < goal and high < self.LIMIT:
            low, below = high, above
            high = min(high * alg.clamp(goal / above * 1.05 if above else 2.0, 1.1, 2.0), self.LIMIT)
            above = compare(self.color, self.at(way, high), self.options)
        if above > goal:
            for _ in range(24):
                if high - low < high * 1e-3:
                    break
                # Differences grow almost evenly, unless there is none to speak of
                share = alg.clamp((goal - below) / (above - below), 0.02, 0.98) if math.isfinite(above) else 0.5
                middle = low + (high - low) * share
                value = compare(self.color, self.at(way, middle), self.options)
                if abs(value - goal) < goal * 1e-3:
                    high = middle
                    break
                if value < goal:
                    low, below = middle, value
                else:
                    high, above = middle, value
        if not seen(self.at(way, high)):
            low = 0.0
            for _ in range(12):
                middle = (low + high) / 2
                low, high = (middle, high) if seen(self.at(way, middle)) else (low, middle)
            return low
        return high

    def aim(self, around, up):
        """
        Get a direction, and about how far it goes, both `around` and `up` going from 0 to 1.

        Most surfaces are long and flat, so directions are stretched the same way. Otherwise, hardly any would end up at
        the tips.
        """

        a, b = around * math.tau, (up - 0.5) * math.pi
        ball = [math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)]
        spot = [sum(m * v for m, v in zip(row, ball)) for row in self.shape]
        far = math.hypot(*spot)
        return [v / far for v in spot], far

    def fit(self):
        """Find out which way it is stretched, by looking at how far a few directions go, and then a few better ones."""

        spots = [((h + (i % 2) / 2) / 8, (i + 0.5) / 6) for i in range(6) for h in range(8)]
        for _ in range(4):
            ends, total = [], 0.0
            for h, up in spots:
                way, far = self.aim(h, up)
                r = self.reach(way, far)
                # There are more directions than there should be close to the top and bottom
                weight = math.cos((up - 0.5) * math.pi)
                ends.append(([v * r for v in way], weight))
                total += weight
            spread = [[3 * sum(p[i] * p[k] * w for p, w in ends) / total for k in range(3)] for i in range(3)]
            # The root of it is what turns a ball into something that has the same spread. This one leaves up as it is.
            root = [[0.0] * 3 for _ in range(3)]
            for i in range(3):
                for k in range(i + 1):
                    rest = spread[i][k] - sum(root[i][n] * root[k][n] for n in range(k))
                    root[i][k] = math.sqrt(max(rest, 1e-4)) if i == k else rest / root[k][k]
            self.shape = root
        return self


@lru_cache(maxsize=64)
def surface(color, distance, options):
    """Get a surface, both the color and the options being text, so that they can be remembered."""

    return Surface(parse(color), distance, json.loads(options)).fit()


def surfaces(layer, scene):
    """Get what is needed to sample all the surfaces of a layer."""

    steps = layer['resolution'] or STEPS[scene['detail']]
    return {
        **{k: scene[k] for k in SHOWN},
        'surfaces': [(text, d) for text in layer['colors'] if seen(parse(text)) for d in layer['distances']],
        'options': json.dumps({'method': layer['method'], **layer['options']}, sort_keys=True),
        'grid': [steps * 2, SHELLS, steps]
    }


def sample_surfaces(options, start, stop):
    """Sample surfaces the same way as gamuts, one after the other, for a range of what goes around each of them."""

    around, shells, steps = options['grid']
    positions, colors = array('f'), array('f')
    for i in range(start, stop):
        n, h = divmod(i, around)
        shape = surface(*options['surfaces'][n], options['options'])
        ends = []
        for l in range(steps + 1):
            way, far = shape.aim(h / around, l / steps)
            ends.append((way, shape.reach(way, far)))
        for r in range(shells + 1):
            for way, far in ends:
                values = point(shape.at(way, far * r / shells), options)
                positions.extend(values[:3])
                colors.extend(values[3:])
    return positions.tobytes(), colors.tobytes()


def plot_surfaces(layer, scene):
    """Mark the colors that surfaces are around. The surfaces are sampled separately, like gamuts."""

    options = {'method': layer['method'], **layer['options']}
    marks, labels, report = [], [], []
    for text in layer['colors']:
        color = parse(text)
        color.delta_e(color, **options)
        marks.append(mark(color, scene, 9))
        report.append(describe(color, scene))
        if not seen(color):
            report.append({'text': 'There is nothing around it that can be seen'})
        elif layer['labels']:
            for distance in layer['distances']:
                shape, up = Surface(color, distance, options), [0.0, 0.0, 1.0]
                top = shape.at(up, shape.reach(up, distance))
                labels.append({'text': f'{distance:g}', 'point': point(top, scene)})
    return {
        'marks': marks, 'labels': labels, 'report': report, 'tint': shade(layer, 'color', scene),
        'surfaces': surfaces(layer, scene)
    }


def plot_delta_e(layer, scene):
    """Plot where everything is that is just as different from a color."""

    method, options = layer['method'], layer['options']
    if any(d <= 0 for d in layer['distances']):
        raise SceneError("'distances' should be more than 0")
    if scene['view'] == '3d':
        return plot_surfaces(layer, scene)
    marks, labels, report = [], [], []
    lines: list[Any] = []
    for text in layer['colors']:
        color = parse(text)
        # If there is something wrong with the options, this is where it shows
        color.delta_e(color, method=method, **options)
        start, size, where, get, keep = flatten(color, scene)
        differ = gauge(color, get, start, size, {'method': method, **options})
        least = differ(*start)
        away = least > 1e-6 and scene['view'] != 'cie'
        if away:
            start, least = contours.lowest(differ, start, size)
        marks.append(mark(color, scene, 9, shape='pentagon' if away else 'circle'))
        report.append(describe(color, scene))
        if away:
            report.append({'text': f'The slice is at least {least:.3g} away from it'})
        rgb = show(color, scene)
        for distance in layer['distances']:
            found = contours.follow(differ, distance, start, size) if distance > least else []
            parts = [part for points in found for part in contours.clip(points, keep)]
            if not parts:
                report.append({'text': f'Nothing to show is {distance:g} away'})
                continue
            places = [[[*where(*p), *rgb] for p in part] for part in parts]
            lines.extend({'points': points, 'width': 4, 'plain': False} for points in places)
            if layer['labels']:
                # On top, which is where there is the most room between them
                top = max((p for points in places for p in points), key=lambda p: height(p, scene))
                labels.append({'text': f'{distance:g}', 'point': top})
    # It is only used once all layers are known, but has to be a color
    shade(layer, 'color', scene)
    keys = [{'label': f'ΔE {method}', 'color': None}] if layer['labels'] else []
    return {'marks': marks, 'lines': lines, 'labels': labels, 'report': report, 'keys': keys}


def height(point, scene):
    """Get how far up a position on a slice is shown."""

    if scene['view'] == 'cie':
        return point[1]
    lay = laid(scene)
    axis = lay['slices'][scene['cut']['channel']]
    if axis == 2:
        return math.hypot(*point[:2]) if lay['kind'] == 'polar' and not scene['plane']['polar'] else point[1]
    return point[2]


def name_hue(hue):
    """Name a Munsell hue, `0` of a family being the `10` of the one before."""

    family, number = divmod(round(hue / 3.6, 2) % 100, 10)
    return f'{number or 10:g}{HUE_FAMILIES[int(family) - (not number)]}'


def fence(path, places, within):
    """Get the parts of a path that are within a gamut, going exactly as far as it does."""

    def fits(color):
        return not within or color.in_gamut(within, tolerance=0)

    runs: list[Any] = [[]]
    last = None
    for t in places:
        color = path(t)
        inside = fits(color)
        if last is not None and last[1] != inside:
            good, bad = (t, last[0]) if inside else (last[0], t)
            for _ in range(16):
                middle = (good + bad) / 2
                good, bad = (middle, bad) if fits(path(middle)) else (good, middle)
            runs[-1].append(path(good))
        if inside:
            runs[-1].append(color)
        elif runs[-1]:
            runs.append([])
        last = t, inside
    return [run for run in runs if run]


def spread_out(groups):
    """Get how much numbers differ from the average of their group, relative to it, over all groups."""

    off: list[float] = []
    for group in groups:
        middle = sum(group) / len(group)
        off.extend(v / middle - 1 if middle else 0.0 for v in group)
    return math.sqrt(sum(v * v for v in off) / len(off))


def turn_apart(angles):
    """Get the average of angles, and how far each is from it, in degrees."""

    middle = math.degrees(math.atan2(*(sum(f(math.radians(a)) for a in angles) for f in (math.sin, math.cos))))
    return middle, [(a - middle + 180) % 360 - 180 for a in angles]


def score_munsell(layer, scene):
    """
    Measure how far a space is from agreeing with Munsell, all of which is 0 if it does.

    This always uses every hue that there is data for, so that it doesn't depend on what is drawn.
    """

    lay = laid(scene)
    if scene['view'] == 'cie' or lay['kind'] == 'rect' or lay['shell'] or not layer['chroma'] or not layer['value']:
        return []
    within = layer['within']
    black, white = (place(Color(c), scene['space'])[2] for c in ('black', 'white'))
    rings: dict[Any, Any] = {}
    spokes: dict[Any, Any] = {}
    levels, steps = [], []
    for value in dict.fromkeys(layer['value']):
        x, y, z = place(Color('munsell', [0, value, 0]), scene['space'])
        steps.append((z - black) / value)
        level = [z]
        for hue, chroma in product(range(0, 360, 9), dict.fromkeys(layer['chroma'])):
            color = Color('munsell', [hue, value, chroma])
            if within and not color.in_gamut(within, tolerance=0):
                continue
            a, b, c = place(color, scene['space'])
            level.append(c)
            found = math.hypot(a - x, b - y) / chroma, math.degrees(math.atan2(b - y, a - x))
            rings.setdefault((value, chroma), []).append(found[0])
            spokes.setdefault((value, hue), []).append(found)
        levels.append(level)
    if not rings:
        return []

    bends, uneven = [], []
    for value in dict.fromkeys(layer['value']):
        turns = []
        for (v, hue), found in spokes.items():
            if v == value:
                middle, off = turn_apart([a for _, a in found])
                bends.extend(off)
                turns.append((hue, middle))
        if turns:
            # Where hues start doesn't matter, and neither does which way they go
            uneven.extend(min(
                (turn_apart([a - way * h for h, a in turns])[1] for way in (1, -1)),
                key=lambda off: sum(o * o for o in off)
            ))

    def typical(numbers):
        return math.sqrt(sum(n * n for n in numbers) / len(numbers))

    flat = typical([z - sum(level) / len(level) for level in levels for z in level]) / abs(white - black)
    several = len({*layer['chroma']}) > 1
    apart = spread_out([r for r, _ in found] for found in spokes.values())
    scores = [
        ('Chroma around a ring', f'{spread_out(rings.values()):.1%}'),
        ('Chroma from ring to ring', f'{apart:.1%}' if several else ''),
        ('Hue from one to the next', f'{typical(uneven):.1f}°'),
        ('Hue along a line', f'{typical(bends):.1f}°' if several else ''),
        ('Lightness of a value', f'{flat:.1%}'),
        ('Lightness from value to value', f'{spread_out([steps]):.1%}' if len(steps) > 1 else '')
    ]
    return [(name, text) for name, text in scores if text]


def plot_munsell(layer, scene):
    """Plot colors that are evenly spaced according to Munsell."""

    if any(not 0 < v <= 10 for v in layer['value']):
        raise SceneError("'value' should be more than 0, and no more than 10")
    if any(c <= 0 for c in layer['chroma']):
        raise SceneError("'chroma' should be more than 0")
    within = layer['within']
    # Start from red, which with five or ten of them gives the hues that the families are named after
    hues = [(18 + i * 360 / layer['hues']) % 360 for i in range(int(layer['hues']))]
    farthest = max(layer['chroma'], default=0)
    labels, report = [], []
    marks: list[Any] = []
    lines: list[Any] = []
    for n, value in enumerate(layer['value']):
        def get(hue, chroma, value=value):
            return Color('munsell', [hue, value, chroma])

        shown = 0
        if layer['rings']:
            for chroma in layer['chroma']:
                # The data has a hue every 9 degrees, and these include all of them
                runs = fence(lambda h, chroma=chroma: get(h, chroma), [i * 2.25 for i in range(161)], within)
                lines.extend(line(run, scene, 4) for run in runs)
                shown += len(runs)
        for hue in hues:
            # Gray doesn't have a hue, so start right next to it. Otherwise, lines turn to get there in polar spaces.
            steps = [max(farthest * i / 40, 0.01) for i in range(41)] if farthest else []
            runs = fence(lambda c, hue=hue: get(hue, c), steps, within)
            if layer['spokes']:
                lines.extend(line(run, scene, 2) for run in runs)
                shown += len(runs)
            dots = [c for c in layer['chroma'] if not within or get(hue, c).in_gamut(within, tolerance=0)]
            if layer['dots']:
                marks.extend(mark(get(hue, c), scene, 8) for c in dots)
                shown += len(dots)
            if layer['labels'] and runs and not n:
                # Just past the end of what is there
                end = runs[-1][-1]['c'] if layer['spokes'] or not dots else max(dots)
                labels.append({'text': name_hue(hue), 'point': point(get(hue, end + farthest * 0.06), scene)})
        if layer['dots']:
            marks.append(mark(get(0, 0), scene, 8))
        text = f'Value {value:g}' if shown or not within else f'Value {value:g} has nothing that is within {within}'
        report.append({'text': text, 'rgb': show(get(0, 0), scene)})
    scores = score_munsell(layer, scene)
    values = ', '.join(f'{v:g}' for v in layer['value'])
    title = f'Values {values} are' if len(layer['value']) > 1 else f'Value {values} is'
    title = f'{title} this far off from Munsell'
    if scores:
        report.extend({'text': text} for text in (f'{title}:', *(f'{name}: {score}' for name, score in scores)))
    elif layer['scores'] and scene['view'] != 'cie':
        report.append({'text': 'There is nothing that can be scored'})
    return {
        'marks': marks, 'lines': lines, 'labels': labels, 'report': report,
        'scores': {'title': title, 'rows': scores} if layer['scores'] and scores else None
    }


def plot_spectral_locus(layer, scene):
    """Plot the spectral locus and the line of purples that closes it."""

    space = scene['space']
    colors = [Color.from_wavelength(space, w, scale=False) for w in range(360, 781)]
    first, last = util.xyz_to_xyY(CIE_1931_2DEG[360]), util.xyz_to_xyY(CIE_1931_2DEG[780])
    colors.extend(
        Color.chromaticity(
            space,
            [alg.lerp(a, b, i / 49) for a, b in zip(last, first)],
            'xy-1931',
            white=Color.CS_MAP[space].WHITE,
            scale=False
        ) for i in range(50)
    )
    points = []
    for c in colors:
        rgb = c.convert('srgb').fit('srgb-linear', method='scale', max_saturation=True).convert(scene['display'])
        points.append([*place(c, space, laid(scene)), *(alg.clamp(v, 0.0, 1.0) for v in rgb.coords(nans=False))])
    return {'lines': [{'points': points, 'width': 5, 'plain': False}]}


def plot_white_points(layer, scene):
    """Plot white points."""

    whites = [(name, chromaticity.WHITES[name]) for name in layer['whites']]
    return {
        'marks': [
            {'point': spot(xy, scene), 'size': 8, 'shape': 'circle', 'label': name if layer['labels'] else ''}
            for name, xy in whites
        ],
        'report': [{'text': f'{name}: {xy[0]:.5f} {xy[1]:.5f}', 'rgb': spot(xy, scene)[3:]} for name, xy in whites]
    }


def heat(scene, method, temperature, duv=0):
    """Get where something is that glows from being hot."""

    if temperature <= 0:
        raise SceneError('Temperatures should be more than 0')
    return spot(Color.blackbody('xyz-d65', temperature, duv, scale=False, method=method).xy(), scene)


def plot_black_body(layer, scene):
    """Plot the colors of something that gets hotter and hotter, and what is as close as it gets to a temperature."""

    method, duv = layer['method'], layer['duv']
    # Evenly spaced by 1/T, as hardly anything changes between temperatures that are high
    lines = [{'points': [heat(scene, method, 1e6 / m) for m in range(10, 1001, 5)], 'width': 3, 'plain': True}]
    notes = []
    for t in layer['isotherms']:
        start, end = (heat(scene, method, t, d) for d in (-abs(duv), abs(duv)))
        lines.append({'points': [start, end], 'width': 2, 'plain': True})
        if layer['labels']:
            # Below the curve, as wavelengths are named above it
            notes.append({'text': f'{t:g} K', 'from': end[:2], 'at': start[:2]})
    return {'lines': lines, 'notes': notes}


def plot_temperature(layer, scene):
    """Plot temperatures, and how close colors are to one."""

    method, labels = layer['method'], layer['labels']
    marks, lines, report = [], [], []
    for i, t in enumerate(layer['temperatures']):
        duv = layer['duv'][i] if i < len(layer['duv']) else 0
        p = heat(scene, method, t, duv)
        text = f'{t:g} K' + (f', Duv {duv:g}' if duv else '')
        marks.append({'point': p, 'size': 11, 'shape': 'circle', 'label': text if labels else ''})
        report.append({'text': text, 'rgb': p[3:]})
    for name in layer['colors']:
        c = parse(name)
        t, duv = c.cct(method=method)
        text = f'{name}: {t:.0f} K, Duv {duv:.4f}'
        marks.append(mark(c, scene, label=name if labels else ''))
        report.append({'text': text, 'rgb': show(c, scene)})
        if math.isfinite(t) and t > 0:
            closest = heat(scene, method, t)
            marks.append({'point': closest, 'size': 7, 'shape': 'circle', 'label': f'{t:.0f} K' if labels else ''})
            lines.append({'points': [point(c, scene), closest], 'width': 2, 'plain': True})
    return {'marks': marks, 'lines': lines, 'report': report}


def plot_dominant_wavelength(layer, scene):
    """Plot lines from one side of the spectral locus to the other, going through a color and a white point."""

    marks, lines, report = [], [], []
    labels = layer['labels']
    entries = [(name, parse(name)) for name in layer['colors']]
    entries.extend((f'{w:g} nm', Color.from_wavelength('xyy', w, scale=False)) for w in layer['wavelengths'])
    for i, (name, c) in enumerate(entries):
        white = chromaticity.WHITES[layer['white']] if layer['white'] else c.white('xy-1931')
        single = i >= len(layer['colors'])
        (wave, near, _), (_, far, _) = c.wavelength(white=white), c.wavelength(white=white, complementary=True)
        if not single:
            marks.append(mark(c, scene, label=name if labels else ''))
        if not math.isfinite(wave):
            report.append({'text': f'{name} is achromatic, it has no dominant wavelength', 'rgb': show(c, scene)})
            continue
        other = c.wavelength(white=white, complementary=True)[0]

        def tell(w):
            # Purples don't have a wavelength
            return f'{w:.0f} nm' if w > 0 else 'purple'

        # For a purple, both are the wavelength on the other side, only that one of them is negative
        sides = [(near, tell(wave)), (far, tell(other if wave > 0 else -wave))]
        for xy, text in sides:
            marks.append({'point': spot(xy, scene), 'size': 8, 'shape': 'circle', 'label': text if labels else ''})
        marks.append({'point': spot(white, scene), 'size': 7, 'shape': 'circle', 'label': ''})
        lines.append({
            'points': [spot(near, scene), *([] if single else [point(c, scene)]), spot(white, scene), spot(far, scene)],
            'width': 2,
            'plain': True
        })
        report.append({
            'text': f'{name}: dominant {sides[0][1]}, complementary {sides[1][1]}', 'rgb': spot(near, scene)[3:]
        })
    return {'marks': marks, 'lines': lines, 'report': report}


# Every layer there is, in the order that they are offered
LAYERS: dict[str, Layer] = {
    'gamut': Layer(
        plot_gamut, SOLID,
        {
            'gamut': ('choice', 'srgb', 'gamuts'),
            'style': ('choice', 'solid', 'styles'),
            'face': ('bool', False),
            'opacity': ('unit', 1),
            'color': ('shade', ''),
            'within': ('choice', '', 'limits'),
            'lightness': ('numbers', []),
            'luminance': ('numbers', []),
        },
        # In 2D, a wire with a face would be the same as a solid
        only={
            'face': ['3d'], 'within': ['3d', '2d'], 'lightness': ['cie'], 'luminance': ['cie'], 'casing': ['cie']
        },
        solid=True
    ),
    # In 2D, a slice is all there is
    'slice': Layer(
        plot_slice, ['3d'],
        {
            'gamut': ('choice', 'srgb', 'gamuts'),
            'channel': ('text', ''),
            'at': ('number?', None),
            'through': ('text', ''),
            'opacity': ('unit', 1),
            'color': ('shade', ''),
            'within': ('choice', '', 'limits'),
        },
        solid=True
    ),
    'colors': Layer(
        plot_colors, SOLID,
        {
            'colors': ('colors', ['red', 'lime', 'blue']),
            'connect': ('bool', False),
            'labels': ('bool', False),
        },
        points=True
    ),
    'interpolate': Layer(
        plot_interpolate, [*SOLID, 'channels'],
        {
            'colors': ('colors', ['blue', 'yellow']),
            'space': ('choice', 'oklab', 'any-space'),
            'method': ('choice', 'linear', 'interpolations'),
            'hue': ('choice', 'shorter', 'hues'),
            'easing': ('easing', ''),
            'extrapolate': ('bool', False),
            'range': ('range', None),
            'steps': ('count', 0),
            'at': ('numbers', []),
            'options': ('options', {}),
            'labels': ('bool', False),
        },
        only={'labels': SOLID},
        points=True
    ),
    'mix': Layer(
        plot_mix, SOLID,
        {
            'colors': ('colors', ['orange', 'purple', 'white']),
            'weights': ('weights', [3, 2, 1]),
            'space': ('choice', 'oklab', 'any-space'),
            'method': ('choice', 'linear', 'interpolations'),
            'hue': ('choice', 'shorter', 'hues'),
            'pairs': ('bool', True),
            'options': ('options', {}),
            'labels': ('bool', False),
        },
        points=True
    ),
    'average': Layer(
        plot_average, SOLID,
        {
            'colors': ('colors', ['red', 'yellow', 'blue']),
            'weights': ('weights', []),
            'space': ('choice', 'oklab', 'any-space'),
            'options': ('options', {}),
            'labels': ('bool', False),
        },
        points=True
    ),
    'harmony': Layer(
        plot_harmony, SOLID,
        {
            'color': ('text', 'orange'),
            'name': ('choice', 'triad', 'harmonies'),
            'space': ('choice', 'oklch', 'solid-spaces'),
            'within': ('choice', '', 'limits'),
            'spokes': ('bool', False),
            'options': ('options', {}),
            'labels': ('bool', False),
        },
        points=True
    ),
    'gamut-map': Layer(
        plot_gamut_map, SOLID,
        {
            'colors': ('colors', ['color(display-p3 0 1 0)']),
            'gamut': ('choice', 'srgb', 'gamuts'),
            'methods': ('choices', ['raytrace'], 'methods'),
            'path': ('bool', False),
            'trace': ('bool', False),
            'options': ('options', {}),
            'labels': ('bool', True),
        },
        points=True
    ),
    'mapped': Layer(
        plot_mapped, ['2d'],
        {
            'gamut': ('choice', 'srgb', 'gamuts'),
            'method': ('choice', 'raytrace', 'methods'),
            'options': ('options', {}),
            'opacity': ('unit', 1),
        },
        lines=False,
        fills=True
    ),
    'gamut-sweep': Layer(
        plot_gamut_sweep, ['mapping'],
        {
            'color': ('text', 'oklch(70% 0.25 0)'),
            'space': ('choice', 'oklch', 'any-space'),
            'channel': ('text', 'h'),
            'range': ('range', None),
            'gamut': ('choice', 'srgb', 'gamuts'),
            'methods': ('choices', ['clip', 'minde-chroma', 'raytrace'], 'methods'),
            'options': ('options', {}),
            'shift': ('bool', True),
            'difference': ('choice', '2000', 'differences'),
        }
    ),
    'delta-e': Layer(
        plot_delta_e, SOLID,
        {
            'colors': ('colors', ['#5080c0']),
            'method': ('choice', '2000', 'differences'),
            'distances': ('numbers', [5, 10, 20]),
            'style': ('choice', 'solid', 'styles'),
            'face': ('bool', False),
            'opacity': ('unit', 0.4),
            'resolution': ('steps?', None),
            'color': ('shade', ''),
            'options': ('options', {}),
            'labels': ('bool', True),
        },
        only={'style': ['3d'], 'face': ['3d'], 'opacity': ['3d'], 'resolution': ['3d']},
        points=True,
        contours=True,
        follows=True,
        through=lambda layer: layer['colors'],
        surfaces=surfaces
    ),
    'munsell': Layer(
        plot_munsell, SOLID,
        {
            'value': ('numbers', [5]),
            'chroma': ('numbers', [2, 4, 6, 8]),
            'hues': ('count', 10),
            'rings': ('bool', True),
            'spokes': ('bool', True),
            'dots': ('bool', False),
            'within': ('choice', 'macadam-limits', 'limits'),
            'labels': ('bool', True),
            'scores': ('bool', False),
        },
        # Chromaticities are not from the space that would be measured
        only={'scores': ['3d', '2d']},
        points=True,
        through=lambda layer: [f'color(--munsell 0 {v} 0)' for v in layer['value']]
    ),
    'reflectance': Layer(
        plot_reflectance, ['reflectance'],
        {
            'colors': ('colors', ['orange']),
            'parts': ('bool', False),
            'steps': ('count', 0),
            'at': ('numbers', []),
        },
        only={'casing': ['reflectance']}
    ),
    'easing': Layer(
        plot_easing, ['easing'],
        {
            'easing': ('easing', 'ease'),
            'handles': ('bool', True),
            'extrapolate': ('bool', False),
        }
    ),
    'spectral-locus': Layer(plot_spectral_locus, ['3d', '2d']),
    'white-points': Layer(
        plot_white_points, ['cie'],
        {
            'whites': ('choices', ['D50', 'D65'], 'whites'),
            'labels': ('bool', True),
        },
        lines=False,
        points=True
    ),
    'black-body': Layer(
        plot_black_body, ['cie'],
        {
            'isotherms': ('numbers', [1000, 1500, 2000, 3000, 4000, 6000, 10000]),
            'duv': ('number', 0.03),
            'method': ('choice', 'robertson-1968', 'temperatures'),
            'labels': ('bool', True),
        }
    ),
    'temperature': Layer(
        plot_temperature, ['cie'],
        {
            'temperatures': ('numbers', [6500]),
            'duv': ('numbers', []),
            'colors': ('colors', []),
            'method': ('choice', 'robertson-1968', 'temperatures'),
            'labels': ('bool', True),
        },
        points=True
    ),
    'dominant-wavelength': Layer(
        plot_dominant_wavelength, ['cie'],
        {
            'colors': ('colors', ['cyan']),
            'wavelengths': ('numbers', []),
            'white': ('choice', '', 'own-white'),
            'labels': ('bool', True),
        },
        points=True
    ),
}


def tidy(result):
    """Drop what cannot be drawn, breaking lines where they lose a point."""

    def finite(p):
        return all(math.isfinite(v) for v in p)

    lines = []
    for entry in result.get('lines', []):
        run = []
        for p in [*entry['points'], [math.nan]]:
            if finite(p):
                run.append(p)
                continue
            if len(run) > 1:
                lines.append({**entry, 'points': run})
            run = []
    marks = [m for m in result.get('marks', []) if finite(m['point'])]
    empty: dict[str, Any] = {'report': [], 'tint': None, 'regions': [], 'notes': [], 'labels': [], 'keys': []}
    empty['scores'] = empty['edge'] = None
    return {**empty, **result, 'marks': marks, 'lines': lines}


def plot(scene):
    """Plot every layer of a normalized scene. A layer that fails doesn't take the others down with it."""

    plots = []
    for layer in scene['layers']:
        if not layer['visible']:
            plots.append(tidy({}))
            continue
        kind = LAYERS[layer['type']]
        views = kind.views
        if scene['view'] not in views:
            text = f'Only shown in {TITLES[views[0]]}' if len(views) == 1 else f"Not shown in {TITLES[scene['view']]}"
            if (layer['type'], scene['view']) == ('spectral-locus', 'cie'):
                text = 'Already part of a CIE diagram'
            plots.append(tidy({'report': [{'text': text}]}))
            continue
        try:
            stroke, edge = (shade(layer, name, scene) for name in ('stroke', 'edge'))
            result = tidy(kind.plot(layer, scene))
            if stroke:
                for entry in result['lines']:
                    # Rays already have colors that say what they are
                    entry['tint'] = entry.get('tint') or stroke
            result['edge'] = edge
            plots.append(result)
        except Exception as e:
            # Options are handed to ColorAide as is, so anything can come back
            plots.append({**tidy({}), 'error': str(e) or type(e).__name__})
    for p, layer in zip(plots, scene['layers']):
        p['thickness'] = scene['thickness'] * layer.get('thickness', 1)
        p['casing'] = scene['casing'] or layer.get('casing', False)
    background = tell(parse(scene['background']), scene) if scene['background'] else None
    # The color that the camera looks at, if not at the middle
    focus = scene['camera']['focus']
    diagram = None
    colors = cycle(PALETTE[scene['theme']])
    if scene['view'] == 'cie':
        chart, white = scene['diagram']['chromaticity'], chromaticity.WHITES[scene['diagram']['white']]
        name, axes = chromaticity.STANDARD.get(chart) or (
            chart, [str(Color.CS_MAP[chart].channels[i]) for i in Color.CS_MAP[chart].indexes()[1:]]
        )
        diagram = {
            'name': f'{name}, 2° observer', 'axes': axes, 'locus': chromaticity.locus(chart, white, scene['display'])
        }
        regions = [r for p in plots for r in p['regions']]
        if len(regions) > 1:
            for r in regions:
                r['color'] = r['color'] or tell(parse(next(colors)), scene)
    tell_methods(scene, plots, colors)
    return {
        'scene': scene,
        'plots': plots,
        'diagram': diagram,
        'table': filters.table(chromaticity.LINEAR[scene['display']], scene['filter']) if diagram else None,
        'chart': graph(plots, scene) if scene['view'] in CHARTS else None,
        'background': background,
        'at': locate(scene),
        'layout': laid(scene) if scene['view'] == '2d' else None,
        'focus': place(parse(focus), scene['space']) if focus and scene['view'] == '3d' else None
    }


def tell_methods(scene, plots, colors):
    """Give contours of different layers different colors, and only then say which is which."""

    contours = [(layer, p) for layer, p in zip(scene['layers'], plots) if LAYERS[layer['type']].contours]
    drawn = [(layer, p) for layer, p in contours if p['lines']]
    for _, p in contours:
        if len(drawn) < 2 or not p['lines']:
            # There is nothing to tell apart, or nothing to see
            p['keys'] = []
    for layer, p in drawn:
        color = shade(layer, 'color', scene)
        if color is None and len(drawn) > 1:
            color = tell(parse(next(colors)), scene)
        for entry in p['lines']:
            entry['tint'] = color
        for key in p['keys']:
            key['color'] = color


def info():
    """Describe everything that is available."""

    def fields(group):
        return {
            name: {'kind': kind, 'default': default, 'choices': choices[0] if choices else None}
            for name, (kind, default, *choices) in group.items()
        }

    return {
        'spaces': SPACES,
        'choices': CHOICES,
        'detail': DETAIL,
        'steps': STEPS,
        'fields': fields(SCENE),
        'camera': fields(CAMERA),
        'cut': fields(CUT),
        'plane': fields(PLANE),
        'diagram': fields(DIAGRAM),
        'filter': fields(FILTER),
        'views': {
            **{name: layer.views for name, layer in LAYERS.items()},
            **{f'{name}.{field}': views for name, layer in LAYERS.items() for field, views in layer.only.items()}
        },
        'charts': CHARTS,
        'starter': normalize(STARTER),
        'layers': {name: fields(layer.fields) for name, layer in LAYERS.items()},
        # What the window has to know about layers
        'traits': {
            name: {'solid': layer.solid, 'fills': layer.fills, 'follows': layer.follows}
            for name, layer in LAYERS.items()
        }
    }
