"""Turn colors into positions, and into what is drawn there: points, lines, solids, surfaces, and slices."""
import json
import math
from array import array
from functools import lru_cache
from itertools import pairwise
from typing import Any
from coloraide import algebra as alg
from coloraide import util
from coloraide.gamut import pointer
from coloraide.spaces import HSLish, HSVish, RGBish
from coloraide.spectrum import wavelength_to_color
from .color import Color
from .fields import DETAIL, LAYERS, SPACES, parse
from . import chromaticity, filters

# Hue and saturation are lost at the very ends of a solid, so stay a hair away from them
EPS = 1e-7
# How far black and white have to be for a color to still have a saturation. Any closer, and it counts as achromatic.
FAINT = 1e-5
# Spaces with a cube root make a lot out of very little light, so to get to their black, it has to be far closer to it
DARK = 1e-12
# Positions are sent as 32 bit floats, anything beyond what those can hold is as good as infinite
LARGEST = 3.4e38
WHITE = Color.CS_MAP['xyz-d65'].WHITE
# Luminance of the white that everything is relative to, in cd/m²
SDR = 203

# Number of steps from top to bottom of a surface that has everything that is just as different from a color
STEPS = {'draft': 16, 'normal': 28, 'fine': 48}
# Its cells outward. Colors hardly change on the way, so a few are enough to fill in a cut.
SHELLS = 4
# What decides how colors are shown
SHOWN = ('space', 'display', 'fit', 'fit-options', 'filter')
# How many steps there are across and up if all of a slice is mapped
GRID = {'draft': (120, 90), 'normal': (320, 240), 'fine': (400, 300)}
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


# ---- Colors to positions ----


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
    axis = lay['slices'].get(channel, 3)
    if axis < 0:
        return (math.atan2(position[1], position[0]) % math.tau) / math.tau * lay['turn']
    return math.hypot(*position[:2]) if axis == 3 or (lay['kind'] == 'polar' and axis == 1) else position[axis]


# ---- How colors are shown ----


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


def gather(hue):
    """
    Move a hue closer to the nearest corner of a cube, which is every 60 degrees, if it is no more than 15 away.

    In spaces such as Oklab, surfaces can bend a lot right next to their edges, and more so for dark colors. What is
    halfway between two corners is a lot more even, and wires, which are 15 degrees apart, stay where they are.
    """

    corner = round(hue / 60) * 60
    away = abs(hue - corner) / 15
    return hue if away >= 1 else corner + math.copysign(15 * away ** 1.5, hue - corner)


def seed(gamut, h, r, l, count):
    """Get the color at a position in a gamut's lattice. All positions are from 0 to 1, `count` being the hues."""

    hue = h * 360
    l = alg.clamp(l, DARK, 1 - EPS)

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
    rgb = Color.CS_MAP['hsl'].to_base([gather(hue), r, l])
    if not isinstance(cs, RGBish):
        rgb = [alg.lerp(c.low, c.high, v) for c, v in zip(cs.channels, rgb)]
    return Color(gamut, rgb)


@lru_cache(maxsize=64)
def boost(gamut, peak):
    """Get how many times more light there has to be in a gamut for its white to have a luminance."""

    # Some have a white that is far brighter than that of SDR already, which has to be brought down. Real surfaces are
    # never white, so there it is the white that they are relative to. Channels of paint go from white to black.
    ends = [seed(gamut, 0, 0, l, 1).convert('xyz-d65')['y'] for l in (0, 1)] if gamut in Color.CS_MAP else [1]
    return peak / SDR / max(ends)


def sample(options, start, stop):
    """
    Sample a gamut's lattice for a range of hues, returning the bytes of the positions and the colors.

    Points that are not wanted, or that a color space cannot resolve, are NaN.
    """

    hues, radii, lights = DETAIL[options['detail']]
    space, gamut, full, within = options['space'], options['gamut'], options['full'], options.get('within')
    more = boost(gamut, options['peak']) if options.get('peak') else 1
    shell = SPACES[space]['shell']
    nothing = [math.nan] * 6
    lay = laid(options)
    whole = lay.get('flat') == 'free'
    # Whether there are colors that are as saturated as can be all the way to black or white
    saturated = isinstance(Color.CS_MAP[space], (HSLish, HSVish))
    bounds = [Color.CS_MAP[space].channels[i] for i in lay['order']]

    def resolve(h, r, l):
        if shell and l in (0, lights):
            # White has no hue, so all of it would end up in one place, and be drawn over what is on that side
            r, l = radii, alg.clamp(l / lights, FAINT, 1 - FAINT) * lights
        r = max(r / radii, 1e-4) if shell else r / radii
        if whole:
            # Channels that have nothing to do with each other form a cube, whatever the gamut
            cube = Color.CS_MAP['hsl'].to_base([h / hues * 360, r, alg.clamp(l / lights, EPS, 1 - EPS)])
            spot = [alg.lerp(c.low, c.high, v) for c, v in zip(bounds, cube)]
            return point(unplace(spot, space, lay), options)
        try:
            color = seed(gamut, h / hues, r, l / lights, hues)
            if more != 1:
                color = Color('xyz-d65', [v * more for v in color.convert('xyz-d65').coords(nans=False)])
            if within in Color.GAMUT_MAP:
                # These are relative to the white of the color, which has to be the one that they are shown with
                color = color.convert('xyz-d65', norm=False)
            if within and not color.in_gamut(within, tolerance=0):
                color.fit(within, method=options['fit'], **options['fit-options'])
            values = point(color, options)
        except (ValueError, ArithmeticError):
            return nothing
        if saturated and r and l in (0, lights) and not any(values[:2]):
            # Otherwise, it would end in a tip
            return resolve(h, r * radii, alg.clamp(l / lights, FAINT, 1 - FAINT) * lights)
        return values if all(abs(v) <= LARGEST for v in values) else nothing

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


# ---- Slices of which every color is mapped ----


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
        equal = flat or (scene['proportions'] == 'true' and not (polar and axis >= 0))
        # What is left of a color wheel is never stretched
        if plane['x'] and plane['y'] and equal and (not plane['stretch'] or (flat and polar)):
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


# ---- Points and lines ----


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


# ---- What is just as different from a color ----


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


def height(point, scene):
    """Get how far up a position on a slice is shown."""

    if scene['view'] == 'cie':
        return point[1]
    lay = laid(scene)
    axis = lay['slices'][scene['cut']['channel']]
    if axis == 2:
        return math.hypot(*point[:2]) if lay['kind'] == 'polar' and not scene['plane']['polar'] else point[1]
    return point[2]
