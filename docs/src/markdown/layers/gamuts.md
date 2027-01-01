# Gamuts

## Gamut

`gamut` shows all the colors of a gamut.

![Three gamuts, each with a different style](../images/diagrams/cut-3d.png#only-dark)
![Three gamuts, each with a different style](../images/diagrams/cut-3d-light.png#only-light)


```json
{"type": "gamut", "gamut": "display-p3", "style": "wire"}
```

Field       | Default   | Description
----------- | --------- | -----------
`gamut`     | `"srgb"`  | Gamut to show, by the name that ColorAide has for it.
`style`     | `"solid"` | `solid`, `wire`, or `cloud`.
`face`      | `false`   | Fill in where a `wire` is cut, in 3D. Without it, there is only an outline.
`opacity`   | `1`       | How opaque it is, from 0 to 1. In CIE diagrams, this is what is inside of it.
`color`     | `""`      | A single color to draw it in, which can be [different for each theme](index.md#colors-for-each-theme).
`within`    | `""`      | Another gamut to bring it into, in 3D and 2D. Only what is outside of it moves.
`peak`      | `null`    | Luminance of its white in cd/m², such as `1000` for HDR, `null` leaving it as it is.
`lightness` | `[]`      | CIE lightnesses to outline it at, in CIE diagrams.
`luminance` | `[]`      | The same for values of luminance, 1 being SDR white.

In 2D, a `solid` is filled in and outlined, a `wire` is only the outline, and a `cloud` is only filled in, so the window calls
it `fill`.

Besides those of RGB spaces, there are `pointer-gamut`, `macadam-limits`, and `visible-spectrum`.

With `peak`, a gamut has everything that a display that is this bright can show, SDR white being 203 cd/m². What is too bright
for the `display` of the scene is drawn in the color that `fit` turns it into, which often is white, so it is best as a `wire`
with the gamut of an SDR display inside of it.

```json
{"type": "gamut", "gamut": "rec2020", "peak": 1000, "style": "wire"}
```

In CIE diagrams, `peak` only makes a difference together with `lightness` or `luminance`, which can then go past those of SDR
white.

## Slice

`slice` shows a gamut only where it is cut. It is not affected by the [`cut`](../scenes/index.md#cut) of the scene,
unless that has `all`, and there can be several, so it can be inside of a `gamut` that is still whole, but is a `wire` or
has a low `opacity`.

![Two slices of sRGB inside of Display P3](../images/diagrams/slices-3d.png#only-dark)
![Two slices of sRGB inside of Display P3](../images/diagrams/slices-3d-light.png#only-light)

```json
--8<-- "slices-3d.json"
```


Field     | Default  | Description
--------- | -------- | -----------
`gamut`   | `"srgb"` | Gamut to show.
`channel` | `""`     | Channel to cut along. Without one, it is what goes up, such as lightness.
`at`      | `null`   | Where to cut, in the units of the channel.
`through` | `""`     | Color to cut through, instead of `at`.
`opacity` | `1`      | How opaque it is, from 0 to 1.
`color`   | `""`     | A single color to draw it in.
`border`  | `true`   | Whether it has a border.
`within`  | `""`     | Another gamut to bring it into. Only what is outside of it moves.
`peak`    | `null`   | Luminance of its white in cd/m², the same as for a [`gamut`](#gamut).

## Volume

`volume` shows a part of a gamut, which is what is left after cutting it. It works the same way as the
[`cut`](../scenes/index.md#cut) of the scene, but where that one applies to every `gamut`, each `volume` has its own, and just
like a `slice`, is only affected by the one of the scene if that has `all`. Inside of the same gamut with a low `opacity`, it shows what is
on the inside, and how far the gamut goes.

![Half of sRGB inside of all of it](../images/diagrams/volume-3d.png#only-dark)
![Half of sRGB inside of all of it](../images/diagrams/volume-3d-light.png#only-light)

```json
--8<-- "volume-3d.json"
```


Field     | Default  | Description
--------- | -------- | -----------
`gamut`   | `"srgb"` | Gamut to show.
`channel` | `""`     | Channel to cut along. Without one, it is what goes up, such as lightness.
`at`      | `null`   | Where to cut, in the units of the channel, `null` leaving half of it.
`through` | `""`     | Color to cut through, instead of `at`.
`range`   | `null`   | Where it starts and ends, instead of cutting only once.
`flip`    | `false`  | Show the other side, or with a `range`, everything but what is in between.
`opacity` | `1`      | How opaque it is, from 0 to 1.
`color`   | `""`     | A single color to draw it in.
`border`  | `true`   | Whether there is a border where it is cut.
`within`  | `""`     | Another gamut to bring it into. Only what is outside of it moves.
`peak`    | `null`   | Luminance of its white in cd/m², the same as for a [`gamut`](#gamut).

Hues go around, so `[330, 90]` is everything from 330° to 90°, by way of 0°. All other channels start with the lowest value.

A range of chroma is a ring, which shows how far each hue goes at the same chroma:

![A ring of sRGB inside of all of it](../images/diagrams/ring-3d.png#only-dark)
![A ring of sRGB inside of all of it](../images/diagrams/ring-3d-light.png#only-light)

```json
--8<-- "ring-3d.json"
```


## Area

`area` shows a part of a gamut in 2D, which is what is between some values of the channels that the slice shows. It is always
on top of every `gamut`, so one that is gray, or has a low `opacity`, shows where the area is.

![A part of a slice through sRGB](../images/diagrams/area-2d.png#only-dark)
![A part of a slice through sRGB](../images/diagrams/area-2d-light.png#only-light)

```json
--8<-- "area-2d.json"
```


Field       | Default  | Description
----------- | -------- | -----------
`gamut`     | `"srgb"` | Gamut to show.
`ranges`    | `{}`     | Where it starts and ends, for any of the channels.
`flip`      | `false`  | Show everything but what is in between.
`opacity`   | `1`      | How opaque it is, from 0 to 1.
`color`     | `""`     | A single color to draw it in.
`border`    | `true`   | Whether it has a border.
`within`    | `""`     | Another gamut to bring it into. Only what is outside of it moves.
`peak`      | `null`   | Luminance of its white in cd/m², the same as for a [`gamut`](#gamut).

-   Channels without a range are not limited, and ranges of channels that the slice doesn't show make no difference. They do
    once it holds another channel, and shows them.
-   On a color wheel, a range of hues is a wedge, and one of chroma is a ring. As with a `volume`, hues go around.
-   In spaces like Oklab, a slice through hue is limited by `chroma`, even if there is no such channel.
-   If both sides of a slice through hue are shown, a range of chroma is on both of them.
