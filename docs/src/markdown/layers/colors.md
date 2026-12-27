# Colors and Mixing

Colors are anything that ColorAide understands, such as `orange`, `#5080c0`, or `oklch(70% 0.2 30)`.

## Colors

`colors` marks colors.

```json
{"type": "colors", "colors": ["red", "lime", "blue"], "labels": true}
```

Field     | Default                   | Description
--------- | ------------------------- | -----------
`colors`  | `["red", "lime", "blue"]` | Colors to show.
`connect` | `false`                   | Draw a line from each color to the next.
`labels`  | `false`                   | Name the colors.

## Interpolate

`interpolate` draws the way from color to color. The space that it interpolates in doesn't have to be the one of the scene,
which shows how different the ways are.

![Blue to yellow, interpolated in Oklab and in OkLCh](../images/diagrams/interpolate-3d.png#only-dark)
![Blue to yellow, interpolated in Oklab and in OkLCh](../images/diagrams/interpolate-3d-light.png#only-light)

```json
--8<-- "interpolate-3d.json"
```


Field         | Default              | Description
------------- | -------------------- | -----------
`colors`      | `["blue", "yellow"]` | Colors to interpolate.
`space`       | `"oklab"`            | Space to interpolate in.
`method`      | `"linear"`           | Interpolation method.
`hue`         | `"shorter"`          | How to go around: `shorter`, `longer`, `increasing`, `decreasing`, or `specified`.
`easing`      | `""`                 | [Easing](curves.md#easing) to use between each color and the next.
`extrapolate` | `false`              | Show what comes before the first and after the last color.
`range`       | `null`               | How far to go with `extrapolate`, from -0.5 to 1.5 if left out.
`steps`       | `0`                  | Mark that many colors, evenly spaced along the way.
`at`          | `[]`                 | Mark the colors at exactly these positions.
`options`     | `{}`                 | Other options of `Color.interpolate`.
`labels`      | `false`              | Name the colors, and the positions of `at`.

The first color is at 0, and the last at 1. With `extrapolate`, the way goes on to both ends of `range`, such as `[-1, 2]`,
and `at` can be anything in between. How it goes on depends on the method:

![Three interpolation methods going past their first and last color](../images/diagrams/extrapolate-chart.png#only-dark)
![Three interpolation methods going past their first and last color](../images/diagrams/extrapolate-chart-light.png#only-light)

```json
--8<-- "extrapolate-chart.json"
```


To see what every channel does, set the `view` to [`channels`](../scenes/charts.md#channels). ColorAide's documentation
describes the [methods][interpolation].

## Mix

`mix` is a mix of colors by weight. Colors are as large as their share.

![Orange, purple, and white mixed with different weights](../images/diagrams/mix-2d.png#only-dark)
![Orange, purple, and white mixed with different weights](../images/diagrams/mix-2d-light.png#only-light)

```json
--8<-- "mix-2d.json"
```


Field     | Default                         | Description
--------- | ------------------------------- | -----------
`colors`  | `["orange", "purple", "white"]` | Colors to mix.
`weights` | `[3, 2, 1]`                     | How much there is of each, relative to each other.
`space`   | `"oklab"`                       | Space to mix in.
`method`  | `"linear"`                      | Interpolation method.
`hue`     | `"shorter"`                     | How to go around, as in `interpolate`.
`pairs`   | `true`                          | Show all the mixes of only two of the colors as thin lines.
`options` | `{}`                            | Other options that are passed on.
`labels`  | `false`                         | Name the colors, and their share.

Thick lines are where the mix goes as each color takes over.

## Average

`average` is the average of colors, and connects each of them to it.

![The average of red, yellow, and blue](../images/diagrams/average-2d.png#only-dark)
![The average of red, yellow, and blue](../images/diagrams/average-2d-light.png#only-light)

```json
--8<-- "average-2d.json"
```


Field     | Default                     | Description
--------- | --------------------------- | -----------
`colors`  | `["red", "yellow", "blue"]` | Colors to average.
`weights` | `[]`                        | How much each counts, relative to each other. All the same if empty.
`space`   | `"oklab"`                   | Space to average in.
`options` | `{}`                        | Other options of `Color.average`.
`labels`  | `false`                     | Name the colors.

## Harmony

`harmony` shows the colors of a color harmony.

![A triadic harmony](../images/diagrams/harmony-2d.png#only-dark)
![A triadic harmony](../images/diagrams/harmony-2d-light.png#only-light)

```json
--8<-- "harmony-2d.json"
```


Field     | Default    | Description
--------- | ---------- | -----------
`color`   | `"orange"` | Color to start from.
`name`    | `"triad"`  | `complement`, `split`, `triad`, `square`, `rectangle`, `analogous`, `mono`, or `wheel`.
`space`   | `"oklch"`  | Space to find the colors in.
`within`  | `""`       | Gamut to map the colors into.
`spokes`  | `false`    | Connect the colors to the middle.
`options` | `{}`       | Other options of `Color.harmony`.
`labels`  | `false`    | Name the colors.
