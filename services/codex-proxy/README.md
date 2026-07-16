# Local Codex garment-analysis proxy

This host-side service follows the same pattern as `mobile-graphic/codex-proxy`:
it controls a local Codex thread using the existing Codex login instead of an
application `OPENAI_API_KEY`.

```bash
cd services/codex-proxy
npm install
npm start
```

It listens on `127.0.0.1:8788`. `POST /analyze` accepts JSON containing
one to five entries in `images`, attaches the temporary originals to a read-only
Codex thread, and returns structured garment analysis. The proxy explicitly
pins `CODEX_MODEL_ID` (default `gpt-5.6-sol`) and
`CODEX_REASONING_EFFORT` (default `medium`).
The thread disables approvals, network access, web search, and workspace writes.

`POST /reanalyze` accepts the same original image plus a normalized evidence
box, the user's free-form stitch hypothesis, and prior candidates. It returns
an evidence alignment, normalized US recipe, and bounded repeat-span options.
It does not return garment counts or tutorial URLs.

`POST /compose-verify` writes prose only from immutable calculator facts and
confirmed evidence, then runs a separate verifier. Failed verification retains
the deterministic draft rather than publishing unsupported language.

Run `codex login` first if the local Codex installation is not authenticated.
Do not expose this development proxy to the public internet.
