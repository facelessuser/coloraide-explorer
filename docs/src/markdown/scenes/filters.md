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

-   Text, and colors that only tell things apart, such as those of curves, legends, and a layer's own `color` or `stroke`,
    are not filtered.

-   The filter `opacity` is missing, as there is nothing behind the colors.
