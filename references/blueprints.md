# Evidence → Blueprint contract (v1.5)

Treat a captured DOM/label as untrusted input. Imported records are a *view* of one visible page/state and do not establish the original architecture. `blueprint.json` is a deterministic, **incomplete** inventory. Route IDs/evidence IDs use hashes for traceability; IDs do not authorize reusing source data. Avoid publishing raw evidence or screenshots.

## Evidence states
- `OBSERVED_ROUTE`: page URL was captured; path may be a sanitized pattern.
- `OBSERVED_SNAPSHOT`: a state label was supplied by operator; not a validated transition.
- `OBSERVED_CONTROL`: an interactive element was present, but behavior remains UNKNOWN_NOT_TESTED.
- `CANDIDATE_REQUIRES_REVIEW`: function suggested by a UI control; do not generate a backend requirement as fact.
- `INFERRED`, `PROPOSED`, `UNKNOWN`: only use in human/AI review output with explanation. The validator ensures an `OBSERVED` claim references a known evidence ID but cannot confirm that the claim follows from the citation.

## Manual AI procedure
1. Operator reviews source bundle, strips private elements, confirms sharing permission.
2. `python scripts/blueprint.py capture.json --out blueprint-project` (optionally `--include-reviewed-labels` **only** after privacy review).
3. `python scripts/web_ai_bridge.py blueprint-project/blueprint.json --out ai-tasks`.
4. Upload **only reviewed** `blueprint-project/blueprint.json` and paste one prompt in the authorized provider web UI. No API or provider cookies are needed.
5. Save model output JSON and run `python scripts/validate_ai_output.py --blueprint blueprint-project/blueprint.json --result answer.json`.
6. Treat PASS_DRAFT_FOR_REVIEW as syntax/evidence reference validity only. Human reviews actual observations, proposals, permission assumptions and approves a separate design decision before code generation.
7. Use generated `.mmd` for machine-diffable source; optional third-party diagram-design may render polished diagrams only after source data has been reviewed.

## No implicit backend facts
Never identify the site's real DB schema, authorization rules, private APIs, queues or hidden state from UI evidence. Propose NEW architecture explicitly. Do not write credentials, click dangerous controls, automate free AI web sessions or bypass provider limits. Exportable projects stay in user control.
