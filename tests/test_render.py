"""
Test drawing, by looking at colors in images.

Images are not compared to others, as text and the edges of shapes are never the same from one machine to the next. This
needs a browser. Without one it is skipped, except where tests are automated, as nobody would notice there.
"""
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from PIL import Image
from coloraide.everything import ColorAll as Color
from coloraide_explorer.fields import TONES
from . import util


GAMUT = {'type': 'gamut'}
SLICE = {'view': '2d', 'space': 'oklab', 'cut': {'channel': 'l', 'at': 0.7}, 'layers': [GAMUT]}
XYB = {'space': 'xyb', 'layers': [GAMUT], 'camera': {'azimuth': 45, 'elevation': 45}}
CIE = {'view': 'cie', 'diagram': {'wavelengths': False, 'border': False}}
# Right in front of the camera, and with nothing else to see
BALL = {
    'space': 'oklab', 'proportions': 'true', 'shading': False, 'camera': {'focus': '#3060d0', 'distance': 2},
    'layers': [
        {'type': 'delta-e', 'colors': ['#3060d0'], 'distances': [30], 'opacity': 1, 'color': 'red', 'labels': False}
    ]
}
LINE = {'type': 'interpolate', 'colors': ['cyan', 'red'], 'thickness': 3}
# Every way that there is to lay out a slice, as each has its own way to tell what is in an area
AREAS = [
    ('box', 'oklch', 'h', 30, {'c': [0.08, 0.16], 'l': [0.4, 0.7]}, {}),
    ('both', 'oklch', 'h', 30, {'c': [0.05, 0.12], 'l': [0.3, 0.8]}, {'opposite': True}),
    ('wedge', 'oklch', 'l', 0.6, {'c': [0.06, 0.14], 'h': [330, 90]}, {}),
    ('wide', 'oklch', 'l', 0.6, {'c': [0.06, 0.14], 'h': [30, 330]}, {}),
    ('even', 'oklch', 'l', 0.6, {'c': [0.06, 0.14], 'h': [330, 90]}, {'even': True}),
    ('unrolled', 'oklch', 'l', 0.6, {'c': [0.06, 0.14], 'h': [330, 90]}, {'polar': False}),
    ('tube', 'oklch', 'c', 0.1, {'l': [0.4, 0.7], 'h': [60, 200]}, {}),
    ('chroma', 'oklab', 'hue', 30, {'chroma': [0.05, 0.12]}, {}),
    ('inks', 'cmyk', 'k', 0, {'c': [0.2, 0.6], 'm': [0.3, 0.9]}, {})
]
SCENES = {
    'dashes': {
        'view': 'reflectance', 'layers': [{'type': 'reflectance', 'colors': ['orange'], 'parts': True, 'casing': True}]
    },
    'solid': {'layers': [GAMUT], 'shading': False},
    'light': {'layers': [GAMUT], 'theme': 'light'},
    'light-2d': {'view': '2d', 'theme': 'light'},
    'light-cie': {**CIE, 'theme': 'light', 'layers': []},
    'light-easing': {'view': 'easing', 'theme': 'light'},
    'light-own': {'theme': 'light', 'background': '#d6d6d6'},
    **{
        f'walls-{kind}-{side}{suffix}': {
            'space': space, 'walls': walls, 'camera': {'azimuth': 45, 'elevation': elevation}
        } for kind, space in (('box', 'srgb'), ('round', 'hsl')) for side, elevation in (('above', 30), ('below', -30))
        for suffix, walls in (('', True), ('-off', False))
    },
    **{
        f'{side}{suffix}': {
            'space': 'srgb', 'theme': 'light', 'title': title, 'walls': False,
            'camera': {'azimuth': 45, 'elevation': elevation}
        } for side, elevation in (('above', 30), ('below', -30)) for suffix, title in (('', ''), ('-title', 'M' * 40))
    },
    **{
        f'xray-{name}{suffix}': {
            'space': 'oklab', 'xray': xray, 'walls': False, 'shading': False,
            'layers': [{**GAMUT, 'color': 'blue'}, *layers],
            'camera': {'azimuth': azimuth, 'elevation': 10}
        } for name, azimuth, layers in (
            # What is plotted is red, which is on the side that can be seen, or on the other one
            ('front', 25, [{'type': 'colors', 'colors': ['red'], 'labels': True}]),
            ('behind', 205, [{'type': 'colors', 'colors': ['red'], 'labels': True}]),
            ('line', 205, [{'type': 'interpolate', 'colors': ['red', 'white'], 'stroke': 'red'}]),
            ('none', 205, [])
        ) for suffix, xray in (('', True), ('-off', False))
    },
    'below-solid': {
        'space': 'srgb', 'theme': 'light', 'camera': {'azimuth': 45, 'elevation': -60},
        'layers': [{'type': 'gamut', 'color': 'blue'}], 'shading': False
    },
    'empty': {},
    **{
        f'border{suffix}': {
            'space': 'oklab', 'walls': False, 'camera': {'azimuth': 45, 'elevation': 60},
            'layers': [{'type': 'slice', 'at': 0.6, 'color': 'blue', 'thickness': 4, 'border': border}]
        } for suffix, border in (('', True), ('-off', False))
    },
    **{
        f'wheel{suffix}': {
            'view': '2d', 'space': 'oklch', 'cut': {'channel': 'l', 'at': 0.7}, 'layers': [GAMUT],
            'plane': {'x': x, 'y': y}
        } for suffix, x, y in (
            ('', None, None), ('-close', [-0.05, 0.05], [-0.05, 0.05]), ('-far', [-0.6, 0.6], [-0.6, 0.6]),
            ('-part', [0, 0.1], [0, 0.1])
        )
    },
    **{
        f'axis-{name}': {
            'view': '2d', 'space': 'oklch', 'cut': {'channel': 'l', 'at': 0.7}, 'layers': [GAMUT], 'size': [800, 800],
            'plane': {'axis-on-top': on_top}
        } for name, on_top in (('under', False), ('over', True))
    },
    # Cuts at both ends that don't have anything to remove
    **{
        f'end-{name}': {
            'space': 'hsl', 'cut': cut, 'camera': {'elevation': elevation}, 'layers': [
                {'type': 'volume', 'channel': 'h', 'border': False}, {'type': 'gamut', 'opacity': 0.2}
            ]
        } for name, elevation, cut in (
            ('top', 60, {'channel': 'l', 'at': 1}), ('top-close', 60, {'channel': 'l', 'at': 0.998}),
            ('top-none', 60, {}), ('bottom', -60, {'channel': 'l', 'at': 0, 'flip': True}),
            ('bottom-none', -60, {})
        )
    },
    # What a cut leaves is what a volume that is cut the same way has
    **{
        f'range-{name}-{kind}': {'space': space, **options}
        for name, space, cut in (
            ('once', 'oklch', {'channel': 'l', 'at': 0.6}),
            ('once-flip', 'oklch', {'channel': 'l', 'at': 0.6, 'flip': True}),
            ('through', 'oklch', {'channel': 'h', 'through': 'blue'}),
            ('light', 'oklch', {'channel': 'l', 'range': [0.4, 0.7]}),
            ('light-flip', 'oklch', {'channel': 'l', 'range': [0.4, 0.7], 'flip': True}),
            ('wedge', 'oklch', {'channel': 'h', 'range': [350, 80]}),
            ('wedge-flip', 'oklch', {'channel': 'h', 'range': [350, 80], 'flip': True}),
            ('axis', 'oklab', {'channel': 'a', 'range': [-0.05, 0.1]}),
            ('axis-flip', 'oklab', {'channel': 'a', 'range': [-0.05, 0.1], 'flip': True}),
            ('tube', 'oklch', {'channel': 'c', 'range': [0.05, 0.12]}),
            ('tube-flip', 'oklab', {'channel': 'chroma', 'at': 0.1, 'flip': True})
        ) for kind, options in (
            ('cut', {'cut': cut, 'layers': [GAMUT]}),
            ('volume', {'layers': [{'type': 'volume', 'border': False, **cut}]})
        )
    },
    # The same for what is brighter than SDR, which slices go up to as well
    **{
        f'bright-{name}': {'space': 'oklch', **options} for name, options in (
            ('cut', {'cut': {'channel': 'l', 'range': [0.5, 1.2]}, 'layers': [{**GAMUT, 'peak': 1000}]}),
            ('volume', {'layers': [
                {'type': 'volume', 'border': False, 'channel': 'l', 'range': [0.5, 1.2], 'peak': 1000}
            ]}),
            *((f'slice-{peak}', {'layers': [
                {**GAMUT, 'style': 'wire', 'color': 'white', 'peak': 1000},
                {'type': 'slice', 'channel': 'l', 'at': 1.1, 'color': 'red', 'peak': peak}
            ]}) for peak in (None, 1000))
        )
    },
    # Cutting what is already cut is the same the other way around
    **{
        f'range-all-{channel}-{flip}-{name}': {'space': 'oklch', 'cut': {**cut, 'all': True}, 'layers': [
            {'type': 'volume', 'border': False, **volume}
        ]} for channel, part in (('h', [330, 90]), ('c', [0.05, 0.12])) for flip in (False, True)
        for name, cut, volume in (
            ('one', {'channel': 'l', 'range': [0.4, 0.8]}, {'channel': channel, 'range': part, 'flip': flip}),
            ('other', {'channel': channel, 'range': part, 'flip': flip}, {'channel': 'l', 'range': [0.4, 0.8]})
        )
    },
    'range-all-left': {'space': 'oklch', 'cut': {'channel': 'h', 'range': [330, 90]}, 'layers': [
        {'type': 'volume', 'border': False, 'channel': 'l', 'range': [0.4, 0.8]}
    ]},
    'behind-slice': {'space': 'oklch', 'shading': False, 'camera': {'elevation': 60}, 'layers': [
        {'type': 'slice', 'color': 'blue', 'opacity': 0.4, 'at': 0.6},
        {'type': 'volume', 'color': 'red', 'range': [0.2, 0.4], 'border': False, 'opacity': 0.7}
    ]},
    # What is barely more saturated than it should be, which shouldn't make everything else a lot smaller
    'fill-hsv': {'space': 'hsv', 'layers': [GAMUT]},
    'fill-okhsv': {'space': 'okhsv', 'detail': 'normal', 'layers': [GAMUT]},
    # Something that is below a face that can be seen through
    **{
        f'behind-{name}': {
            'space': 'oklch', 'shading': False, 'camera': {'elevation': 60}, 'cut': {'channel': 'l', 'at': 0.6},
            'layers': [
                {'type': 'gamut', 'color': 'blue', 'opacity': 0.2}, *volumes
            ]
        } for name, volumes in (
            ('nothing', []),
            *((n, [{'type': 'volume', 'color': 'red', 'range': [0.2, 0.4], 'border': False, 'opacity': opacity}])
              for n, opacity in (('solid', 1), ('clear', 0.7)))
        )
    },
    # Something that is flipped is the same as everything else
    'range-light-two': {'space': 'oklch', 'layers': [
        {'type': 'volume', 'channel': 'l', 'range': part, 'border': False} for part in ([-1, 0.4], [0.7, 2])
    ]},
    'range-wedge-two': {'space': 'oklch', 'layers': [
        {'type': 'volume', 'channel': 'h', 'range': [80, 350], 'border': False}
    ]},
    **{
        f'range-{name}': {
            'space': 'oklch', 'layers': [GAMUT, {**GAMUT, 'style': 'wire', 'gamut': 'rec2020'}], 'cut': cut
        }
        for name, cut in (
            ('half', {'channel': 'h', 'range': [30, 210]}), ('half-at', {'channel': 'h', 'at': 30}),
            ('low', {'channel': 'l', 'range': [-1, 0.6]}), ('low-at', {'channel': 'l', 'at': 0.6}),
            ('low-flip', {'channel': 'l', 'range': [-1, 0.6], 'flip': True}),
            ('low-at-flip', {'channel': 'l', 'at': 0.6, 'flip': True}),
            ('all', {'channel': 'l', 'range': [-1, 2]}), ('all-at', {})
        )
    },
    # Two parts that together are all of a gamut
    **{
        f'parts-{name}': {
            'space': space, 'shading': False, 'walls': False, 'layers': [
                {'type': 'volume', 'channel': channel, 'range': part, 'color': color, 'border': False}
                for part, color in zip(parts, ('red', 'blue'))
            ]
        } for name, space, channel, parts in (
            ('light', 'oklch', 'l', ([-1, 0.6], [0.6, 2])),
            ('half', 'oklch', 'h', ([0, 180], [180, 360])),
            ('wedge', 'oklch', 'h', ([350, 80], [80, 350])),
            ('hue', 'oklab', 'hue', ([350, 80], [80, 350])),
            ('axis', 'oklab', 'a', ([-1, 0.05], [0.05, 1])),
            ('tube', 'oklch', 'c', ([-1, 0.15], [0.15, 1])),
            ('chroma', 'oklab', 'chroma', ([-1, 0.15], [0.15, 1]))
        )
    },
    # Something that is on both sides of a wall that goes around and can be seen through
    **{
        f'hollow-{name}': {
            'space': 'oklch', 'shading': False, 'walls': False, 'cut': {'channel': 'c', **cut}, 'layers': [
                *([{'type': 'gamut', 'color': 'blue', 'opacity': 0.2}] if cut else []),
                {'type': 'volume', 'channel': 'h', 'range': [0, 180], 'color': 'red', 'border': False, 'opacity': 0.7}
            ]
        } for name, cut in (
            ('alone', {}), ('core', {'at': 0.1}), ('around', {'at': 0.1, 'flip': True}),
            ('ring', {'range': [0.07, 0.14]}), ('gap', {'range': [0.07, 0.14], 'flip': True})
        )
    },
    **{
        f'parts-whole-{space}': {
            'space': space, 'shading': False, 'walls': False, 'layers': [{'type': 'gamut', 'color': 'red'}]
        } for space in ('oklch', 'oklab')
    },
    **{
        f'volume{suffix}': {
            'space': 'oklch', 'shading': False, 'walls': False, 'camera': {'azimuth': 0}, 'layers': [
                {'type': 'gamut', 'opacity': 0.2, 'color': 'blue'},
                {'type': 'volume', 'channel': 'h', 'range': [90, 270], 'color': 'red', **options}
            ]
        } for suffix, options in (
            ('', {}), ('-borderless', {'border': False}), ('-clear', {'opacity': 0.3, 'border': False})
        )
    },
    # What is in an area, and everything else, which together are all of a slice
    **{
        f'area-{name}-{part}': {
            'view': '2d', 'space': space, 'cut': {'channel': channel, 'at': at}, 'plane': plane, 'layers': [
                {'type': 'area', 'ranges': {} if part == 'whole' else ranges, 'color': color, 'border': False,
                 'flip': part == 'rest'}
            ]
        } for name, space, channel, at, ranges, plane in AREAS
        for part, color in (('in', 'red'), ('rest', 'blue'), ('whole', 'red'))
    },
    **{
        f'area{suffix}': {
            'view': '2d', 'space': 'oklch', 'cut': {'channel': 'h', 'at': 30}, 'layers': [
                {'type': 'area', 'ranges': {'c': [0.05, 0.1], 'l': [0.5, 0.7]}, 'color': 'red', **options},
                # Areas are on top of this, no matter that it is larger, or comes last
                {'type': 'gamut', 'gamut': gamut, 'color': 'blue', 'style': 'cloud'}
            ]
        } for suffix, gamut, options in (
            ('', 'srgb', {}), ('-borderless', 'srgb', {'border': False}), ('-larger', 'rec2020', {}),
            ('-clear', 'srgb', {'opacity': 0})
        )
    },
    # Gray is exactly in the middle of the first one, and next to it in the other one
    **{
        f'unrolled-{space}': {
            'view': '2d', 'space': space, 'cut': {'channel': channel, 'at': at}, 'plane': {'polar': False},
            'layers': [{'type': 'gamut', 'style': 'cloud', 'color': 'red', 'opacity': 0.3}]
        } for space, channel, at in (('oklch', 'l', 0.6), ('cam16-jmh', 'j', 50))
    },
    'cut': {'layers': [GAMUT], 'cut': {'channel': 'h', 'at': 30}},
    'cut-wire': {'space': 'oklab', 'layers': [{**GAMUT, 'style': 'wire'}], 'cut': {'channel': 'l', 'at': 0.6}},
    'cut-face': {
        'space': 'oklab', 'layers': [{**GAMUT, 'style': 'wire', 'face': True}], 'cut': {'channel': 'l', 'at': 0.6}
    },
    'inside': {'space': 'oklab', 'layers': [
        {**GAMUT, 'style': 'wire'}, {'type': 'slice', 'at': 0.6}, {'type': 'slice', 'through': 'oklab(0.3 0 0)'}
    ]},
    'inside-one': {'space': 'oklab', 'layers': [{**GAMUT, 'style': 'wire'}, {'type': 'slice', 'at': 0.6}]},
    # A cut that leaves almost nothing
    'inside-cut': {
        'space': 'oklab', 'layers': [GAMUT, {'type': 'slice', 'at': 0.6}], 'cut': {'channel': 'l', 'at': 0.05}
    },
    'whole-wire': {'space': 'oklab', 'layers': [{**GAMUT, 'style': 'wire'}]},
    'cloud': {'layers': [{'type': 'gamut', 'style': 'cloud'}]},
    'cloud-clear': {'layers': [{'type': 'gamut', 'style': 'cloud', 'opacity': 0.1}]},
    'slice': SLICE,
    'slice-filter': {**SLICE, 'filter': {'name': 'grayscale'}},
    'slice-filters': {**SLICE, 'filter': [{'name': 'invert'}, {'name': 'grayscale'}]},
    'inks': {
        'view': '2d', 'space': 'cmyk', 'cut': {'channel': 'k', 'at': 0}, 'plane': {'fixed': {'y': 1}}, 'layers': [GAMUT]
    },
    'narrow': {**XYB, 'proportions': 'fit'},
    'cube': XYB,
    # Looking straight at the cut
    'hue': {
        'space': 'hunter-lab', 'cut': {'channel': 'hue', 'at': 30}, 'camera': {'azimuth': -60, 'elevation': 0},
        'layers': [GAMUT], 'shading': False
    },
    'cie': CIE,
    'cie-line': {**CIE, 'layers': [LINE]},
    'cie-line-light': {**CIE, 'theme': 'light', 'layers': [LINE]},
    'cie-line-stroke': {**CIE, 'layers': [{**LINE, 'stroke': 'white'}]},
    **{
        f'edge-{view}{suffix}': {
            'view': view, 'space': 'srgb', **options, 'layers': [
                {'type': 'colors', 'colors': ['#808080'], 'edge': edge}
            ]
        } for view, options in (('3d', {'walls': False}), ('2d', {'cut': {'channel': 'b', 'at': 0.502}}))
        for suffix, edge in (('', 'red'), ('-own', ''))
    },
    'cie-line-dim': {**CIE, 'layers': [GAMUT, LINE]},
    'cie-line-empty': {**CIE, 'diagram': {**CIE['diagram'], 'fill': False}, 'layers': [LINE]},
    'cie-filter': {**CIE, 'filter': {'name': 'grayscale'}},
    'cie-filters': {**CIE, 'filter': [{'name': 'invert'}, {'name': 'grayscale'}]},
    'channels': {'view': 'channels', 'layers': [{'type': 'interpolate'}]},
    **{
        f'legend-{name}{suffix}': {'theme': 'light', 'title': '', **options, **extra}
        for name, options in (
            ('chart', {'view': 'reflectance', 'layers': [{'type': 'reflectance', 'colors': ['white', 'red']}]}),
            ('cie', {
                'view': 'cie', 'plane': {'x': [0.3, 0.35], 'y': [0.3, 0.35]},
                'layers': [{**GAMUT, 'color': 'white', 'style': 'wire'}]
            })
        ) for suffix, extra in (('', {}), ('-own', {'background': 'white'}))
    },
    **{
        f'place-{name}-{place}': {**options, 'legend': place}
        for name, options in (
            ('cie', {
                'view': 'cie', 'plane': {'x': [0.3, 0.35], 'y': [0.3, 0.35]},
                'layers': [{**GAMUT, 'gamut': name, 'style': 'wire'} for name in ('srgb', 'display-p3')]
            }),
            ('2d', {
                'view': '2d', 'space': 'oklch', 'cut': {'channel': 'l', 'at': 0.6}, 'layers': [
                    GAMUT,
                    *({'type': 'delta-e', 'colors': ['blue'], 'method': m, 'distances': [40]} for m in ('76', '2000'))
                ]
            })
        ) for place in ('inside', 'above', 'side', 'none')
    },
    'reflectance': {'view': 'reflectance', 'layers': [{'type': 'reflectance'}]},
    'easing': {'view': 'easing', 'layers': [{'type': 'easing'}]},
    'mapping': {'view': 'mapping', 'layers': [{'type': 'gamut-sweep'}]},
    'contrast': {'view': 'contrast', 'layers': [{'type': 'contrast'}]},
    **({
        'tone-curve': {'view': 'tone-curve', 'layers': [{'type': 'tone-curve'}]},
        'tone-mapping': {'view': 'tone-mapping', 'layers': [{'type': 'tone-sweep'}]}
    } if TONES else {}),
    'large': {'size': [300, 200], 'scale': 2, 'background': 'rebeccapurple'},
    # One color on its own, right next to where it ends up
    'outside': {
        'view': '2d', 'space': 'oklch', 'cut': {'channel': 'h', 'at': 30}, 'size': [400, 400], 'scale': 2,
        'layers': [{'type': 'gamut-map', 'colors': ['oklch(0.6 0.4 30)'], 'labels': False}]
    },
    # A color above a slice that is without any
    'off': {
        'view': '2d', 'space': 'oklab', 'cut': {'channel': 'l', 'at': 0.8}, 'size': [400, 400], 'scale': 2,
        'layers': [{'type': 'delta-e', 'colors': ['#a03020'], 'distances': [40], 'labels': False}]
    },
    # Slices with room around them, so that all of their outline can be seen
    'half': {
        'view': '2d', 'space': 'oklch', 'cut': {'channel': 'h', 'at': 150}, 'size': [500, 400],
        'plane': {'x': [-0.06, 0.32], 'y': [-0.1, 1.1]}, 'layers': [{'type': 'gamut'}]
    },
    'unrolled': {
        'view': '2d', 'space': 'oklch', 'cut': {'channel': 'l', 'at': 0.6}, 'size': [500, 400],
        'plane': {'polar': False, 'x': [-40, 400], 'y': [-0.06, 0.32]}, 'layers': [{'type': 'gamut'}]
    },
    'tube': {
        'view': '2d', 'space': 'oklch', 'cut': {'channel': 'c', 'at': 0.08}, 'size': [500, 400],
        'plane': {'x': [-40, 400], 'y': [-0.1, 1.1]}, 'layers': [{'type': 'gamut'}]
    },
    'mapped': {
        'view': '2d', 'space': 'oklch', 'cut': {'channel': 'h', 'at': 150},
        'layers': [{'type': 'mapped'}, {'type': 'gamut', 'style': 'wire'}]
    },
    'unmapped': {
        'view': '2d', 'space': 'oklch', 'cut': {'channel': 'h', 'at': 150},
        'plane': {'x': [0, 0.416], 'y': [-0.04, 1.04]},
        'layers': [{'type': 'gamut'}]
    },
    'ball': BALL,
    'ball-above': {**BALL, 'camera': {**BALL['camera'], 'offset': [0, 0, -0.2]}},
    'ball-side': {**BALL, 'camera': {**BALL['camera'], 'roll': 90}},
    'ball-aside': {**BALL, 'camera': {**BALL['camera'], 'roll': 90, 'offset': [0, 0, -0.2]}},
    'ball-many': {**BALL, 'layers': [{**BALL['layers'][0], 'distances': [15, 30]}]},
    'ball-clear': {**BALL, 'layers': [{**BALL['layers'][0], 'opacity': 0.4}]},
    'ball-cut': {**BALL, 'cut': {'channel': 'l', 'at': 0.55}},
    'ball-wire': {**BALL, 'layers': [{**BALL['layers'][0], 'style': 'wire'}]},
    # The name of the most colorful hue is above everything else
    'names': {
        'view': '2d', 'space': 'oklch', 'plane': {'polar': False}, 'layers': [{'type': 'munsell', 'stroke': 'blue'}]
    },
    **{
        f'scores-{view}{suffix}': {
            'view': view, 'space': 'oklab', 'layers': [{'type': 'munsell', 'labels': False, 'scores': scores}]
        } for view in ('2d', '3d') for suffix, scores in (('', True), ('-off', False))
    },
    'names-edge': {
        'view': '2d', 'space': 'oklab', 'cut': {'channel': 'l', 'at': 0.7}, 'size': [400, 400], 'walls': False,
        'plane': {'x': [-0.2, 0.2], 'y': [-0.2, 0.2]},
        'layers': [{'type': 'colors', 'colors': ['oklab(0.7 0.18 0)'], 'labels': True}]
    },
    **{
        f'stretch{suffix}': {
            'view': '2d', 'space': 'oklab', 'cut': {'channel': 'l', 'at': 0.7}, 'title': '',
            'plane': {'x': [-0.1, 0.1], 'y': [-0.2, 0.2], 'stretch': stretch},
            'layers': [{'type': 'colors', 'colors': ['oklab(0.7 0.08 0)'], 'labels': False}]
        } for suffix, stretch in (('', True), ('-off', False))
    },
    'lines': {'view': '2d', 'space': 'oklab', 'layers': [
        {'type': 'interpolate'}, {'type': 'harmony'}, {'type': 'gamut-map', 'trace': True}, {'type': 'delta-e'}
    ]}
}


@unittest.skipUnless(os.environ.get('CI') or util.has_browser(), 'There is no browser to draw with')
class TestRender(unittest.TestCase):
    """Test images, which are all drawn at once as starting a browser is slow."""

    @classmethod
    def setUpClass(cls):
        """Draw everything."""

        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        folder = Path(temp.name)
        for name, given in SCENES.items():
            (folder / f'{name}.json').write_text(json.dumps({'size': [400, 400], 'detail': 'draft', **given}), 'utf-8')
        done = subprocess.run(
            [sys.executable, '-m', 'coloraide_explorer', 'render', *(f'{n}.json' for n in SCENES), '-o', 'out'],
            cwd=folder, capture_output=True, text=True, timeout=300
        )
        if done.returncode:
            raise AssertionError(f'Drawing failed:\n{done.stdout}{done.stderr}')
        cls.images = {}
        for name in SCENES:
            with Image.open(folder / 'out' / f'{name}.png') as image:
                cls.images[name] = image.convert('RGB')

    def share(self, name, test):
        """Get how much of an image passes a test."""

        image = self.images[name]
        counts = image.getcolors(image.width * image.height)
        return sum(n for n, rgb in counts if test(*rgb)) / (image.width * image.height)

    @staticmethod
    def vivid(r, g, b):
        """Check if a color is not gray."""

        return max(r, g, b) - min(r, g, b) > 40

    def center(self, name, test):
        """Get the middle of all pixels that pass a test."""

        image = self.images[name]
        pixels = image.load()
        found = [(x, y) for x in range(image.width) for y in range(image.height) if test(*pixels[x, y])]
        return [sum(values) / len(values) for values in zip(*found)]

    def test_size(self):
        """Test the size, and that it can be scaled."""

        self.assertEqual(self.images['empty'].size, (400, 400))
        self.assertEqual(self.images['large'].size, (600, 400))

    def test_background(self):
        """Test the background of the themes, and one that was chosen."""

        self.assertEqual(self.images['large'].getpixel((2, 2)), (102, 51, 153))
        self.assertLess(max(self.images['solid'].getpixel((2, 2))), 80)
        self.assertEqual(self.images['light'].getpixel((2, 2)), (255, 255, 255))

    def test_board(self):
        """Test that plots are on a color of their own, unless the background was chosen."""

        def board(*rgb):
            return rgb in ((235, 235, 235), (60, 60, 60))

        for name in ('light', 'light-2d', 'light-cie', 'light-easing', 'solid', 'cie-line'):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, board), 0.03)
        # The edges of text can be any gray
        self.assertLess(self.share('light-own', board), 0.001)

    def test_stretch(self):
        """Test that ranges fill the plot if they are stretched, and that both axes have the same scale otherwise."""

        def middle(name):
            pixels = self.images[name].load()
            found = [x for x in range(400) for y in range(76, 340) if self.vivid(*pixels[x, y])]
            return sum(found) / len(found)

        # There are 72 pixels to the left of the plot, and 28 to the right, and it is less high than wide
        self.assertAlmostEqual(middle('stretch'), 72 + 300 * 0.9, delta=2)
        self.assertAlmostEqual(middle('stretch-off'), 72 + 150 + 0.08 * (400 - 76 - 60) / 0.4, delta=2)

    def test_wheel(self):
        """Test that a color wheel stays round when it is seen closer or from further away."""

        def corner(name):
            # Between the circle and the corner of the square that is around it
            image = self.images[name]
            return image.getpixel((round(image.width * 0.19), round(image.height * 0.2)))

        for name in ('wheel', 'wheel-close', 'wheel-far'):
            with self.subTest(name=name):
                self.assertEqual(corner(name), (36, 36, 36))
        self.assertNotEqual(corner('wheel-part'), (36, 36, 36))
        # Colors fill all of the circle, or only some of the middle
        colors = [self.share(name, lambda *rgb: max(rgb) > 120) for name in ('wheel-close', 'wheel', 'wheel-far')]
        self.assertGreater(colors[0], 0.35)
        self.assertGreater(colors[0], colors[1])
        self.assertGreater(colors[1], colors[2])

    def test_wheel_axis(self):
        """Test that layers cover what the rings of a color wheel stand for, unless that is on top."""

        def dark(name):
            # All colors of the slice are bright, but what is around text, halfway between two hues, isn't
            image = self.images[name]
            (x, y), size = (v // 2 for v in image.size), image.width // 50
            spots = ((x + n + i, y + n - i) for n in range(image.width // 7) for i in range(-size, size + 1))
            return sum(max(image.getpixel(spot)[:3]) < 80 for spot in spots)

        self.assertEqual(dark('axis-under'), 0)
        self.assertGreater(dark('axis-over'), 10)

    def test_legend(self):
        """Test that legends are on the same color as plots are, unless the background was chosen."""

        def tiles(name, top, bottom):
            image = self.images[name]
            return image.crop((0, top, image.width, bottom)).getcolors(image.width * image.height)

        for name, top, bottom in (('chart', 76, 100), ('cie', 80, 380)):
            with self.subTest(name=name):
                # Nothing else there is on it, as colors are all over the diagram
                found = {rgb: n for n, rgb in tiles(f'legend-{name}', top, bottom)}
                self.assertGreater(found.get((235, 235, 235), 0), 800)
                # The white line is there
                self.assertGreater(found.get((255, 255, 255), 0), 40)
                own = {rgb: n for n, rgb in tiles(f'legend-{name}-own', top, bottom)}
                self.assertLess(own.get((235, 235, 235), 0), 20)

    def test_legend_dashes(self):
        """Test that the casing of a dashed line in a legend leaves the gaps empty."""

        pixels = self.images['dashes'].load()
        # Only blue is dark enough to have casing, and nothing else there is blue
        spots = [
            (x, y) for x in range(400) for y in range(70, 105)
            if pixels[x, y][2] > 200 and pixels[x, y][2] - pixels[x, y][0] > 100 and pixels[x, y][1] < 130
        ]
        left, right = min(x for x, _ in spots), max(x for x, _ in spots)
        middle = sum(y for _, y in spots) // len(spots)
        self.assertGreater(right - left, 15)
        self.assertLess(right - left, 25)
        self.assertGreater(sum(pixels[x, middle] == (60, 60, 60) for x in range(left, right)), 3)

    def test_legend_place(self):
        """Test that a legend outside of a plot makes room for itself, and covers nothing."""

        def colors(name):
            # How far to the right, and to the top, there are colors, past what the legend itself has
            image = self.images[name]
            pixels = image.load()
            spots = [(x, y) for x in range(image.width) for y in range(100, image.height) if self.vivid(*pixels[x, y])]
            return max(x for x, y in spots if y > 140), min(y for _, y in spots)

        inside, above, side, none = (colors(f'place-cie-{place}') for place in ('inside', 'above', 'side', 'none'))
        self.assertEqual(inside, none)
        self.assertEqual(above[0], none[0])
        self.assertGreater(above[1], none[1] + 15)
        self.assertLess(side[0], none[0] - 60)
        for name in ('cie', '2d'):
            with self.subTest(view=name):
                images = {self.images[f'place-{name}-{p}'].tobytes() for p in ('inside', 'above', 'side', 'none')}
                self.assertEqual(len(images), 4)

    def test_xray(self):
        """Test that what is behind a solid is only seen if it should be, and that names go with their colors."""

        images = {name: self.images[f'xray-{name}'].tobytes() for name in (
            'front', 'front-off', 'behind', 'behind-off', 'line', 'line-off', 'none', 'none-off'
        )}
        # There is nothing to hide
        self.assertEqual(images['front'], images['front-off'])
        self.assertEqual(images['none'], images['none-off'])
        self.assertNotEqual(images['front'], images['none'])
        # It is as if it wasn't there, name included
        for name in ('behind', 'line'):
            with self.subTest(name=name):
                self.assertNotEqual(images[name], images['none'])
        self.assertEqual(images['behind-off'], images['none'])

    def test_walls(self):
        """Test that walls are behind everything, and that there is a line for the axis without them."""

        def tile(r, g, b):
            return r == g == b == 60

        for kind in ('box', 'round'):
            for side in ('above', 'below'):
                with self.subTest(kind=kind, side=side):
                    name = f'walls-{kind}-{side}'
                    self.assertGreater(self.share(name, tile), self.share(f'{name}-off', tile) * 1.5)
                    # The line is the only thing that is not there with walls
                    gray = [self.share(n, lambda r, g, b: r > 110) for n in (name, f'{name}-off')]
                    self.assertGreater(gray[1], gray[0])

    def test_below(self):
        """Test that the grid is always on the other side of what is shown."""

        def middle(name):
            pixels = self.images[name].load()
            rows = [y for y in range(400) for x in range(400) if pixels[x, y] == (235, 235, 235)]
            return sum(rows) / len(rows)

        self.assertGreater(middle('above'), 230)
        self.assertLess(middle('below'), 170)
        # Nothing is in front of the solid, so the middle of it is all the same
        middle = self.images['below-solid'].crop((180, 180, 220, 220))
        self.assertEqual(len(middle.getcolors()), 1)

    def test_title(self):
        """Test that the title is clear of what is written around the grid when that is at the top."""

        above, below = (self.images[f'{side}-title'].crop((0, 0, 400, 46)).tobytes() for side in ('above', 'below'))
        self.assertEqual(above, below)

    def test_cut_wire(self):
        """Test that a cut through wires is outlined, as there is nothing else to show where it is."""

        def ink(r, g, b):
            return min(r, g, b) > 200

        self.assertGreater(self.share('cut-wire', ink), self.share('empty', ink) + 0.001)

    def test_cut_face(self):
        """Test that wires can have a face where they are cut."""

        self.assertGreater(self.share('cut-face', self.vivid), self.share('cut-wire', self.vivid) * 2)

    def test_inside(self):
        """Test that slices can be inside of something whole, and that the cut of the scene leaves them alone."""

        whole, one, several = (self.share(n, self.vivid) for n in ('whole-wire', 'inside-one', 'inside'))
        self.assertGreater(one, whole * 1.5)
        self.assertGreater(several, one * 1.05)
        self.assertGreater(self.share('inside-cut', self.vivid), 0.02)

    def test_cut_nothing(self):
        """Test that a cut that has nothing to remove makes no difference."""

        for name, none in (('top', 'top-none'), ('top-close', 'top-none'), ('bottom', 'bottom-none')):
            with self.subTest(name=name):
                self.assertEqual(self.images[f'end-{name}'].tobytes(), self.images[f'end-{none}'].tobytes())

    def test_cut_range(self):
        """Test that a cut can leave what is in a range, or everything else, just like volumes do."""

        for name, other in (
            *((n, f'{n}-volume') for n in (
                'once', 'once-flip', 'through', 'light', 'light-flip', 'wedge', 'wedge-flip', 'axis', 'axis-flip',
                'tube', 'tube-flip'
            )),
            ('light-flip', 'light-two'), ('wedge-flip', 'wedge-two')
        ):
            with self.subTest(name=name, other=other):
                cut, volume = (self.images[f'range-{n}'].tobytes() for n in (f'{name}-cut', other))
                self.assertGreater(self.share(f'range-{name}-cut', self.vivid), 0.01)
                # Only edges can be slightly different
                self.assertLess(sum(abs(a - b) > 24 for a, b in zip(cut, volume)) / len(cut), 0.001)

    def test_peak(self):
        """Test that slices and volumes can be as bright as the gamut that they are a part of."""

        def red(r, g, b):
            return r > 100 and max(g, b) < 60

        cut, volume = (self.images[f'bright-{n}'].tobytes() for n in ('cut', 'volume'))
        self.assertGreater(self.share('bright-cut', self.vivid), 0.01)
        self.assertLess(sum(abs(a - b) > 24 for a, b in zip(cut, volume)) / len(cut), 0.001)
        self.assertGreater(self.share('bright-slice-1000', red), 0.01)
        self.assertLess(self.share('bright-slice-None', red), 0.001)

    def test_fill(self):
        """Test that a gamut fills the plot, even if it is slightly larger than a whole step of the grid."""

        self.assertGreater(self.share('fill-okhsv', self.vivid), self.share('fill-hsv', self.vivid) * 0.9)

    def test_cut_below(self):
        """Test that faces that can be seen through don't hide what is behind them."""

        def reddish(r, g, b):
            return r > 70 and r > g * 2

        self.assertLess(self.share('behind-nothing', reddish), 0.001)
        for name in ('solid', 'clear', 'slice'):
            with self.subTest(name=name):
                self.assertGreater(self.share(f'behind-{name}', reddish), 0.01)

    def test_hollow(self):
        """Test that a volume is seen through walls that go around, no matter on which side of them it is."""

        def red(r, g, b):
            return r > 90 and r > g * 2

        whole = self.share('hollow-alone', red)
        self.assertGreater(whole, 0.01)
        for name in ('core', 'around', 'ring', 'gap'):
            with self.subTest(name=name):
                self.assertGreater(self.share(f'hollow-{name}', red), whole * 0.95)

    def test_cut_all(self):
        """Test that volumes are only cut by the scene if asked to, and that it doesn't matter what is cut first."""

        for channel, flip in (('h', False), ('h', True), ('c', False), ('c', True)):
            with self.subTest(channel=channel, flip=flip):
                same = f'range-all-{channel}-{flip}'
                one, other = (self.images[f'{same}-{name}'].tobytes() for name in ('one', 'other'))
                self.assertGreater(self.share(f'{same}-one', self.vivid), 0.005)
                self.assertLess(sum(abs(a - b) > 24 for a, b in zip(one, other)) / len(one), 0.001)
                self.assertNotEqual(other, self.images['range-all-left'].tobytes())

    def test_cut_range_same(self):
        """Test that ranges that come down to a single cut, or none, look the same as one."""

        for name, same in (('half', 'half-at'), ('low', 'low-at'), ('low-flip', 'low-at-flip'), ('all', 'all-at')):
            with self.subTest(name=name):
                self.assertEqual(self.images[f'range-{name}'].tobytes(), self.images[f'range-{same}'].tobytes())

    def test_volume_parts(self):
        """Test that volumes have everything that is in their range, and nothing else."""

        def red(r, g, b):
            return r > 200 and max(g, b) < 60

        def blue(r, g, b):
            return b > 200 and max(r, g) < 60

        for name, space in (
            ('light', 'oklch'), ('half', 'oklch'), ('wedge', 'oklch'), ('hue', 'oklab'), ('axis', 'oklab'),
            ('tube', 'oklch'), ('chroma', 'oklab')
        ):
            with self.subTest(name=name):
                parts = [self.share(f'parts-{name}', test) for test in (red, blue)]
                self.assertGreater(min(parts), 0.005)
                self.assertAlmostEqual(sum(parts) / self.share(f'parts-whole-{space}', red), 1, delta=0.03)

    def test_volume(self):
        """Test that a volume can be in the gamut that it is a part of, have a border, and be seen through."""

        def bright(*rgb):
            # Slightly blue as well
            return min(rgb) > 180

        def red(limit):
            return lambda r, g, b: r - max(g, b) > limit

        # What is in front of it is only blue enough to tint it
        self.assertGreater(self.share('volume', red(100)), 0.03)
        self.assertGreater(self.share('volume', bright), self.share('volume-borderless', bright) + 0.002)
        self.assertLess(self.share('volume-clear', red(100)), self.share('volume', red(100)) * 0.1)
        self.assertGreater(self.share('volume-clear', red(20)), self.share('volume', red(100)) * 0.5)

    def test_unrolled(self):
        """Test that nothing is drawn twice, or missing, where a slice that is unrolled has the least chroma."""

        for space in ('oklch', 'cam16-jmh'):
            with self.subTest(space=space):
                image = self.images[f'unrolled-{space}']
                # Each column goes from the plot, over what is red, to what is below it, with lines of the grid on it
                levels = [
                    [r - max(g, b) for r, g, b in image.crop((x, 0, x + 1, image.height)).get_flattened_data()]
                    for x in range(image.width // 5, image.width * 4 // 5, 7)
                ]
                most = max(max(column) for column in levels)
                usual = statistics.median(v for column in levels for v in column if v > 20)
                self.assertLess(most, usual * 1.3)
                for column in levels:
                    shown = [i for i, v in enumerate(column) if v > 20]
                    self.assertEqual(len(shown), shown[-1] - shown[0] + 1)

    def test_area_parts(self):
        """Test that areas have everything that is in their ranges, and that what is left has everything else."""

        def red(r, g, b):
            return r > 200 and max(g, b) < 60

        def blue(r, g, b):
            return b > 200 and max(r, g) < 60

        for name, *_ in AREAS:
            with self.subTest(name=name):
                parts = [self.share(f'area-{name}-{part}', test) for part, test in (('in', red), ('rest', blue))]
                self.assertGreater(min(parts), 0.01)
                self.assertAlmostEqual(sum(parts) / self.share(f'area-{name}-whole', red), 1, delta=0.01)
        # These are a known part of all that there is
        box = self.share('area-inks-in', red) / self.share('area-inks-whole', red)
        self.assertAlmostEqual(box, 0.4 * 0.6, delta=0.005)

    def test_area(self):
        """Test that an area is on top of gamuts, and can have a border, and be seen through."""

        def red(r, g, b):
            return r > 200 and max(g, b) < 60

        def bright(*rgb):
            return min(rgb) > 200

        self.assertGreater(self.share('area', red), 0.01)
        self.assertGreater(self.share('area-larger', red), 0.001)
        self.assertEqual(self.share('area-clear', red), 0)
        self.assertGreater(self.share('area', bright), self.share('area-borderless', bright) * 2)

    def test_solid(self):
        """Test that a gamut has all kinds of colors, and that there are none without it."""

        self.assertEqual(self.share('empty', self.vivid), 0)
        for name in ('solid', 'light', 'cut'):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, self.vivid), 0.03)
        self.assertGreater(self.share('cloud', self.vivid), 0.01)

    def test_cloud(self):
        """Test that clouds can be seen through, which leaves little of their color."""

        self.assertLess(self.share('cloud-clear', self.vivid), self.share('cloud', self.vivid) * 0.2)
        self.assertGreater(self.share('cloud-clear', lambda *rgb: max(rgb) - min(rgb) > 8), 0.01)

    def test_slice(self):
        """Test that the colors of a slice are as light as they should be."""

        def right(r, g, b):
            return abs(Color('srgb', [r / 255, g / 255, b / 255]).convert('oklab')['lightness'] - 0.7) < 0.02

        shown = self.share('slice', self.vivid)
        self.assertGreater(shown, 0.1)
        self.assertGreater(self.share('slice', lambda *rgb: self.vivid(*rgb) and right(*rgb)), shown * 0.9)

    def test_slice_border(self):
        """Test that the border of a slice can be turned off, which leaves all of what it is around."""

        def bright(*rgb):
            return min(rgb) > 225

        self.assertGreater(self.share('border', bright), self.share('border-off', bright) + 0.005)
        self.assertGreater(self.share('border-off', self.vivid), self.share('border', self.vivid))

    def test_inks(self):
        """Test that a slice of CMYK has all of the ink that it holds, and none of what it doesn't have."""

        self.assertGreater(self.share('inks', lambda r, g, b: self.vivid(r, g, b) and b < 30), 0.3)
        self.assertLess(self.share('inks', lambda r, g, b: self.vivid(r, g, b) and b > 60), 0.01)

    def test_outside(self):
        """Test that a color outside of the gamut is filled in, and that it is a diamond."""

        image = self.images['outside']
        pixels = image.load()
        spots = [(x, y) for x in range(image.width) for y in range(image.height) if self.vivid(*pixels[x, y])]
        # The one furthest to the right is outside
        far = max(x for x, _ in spots)
        shape = {(x, y) for x, y in spots if x > far - 40}
        rows = [y for _, y in shape]
        middle = (min(rows) + max(rows)) // 2
        width = [sum((x, y) in shape for x in range(far - 40, far + 1)) for y in range(min(rows), max(rows) + 1)]
        at = middle - min(rows)
        # Without a hole, and half as wide halfway to the top
        self.assertGreater(width[at], len(width) * 0.8)
        self.assertLess(width[at // 2], width[at] * 0.7)

    def test_off_slice(self):
        """Test that a color that is not on the slice is filled in, and that it is a pentagon."""

        image = self.images['off']
        pixels = image.load()
        spots = [(x, y) for x in range(image.width) for y in range(image.height) if self.vivid(*pixels[x, y])]
        rows = [y for _, y in spots]
        width = [sum(y == row for y in rows) for row in range(min(rows), max(rows) + 1)]
        widest = max(width)
        # Without a hole, with a point at the top, the widest above the middle, and a flat bottom that is less wide
        self.assertGreater(len(spots), len(width) * widest * 0.55)
        self.assertLess(width[0], widest * 0.5)
        self.assertLess(width.index(widest), len(width) / 2)
        self.assertTrue(widest * 0.4 < width[-1] < widest * 0.85, width)

    def test_mapped(self):
        """Test that colors outside of a gamut are filled in, and that those on the inside are the same as always."""

        image, other = (self.images[name].load() for name in ('mapped', 'unmapped'))
        # Upwards, chroma is about a tenth and the most
        for x, y, inside in ((140, 160, True), (340, 200, False)):
            self.assertTrue(self.vivid(*image[x, y]))
            self.assertEqual(self.vivid(*other[x, y]), inside)
            if inside:
                self.assertTrue(all(abs(a - b) < 6 for a, b in zip(image[x, y], other[x, y])))

    def test_closed(self):
        """Test that slices are outlined all the way around."""

        def crossed(name, across, at):
            image = self.images[name]
            pixels = image.load()
            # Only what is in the frame
            spots = [(x, at) for x in range(80, 470)] if across else [(at, y) for y in range(85, 340)]
            bright = [min(pixels[spot]) > 190 for spot in spots]
            return sum(b and not a for a, b in pairwise([False, *bright]))

        self.assertEqual(crossed('half', True, 250), 2)
        self.assertEqual(crossed('unrolled', True, 270), 2)
        self.assertEqual(crossed('unrolled', False, 230), 2)
        self.assertEqual(crossed('tube', True, 160), 2)

    def test_cube(self):
        """Test that a space that is narrow in one direction fills the image, unless told otherwise."""

        self.assertGreater(self.share('cube', self.vivid), self.share('narrow', self.vivid) * 1.5)

    def test_hue(self):
        """Test that a cut through a hue only has that hue, even if axes don't have the same scale."""

        def right(r, g, b):
            c = Color('srgb', [r / 255, g / 255, b / 255]).convert('hunter-lab')
            return abs((math.degrees(math.atan2(c['b'], c['a'])) - 30 + 90) % 180 - 90) < 6

        shown = self.share('hue', self.vivid)
        self.assertGreater(shown, 0.02)
        self.assertGreater(self.share('hue', lambda *rgb: self.vivid(*rgb) and right(*rgb)), shown * 0.9)

    def test_cie(self):
        """Test that a CIE diagram has the colors of the display."""

        for i in range(3):
            with self.subTest(channel='rgb'[i]):
                found = self.share('cie', lambda *rgb, i=i: rgb[i] > 200 and sum(rgb) - rgb[i] < 120)
                self.assertGreater(found, 0.0005)

    def test_cie_lines(self):
        """Test that lines are only gray where they are in front of all colors, and have none of their own."""

        for name, gray in (
            ('', True), ('-light', True), ('-stroke', False), ('-dim', False), ('-empty', False)
        ):
            with self.subTest(name=name):
                found = self.share(f'cie-line{name}', lambda *rgb: rgb == (96, 96, 96))
                self.assertEqual(found > 0.003, gray, found)

    def test_edge(self):
        """Test that points can have an edge of another color."""

        def red(r, g, b):
            return r > 150 and max(g, b) < 100

        for view in ('3d', '2d'):
            with self.subTest(view=view):
                self.assertGreater(self.share(f'edge-{view}', red), 5e-5)
                self.assertEqual(self.share(f'edge-{view}-own', red), 0)

    def test_surfaces(self):
        """Test that surfaces of the same difference are solids that can be seen through, and cut."""

        def red(r, g, b):
            return r > 240 and max(g, b) < 15

        whole = self.share('ball', red)
        self.assertGreater(whole, 0.01)
        # It can be somewhere else than in the middle
        self.assertAlmostEqual(self.share('ball-above', red), whole, delta=whole * 0.1)
        self.assertLess(self.center('ball-above', red)[1], self.center('ball', red)[1] - 20)
        # Up is to the right if the camera lies on its side
        before, after = (self.center(name, red) for name in ('ball-side', 'ball-aside'))
        self.assertGreater(after[0], before[0] + 20)
        self.assertAlmostEqual(after[1], before[1], delta=3)
        # What is inside of it is hidden
        self.assertAlmostEqual(self.share('ball-many', red), whole, delta=whole * 0.05)
        self.assertLess(self.share('ball-clear', red), whole * 0.01)
        self.assertGreater(self.share('ball-clear', self.vivid), whole * 0.8)
        self.assertLess(self.share('ball-wire', red), whole * 0.1)
        self.assertGreater(self.share('ball-wire', lambda r, g, b: r - max(g, b) > 20), whole * 0.1)
        self.assertGreater(self.share('ball-cut', red), whole * 0.3)

    def test_filters(self):
        """Test that no color is left without color, whether filtered here or by the graphics card."""

        for name in ('slice', 'cie'):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, self.vivid), 0.1)
                self.assertEqual(self.share(f'{name}-filter', self.vivid), 0)
                self.assertEqual(self.share(f'{name}-filters', self.vivid), 0)
                # Both were used
                self.assertNotEqual(self.images[f'{name}-filter'], self.images[f'{name}-filters'])

    def test_lines(self):
        """Test that everything else shows up."""

        tones = ['tone-curve', 'tone-mapping'] if TONES else []
        for name in ('channels', 'reflectance', 'easing', 'mapping', 'contrast', 'lines', *tones):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, lambda r, g, b: max(r, g, b) > 120), 0.005)

    def test_names(self):
        """Test that there is room for a name that is past the end of its line."""

        pixels = self.images['names'].load()
        # Inside of the frame, and around the hue
        spots = [(x, y) for y in range(80, 330) for x in range(150, 200)]
        top = min(y for x, y in spots if self.vivid(*pixels[x, y]))
        self.assertGreater(sum(min(pixels[x, y]) > 200 for x, y in spots if y < top), 20)

    def test_names_edge(self):
        """Test that a name is on the other side of its color if it would be cut off."""

        pixels = self.images['names-edge'].load()

        def written(across):
            return sum(min(pixels[x, y]) > 200 for x in across for y in range(180, 230))

        self.assertEqual(written(range(396, 400)), 0)
        self.assertGreater(written(range(210, 330)), 100)

    def test_scores(self):
        """Test that scores are below everything else, which makes room for them."""

        def written(name):
            # At the start of the last line, where there is hardly anything else. How much it is depends on the font.
            pixels = self.images[name].load()
            return sum(min(pixels[x, y]) > 120 for x in range(20, 120) for y in range(362, 384))

        for view in ('2d', '3d'):
            with self.subTest(view=view):
                there, without = written(f'scores-{view}'), written(f'scores-{view}-off')
                self.assertGreater(there, 50)
                self.assertLess(without, there / 5)
        # The whole plot is still there, only that it is smaller
        frame = [self.images[name].load() for name in ('scores-2d', 'scores-2d-off')]
        ends = [max(y for y in range(400) if pixels[80, y] == (60, 60, 60)) for pixels in frame]
        self.assertLess(ends[0], ends[1] - 50)
