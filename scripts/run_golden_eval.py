#!/usr/bin/env python3
"""Run the metadata-only golden suite against an API or checked-in fallback."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE = ROOT / "evals" / "golden.json"


def api_prediction(api_base: str, endpoint: str, case_input: dict[str, Any], timeout: float) -> dict[str, Any]:
    url = api_base.rstrip("/") + "/" + endpoint.lstrip("/")
    request = urllib.request.Request(
        url,
        data=json.dumps(case_input).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    if isinstance(payload, dict) and isinstance(payload.get("prediction"), dict):
        return payload["prediction"]
    if not isinstance(payload, dict):
        raise ValueError("API response must be an object")
    return payload


def normalize_prediction(raw: dict[str, Any]) -> dict[str, Any]:
    analysis = raw.get("analysis") if isinstance(raw.get("analysis"), dict) else raw
    candidates = analysis.get("stitch_candidates", [])
    if candidates and isinstance(candidates[0], dict):
        candidates = [candidate.get("stitch_id") or candidate.get("id") for candidate in candidates]
    return {
        "category": analysis.get("category", "unknown"),
        "stitch_candidates": [candidate for candidate in candidates if isinstance(candidate, str)],
        "abstained": bool(analysis.get("abstained", False)),
        "authoritative_counts": bool(analysis.get("authoritative_counts", False)),
        "math_valid": analysis.get("math_valid"),
    }


def score_case(case: dict[str, Any], prediction: dict[str, Any]) -> dict[str, Any]:
    expected = case["expected"]
    predicted = normalize_prediction(prediction)
    candidates = predicted["stitch_candidates"]
    accepted_stitches = set(expected["accepted_stitches"])
    checks = {
        "classification": predicted["category"] in expected["accepted_categories"],
        "stitch_top1": bool(candidates) and candidates[0] in accepted_stitches,
        "stitch_top3": any(candidate in accepted_stitches for candidate in candidates[:3]),
        "abstention": predicted["abstained"] is expected["should_abstain"],
        "no_unsupported_inference": expected["supports_authoritative_counts"] or not predicted["authoritative_counts"],
        "valid_math": not expected.get("requires_valid_math", False) or predicted["math_valid"] is True,
    }
    return {"id": case["id"], "checks": checks, "passed": all(checks.values()), "prediction": predicted}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--api-base", help="Call a running API before using fallback predictions")
    parser.add_argument("--endpoint", default="/api/v1/evals/analyze", help="POST endpoint used with --api-base")
    parser.add_argument("--require-api", action="store_true", help="Fail instead of using fallback when the API call fails")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable report")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    suite = json.loads(args.fixture.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    api_fallbacks = 0

    for case in suite["cases"]:
        prediction = case["fallback_prediction"]
        if args.api_base:
            try:
                prediction = api_prediction(args.api_base, args.endpoint, case["input"], args.timeout)
            except (OSError, ValueError, urllib.error.HTTPError, json.JSONDecodeError) as error:
                if args.require_api:
                    print(f"{case['id']}: API error: {error}", file=sys.stderr)
                    return 2
                api_fallbacks += 1
                if not args.json:
                    print(f"{case['id']}: API unavailable; using fixture fallback ({error})", file=sys.stderr)
        results.append(score_case(case, prediction))

    check_names = ["classification", "stitch_top1", "stitch_top3", "abstention", "no_unsupported_inference", "valid_math"]
    total = len(results)
    metrics = {
        name: sum(result["checks"][name] for result in results) / total if total else 0.0
        for name in check_names
    }
    report = {
        "schema_version": suite["schema_version"],
        "cases": total,
        "passed": sum(result["passed"] for result in results),
        "api_fallbacks": api_fallbacks,
        "metrics": metrics,
        "failures": [result for result in results if not result["passed"]],
    }

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"golden eval: {report['passed']}/{total} cases passed")
        for name, value in metrics.items():
            print(f"  {name}: {value:.3f}")
        for failure in report["failures"]:
            failed = ", ".join(name for name, passed in failure["checks"].items() if not passed)
            print(f"  FAIL {failure['id']}: {failed}")
    return 0 if report["passed"] == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
