# Charts

All of the other views are line charts. Point at one to see the values of every curve. Drag, scroll, and double-click as in 2D,
[`plane.x`](2d.md#plane) being the range to show.

Curves have the colors of a palette that depends on the theme. If two of them are the same, they take turns, as only the last
could be seen otherwise.

## Channels

`channels` shows what every channel of `space` does along [`interpolate`](../layers/colors.md#interpolate) layers, each
channel with a scale of its own. That doesn't have to be the space they interpolate in.

![What the channels of Oklab do with two interpolation methods](../images/diagrams/channels-chart.png#only-dark)
![What the channels of Oklab do with two interpolation methods](../images/diagrams/channels-chart-light.png#only-light)

```json
--8<-- "channels-chart.json"
```


-   At the top are the colors, underlined where they are outside of `display`. Interpolations are named by what is different
    about them.

-   Alpha is only there if something is transparent. Where a channel is undefined, there is a gap.

-   Hues are as ColorAide interpolates them if that is in the same `space`, so they can go past a full turn. Otherwise, they
    continue from one color to the next instead of jumping from 360 to 0.

## Mapping

`mapping` shows what gamut mapping does to a whole row of colors, for [`gamut-sweep`](../layers/mapping.md#gamut-sweep)
layers.

![How three methods change every hue](../images/diagrams/mapping-chart.png#only-dark)
![How three methods change every hue](../images/diagrams/mapping-chart-light.png#only-light)

```json
--8<-- "mapping-chart.json"
```


-   At the top is a strip of colors for each method. The original colors are left blank where the display can't show them.

-   Below that is how far each channel of the scene's `space` has shifted, which doesn't have to be the space of the row, and
    how different the colors are.

-   The report, in the window, has the average and the largest difference of each method.

## Tone Curve

`tone-curve` shows what tone mapping turns luminance into, for [`tone-curve`](../layers/tone-mapping.md#tone-curve) layers.
It needs a version of ColorAide that can tone map.

-   Both axes are logarithmic, so that every step is as many times brighter as the one before, and dark colors have as much
    room as bright ones. Ranges are still in cd/m².

-   What is on the dashed line stays the same. Points mark SDR white and the peak of the source.

-   The report, in the window, says how much darker SDR white gets, and where it starts.

## Tone Mapping

`tone-mapping` shows what tone mapping does to a color that is getting brighter, for
[`tone-sweep`](../layers/tone-mapping.md#tone-sweep) layers. It needs a version of ColorAide that can tone map.

-   Across is the luminance of the color's brightest channel in Rec. 2100, on a logarithmic axis.

-   At the top is a strip of colors for each way to tone map. The original colors are left blank where the display can't show
    them. The others are brought into `display` with `fit`, and are underlined where that was necessary.

-   Below that are the channels of the scene's `space`.

## Contrast

`contrast` shows how much a row of text colors stands out from a background, for
[`contrast`](../layers/differences.md#contrast) layers.

![How much gray text stands out from three backgrounds](../images/diagrams/contrast-chart.png#only-dark)
![How much gray text stands out from three backgrounds](../images/diagrams/contrast-chart-light.png#only-light)

```json
--8<-- "contrast-chart.json"
```


-   At the top are the colors of the text, left blank where the display can't show them, and the backgrounds.

-   Below that is a panel for each method, as they don't share a scale. Next to its name is the level that its dashed line is
    at. If a method goes through the roof, such as next to black, only the part below that is shown.

-   The report, in the window, says how much contrast there is, and where it is enough.

## Reflectance

`reflectance` shows the curves that `spectral` mixing uses, for [`reflectance`](../layers/curves.md#reflectance) layers.

![Mixing blue and yellow](../images/diagrams/reflectance-chart.png#only-dark)
![Mixing blue and yellow](../images/diagrams/reflectance-chart-light.png#only-light)

```json
--8<-- "reflectance-chart.json"
```


## Easing

`easing` shows [`easing`](../layers/curves.md#easing) layers: how far along something is over time, both on the same scale.

![Two easings and their handles](../images/diagrams/easing-chart.png#only-dark)
![Two easings and their handles](../images/diagrams/easing-chart-light.png#only-light)

```json
--8<-- "easing-chart.json"
```

