from app.catalog import (
    ONTOLOGY_VERSION, STITCH_CATALOG, TECHNIQUE_LIBRARY_VERSION, retrieve_techniques,
)


def test_runtime_catalog_matches_the_v1_domain_ontology() -> None:
    assert ONTOLOGY_VERSION == "crochet-ontology-v1"
    assert TECHNIQUE_LIBRARY_VERSION == "technique-library-v1"
    assert set(STITCH_CATALOG) == {
        "us.chain", "us.slip_stitch", "us.single_crochet", "us.half_double_crochet",
        "us.double_crochet", "us.treble_crochet", "us.front_post_double_crochet",
        "us.back_post_double_crochet", "us.shell", "us.cluster", "us.bobble",
        "us.puff", "us.popcorn", "us.granny_cluster", "us.pineapple_lace",
        "us.mesh", "us.ribbing",
    }
    for stitch in STITCH_CATALOG.values():
        assert stitch.evidence.library_version == TECHNIQUE_LIBRARY_VERSION
        assert stitch.tutorial.url.startswith(("https://www.youtube.com/", "https://www.craftyarncouncil.com/"))


def test_deterministic_retrieval_surfaces_confusable_textures() -> None:
    ids = {item.id for item in retrieve_techniques(["elongated loops form a soft oval bump"])}
    assert "us.puff" in ids
    ids = {item.id for item in retrieve_techniques(["three completed double crochets in one chain space"])}
    assert "us.granny_cluster" in ids
