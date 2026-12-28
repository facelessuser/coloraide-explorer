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


# ---- Charts ----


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
