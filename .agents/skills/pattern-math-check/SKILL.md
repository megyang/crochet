---
name: pattern-math-check
description: Verify deterministic crochet garment sizing, gauge conversion, repeat rounding, row counts, panel compatibility, and publish blockers. Use when implementing or reviewing calculators, generated drop-shoulder patterns, grading logic, or arithmetic test fixtures.
---

# Pattern Math Check

1. Confirm measured stitches and rows per swatch dimension; normalize to one unit system before calculating.
2. Derive finished circumference from body circumference plus desired ease. For a two-panel drop-shoulder body, target half that circumference per panel.
3. Compute raw stitches or rows from gauge, then round to a valid stitch repeat plus edge stitches. Record the rounding delta and resulting physical dimension.
4. Verify front/back width agreement, compatible joining rows, armhole depth, sleeve attachment width, and nonnegative dimensions.
5. Run the domain test suite and golden eval. Block publication if required inputs are absent or any invariant fails.

Use [references/formulas.md](references/formulas.md) for the v1 formulas. Do not replace measured gauge with a yarn-weight or hook-size lookup, and do not let generated prose perform arithmetic.
