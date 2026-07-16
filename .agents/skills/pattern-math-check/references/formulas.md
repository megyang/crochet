# Drop-shoulder v1 formulas

Normalize the swatch dimension and target dimensions to the same unit.

```text
stitches_per_unit = gauge_stitches / swatch_width
rows_per_unit = gauge_rows / swatch_height
finished_circumference = body_circumference + ease
panel_target_width = finished_circumference / 2
raw_panel_stitches = panel_target_width * stitches_per_unit
raw_rows = target_length * rows_per_unit
```

For repeat size `r`, edge count `e`, choose an integer `n >= 0` and set
`stitch_count = n*r + e`. Select the closest safe candidate according to the
calculator's documented rounding policy; return both raw and rounded values.
Recompute actual dimensions from rounded counts and include the difference.

At minimum, reject zero/negative gauge, nonpositive swatch dimensions, negative
ease that makes circumference nonpositive, repeat sizes below one, edge counts
below zero, and incompatible panel or seam counts.
