---
name: visual-qa
description: Exercise and visually inspect the crochet web application's upload, progress, source-image annotation, pan/zoom, stitch confirmation, sizing, pattern editor, and responsive states. Use after frontend or contract changes and before declaring an end-to-end milestone complete.
---

# Visual QA

1. Start the local stack and confirm API health before opening the web app.
2. Exercise the critical path in [references/checklist.md](references/checklist.md) at desktop and narrow mobile widths.
3. Use a repository fixture or a self-owned image. Do not upload private third-party images.
4. Inspect overlays against the original image, keyboard navigation, focus visibility, loading/error/empty states, text overflow, and form validation.
5. Capture screenshots for failures and report route, viewport, input, expected behavior, actual behavior, and reproduction steps.
6. Run automated frontend tests after visual inspection; do not treat snapshots as proof that interactions work.
