# Hard verification manifest v1

`manifest.json` is created by plan.py and updated by the agent with **real evidence paths**. All relative evidence paths resolve underneath run directory. Never invent screenshot paths. The verifier checks that distinct PNG images decode, have matching dimensions and the supplied diff matches the exact RGB difference; it cannot establish their provenance or determine if the visual result is acceptable: keep manual/third-party visual review and recorded status.

Shape:
```json
{
  "schemaVersion":1,
  "url":"https://example.com/",
  "mode":"foundation",
  "scope":{"maxPages":25,"depth":2,"selectedRoutes":[]},
  "routes":[{"path":"/","archetype":"landing","status":"PARTIAL","referenceScreenshot":"","localScreenshot":"","diffScreenshot":"","interactionTest":"NOT_RUN","responsiveTest":"NOT_RUN","visualReview":"NOT_RUN"}],
  "blockers":[],
  "report":""
}
```

Status VERIFIED requires reference/local/diff images, visualReview PASS, interactionTest PASS, responsiveTest PASS and no route blocker. Foundation must include at least one verified archetype and report; no need to visit every route. Selective requires all selected routes VERIFIED (selected routes canonical paths). Full requires every enumerated in-scope route VERIFIED and `scope.discoveryComplete=true`. Extend requires explicit new-feature test evidence and `scope.extensionTestsPassed=true`. If mandatory proof absent verifier exits 1. Machine gate checks evidence consistency and declared statuses, not the truth of functional claims or acceptability of visual differences. Matching images can still be fabricated; inspect independent CI artifacts. Use external CI/SonarQube/CodeQL/Playwright where possible.
