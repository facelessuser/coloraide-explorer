"""
Every kind of layer, and what plots it.

A new one only needs a function that plots it, and an entry in `LAYERS`. The window builds its controls from that.
"""
import math
from functools import lru_cache
from itertools import combinations, product
from typing import Any
from coloraide import algebra as alg
from coloraide import util
from coloraide.cmfs import CIE_1931_2DEG
from coloraide.spaces.munsell import HUE_FAMILIES
from .charts import (
    BEYOND, along, brighten, check_ways, darken, get_peaks, measure, name_tones, plot_channels, plot_contrast,
    plot_easing, plot_gamut_sweep, plot_reflectance, plot_tone_curve, plot_tone_sweep, spots
)
from .color import Color
from .fields import CHOICES, KINDS, LAYERS, SOLID, SPACES, TONES, Layer, SceneError, parse
from .geometry import (
    SDR, Surface, alike, describe, flatten, gauge, height, laid, lattice, line, mark, place, point, reach, seen,
    shade, show, spot, spread, surfaces, tell
)
from . import chromaticity, contours, curves, trace

# What ray tracing does: the rays, and bringing what they hit back to where it should be
RAYS = {'dark': {'ray': '#ff9a3c', 'fix': '#4cc9f0'}, 'light': {'ray': '#b8480f', 'fix': '#1b64be'}}


# ---- Plotting layers ----


@lru_cache(maxsize=64)
def holds(gamut, space):
    """Check if a gamut has everything that the channels of a space can make."""

    ends = [(c.low, c.high) for c in Color.CS_MAP[space].channels[:-1]]
    return all(Color(space, corner).in_gamut(gamut, tolerance=1e-4) for corner in product(*ends))


def dim(luminance):
    """Get the CIE lightness of a luminance."""

    return Color('xyz-d65', [0, luminance, 0]).convert('lab-d65')['lightness']


def check_peak(peak, space):
    """Check if a gamut can have a white with this luminance."""

    if peak is None:
        return
    if peak <= 0:
        raise SceneError(f"'peak' should be more than 0, not {peak:g}")
    if space and SPACES[space].get('flat') == 'free':
        raise SceneError(f"{space} only has what its channels can make, which can't be any brighter")


def plot_gamut(layer, scene):
    """Solids are sampled separately, all that is needed is their color, if they were given one."""

    tint = shade(layer, 'color', scene)
    peak = layer['peak']
    # CIE diagrams don't depend on the space
    check_peak(peak, '' if scene['view'] == 'cie' else scene['space'])
    if scene['view'] != 'cie':
        for name in (layer['gamut'], layer['within']):
            if name and SPACES[scene['space']].get('flat') == 'free' and not holds(name, scene['space']):
                raise SceneError(f"Only gamuts that have all of {scene['space']} can be shown in it, not {name}")
        return {'tint': tint}
    diagram = scene['diagram']
    looks = diagram['chromaticity'], chromaticity.WHITES[diagram['white']], scene['display']
    # Outlines are relative to the brightest white
    most = 1 if peak is None else peak / SDR
    levels = []
    for lightness in layer['lightness']:
        if most != 1:
            luminance = Color('lab-d65', [lightness, 0, 0]).Y()
            if not 0 < luminance < most:
                raise SceneError(f'Lightness should be between 0 and {dim(most):.4g}, not {lightness:g}')
            levels.append((dim(luminance / most), f' L*={lightness:g}'))
        else:
            levels.append((lightness, f' L*={lightness:g}'))
    for luminance in layer['luminance']:
        if not 0 < luminance < most:
            raise SceneError(f'Luminance should be between 0 and {most:.4g}, not {luminance:g}')
        levels.append((dim(luminance / most), f' Y={luminance:g}'))
    return {
        'tint': tint,
        'regions': [
            {
                **chromaticity.region(layer['gamut'], lightness, *looks),
                'label': (layer['title'] or layer['gamut'] + ('' if peak is None else f' {peak:g} cd/m²')) + label,
                'color': tint,
                'style': layer['style'],
                'opacity': layer['opacity']
            } for lightness, label in levels or [(None, '')]
        ]
    }


def plot_slice(layer, scene):
    """Slices are cut out of a gamut that is sampled separately, all that is needed is where, and their color."""

    through = layer['through']
    check_peak(layer['peak'], scene['space'])
    return {
        'tint': shade(layer, 'color', scene),
        'slice': {
            'channel': layer['channel'],
            'at': reach(layer['channel'], through, scene['space']) if through else layer['at']
        }
    }


def plot_volume(layer, scene):
    """Volumes are what a cut leaves of a gamut, which works the same way as the cut of the scene."""

    channel, through, span = layer['channel'], layer['through'], layer['range']
    check_peak(layer['peak'], scene['space'])
    if span and span[0] > span[1] and SPACES[scene['space']]['cuts'][channel] >= 0:
        raise SceneError(f"'range' should go from the lowest to the highest value of {channel}, only hues go around")
    return {
        'tint': shade(layer, 'color', scene),
        'slice': {
            'channel': channel,
            'at': reach(channel, through, scene['space']) if through else layer['at'],
            'range': span,
            'flip': layer['flip']
        }
    }


def plot_area(layer, scene):
    """Areas are what is between some values of the channels that a slice shows, so only check those."""

    check_peak(layer['peak'], scene['space'])
    lay = SPACES[scene['space']]
    # A slice through hue shows chroma, which spaces like Oklab don't have as a channel
    known = [*lay['names'], *(['chroma'] if lay['kind'] == 'lab' else [])]
    test, expected = KINDS['span']
    for name, span in layer['ranges'].items():
        if name not in known:
            raise SceneError(f"'ranges' cannot have '{name}', only: {', '.join(known)}")
        if not test(span):
            raise SceneError(f"The range of {name} should be {expected}, not {span!r}")
        if span and span[0] > span[1] and not (lay['kind'] == 'polar' and name == lay['names'][0]):
            raise SceneError(f"The range of {name} should go from the lowest to the highest value, only hues go around")
    return {'tint': shade(layer, 'color', scene)}


def plot_colors(layer, scene):
    """Plot colors."""

    colors = [parse(c) for c in layer['colors']]
    return {
        'marks': [mark(c, scene, label=t if layer['labels'] else '') for c, t in zip(colors, layer['colors'])],
        'lines': [line(colors, scene, plain=True)] if layer['connect'] else [],
        'report': [describe(c.convert(scene['space']), scene) for c in colors]
    }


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
                report.extend(steps['report'] if steps else [{'text': f'{method}: no rays were cast'}])
    return {'marks': marks, 'lines': lines, 'report': report}


def plot_tone_map(layer, scene):
    """Plot where tone mapping takes colors, and the path that they are on when they are getting brighter."""

    check_ways(layer)
    marks: list[Any] = []
    lines: list[Any] = []
    report: list[Any] = []
    names = name_tones(scene, layer['type'])
    index = next(i for i, la in enumerate(scene['layers']) if la is layer)
    ways = [(m, a) for m in dict.fromkeys(layer['methods']) for a in dict.fromkeys(layer['apply'])]
    white = get_peaks(layer)[2]

    def finish(color, name, text):
        """Show a color, and what it has to be instead if it can't be shown."""

        outside = not color.in_gamut(scene['display'])
        entry = describe(color.convert(scene['space'], norm=False), scene)
        entry['text'] = f"{name}{text}: {entry['text']}"
        if layer['fitted'] and outside:
            fitted = color.clone().fit(scene['display'], method=scene['fit'], **scene['fit-options'])
            lines.append(line([color, fitted], scene, plain=True))
            marks.append(mark(fitted, scene, 8))
            entry['text'] += f"\nafter fitting: {fitted.convert(scene['space']).to_string(fit=False, precision=4)}"
        marks.append(mark(
            color, scene, label=name if layer['labels'] else '', shape='diamond' if outside else 'circle'
        ))
        report.append(entry)

    for text in layer['colors']:
        color = parse(text)
        level = measure(text, white)[1]
        own = f' {text}' if len(layer['colors']) > 1 else ''
        # Black doesn't get any brighter
        if level > 0:
            # This goes on until it is about black, but most samples would be too dark to tell apart there
            path = brighten(layer, text, least=0.01)[1]
            # As many times brighter from one to the next
            samples = brighten(layer, text, int(layer['samples']) + 1)[1][1:-1]
            lines.append(line(path, scene, plain=True))
            marks.extend(mark(c, scene, 6) for c in samples)
            for method, apply in ways:
                lines.append(line(darken(path, layer, method, apply), scene, 6))
                for a, b in zip(samples, darken(samples, layer, method, apply)):
                    lines.append(line([a, b], scene, plain=True))
                    marks.append(mark(b, scene, 7))
        finish(color, 'original', own)
        report[-1]['text'] += f'\nbrightest channel: {max(level, 0):.4g} cd/m²'
        for method, apply in ways:
            mapped = darken([color], layer, method, apply)[0]
            lines.append(line([color, mapped], scene, plain=True))
            finish(mapped, names[index, method, apply][1], own)
    return {'marks': marks, 'lines': lines, 'report': report}


def find_toned(layer):
    """Get what colors are tone mapped to, as there may be nothing to see on a slice through what they were."""

    found = []
    for text in layer['colors']:
        try:
            mapped = darken([parse(text)], layer, layer['methods'][0], layer['apply'][0])[0]
            found.append(mapped.to_string(fit=False, precision=8))
        except Exception:
            # The layer says what is wrong
            found.append(text)
    return found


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
    keys = [{'label': layer['title'] or f'ΔE {method}', 'color': None}] if layer['labels'] else []
    return {'marks': marks, 'lines': lines, 'labels': labels, 'report': report, 'keys': keys}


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


# ---- All of them ----


# Every layer there is, in the order that they are offered
LAYERS.update({
    'gamut': Layer(
        plot_gamut, SOLID,
        {
            'gamut': ('choice', 'srgb', 'gamuts'),
            'style': ('choice', 'solid', 'styles'),
            'face': ('bool', False),
            'opacity': ('unit', 1),
            'color': ('shade', ''),
            'within': ('choice', '', 'limits'),
            'peak': ('number?', None),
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
            'through': ('color', ''),
            'opacity': ('unit', 1),
            'color': ('shade', ''),
            'border': ('bool', True),
            'within': ('choice', '', 'limits'),
            'peak': ('number?', None),
        },
        solid=True
    ),
    'volume': Layer(
        plot_volume, ['3d'],
        {
            'gamut': ('choice', 'srgb', 'gamuts'),
            'channel': ('text', ''),
            'at': ('number?', None),
            'through': ('color', ''),
            'range': ('span', None),
            'flip': ('bool', False),
            'opacity': ('unit', 1),
            'color': ('shade', ''),
            'border': ('bool', True),
            'within': ('choice', '', 'limits'),
            'peak': ('number?', None),
        },
        solid=True
    ),
    'area': Layer(
        plot_area, ['2d'],
        {
            'gamut': ('choice', 'srgb', 'gamuts'),
            'ranges': ('options', {}),
            'flip': ('bool', False),
            'opacity': ('unit', 1),
            'color': ('shade', ''),
            'border': ('bool', True),
            'within': ('choice', '', 'limits'),
            'peak': ('number?', None),
            'thickness': ('times', 1),
        },
        # Its border is that of a gamut, which has no border of its own in 2D either
        lines=False,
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
            'color': ('color', 'orange'),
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
            'color': ('color', 'oklch(70% 0.25 0)'),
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
    'contrast': Layer(
        plot_contrast, ['contrast'],
        {
            'background': ('color', '#3b6fd4'),
            'color': ('color', 'oklch(50% 0 0)'),
            'space': ('choice', 'oklch', 'any-space'),
            'channel': ('text', 'l'),
            'range': ('range', None),
            # Whatever there is
            'methods': ('choices', CHOICES['contrasts'], 'contrasts'),
            'levels': ('options', {'wcag21': 4.5}),
        }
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
})

# Luminance is in cd/m², and what is left out of `target` is SDR white
TONE: dict[str, Any] = {
    'source': ('number', 1000),
    'target': ('number?', None),
    'white': ('number', 203),
    'options': ('options', {})
}

if TONES:
    LAYERS.update({
        'tone-curve': Layer(
            plot_tone_curve, ['tone-curve'],
            {'methods': ('choices', [*TONES], 'tones'), **TONE}
        ),
        'tone-sweep': Layer(
            plot_tone_sweep, ['tone-mapping'],
            {
                'color': ('color', 'orange'),
                'range': ('range', None),
                'methods': ('choices', ['bt2390'], 'tones'),
                'apply': ('choices', ['max', 'luminance', 'channels'], 'applies'),
                'blend': ('unit', 0),
                **TONE,
                'fitted': ('bool', True),
                'shift': ('bool', False)
            }
        ),
        'tone-map': Layer(
            plot_tone_map, SOLID,
            {
                'colors': ('colors', ['color(rec2100-linear 4 2 0.4)']),
                'range': ('range', None),
                'methods': ('choices', ['bt2390'], 'tones'),
                'apply': ('choices', ['max', 'channels'], 'applies'),
                'blend': ('unit', 0),
                **TONE,
                'fitted': ('bool', True),
                'samples': ('count', 0),
                'labels': ('bool', True)
            },
            points=True,
            through=find_toned
        )
    })
