# Chromaticity

Except for `spectral-locus`, these layers are only for [CIE diagrams](../scenes/cie.md).

## Spectral Locus

`spectral-locus` shows the colors of single wavelengths in 3D and 2D. CIE diagrams always have it. It has no fields except for
the [common ones](index.md#common-fields).

```json
{"type": "spectral-locus"}
```

## White Points

`white-points` marks white points.

```json
{"type": "white-points", "whites": ["D50", "D65"]}
```

Field    | Default          | Description
-------- | ---------------- | -----------
`whites` | `["D50", "D65"]` | White points to show.
`labels` | `true`           | Name them.

## Black Body

`black-body` is the color of something that glows as it gets hotter.

![Black body curve with isotherms, and the temperatures of two colors](../images/diagrams/temperature-cie.png#only-dark)
![Black body curve with isotherms, and the temperatures of two colors](../images/diagrams/temperature-cie-light.png#only-light)

```json
--8<-- "temperature-cie.json"
```


Field       | Default                                         | Description
----------- | ----------------------------------------------- | -----------
`isotherms` | `[1000, 1500, 2000, 3000, 4000, 6000, 10000]`   | Temperatures, in Kelvin, to draw a line across the curve at.
`duv`       | `0.03`                                          | How far these lines reach to both sides.
`method`    | `"robertson-1968"`                              | `robertson-1968` or `ohno-2013`.
`labels`    | `true`                                          | Name the temperatures.

## Temperature

`temperature` marks temperatures, and connects colors to the temperature they are closest to, as in the diagram above.

Field          | Default            | Description
-------------- | ------------------ | -----------
`temperatures` | `[6500]`           | Temperatures to mark, in Kelvin.
`duv`          | `[]`               | How far each of them is from the curve, if it is.
`colors`       | `[]`               | Colors to find the temperature of.
`method`       | `"robertson-1968"` | `robertson-1968` or `ohno-2013`.
`labels`       | `true`             | Name the colors and temperatures.

## Dominant Wavelength

`dominant-wavelength` draws a line through a color and a white point, to both sides of the diagram.

![The dominant wavelengths of cyan and orange](../images/diagrams/dominant-cie.png#only-dark)
![The dominant wavelengths of cyan and orange](../images/diagrams/dominant-cie-light.png#only-light)

```json
--8<-- "dominant-cie.json"
```


Field         | Default    | Description
------------- | ---------- | -----------
`colors`      | `["cyan"]` | Colors to find the wavelength of.
`wavelengths` | `[]`       | Wavelengths, in nanometers, to do the same for.
`white`       | `""`       | White point to go through, by default that of the color's own space.
`labels`      | `true`     | Name the colors and wavelengths.
