# Evidence and confidence rules

- Store source type on every region: `original` is evidence; `generated_reference` is not.
- Use normalized boxes `(x, y, width, height)` in `[0, 1]` relative to the original image.
- Report candidate probability as model confidence, not correctness probability.
- Require confirmation when top confidence is below `0.75`, the top-two margin is below `0.15`, source quality is poor, or construction is unknown.
- Record `visible`, `inferred`, and `user_confirmed` separately.
- Block authoritative counts for unsupported constructions, missing gauge, missing required measurements, or failed arithmetic invariants.
- Preserve prompt, model, schema, ontology, and calculator versions with each result.
