from fastapi.testclient import TestClient
from uuid import UUID

from app.config import Settings
from app.analyzer import DeterministicGarmentAnalyzer
from app.main import create_app
from app.schemas import CustomStitchInterpretation, RepeatSpanOption


class RecheckingAnalyzer(DeterministicGarmentAnalyzer):
    def reanalyze_region(self, image, content_type, filename, region, description):
        return CustomStitchInterpretation(
            image_alignment="plausible",
            normalized_recipe_us="dc in next stitch, ch 1, skip 1 stitch, dc in next stitch",
            evidence="Visible open spaces plausibly alternate with double-crochet posts.",
            confidence=0.72,
            repeat_options=[
                RepeatSpanOption(repeat_multiple=2, explanation="Adjacent repeats share the boundary dc."),
                RepeatSpanOption(repeat_multiple=3, explanation="Each written unit owns both boundary dc stitches."),
            ],
            assumptions=["The ending dc may begin the next repeat."],
            model_id="test-rechecker",
        )


def client() -> TestClient:
    return TestClient(create_app(settings=Settings(analysis_provider="deterministic")))


def create_and_analyze(api: TestClient, filename: str = "drop-shoulder-pullover.jpg") -> dict:
    created = api.post(
        "/api/v1/projects",
        files={"image": (filename, b"not-real-pixels-but-nonempty", "image/jpeg")},
    )
    assert created.status_code == 201
    project_id = created.json()["id"]
    analyzed = api.post(f"/api/v1/projects/{project_id}/analyze")
    assert analyzed.status_code == 200
    return analyzed.json()


def test_complete_supported_flow_and_math() -> None:
    api = client()
    project = create_and_analyze(api)
    assert project["analysis"]["capability_tier"] == "calculated_pattern"
    assert project["analysis"]["model_id"] == "deterministic-fallback-v1"
    region = project["analysis"]["regions"][0]
    confirmed = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region['id']}/confirm",
        json={"canonical_stitch_id": region["candidates"][0]["canonical_stitch_id"]},
    )
    assert confirmed.status_code == 200
    response = api.post(
        f"/api/v1/projects/{project['id']}/draft",
        headers={"Idempotency-Key": "draft-one"},
        json={
            "gauge": {"stitches": 16, "rows": 12, "measurement": 4, "units": "in",
                      "yarn_weight": "worsted", "hook_size_mm": 5},
            "sizing": {"units": "in", "chest_circumference": 36, "desired_ease": 4,
                       "body_length": 22, "sleeve_length": 18, "armhole_depth": 8,
                       "construction": "drop_shoulder"},
            "stitch_repeat_multiple": 4,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["validation"]["valid"] is True
    assert payload["draft"]["stitch_counts"]["front_panel"] == 80
    assert payload["draft"]["row_counts"]["body"] == 66
    assert payload["draft"]["ontology_version"] == "crochet-ontology-v1"
    assert payload["draft"]["technique_library_version"] == "technique-library-v1"
    assert payload["draft"]["verifier_model_id"] == "deterministic-pattern-verifier-v1"
    assert all(section["provenance"] for section in payload["draft"]["sections"])
    repeated = api.post(
        f"/api/v1/projects/{project['id']}/draft",
        headers={"Idempotency-Key": "draft-one"},
        json={
            "gauge": {"stitches": 99, "rows": 99, "measurement": 4, "units": "in",
                      "yarn_weight": "other", "hook_size_mm": 2},
            "sizing": {"units": "in", "chest_circumference": 10, "desired_ease": 0,
                       "body_length": 10, "sleeve_length": 10, "armhole_depth": 2},
        },
    )
    assert repeated.json()["draft"]["id"] == payload["draft"]["id"]


def test_draft_blocked_for_unsupported_or_unconfirmed_project() -> None:
    api = client()
    project = create_and_analyze(api, "mystery-item.jpg")
    response = api.post(
        f"/api/v1/projects/{project['id']}/draft",
        json={
            "gauge": {"stitches": 16, "rows": 12, "units": "in",
                      "yarn_weight": "DK", "hook_size_mm": 4},
            "sizing": {"units": "in", "chest_circumference": 36, "desired_ease": 2,
                       "body_length": 20, "sleeve_length": 18, "armhole_depth": 8},
        },
    )
    assert response.status_code == 200
    assert response.json()["draft"] is None
    assert response.json()["validation"]["publish_blocked"] is True


def test_unsupported_construction_still_builds_reconstruction_guide() -> None:
    api = client()
    project = create_and_analyze(api, "mystery-dress.jpg")
    assert project["analysis"]["capability_tier"] == "analysis_only"
    response = api.post(
        f"/api/v1/projects/{project['id']}/reconstruction",
        headers={"Idempotency-Key": "guide-one"},
    )
    assert response.status_code == 200
    guide = response.json()["guide"]
    assert guide["construction_hypothesis"] == "unknown"
    assert guide["region_guides"][0]["source_image_id"] == project["source_images"][0]["id"]
    assert guide["region_guides"][0]["stitch_interpretation"].startswith("Likely")
    assert all(section["provenance"] for section in guide["sections"])
    assert guide["schema_version"] == "1.4"
    assert not any(
        key in guide for key in ("stitch_counts", "row_counts", "calculated_dimensions")
    )
    repeated = api.post(
        f"/api/v1/projects/{project['id']}/reconstruction",
        headers={"Idempotency-Key": "guide-one"},
    )
    assert repeated.json()["guide"]["id"] == guide["id"]


def test_upload_validation_and_create_idempotency() -> None:
    api = client()
    headers = {"Idempotency-Key": "same-upload"}
    first = api.post("/api/v1/projects", headers=headers,
                     files={"image": ("a.jpg", b"abc", "image/jpeg")})
    second = api.post("/api/v1/projects", headers=headers,
                      files={"image": ("different.jpg", b"xyz", "image/jpeg")})
    assert first.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    bad = api.post("/api/v1/projects", files={"image": ("a.txt", b"abc", "text/plain")})
    assert bad.status_code == 415


def test_project_accepts_up_to_five_original_images_with_roles() -> None:
    api = client()
    response = api.post(
        "/api/v1/projects",
        files=[
            ("images", ("front.jpg", b"front", "image/jpeg")),
            ("images", ("stitch.jpg", b"close", "image/jpeg")),
            ("images", ("seam.png", b"seam", "image/png")),
        ],
        data={"roles": ["garment", "stitch_closeup", "seam"]},
    )
    assert response.status_code == 201
    project = response.json()
    assert len(project["source_images"]) == 3
    assert [item["role"] for item in project["source_images"]] == [
        "garment", "stitch_closeup", "seam"
    ]
    analyzed = api.post(f"/api/v1/projects/{project['id']}/analyze")
    assert analyzed.status_code == 200
    region = analyzed.json()["analysis"]["regions"][0]
    assert region["source_image_id"] == project["source_images"][0]["id"]

    too_many = api.post(
        "/api/v1/projects",
        files=[("images", (f"{index}.jpg", b"x", "image/jpeg")) for index in range(6)],
    )
    assert too_many.status_code == 422


def test_confirmation_must_be_allowlisted_ranked_candidate() -> None:
    api = client()
    project = create_and_analyze(api)
    region_id = project["analysis"]["regions"][0]["id"]
    response = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region_id}/confirm",
        json={"canonical_stitch_id": "us.pineapple_lace"},
    )
    assert response.status_code == 422


def test_freeform_stitch_correction_is_saved_but_blocks_drafting() -> None:
    api = client()
    project = create_and_analyze(api)
    region_id = project["analysis"]["regions"][0]["id"]
    corrected = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region_id}/confirm",
        json={"freeform_stitch_name": "Maybe a linked shell with front-post ridges"},
    )
    assert corrected.status_code == 200
    region = corrected.json()["analysis"]["regions"][0]
    assert region["freeform_stitch_name"] == "Maybe a linked shell with front-post ridges"
    assert region["confirmed_stitch_id"] is None
    assert corrected.json()["status"] == "needs_confirmation"

    response = api.post(
        f"/api/v1/projects/{project['id']}/draft",
        json={
            "gauge": {"stitches": 16, "rows": 12, "units": "in",
                      "yarn_weight": "worsted", "hook_size_mm": 5},
            "sizing": {"units": "in", "chest_circumference": 36, "desired_ease": 4,
                       "body_length": 22, "sleeve_length": 18, "armhole_depth": 8},
        },
    )
    validation = response.json()["validation"]
    assert validation["publish_blocked"] is True
    assert "free-form" in next(
        check["message"] for check in validation["checks"] if check["code"] == "stitches_confirmed"
    )

    candidate_id = project["analysis"]["regions"][0]["candidates"][0]["canonical_stitch_id"]
    canonical = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region_id}/confirm",
        json={"canonical_stitch_id": candidate_id},
    )
    assert canonical.json()["analysis"]["regions"][0]["freeform_stitch_name"] is None
    assert canonical.json()["status"] == "ready_to_draft"


def test_rechecked_custom_recipe_can_drive_math_after_repeat_confirmation() -> None:
    api = TestClient(create_app(
        settings=Settings(analysis_provider="deterministic"),
        analyzer=RecheckingAnalyzer(),
    ))
    project = create_and_analyze(api)
    region_id = project["analysis"]["regions"][0]["id"]
    rechecked = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region_id}/reanalyze",
        json={"freeform_stitch_name": "dc, ch 1, skip 1 stitch, dc"},
    )
    assert rechecked.status_code == 200
    interpretation = rechecked.json()["analysis"]["regions"][0]["custom_interpretation"]
    assert interpretation["image_alignment"] == "plausible"
    assert {option["repeat_multiple"] for option in interpretation["repeat_options"]} == {2, 3}

    rejected = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region_id}/confirm-custom-repeat",
        json={"repeat_multiple": 4},
    )
    assert rejected.status_code == 422
    confirmed = api.post(
        f"/api/v1/projects/{project['id']}/regions/{region_id}/confirm-custom-repeat",
        json={"repeat_multiple": 2},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "ready_to_draft"

    drafted = api.post(
        f"/api/v1/projects/{project['id']}/draft",
        json={
            "gauge": {"stitches": 16, "rows": 12, "units": "in",
                      "yarn_weight": "worsted", "hook_size_mm": 5},
            "sizing": {"units": "in", "chest_circumference": 36, "desired_ease": 4,
                       "body_length": 22, "sleeve_length": 18, "armhole_depth": 8},
        },
    )
    assert drafted.status_code == 200
    assert drafted.json()["validation"]["valid"] is True
    assert drafted.json()["draft"]["repeat_constraints"]["body_stitch_multiple"] == 2
    assert "Custom user-confirmed recipe" in drafted.json()["draft"]["assumptions"][2]


def test_nonpositive_finished_circumference_is_rejected() -> None:
    api = client()
    project = create_and_analyze(api)
    response = api.post(
        f"/api/v1/projects/{project['id']}/draft",
        json={
            "gauge": {"stitches": 16, "rows": 12, "units": "in",
                      "yarn_weight": "worsted", "hook_size_mm": 5},
            "sizing": {"units": "in", "chest_circumference": 36, "desired_ease": -36,
                       "body_length": 22, "sleeve_length": 18, "armhole_depth": 8},
        },
    )
    assert response.status_code == 422


def test_capability_and_original_evidence_are_publish_blockers() -> None:
    for mutation in ("capability", "evidence"):
        api = client()
        payload = create_and_analyze(api)
        stored = api.app.state.repository.get_project(UUID(payload["id"]))
        assert stored and stored.analysis
        region = stored.analysis.regions[0]
        region.confirmed_stitch_id = region.candidates[0].canonical_stitch_id
        if mutation == "capability":
            stored.analysis.capability_tier = "analysis_only"
        else:
            stored.analysis.regions[0].evidence_source = "inferred"
        api.app.state.repository.save_project(stored)
        response = api.post(
            f"/api/v1/projects/{payload['id']}/draft",
            json={
                "gauge": {"stitches": 16, "rows": 12, "units": "in",
                          "yarn_weight": "worsted", "hook_size_mm": 5},
                "sizing": {"units": "in", "chest_circumference": 36, "desired_ease": 4,
                           "body_length": 22, "sleeve_length": 18, "armhole_depth": 8},
            },
        )
        assert response.status_code == 200
        assert response.json()["validation"]["publish_blocked"] is True


def test_catalog_repeat_and_mixed_units_are_enforced() -> None:
    api = client()
    payload = create_and_analyze(api)
    stored = api.app.state.repository.get_project(UUID(payload["id"]))
    assert stored and stored.analysis
    stored.analysis.regions[0].confirmed_stitch_id = "us.pineapple_lace"
    api.app.state.repository.save_project(stored)
    response = api.post(
        f"/api/v1/projects/{payload['id']}/draft",
        json={
            "gauge": {"stitches": 16, "rows": 12, "measurement": 4, "units": "in",
                      "yarn_weight": "sport", "hook_size_mm": 4},
            "sizing": {"units": "cm", "chest_circumference": 91.44,
                       "desired_ease": 10.16, "body_length": 55.88,
                       "sleeve_length": 45.72, "armhole_depth": 20.32},
            "stitch_repeat_multiple": 5,
        },
    )
    assert response.status_code == 200
    draft = response.json()["draft"]
    assert draft["repeat_constraints"]["body_stitch_multiple"] == 60
    assert draft["stitch_counts"]["front_panel"] % 60 == 0
    assert draft["row_counts"]["body"] == 66
    assert draft["calculated_dimensions"]["panel_stitch_rounding_delta"] >= 0
