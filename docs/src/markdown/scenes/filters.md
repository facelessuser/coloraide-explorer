# Filters

`filter` applies one of ColorAide's filters to the colors of a scene, in every view. `protan`, `deutan`, and `tritan` show
what someone with that color vision deficiency sees.

![A color wheel as seen with deuteranopia](../images/diagrams/filter-deutan.png#only-dark)
![A color wheel as seen with deuteranopia](../images/diagrams/filter-deutan-light.png#only-light)

```json
--8<-- "filter-deutan.json"
```


## Filter

Field     | Default | Description
--------- | ------- | -----------
`name`    | `""`    | Name of the filter, none if empty.
`amount`  | `null`  | How strong it is, `null` being the filter's own default.
`options` | `{}`    | Passed on to the filter as is, such as `{"method": "machado"}`.

-   Colors are filtered after they were brought into the `display`, as that is what someone would be looking at.

-   Only what is seen changes. Positions, values, and reports are those of the actual colors.

-   Text, and colors that only tell things apart, such as those of curves, legends, and a layer's own `color`, `stroke`, or `edge`,
    are not filtered.

-   The filter `opacity` is missing, as there is nothing behind the colors.

## Several Filters

`filter` can also be a list, in which case each filter is applied to what the one before it gave. `protan-correct`,
`deutan-correct`, and `tritan-correct` change colors to make them easier to tell apart with a color vision deficiency.
Following one with `protan`, `deutan`, or `tritan` shows whether that helps those it is for:

![A corrected color wheel as seen with deuteranopia](../images/diagrams/filter-corrected.png#only-dark)
![A corrected color wheel as seen with deuteranopia](../images/diagrams/filter-corrected-light.png#only-light)

```json
--8<-- "filter-corrected.json"
```

-   Colors are limited to the `display` after every filter, as what was corrected has to be shown before anyone can see it.

-   In the window, there is always room for one more after the last filter. Setting a filter to "none" removes it.

-   On the command line, filters are known by their position, starting from 0: `--set filter.1.name=protan`. This only works
    if the scene already has a list. To set all of them, use `--set 'filter=[{"name": "sepia"}, {"name": "protan"}]'`.
