# Check levels and acceptance

Machine checks: JSON Schema, unique IDs, valid refs/ownership, mode separation,
evidence digests, supported alias/name/static-relation macros, DFD endpoint/process
rules, trust crossings/controls, SVG safety/accessibility, browser text bounds,
minimum text size, typed node/label overlaps, output hashes and review freshness.
The view plan must enumerate all selected views, one question per view, with an
explicit decomposition axis for multiple views. Visual strategy must match kind.
The agent evaluates whether questions and splits are useful; no node-count formula
is claimed to determine an optimal number of diagrams.

Agent checks: read actual screenshots at native size, verify labels/line routes,
symbols, hierarchy, density, readable fonts and meaningful grouping. Confirm
behavioral consistency among sequence/state/activity and access consistency among
security hints/DFD/deployment. Inspect source evidence for sampled critical facts.

Native render success is not a proof of UML semantics. The scripts do not formally
parse all messages/guards/cardinalities, prove behavior across views, establish
production behavior, or detect every native glyph collision. Report these under
`not_checked`; do not broaden an alias check into a complete consistency claim.
DFD child views name `decomposition_of` and `parent_process`, declare boundary
inputs/outputs, and must balance actual external flows with the parent process.
These data-name checks do not prove arbitrary semantic equivalence.

Generated coverage requires machine checks and a fresh screenshot attestation.
`review --verdict pass` records an actual review note and SVG/PNG hashes. Changing
source, theme, compiler or artifacts invalidates prior acceptance. Packaging fails
when checks are missing. Browser failure produces useful previews only when
explicitly requested; `visual-review-not-run` must never become a fabricated PASS.

Revisions: at most three automatic attempts for the same unresolved problem. Keep
failed sources and failure details reviewable, without deleting engineering
relationships just to reduce layout complexity.

V3 also requires offline navigation tests: Context entry, exact ID cross-links, breadcrumb/history, search/highlight, keyboard selection and both hint toggles. For ArchCoder workspaces run archcoder.py browser-check --mode MODE; preserve failures in validation/interactive.json. Legacy bundles use tests/browser_v3.py. The source check rejects cyclic parent views and process-local cross-process claims.

## Drawing review

Before accepting each view, check its type-specific scope and its standalone exports:
- Title identifies diagram type and scope, including deployment environment.
- Elements have names, explicit abstraction types, responsibilities and applicable technologies.
- Abbreviations/code names and all meaningful colors, shapes, icons, borders and sizes are explained.
- Relationships have specific labels matching their direction and applicable protocols.
- Arrowheads and line styles have an explicit, consistent meaning; dashed does not imply async by default.
- Legend and omission notes survive export without relying on the interactive detail panel.
- Context/landscape retain system-level scope; containers show logical apps/stores; deployment maps instances.
- Components stay inside one container; code views focus on one component; dynamics select one scenario.
- Slices preserve identity and navigation to the wider view, with crosscutting omissions stated.

These are semantic/visual agent checks, not claims of automatic type or legend verification.

## ArchCoder review acceptance

A valid diagram package is separate from a valid implementation conclusion. Check persistent
references, local label mapping, immutable baseline identity, pair-specific correspondence,
requirement criteria, evidence and review rationale. Automatic structural equality stays unknown.
Stale code/model inputs invalidate current applicability; saved HTML retains its baseline facts.
Browser review covers both modes, local/relationship selection, clipboard fallback, feedback export,
opposite-only items, cross-mode deep links, history, theme and temporary previews.
