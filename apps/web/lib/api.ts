import { buildDemoDraft, buildDemoGuide, demoAnalysis } from "./demo";
import type { FitInputs, GarmentAnalysis, PatternDraft, ReconstructionGuide } from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000";
const REQUEST_TIMEOUT_MS = 25_000;
const MODEL_REQUEST_TIMEOUT_MS = 140_000;

async function withTimeout(url: string, init: RequestInit, timeoutMs = REQUEST_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    window.clearTimeout(timer);
  }
}

function normalizeAnalysis(payload: unknown): GarmentAnalysis {
  const record = payload as Record<string, unknown>;
  const raw = ((record.analysis as Record<string, unknown> | undefined) ?? record) as Record<string, unknown>;
  const regions = Array.isArray(raw.regions)
    ? raw.regions.map((item) => {
        const region = item as Record<string, unknown>;
        const box = (region.bounding_box ?? region.box ?? {}) as Record<string, number>;
        const rawInterpretation = region.custom_interpretation as Record<string, unknown> | undefined;
        const repeatOptions = Array.isArray(rawInterpretation?.repeat_options)
          ? rawInterpretation.repeat_options.map((item) => {
              const option = item as Record<string, unknown>;
              return {
                repeatMultiple: Number(option.repeat_multiple ?? 0),
                explanation: String(option.explanation ?? ""),
              };
            })
          : [];
        const candidates = Array.isArray(region.candidates)
          ? region.candidates.map((item) => {
              const candidate = item as Record<string, unknown>;
              const tutorial = candidate.tutorial as Record<string, unknown> | undefined;
              return {
                id: String(candidate.canonical_stitch_id ?? candidate.id ?? "unknown"),
                name: String(candidate.display_name_us ?? candidate.name ?? "Unknown stitch"),
                confidence: Number(candidate.confidence ?? 0),
                tutorialUrl: typeof tutorial?.url === "string" ? tutorial.url : undefined,
                tutorialTitle: typeof tutorial?.title === "string" ? tutorial.title : undefined,
                tutorialCreator: typeof tutorial?.publisher === "string" ? tutorial.publisher : undefined,
                tutorialTimestamp: typeof tutorial?.timestamp_seconds === "number" ? tutorial.timestamp_seconds : undefined,
                techniqueEvidenceId: typeof candidate.technique_evidence_id === "string" ? candidate.technique_evidence_id : undefined,
                evidenceFor: Array.isArray(candidate.evidence_for) ? candidate.evidence_for.map(String) : [],
                missingEvidence: Array.isArray(candidate.missing_evidence) ? candidate.missing_evidence.map(String) : [],
              };
            })
          : [];
        return {
          id: String(region.id ?? crypto.randomUUID()),
          label: String(region.label ?? "Visible region"),
          box: {
            x: Number(box.x ?? 0),
            y: Number(box.y ?? 0),
            width: Number(box.width ?? 1),
            height: Number(box.height ?? 1),
          },
          evidence: String(region.uncertainty ?? "Review this crop against the original photograph."),
          source: region.evidence_source === "inferred" ? "inferred" as const : "original" as const,
          sourceImageId: typeof region.source_image_id === "string" ? region.source_image_id : undefined,
          visibleCues: Array.isArray(region.visible_cues) ? region.visible_cues.map(String) : [],
          candidates,
          confirmedId: typeof region.confirmed_stitch_id === "string" ? region.confirmed_stitch_id : undefined,
          customDescription: typeof region.freeform_stitch_name === "string" ? region.freeform_stitch_name : undefined,
          customInterpretation: rawInterpretation ? {
            imageAlignment: String(rawInterpretation.image_alignment ?? "insufficient_evidence") as "supported" | "plausible" | "not_supported" | "insufficient_evidence",
            normalizedRecipe: String(rawInterpretation.normalized_recipe_us ?? ""),
            evidence: String(rawInterpretation.evidence ?? ""),
            confidence: Number(rawInterpretation.confidence ?? 0),
            repeatOptions,
            assumptions: Array.isArray(rawInterpretation.assumptions) ? rawInterpretation.assumptions.map(String) : [],
            modelVersion: String(rawInterpretation.model_id ?? "unknown"),
          } : undefined,
          confirmedCustomRepeat: typeof region.confirmed_custom_repeat_multiple === "number" ? region.confirmed_custom_repeat_multiple : undefined,
        };
      })
    : [];
  return {
    ...demoAnalysis,
    projectId: String(record.id ?? record.project_id ?? demoAnalysis.projectId),
    category: String(raw.category ?? demoAnalysis.category),
    construction: String(raw.proposed_construction ?? raw.construction ?? demoAnalysis.construction),
    confidence: Number(raw.confidence ?? demoAnalysis.confidence),
    capabilityTier: raw.capability_tier === "calculated_pattern" || raw.capabilityTier === "pattern_ready"
      ? "pattern_ready"
      : "analysis_only",
    qualityNotes: Array.isArray(raw.image_quality_feedback)
      ? raw.image_quality_feedback.map(String)
      : demoAnalysis.qualityNotes,
    modelVersion: String(raw.model_id ?? raw.modelVersion ?? demoAnalysis.modelVersion),
    schemaVersion: String(raw.schema_version ?? raw.schemaVersion ?? demoAnalysis.schemaVersion),
    reasoningEffort: String(raw.reasoning_effort ?? "none"),
    ontologyVersion: String(raw.ontology_version ?? "crochet-ontology-v1"),
    techniqueLibraryVersion: String(raw.technique_library_version ?? "technique-library-v1"),
    constructionEvidence: Array.isArray(raw.construction_evidence) ? raw.construction_evidence.map(String) : [],
    workingDirection: String(raw.working_direction_hypothesis ?? "unknown from visible evidence"),
    sourceImages: Array.isArray(record.source_images) ? record.source_images.map((item) => {
      const image = item as Record<string, unknown>;
      return {
        id: String(image.id ?? ""),
        filename: String(image.filename ?? "image"),
        role: String(image.role ?? "other") as "garment" | "stitch_closeup" | "seam" | "neckline" | "shaping" | "other",
      };
    }) : demoAnalysis.sourceImages,
    regions: regions.length ? regions : demoAnalysis.regions,
  };
}

export async function createReconstructionGuide(
  analysis: GarmentAnalysis,
): Promise<{ guide: ReconstructionGuide; isDemo: boolean }> {
  try {
    if (analysis.projectId === "demo-project") return { guide: buildDemoGuide(analysis), isDemo: true };
    await Promise.all(
      analysis.regions
        .filter((region) => region.confirmedId)
        .map((region) => confirmRegion(analysis.projectId, region.id, region.confirmedId!)),
    );
    const response = await withTimeout(
      `${API_URL}/api/v1/projects/${analysis.projectId}/reconstruction`,
      { method: "POST", headers: { "Idempotency-Key": `guide-${analysis.projectId}` } },
      MODEL_REQUEST_TIMEOUT_MS,
    );
    if (!response.ok) throw new Error(`Reconstruction failed (${response.status})`);
    const payload = await response.json() as Record<string, unknown>;
    const raw = payload.guide as Record<string, unknown>;
    const rawRegions = Array.isArray(raw.region_guides) ? raw.region_guides as Array<Record<string, unknown>> : [];
    const rawSections = Array.isArray(raw.sections) ? raw.sections as Array<Record<string, unknown>> : [];
    const rawTutorials = Array.isArray(raw.tutorials) ? raw.tutorials as Array<Record<string, unknown>> : [];
    return {
      guide: {
        title: String(raw.title ?? "Visual reconstruction guide"),
        summary: String(raw.summary ?? "A best-effort guide based on visible evidence."),
        constructionHypothesis: String(raw.construction_hypothesis ?? analysis.construction),
        workingDirection: String(raw.working_direction ?? analysis.workingDirection),
        regionGuides: rawRegions.map((region) => ({
          regionId: String(region.region_id ?? ""),
          sourceImageId: typeof region.source_image_id === "string" ? region.source_image_id : undefined,
          label: String(region.label ?? "Visible region"),
          observation: String(region.observation ?? ""),
          stitchInterpretation: String(region.stitch_interpretation ?? ""),
          alternatives: Array.isArray(region.alternatives) ? region.alternatives.map(String) : [],
          confidence: Number(region.confidence ?? 0),
        })),
        sections: rawSections.map((section) => ({
          title: String(section.title ?? "Guide section"),
          body: Array.isArray(section.instructions) ? section.instructions.map(String).join("\n") : "",
        })),
        assumptions: Array.isArray(raw.assumptions) ? raw.assumptions.map(String) : [],
        uncertainties: Array.isArray(raw.uncertainties) ? raw.uncertainties.map(String) : [],
        verifierModel: String(raw.verifier_model_id ?? "deterministic-reconstruction-verifier-v1"),
        verificationWarnings: Array.isArray(raw.verification_warnings) ? raw.verification_warnings.map(String) : [],
        tutorials: rawTutorials.map((tutorial) => ({
          id: String(tutorial.canonical_stitch_id ?? tutorial.technique_evidence_id ?? tutorial.title ?? "tutorial"),
          title: String(tutorial.title ?? "Technique tutorial"),
          url: String(tutorial.url ?? ""),
          publisher: String(tutorial.publisher ?? "Curated technique library"),
          timestamp: typeof tutorial.timestamp_seconds === "number" ? tutorial.timestamp_seconds : undefined,
        })).filter((tutorial) => tutorial.url),
        revision: 1,
      },
      isDemo: false,
    };
  } catch {
    return { guide: buildDemoGuide(analysis), isDemo: true };
  }
}

export async function analyzeImage(file: File): Promise<{ analysis: GarmentAnalysis; isDemo: boolean }> {
  return analyzeImages([file]);
}

export async function analyzeImages(files: File[]): Promise<{ analysis: GarmentAnalysis; isDemo: boolean }> {
  const form = new FormData();
  files.slice(0, 5).forEach((file, index) => {
    form.append("images", file);
    form.append("roles", index === 0 ? "garment" : "stitch_closeup");
  });
  try {
    const created = await withTimeout(`${API_URL}/api/v1/projects`, { method: "POST", body: form });
    if (!created.ok) throw new Error(`Upload failed (${created.status})`);
    const project = await created.json() as Record<string, unknown>;
    const projectId = String(project.id ?? project.project_id ?? "");
    if (!projectId) throw new Error("Project response did not include an id");
    const response = await withTimeout(
      `${API_URL}/api/v1/projects/${projectId}/analyze`,
      { method: "POST" },
      MODEL_REQUEST_TIMEOUT_MS,
    );
    if (!response.ok) throw new Error(`Analysis failed (${response.status})`);
    const analysis = normalizeAnalysis(await response.json());
    return { analysis: { ...analysis, projectId }, isDemo: false };
  } catch {
    await new Promise((resolve) => window.setTimeout(resolve, 650));
    return { analysis: structuredClone(demoAnalysis), isDemo: true };
  }
}

export async function confirmRegion(projectId: string, regionId: string, stitchId: string): Promise<void> {
  if (projectId === "demo-project") return;
  try {
    await withTimeout(`${API_URL}/api/v1/projects/${projectId}/regions/${regionId}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ canonical_stitch_id: stitchId }),
    });
  } catch {
    // The local selection remains available; the next draft request also sends confirmations.
  }
}

export async function saveFreeformRegion(projectId: string, regionId: string, description: string): Promise<void> {
  if (projectId === "demo-project") return;
  const response = await withTimeout(`${API_URL}/api/v1/projects/${projectId}/regions/${regionId}/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ freeform_stitch_name: description }),
  });
  if (!response.ok) throw new Error(`Correction failed (${response.status})`);
}

export async function reanalyzeFreeformRegion(
  projectId: string,
  regionId: string,
  description: string,
): Promise<GarmentAnalysis> {
  const response = await withTimeout(
    `${API_URL}/api/v1/projects/${projectId}/regions/${regionId}/reanalyze`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ freeform_stitch_name: description }),
    },
    MODEL_REQUEST_TIMEOUT_MS,
  );
  if (!response.ok) throw new Error(`Re-check failed (${response.status})`);
  return normalizeAnalysis(await response.json());
}

export async function confirmCustomRepeat(
  projectId: string,
  regionId: string,
  repeatMultiple: number,
): Promise<GarmentAnalysis> {
  const response = await withTimeout(`${API_URL}/api/v1/projects/${projectId}/regions/${regionId}/confirm-custom-repeat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repeat_multiple: repeatMultiple }),
  });
  if (!response.ok) throw new Error(`Repeat confirmation failed (${response.status})`);
  return normalizeAnalysis(await response.json());
}

export async function createDraft(
  analysis: GarmentAnalysis,
  inputs: FitInputs,
): Promise<{ draft: PatternDraft; isDemo: boolean }> {
  try {
    await Promise.all(
      analysis.regions
        .filter((region) => region.confirmedId)
        .map((region) => confirmRegion(analysis.projectId, region.id, region.confirmedId!)),
    );
    const response = await withTimeout(`${API_URL}/api/v1/projects/${analysis.projectId}/draft`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        gauge: {
          stitches: inputs.stitches,
          rows: inputs.rows,
          measurement: inputs.swatchSize,
          units: "in",
          yarn_weight: inputs.yarnWeight,
          hook_size_mm: inputs.hook,
          swatch_method: "washed and blocked",
        },
        sizing: {
          chest_circumference: inputs.bust,
          desired_ease: inputs.ease,
          body_length: inputs.length,
          sleeve_length: inputs.sleeveLength,
          armhole_depth: inputs.armholeDepth,
          units: "in",
          construction: "drop_shoulder",
        },
        stitch_repeat_multiple: 4,
      }),
    });
    if (!response.ok) throw new Error(`Draft failed (${response.status})`);
    const payload = await response.json() as Record<string, unknown>;
    const raw = payload.draft as Record<string, unknown> | null;
    const validation = payload.validation as Record<string, unknown> | undefined;
    if (!raw) throw new Error("Draft was blocked by validation");
    const dimensions = raw.calculated_dimensions as Record<string, number> | undefined;
    const stitchCounts = raw.stitch_counts as Record<string, number> | undefined;
    const rowCounts = raw.row_counts as Record<string, number> | undefined;
    const rawSections = Array.isArray(raw.sections) ? raw.sections as Array<Record<string, unknown>> : [];
    const draft: PatternDraft = {
      title: String(raw.title ?? "Editable crochet pattern draft"),
      summary: Array.isArray(raw.assumptions) ? raw.assumptions.map(String).join(" ") : "Gauge-based editable draft.",
      finishedBust: Number(dimensions?.finished_chest_in ?? dimensions?.finished_chest_cm ?? inputs.bust + inputs.ease),
      panelStitches: Number(stitchCounts?.front_panel ?? 0),
      bodyRows: Number(rowCounts?.body ?? 0),
      materials: Array.isArray(raw.materials) ? raw.materials.map(String) : [],
      sections: rawSections.map((section) => ({
        title: String(section.title ?? "Pattern section"),
        body: Array.isArray(section.instructions) ? section.instructions.map(String).join("\n") : "",
      })),
      warnings: Array.isArray(raw.warnings) ? raw.warnings.map(String) : [],
      valid: Boolean(validation?.valid),
      revision: 1,
      verifierModel: String(raw.verifier_model_id ?? "deterministic-pattern-verifier-v1"),
      verificationWarnings: Array.isArray(raw.verification_warnings) ? raw.verification_warnings.map(String) : [],
    };
    return { draft, isDemo: false };
  } catch {
    return { draft: buildDemoDraft(inputs, analysis), isDemo: true };
  }
}
