# Capture contract and reproducible visual QA

Record `URL, route, state_id, trigger_sequence, viewport, dpr, browser_engine, capture_timestamp, scroll_position, loaded_fonts, stable_content, reference_screenshot, local_screenshot, diff, mask_regions, result`.

For each route, capture desktop (1440x900, 1920x1080), tablet (768x1024, 1024x768), mobile (375x812, 390x844, 430x932), and extra observed breakpoints (320/360/414/820/1366/2560 as warranted). Each is a separate reference observation, not an inferred transformation.

Use the same browser engine, device scale factor, timezone/locale if relevant, data fixtures, scroll and overlay states. Wait for `document.fonts.ready`, images, page-specific hydration and animations; disable transitions only in BOTH environments and document the resulting screenshot methodology. Use full-page AND viewport screenshots where useful. Avoid hiding mismatches under broad masks. Use mask only for truly volatile data with documentation.

Run Playwright on Chromium/Firefox/WebKit; explicitly distinguish WebKit emulation from real Safari and Chromium emulation from real Android Chrome. Record unsupported combinations.

Popup evidence requires trigger sequence, opened overlay screenshot, local screenshot, roles and interactions. Capture every meaningful nested tab/accordion/step where safely reachable.

Visual metrics: pixel diff percentage over equal-sized images, optional SSIM, overlay, element geometry deltas, missing asset and text count discrepancies. Different dimensions are a hard geometry mismatch; never silently resize to force agreement. A low pixel diff does not prove functional fidelity.
