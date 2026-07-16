---
name: golden-eval
description: Run and interpret the crochet application's metadata-only golden evaluation suite. Use after changing visual-analysis prompts, schemas, stitch ranking, abstention logic, domain calculators, tutorial matching, or pattern validation.
---

# Golden Eval

1. From the repository root, run `python3 scripts/run_golden_eval.py` for the deterministic fallback suite.
2. To exercise a running API, run `python3 scripts/run_golden_eval.py --api-base http://localhost:8000`; the runner falls back per case unless `--require-api` is set.
3. Read [references/metrics.md](references/metrics.md) before interpreting results.
4. Report case count, classification accuracy, stitch top-1/top-3 accuracy, abstention accuracy, unsupported-inference rate, and failures.
5. Treat a missing expected assertion as fixture debt rather than a pass. Never tune a prompt to synthetic fallback predictions alone.

Add only self-owned, licensed, public-domain, or metadata-only cases. Do not commit scraped images. Keep expected labels independent from model output and document genuine ambiguity with multiple acceptable candidates.
