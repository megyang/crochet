from __future__ import annotations

import base64
import json
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from .catalog import ONTOLOGY_VERSION, STITCH_CATALOG, TECHNIQUE_LIBRARY_VERSION
from .config import Settings
from .schemas import (
    BoundingBox, CapabilityTier, EvidenceSource, GarmentAnalysis,
    CustomStitchInterpretation, StitchCandidate, StitchRegion,
)


@dataclass(frozen=True)
class AdditionalImage:
    id: UUID
    content: bytes
    content_type: str
    filename: str
    role: str


class GarmentAnalyzer(ABC):
    @abstractmethod
    def analyze(
        self, image: bytes, content_type: str, filename: str,
        source_image_id: UUID | None = None,
        additional_images: list[AdditionalImage] | None = None,
    ) -> GarmentAnalysis: ...

    @abstractmethod
    def reanalyze_region(
        self, image: bytes, content_type: str, filename: str,
        region: StitchRegion, description: str,
    ) -> CustomStitchInterpretation: ...


class DeterministicGarmentAnalyzer(GarmentAnalyzer):
    """Safe offline baseline: transparent heuristics, no inferred stitch counts."""

    def analyze(
        self, image: bytes, content_type: str, filename: str,
        source_image_id: UUID | None = None,
        additional_images: list[AdditionalImage] | None = None,
    ) -> GarmentAnalysis:
        name = filename.lower()
        looks_like_pullover = any(word in name for word in ("pullover", "sweater", "jumper"))
        category = "pullover" if looks_like_pullover else "unknown_crochet_item"
        construction = "drop_shoulder" if "drop" in name else "unknown"
        tier = (CapabilityTier.CALCULATED_PATTERN
                if construction == "drop_shoulder" else CapabilityTier.ANALYSIS_ONLY)
        candidates = []
        for stitch_id, confidence in (
            ("us.double_crochet", 0.46),
            ("us.single_crochet", 0.31),
            ("us.treble_crochet", 0.23),
        ):
            stitch = STITCH_CATALOG[stitch_id]
            candidates.append(StitchCandidate(
                canonical_stitch_id=stitch.id,
                display_name_us=stitch.display_name_us,
                confidence=confidence,
                rationale="Offline baseline candidate; confirm against the original photograph.",
                tutorial=stitch.tutorial,
            ))
        return GarmentAnalysis(
            category=category,
            proposed_construction=construction,
            capability_tier=tier,
            image_quality="usable",
            image_quality_feedback=["Offline analysis cannot assess focus; zoom in and confirm the stitch."],
            regions=[StitchRegion(
                label="central visible fabric",
                bounding_box=BoundingBox(x=0.2, y=0.2, width=0.6, height=0.6),
                evidence_source=EvidenceSource.ORIGINAL,
                source_image_id=source_image_id,
                visible_cues=["offline fallback did not inspect pixels"],
                candidates=candidates,
                uncertainty="Deterministic fallback does not inspect pixels; human confirmation required.",
            )],
            visible_attributes=["uploaded original available for review"],
            inferred_attributes=[],
            construction_evidence=(
                ["Filename suggests a drop-shoulder garment; confirm seams in the original photo."]
                if construction == "drop_shoulder" else []
            ),
            working_direction_hypothesis="unknown from the offline fallback",
            confidence=0.25,
            uncertainty="No API-backed vision analysis was run.",
            model_id="deterministic-fallback-v1",
            reasoning_effort="none",
            ontology_version=ONTOLOGY_VERSION,
            technique_library_version=TECHNIQUE_LIBRARY_VERSION,
        )

    def reanalyze_region(
        self, image: bytes, content_type: str, filename: str,
        region: StitchRegion, description: str,
    ) -> CustomStitchInterpretation:
        return CustomStitchInterpretation(
            image_alignment="insufficient_evidence",
            normalized_recipe_us=description,
            evidence="The deterministic fallback cannot inspect image pixels.",
            confidence=0,
            repeat_options=[],
            assumptions=["Start the local Codex proxy to compare this description with the original image."],
            model_id="deterministic-fallback-v1",
        )


class CodexGarmentAnalyzer(GarmentAnalyzer):
    """Calls the host-side Codex SDK proxy, which reuses local Codex auth."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def analyze(
        self, image: bytes, content_type: str, filename: str,
        source_image_id: UUID | None = None,
        additional_images: list[AdditionalImage] | None = None,
    ) -> GarmentAnalysis:
        images = [{
            "id": str(source_image_id) if source_image_id else "primary",
            "filename": filename,
            "content_type": content_type,
            "role": "garment",
            "image_base64": base64.b64encode(image).decode("ascii"),
        }]
        images.extend({
            "id": str(item.id), "filename": item.filename,
            "content_type": item.content_type, "role": item.role,
            "image_base64": base64.b64encode(item.content).decode("ascii"),
        } for item in (additional_images or []))
        body = json.dumps({
            "images": images,
            "model_id": self.settings.codex_model_id,
            "reasoning_effort": self.settings.codex_reasoning_effort,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.settings.codex_proxy_url.rstrip('/')}/analyze",
            data=body,
            headers={"content-type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.settings.codex_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        payload["model_id"] = self.settings.codex_model_id
        payload["reasoning_effort"] = self.settings.codex_reasoning_effort
        payload["ontology_version"] = ONTOLOGY_VERSION
        payload["technique_library_version"] = TECHNIQUE_LIBRARY_VERSION
        payload["prompt_version"] = "garment-analysis-retrieval-v2"
        analysis = GarmentAnalysis.model_validate(payload)
        valid_source_ids = {source_image_id, *(item.id for item in (additional_images or []))}
        if analysis.proposed_construction != "drop_shoulder":
            analysis.capability_tier = CapabilityTier.ANALYSIS_ONLY
        # Canonical names and tutorials always come from the checked-in catalog.
        for region in analysis.regions:
            region.candidates = [
                candidate for candidate in region.candidates
                if candidate.canonical_stitch_id in STITCH_CATALOG
            ]
            for candidate in region.candidates:
                definition = STITCH_CATALOG[candidate.canonical_stitch_id]
                candidate.display_name_us = definition.display_name_us
                candidate.tutorial = definition.tutorial
                candidate.technique_evidence_id = definition.id
            region.evidence_source = EvidenceSource.ORIGINAL
            if region.source_image_id not in valid_source_ids:
                region.source_image_id = source_image_id
        return analysis

    def reanalyze_region(
        self, image: bytes, content_type: str, filename: str,
        region: StitchRegion, description: str,
    ) -> CustomStitchInterpretation:
        body = json.dumps({
            "filename": filename,
            "content_type": content_type,
            "image_base64": base64.b64encode(image).decode("ascii"),
            "bounding_box": region.bounding_box.model_dump(),
            "description": description,
            "previous_candidates": [
                candidate.model_dump(exclude={"tutorial"}) for candidate in region.candidates
            ],
            "technique_evidence": [
                definition.evidence.model_dump(mode="json")
                for definition in STITCH_CATALOG.values()
                if any(alias.lower() in description.lower() for alias in definition.aliases)
            ][:6],
            "model_id": self.settings.codex_model_id,
            "reasoning_effort": self.settings.codex_reasoning_effort,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.settings.codex_proxy_url.rstrip('/')}/reanalyze",
            data=body,
            headers={"content-type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.settings.codex_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        payload["model_id"] = self.settings.codex_model_id
        payload["prompt_version"] = "custom-stitch-recheck-v1"
        return CustomStitchInterpretation.model_validate(payload)


class FallbackAnalyzer(GarmentAnalyzer):
    def __init__(self, primary: GarmentAnalyzer | None, fallback: GarmentAnalyzer) -> None:
        self.primary, self.fallback = primary, fallback

    def analyze(
        self, image: bytes, content_type: str, filename: str,
        source_image_id: UUID | None = None,
        additional_images: list[AdditionalImage] | None = None,
    ) -> GarmentAnalysis:
        if self.primary:
            try:
                return self.primary.analyze(
                    image, content_type, filename, source_image_id, additional_images
                )
            except Exception:
                pass
        return self.fallback.analyze(image, content_type, filename, source_image_id, additional_images)

    def reanalyze_region(
        self, image: bytes, content_type: str, filename: str,
        region: StitchRegion, description: str,
    ) -> CustomStitchInterpretation:
        if self.primary:
            try:
                return self.primary.reanalyze_region(image, content_type, filename, region, description)
            except Exception:
                pass
        return self.fallback.reanalyze_region(image, content_type, filename, region, description)


def build_analyzer(settings: Settings) -> GarmentAnalyzer:
    fallback = DeterministicGarmentAnalyzer()
    if settings.analysis_provider == "deterministic":
        return fallback
    primary = CodexGarmentAnalyzer(settings)
    if settings.analysis_provider == "codex":
        return primary
    if settings.analysis_provider == "auto":
        return FallbackAnalyzer(primary, fallback)
    raise RuntimeError("ANALYSIS_PROVIDER must be codex, auto, or deterministic")
