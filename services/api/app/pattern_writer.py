from __future__ import annotations

import json
import re
import urllib.request
from abc import ABC, abstractmethod

from .catalog import ONTOLOGY_VERSION, STITCH_CATALOG, TECHNIQUE_LIBRARY_VERSION
from .config import Settings
from .schemas import PatternDraft, PatternSection, Project, ReconstructionGuide


class PatternWriter(ABC):
    @abstractmethod
    def refine(self, draft: PatternDraft, project: Project) -> PatternDraft: ...

    @abstractmethod
    def reconstruct(self, guide: ReconstructionGuide, project: Project) -> ReconstructionGuide: ...


class DeterministicPatternWriter(PatternWriter):
    def refine(self, draft: PatternDraft, project: Project) -> PatternDraft:
        draft.verifier_model_id = "deterministic-pattern-verifier-v1"
        draft.ontology_version = ONTOLOGY_VERSION
        draft.technique_library_version = TECHNIQUE_LIBRARY_VERSION
        missing = [section.title for section in draft.sections if not section.provenance]
        if missing:
            draft.verification_warnings.append(
                f"Sections without provenance: {', '.join(missing)}"
            )
        return draft

    def reconstruct(self, guide: ReconstructionGuide, project: Project) -> ReconstructionGuide:
        guide.verifier_model_id = "deterministic-reconstruction-verifier-v1"
        guide.ontology_version = ONTOLOGY_VERSION
        guide.technique_library_version = TECHNIQUE_LIBRARY_VERSION
        missing = [section.title for section in guide.sections if not section.provenance]
        if missing:
            guide.verification_warnings.append(
                f"Sections without provenance: {', '.join(missing)}"
            )
        return guide


class CodexPatternWriter(PatternWriter):
    """Uses local Codex auth; deterministic facts remain immutable."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def refine(self, draft: PatternDraft, project: Project) -> PatternDraft:
        analysis = project.analysis
        if not analysis:
            return draft
        confirmed_evidence = []
        for region in analysis.regions:
            if region.confirmed_stitch_id and region.confirmed_stitch_id in STITCH_CATALOG:
                stitch = STITCH_CATALOG[region.confirmed_stitch_id]
                confirmed_evidence.append({
                    "provenance_label": f"region:{region.id}",
                    "source_image_id": str(region.source_image_id) if region.source_image_id else None,
                    "bounding_box": region.bounding_box.model_dump(),
                    "canonical_stitch_id": stitch.id,
                    "recipe_us": stitch.recipe_us,
                    "repeat_notes": stitch.repeat_notes,
                    "technique_summary": stitch.evidence_summary,
                })
            elif region.custom_interpretation and region.confirmed_custom_repeat_multiple:
                confirmed_evidence.append({
                    "provenance_label": f"region:{region.id}",
                    "source_image_id": str(region.source_image_id) if region.source_image_id else None,
                    "bounding_box": region.bounding_box.model_dump(),
                    "custom_recipe_us": region.custom_interpretation.normalized_recipe_us,
                    "repeat_multiple": region.confirmed_custom_repeat_multiple,
                })
        deterministic_facts = {
            "provenance_label": "deterministic:drop-shoulder-v1",
            "materials": draft.materials,
            "calculated_dimensions": draft.calculated_dimensions,
            "stitch_counts": draft.stitch_counts,
            "row_counts": draft.row_counts,
            "repeat_constraints": draft.repeat_constraints,
            "existing_checkpoints": [
                instruction for section in draft.sections for instruction in section.instructions
            ],
        }
        body = json.dumps({
            "deterministic_facts": deterministic_facts,
            "confirmed_evidence": confirmed_evidence,
            "model_id": self.settings.codex_model_id,
            "reasoning_effort": self.settings.codex_reasoning_effort,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.settings.codex_proxy_url.rstrip('/')}/compose-verify",
            data=body, headers={"content-type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.settings.codex_timeout_seconds * 2) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            draft.verification_warnings.append(
                f"Codex prose refinement was unavailable; deterministic draft retained ({type(exc).__name__})."
            )
            return DeterministicPatternWriter().refine(draft, project)
        verification = payload.get("verification", {})
        issues = [str(item) for item in verification.get("issues", [])]
        unsupported = [str(item) for item in verification.get("unsupported_claims", [])]
        composition = payload.get("composition", {})
        allowed_provenance = {"deterministic:drop-shoulder-v1"} | {
            item["provenance_label"] for item in confirmed_evidence
        }
        invalid_provenance = [
            str(section.get("title", "Untitled"))
            for section in composition.get("sections", [])
            if not section.get("provenance")
            or not set(section["provenance"]).issubset(allowed_provenance)
        ]
        fact_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", json.dumps({
            "facts": deterministic_facts, "evidence": confirmed_evidence,
        })))
        prose_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", json.dumps(composition)))
        invented_numbers = sorted(prose_numbers - fact_numbers)
        if invalid_provenance:
            issues.append(f"Invalid or missing provenance in: {', '.join(invalid_provenance)}")
        if invented_numbers:
            unsupported.append(f"Composition introduced unsupported numeric values: {', '.join(invented_numbers)}")
        if not verification.get("valid") or issues or unsupported:
            draft.verification_warnings.extend(issues + unsupported)
            draft.warnings.append("Codex composition failed verification; deterministic prose was retained.")
        else:
            draft.sections = [PatternSection.model_validate(item) for item in composition["sections"]]
            draft.assumptions = [str(item) for item in composition["assumptions"]]
            draft.warnings.extend(str(item) for item in composition["warnings"])
            draft.model_id = self.settings.codex_model_id
            draft.prompt_version = "pattern-composer-codex-v1"
        draft.reasoning_effort = self.settings.codex_reasoning_effort
        draft.verifier_model_id = self.settings.codex_model_id
        draft.ontology_version = ONTOLOGY_VERSION
        draft.technique_library_version = TECHNIQUE_LIBRARY_VERSION
        return draft

    def reconstruct(self, guide: ReconstructionGuide, project: Project) -> ReconstructionGuide:
        analysis = project.analysis
        if not analysis:
            return guide
        evidence = []
        for region, region_guide in zip(analysis.regions, guide.region_guides, strict=False):
            item = {
                "provenance_label": f"region:{region.id}",
                "source_image_id": str(region.source_image_id) if region.source_image_id else None,
                "bounding_box": region.bounding_box.model_dump(),
                "visible_cues": region.visible_cues,
                "interpretation": region_guide.stitch_interpretation,
                "alternatives": region_guide.alternatives,
                "uncertainty": region.uncertainty,
            }
            stitch = STITCH_CATALOG.get(region.confirmed_stitch_id or "")
            if stitch:
                item["confirmed_recipe_us"] = stitch.recipe_us
                item["repeat_notes"] = stitch.repeat_notes
            elif region.custom_interpretation:
                item["user_hypothesis_us"] = region.custom_interpretation.normalized_recipe_us
                item["image_alignment"] = region.custom_interpretation.image_alignment
            evidence.append(item)
        facts = {
            "category": analysis.category,
            "construction_hypothesis": analysis.proposed_construction,
            "construction_evidence": analysis.construction_evidence,
            "working_direction_hypothesis": analysis.working_direction_hypothesis,
            "visible_attributes": analysis.visible_attributes,
            "inferred_attributes": analysis.inferred_attributes,
            "uncertainty": analysis.uncertainty,
            "allowed_provenance": ["analysis:visible-attributes", "analysis:construction-hypothesis"],
        }
        body = json.dumps({
            "analysis_facts": facts,
            "region_evidence": evidence,
            "model_id": self.settings.codex_model_id,
            "reasoning_effort": self.settings.codex_reasoning_effort,
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.settings.codex_proxy_url.rstrip('/')}/reconstruct-verify",
            data=body, headers={"content-type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.settings.codex_timeout_seconds * 2) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            guide.verification_warnings.append(
                f"Codex reconstruction prose was unavailable; evidence summary retained ({type(exc).__name__})."
            )
            return DeterministicPatternWriter().reconstruct(guide, project)

        composition = payload.get("composition", {})
        verification = payload.get("verification", {})
        issues = [str(item) for item in verification.get("issues", [])]
        unsupported = [str(item) for item in verification.get("unsupported_claims", [])]
        allowed_provenance = set(facts["allowed_provenance"]) | {
            item["provenance_label"] for item in evidence
        }
        invalid = [
            str(section.get("title", "Untitled"))
            for section in composition.get("sections", [])
            if not section.get("provenance")
            or not set(section["provenance"]).issubset(allowed_provenance)
        ]
        evidence_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", json.dumps({"facts": facts, "evidence": evidence})))
        prose_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", json.dumps(composition)))
        invented_numbers = sorted(prose_numbers - evidence_numbers)
        if invalid:
            issues.append(f"Invalid or missing provenance in: {', '.join(invalid)}")
        if invented_numbers:
            unsupported.append(f"Reconstruction introduced unsupported numeric values: {', '.join(invented_numbers)}")
        if not verification.get("valid") or issues or unsupported:
            guide.verification_warnings.extend(issues + unsupported)
        else:
            guide.sections = [PatternSection.model_validate(item) for item in composition["sections"]]
            guide.assumptions = [str(item) for item in composition["assumptions"]]
            guide.uncertainties.extend(str(item) for item in composition["warnings"])
            guide.model_id = self.settings.codex_model_id
            guide.prompt_version = "reconstruction-guide-codex-v1"
        guide.reasoning_effort = self.settings.codex_reasoning_effort
        guide.verifier_model_id = self.settings.codex_model_id
        guide.ontology_version = ONTOLOGY_VERSION
        guide.technique_library_version = TECHNIQUE_LIBRARY_VERSION
        guide.uncertainties = list(dict.fromkeys(guide.uncertainties))
        return guide


def build_pattern_writer(settings: Settings, analyzer: object) -> PatternWriter:
    if settings.analysis_provider == "deterministic" or analyzer.__class__.__name__ == "DeterministicGarmentAnalyzer":
        return DeterministicPatternWriter()
    return CodexPatternWriter(settings)
