# Curves

These layers are only for [charts](../scenes/charts.md).

## Reflectance

`reflectance` shows how much light a color reflects at every wavelength, which is what `spectral` mixing uses. It is shown with
the `view` [`reflectance`](../scenes/charts.md#reflectance).

![Mixing blue and yellow](../images/diagrams/reflectance-chart.png#only-dark)
![Mixing blue and yellow](../images/diagrams/reflectance-chart-light.png#only-light)

```json
--8<-- "reflectance-chart.json"
```


Field    | Default      | Description
-------- | ------------ | -----------
`colors` | `["orange"]` | Colors to show the curves of.
`parts`  | `false`      | Split colors into red, green, and blue.
`steps`  | `0`          | How many mixes to show between each color and the next.
`at`     | `[]`         | Show exactly these mixes as well, 0.25 being a quarter of the way to the next color.

Reflectance is known every 10 nm, and is smooth in between only to be easier to look at. Transparency is ignored. Curves can
only be exact for colors that are in sRGB.

## Easing

`easing` shows how far along something is over time. It is shown with the `view` [`easing`](../scenes/charts.md#easing).

![Two easings and their handles](../images/diagrams/easing-chart.png#only-dark)
![Two easings and their handles](../images/diagrams/easing-chart-light.png#only-light)

```json
--8<-- "easing-chart.json"
```


Field         | Default  | Description
------------- | -------- | -----------
`easing`      | `"ease"` | The easing to show.
`handles`     | `true`   | Show the points that pull at the curve.
`extrapolate` | `false`  | Show what comes before and after.

An easing is one of:

-   `linear`, `ease`, `ease-in`, `ease-out`, or `ease-in-out`.
-   `cubic-bezier(x1, y1, x2, y2)`, with numbers of your own.
-   `hint(middle)`, which is ColorAide's midpoint.
