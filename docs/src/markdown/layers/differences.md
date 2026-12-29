# Equal Differences

## Delta E

`delta-e` shows everything that is just as different from a color, as lines in 2D and CIE diagrams, and as [surfaces](#in-3d)
in 3D. There is one for each of `distances` around each of `colors`.

![What has a distance of 10 according to two methods](../images/diagrams/delta-e-2d.png#only-dark)
![What has a distance of 10 according to two methods](../images/diagrams/delta-e-2d-light.png#only-light)

```json
--8<-- "delta-e-2d.json"
```


Field        | Default       | Description
------------ | ------------- | -----------
`colors`     | `["#5080c0"]` | Colors to measure from.
`method`     | `"2000"`      | Method to measure with.
`distances`  | `[5, 10, 20]` | How far away the lines or surfaces are.
`style`      | `"solid"`     | `solid`, `wire`, or `cloud`, in 3D.
`face`       | `false`       | Fill in where a `wire` is cut, in 3D.
`opacity`    | `0.4`         | How opaque surfaces are, from 0 to 1, in 3D.
`resolution` | `null`        | How many steps surfaces have from top to bottom, from 6 to 100, in 3D.
`color`      | `""`          | Color of the lines or surfaces, which can be [different for each theme](index.md#colors-for-each-theme).
`options`    | `{}`          | Other options of `Color.delta_e`.
`labels`     | `true`        | Name the distances.

-   With several layers, lines of each get a color of their own, and a [legend](../scenes/2d.md#legend) says
    which is which.

-   Methods don't share a scale. What is 10 for `2000` is closer to 0.1 for `ok`, so `distances` have to fit the method. The
    report says so if nothing on the slice is that far away.

-   If a slice has neither `at` nor `through`, it goes through the first of the colors. The mark of a color that is not on the
    slice is a pentagon, and the report says how far away the slice is.

-   In CIE diagrams, everything is as bright as the color.

-   Lines end where colors can no longer be seen, and nothing is darker than black. `2000` hardly grows anymore far out, so
    its larger distances often get there.

-   The color is always the reference, which matters for `94` and `cmc`.

### In 3D

If a method measured plain distance in the space of the scene, all surfaces would be spheres of the same size. How far they
are from that shows how the method and the space disagree.

![Surfaces of the same difference around several colors](../images/diagrams/delta-e-3d.png#only-dark)
![Surfaces of the same difference around several colors](../images/diagrams/delta-e-3d-light.png#only-light)

```json
--8<-- "delta-e-3d.json"
```

Set [`proportions`](../scenes/3d.md#proportions) to `true`. Otherwise, axes don't have the same scale, and even spheres are
stretched.

With several distances, surfaces are inside of each other. They can be seen through by default, and can be cut open like
gamuts:

![Surfaces of several differences, cut open](../images/diagrams/delta-e-cut.png#only-dark)
![Surfaces of several differences, cut open](../images/diagrams/delta-e-cut-light.png#only-light)

```json
--8<-- "delta-e-cut.json"
```

-   Surfaces have the colors that are there, even if there are several layers, unless they are given a `color`.

-   `resolution` is normally decided by the `detail` of the scene, being 16, 28, or 48. Use less if there are many surfaces,
    and more to look at one up close.

-   Surfaces end where colors can no longer be seen, just like lines, but go on past white.

## Contrast

`contrast` takes the color of some text, moves one `channel` of it from one end to the other, and shows how much it stands
out from `background` according to each of `methods`. It is shown with the `view` [`contrast`](../scenes/charts.md#contrast).

![How much gray text stands out from three backgrounds](../images/diagrams/contrast-chart.png#only-dark)
![How much gray text stands out from three backgrounds](../images/diagrams/contrast-chart-light.png#only-light)

```json
--8<-- "contrast-chart.json"
```


Field        | Default               | Description
------------ | --------------------- | -----------
`background` | `"#3b6fd4"`           | Color of the background.
`color`      | `"oklch(50% 0 0)"`    | Color of the text to start from.
`space`      | `"oklch"`             | Space that `channel` belongs to.
`channel`    | `"l"`                 | Channel to change.
`range`      | `null`                | How far to go, such as `[0.1, 0.9]`, `null` being all of the channel.
`methods`    | `["lstar", "wcag21"]` | Methods to use, which are all there are by default.
`levels`     | `{"wcag21": 4.5}`     | How much is enough for a method, which is a dashed line.

-   Methods don't share a scale, so each one needs a level of its own. The report says where it is reached.

-   Every method that the `Color` object has can be used, so those of [another one](../cli.md#other-color-objects) show up
    as well.

-   Some methods are negative for light text on something dark. A level counts for both, and has a line for each.

Use several layers to compare backgrounds or colors. They need to share `space`, `channel`, and `range`.

## Munsell

`munsell` shows colors that are evenly spaced according to the Munsell color system, which was measured by asking people. How
well a space follows it is a good hint of how perceptual it is.

![Munsell colors in OkLab](../images/diagrams/munsell-2d.png#only-dark)
![Munsell colors in OkLab](../images/diagrams/munsell-2d-light.png#only-light)

```json
--8<-- "munsell-2d.json"
```

In a space that agreed with it completely, rings would be circles that are just as far from each other, and hues would be
straight lines with the same angle between them.


Field    | Default            | Description
-------- | ------------------ | -----------
`value`  | `[5]`              | Munsell Values, which is how light colors are, above 0 and up to 10.
`chroma` | `[2, 4, 6, 8]`     | Munsell Chromas, which is how colorful they are.
`hues`   | `10`               | How many hues there are, from 0 to 100, evenly spaced and starting from `5R`.
`rings`  | `true`             | Connect everything that has the same chroma.
`spokes` | `true`             | Connect everything that has the same hue.
`dots`   | `false`            | Mark every hue at every chroma.
`within` | `"macadam-limits"` | Gamut to stay in. Everything is shown if empty.
`labels` | `true`             | Name the hues.
`scores` | `false`            | Write [scores](#scores) below the plot, in 3D and 2D.

-   With several values, there is a set of rings for each, one above the other in 3D. A space that agrees with how light they
    are has flat ones, and the same distance between them:

    ![Several Munsell Values in OkLab](../images/diagrams/munsell-3d.png#only-dark)
    ![Several Munsell Values in OkLab](../images/diagrams/munsell-3d-light.png#only-light)

    ```json
    --8<-- "munsell-3d.json"
    ```

    Set [`proportions`](../scenes/3d.md#proportions) to `true`, or circles are stretched. Hues are only named for the first
    value.

-   In 2D, everything is flattened onto the slice, no matter how light it is. If the slice has neither `at` nor `through`, it
    goes through the gray of the first value.

-   The data only has certain colors, and everything between them is interpolated. It has 40 hues and every other chroma, so
    5, 10, 20, or 40 `hues` and an even `chroma` are exact.

-   Some of the data was extrapolated to colors that no surface can have. These are left out by the default of `within`,
    which is not the same as only having what was measured. Lines end where the gamut does.

-   Munsell is defined for illuminant C. Colors are adapted to the white point of the space, except in CIE diagrams, where the
    rings are around illuminant C.

### Scores

The report has numbers for how far a space is from agreeing with Munsell. Less is better, and all of them are 0 for Munsell
itself. To have them in the image as well, turn on `scores`:

![Scores of several Munsell Values in CAM16 UCS](../images/diagrams/munsell-scores.png#only-dark)
![Scores of several Munsell Values in CAM16 UCS](../images/diagrams/munsell-scores-light.png#only-light)

```json
--8<-- "munsell-scores.json"
```

Score                        | Description
---------------------------- | -----------
Chroma around a ring         | How much the distance from gray varies between hues. 0% if rings are round.
Chroma from ring to ring     | How much it varies per step of chroma. 0% if rings are evenly spaced.
Hue from one to the next     | How far hues are from being evenly spaced.
Hue along a line             | How far hues change with chroma. 0° if lines are straight.
Lightness of a value         | How much lightness varies between colors of the same value, black to white being 100%.
Lightness from value to value | How much it varies per step of value. 0% if values are evenly spaced, starting from black.

-   They are measured from the gray of each value, and are typical amounts, as in a standard deviation, of everything in
    `value` and `chroma`.

-   All 40 hues of the data are used, no matter how many are shown. To compare spaces, only `value`, `chroma`, and `within`
    have to be the same.

-   Scores that compare rings or values need more than one of them. Spaces without hue, such as RGB, don't have any scores, and
    neither do HWB and CIE diagrams.

-   Munsell Value only depends on luminance. So does the lightness of CIELAB, which gives it an advantage.
