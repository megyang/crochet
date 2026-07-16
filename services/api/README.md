# Crochet Pattern API

Uses the host-side local Codex proxy by default. The deterministic analyzer remains available for
offline development and returns transparent low-confidence candidates; it never pretends to inspect
or reconstruct pixels.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
uvicorn app.main:app --reload --port 8000
pytest
```

Start `services/codex-proxy` to enable structured image analysis through the
local Codex login. No application API key is required. Set
`ANALYSIS_PROVIDER=deterministic` for the transparent offline baseline or
`ANALYSIS_PROVIDER=auto` to fall back automatically when the proxy is absent.

## HTTP flow

1. `POST /api/v1/projects` with multipart field `image`.
2. `POST /api/v1/projects/{id}/analyze`.
3. Confirm candidates with `POST /api/v1/projects/{id}/regions/{region_id}/confirm`.
4. `POST /api/v1/projects/{id}/reconstruction` for a count-free, evidence-backed guide on any construction.
5. For validated drop-shoulder projects, `POST /api/v1/projects/{id}/draft` with `gauge`, `sizing`, and an optional repeat multiple.

Creation, analysis, and drafting accept `Idempotency-Key`. In-memory storage is intentionally behind
`ProjectRepository`; a production implementation can replace it with Postgres/Redis without changing
the route or domain contracts.
