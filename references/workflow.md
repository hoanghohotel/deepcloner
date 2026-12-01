# DeepCloner operating playbook

## Route/state graph
Start at URL, follow in-scope observed navigation breadth-first. Separate route, query variant, account state, tab, filter, pagination and overlay. Do not generate URL guesses as observed pages. For each route: scan all screen sections with incremental scrolling, honor virtualized lists and next/load-more; record observed totals, unique item identifiers or names, and exhaustion criterion. Stop on bounded authorized limits and report not exhaustive where applicable.

## Popup exploration
Build a trigger list (buttons, kmenus, icon-only buttons, ellipses, cards, context actions). Prioritize safe click/hover/focus interactions. Before any interaction, determine whether it could delete, charge, publish, upload, send or change user data. If unsafe, don't click. On popup open: capture exact visible copy, font, controls, dimensions, overlay/backdrop, z-index, animation, accessible role, focus, Escape/outside close and nested states. If inaccessible, record a trace/screenshot and `BLOCKED_UNOBSERVED`, not guessed design.

## Reconstruction decision tree
1. Is it observed? If no, don't invent.
2. Does authorized asset exist? If yes, use original with provenance.
3. Does JS/CSS rely on incompatible runtime? Extract observed behavior; reuse only licensed, compatible code.
4. Does mobile show different navigation? Reproduce exactly; no unsolicited accessibility or UX features that visibly alter reference; retain essential underlying accessibility safely.
5. Is there a visual mismatch? Compare at stable same state, iterate; no unsupported '95% identical' claim.

## Priority
Global fonts/style reset/icon system → shared shell → route body and content inventory → overlays → interaction flows → mobile/tablet → cross-browser → regression.

## Security and performance
Use authorized page access only. Restrict host traversal to target and explicitly in-scope domains. Avoid unrestricted deep crawling, credential extraction, private endpoint probing or scraping data beyond consent. Rate-limit browsing to avoid load. Save only needed screenshots and non-sensitive metadata. Mark signed CDN URLs with query tokens as sensitive and redact them before reports. Prefer object storage over `public/` for very large authorized media. Never modify live reference.
