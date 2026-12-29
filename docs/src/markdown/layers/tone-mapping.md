# Tone Mapping

HDR colors can be many times brighter than what a display can show. Tone mapping darkens them to make them fit. There are two
ways to look at it: the curve that it follows, and what that does to a color.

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
`color`   | `"orange"`                         | Color to make brighter. How bright it already is makes no difference.
`range`   | `null`                             | How bright it gets, such as `[100, 4000]`, `null` being up to `source`.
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

Use several layers to compare a different `blend`, different peaks, or colors. The first one decides on `shift`.
