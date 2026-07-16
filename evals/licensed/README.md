# Licensed photographic evaluation suite

This directory is intentionally metadata-only until self-owned, licensed, or
public-domain crochet closeups are available. Do not add scraped tutorial frames
or third-party garment photographs.

The release target is at least 60 supported-stitch closeups plus 20 deliberately
ambiguous/confusing examples. Each asset must include:

- a stable asset ID and relative local path;
- license/ownership evidence and attribution requirements;
- one or more acceptable canonical US stitch IDs;
- source-image regions and genuine ambiguity notes;
- whether the expected behavior is classification or abstention; and
- construction labels only when independently known.

Run `python3 scripts/validate_licensed_eval.py` to verify the manifest. The
validator fails release mode until the 60/20 coverage target is met; ordinary
development mode reports the remaining fixture debt without pretending empty
coverage is a pass.
