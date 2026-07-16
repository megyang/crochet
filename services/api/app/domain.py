from __future__ import annotations

import math

from .catalog import get_stitch
from .schemas import (
    DraftRequest, PatternDraft, PatternSection, Project, ReconstructionGuide,
    ReconstructionRegion, Tutorial,
    ValidationCheck, ValidationReport,
)


def _convert(value: float, source: str, target: str) -> float:
    if source == target:
        return value
    return value * 2.54 if source == "in" else value / 2.54


def _round_up_multiple(value: float, multiple: int) -> int:
    return max(multiple, math.ceil(value / multiple) * multiple)


def generate_reconstruction_guide(project: Project) -> ReconstructionGuide:
    """Build a useful evidence-led guide without authoritative garment counts."""
    analysis = project.analysis
    if not analysis:
        raise ValueError("analyze the project before building a reconstruction guide")

    region_guides: list[ReconstructionRegion] = []
    sections: list[PatternSection] = []
    tutorials: dict[str, Tutorial] = {}
    uncertainties = [item for item in [analysis.uncertainty] if item]

    for region in analysis.regions:
        provenance = [f"region:{region.id}"]
        selected = get_stitch(region.confirmed_stitch_id or "")
        alternatives: list[str] = []
        confidence = 0.0
        if selected:
            interpretation = (
                f"User-confirmed as {selected.display_name_us} (US): {selected.recipe_us}"
            )
            confidence = next((
                item.confidence for item in region.candidates
                if item.canonical_stitch_id == selected.id
            ), 1.0)
            tutorials[selected.id] = selected.tutorial
            alternatives = [
                item.display_name_us for item in region.candidates
                if item.canonical_stitch_id != selected.id
            ][:3]
        elif region.custom_interpretation:
            interpretation = (
                f"User-described stitch hypothesis: {region.custom_interpretation.normalized_recipe_us}"
            )
            confidence = region.custom_interpretation.confidence
            alternatives = [item.display_name_us for item in region.candidates][:3]
        elif region.candidates:
            likely = region.candidates[0]
            interpretation = (
                f"Likely {likely.display_name_us} (US), not yet confirmed: {likely.rationale}"
            )
            confidence = likely.confidence
            alternatives = [item.display_name_us for item in region.candidates[1:3]]
            stitch = get_stitch(likely.canonical_stitch_id)
            if stitch:
                tutorials[stitch.id] = stitch.tutorial
        else:
            interpretation = "Unknown stitch family; the visible pixels do not support a reliable match."
            uncertainties.append(f"{region.label}: no stitch candidate could be supported.")

        observation = "; ".join(region.visible_cues) or region.uncertainty or "No specific visual cues recorded."
        if region.uncertainty:
            uncertainties.append(f"{region.label}: {region.uncertainty}")
        region_guides.append(ReconstructionRegion(
            region_id=region.id,
            source_image_id=region.source_image_id,
            label=region.label,
            observation=observation,
            stitch_interpretation=interpretation,
            alternatives=alternatives,
            confidence=confidence,
            provenance=provenance,
        ))
        instructions = [
            f"Study the highlighted close-up. Visible cues: {observation}",
            interpretation,
            "Make a small swatch and compare its right side, wrong side, spacing, and drape with the close-up before using it in the garment.",
        ]
        if alternatives:
            instructions.append(f"If the swatch does not match, compare these alternatives: {', '.join(alternatives)}.")
        sections.append(PatternSection(
            title=region.label,
            instructions=instructions,
            provenance=provenance,
        ))

    construction_label = analysis.proposed_construction.replace("_", " ")
    construction_evidence = "; ".join(analysis.construction_evidence)
    sections.insert(0, PatternSection(
        title="Construction hypothesis",
        instructions=[
            f"The visible evidence suggests {construction_label} construction.",
            construction_evidence or "The photographs do not show enough seams or shaping to verify the construction family.",
            f"Probable working direction: {analysis.working_direction_hypothesis}.",
            "Treat hidden seams, the garment back, and occluded shaping as unresolved until another original photo confirms them.",
        ],
        provenance=["analysis:visible-attributes"],
    ))
    sections.append(PatternSection(
        title="How to turn this into a garment",
        instructions=[
            "Use the confirmed stitch swatches as fabric recipes, then work to physical measurements rather than guessed stitch or row counts.",
            "Compare the work with the garment photos at each transition, seam, neckline, and shaping checkpoint.",
            "Add close-up photos of hidden or ambiguous areas before deciding how those areas are constructed.",
        ],
        provenance=["analysis:construction-hypothesis"],
    ))
    return ReconstructionGuide(
        project_id=project.id,
        title=f"Visual reconstruction guide for {analysis.category.replace('_', ' ')}",
        summary=(
            "A best-effort, editable guide based on visible photo evidence. It explains likely stitches "
            "and construction without pretending that hidden details or size-specific counts are known."
        ),
        construction_hypothesis=construction_label,
        working_direction=analysis.working_direction_hypothesis,
        region_guides=region_guides,
        sections=sections,
        tutorials=list(tutorials.values()),
        assumptions=[
            "US crochet terminology is used throughout.",
            "Highlighted crops are views of original uploads, not generated evidence.",
            "Directions marked likely or possible require a swatch or another photograph to confirm.",
        ],
        uncertainties=list(dict.fromkeys(uncertainties)),
        model_id="deterministic-reconstruction-composer-v1",
    )


def validate_draft_prerequisites(project: Project, request: DraftRequest) -> ValidationReport:
    checks: list[ValidationCheck] = []
    analysis = project.analysis
    checks.append(ValidationCheck(
        code="analysis_present", passed=analysis is not None,
        message="Garment analysis is present." if analysis else "Analyze the project before drafting.",
    ))
    supported = bool(
        analysis
        and analysis.proposed_construction == "drop_shoulder"
        and analysis.capability_tier == "calculated_pattern"
        and request.sizing.construction == "drop_shoulder"
    )
    checks.append(ValidationCheck(
        code="validated_construction", passed=supported,
        message="Drop-shoulder construction is validated." if supported else
        "Only confirmed drop-shoulder construction supports calculated patterns in v1.",
    ))
    regions = analysis.regions if analysis else []
    confirmed = bool(regions) and all(
        region.confirmed_stitch_id or (
            region.freeform_stitch_name
            and region.custom_interpretation
            and region.custom_interpretation.image_alignment in {"supported", "plausible"}
            and region.confirmed_custom_repeat_multiple
        )
        for region in regions
    )
    has_freeform = any(
        region.freeform_stitch_name and not region.confirmed_custom_repeat_multiple
        for region in regions
    )
    checks.append(ValidationCheck(
        code="stitches_confirmed", passed=confirmed,
        message=("All stitch regions are confirmed." if confirmed else
                 "Map every free-form stitch description to a canonical US stitch before drafting."
                 if has_freeform else "Confirm every stitch region before drafting."),
    ))
    original_only = all(region.evidence_source == "original" for region in regions)
    checks.append(ValidationCheck(
        code="original_evidence_only", passed=original_only,
        message="All stitch evidence comes from original photographs." if original_only else
        "Inferred/cutout pixels cannot support stitch claims.",
    ))
    valid = all(check.passed for check in checks)
    return ValidationReport(
        valid=valid, publish_blocked=not valid, checks=checks,
        evidence_coverage=1.0 if confirmed and original_only else 0.0,
    )


def generate_drop_shoulder(project: Project, request: DraftRequest) -> tuple[PatternDraft | None, ValidationReport]:
    report = validate_draft_prerequisites(project, request)
    if not report.valid:
        return None, report

    gauge, sizing = request.gauge, request.sizing
    chest = _convert(sizing.chest_circumference, sizing.units, gauge.units)
    ease = _convert(sizing.desired_ease, sizing.units, gauge.units)
    body = _convert(sizing.body_length, sizing.units, gauge.units)
    sleeve = _convert(sizing.sleeve_length, sizing.units, gauge.units)
    armhole = _convert(sizing.armhole_depth, sizing.units, gauge.units)
    finished_chest = chest + ease
    panel_target = finished_chest / 2
    catalog_repeats = [
        stitch.repeat_multiple
        for region in project.analysis.regions  # type: ignore[union-attr]
        if (stitch := get_stitch(region.confirmed_stitch_id or ""))
    ]
    custom_repeats = [
        region.confirmed_custom_repeat_multiple
        for region in project.analysis.regions  # type: ignore[union-attr]
        if region.confirmed_custom_repeat_multiple
    ]
    repeat = math.lcm(request.stitch_repeat_multiple, *catalog_repeats, *custom_repeats)
    raw_panel_stitches = panel_target * gauge.stitches / gauge.measurement
    panel_stitches = _round_up_multiple(panel_target * gauge.stitches / gauge.measurement, repeat)
    actual_panel = panel_stitches * gauge.measurement / gauge.stitches
    body_rows = math.ceil(body * gauge.rows / gauge.measurement)
    armhole_rows = math.ceil(armhole * gauge.rows / gauge.measurement)
    sleeve_rows = math.ceil(sleeve * gauge.rows / gauge.measurement)

    tutorial_by_id: dict[str, Tutorial] = {}
    confirmed = []
    for region in project.analysis.regions:  # type: ignore[union-attr]
        stitch = get_stitch(region.confirmed_stitch_id or "")
        if stitch:
            confirmed.append(stitch.display_name_us)
            tutorial_by_id[stitch.id] = stitch.tutorial
        elif region.custom_interpretation and region.confirmed_custom_repeat_multiple:
            confirmed.append(
                f"Custom user-confirmed recipe: {region.custom_interpretation.normalized_recipe_us} "
                f"(repeat spans {region.confirmed_custom_repeat_multiple} foundation stitches)"
            )

    unit_label = gauge.units.value
    draft = PatternDraft(
        project_id=project.id,
        title="Original drop-shoulder pullover draft",
        materials=[f"{gauge.yarn_weight} yarn", f"{gauge.hook_size_mm:g} mm crochet hook"],
        assumptions=[
            f"Gauge measured after a {gauge.swatch_method} swatch.",
            "Front and back are equal rectangles; neck opening and sleeve circumference need wearer review.",
            f"Visible stitch regions were confirmed as: {', '.join(confirmed)}.",
        ],
        calculated_dimensions={
            f"finished_chest_{unit_label}": round(actual_panel * 2, 2),
            f"panel_width_{unit_label}": round(actual_panel, 2),
            f"body_length_{unit_label}": round(body_rows * gauge.measurement / gauge.rows, 2),
            "raw_panel_stitches": round(raw_panel_stitches, 3),
            "panel_stitch_rounding_delta": round(panel_stitches - raw_panel_stitches, 3),
        },
        stitch_counts={"front_panel": panel_stitches, "back_panel": panel_stitches},
        row_counts={"body": body_rows, "armhole_depth": armhole_rows, "sleeve_length": sleeve_rows},
        repeat_constraints={
            "body_stitch_multiple": repeat,
            "requested_stitch_multiple": request.stitch_repeat_multiple,
            "edge_stitches": 0,
        },
        sections=[
            PatternSection(
                title="Front and back panels",
                instructions=[
                    f"Make two panels, each {panel_stitches} stitches wide and {body_rows} rows long.",
                    f"The raw panel count was {raw_panel_stitches:.2f}; it was rounded up by "
                    f"{panel_stitches - raw_panel_stitches:.2f} stitches to a multiple of {repeat}. "
                    "This v1 module uses zero additional edge stitches; verify drape against your swatch.",
                ],
                provenance=["user gauge", "user sizing and ease", "drop-shoulder-calculator-v1"],
            ),
            PatternSection(
                title="Assembly checkpoint",
                instructions=[
                    f"Mark {armhole_rows} rows down from each shoulder for the armhole.",
                    "Pin-fit the panels before seaming; choose the neck opening and sleeve width on the wearer.",
                ],
                provenance=["user armhole depth", "drop-shoulder-calculator-v1"],
            ),
        ],
        tutorials=list(tutorial_by_id.values()),
        warnings=["This is an editable draft, not a reconstruction of an original designer pattern."],
        model_id="deterministic-pattern-composer-v1",
    )
    report.checks.extend([
        ValidationCheck(code="repeat_multiple", passed=panel_stitches % repeat == 0,
                        message="Panel stitch count satisfies the requested repeat."),
        ValidationCheck(code="positive_counts", passed=panel_stitches > 0 and body_rows > 0,
                        message="All calculated stitch and row counts are positive."),
    ])
    report.valid = all(check.passed for check in report.checks)
    report.publish_blocked = not report.valid
    return draft, report
