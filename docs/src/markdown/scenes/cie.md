# CIE Diagrams

With `view` set to `cie`, a scene is a chromaticity diagram, which shows colors no matter how light they are. As `space`,
`cut`, and `camera` don't mean anything here, they are ignored.

![sRGB, Display P3, and Rec. 2020 in a CIE 1931 diagram](../images/diagrams/gamuts-cie.png#only-dark)
![sRGB, Display P3, and Rec. 2020 in a CIE 1931 diagram](../images/diagrams/gamuts-cie-light.png#only-light)

```json
--8<-- "gamuts-cie.json"
```


If there are several gamuts, each gets a color of its own, unless it was given one. Gray parts of a gamut are not colors that
anyone can see.

All the layers that work in 3D and 2D work here too, except for a few that need a slice, such as to see where an
interpolation goes. Others are only for these diagrams, see [Chromaticity](../layers/chromaticity.md). Colors and gamuts are
placed relative to the white point of their own space.

## Diagram

Field          | Default     | Description
-------------- | ----------- | -----------
`chromaticity` | `"xy-1931"` | `xy-1931`, `uv-1960`, `uv-1976`, or any Lab-like space.
`white`        | `"D65"`     | White point that looks white in the background.
`fill`         | `true`      | Fill in the background.
`opacity`      | `null`      | How opaque the background is, from 0 to 1. With `null`, gamuts that are filled in dim it.
`border`       | `true`      | Draw a border around all the colors that can be seen.
`wavelengths`  | `true`      | Name wavelengths. There are more of them the closer you look.
`legend`       | `true`      | Say which gamut is which.

In a Lab-like space, everything is placed as if it had the luminance of white. Some of them, such as `helmlab-metric`, fold
over themselves, so that colors end up outside of the border. Turn off `border` if it gets in the way.

## Lightness

The outline of a gamut in a chromaticity diagram is as far as it gets at any lightness. To see how far it gets at some of
them, use the `lightness` or `luminance` of [`gamut`](../layers/gamuts.md#gamut):

![Pointer's gamut at three lightnesses](../images/diagrams/pointer-cie.png#only-dark)
![Pointer's gamut at three lightnesses](../images/diagrams/pointer-cie-light.png#only-light)

```json
--8<-- "pointer-cie.json"
```

