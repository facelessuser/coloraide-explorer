# Scenes

A scene is a JSON file that describes everything there is to see. Anything that is left out gets a default, so most of them
are short:

```json
--8<-- "gamut-3d.json"
```

![sRGB in Oklab](../images/diagrams/gamut-3d.png#only-dark)
![sRGB in Oklab](../images/diagrams/gamut-3d-light.png#only-light)


At the top level is what is the same for all of the scene, and `layers` is a list of what to draw, see
[Layers](../layers/index.md). The window shows the full JSON of what it is drawing, including all the defaults.

## Views

`view` is how a scene is looked at.

View          | Description
------------- | -----------
`3d`          | [Solids in a color space](3d.md).
`2d`          | [A slice of a color space](2d.md), looked at straight on.
`cie`         | [A chromaticity diagram](cie.md).
`channels`    | [What every channel does](charts.md#channels) along an interpolation.
`mapping`     | [What gamut mapping does](charts.md#mapping) to a whole row of colors.
`tone-curve`  | [What luminance is turned into](charts.md#tone-curve) by tone mapping.
`tone-mapping` | [What tone mapping does](charts.md#tone-mapping) to a color that is getting brighter.
`reflectance` | [The curves](charts.md#reflectance) that spectral mixing uses.
`easing`      | [How far along something is](charts.md#easing) over time.

## Scene

Field         | Default         | Description
------------- | --------------- | -----------
`title`       | `""`            | Text above the scene.
`view`        | `"3d"`          | How it is looked at, see [Views](#views).
`space`       | `"oklch"`       | Color space to show, by the name that ColorAide has for it.
`theme`       | `"dark"`        | `dark` or `light`.
`background`  | `""`            | Color of the background, if not that of the theme. Plots are then on it as well.
`display`     | `"srgb"`        | Space that images are created in, `srgb` or `display-p3`.
`fit`         | `"raytrace"`    | Gamut mapping method that brings colors into `display`.
`fit-options` | `{}`            | Options of that method, such as `{"adaptive": 0.5}`.
`detail`      | `"normal"`      | How closely shapes follow their actual form: `draft`, `normal`, or `fine`.
`projection`  | `"perspective"` | `perspective` or `orthographic`, in 3D.
`proportions` | `"cube"`        | How axes compare in 3D, see [Proportions](3d.md#proportions).
`shading`     | `true`          | Whether light falls on solids in 3D.
`walls`       | `true`          | Whether there are walls behind solids in 3D, see [Grid](3d.md#grid).
`xray`        | `true`          | Whether what is behind solids in 3D can still be seen, see [X-Ray](3d.md#x-ray).
`legend`      | `"inside"`      | Where the legend is in 2D and CIE diagrams, see [Legend](2d.md#legend).
`thickness`   | `1`             | How many times thicker than usual lines are, from 0.25 to 10.
`casing`      | `false`         | A thin border around lines that keeps them apart from what is behind them.
`size`        | `[800, 800]`    | Width and height of images.
`scale`       | `1`             | How many pixels there are for each one in `size`, up to 8.

There are also a few groups of fields: [`camera`](3d.md#camera), [`cut`](#cut), [`plane`](2d.md#plane),
[`diagram`](cie.md#diagram), and [`filter`](filters.md#filter).

## Cut

A `cut` opens solids up in 3D. In 2D, it is the slice that is shown.

Field     | Default | Description
--------- | ------- | -----------
`channel` | `""`    | Channel to cut along. Without one, there is no cut in 3D, and 2D uses the first that works.
`at`      | `null`  | Where to cut, in the units of the channel.
`through` | `""`    | Color to cut through, instead of `at`.
`range`   | `null`  | Where what is left in 3D starts and ends, instead of cutting only once. 2D still uses `at` or `through`.
`flip`    | `false` | Take away the other side, or with a `range`, what is in between.
`all`     | `false` | Whether `slice` and `volume` layers are cut as well, on top of their own cuts.

Hues go around, so a `range` of `[330, 90]` leaves everything from 330° to 90°, by way of 0°, and if it is flipped, that is
what is taken away. All other channels start with the lowest value.

Chroma, or whatever else goes from the middle to the outside, such as saturation, is cut all the way around in 3D. That
leaves what is inside, or if it is flipped, what is outside, and with a `range`, a ring. Spaces like Oklab, which have no such
channel, call it `chroma`, as they call hue `hue`.

## Defaults

`defaults.json`, in the folder that the command is run from, holds what is used when a scene leaves something out, both in
the window and when creating images. It can have anything from [Scene](#scene):

```json
{
  "theme": "light",
  "detail": "fine"
}
```

Restart the window after changing it. New scenes are saved with every value, so they stay as they are when the defaults
change. Saving a scene that left something out keeps it that way unless it was changed.
