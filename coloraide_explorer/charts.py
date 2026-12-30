"""Everything that is in charts: the layers that only charts have, and what they are drawn on."""
import json
import math
from functools import lru_cache
from itertools import pairwise
from typing import Any
from coloraide import algebra as alg
from coloraide import util
from coloraide.spectrum import wavelength_to_color
from .color import Color
from .fields import CHARTS, SceneError, parse
from .geometry import PALETTE, shine, show, tell
from . import curves

# How far interpolations go if they are extrapolated, which is the same as what easings show
BEYOND = (-0.5, 1.5)
# How many colors there are in a row
SWEEP = 240
# The luminance that colors get brighter from, as there is little to see of anything darker
DIM = 10
# How many positions a tone curve has for every time that luminance is ten times as much
TONE_STEPS = 150
# Charts with curves that may be the same, apart from those with a name for every layer
SHARED = ('mapping', 'contrast', 'tone-curve', 'tone-mapping')
# Curves do without white, black, and gray, as those are used for text, and for what others are compared to
CURVES = {theme: [c for c in colors if not Color(c).is_achromatic()] for theme, colors in PALETTE.items()}


# ---- Positions along a line ----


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


# ---- Layers ----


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


def match_rows(layer, scene):
    """Get all layers that are shown like this one, all of which need to have the same thing across."""

    shown = [la for la in scene['layers'] if la['type'] == layer['type'] and la['visible']]
    if get_row(layer)[1:] != get_row(shown[0])[1:]:
        raise SceneError('Every row needs the same space, channel, and range as the first')
    if not layer['methods']:
        raise SceneError('There needs to be at least one method')
    return shown


def name_rows(scene):
    """Name everything that rows are mapped with, layers by what is different about them."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == 'gamut-sweep']
    differ = [n for n in ('gamut', 'color', 'options') if any(la[n] != layers[0][1][n] for _, la in layers)]
    names, count = {}, 0
    for i, layer in layers:
        extra = [
            ', '.join(f'{k}: {v}' for k, v in layer[n].items()) if n == 'options' else layer[n] for n in differ
        ]
        if layer['title'] and len(layers) > 1:
            extra = [layer['title']]
        for method in layer['methods']:
            # Colors stay with a method when other layers are hidden
            names[i, method] = count, ', '.join([method, *(e for e in extra if e)])
            count += 1
    return names


def find_hue(space):
    """Get which channel is the hue, if there is one, and how much a full turn is."""

    cs: Any = Color.CS_MAP[space]
    hue = cs.hue_index() if cs.is_polar() else None
    return hue, None if hue is None else cs.channels[hue].high


def compare(colors, mapped, before, space, shift):
    """Get the values of every channel of what colors were turned into, or how much they shifted, and the shifts."""

    hue, _ = find_hue(space)
    moved = curves.shifts(colors, mapped, space)
    if shift:
        return moved, moved
    values = curves.channels(mapped, space)[:-1]
    if hue is not None:
        # Stay next to the original instead of jumping to the other end
        values[hue] = [v if None in (a, b) else a + b for v, a, b in zip(values[hue], before[hue], moved[hue])]
    return values, moved


def describe_turn(moved, space):
    """Say how far hues shift at most, if there are any."""

    hue, turn = find_hue(space)
    if hue is None:
        return ''
    most = max((abs(v) for v in moved[hue] if v is not None), default=0)
    return f'\n{space} hue shifts by up to {most / turn * 360:.3g}°'


def plot_gamut_sweep(layer, scene):
    """Plot what each method makes of a row of colors."""

    shown = match_rows(layer, scene)
    first = shown[0]
    row = get_row(layer)
    names = name_rows(scene)
    index = next(n for n, la in enumerate(scene['layers']) if la is layer)
    space, gamut = scene['space'], layer['gamut']
    colors = sweep(*row)
    across = [c[layer['channel']] for c in colors]
    before = curves.channels(colors, space)[:-1]
    lines: list[Any] = []
    strips, report = [], []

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
        values, moved = compare(colors, mapped, before, space, first['shift'])
        apart = [a.delta_e(b, method=first['difference']) for a, b in zip(colors, mapped)]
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
        report.append({'text': text + describe_turn(moved, space)})
    return {'curves': lines, 'strips': strips, 'report': report}


def reaches(across, values, level):
    """Get where values are at least as far from 0 as a level, from where to where."""

    runs: list[Any] = []
    last = None
    for x, v in zip(across, values):
        over = abs(v) - level
        if last is not None and (over >= 0) != (last[1] >= 0):
            edge = alg.lerp(last[0], x, last[1] / (last[1] - over))
            if over >= 0:
                runs.append([edge, x])
            else:
                runs[-1][1] = edge
        elif over >= 0:
            if last is None:
                runs.append([x, x])
            runs[-1][1] = x
        last = x, over
    return runs


def get_peaks(layer):
    """Get the luminance of the source, the target, and SDR white."""

    white = layer['white']
    peaks = layer['source'], white if layer['target'] is None else layer['target'], white
    if min(peaks) <= 0:
        raise SceneError("'source', 'target', and 'white' should be more than 0")
    return peaks


def name_tones(scene, kind):
    """Name every way that layers of a kind tone map, by what is different about them."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == kind]
    names: dict[Any, Any] = {}
    if not layers:
        return names
    differ = [
        n for n in ('color', 'source', 'target', 'white', 'options', 'fitted')
        if any(la.get(n) != layers[0][1].get(n) for _, la in layers)
    ]
    several = {n: len({v for _, la in layers for v in la.get(n, [])}) > 1 for n in ('methods', 'apply')}

    def words(layer, name):
        value = layer[name]
        if name == 'options':
            return ', '.join(f'{k}: {v}' for k, v in value.items())
        if name == 'fitted':
            return '' if value else 'not fitted'
        if name == 'target' and value is None:
            value = layer['white']
        return value if name == 'color' else f'{name} {value:g}'

    def add(key, *parts):
        # Colors stay with what they are for when other layers are hidden
        names[key] = len(names), ', '.join(filter(None, parts))

    # In a chart, a title says what is different. Everywhere else, it is points that are named, and not layers.
    titled = kind != 'tone-map' and len(layers) > 1
    for i, layer in layers:
        extra = [words(layer, n) for n in differ]
        only = [words(layer, n) for n in differ if n in ('color', 'white')]
        if titled and layer['title']:
            extra = only = [layer['title']]
        if layer.get('fitted'):
            add((i, None, None), 'only fit', *only)
        for method in layer['methods']:
            for apply in layer.get('apply', [None]):
                own = [method] if several['methods'] or not several['apply'] else []
                if several['apply']:
                    own.append(apply)
                blend = layer['blend'] if apply == 'max' else 0
                add((i, method, apply), ' '.join(own), f'blend {blend:g}' if blend else '', *extra)
    return names


def plot_tone_curve(layer, scene):
    """Plot what luminance is turned into."""

    source, target, white = get_peaks(layer)
    names = name_tones(scene, 'tone-curve')
    index = next(n for n, la in enumerate(scene['layers']) if la is layer)
    # As far as anyone could want to look, the peak being where it stops
    across = sorted({*(10 ** (i / TONE_STEPS) for i in range(-3 * TONE_STEPS, 5 * TONE_STEPS + 1)), white, source})
    lines: list[Any] = []
    dots: list[Any] = []
    report = []
    for method in dict.fromkeys(layer['methods']):
        series, label = names[index, method, None]
        values = []
        for v in across:
            # A gray is the same no matter what the curve is applied to
            gray: Any = Color('rec2100-linear', [v / white] * 3)
            values.append(gray.tonemap(source, target, white=white, method=method, **layer['options'])[0] * white)
        lines.append({
            'panel': 0, 'x': across, 'y': values, 'series': series, 'label': label, 'row': f'{series}', 'width': 3
        })
        found = dict(zip(across, values))
        dots.extend({'panel': 0, 'x': v, 'y': found[v], 'color': None, 'size': 8} for v in (white, source))
        dark = next((a for a, b in zip(across, values) if b < a * 0.99), None)
        text = f'{label}: SDR white becomes {found[white]:.3g} cd/m², {found[white] / white:.0%} of what it was'
        if dark is not None:
            text += f'\nDarker by more than 1% from {dark:.2g} cd/m²'
        report.append({'text': text})
    return {'curves': lines, 'dots': dots, 'report': report}


def measure(text, white):
    """Get the channels of a color in linear light, and the luminance of the brightest one."""

    channels = [0.0 if math.isnan(v) else v for v in parse(text).convert('rec2100-linear')[:-1]]
    return channels, max(channels) * white


def brighten(layer, text, count=SWEEP, least=DIM):
    """
    Get a row of colors that only differ in how bright they are, and the luminance of their brightest channel.

    Without a range, it starts at `least`, no matter how bright the source is, unless the color is darker.
    """

    source, _, white = get_peaks(layer)
    start, peak = measure(text, white)
    if peak <= 0:
        raise SceneError(f"'{text}' is black, which can't get any brighter")
    # The color itself is always a part of it
    low, high = layer['range'] or (min(least, peak, source / 10), max(source, peak))
    if low <= 0:
        raise SceneError("'range' should start at more than 0")
    across = [low * (high / low) ** (i / count) for i in range(count + 1)]
    return across, [Color('rec2100-linear', [c / peak * v for c in start]) for v in across]


def check_ways(layer):
    """Check that there is a way to tone map."""

    if not layer['methods'] or not layer['apply']:
        raise SceneError("There needs to be at least one of 'methods', and of 'apply'")


def darken(colors, layer, method, apply):
    """Tone map colors in one of the ways that a layer has."""

    source, target, white = get_peaks(layer)
    options = {'apply': apply, 'blend': layer['blend'], **layer['options']}
    return [c.clone().tonemap(source, target, white=white, method=method, **options) for c in colors]


def plot_tone_sweep(layer, scene):
    """Plot what tone mapping makes of a color that is getting brighter."""

    check_ways(layer)
    shown = [la for la in scene['layers'] if la['type'] == layer['type'] and la['visible']]
    names = name_tones(scene, layer['type'])
    index = next(n for n, la in enumerate(scene['layers']) if la is layer)
    shift = shown[0]['shift']
    space, display = scene['space'], scene['display']
    across, colors = brighten(layer, layer['color'])
    before = curves.channels(colors, space)[:-1]
    lines: list[Any] = []
    strips: list[Any] = []
    report: list[Any] = []

    def original(la):
        return la['color'], la['white'], la['range'] or la['source']

    earlier = shown[:next(n for n, la in enumerate(shown) if la is layer)]
    if not any(original(la) == original(layer) for la in earlier):
        name = f"original, {layer['color']}" if len({la['color'] for la in shown}) > 1 else 'original'
        away = [not c.in_gamut(display) for c in colors]
        strips.append({
            'x': across, 'colors': [None if out else show(c, scene) for c, out in zip(colors, away)],
            'outside': away, 'label': name, 'series': -1
        })
        if not shift:
            lines.extend(
                {
                    'panel': n, 'x': across, 'y': v, 'series': -1, 'label': name, 'row': f'{index}', 'width': 2,
                    'dash': True
                } for n, v in enumerate(before)
            )

    ways: list[Any] = [(None, None)] if layer['fitted'] else []
    ways.extend((m, a) for m in dict.fromkeys(layer['methods']) for a in dict.fromkeys(layer['apply']))
    for method, apply in ways:
        series, label = names[index, method, apply]
        mapped = colors
        if method:
            mapped = darken(colors, layer, method, apply)
        away = [not c.in_gamut(display) for c in mapped]
        strips.append({
            'x': across, 'colors': [show(c, scene) for c in mapped], 'outside': away, 'label': label, 'series': series
        })
        if layer['fitted']:
            mapped = [c.clone().fit(display, method=scene['fit'], **scene['fit-options']) for c in mapped]
        values, moved = compare(colors, mapped, before, space, shift)
        lines.extend(
            {
                'panel': n, 'x': across, 'y': v, 'series': series, 'label': label, 'row': f'{index}|{method}|{apply}',
                'width': 2.5
            } for n, v in enumerate(values)
        )
        text = f'{label}: {sum(away) / len(away):.0%} outside {display}'
        if layer['fitted']:
            text += ' before fitting'
        report.append({'text': text + describe_turn(moved, space)})
    return {'curves': lines, 'strips': strips, 'report': report}


def plot_contrast(layer, scene):
    """Plot how much a row of colors stands out from a background, according to each method."""

    shown = match_rows(layer, scene)
    levels = layer['levels']
    for method, level in levels.items():
        if method not in Color.CONTRAST_MAP:
            raise SceneError(f"There is no contrast '{method}', only: {', '.join(sorted(Color.CONTRAST_MAP))}")
        if not isinstance(level, (int, float)) or isinstance(level, bool) or not 0 < level < math.inf:
            raise SceneError(f"The level of '{method}' should be a number that is more than 0, not {level!r}")
    background = parse(layer['background'])
    row = get_row(layer)
    channel = layer['channel']
    colors = sweep(*row)
    across = [c[channel] for c in colors]
    series: Any
    series, name = name_contrasts(scene)[next(n for n, la in enumerate(scene['layers']) if la is layer)]
    panels = panel_methods(shown)

    # What layers have in common is only there once, and what is different about them says which curves are theirs
    before = shown[:next(n for n, la in enumerate(shown) if la is layer)]
    rows = len({la['color'] for la in shown}) > 1
    grounds = len({la['background'] for la in shown}) > 1 or not rows
    strips: list[Any] = []
    # Without anything to tell apart, there is no need to say which curve is whose
    own = series if len(shown) > 1 else None
    if grounds or not before:
        strips.append({
            'x': [across[0], across[-1]], 'colors': [show(background, scene)] * 2, 'outside': None,
            'label': name if grounds else 'background', 'series': own if grounds else None
        })
    away = [not c.in_gamut(scene['display']) for c in colors]
    if rows or not before:
        strips.append({
            'x': across, 'colors': [None if out else show(c, scene) for c, out in zip(colors, away)], 'outside': away,
            'label': 'text' if grounds else name, 'series': None if grounds else own
        })
    # What is shared comes first
    strips.sort(key=lambda s: (s['series'] is not None, s['label'] != 'text'))

    lines: list[Any] = []
    guides: list[Any] = []
    report = []
    for method in dict.fromkeys(layer['methods']):
        # The color that is asked is the text, which some methods treat differently
        values = [c.contrast(background, method=method) for c in colors]
        panel = panels.index(method)
        lines.append({
            'panel': panel, 'x': across, 'y': values, 'series': series, 'label': name,
            'row': f'{series}', 'width': 2.5
        })
        text = f'{method}: {min(values):.3g} to {max(values):.3g}'
        level = levels.get(method)
        if level is not None:
            # Light text on something dark is negative for some
            sides = [s for s, there in ((1, max(values) > 0), (-1, min(values) < 0)) if there]
            guides.extend(
                {'panel': panel, 'points': [[across[0], s * level], [across[-1], s * level]], 'series': -1}
                for s in sides
            )
            runs = ', '.join(f'{a:.3g} to {b:.3g}' for a, b in reaches(across, values, level))
            text += f'\nAt least {level:g} where {channel} is {runs}' if runs else f'\nNever as much as {level:g}'
        report.append({'text': text})
    return {'curves': lines, 'strips': strips, 'guides': guides, 'report': report}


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


# ---- Charts ----


def name_easings(scene):
    """Name easings by their title, or what they are, which is all there is to tell them apart."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == 'easing']
    return {
        i: (n if len(layers) > 1 else None, layer['title'] or layer['easing'].strip())
        for n, (i, layer) in enumerate(layers)
    }


def name_contrasts(scene):
    """Name contrasts by what is different about them."""

    layers = [(i, layer) for i, layer in enumerate(scene['layers']) if layer['type'] == 'contrast']
    differ = [n for n in ('color', 'background') if any(la[n] != layers[0][1][n] for _, la in layers)]
    # Colors stay with a layer when others are hidden
    return {
        i: (
            n,
            (len(layers) > 1 and layer['title']) or ' on '.join(layer[name] for name in differ) or 'background'
        ) for n, (i, layer) in enumerate(layers)
    }


def panel_methods(layers):
    """Get every method that has a panel, in order."""

    return [*dict.fromkeys(method for layer in layers for method in layer['methods'])]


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
        i: (
            n,
            layer['title'] or ', '.join(filter(None, (words(layer, name) for name in differ))) or
            f'interpolation {n + 1}'
        )
        for n, (i, layer) in enumerate(layers)
    }


def overlap(a, b):
    """Check if curves are the same."""

    return len(a) == len(b) and all(
        x is y if None in (x, y) else math.isclose(x, y, rel_tol=1e-6, abs_tol=1e-6) for x, y in zip(a, b)
    )


def describe_row(drawn, plots, words, display):
    """Describe the row of colors that charts have across, `words` being what is done with it."""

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
    name += words
    if any(any(s['outside'] or []) for p in plots for s in p.get('strips', [])):
        name += f" · underlined colors are outside {display}"
    return {
        'name': name,
        'x': {'name': f'{channel} ({space})', 'unit': '', 'range': [low, high], 'turn': whole},
        'beside': True
    }


def describe_contrast(plots, scene):
    """Describe the axes of a contrast chart."""

    drawn = [la for la, p in zip(scene['layers'], plots) if la['type'] == 'contrast' and p.get('curves')]
    grounds = {la['background'] for la in drawn}
    result = describe_row(drawn, plots, f' on {grounds.pop()}' if len(grounds) == 1 else '', scene['display'])
    if drawn:
        curves_of: Any = [c for p in plots for c in p.get('curves', [])]
        # Panels go by all that are visible, even if something is wrong with one of them
        methods = panel_methods([la for la in scene['layers'] if la['type'] == 'contrast' and la['visible']])
        levels = {
            m: sorted({la['levels'][m] for la in drawn if m in la['methods'] and m in la['levels']}) for m in methods
        }
        result['panels'] = [
            {
                'name': method, 'turn': None, 'least': 0.01, 'zero': True,
                'note': f"dashed: {', '.join(f'{v:g}' for v in levels[method])}" if levels[method] else '',
                'range': tame([c['y'] for c in curves_of if c['panel'] == i])
            } for i, method in enumerate(methods)
        ]
    return result


def tame(rows):
    """Get a range that leaves out where values go through the roof, or nothing if they don't."""

    values = sorted(abs(v) for row in rows for v in row)
    if not values or values[-1] <= 5 * (usual := values[len(values) * 3 // 4]) or not usual:
        return None
    # Some divide by the luminance of the darker color, and there would be nothing else to see
    top = 3 * usual
    low, high = (f(0, f(v for row in rows for v in row)) for f in (min, max))
    return [max(low, -top) * 1.08, min(high, top) * 1.08]


def describe_channels(space, shift):
    """Describe a panel for each channel, which either has its value, or how much it shifts."""

    hue, turn = find_hue(space)
    return [
        {
            'name': f'{c} shift' if shift else str(c), 'turn': turn if i == hue else None,
            'least': (c.high - c.low) * (0.01 if shift else 0.05), 'range': None, 'zero': shift
        } for i, c in enumerate(Color.CS_MAP[space].channels[:-1])
    ]


def draw_zero(panels, low, high):
    """Draw where nothing changes."""

    return [
        {'panel': i, 'points': [[low, 0], [high, 0]], 'series': -1, 'width': 1}
        for i, p in enumerate(panels) if p['zero']
    ]


def upright(panel, values, name):
    """Draw where some luminance is."""

    return [
        {'panel': panel, 'points': [[v, None], [v, None]], 'series': -1, 'width': 1, 'label': name and f'{name} {v:g}'}
        for v in sorted(values)
    ]


def describe_tones(plots, scene, kind):
    """Describe the axes of what is about tone mapping, which have luminance across."""

    drawn = [la for la, p in zip(scene['layers'], plots) if la['type'] == kind and p.get('curves')]
    peaks = [get_peaks(la) for la in drawn] or [(1000, 203, 203)]
    sources, targets, whites = ({p[i] for p in peaks} for i in range(3))
    if kind == 'tone-curve':
        low, high = min(1, min(targets | whites) / 100), max(sources | targets) * 1.6
        names = name_tones(scene, kind)
        return {
            'name': 'what luminance is turned into',
            'x': {'name': 'source (cd/m²)', 'unit': ' cd/m²', 'range': [low, high], 'log': True},
            'panels': [{'name': 'target (cd/m²)', 'turn': None, 'least': 1, 'range': [low, high], 'log': True}],
            'guides': [
                {'panel': 0, 'points': [[1e-3, 1e-3], [1e5, 1e5]], 'series': -1, 'width': 2},
                *upright(0, whites, 'SDR white'),
                *upright(0, sources, 'source'),
                *(
                    {
                        'panel': 0, 'points': [[None, v], [None, v]], 'series': -1, 'width': 1, 'label': f'target {v:g}'
                    } for v in sorted(targets)
                )
            ] if drawn else [],
            'keys': [
                {'label': label, 'color': None, 'series': n, 'dash': False, 'casing': False}
                for (i, method, _), (n, label) in names.items() if plots[i].get('curves')
            ] + [{'label': 'unchanged', 'color': None, 'series': -1, 'dash': True, 'casing': False}] if drawn else []
        }

    rows = [c['x'] for p in plots for c in p.get('curves', [])] or [[1, 1000]]
    panels = describe_channels(scene['space'], bool(drawn) and drawn[0]['shift'])
    low, high = min(x[0] for x in rows), max(x[-1] for x in rows)
    # Where the colors are that this started from
    own = {float(f"{measure(la['color'], la['white'])[1]:.3g}") for la in drawn}
    name = f"{drawn[0]['color']} getting brighter" if len({la['color'] for la in drawn}) == 1 else 'getting brighter'
    if any(any(s['outside'] or []) for p in plots for s in p.get('strips', [])):
        name += f" · underlined colors are outside {scene['display']}"
    return {
        'name': name if drawn else '',
        'x': {'name': 'brightest channel (cd/m²)', 'unit': ' cd/m²', 'range': [low, high], 'log': True},
        'beside': True,
        'panels': panels,
        'guides': [
            *draw_zero(panels, low, high),
            *(g for i in range(len(panels)) for g in upright(i, whites, '' if i else 'SDR white')),
            *(
                g for i in range(len(panels))
                for g in upright(i, {v for v in own if low <= v <= high}, '' if i else 'color')
            )
        ] if drawn else []
    }


def describe_sweep(plots, scene):
    """Describe the axes of a gamut mapping chart."""

    drawn = [la for la, p in zip(scene['layers'], plots) if la['type'] == 'gamut-sweep' and p.get('curves')]
    gamuts = {la['gamut'] for la in drawn}
    result = describe_row(drawn, plots, f' mapped into {gamuts.pop()}' if len(gamuts) == 1 else '', scene['display'])
    if not drawn:
        return result
    first = drawn[0]
    low, high = result['x']['range']
    panels = describe_channels(scene['space'], first['shift'])
    panels.append({'name': f"ΔE {first['difference']}", 'turn': None, 'least': 0.01, 'range': None, 'zero': True})
    return {
        **result,
        'panels': panels,
        'guides': draw_zero(panels, low, high)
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
    elif scene['view'] in ('tone-curve', 'tone-mapping'):
        result.update(describe_tones(plots, scene, CHARTS[scene['view']]))
        names = {}
    elif scene['view'] == 'contrast':
        result.update(describe_contrast(plots, scene))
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
    for i, c in enumerate(result['curves'] if names or scene['view'] in SHARED else []):
        if 'turns' not in c:
            same = [o for o in result['curves'][i:] if o['panel'] == c['panel'] and overlap(c['y'], o['y'])]
            for n, o in enumerate(same):
                o['turns'] = [n, len(same)]
    return result
