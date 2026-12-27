# Equal Differences

## Delta E

`delta-e` draws lines through everything that is just as different from a color, in 2D and CIE diagrams. There is one for each
of `distances` around each of `colors`.

![What has a distance of 10 according to two methods](../images/diagrams/delta-e-2d.png#only-dark)
![What has a distance of 10 according to two methods](../images/diagrams/delta-e-2d-light.png#only-light)

```json
--8<-- "delta-e-2d.json"
```


Field       | Default       | Description
----------- | ------------- | -----------
`colors`    | `["#5080c0"]` | Colors to measure from.
`method`    | `"2000"`      | Method to measure with.
`distances` | `[5, 10, 20]` | How far away the lines are.
`color`     | `""`          | Color of the lines, which can be [different for each theme](index.md#colors-for-each-theme).
`options`   | `{}`          | Other options of `Color.delta_e`.
`labels`    | `true`        | Name the distances.

-   With several layers, each gets a color of its own, and a legend says which is which.

-   Methods don't share a scale. What is 10 for `2000` is closer to 0.1 for `ok`, so `distances` have to fit the method. The
    report says so if nothing on the slice is that far away.

-   If a slice has neither `at` nor `through`, it goes through the first of the colors. The mark of a color that is not on the
    slice is a pentagon, and the report says how far away the slice is.

-   In CIE diagrams, everything is as bright as the color.

-   Lines end where colors can no longer be seen, and nothing is darker than black. `2000` hardly grows anymore far out, so
    its larger distances often get there.

-   The color is always the reference, which matters for `94` and `cmc`.
