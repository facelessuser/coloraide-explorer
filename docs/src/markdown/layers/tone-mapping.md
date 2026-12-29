# Tone Mapping

HDR colors can be many times brighter than what a display can show. Tone mapping darkens them to make them fit. There are
three ways to look at it: the curve that it follows, what that does to a color, and the path that the color takes.

These layers are only there if the version of ColorAide can tone map. If it can't, scenes that use them are refused.

All luminance is in cd/m².

## Tone Curve

`tone-curve` shows what luminance each of `methods` turns every luminance into. It is shown with the `view`
[`tone-curve`](../scenes/charts.md#tone-curve).

```json
{"type": "tone-curve", "source": 4000, "target": 1000}
```

Field     | Default                  | Description
--------- | ------------------------ | -----------
`methods` | `["bt2390", "reinhard"]` | Methods to use.
`source`  | `1000`                   | Peak luminance of the source.
`target`  | `null`                   | Peak luminance of the target, `null` being that of SDR white.
`white`   | `203`                    | Luminance of SDR white.
`options` | `{}`                     | Options of the methods.

Use several layers to compare peaks.

## Tone Sweep

`tone-sweep` takes a color, makes it brighter and brighter, and tone maps every one of these colors in each way that
`methods` and `apply` can be combined. It is shown with the `view` [`tone-mapping`](../scenes/charts.md#tone-mapping).

```json
{"type": "tone-sweep", "color": "orange", "apply": ["max", "channels"]}
```

Field     | Default                            | Description
--------- | ---------------------------------- | -----------
`color`   | `"orange"`                         | Color to make brighter.
`range`   | `null`                             | How bright it gets, such as `[100, 4000]`, `null` being from 10 up to `source`, or the color if it is brighter.
`methods` | `["bt2390"]`                       | Methods to use.
`apply`   | `["max", "luminance", "channels"]` | What the curve is applied to.
`blend`   | `0`                                | How much of `channels` to mix into `max`, from 0 to 1.
`source`  | `1000`                             | Peak luminance of the source.
`target`  | `null`                             | Peak luminance of the target, `null` being that of SDR white.
`white`   | `203`                              | Luminance of SDR white.
`options` | `{}`                               | Options of the methods, such as `{"space": "srgb-linear"}`.
`fitted`  | `true`                             | Show channels after `fit` has brought colors into `display`.
`shift`   | `false`                            | Show how much channels change. Otherwise, show their values, the original being a dashed line.

Tone mapped colors can still be outside of a gamut, so `fitted` shows where they really end up, and compares that to using
only `fit`. Turn it off to see what tone mapping does on its own, or if the `target` is brighter than SDR white, which
`display` can't show.

It doesn't matter how bright the color already is, but a line shows where that is.

Use several layers to compare a different `blend`, different peaks, or colors. The first one decides on `shift`.

## Tone Map

`tone-map` shows where tone mapping takes colors, in each way that `methods` and `apply` can be combined. Give it HDR colors,
as others are hardly changed.

```json
{"type": "tone-map", "colors": ["color(rec2100-pq 0.75 0.65 0.5)"], "samples": 4}
```

Field     | Default                             | Description
--------- | ----------------------------------- | -----------
`colors`  | `["color(rec2100-linear 4 2 0.4)"]` | Colors to tone map.
`range`   | `null`                              | How bright the path goes, such as `[100, 4000]`.
`methods` | `["bt2390"]`                        | Methods to use.
`apply`   | `["max", "channels"]`               | What the curve is applied to.
`blend`   | `0`                                 | How much of `channels` to mix into `max`, from 0 to 1.
`source`  | `1000`                              | Peak luminance of the source.
`target`  | `null`                              | Peak luminance of the target, `null` being that of SDR white.
`white`   | `203`                               | Luminance of SDR white.
`options` | `{}`                                | Options of the methods.
`fitted`  | `true`                              | Show where `fit` takes what is still outside of `display`.
`samples` | `0`                                 | How many more colors to tone map, evenly spaced along the path.
`labels`  | `true`                              | Name the original, and each way to tone map.

Colors that are outside of `display` are a diamond. With `fitted`, a thin line goes from there to where they end up. The
original has one as well, to compare it to only using `fit`.

Every color is on a path, which is the same color getting brighter. The thin one is without tone mapping, and the others are
with it. They start next to black, and go up to the peak of the source, or up to the color if that is brighter, which `range`
can change.

`samples` shows what happens to other colors on the path, each of which is connected to what it is turned into. From one to the
next, they are as many times brighter, starting from 10 cd/m² unless there is a `range`.

`max` and `luminance` don't change the chromaticity, so they stay on the path of the original, and are a single point in a
CIE diagram. Add a `gamut` to see where colors leave it, and another one with a [`peak`](gamuts.md#gamut) to see what
the source has.

In 2D, unless the scene has a `cut` that says otherwise, the slice goes through what the first color is tone mapped to.
