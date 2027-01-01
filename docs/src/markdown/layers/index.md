# Layers

`layers` is a list of everything that is drawn. Each has a `type`, and later ones are drawn on top of earlier ones where the
view is flat.

```json
{
  "layers": [
    {"type": "gamut", "gamut": "srgb"},
    {"type": "colors", "colors": ["orange", "purple"], "labels": true}
  ]
}
```

Layer                                                                | Views            | Shows
-------------------------------------------------------------------- | ---------------- | -----
[`gamut`](gamuts.md#gamut)                                           | 3D, 2D, CIE      | A gamut.
[`slice`](gamuts.md#slice)                                           | 3D               | A gamut, only where it is cut.
[`volume`](gamuts.md#volume)                                         | 3D               | A gamut, only what is between two values of a channel.
[`area`](gamuts.md#area)                                             | 2D               | A gamut, only what is between some values of its channels.
[`colors`](colors.md#colors)                                         | 3D, 2D, CIE      | Colors.
[`interpolate`](colors.md#interpolate)                               | 3D, 2D, CIE, `channels` | The way from color to color.
[`mix`](colors.md#mix)                                               | 3D, 2D, CIE      | A weighted mix of colors.
[`average`](colors.md#average)                                       | 3D, 2D, CIE      | The average of colors.
[`harmony`](colors.md#harmony)                                       | 3D, 2D, CIE      | A color harmony.
[`gamut-map`](mapping.md#gamut-map)                                  | 3D, 2D, CIE      | Where colors are mapped to.
[`mapped`](mapping.md#mapped)                                        | 2D               | All of a slice, mapped to a gamut.
[`gamut-sweep`](mapping.md#gamut-sweep)                              | `mapping`        | What gamut mapping does to a row of colors.
[`tone-curve`](tone-mapping.md#tone-curve)                           | `tone-curve`     | What tone mapping turns luminance into.
[`tone-sweep`](tone-mapping.md#tone-sweep)                           | `tone-mapping`   | What tone mapping does to a color that is getting brighter.
[`tone-map`](tone-mapping.md#tone-map)                               | 3D, 2D, CIE      | Where tone mapping takes colors.
[`delta-e`](differences.md#delta-e)                                  | 3D, 2D, CIE      | Everything that is just as different from a color.
[`contrast`](differences.md#contrast)                                | `contrast`       | How much text stands out from a background.
[`munsell`](differences.md#munsell)                                  | 3D, 2D, CIE      | Colors that are evenly spaced according to Munsell.
[`spectral-locus`](chromaticity.md#spectral-locus)                   | 3D, 2D           | The colors of single wavelengths.
[`white-points`](chromaticity.md#white-points)                       | CIE              | White points.
[`black-body`](chromaticity.md#black-body)                           | CIE              | The color of something that glows.
[`temperature`](chromaticity.md#temperature)                         | CIE              | Color temperatures.
[`dominant-wavelength`](chromaticity.md#dominant-wavelength)         | CIE              | The dominant wavelengths of colors.
[`reflectance`](curves.md#reflectance)                               | `reflectance`    | How much light a color reflects.
[`easing`](curves.md#easing)                                         | `easing`         | An easing.

## Common Fields

These work the same on every layer that has them.

Field       | Default | Description
----------- | ------- | -----------
`visible`   | `true`  | Whether the layer is shown.
`title`     | `""`    | What the layer is called in the window, and in legends.
`thickness` | `1`     | How many times thicker than usual lines are, on top of the `thickness` of the scene.
`casing`    | `false` | A thin border around lines that keeps them apart from what is behind them.
`stroke`    | `""`    | A color for all the lines.
`edge`      | `""`    | A color for the edge of all the points.

-   `visible` and `title` are on every layer.

-   `title` is in the legend of gamuts in CIE diagrams, and of `easing`. With several layers of the same type, it is also in
    those of `delta-e`, `interpolate`, and `contrast`, and for `gamut-sweep`, `tone-curve`, and `tone-sweep`, it comes after
    the method. Without it, layers are named by what they are, or by what is different about them.

-   `thickness` is on every layer that has lines. Marks and grids don't change.

-   `casing` is in 2D and CIE diagrams, and for reflectance curves, where only those that are close to the background get it.
    It is the line's own color in Oklab, about 20 darker if its lightness in CIELAB is over 50, and about 20 lighter
    otherwise. Casing is also around the lines in legends. Gamuts only have it in CIE diagrams. To have it on all layers,
    set it on the scene, and to always have it, set it in [`defaults.json`](../scenes/index.md#defaults).

-   `stroke` is on `colors`, `interpolate`, `mix`, `average`, `harmony`, `gamut-map`, `munsell`, `spectral-locus`,
    `black-body`, `temperature`, and `dominant-wavelength`. Without it, paths have their own colors in 3D. In 2D and CIE
    diagrams, they are white, or black in the light theme, as they would disappear in front of their own colors. If the
    background of a CIE diagram is at full strength, they are gray, as white cannot be seen in the middle of it. Lines that
    only connect things have the color of the text.

-   `edge` is on every layer that has points, except in charts. Without it, the edge of a point goes by the color of that
    point, the same way as `casing`.

`options`, on layers that have it, is passed on to ColorAide as is.

## Transparency

Colors can be transparent, but everything is drawn as if they weren't. To see through a layer, use its `opacity`, which
`gamut`, `slice`, `volume`, `area`, `mapped`, and `delta-e` have.

-   In `interpolate`, `mix`, and `average`, it does count for the result. The more transparent a color is, the less it adds
    to what is in between. One that is fully transparent adds nothing at all, so a path stays where the other color is, and
    then goes straight to black, which is what is left of the color at the very end. The
    [`channels`](../scenes/charts.md#channels) view shows alpha as well.

-   Everywhere else, only the text of what a layer reports has it. This goes for what is measured from a color, and for
    `background`, `stroke`, `edge`, and `color`.

## Colors for Each Theme

`stroke`, `edge`, and the `color` of `gamut`, `slice`, `volume`, `area`, and `delta-e`, are either a color, or an object with
one for each theme:

```json
{"type": "gamut", "color": {"dark": "#a0a0a0", "light": "#606060"}}
```

A theme that is left out looks as if there was no color. This way, the same scene can be
[drawn for both](../cli.md#light-and-dark). In the window, turn on "Per theme".
