from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .schemas import TechniqueEvidence, Tutorial, TutorialSegment


@dataclass(frozen=True)
class StitchDefinition:
    id: str
    display_name_us: str
    repeat_multiple: int
    aliases: tuple[str, ...]
    visual_cues: tuple[str, ...]
    common_confusions: tuple[str, ...]
    recipe_us: str
    repeat_notes: str
    evidence_summary: str
    tutorial: Tutorial
    evidence: TechniqueEvidence


def _load_catalog() -> tuple[str, str, dict[str, StitchDefinition]]:
    path = Path(__file__).with_name("data") / "technique-evidence.v1.json"
    payload = json.loads(path.read_text())
    version = str(payload["version"])
    ontology_version = str(payload["ontology_version"])
    definitions: dict[str, StitchDefinition] = {}
    for raw in payload["techniques"]:
        segments = [TutorialSegment.model_validate(item) for item in raw["tutorial_segments"]]
        evidence = TechniqueEvidence(
            id=raw["id"],
            aliases=raw["aliases"],
            visual_cues=raw["visual_cues"],
            common_confusions=raw["common_confusions"],
            recipe_us=raw["recipe_us"],
            repeat_notes=raw["repeat_notes"],
            evidence_summary=raw["evidence_summary"],
            source_status=raw["source_status"],
            tutorial_segments=segments,
            library_version=version,
        )
        first = segments[0] if segments else None
        tutorial = Tutorial(
            canonical_stitch_id=raw["id"],
            title=first.title if first else f"{raw['display_name_us']} terminology",
            url=first.timestamp_url if first else "https://www.craftyarncouncil.com/standards/crochet-abbreviations",
            publisher=first.creator if first else "Craft Yarn Council",
            technique_evidence_id=raw["id"],
            timestamp_seconds=first.start_seconds if first else None,
        )
        definitions[raw["id"]] = StitchDefinition(
            id=raw["id"], display_name_us=raw["display_name_us"],
            repeat_multiple=raw["repeat_multiple"], aliases=tuple(raw["aliases"]),
            visual_cues=tuple(raw["visual_cues"]),
            common_confusions=tuple(raw["common_confusions"]),
            recipe_us=raw["recipe_us"], repeat_notes=raw["repeat_notes"],
            evidence_summary=raw["evidence_summary"], tutorial=tutorial, evidence=evidence,
        )
    return version, ontology_version, definitions


TECHNIQUE_LIBRARY_VERSION, ONTOLOGY_VERSION, STITCH_CATALOG = _load_catalog()


def get_stitch(stitch_id: str) -> StitchDefinition | None:
    return STITCH_CATALOG.get(stitch_id)


def retrieve_techniques(cues: list[str], limit: int = 6) -> list[StitchDefinition]:
    """Deterministic lexical retrieval; model judgment happens only after this shortlist."""
    tokens = {token.strip(".,:;()[]").lower() for cue in cues for token in cue.split() if len(token) > 2}
    scored: list[tuple[int, str, StitchDefinition]] = []
    for stitch in STITCH_CATALOG.values():
        text = " ".join((*stitch.aliases, *stitch.visual_cues, *stitch.common_confusions)).lower()
        score = sum(1 for token in tokens if token in text)
        scored.append((score, stitch.id, stitch))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:limit]]
