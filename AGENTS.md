# Crochet Pattern Studio agent guide

This file applies to the outer repository. The nested `crochet/` and
`closet-studio/` directories are separate repositories; do not modify them
while working here.

## Architecture boundaries

- Keep user interaction in `apps/web` and intelligence/domain behavior in `services/api`.
- Keep all gauge, repeat, sizing, and validation arithmetic deterministic and tested. Model output may supply observations and prose, never authoritative arithmetic.
- Treat only original uploaded pixels and crops derived from them as visual evidence. Mark generated reconstructions as inferred and exclude them from evidence-based claims.
- Use canonical US crochet stitch IDs. Tutorial URLs must come from the checked-in allowlist.
- Block calculated patterns unless gauge, required measurements, selected ease, and a validated construction module are present.
- Store model, prompt, schema, ontology, and calculator versions with persisted outputs.
- Prefer resumable, idempotent workflow stages. Do not introduce Temporal for v1.

## Local commands

```bash
cp .env.example .env
docker compose up --build
docker compose config
```

Run the services directly when iterating:

```bash
npm --prefix services/codex-proxy install
npm --prefix services/codex-proxy start
npm --prefix apps/web install
npm --prefix apps/web run dev
python3 -m venv .venv
.venv/bin/pip install -r services/api/requirements.txt
.venv/bin/uvicorn app.main:app --app-dir services/api --reload
```

The Codex proxy runs on the host and reuses the local `codex login` session. It
does not use `OPENAI_API_KEY`. When using Docker for the API, keep the host proxy
running and route it through `host.docker.internal`.

Run verification from the outer repository root:

```bash
npm --prefix apps/web run typecheck
npm --prefix apps/web run build
npm --prefix services/codex-proxy run check
.venv/bin/python -m pytest services/api/tests
python3 scripts/run_golden_eval.py
python3 /Users/megdy/.codex/skills/.system/skill-creator/scripts/quick_validate.py .agents/skills/crochet-domain
```

Apply the same skill validation command to all four skill directories.

## Agent workflow

1. Read the nearest `AGENTS.md` and relevant skill before changing a subsystem.
2. Establish or update versioned contracts before parallel frontend/backend work.
3. Keep one integration owner; delegate only bounded, non-overlapping work.
4. State changed contracts, tradeoffs, verification evidence, and the next bounded task at each checkpoint.
5. Preserve unrelated user changes and never use destructive Git commands.

## Definition of done

- Contracts and generated clients agree.
- Unit tests pass for changed deterministic behavior.
- `python3 scripts/run_golden_eval.py` passes.
- Critical UI changes pass `$visual-qa` at desktop and mobile widths.
- Every stitch claim has source-image provenance or explicitly abstains.
- Unsupported constructions never receive authoritative counts.
- New tutorial links are allowlisted and verified.
- No secrets, private images, generated cutouts presented as evidence, or copyrighted pattern text are committed.
