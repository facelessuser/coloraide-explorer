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

-   With several layers, lines of each get a color of their own, and a legend says which is which.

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
