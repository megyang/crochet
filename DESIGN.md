# Crochet Pattern Studio — Design Document

**Status:** Local MVP implemented  
**Last updated:** July 15, 2026  
**Initial validated construction:** Drop-shoulder pullover

## 1. Summary

Crochet Pattern Studio turns a user-owned crochet photograph into an inspectable
garment analysis and, when the construction is supported, an editable
size-adjusted pattern draft.

The system deliberately separates visual judgment from authoritative crochet
math:

- A multimodal model may classify an item, locate evidence, rank stitch
  candidates, express uncertainty, and produce prose.
- The user confirms uncertain construction and stitch observations.
- Tested deterministic code owns gauge conversion, ease, dimensions, stitch
  multiples, row counts, validation, and publish blockers.

The application accepts broad crochet inputs, but authoritative calculated
visual reconstruction guides are available for every analyzed construction. Exact
gauge-adjusted patterns are currently limited to the validated drop-shoulder pullover module.

The generation flow has two explicit products:

- **Reconstruction guide:** likely working direction, stitch or motif matches,
  original-image closeups, swatch experiments, alternatives, tutorials, and marked
  uncertainty. It never invents garment counts or hidden construction.
- **Calculated pattern:** adds deterministic counts and dimensions only when a tested
  construction module, measured gauge, required measurements, and confirmed repeats exist.

## 2. Goals

- Accept an arbitrary crochet image without crashing on unfamiliar items.
- Preserve the original image as the source of visual truth.
- Show where each stitch claim comes from using normalized evidence regions.
- Rank canonical US stitch candidates and make uncertainty visible.
- Generate counts only from confirmed observations and measured user inputs.
- Explain repeat rounding and the resulting physical dimensions.
- Produce an original, editable draft rather than reconstructing a proprietary
  pattern.
- Keep model, prompt, schema, ontology, and calculator versions with outputs.
- Use the existing local Codex login instead of an application API key.

## 3. Non-goals for the current milestone

- Reproducing an original designer's pattern from a photograph.
- Inferring hidden or occluded pixels and presenting them as evidence.
- Authoritative calculations for raglan, circular-yoke, set-in-sleeve,
  granny-square, or accessory constructions.
- Production authentication, billing, rate limiting, or cloud deployment.
- Distributed orchestration or Temporal workflows.
- Replacing a measured gauge swatch with a yarn-weight or hook-size estimate.

## 4. System architecture

```mermaid
flowchart LR
    USER["User"]

    subgraph WEB["Next.js web app — implemented"]
        UPLOAD["Upload original photo"]
        REVIEW["Review evidence regions<br/>and stitch candidates"]
        SIZE["Enter gauge, measurements,<br/>hook, yarn, and ease"]
        EDIT["Edit pattern draft"]
        UPLOAD --> REVIEW --> SIZE --> EDIT
    end

    subgraph API["FastAPI service — implemented"]
        ROUTES["Versioned HTTP API"]
        ROUTER{"Analysis provider"}
        CODEX["Local Codex chat<br/>through Codex SDK"]
        FALLBACK["Deterministic fallback"]
        SCHEMAS["Pydantic contracts"]
        ROUTES --> ROUTER
        ROUTER --> CODEX
        ROUTER --> FALLBACK
        ROUTES <--> SCHEMAS
    end

    subgraph CORE["Python domain core — implemented"]
        ONTOLOGY["Canonical US stitch catalog<br/>and tutorial allowlist"]
        CALCULATOR["Drop-shoulder calculator"]
        VALIDATOR["Evidence and arithmetic validator"]
        PROVENANCE["Version and provenance metadata"]
        ONTOLOGY --> CALCULATOR --> VALIDATOR
        PROVENANCE --> VALIDATOR
    end

    subgraph LOCAL["Current local adapters — implemented"]
        MEMORY["In-memory projects,<br/>uploads, revisions, idempotency"]
        WORKER["Worker process stub"]
    end

    subgraph DURABLE["Provisioned migration boundary — not connected"]
        POSTGRES["Postgres records"]
        REDIS["Redis jobs and cache"]
        MINIO["MinIO originals and crops"]
    end

    USER --> UPLOAD
    UPLOAD -->|"multipart image"| ROUTES
    ROUTES -->|"analysis"| REVIEW
    REVIEW -->|"confirmed stitch IDs"| ROUTES
    SIZE -->|"measured inputs"| ROUTES
    ROUTES --> ONTOLOGY
    ROUTES --> CALCULATOR
    VALIDATOR -->|"draft or blockers"| ROUTES
    ROUTES --> MEMORY
    ROUTES -->|"editable, versioned draft"| EDIT

    MEMORY -.->|"future adapter"| POSTGRES
    MEMORY -.->|"future object storage"| MINIO
    WORKER -.->|"future job backend"| REDIS

    classDef implemented fill:#dcefe3,stroke:#426957,color:#20352b;
    classDef optional fill:#e6e4f1,stroke:#665c80,color:#322d40;
    classDef future fill:#f8ead0,stroke:#9a722d,color:#493719,stroke-dasharray:5 4;

    class UPLOAD,REVIEW,SIZE,EDIT,ROUTES,FALLBACK,SCHEMAS,ONTOLOGY,CALCULATOR,VALIDATOR,PROVENANCE,MEMORY,WORKER implemented;
    class CODEX optional;
    class POSTGRES,REDIS,MINIO future;
```

## 5. Repository layout

```text
apps/web/                 Next.js user interface
services/api/             FastAPI service and Python domain core
services/api/app/main.py  HTTP routes and workflow coordination
services/api/app/schemas.py
                          Versioned API and domain contracts
services/api/app/analyzer.py
                          Local Codex and deterministic analysis providers
services/codex-proxy/     Host-side Codex SDK bridge using local authentication
services/api/app/catalog.py
                          Canonical stitches and tutorial allowlist
services/api/app/domain.py
                          Drop-shoulder math and publish validation
services/api/app/repository.py
                          Current in-memory persistence interface
.agents/skills/           Repeatable Codex development workflows
evals/                    Golden metadata cases and UI fixture
scripts/                  Evaluation tooling
docker-compose.yml        Web, API, worker, Postgres, Redis, and MinIO
```

The nested `crochet/` and `closet-studio/` directories are separate repositories
and are outside this design.

## 6. Core workflow

### 6.1 Upload

The web client uploads one image using multipart form data. The API validates
the media type and size, computes a SHA-256 digest, creates a project, and
retains the original bytes. Create operations accept an idempotency key.

### 6.2 Garment analysis

The analyzer returns:

- garment category and proposed construction;
- capability tier: analysis-only or calculated-pattern;
- image-quality feedback;
- normalized evidence regions;
- up to three canonical stitch candidates per region;
- visible and inferred attributes;
- confidence, uncertainty, model ID, and prompt version.

The host-side proxy starts a Codex thread, attaches the original image, applies
the repository crochet-domain guidance, and requests structured output. It
reuses the existing local `codex login` session; no application API key is
required. If Codex is unavailable, the deterministic fallback keeps the UI
flow available for development and explicitly states that it does not inspect
pixels.

### 6.3 Human confirmation

The user reviews the original image, evidence box, zoomed crop, ranked
candidates, and confidence. A canonical confirmation is accepted only when the
selected stitch ID is both allowlisted and present among the ranked candidates.
When none match, the user can save a free-form description as a correction
label. Codex then compares that hypothesis with the same original-image region
and returns an evidence alignment, normalized US recipe, confidence, and up to
three possible foundation-stitch repeat spans. A supported or plausible result
becomes calculation-ready only after the user confirms one proposed repeat.
Tutorial retrieval remains blocked unless the region is mapped to a canonical
US stitch in the allowlist.

### 6.4 Deterministic pattern calculation

For a validated drop-shoulder pullover:

1. Convert sizing values into the gauge unit system.
2. Calculate finished chest as body chest plus desired ease.
3. Divide the finished circumference into equal front and back panels.
4. Calculate the raw panel stitch count from measured gauge.
5. Compute the least common multiple of requested, catalog, and confirmed custom
   stitch repeats.
6. Round the panel count upward to that effective repeat.
7. Calculate body, armhole-depth, and sleeve-length rows.
8. Record the raw count, rounding delta, repeat, edge-stitch policy, and actual
   physical dimensions.

The v1 module uses zero additional edge stitches. Neck opening, sleeve width,
and final fit remain explicit wearer-review checkpoints rather than unsupported
calculations.

### 6.5 Draft and validation

A successful response contains materials, assumptions, dimensions, stitch and
row counts, repeat constraints, editable sections, tutorials, warnings, and
provenance. A validation report accompanies every attempt.

Drafting is blocked when:

- analysis is absent;
- the construction or capability tier is unsupported;
- any evidence region is unconfirmed;
- a free-form region has not been image-checked and assigned a user-confirmed
  repeat from a supported or plausible interpretation;
- a stitch claim relies on inferred rather than original pixels;
- finished circumference is nonpositive; or
- deterministic repeat and count invariants fail.

## 7. Core contracts

| Contract | Responsibility |
|---|---|
| `Project` | Upload metadata, state, analysis, revision IDs, and timestamps |
| `GarmentAnalysis` | Classification, construction, capability, evidence, uncertainty, and versions |
| `StitchRegion` | Normalized box, original-evidence source, candidates, and confirmation |
| `GaugeInput` | Measured stitches and rows, swatch dimension, units, yarn, hook, and swatch method |
| `SizingInput` | Body measurements, desired ease, target lengths, units, and construction |
| `PatternDraft` | Materials, assumptions, calculations, sections, tutorials, warnings, and provenance |
| `ValidationReport` | Publish decision, invariant checks, unsupported claims, and evidence coverage |

All application contracts currently use schema version `1.3`. Stitch IDs use
explicit US terminology, such as `us.double_crochet`, to avoid US/UK naming
collisions.

## 8. Evidence and safety invariants

- Original uploads and direct crops are the only visual evidence sources.
- Generated cutouts or reconstructed pixels may be references, never evidence.
- Every stitch claim points to a normalized original-image region or abstains.
- Model confidence is not represented as guaranteed correctness.
- The model cannot provide tutorial URLs; links come from the checked-in
  catalog.
- The model cannot provide authoritative arithmetic.
- Unsupported construction families never receive calculated stitch counts.
- Draft prose must remain an original synthesis of confirmed observations and
  deterministic results.

## 9. Persistence and job model

The current MVP stores project state, uploads, revisions, and idempotency
records in process memory. This keeps the first vertical slice easy to run and
inspect, but state is lost when the API restarts.

Docker Compose already provisions Postgres, Redis, and MinIO as the next adapter
boundary:

- Postgres will store projects, stages, confirmations, revisions, feedback, and
  version metadata.
- Redis will back resumable, idempotent analysis jobs and stage caching.
- MinIO will store originals, crops, and overlays.

The external HTTP and domain contracts should remain stable when those adapters
replace the local implementations.

## 10. Testing and evaluation

The implemented verification suite includes:

- eight FastAPI and deterministic-domain tests;
- a five-case metadata golden evaluation plus a licensed-suite manifest whose
  release mode requires 60 supported and 20 ambiguous photographic closeups;
- TypeScript checking and a production Next.js build;
- Docker Compose configuration validation;
- validation of all four Codex skills; and
- desktop and mobile browser QA of the full local workflow.

Covered cases include the supported happy path, unsupported-construction
blocking, inferred-evidence blocking, nonpositive finished circumference,
allowlisted confirmation, idempotency, mixed units, catalog repeat enforcement,
and least-common-multiple rounding.

The current golden set is structural and does not replace a licensed,
human-labeled image corpus. The next evaluation milestone should add 10–20
self-owned or licensed photographs with region, ambiguity, construction, and
acceptable top-k labels.

## 11. Codex development workflow

The repository includes four reusable skills:

- `crochet-domain`: terminology, construction taxonomy, evidence, and
  confidence rules;
- `golden-eval`: execution and reporting of the labeled suite;
- `pattern-math-check`: deterministic formula and publish-blocker review; and
- `visual-qa`: upload, annotation, zoom, editor, and responsive UI checks.

`AGENTS.md` defines architecture boundaries, commands, verification requirements,
and the definition of done. Skills guide repeatable development work; runtime
business logic remains in tested application code.

## 12. Next milestones

1. Replace in-memory uploads and records with MinIO and Postgres adapters.
2. Implement Redis-backed resumable stage execution, cancellation, retries, and
   cache keys based on image, model, prompt, and schema versions.
3. Collect and label the first licensed golden image suite.
4. Add a separate pattern-composer stage that can write prose only from
   confirmed evidence and calculator results.
5. Add a verifier stage and deterministic statement-level provenance.
6. Expand the drop-shoulder module with validated sleeve-width, neckline, seam,
   and joining calculations.
7. Add construction modules only after each has formulas, fixtures, and golden
   coverage.
8. Add privacy deletion, authentication, rate limits, traces, cost reporting,
   and cloud deployment after local performance is measured.

## 13. Local operation

```bash
cp .env.example .env
docker compose up --build
```

The web application runs at `http://localhost:3000`, the FastAPI documentation
at `http://localhost:8000/docs`, and the local Codex proxy at
`http://127.0.0.1:8788`. Codex-authenticated results record model provenance as
`gpt-5.6-sol` with the configured reasoning effort; offline demo results are
labeled separately. The proxy pins this value rather than relying silently on
the user's global Codex configuration.
