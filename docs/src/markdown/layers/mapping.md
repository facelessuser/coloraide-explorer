# Gamut Mapping

There are three ways to look at what gamut mapping does: where single colors go, what a whole slice turns into, and how much
a row of colors changes. ColorAide's documentation describes the [methods][gamut-mapping].

## Gamut Map

`gamut-map` shows where each method takes a color. Colors that are outside of the gamut are diamonds, and where they end up is
a circle. Those that cannot be shown have the closest color that can.

![A green being mapped with two methods](../images/diagrams/first-scene.png#only-dark)
![A green being mapped with two methods](../images/diagrams/first-scene-light.png#only-light)


```json
{"type": "gamut-map", "colors": ["color(display-p3 0 1 0)"], "methods": ["clip", "raytrace"]}
```

Field     | Default                       | Description
--------- | ----------------------------- | -----------
`colors`  | `["color(display-p3 0 1 0)"]` | Colors to map.
`gamut`   | `"srgb"`                      | Gamut to map them into.
`methods` | `["raytrace"]`                | Methods to use.
`path`    | `false`                       | Show all of the path that ray tracing reduces chroma along.
`trace`   | `false`                       | Show the steps of ray tracing.
`options` | `{}`                          | Options of the methods, such as `{"adaptive": 0.5}`.
`labels`  | `true`                        | Name the methods.

`path` goes on from where ray tracing ends up until there is no chroma left, which shows the lightness that `adaptive` aims
for. Other methods, and colors that need no rays, only have a line to where they end up.

`trace` shows what ray tracing does instead of only where it ends up:

![The rays that bring a blue into sRGB](../images/diagrams/trace-2d.png#only-dark)
![The rays that bring a blue into sRGB](../images/diagrams/trace-2d-light.png#only-light)

```json
--8<-- "trace-2d.json"
```


The thin line is the path that chroma should be reduced along. Orange lines are the rays, which are only straight in the
linear RGB space of the gamut, and blue lines are how what they hit is brought back to the path, which is where the next ray
is aimed. Everything is recorded while ColorAide maps the color, so `rays`, `pspace`, and `adaptive` work in `options`.

## Mapped

`mapped` shows every color of a slice after it was mapped to a gamut, including all of those outside of it. Colors that are
inside stay the same.

![A slice through hue with everything mapped to sRGB](../images/diagrams/mapped-2d.png#only-dark)
![A slice through hue with everything mapped to sRGB](../images/diagrams/mapped-2d-light.png#only-light)

```json
--8<-- "mapped-2d.json"
```


Field     | Default      | Description
--------- | ------------ | -----------
`gamut`   | `"srgb"`     | Gamut to map to.
`method`  | `"raytrace"` | Method to use.
`options` | `{}`         | Options of the method.
`opacity` | `1`          | How opaque it is, from 0 to 1.

It goes as far as channels usually do, such as a chroma of 0.4 in OkLCh, or fills all of
[`plane.x` and `plane.y`](../scenes/2d.md#plane) if they are set. In the window, it is filled in again after moving or
zooming.

Add a `gamut` that is a `wire` after it to see where the gamut ends, or a `gamut-map` to see where single colors go. If the
`display` can't show all of the gamut, colors are brought into it with `fit`, just like all the others. The `detail` of the
scene is how closely colors are looked at.

## Gamut Sweep

`gamut-sweep` takes a color, moves one `channel` of it from one end to the other, and maps every color on the way with each of
`methods`. It is shown with the `view` [`mapping`](../scenes/charts.md#mapping).

![How three methods change every hue](../images/diagrams/mapping-chart.png#only-dark)
![How three methods change every hue](../images/diagrams/mapping-chart-light.png#only-light)

```json
--8<-- "mapping-chart.json"
```


Field        | Default                                | Description
------------ | -------------------------------------- | -----------
`color`      | `"oklch(70% 0.25 0)"`                  | Color to start from.
`space`      | `"oklch"`                              | Space that `channel` belongs to.
`channel`    | `"h"`                                  | Channel to change.
`range`      | `null`                                 | How far to go, such as `[0.1, 0.9]`, `null` being all of the channel.
`gamut`      | `"srgb"`                               | Gamut to map to.
`methods`    | `["clip", "minde-chroma", "raytrace"]` | Methods to use.
`options`    | `{}`                                   | Options of the methods.
`shift`      | `true`                                 | Show how much channels change. Otherwise, show their values.
`difference` | `"2000"`                               | How to measure how different colors are.

With `shift` set to `false`, the original is a dashed line.

Use several layers to compare `options`, gamuts, or colors. They need to share `space`, `channel`, and `range`, and the first
one decides on `shift` and `difference`.
