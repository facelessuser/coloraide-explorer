"""
Scenes: checking what is described, and turning all of it into something that can be drawn.

A scene is plain JSON. Everything it can contain is declared in `fields`, and its layers in `layers`.
"""
import math
from itertools import cycle
from typing import Any
import coloraide
from .charts import graph
from .color import Color
from .fields import (
    CAMERA, CHARTS, CHOICES, COMMON, CUT, DETAIL, DIAGRAM, FILTER, PLANE, SCENE, SPACES, SPACELESS, TITLES, SceneError,
    check, is_number, parse
)
from .geometry import PALETTE, STEPS, laid, locate, place, shade, tell
from .layers import LAYERS
from . import chromaticity, filters

# What to show when there is nothing to open
STARTER = {
    'layers': [
        {'type': 'gamut', 'gamut': 'srgb'},
        {'type': 'gamut', 'gamut': 'display-p3', 'style': 'wire'}
    ]
}


# How many steps there are to what a color picker shows for a channel
TRACK = 24


def get_channels(cs):
    """Get the name and range of all the channels of a space, and whether they are a hue."""

    hue = cs.hue_index() if cs.is_polar() else None
    # Some go far beyond white, which leaves nothing to pick from
    return [[str(c), c.low, c.high if c.high < 1000 else 1.0, i == hue] for i, c in enumerate(cs.channels[:-1])]


CHANNELS: dict[str, Any] = {name: get_channels(cs) for name, cs in sorted(Color.CS_MAP.items())}


# ---- Checking scenes ----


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
    if len(result['camera']['offset']) not in (0, 3):
        raise SceneError("Camera: 'offset' should be three numbers, or none")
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
    span = cut['range']
    if span and span[0] > span[1] and lay['cuts'].get(cut['channel'], -1) >= 0:
        raise SceneError(
            f"Cut: 'range' should go from the lowest to the highest value of {cut['channel']}, only hues go around"
        )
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
        fields = {**COMMON, **LAYERS[kind].fields}
        given = {k: v for k, v in layer.items() if k != 'type'}
        checked = check(f'Layer {i} ({kind})', given, fields)
        if kind in ('slice', 'volume'):
            cuts = SPACES[result['space']]['cuts']
            # The first is across what goes up, such as lightness
            checked['channel'] = channel = checked['channel'] or next(iter(cuts), '')
            if cuts and channel not in cuts:
                raise SceneError(
                    f"Layer {i} ({kind}): {result['space']} cannot be cut along '{channel}', only: {', '.join(cuts)}"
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
        fields = {**COMMON, **LAYERS[target['type']].fields} if target.get('type') in LAYERS else {}
    else:
        parts: dict[str, Any] = {'camera': CAMERA, 'cut': CUT, 'plane': PLANE, 'diagram': DIAGRAM, 'filter': FILTER}
        fields = parts.get(parents[0], {})
    return name in fields and fields[name][0] in ('text', 'color', 'choice', 'easing')


def set_defaults(given):
    """Change what scenes use when they leave something out."""

    checked = check('Defaults', given, SCENE)
    for name in given:
        kind, _, *choices = SCENE[name]
        SCENE[name] = (kind, checked[name], *choices)
    # Some values are only checked as part of a scene
    normalize({})


# ---- Drawing scenes ----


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


def get_looks(given):
    """Get what decides how colors are shown."""

    looks = check('Scene', {n: given[n] for n in ('display', 'fit', 'fit-options') if n in given}, SCENE)
    check_fit(looks)
    return looks


def preview(colors, given):
    """
    Get what colors look like next to where they are typed, nothing being there for those that aren't one.

    These are the colors themselves, so they are mapped like all others, but not filtered.
    """

    looks = get_looks(given)
    found: list[Any] = []
    for text in colors:
        try:
            color = parse(text)
            found.append({
                'rgb': tell(color, looks),
                'alpha': color.alpha(nans=False),
                'outside': not color.in_gamut(looks['display'])
            })
        except (SceneError, ValueError, ArithmeticError):
            found.append(None)
    return found


def pick(given):
    """
    Get what a color picker shows for a color, which is either text, or a space with coordinates and alpha.

    If there is a space to convert it `to`, it is that one that is picked in. For every channel, there is a row of what
    the color would be instead.
    """

    looks = get_looks(given['scene'])
    space = given.get('space')
    if space is None:
        color = parse(given['text'])
    elif space in CHANNELS:
        color = Color(space, [math.nan if v is None else v for v in given['coords']], given['alpha'])
        if not given.get('to'):
            # Text is rounded, so make sure that what is shown is what this text is
            color = Color(color.to_string(fit=False, none=True))
    else:
        raise SceneError(f"There is no color space '{space}'")
    to = given.get('to') or color.space()
    if to not in CHANNELS:
        raise SceneError(f"There is no color space '{to}'")
    if to != color.space():
        color = color.convert(to)

    def look(color):
        try:
            rgb = tell(color, looks)
        except (ValueError, ArithmeticError):
            return None
        return [round(v, 4) for v in rgb] if all(map(math.isfinite, rgb)) else None

    tracks = []
    for i, (_, low, high, _) in enumerate(CHANNELS[to]):
        row = []
        for n in range(TRACK + 1):
            c = color.clone()
            c[i] = low + (high - low) * n / TRACK
            row.append(look(c))
        tracks.append(row)
    return {
        'space': to,
        'coords': [v if math.isfinite(v) else None for v in color.coords()],
        'alpha': color.alpha(nans=False),
        'text': color.to_string(fit=False, none=True),
        'rgb': look(color) or [0.0, 0.0, 0.0],
        'outside': not color.in_gamut(looks['display']),
        'tracks': tracks
    }


def info():
    """Describe everything that is available."""

    def fields(group):
        return {
            name: {'kind': kind, 'default': default, 'choices': choices[0] if choices else None}
            for name, (kind, default, *choices) in group.items()
        }

    return {
        'coloraide': coloraide.__version__,
        'spaces': SPACES,
        'choices': CHOICES,
        'channels': CHANNELS,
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
        'spaceless': SPACELESS,
        'starter': normalize(STARTER),
        # The layers that a new scene has in each view, which for charts is what they are about
        'starters': {
            view: normalize({'layers': [{'type': CHARTS[view]}]} if view in CHARTS else STARTER)['layers']
            for view in TITLES
        },
        'layers': {name: fields(layer.fields) for name, layer in LAYERS.items()},
        # What the window has to know about layers
        'traits': {
            name: {'solid': layer.solid, 'fills': layer.fills, 'follows': layer.follows}
            for name, layer in LAYERS.items()
        }
    }
