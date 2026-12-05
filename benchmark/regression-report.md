# DeepCloner Before-vs-After Benchmark & Regression Report

- **Baseline Commit**: `b09c7bf998c2585ee945ee6704e6c5419a7ed13e` (`v1.6.1`)
- **Baseline Archetypes Covered**: `2 / 10` (`ecommerce, saas_dashboard`)
- **Upgraded Archetypes Evaluated**: `10 / 10` (Status: `PASS`)
- **Existing Real Benchmarks**: SauceDemo Regen `25/25 PASS`, NordicOps `9/9 PASS` (unchanged / preserved).
- **Paid External API Calls**: `0` (100% local deterministic execution).

## Un-Collapsed 14-Metric Scorecard Across 10 Website Archetypes

| Archetype | Route Cov | Template Cov | Interact Cov | SSIM | Layout | Resp | A11y | Perf (LCP ms) | Repair | Output Contract | Time (s) | Status |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---:|---|
| `01-landing` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.03 | `PASS` |
| `02-corporate` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.46 | `PASS` |
| `03-ecommerce` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.20 | `PASS` |
| `04-saas-dashboard` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.40 | `PASS` |
| `05-authenticated-app` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.10 | `PASS` |
| `06-content-heavy` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.02 | `PASS` |
| `07-multilingual` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 4.54 | `PASS` |
| `08-responsive-adaptive` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.68 | `PASS` |
| `09-interactive-spa` | 1.00 | 1.00 | 1.00 | 0.99 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.30 | `PASS` |
| `10-complex-multi-route` | 1.00 | 1.00 | 1.00 | 1.00 | 1.0 | 1.0 | `PASS` | `PASS` (40.0) | 1.0 | `True` | 3.28 | `PASS` |
