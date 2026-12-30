"""Answers what the page asks for, no matter how it asks. It knows nothing about servers, processes, or files."""
from .__meta__ import __version__
from . import chromaticity, filters, geometry, scene as scenes
from .color import Color
from .fields import DETAIL
from .layers import LAYERS


class Share:
    """Sample only a part of solids and slices, right here, for when someone else puts all parts together."""

    def __init__(self, part=0, parts=1):
        """Initialize with which part it is, and how many there are."""

        self.part = part
        self.parts = parts
        # How many bytes there are before the colors
        self.split = 0

    def get(self, options, work=geometry.sample, count=0):
        """Get the positions, followed by the colors, of a part of what there is a certain count of."""

        count = count or DETAIL[options['detail']][0]
        start, stop = (count * i // self.parts for i in (self.part, self.part + 1))
        positions, colors = work(options, start, stop)
        self.split = len(positions)
        return positions + colors


def info():
    """Get what the page starts with."""

    return {**scenes.info(), 'version': __version__}


def model(data, models):
    """Get the points of a solid, or of all the surfaces of a layer."""

    scene = scenes.normalize(data['scene'])
    layer = scene['layers'][data['layer']]
    surfaces = LAYERS[layer['type']].surfaces
    if surfaces:
        options = surfaces(layer, scene)
        count = options['grid'][0] * len(options['surfaces'])
        return models.get(options, geometry.sample_surfaces, count) if count else b''
    options = {k: scene[k] for k in (*geometry.SHOWN, 'detail')}
    options.update(gamut=layer['gamut'], within=layer['within'], peak=layer.get('peak'), full=bool(data['full']))
    if scene['view'] == '2d':
        options['lay'] = geometry.laid(scene)
    return models.get(options)


def mapped(data, models):
    """Get the colors of a slice after they were mapped."""

    scene = scenes.normalize(data['scene'])
    if data.get('quick'):
        scene['detail'] = 'draft'
    options = geometry.lattice(scene['layers'][data['layer']], scene)
    return models.get(options, geometry.sample_mapped, options['grid'][1] + 1)


def probe(data):
    """Describe the color at a position."""

    if not data.get('light'):
        return {'text': geometry.probe(data['space'], data['point'], data.get('layout'))}
    white = chromaticity.WHITES[data['white']]
    most = max(data['light'])
    c = Color(chromaticity.LINEAR[data['display']], [max(0, v / most) for v in data['light']])
    rgb = c.convert(data['display']).coords(nans=False)
    return {
        'text': chromaticity.describe(data['light'], white, data['display']),
        'rgb': filters.look(rgb, data['display'], data['filter'])
    }


def answer(path, data, models):
    """Answer a request, with bytes if it is a lot of numbers. There is nothing if it is about something else."""

    if path == '/plot':
        return scenes.plot(scenes.normalize(data))
    if path == '/complete':
        return scenes.normalize(data)
    if path == '/model':
        return model(data, models)
    if path == '/mapped':
        return mapped(data, models)
    if path == '/probe':
        return probe(data)
    if path == '/preview':
        return scenes.preview(data['colors'], data['scene'])
    if path == '/pick':
        return scenes.pick(data)
    return None
