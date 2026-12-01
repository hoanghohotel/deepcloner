# Access Strategy Contract — DeepCloner v1.3.0

## Decision tree
1. Confirm website ownership/permissions, allowed content, intended clone mode and sensitive-data boundaries.
2. Use `access_assess.mjs` optionally to report an initial navigation result, **not** proof of permission.
3. If public inspection is permitted, use existing passive capture with rate and page budgets.
4. If user login is required, offer local interactive login. Never request credentials inside the AI conversation or reuse the personal default browser profile.
5. If automation is blocked or forbidden, STOP automated interaction. Offer **manual assisted capture** using `extension/`, owner-provided official export, or screenshot-guided Foundation Mode where permitted.
6. If the owner forbids copying, do not capture or replicate restricted resources; produce only allowed high-level analysis.

## Companion behavior
- Manual trigger; per-page and per-state evidence. Default is no visible text and no screenshot.
- Extracts selected visible element geometry/styles, font descriptors, and resource URL metadata without query strings.
- Does NOT extract all CSS source, full JavaScript, passwords or hidden app state; popup must be opened manually before capture.
- Source JSON may still contain private content in paths, CSS or visible text. Review and redact before AI upload; data is NOT automatically transferred.
- Load as Chrome/Edge unpacked extension from the installed skill `extension/` directory. Browser extension platforms may restrict use on browser internal pages.
- The extension is not a way to circumvent a site's access rules.

## Evidence schema
- Automated: `capture.mjs` output, record browser engine, route/state, viewport, assessment status and actual collection limits.
- Assisted: `kind:deepcloner-browser-capture`, `schemaVersion:1`, page URL stripped of query, elements and font descriptors, resource metadata, optional locally saved screenshot.
- Offline HAR: import metadata only; do not retain sensitive headers, bodies, cookies, query params. Source HAR remains sensitive.
- If source is only screenshots, mark measurement and behavior fields INFERRED/UNKNOWN.

## Quality policy
- No unobserved popup or custom mobile nav invented in Full/Selective mode.
- Foundation supports explicitly labeled extrapolation.
- Missing or blocked routes remain BLOCKED/PARTIAL, not VERIFIED.
- Verified requires evidence quality check beyond any manifest-file existence verifier.
