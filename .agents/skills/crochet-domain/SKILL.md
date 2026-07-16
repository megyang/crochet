---
name: crochet-domain
description: Apply evidence-first crochet terminology, construction taxonomy, stitch naming, and confidence rules. Use when designing or reviewing garment analysis, stitch classification, pattern prose, crochet schemas, tutorial mappings, or model prompts for this repository.
---

# Crochet Domain

Apply the following workflow before accepting crochet-specific output:

1. Inspect the original photograph as the evidence source. Treat crops as views of that source and generated cutouts as inferred references only.
2. Separate visible observations from construction hypotheses. Attach each stitch claim to a normalized source-image region.
3. Use canonical US stitch identifiers and label terminology as US explicitly. Read [references/ontology.md](references/ontology.md) when adding or mapping stitches.
4. Rank up to three plausible stitch candidates. Abstain when the image cannot distinguish them; never convert model confidence into physical certainty.
5. Classify the construction family independently of the garment category. Only `drop_shoulder_pullover` is validated for calculated patterns in v1.
6. Require human confirmation for low-confidence construction or stitch choices before composing a pattern.
7. Keep yarn weight and hook size as material context. Require measured gauge for stitch or row calculations.

Reject output that invents hidden seams, repeats, stitch counts, garment backs, or tutorial URLs. Use only allowlisted tutorials and tested domain calculators.

Read [references/evidence-rules.md](references/evidence-rules.md) when changing prompts, confidence thresholds, provenance, or publish blockers.
