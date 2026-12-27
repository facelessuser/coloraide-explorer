[![Donate via PayPal][donate-image]][donate-link]
[![Coverage Status][codecov-image]][codecov-link]
[![PyPI Version][pypi-image]][pypi-link]
[![PyPI Downloads][pypi-down]][pypi-link]
[![PyPI - Python Version][python-image]][pypi-link]
[![License][license-image-mit]][license-link]

# ColorAide Explorer

An environment to explore color spaces with [ColorAide](https://github.com/facelessuser/coloraide), and to regenerate what
is found from the command line. It needs nothing but Python and a browser.

![The window, with an interpolation from blue to yellow in 3D and its controls](https://raw.githubusercontent.com/facelessuser/coloraide-explorer/main/images/screenshot.png)

```
pip install coloraide-explorer
```

- `explore` opens in the default browser, which needs WebGL 2. It runs in Chromium, and also in Firefox and Safari's engine.
- `render` uses Chrome, Chromium, Edge, Brave, or Firefox, in that order. Use `--browser`, or the `EXPLORER_BROWSER`
  environment variable, to pick one. Safari cannot draw without a window. Where the graphics card cannot be used, all but
  Firefox continue without it, which is slower.
- Creating images with `display` set to `display-p3` needs a Chromium based browser, as Firefox can only create sRGB
  images. It fails instead of creating an image with the wrong colors.

```
coloraide-explorer explore                       # Open the window
coloraide-explorer explore mine.json             # Open a scene, creating it when saved
coloraide-explorer render mine.json -o mine.png  # Draw a scene without a window
coloraide-explorer render --all -o folder        # Draw all the scenes in `scenes`
```

"Upscale" draws lines and text larger, which otherwise get lost on a large screen. It normally follows the size of the
window. It belongs to the browser, not to the scene, so it has no effect on images. Those have `size` and `scale`.

Scenes work like files in an editor. Whatever is opened, from the command line or from the list, is what "Save" writes to.
"Save scene as" creates another file, and from then on, that is the one being worked on. A new scene has no file until it
is saved. Names without a folder go next to the current scene, or in `scenes` if it is new.

`scenes` is a folder where the command is run from, and the list has every scene that is in it. Use `--scenes` for another
folder, which also works for `render --all`:

```
coloraide-explorer explore --scenes path/to/folder
```

There are a few scenes to start from in [`examples`](https://github.com/facelessuser/coloraide-explorer/tree/main/examples),
at least one for every view. They are not installed with the package. From a checkout, open them with:

```
coloraide-explorer explore --scenes examples
```

`explore` says which ColorAide it is using. The command always uses the one that is installed. To use the one in the
current folder, such as a checkout of ColorAide, run it as a module instead. Restart it after changing ColorAide.

```
python3 -m coloraide_explorer explore
```

To have the spaces of [ColorAide Extras](https://github.com/facelessuser/coloraide-extras), use `--extras`. For those of a
project, `--color` says where its Color object is. Both work with `explore` and `render`, and `EXPLORER_COLOR` does the
same as `--color` for all commands. Where they are looked for is the same as with ColorAide.

```
coloraide-explorer explore --extras
python3 -m coloraide_explorer explore --color project.colors:Color
```

Whatever a Color object lacks is added to a copy of it, so everything that ColorAide has can be used as well. Scenes don't
say which one they need.

`render` reads from standard input when given `-`, and can change parts of a scene as it draws:

```
coloraide-explorer render mine.json -o mine.png --set space=oklab --set camera.azimuth=30 --set layers.0.gamut=rec2020
```

`--theme` draws in another theme, no matter which one the scene has. With `both`, there are two images of every scene, which
have the theme added to their name, such as `mine-dark.png` and `mine-light.png`:

```
coloraide-explorer render mine.json -o mine.png --theme light
coloraide-explorer render --all -o folder --theme both
```

`--suffix` adds something to the name of every image, such as to draw only the light ones again without replacing others. The
equal sign is needed if it starts with a dash:

```
coloraide-explorer render --all -o folder --theme light --suffix=-light
```

It fails, with a non-zero exit code, if a scene contains anything that isn't recognized.

## Scenes

A scene is JSON, and anything that is left out gets a default. The window shows the full JSON of what it is drawing.

```json
{
  "space": "oklch",
  "cut": {"channel": "h", "at": 30},
  "camera": {"azimuth": 300, "elevation": 20},
  "layers": [
    {"type": "gamut", "gamut": "srgb"},
    {"type": "gamut", "gamut": "display-p3", "style": "wire"},
    {"type": "gamut-map", "colors": ["color(display-p3 0 1 0)"], "methods": ["clip", "raytrace"]}
  ]
}
```

- `cut.at` is in the units of the channel that is cut.
- `camera.focus` is a color to look at, which allows for getting much closer to it.
- `proportions` is how axes compare in 3D. With `cube`, each of them fills the same room. `fit` is the same, except that both
  color axes of a Lab-like space are centered and have the same scale, so that hues are where they should be. With `true`,
  all of them have the same scale. In 2D, color axes always have the same scale, so that circles stay circles.
- `weights`, on `mix` and `average`, are relative to each other. In a `mix`, colors are as large as their share, thick
  lines are where the mix goes as each color takes over, and thin lines are all the mixes of only two of the colors.
- `trace`, on `gamut-map`, shows what ray tracing does instead of only where it ends up, in 3D, 2D, and CIE diagrams. The
  thin line is the path that chroma should be reduced along. Orange lines are the rays, which are only straight in the
  linear RGB space of the gamut, and blue lines are how what they hit is brought back to the path, which is where the next
  ray is aimed. Everything is recorded while ColorAide maps the color, so `rays`, `pspace`, and `adaptive` work in `options`.
- Colors of `gamut-map` that are outside of the gamut are diamonds, and where they end up is a circle. Those that cannot be
  shown have the closest color that can.
- `path`, on `gamut-map`, goes on from where ray tracing ends up until there is no chroma left, which shows the lightness
  that `adaptive` aims for. Other methods, and colors that need no rays, only have a line to where they end up.
- `within`, on `gamut` and `slice`, brings a solid into another gamut, in 3D and 2D. Only what is outside of it moves.
- `face`, on a `gamut` that is a `wire`, fills in where it is cut in 3D, like that of a `solid`. Without it, there is only an
  outline.
- `slice` is a layer that shows a gamut only where it is cut, in 3D. It is not affected by the `cut` of the scene, and there
  can be several, so it can be inside of a `gamut` that is still whole, but is a `wire` or has a low `opacity`. `channel` is
  what it is cut along, which is what goes up if left out, and `at` or `through` is where, just like those of a `cut`.
- `delta-e` draws lines through everything that is just as different from a color, according to `method`. See
  [below](#equal-differences).
- `options`, on the layers that have it, is passed on to ColorAide as is.
- `thickness`, on the scene and on layers with lines, is how many times thicker than usual lines are. The one of a layer is
  on top of that of the scene, which can also be set in `defaults.json`. Marks and grids don't change.
- `stroke`, on layers with lines, is a color for all of them. Otherwise, paths have their own colors in 3D, and lines that
  only connect things have the color of the text. The colors of rays, from `trace`, stay as they are.
- `stroke`, and the `color` of `gamut`, `slice`, and `delta-e`, can be different for each `theme`, such as
  `{"dark": "#a0a0a0", "light": "#606060"}`. A theme that is left out looks as if there was no color. This way, the same
  scene can be drawn for both, using `--theme both`. In the window, turn on "Per theme".
- `casing` is a thin border around lines that keeps them apart from what is behind them. Set it to `true` on a layer, or on
  the scene for all of them. Paths and gamuts can have it in 2D and CIE diagrams, and so can reflectance curves, where only
  those that are close to the background get it. To always have it, set it in `defaults.json`.
- `filter` is what everything is looked at through, such as `{"name": "deutan"}`. See [below](#filters).
- `display` is the space that images are created in, and `fit` is how colors that are outside of it are brought in.

## 2D

A scene with `view` set to `2d` shows the face of its `cut` straight on. Any scene can be switched between the two, and
layers are the same in both: `solid` gamuts are filled in and outlined, `wire` is only the outline, and `cloud` is only
filled in, without a border, so the window calls it `fill`.

- `cut` picks the slice. `channel` is what all of it has in common, and `at` is its value. `through` can be used instead of
  `at` to go through a color, such as the one that a harmony starts from.
- In cylindrical spaces, holding lightness shows a color wheel. With `plane.polar` set to `false` it is a chart instead,
  with hue along the bottom and chroma, or saturation, going up. Holding chroma shows hue and lightness.
- `plane.opposite` adds the other side of a slice through hue.
- `plane.even` stretches a color wheel so that the first gamut reaches the edge for every hue.
- Spaces with four channels, such as CMYK and Prismatic, have too many for 3D, but work in 2D, in charts, and as the `space`
  of layers. A slice of CMYK holds two channels: the one of `cut`, and the one in `plane.fixed`, such as `{"y": 0.5}`. If
  left out, it is the last of the others, at 0. With `through`, both of them are those of the color. Only gamuts that have
  every mix of inks can be shown, all of which look the same.
- The red, green, and blue of Prismatic always add up to 1, so holding one channel is enough.
- `plane.x` and `plane.y` are the range to show, everything if `null`. In the window, drag to move, scroll to zoom, and
  double-click to see everything again.
- `mapped` is a layer that shows every color of a slice after it was mapped to `gamut` with `method`, and `options` such as
  `{"adaptive": 0.5}`. Colors that are inside stay the same. It goes as far as channels usually do, such as a chroma of 0.4
  in Oklch, or fills all of `plane.x` and `plane.y` if they are set. Add a `gamut` that is a `wire` after it to see where the
  gamut ends, or a `gamut-map` to see where single colors go. If the `display` can't show all of the gamut, colors are
  brought into it with `fit`, just like all the others. `detail` is how closely colors are looked at.
- Paths are drawn in white, or black in the light theme, as they would disappear in front of their own colors. `steps`, on
  `interpolate`, marks that many colors along the way, evenly spaced along the interpolation. It works in 3D as well.
- Colors that are not on the slice are still shown, as if looking straight through it. For slices through hue in
  cylindrical spaces, they are placed by how colorful they are, no matter their hue.
- `spokes`, on `harmony`, connects colors to the middle, and `within` maps them into a gamut.

## CIE diagrams

A scene with `view` set to `cie` is a chromaticity diagram, which shows colors no matter how light they are. As `space`,
`cut`, and `camera` don't mean anything here, they are ignored.

```json
{
  "view": "cie",
  "diagram": {"chromaticity": "uv-1976"},
  "layers": [
    {"type": "gamut", "gamut": "srgb"},
    {"type": "gamut", "gamut": "pointer-gamut", "style": "wire", "lightness": [30, 60, 90]},
    {"type": "white-points", "whites": ["D50", "D65"]}
  ]
}
```

- `diagram.chromaticity` is `xy-1931`, `uv-1960`, `uv-1976`, or any Lab-like space, in which everything is placed as if it
  had the luminance of white.
- `diagram.white` is the white point that looks white in the background. `fill`, `border`, `wavelengths`, and
  `legend` turn off what isn't needed. More wavelengths are named the closer you look.
- `diagram.opacity` is how opaque the background is, from 0 to 1. With `null`, it is dimmed only if there are gamuts to stand
  out from it. A gamut's own `opacity` is what is inside of it.
- Some spaces, such as `helmlab-metric`, fold over themselves, so that colors end up outside of the border. Turn off
  `border` if it gets in the way.
- Gamuts that are a `wire` are not filled in, and don't dim the background. Gray parts of a gamut are not colors that anyone
  can see.
- `lightness`, on `gamut`, is a list of CIE lightnesses to outline a gamut at, and `luminance` does the same for values of
  luminance from 0 to 1. Without any, all of it is outlined.
- `black-body` is the color of something that glows as it gets hotter. `isotherms` cross it at a temperature, reaching as
  far as `duv` to both sides.
- `temperature` marks temperatures, each with a `duv` if needed, and connects `colors` to the temperature they are closest to.
- `dominant-wavelength` draws a line through a color and a white point, by default that of the color's own space, to both
  sides of the diagram. `wavelengths` does the same for single wavelengths.
- All the other layers work as well, such as to see where an interpolation goes. Colors and gamuts are placed relative to
  the white point of their own space.

## Equal differences

The `delta-e` layer draws a line for each of `distances` around each of `colors`, in 2D and CIE diagrams.

```json
{
  "view": "2d",
  "space": "lab-d65",
  "cut": {"channel": "l"},
  "layers": [
    {"type": "gamut"},
    {"type": "delta-e", "colors": ["#5080c0"], "method": "2000", "distances": [10]},
    {"type": "delta-e", "colors": ["#5080c0"], "method": "76", "distances": [10]}
  ]
}
```

- With several layers, each gets a color of its own, and a legend says which is which. `color` picks one instead.
- Methods don't share a scale. What is 10 for `2000` is closer to 0.1 for `ok`, so `distances` have to fit the method. The
  report says so if nothing on the slice is that far away.
- If a slice has neither `at` nor `through`, it goes through the first of the colors. The mark of a color that is not on the
  slice is a pentagon, and the report says how far away the slice is.
- In CIE diagrams, everything is as bright as the color.
- Lines end where colors can no longer be seen, and nothing is darker than black. `2000` hardly grows anymore far out, so
  its larger distances often get there.
- The color is always the reference, which matters for `94` and `cmc`.

## Filters

`filter` applies one of ColorAide's filters to the colors of a scene, in every view. `protan`, `deutan`, and `tritan` show
what someone with that color vision deficiency sees.

```json
{
  "filter": {"name": "deutan", "amount": 0.6, "options": {"method": "machado"}},
  "layers": [{"type": "gamut"}]
}
```

- `amount` is how strong it is, `null` being the filter's own default. `options` is passed on to the filter as is.
- Colors are filtered after they were brought into the `display`, as that is what someone would be looking at.
- Only what is seen changes. Positions, values, and reports are those of the actual colors.
- Text, and colors that only tell things apart, such as those of curves, legends, and a layer's own `color` or `stroke`, are not
  filtered.
- `opacity` is missing, as there is nothing behind the colors.

## Charts

Four more views are line charts. Point at one to see the values of every curve, and drag, scroll, and double-click as in 2D.
`plane.x` is the range to show.

```json
{
  "view": "channels",
  "space": "oklab",
  "layers": [
    {"type": "interpolate", "colors": ["orange", "rebeccapurple", "lime"], "method": "linear"},
    {"type": "interpolate", "colors": ["orange", "rebeccapurple", "lime"], "method": "natural"}
  ]
}
```

- `channels` shows what every channel of `space` does along `interpolate` layers, each channel with a scale of its own. That
  doesn't have to be the space they interpolate in. Alpha is only there if something is transparent.
- Above that are the colors, underlined where they are outside of `display`. Interpolations are named by what is different
  about them.
- Lines that are the same take turns, as only the last could be seen otherwise. Where a channel is undefined there is a gap.
- Hues are as ColorAide interpolates them if that is in the same `space`, so they can go past a full turn. Otherwise, they
  continue from one color to the next instead of jumping from 360 to 0.
- `reflectance` shows the curves that `spectral` mixing uses, for `reflectance` layers. `parts` splits colors into red,
  green, and blue, and `steps` is how many mixes to show between each color and the next.
- `easing` shows `easing` layers: how far along something is over time, both on the same scale. `handles` are the points that
  pull at a curve, and `extrapolate` shows what comes before and after.
- `mapping` shows what gamut mapping does to a whole row of colors, for `gamut-sweep` layers. See
  [below](#gamut-mapping).
- An easing is `linear`, `ease`, `ease-in`, `ease-out`, `ease-in-out`, `cubic-bezier(x1, y1, x2, y2)`, or `hint(middle)`,
  the last being ColorAide's midpoint. `interpolate` has an `easing` as well, in every view, which is used between each
  color and the next.
- Reflectance is known every 10 nm, and is smooth in between only to be easier to look at. Transparency is ignored.
  Curves can only be exact for colors that are in sRGB.

### Gamut mapping

A `gamut-sweep` takes a color, moves one `channel` of it from one end to the other, and maps every color on the way with each
of `methods`.

```json
{
  "view": "mapping",
  "space": "oklch",
  "layers": [
    {
      "type": "gamut-sweep", "color": "oklch(70% 0.25 0)", "space": "oklch", "channel": "h",
      "gamut": "srgb", "methods": ["clip", "minde-chroma", "raytrace"]
    }
  ]
}
```

- At the top is a strip of colors for each method. The original colors are left blank where the display can't show them.
- Below that is how far each channel of the scene's `space` has shifted, which doesn't have to be the space of the row, and
  how different the colors are according to `difference`. Set `shift` to `false` for the values themselves, with the original
  as a dashed line.
- `range` is how far to go, such as `[0.1, 0.9]`, `null` being all of the channel.
- The report has the average and the largest difference of each method.
- Use several layers to compare `options`, gamuts, or colors. They need to share `space`, `channel`, and `range`, and the
  first one decides on `shift` and `difference`.

## Defaults

`defaults.json`, in the folder that the command is run from, holds what is used when a scene leaves something out, both in the window and when rendering. It can have
anything from the top level of a scene except for `camera`, `cut`, `plane`, `diagram`, `filter`, and `layers`:

```json
{
  "theme": "light",
  "detail": "fine"
}
```

Restart the window after changing it. New scenes are saved with every value, so they stay as they are when the defaults
change. Saving a scene that left something out keeps it that way unless it was changed.

## Development

The project uses [Hatch](https://hatch.pypa.io). `hatch run dev.py3.14:tests` runs the tests, `hatch run dev.py3.14:types` checks
types, `hatch run dev.py3.14:lint` checks the Python code, and `hatch run docs:spellcheck` the spelling, which needs Aspell. The
code of the page is checked with `npm install` and `npm run lint`. Tests that draw need one of the browsers that `render`
uses, and are skipped without one.

In `coloraide_explorer`:

- `scene.py`: what a scene can contain and how it becomes geometry. To add a kind of layer, describe its fields in
  `LAYERS` and add a function to `PLOTS`; the window creates the controls.
- `color.py`: decides which Color object everything uses.
- `commands.py`: what the command line does.
- `server.py`: serves the page and does the math.
- `page/renderer.js`: draws a scene, the same way for the window and for images.
- `chromaticity.py`: the shapes that are in CIE diagrams.
- `trace.py`: records what ray tracing does.
- `contours.py`: follows lines along which something is the same.
- `filters.py`: filters the colors that are shown.
- `curves.py`: the curves that are in charts.
- `page/chart.js`: draws charts.
- `page/flat.js`: arranges 2D scenes and CIE diagrams.
- `page/common.js`: what the drawing code has in common.
- `page/app.js`: the window.

## License

MIT

[codecov-image]: https://img.shields.io/codecov/c/github/facelessuser/coloraide-explorer/main.svg?logo=codecov&logoColor=aaaaaa&labelColor=333333
[codecov-link]: https://codecov.io/github/facelessuser/coloraide-explorer
[pypi-image]: https://img.shields.io/pypi/v/coloraide-explorer.svg?logo=pypi&logoColor=aaaaaa&labelColor=333333
[pypi-down]: https://img.shields.io/pypi/dm/coloraide-explorer.svg?logo=pypi&logoColor=aaaaaa&labelColor=333333
[pypi-link]: https://pypi.python.org/pypi/coloraide-explorer
[python-image]: https://img.shields.io/pypi/pyversions/coloraide-explorer?logo=python&logoColor=aaaaaa&labelColor=333333
[license-image-mit]: https://img.shields.io/badge/license-MIT-blue.svg?labelColor=333333
[license-link]: https://github.com/facelessuser/coloraide-explorer/blob/main/LICENSE
[donate-image]: https://img.shields.io/badge/Donate-PayPal-3fabd1?logo=paypal
[donate-link]: https://www.paypal.me/facelessuser
