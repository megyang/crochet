from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


SCHEMA_VERSION = "1.4"


class ApiModel(BaseModel):
    schema_version: Literal["1.4"] = SCHEMA_VERSION


class ProjectStatus(StrEnum):
    UPLOADED = "uploaded"
    ANALYZING = "analyzing"
    NEEDS_CONFIRMATION = "needs_confirmation"
    READY_TO_DRAFT = "ready_to_draft"
    DRAFTED = "drafted"
    FAILED = "failed"


class CapabilityTier(StrEnum):
    ANALYSIS_ONLY = "analysis_only"
    CALCULATED_PATTERN = "calculated_pattern"


class EvidenceSource(StrEnum):
    ORIGINAL = "original"
    INFERRED = "inferred"


class UnitSystem(StrEnum):
    INCHES = "in"
    CENTIMETERS = "cm"


class BoundingBox(BaseModel):
    x: Annotated[float, Field(ge=0, le=1)]
    y: Annotated[float, Field(ge=0, le=1)]
    width: Annotated[float, Field(gt=0, le=1)]
    height: Annotated[float, Field(gt=0, le=1)]

    @model_validator(mode="after")
    def inside_image(self) -> "BoundingBox":
        if self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("bounding box must be contained in the normalized image")
        return self


class Tutorial(BaseModel):
    canonical_stitch_id: str
    title: str
    url: str
    publisher: str
    technique_evidence_id: str | None = None
    timestamp_seconds: int | None = Field(default=None, ge=0)

    @field_validator("url")
    @classmethod
    def allowlisted_tutorial_url(cls, value: str) -> str:
        allowed = (
            "https://www.youtube.com/watch?",
            "https://www.craftyarncouncil.com/standards/crochet-abbreviations",
        )
        if not value.startswith(allowed):
            raise ValueError("tutorial URL is not from the checked-in provider allowlist")
        return value


class TutorialSegment(BaseModel):
    id: str
    title: str
    creator: str
    url: str
    start_seconds: int = Field(ge=0)
    end_seconds: int = Field(gt=0)

    @model_validator(mode="after")
    def valid_public_segment(self) -> "TutorialSegment":
        if not self.url.startswith("https://www.youtube.com/watch?"):
            raise ValueError("curated video segments must use a public YouTube watch URL")
        if self.end_seconds <= self.start_seconds:
            raise ValueError("tutorial segment end must be after its start")
        return self

    @property
    def timestamp_url(self) -> str:
        separator = "&" if "?" in self.url else "?"
        return f"{self.url}{separator}t={self.start_seconds}s"


class TechniqueEvidence(BaseModel):
    id: str
    aliases: list[str]
    visual_cues: list[str]
    common_confusions: list[str]
    recipe_us: str
    repeat_notes: str
    evidence_summary: str
    source_status: Literal["curated_link", "creator_authorized"]
    tutorial_segments: list[TutorialSegment] = Field(default_factory=list)
    approved_frame_references: list[str] = Field(default_factory=list)
    library_version: str

    @model_validator(mode="after")
    def authorized_frames_only(self) -> "TechniqueEvidence":
        if self.approved_frame_references and self.source_status != "creator_authorized":
            raise ValueError("stored frame references require creator authorization")
        return self


class StitchCandidate(BaseModel):
    canonical_stitch_id: str
    display_name_us: str
    confidence: Annotated[float, Field(ge=0, le=1)]
    rationale: str
    evidence_for: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    technique_evidence_id: str | None = None
    tutorial: Tutorial | None = None


class RepeatSpanOption(BaseModel):
    repeat_multiple: Annotated[int, Field(gt=0, le=100)]
    explanation: str


class CustomStitchInterpretation(BaseModel):
    image_alignment: Literal["supported", "plausible", "not_supported", "insufficient_evidence"]
    normalized_recipe_us: str
    evidence: str
    confidence: Annotated[float, Field(ge=0, le=1)]
    repeat_options: list[RepeatSpanOption] = Field(default_factory=list, max_length=3)
    assumptions: list[str] = Field(default_factory=list)
    model_id: str
    prompt_version: str = "custom-stitch-recheck-v1"


class StitchRegion(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    label: str
    bounding_box: BoundingBox
    evidence_source: EvidenceSource = EvidenceSource.ORIGINAL
    crop_reference: str | None = None
    source_image_id: UUID | None = None
    visible_cues: list[str] = Field(default_factory=list)
    candidates: list[StitchCandidate] = Field(max_length=3)
    uncertainty: str | None = None
    confirmed_stitch_id: str | None = None
    freeform_stitch_name: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    custom_interpretation: CustomStitchInterpretation | None = None
    confirmed_custom_repeat_multiple: Annotated[int, Field(gt=0, le=100)] | None = None


class GarmentAnalysis(ApiModel):
    category: str
    proposed_construction: str
    capability_tier: CapabilityTier
    image_quality: Literal["good", "usable", "low"]
    image_quality_feedback: list[str] = Field(default_factory=list)
    regions: list[StitchRegion] = Field(default_factory=list)
    visible_attributes: list[str] = Field(default_factory=list)
    inferred_attributes: list[str] = Field(default_factory=list)
    construction_evidence: list[str] = Field(default_factory=list)
    working_direction_hypothesis: str = "unknown from visible evidence"
    confidence: Annotated[float, Field(ge=0, le=1)]
    uncertainty: str | None = None
    model_id: str
    reasoning_effort: str = "none"
    ontology_version: str = "crochet-ontology-v1"
    technique_library_version: str = "technique-library-v1"
    prompt_version: str = "garment-analysis-v1"


class UploadMetadata(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    filename: str
    content_type: str
    byte_size: int = Field(ge=1)
    sha256: str
    evidence_source: Literal["original"] = "original"
    role: Literal["garment", "stitch_closeup", "seam", "neckline", "shaping", "other"] = "garment"


class Project(ApiModel):
    id: UUID = Field(default_factory=uuid4)
    status: ProjectStatus = ProjectStatus.UPLOADED
    upload: UploadMetadata
    source_images: list[UploadMetadata] = Field(default_factory=list, min_length=1, max_length=5)
    analysis: GarmentAnalysis | None = None
    revision_ids: list[UUID] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ConfirmRegionRequest(BaseModel):
    canonical_stitch_id: str | None = None
    freeform_stitch_name: Annotated[str, Field(min_length=1, max_length=200)] | None = None

    @model_validator(mode="after")
    def exactly_one_confirmation(self) -> "ConfirmRegionRequest":
        if bool(self.canonical_stitch_id) == bool(self.freeform_stitch_name):
            raise ValueError("provide exactly one canonical stitch ID or free-form stitch description")
        if self.freeform_stitch_name:
            self.freeform_stitch_name = self.freeform_stitch_name.strip()
            if not self.freeform_stitch_name:
                raise ValueError("free-form stitch description cannot be blank")
        return self


class ReanalyzeRegionRequest(BaseModel):
    freeform_stitch_name: Annotated[str, Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def nonblank_description(self) -> "ReanalyzeRegionRequest":
        self.freeform_stitch_name = self.freeform_stitch_name.strip()
        if not self.freeform_stitch_name:
            raise ValueError("free-form stitch description cannot be blank")
        return self


class ConfirmCustomRepeatRequest(BaseModel):
    repeat_multiple: Annotated[int, Field(gt=0, le=100)]


class GaugeInput(ApiModel):
    stitches: Annotated[float, Field(gt=0)]
    rows: Annotated[float, Field(gt=0)]
    measurement: Annotated[float, Field(gt=0)] = 4
    units: UnitSystem = UnitSystem.INCHES
    yarn_weight: str
    hook_size_mm: Annotated[float, Field(gt=0, le=30)]
    swatch_method: str = "washed and blocked"


class SizingInput(ApiModel):
    units: UnitSystem = UnitSystem.INCHES
    chest_circumference: Annotated[float, Field(gt=0)]
    desired_ease: float
    body_length: Annotated[float, Field(gt=0)]
    sleeve_length: Annotated[float, Field(gt=0)]
    armhole_depth: Annotated[float, Field(gt=0)]
    construction: Literal["drop_shoulder"] = "drop_shoulder"


class DraftRequest(BaseModel):
    gauge: GaugeInput
    sizing: SizingInput
    stitch_repeat_multiple: Annotated[int, Field(gt=0, le=100)] = 1

    @model_validator(mode="after")
    def positive_finished_circumference(self) -> "DraftRequest":
        if self.sizing.chest_circumference + self.sizing.desired_ease <= 0:
            raise ValueError("body circumference plus desired ease must be positive")
        return self


class PatternSection(BaseModel):
    title: str
    instructions: list[str]
    provenance: list[str]


class ReconstructionRegion(BaseModel):
    region_id: UUID
    source_image_id: UUID | None = None
    label: str
    observation: str
    stitch_interpretation: str
    alternatives: list[str] = Field(default_factory=list, max_length=3)
    confidence: Annotated[float, Field(ge=0, le=1)]
    provenance: list[str]


class ReconstructionGuide(ApiModel):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    title: str
    summary: str
    construction_hypothesis: str
    working_direction: str
    region_guides: list[ReconstructionRegion]
    sections: list[PatternSection]
    tutorials: list[Tutorial]
    assumptions: list[str]
    uncertainties: list[str]
    model_id: str
    reasoning_effort: str = "none"
    ontology_version: str = "crochet-ontology-v1"
    technique_library_version: str = "technique-library-v1"
    verifier_model_id: str = "deterministic-reconstruction-verifier-v1"
    verification_warnings: list[str] = Field(default_factory=list)
    prompt_version: str = "reconstruction-guide-v1"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PatternDraft(ApiModel):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    title: str
    materials: list[str]
    assumptions: list[str]
    calculated_dimensions: dict[str, float]
    stitch_counts: dict[str, int]
    row_counts: dict[str, int]
    repeat_constraints: dict[str, int]
    sections: list[PatternSection]
    tutorials: list[Tutorial]
    warnings: list[str]
    model_id: str
    reasoning_effort: str = "none"
    ontology_version: str = "crochet-ontology-v1"
    technique_library_version: str = "technique-library-v1"
    verifier_model_id: str = "deterministic-pattern-verifier-v1"
    verification_warnings: list[str] = Field(default_factory=list)
    calculator_version: str = "drop-shoulder-v1"
    prompt_version: str = "pattern-composer-v1"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ValidationCheck(BaseModel):
    code: str
    passed: bool
    message: str


class ValidationReport(ApiModel):
    valid: bool
    publish_blocked: bool
    checks: list[ValidationCheck]
    unsupported_claims: list[str] = Field(default_factory=list)
    evidence_coverage: Annotated[float, Field(ge=0, le=1)]


class DraftResponse(BaseModel):
    draft: PatternDraft | None
    validation: ValidationReport


class ReconstructionResponse(BaseModel):
    guide: ReconstructionGuide
