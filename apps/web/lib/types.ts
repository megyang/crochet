export type CapabilityTier = "pattern_ready" | "analysis_only";

export interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface StitchCandidate {
  id: string;
  name: string;
  confidence: number;
  tutorialUrl?: string;
  tutorialTitle?: string;
  tutorialCreator?: string;
  tutorialTimestamp?: number;
  techniqueEvidenceId?: string;
  evidenceFor: string[];
  missingEvidence: string[];
}

export interface SourceImage {
  id: string;
  filename: string;
  role: "garment" | "stitch_closeup" | "seam" | "neckline" | "shaping" | "other";
  localUrl?: string;
}

export interface RepeatSpanOption {
  repeatMultiple: number;
  explanation: string;
}

export interface CustomStitchInterpretation {
  imageAlignment: "supported" | "plausible" | "not_supported" | "insufficient_evidence";
  normalizedRecipe: string;
  evidence: string;
  confidence: number;
  repeatOptions: RepeatSpanOption[];
  assumptions: string[];
  modelVersion: string;
}

export interface StitchRegion {
  id: string;
  label: string;
  box: BoundingBox;
  evidence: string;
  source: "original" | "inferred";
  sourceImageId?: string;
  visibleCues: string[];
  candidates: StitchCandidate[];
  confirmedId?: string;
  customDescription?: string;
  customInterpretation?: CustomStitchInterpretation;
  confirmedCustomRepeat?: number;
}

export interface GarmentAnalysis {
  projectId: string;
  category: string;
  construction: string;
  confidence: number;
  capabilityTier: CapabilityTier;
  qualityNotes: string[];
  regions: StitchRegion[];
  modelVersion: string;
  schemaVersion: string;
  reasoningEffort: string;
  ontologyVersion: string;
  techniqueLibraryVersion: string;
  constructionEvidence: string[];
  workingDirection: string;
  sourceImages: SourceImage[];
}

export interface FitInputs {
  stitches: number;
  rows: number;
  swatchSize: number;
  bust: number;
  length: number;
  sleeveLength: number;
  armholeDepth: number;
  ease: number;
  hook: number;
  yarnWeight: string;
}

export interface PatternDraft {
  title: string;
  summary: string;
  finishedBust: number;
  panelStitches: number;
  bodyRows: number;
  materials: string[];
  sections: Array<{ title: string; body: string }>;
  warnings: string[];
  valid: boolean;
  revision: number;
  verifierModel?: string;
  verificationWarnings?: string[];
}

export interface ReconstructionGuide {
  title: string;
  summary: string;
  constructionHypothesis: string;
  workingDirection: string;
  regionGuides: Array<{
    regionId: string;
    sourceImageId?: string;
    label: string;
    observation: string;
    stitchInterpretation: string;
    alternatives: string[];
    confidence: number;
  }>;
  sections: Array<{ title: string; body: string }>;
  assumptions: string[];
  uncertainties: string[];
  verifierModel: string;
  verificationWarnings: string[];
  tutorials: Array<{ id: string; title: string; url: string; publisher: string; timestamp?: number }>;
  revision: number;
}
