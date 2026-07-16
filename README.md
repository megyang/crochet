# Crochet Pattern Studio

An evidence-first prototype that turns crochet photos into inspectable stitch
hypotheses and, for validated construction families, editable size-adjusted
pattern drafts.

The app accepts any crochet image. It deliberately separates broad visual
analysis from authoritative sizing: unsupported constructions still receive
regions, ranked stitch candidates, uncertainty, and tutorials, while calculated
photo-grounded reconstruction guides are available for every analyzed item. Exact
gauge-adjusted patterns are currently limited to the tested drop-shoulder pullover module.

## Architecture

- `apps/web`: Next.js review UI for upload, evidence overlays, stitch
  confirmation, gauge/sizing inputs, and pattern editing.
- `services/api`: FastAPI intelligence service, model adapter, deterministic
  crochet calculations, validation, and versioned contracts.
- `services/codex-proxy`: host-side Codex SDK adapter that uses the existing
  local Codex login instead of an application API key.
- `.agents/skills`: reusable Codex workflows for crochet-domain work, golden
  evals, pattern math, and visual QA.
- `evals`: small metadata-only golden set and evaluation tooling.
- `docker-compose.yml`: local web, API, worker, Postgres, Redis, and MinIO stack.

The MVP repository implementation and worker execute in-process so the first
flow is easy to inspect. Postgres, Redis, and MinIO are provisioned as the
explicit durability boundary for the next milestone; replacing the in-memory
adapters does not change the HTTP or domain contracts.

Photo analysis is performed by a local Codex thread through
`@openai/codex-sdk`. This reuses your `codex login` authentication, following
the same host-side proxy pattern as `mobile-graphic`. The app also includes a
clearly labeled deterministic demo analyzer for offline UI development.

## Development

For the simplest interactive test, use three terminals:

```bash
# terminal 1 — local Codex chat bridge
npm --prefix services/codex-proxy install
npm --prefix services/codex-proxy start

# terminal 2 — deterministic contracts and crochet math
.venv/bin/uvicorn app.main:app --app-dir services/api --reload

# terminal 3 — website UI
npm --prefix apps/web run dev
```

Run `codex login` first if the proxy reports an authentication error. No
`OPENAI_API_KEY` is required. Docker Compose remains available for the full
infrastructure stack, but the Codex proxy intentionally runs on the host so it
can reuse local authentication.

The web app is available at <http://localhost:3000> and the API documentation at
<http://localhost:8000/docs>.

Upload one to five clear JPG, PNG, or WebP originals: a garment view plus
optional stitch, seam, neckline, or shaping closeups. A real Codex result stores
the pinned `gpt-5.6-sol` model and reasoning effort; if the bridge is unavailable, the UI explicitly displays
`Local demo · Codex unavailable`.

The runtime catalog contains the 17 canonical US technique families in the v1
ontology. Curated tutorial metadata may link to timestamped public YouTube
videos, but the app never downloads videos or captions. Model-supplied URLs are
discarded; only checked-in links can reach the UI.

If none of the ranked stitch candidates match, choose the free-form correction
path. After saving, re-check the description against the highlighted original-
image region. Codex returns an evidence alignment, a normalized US recipe, and
up to three possible foundation-stitch repeat spans. The user must confirm a
supported or plausible repeat before deterministic counts can use it. Tutorials
remain limited to canonical stitches in the checked-in allowlist.

## Product safety boundary

- Original photographs are the only visual evidence source.
- Reconstructed imagery may never silently become evidence.
- The model proposes classifications and language; tested code owns gauge,
  dimensions, repeat constraints, stitch counts, and publish blockers.
- Low-confidence regions require confirmation, and unsupported construction
  families do not receive authoritative stitch counts.
- Tutorial URLs come from an allowlisted catalog.
