# Mandatory acceptance gates

## Discovery gate
- Every accessible observed route has unique inventory entry.
- Scrolling/lazy loading/pagination measured with stop reason; visible content counts and missing lists recorded.
- Every observed safe overlay trigger inspected or explicitly blocked.
- Route and state inventory cites screenshot or DOM evidence.

## Asset gate
- Font-face actual file identified, authorized and loaded; computed family/weight/line-height matched.
- Icons traced to actual SVG/sprite/font resources; no unobserved icon swaps.
- CSS cascade and media queries measured, not guessed.
- Media source, license and local mapping recorded; no 404s.

## Visual gate
- Same viewport, DPR, browser, state and stabilized content.
- `reference.png`, `local.png`, `overlay.png`, `diff.png`, metrics and detailed discrepancies exist.
- No missing visible sections or invented navigation.
- No critical geometry/content mismatch; explicit thresholds may be agreed per stable region.

## Functional gate
- Navigation and observed controls have working behavior.
- No fake data, false AI generation success or invented original UI.
- Existing auth/backend/billing/admin preserved and regression tested.
- No critical console, browser or accessibility failures.

## Reporting
Use `NOT_STARTED`, `INSPECTING`, `PARTIAL`, `IMPLEMENTING`, `VISUAL_MISMATCH`, `BLOCKED_UNOBSERVED`, `VERIFIED`. `VERIFIED` requires verifiable evidence for each applicable gate. Unknown is not equivalent to missing or passed.
