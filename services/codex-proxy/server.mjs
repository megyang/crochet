import http from "node:http";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { Codex } from "@openai/codex-sdk";

const HOST = process.env.CODEX_PROXY_HOST || "127.0.0.1";
const PORT = Number(process.env.CODEX_PROXY_PORT || 8788);
const TIMEOUT_MS = Number(process.env.CODEX_TIMEOUT_MS || 120_000);
const MAX_BYTES = 15 * 1024 * 1024;
const REPO_ROOT = path.resolve(process.cwd(), "../..");
const DEFAULT_MODEL_ID = process.env.CODEX_MODEL_ID || "gpt-5.6-sol";
const DEFAULT_REASONING_EFFORT = process.env.CODEX_REASONING_EFFORT || "medium";

const ANALYSIS_SCHEMA = {
  type: "object",
  additionalProperties: false,
  properties: {
    category: { type: "string" },
    proposed_construction: {
      type: "string",
      enum: ["drop_shoulder", "raglan", "circular_yoke", "granny_square", "accessory", "unknown"]
    },
    capability_tier: { type: "string", enum: ["analysis_only", "calculated_pattern"] },
    image_quality: { type: "string", enum: ["good", "usable", "low"] },
    image_quality_feedback: { type: "array", items: { type: "string" } },
    regions: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        properties: {
          label: { type: "string" },
          source_image_id: { type: "string" },
          visible_cues: { type: "array", items: { type: "string" } },
          bounding_box: {
            type: "object",
            additionalProperties: false,
            properties: {
              x: { type: "number", minimum: 0, maximum: 1 },
              y: { type: "number", minimum: 0, maximum: 1 },
              width: { type: "number", exclusiveMinimum: 0, maximum: 1 },
              height: { type: "number", exclusiveMinimum: 0, maximum: 1 }
            },
            required: ["x", "y", "width", "height"]
          },
          candidates: {
            type: "array",
            maxItems: 3,
            items: {
              type: "object",
              additionalProperties: false,
              properties: {
                canonical_stitch_id: { type: "string" },
                display_name_us: { type: "string" },
                confidence: { type: "number", minimum: 0, maximum: 1 },
                rationale: { type: "string" }
                ,evidence_for: { type: "array", items: { type: "string" } }
                ,missing_evidence: { type: "array", items: { type: "string" } }
              },
              required: ["canonical_stitch_id", "display_name_us", "confidence", "rationale", "evidence_for", "missing_evidence"]
            }
          },
          uncertainty: { type: "string" }
        },
        required: ["label", "source_image_id", "visible_cues", "bounding_box", "candidates", "uncertainty"]
      }
    },
    visible_attributes: { type: "array", items: { type: "string" } },
    inferred_attributes: { type: "array", items: { type: "string" } },
    construction_evidence: { type: "array", items: { type: "string" } },
    working_direction_hypothesis: { type: "string" },
    confidence: { type: "number", minimum: 0, maximum: 1 },
    uncertainty: { type: "string" }
  },
  required: [
    "category", "proposed_construction", "capability_tier", "image_quality",
    "image_quality_feedback", "regions", "visible_attributes", "inferred_attributes",
    "construction_evidence", "working_direction_hypothesis",
    "confidence", "uncertainty"
  ]
};

const CUSTOM_RECHECK_SCHEMA = {
  type: "object",
  additionalProperties: false,
  properties: {
    image_alignment: {
      type: "string",
      enum: ["supported", "plausible", "not_supported", "insufficient_evidence"]
    },
    normalized_recipe_us: { type: "string" },
    evidence: { type: "string" },
    confidence: { type: "number", minimum: 0, maximum: 1 },
    repeat_options: {
      type: "array",
      maxItems: 3,
      items: {
        type: "object",
        additionalProperties: false,
        properties: {
          repeat_multiple: { type: "integer", minimum: 1, maximum: 100 },
          explanation: { type: "string" }
        },
        required: ["repeat_multiple", "explanation"]
      }
    },
    assumptions: { type: "array", items: { type: "string" } }
  },
  required: ["image_alignment", "normalized_recipe_us", "evidence", "confidence", "repeat_options", "assumptions"]
};

const COMPOSER_SCHEMA = {
  type: "object", additionalProperties: false,
  properties: {
    assumptions: { type: "array", items: { type: "string" } },
    warnings: { type: "array", items: { type: "string" } },
    sections: { type: "array", items: {
      type: "object", additionalProperties: false,
      properties: {
        title: { type: "string" },
        instructions: { type: "array", items: { type: "string" } },
        provenance: { type: "array", items: { type: "string" } }
      },
      required: ["title", "instructions", "provenance"]
    }}
  },
  required: ["assumptions", "warnings", "sections"]
};

const VERIFIER_SCHEMA = {
  type: "object", additionalProperties: false,
  properties: {
    valid: { type: "boolean" },
    issues: { type: "array", items: { type: "string" } },
    unsupported_claims: { type: "array", items: { type: "string" } }
  },
  required: ["valid", "issues", "unsupported_claims"]
};

async function readBody(req) {
  let body = "";
  for await (const chunk of req) {
    body += chunk;
    if (body.length > MAX_BYTES * 1.5) throw new Error("request is too large");
  }
  return JSON.parse(body || "{}");
}

function sendJson(res, status, payload) {
  res.writeHead(status, { "content-type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(payload));
}

function extensionFor(contentType) {
  if (contentType === "image/png") return ".png";
  if (contentType === "image/webp") return ".webp";
  return ".jpg";
}

async function loadDomainGuidance() {
  const skillRoot = path.join(REPO_ROOT, ".agents", "skills", "crochet-domain");
  const files = [
    path.join(skillRoot, "SKILL.md"),
    path.join(skillRoot, "references", "ontology.md"),
    path.join(skillRoot, "references", "evidence-rules.md")
  ];
  return (await Promise.all(files.map((file) => fs.readFile(file, "utf8")))).join("\n\n");
}

async function loadTechniqueLibrary() {
  const file = path.join(REPO_ROOT, "services", "api", "app", "data", "technique-evidence.v1.json");
  return JSON.parse(await fs.readFile(file, "utf8"));
}

function retrieveTechniqueIds(cues, library, limit = 6) {
  const tokens = new Set(cues.flatMap((cue) => String(cue).toLowerCase().split(/[^a-z0-9]+/)).filter((token) => token.length > 2));
  const ranked = library.techniques
    .map((technique) => {
      const haystack = [...technique.aliases, ...technique.visual_cues, ...technique.common_confusions].join(" ").toLowerCase();
      const score = [...tokens].filter((token) => haystack.includes(token)).length;
      return { id: technique.id, score };
    })
    .sort((a, b) => b.score - a.score || a.id.localeCompare(b.id))
  if (!ranked.length || ranked[0].score === 0) return library.techniques.map((item) => item.id);
  return ranked.slice(0, limit).map((item) => item.id);
}

function startReadOnlyThread(modelId = DEFAULT_MODEL_ID, reasoningEffort = DEFAULT_REASONING_EFFORT) {
  const codex = new Codex();
  return codex.startThread({
    skipGitRepoCheck: true,
    workingDirectory: REPO_ROOT,
    additionalDirectories: [os.tmpdir()],
    sandboxMode: "read-only",
    approvalPolicy: "never",
    networkAccessEnabled: false,
    webSearchMode: "disabled"
    ,model: modelId
    ,modelReasoningEffort: reasoningEffort
  });
}

async function analyze(payload) {
  const images = Array.isArray(payload.images) && payload.images.length
    ? payload.images
    : [{ id: "primary", filename: payload.filename, content_type: payload.content_type, role: "garment", image_base64: payload.image_base64 }];
  if (images.length < 1 || images.length > 5) throw new Error("one to five images are required");
  const tempImages = [];
  try {
    const guidance = await loadDomainGuidance();
    const library = await loadTechniqueLibrary();
    for (const image of images) {
      const bytes = Buffer.from(image.image_base64 || "", "base64");
      if (!bytes.length || bytes.length > MAX_BYTES) throw new Error("invalid image size");
      const tempPath = path.join(os.tmpdir(), `crochet-codex-${randomUUID()}${extensionFor(image.content_type)}`);
      await fs.writeFile(tempPath, bytes);
      tempImages.push({ ...image, path: tempPath });
    }
    const techniqueSummary = library.techniques.map((item) => ({
      id: item.id, visual_cues: item.visual_cues,
      common_confusions: item.common_confusions, evidence_summary: item.evidence_summary
    }));
    const prompt = [
      "Act as the garment analyst for Crochet Pattern Studio.",
      "Inspect only visible pixels in the attached ORIGINAL photographs. Multiple images may show the same item from different views.",
      `IMAGE MANIFEST: ${JSON.stringify(images.map(({ id, filename, role }) => ({ id, filename, role })))}.`,
      "For each region, select exactly one source_image_id from the manifest and report observable cues before naming a stitch.",
      "Return structured analysis only. Never calculate stitch counts or reconstruct a proprietary pattern.",
      "Use normalized bounding boxes contained within the image.",
      `Return at most three candidates per region and use only this technique evidence library: ${JSON.stringify(techniqueSummary)}.`,
      "Discriminate common confusions pairwise. For each candidate say what supports it and what evidence is missing.",
      "If the images cannot distinguish candidates, return an empty candidate list and explain the abstention.",
      "Separately record visible construction evidence and a cautious working-direction hypothesis, such as top down, bottom up, joined rounds, rows, motifs joined later, or unknown.",
      "Only exact drop-shoulder pullovers may receive capability_tier calculated_pattern; every other construction is analysis_only.",
      "Repository crochet-domain guidance follows:",
      guidance
    ].join("\n\n");
    const thread = startReadOnlyThread(payload.model_id, payload.reasoning_effort);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);
    try {
      const turn = await thread.run(
        [{ type: "text", text: prompt }, ...tempImages.map((item) => ({ type: "local_image", path: item.path }))],
        { outputSchema: ANALYSIS_SCHEMA, signal: controller.signal }
      );
      const result = JSON.parse(turn.finalResponse);
      const allowedIds = new Set(library.techniques.map((item) => item.id));
      for (const region of result.regions || []) {
        const shortlist = new Set(retrieveTechniqueIds(region.visible_cues || [], library));
        region.candidates = (region.candidates || []).filter((candidate) =>
          allowedIds.has(candidate.canonical_stitch_id) && shortlist.has(candidate.canonical_stitch_id)
        ).slice(0, 3);
      }
      return result;
    } catch (error) {
      if (controller.signal.aborted) throw new Error(`Codex analysis timed out after ${Math.round(TIMEOUT_MS / 1000)} seconds`);
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  } finally {
    await Promise.all(tempImages.map((item) => fs.rm(item.path, { force: true }).catch(() => {})));
  }
}

async function reanalyze(payload) {
  if (!payload.image_base64 || !payload.content_type || !payload.description || !payload.bounding_box) {
    throw new Error("image, bounding_box, and description are required");
  }
  const bytes = Buffer.from(payload.image_base64, "base64");
  if (!bytes.length || bytes.length > MAX_BYTES) throw new Error("invalid image size");
  const tempPath = path.join(os.tmpdir(), `crochet-recheck-${randomUUID()}${extensionFor(payload.content_type)}`);
  await fs.writeFile(tempPath, bytes);
  try {
    const guidance = await loadDomainGuidance();
    const prompt = [
      "Re-check one crochet evidence region using the ORIGINAL attached image and a user's corrected description.",
      `REGION BOUNDING BOX (normalized x, y, width, height): ${JSON.stringify(payload.bounding_box)}.`,
      `USER HYPOTHESIS: ${payload.description}`,
      `PREVIOUS CANDIDATES: ${JSON.stringify(payload.previous_candidates || [])}.`,
      "Treat the user's text as a hypothesis, not as truth. Compare it against visible pixels inside the specified region.",
      "Set image_alignment to supported only when the visible structure clearly agrees; plausible for a possible but ambiguous match; not_supported for visible conflict; insufficient_evidence when the pixels cannot decide.",
      "Normalize the hypothesis into explicit US crochet instructions. Preserve operational details such as ch 1 and skip 1 stitch.",
      "Propose up to three repeat-span options. repeat_multiple means foundation stitches consumed by one horizontal repeat, not the number of written tokens.",
      "If a boundary stitch might be shared by adjacent repeats, provide separate options and explain that distinction. Do not choose on the user's behalf.",
      "Do not calculate garment stitch counts, invent hidden rows, or provide tutorial URLs.",
      "Repository crochet-domain guidance follows:",
      guidance
    ].join("\n\n");
    const thread = startReadOnlyThread(payload.model_id, payload.reasoning_effort);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);
    try {
      const turn = await thread.run(
        [{ type: "text", text: prompt }, { type: "local_image", path: tempPath }],
        { outputSchema: CUSTOM_RECHECK_SCHEMA, signal: controller.signal }
      );
      return JSON.parse(turn.finalResponse);
    } catch (error) {
      if (controller.signal.aborted) throw new Error(`Codex re-check timed out after ${Math.round(TIMEOUT_MS / 1000)} seconds`);
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  } finally {
    await fs.rm(tempPath, { force: true }).catch(() => {});
  }
}

async function composeAndVerify(payload) {
  if (!payload.deterministic_facts || !payload.confirmed_evidence) {
    throw new Error("deterministic_facts and confirmed_evidence are required");
  }
  const guidance = await loadDomainGuidance();
  const composerPrompt = [
    "Act as the constrained pattern composer for Crochet Pattern Studio.",
    "Write original pattern prose only from the supplied deterministic facts and confirmed evidence.",
    "Never alter, infer, recalculate, or add a stitch count, row count, dimension, repeat, seam, or shaping value.",
    "Include setup, repeat handling, row transitions, shaping limitations, assembly, and finishing checkpoints when supported.",
    "Every section must cite provenance labels drawn verbatim from the supplied facts or evidence.",
    "Do not quote or reconstruct tutorial or proprietary pattern language.",
    `DETERMINISTIC FACTS: ${JSON.stringify(payload.deterministic_facts)}.`,
    `CONFIRMED EVIDENCE: ${JSON.stringify(payload.confirmed_evidence)}.`,
    "Repository crochet-domain guidance follows:", guidance
  ].join("\n\n");
  const composer = startReadOnlyThread(payload.model_id, payload.reasoning_effort);
  const composedTurn = await composer.run(composerPrompt, { outputSchema: COMPOSER_SCHEMA });
  const composed = JSON.parse(composedTurn.finalResponse);
  const verifierPrompt = [
    "Act as the pattern verifier. Compare the proposed prose with the immutable facts and evidence.",
    "Reject invented counts, placement, shaping, hidden construction, missing provenance, inconsistent repeats, or tutorial-like copied prose.",
    `IMMUTABLE FACTS: ${JSON.stringify(payload.deterministic_facts)}.`,
    `CONFIRMED EVIDENCE: ${JSON.stringify(payload.confirmed_evidence)}.`,
    `PROPOSED COMPOSITION: ${JSON.stringify(composed)}.`
  ].join("\n\n");
  const verifier = startReadOnlyThread(payload.model_id, payload.reasoning_effort);
  const verifiedTurn = await verifier.run(verifierPrompt, { outputSchema: VERIFIER_SCHEMA });
  return { composition: composed, verification: JSON.parse(verifiedTurn.finalResponse) };
}

async function reconstructAndVerify(payload) {
  if (!payload.analysis_facts || !payload.region_evidence) {
    throw new Error("analysis_facts and region_evidence are required");
  }
  const guidance = await loadDomainGuidance();
  const composerPrompt = [
    "Act as an experienced crocheter reverse-engineering a garment from photographs.",
    "Write an original, practical reconstruction guide in the style of a careful expert explanation—not a claim that the original pattern has been recovered.",
    "Explain probable working direction, construction sequence, visible stitch or motif recipes, transition checkpoints, swatch tests, and what another close-up should show.",
    "Use uncertainty language such as likely, possible, and cannot tell wherever the evidence is incomplete.",
    "Never invent garment stitch counts, row counts, dimensions, hidden seams, back construction, shaping intervals, or details not supplied below.",
    "It is acceptable to say work to measurement, repeat the confirmed motif, or compare against the photograph.",
    "Every section must cite provenance labels verbatim from the analysis facts or region evidence.",
    "Do not quote or reconstruct a proprietary pattern or tutorial.",
    `ANALYSIS FACTS: ${JSON.stringify(payload.analysis_facts)}.`,
    `REGION EVIDENCE: ${JSON.stringify(payload.region_evidence)}.`,
    "Repository crochet-domain guidance follows:", guidance
  ].join("\n\n");
  const composer = startReadOnlyThread(payload.model_id, payload.reasoning_effort);
  const composedTurn = await composer.run(composerPrompt, { outputSchema: COMPOSER_SCHEMA });
  const composed = JSON.parse(composedTurn.finalResponse);
  const verifierPrompt = [
    "Act as an evidence-first crochet reconstruction verifier.",
    "Reject unsupported certainty, invented garment counts or dimensions, hidden construction claims, missing provenance, and language copied from a pattern or tutorial.",
    "Do not reject cautious hypotheses, measurement-driven checkpoints, or stitch recipes explicitly present in the evidence.",
    `ANALYSIS FACTS: ${JSON.stringify(payload.analysis_facts)}.`,
    `REGION EVIDENCE: ${JSON.stringify(payload.region_evidence)}.`,
    `PROPOSED GUIDE: ${JSON.stringify(composed)}.`
  ].join("\n\n");
  const verifier = startReadOnlyThread(payload.model_id, payload.reasoning_effort);
  const verifiedTurn = await verifier.run(verifierPrompt, { outputSchema: VERIFIER_SCHEMA });
  return { composition: composed, verification: JSON.parse(verifiedTurn.finalResponse) };
}

const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url || "/", `http://${HOST}:${PORT}`);
    if (req.method === "GET" && url.pathname === "/health") {
      return sendJson(res, 200, { status: "ok", provider: "local-codex-auth" });
    }
    if (req.method === "POST" && url.pathname === "/analyze") {
      return sendJson(res, 200, await analyze(await readBody(req)));
    }
    if (req.method === "POST" && url.pathname === "/reanalyze") {
      return sendJson(res, 200, await reanalyze(await readBody(req)));
    }
    if (req.method === "POST" && url.pathname === "/compose-verify") {
      return sendJson(res, 200, await composeAndVerify(await readBody(req)));
    }
    if (req.method === "POST" && url.pathname === "/reconstruct-verify") {
      return sendJson(res, 200, await reconstructAndVerify(await readBody(req)));
    }
    return sendJson(res, 404, { error: "not found" });
  } catch (error) {
    return sendJson(res, 502, { error: error?.message || String(error) });
  }
});

server.listen(PORT, HOST, () => {
  console.log(`Crochet Codex proxy listening at http://${HOST}:${PORT}`);
});
