import json

from app.analyzer import CodexGarmentAnalyzer, build_analyzer
from app.config import Settings


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def test_codex_proxy_analysis_is_canonicalized(monkeypatch) -> None:
    payload = {
        "category": "cardigan",
        "proposed_construction": "unknown",
        "capability_tier": "calculated_pattern",
        "image_quality": "usable",
        "image_quality_feedback": ["One region is visible."],
        "regions": [{
            "label": "body",
            "bounding_box": {"x": 0.1, "y": 0.1, "width": 0.5, "height": 0.5},
            "candidates": [
                {"canonical_stitch_id": "us.double_crochet", "display_name_us": "untrusted",
                 "confidence": 0.7, "rationale": "visible posts"},
                {"canonical_stitch_id": "invented.stitch", "display_name_us": "invented",
                 "confidence": 0.3, "rationale": "invalid"},
            ],
            "uncertainty": "Side seam is hidden.",
        }],
        "visible_attributes": ["body fabric"],
        "inferred_attributes": [],
        "confidence": 0.6,
        "uncertainty": "Construction is unclear.",
    }
    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: FakeResponse(payload))
    analyzer = CodexGarmentAnalyzer(Settings(analysis_provider="codex"))
    result = analyzer.analyze(b"image", "image/jpeg", "cardigan.jpg")

    assert result.model_id == "gpt-5.6-sol"
    assert result.reasoning_effort == "medium"
    assert result.ontology_version == "crochet-ontology-v1"
    assert result.technique_library_version == "technique-library-v1"
    assert result.capability_tier == "analysis_only"
    assert len(result.regions[0].candidates) == 1
    candidate = result.regions[0].candidates[0]
    assert candidate.display_name_us == "Double crochet (US)"
    assert candidate.tutorial is not None
    assert candidate.technique_evidence_id == "us.double_crochet"
    assert result.regions[0].evidence_source == "original"


def test_provider_routing() -> None:
    assert type(build_analyzer(Settings(analysis_provider="codex"))).__name__ == "CodexGarmentAnalyzer"
    assert type(build_analyzer(Settings(analysis_provider="deterministic"))).__name__ == "DeterministicGarmentAnalyzer"
