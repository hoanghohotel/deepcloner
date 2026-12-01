# CI Quality Gate contract (v1.5.2-CI add-on)

## Two separate CI systems
- The DeepCloner repository workflow `.github/workflows/deepcloner-ci.yml` runs unit tests, JS syntax, extension builds and a local synthetic HTTP fixture in Chromium, Firefox and WebKit. The inspector executes in an actual browser, while popup WebExtension APIs are mocked. This is not a native extension acceptance test, not a device-capture feature release and not a store approval.
- Generated applications must have their own workflow. Adapt `ci-templates/node-web/` for npm-based TypeScript apps at repository root. For pnpm, monorepos, static apps, Laravel, Python, Flutter etc., generate a separate equivalent, not empty scripts. No CI workflow should claim PASS for a skipped required test.

## Required implementation evidence
1. Approved route × device × locale × state coverage matrix; record unknown and excluded surfaces.
2. Build/lint/typecheck and non-empty unit, API integration/contract and locale tests. Use isolated fixture database, migrations, seeded accounts, least privileges and unique per-test data. Never run destructive tests on production or the reference site. For projects with no backend, explicitly agree the integration-test scope (e.g. data adapter integration) rather than inventing a backend.
3. Browser E2E tests with actual production build: desktop Chromium/Firefox/WebKit, Android/iPhone/iPad emulation (fresh context), touch, navigation, persistence, validation, permission boundaries, failure states and locale switches. Test only approved functions. Real-device/native browser testing remains separate.
4. Visual comparisons against authorized, reviewed baseline screenshots on matching engine, route, state, locale, viewport and deterministic fixtures. Initial baseline is NOT proof of fidelity. Independently review masks, image diffs and scope. Keep sensitive screenshots local; public CI must use synthetic data only.
5. Security (dependency audit plus Semgrep CE optional), accessibility (axe), and performance (Lighthouse CI optional). Automated scanning does not prove security or WCAG conformance. Add real-device and manual review where needed. Set project-specific thresholds and justified exceptions, with approval.
6. Record logs, actual test counts (including skips), commit SHA and per-profile status. Missing evidence or required test runner = BLOCKED/FAIL. Do not delete tests or update baselines just to pass. Keep branch protection/rulesets enforcing the quality gate where the GitHub plan supports it.
7. Deployment smoke checks: verify the actual staging URL and expected release SHA, API health, database connectivity and a safe representative workflow, then require approval for production. No automatic external deployment is included here.

## Use with GitHub
Copy the *contents* of the project template into the application root, not into the skill directory. Merge with existing workflows/configs rather than overwriting. See `ci-templates/node-web/README.md`. Commit through a branch/PR after review. Do not upload live evidence, user profile dirs, HARs, credentials, tokens, or raw customer data. PR CI uses read-only repository permissions and no paid-service secrets. Pin third-party actions to audited commit SHAs and lock dependencies before production rollout; sample workflows use major action tags for readability.
