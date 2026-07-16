import type { FitInputs, GarmentAnalysis, PatternDraft, ReconstructionGuide } from "./types";

export const demoAnalysis: GarmentAnalysis = {
  projectId: "demo-project",
  category: "Crochet pullover",
  construction: "Drop-shoulder panels",
  confidence: 0.88,
  capabilityTier: "pattern_ready",
  qualityNotes: ["Front body is clearly visible", "Sleeve seam is partly occluded"],
  modelVersion: "deterministic-browser-demo-v1",
  schemaVersion: "1.4",
  reasoningEffort: "none",
  ontologyVersion: "crochet-ontology-v1",
  techniqueLibraryVersion: "technique-library-v1",
  constructionEvidence: ["Straight body panels and a lowered sleeve join are visible."],
  workingDirection: "likely worked as separate panels, direction uncertain",
  sourceImages: [{ id: "demo-source", filename: "demo garment", role: "garment" }],
  regions: [
    {
      id: "body-texture",
      label: "Body texture",
      box: { x: 0.28, y: 0.35, width: 0.34, height: 0.28 },
      evidence: "Raised clusters repeat every four stitches across the front panel.",
      source: "original",
      sourceImageId: "demo-source",
      visibleCues: ["raised rounded clusters", "four-stitch spacing"],
      candidates: [
        { id: "us.bobble", name: "Bobble stitch", confidence: 0.78, tutorialUrl: "https://www.craftyarncouncil.com/standards/crochet-abbreviations", evidenceFor: ["rounded bump"], missingEvidence: ["closing loops are not visible"] },
        { id: "us.popcorn", name: "Popcorn stitch", confidence: 0.15, evidenceFor: ["rounded projection"], missingEvidence: ["first/last stitch join"] },
        { id: "us.puff", name: "Puff stitch", confidence: 0.07, evidenceFor: ["soft oval texture"], missingEvidence: ["elongated loops"] },
      ],
    },
    {
      id: "hem-ribbing",
      label: "Hem ribbing",
      box: { x: 0.25, y: 0.72, width: 0.5, height: 0.13 },
      evidence: "Vertical ridges are consistent with back-loop-only single crochet.",
      source: "original",
      sourceImageId: "demo-source",
      visibleCues: ["parallel vertical ridges"],
      candidates: [
        { id: "us.ribbing", name: "Crochet ribbing family", confidence: 0.71, tutorialUrl: "https://www.craftyarncouncil.com/standards/crochet-abbreviations", evidenceFor: ["parallel ridges"], missingEvidence: ["side view"] },
        { id: "us.front_post_double_crochet", name: "Front-post double crochet", confidence: 0.2, evidenceFor: ["raised posts"], missingEvidence: ["post insertion"] },
        { id: "us.slip_stitch", name: "Slip-stitch ribbing", confidence: 0.09, evidenceFor: ["compact ridges"], missingEvidence: ["row height"] },
      ],
    },
    {
      id: "neckline",
      label: "Neckline finish",
      box: { x: 0.38, y: 0.1, width: 0.24, height: 0.14 },
      evidence: "The edge is partly folded; treat this classification as tentative.",
      source: "original",
      sourceImageId: "demo-source",
      visibleCues: ["compact folded edge"],
      candidates: [
        { id: "us.single_crochet", name: "Single crochet edging", confidence: 0.52, evidenceFor: ["compact edge loops"], missingEvidence: ["insertion direction"] },
        { id: "us.slip_stitch", name: "Slip stitch edging", confidence: 0.29, evidenceFor: ["low edge profile"], missingEvidence: ["loop path"] },
        { id: "unknown", name: "Not enough evidence", confidence: 0.19, evidenceFor: [], missingEvidence: ["edge is folded"] },
      ],
    },
  ],
};

export function buildDemoGuide(analysis: GarmentAnalysis): ReconstructionGuide {
  const regionGuides = analysis.regions.map((region) => {
    const selected = region.candidates.find((candidate) => candidate.id === region.confirmedId) ?? region.candidates[0];
    return {
      regionId: region.id,
      sourceImageId: region.sourceImageId,
      label: region.label,
      observation: region.visibleCues.join("; ") || region.evidence,
      stitchInterpretation: selected
        ? `${region.confirmedId ? "User-confirmed" : "Likely"} ${selected.name} (US); verify it with a swatch.`
        : "Unknown stitch family; add a sharper close-up.",
      alternatives: region.candidates.filter((candidate) => candidate.id !== selected?.id).slice(0, 2).map((candidate) => candidate.name),
      confidence: selected?.confidence ?? 0,
    };
  });
  return {
    title: `Visual reconstruction guide for ${analysis.category}`,
    summary: "A best-effort guide based on visible evidence. Hidden construction and size-specific counts remain unresolved.",
    constructionHypothesis: analysis.construction.replaceAll("_", " "),
    workingDirection: analysis.workingDirection,
    regionGuides,
    sections: [
      {
        title: "Construction hypothesis",
        body: `The visible shape suggests ${analysis.construction.replaceAll("_", " ")}. ${analysis.constructionEvidence.join(" ")} Treat hidden seams and shaping as unresolved.`,
      },
      ...regionGuides.map((region) => ({
        title: region.label,
        body: `${region.observation}\n${region.stitchInterpretation}\nMake a swatch and compare its spacing, drape, right side, and wrong side with the close-up.`,
      })),
      {
        title: "Work from measurements",
        body: "Use the matched stitch as a fabric recipe and work to physical measurements. Compare every transition and shaping area against the original photos rather than guessing counts.",
      },
    ],
    assumptions: ["US crochet terminology is used.", "Every close-up comes from the uploaded original."],
    uncertainties: [analysis.qualityNotes.join(" "), "Exact garment counts are not inferred from a photograph."],
    verifierModel: "deterministic-browser-guide-v1",
    verificationWarnings: [],
    tutorials: analysis.regions.flatMap((region) => region.candidates.filter((candidate) => candidate.tutorialUrl).slice(0, 1).map((candidate) => ({
      id: candidate.id,
      title: candidate.tutorialTitle ?? candidate.name,
      url: candidate.tutorialUrl!,
      publisher: candidate.tutorialCreator ?? "Curated technique library",
      timestamp: candidate.tutorialTimestamp,
    }))),
    revision: 1,
  };
}

const nearestMultiple = (value: number, multiple: number) => Math.max(multiple, Math.round(value / multiple) * multiple);

export function buildDemoDraft(inputs: FitInputs, analysis: GarmentAnalysis): PatternDraft {
  const finishedBust = inputs.bust + inputs.ease;
  const panelStitches = nearestMultiple((finishedBust / 2) * (inputs.stitches / inputs.swatchSize), 4);
  const bodyRows = Math.max(1, Math.round(inputs.length * (inputs.rows / inputs.swatchSize)));
  const confirmed = analysis.regions
    .map((region) => region.candidates.find((candidate) => candidate.id === region.confirmedId)?.name)
    .filter(Boolean);
  const missing = analysis.regions.filter((region) => !region.confirmedId).length;

  return {
    title: "Textured drop-shoulder pullover",
    summary: `An editable, made-to-measure draft for a ${finishedBust.toFixed(1)} in finished bust. Counts are calculated from your measured gauge.`,
    finishedBust,
    panelStitches,
    bodyRows,
    materials: [`${inputs.yarnWeight} yarn`, `${inputs.hook} mm crochet hook`, "Stitch markers", "Tapestry needle"],
    sections: [
      {
        title: "Front & back panels",
        body: `Chain ${panelStitches + 1}. Work ${panelStitches} stitches across in the confirmed body pattern. Continue until each panel measures ${inputs.length} in (${bodyRows} rows at your gauge). Make two.`,
      },
      {
        title: "Shoulders & neckline",
        body: "Mark the center neckline opening, then seam outward from each shoulder edge. Try on before fastening off; adjust the opening symmetrically.",
      },
      {
        title: "Sleeves & assembly",
        body: "Seam shoulder panels, attach sleeves at the drop shoulder, then close the side and sleeve seams in one continuous line. Finish the hem and neckline with the confirmed edging.",
      },
    ],
    warnings: [
      ...(missing ? [`Confirm ${missing} remaining stitch region${missing > 1 ? "s" : ""} before treating this draft as final.`] : []),
      "Sleeve dimensions cannot be recovered from a front-only photo; measure against a garment you like.",
      ...(confirmed.length ? [] : ["No stitch candidates are confirmed yet."]),
    ],
    valid: missing === 0,
    revision: 1,
  };
}
