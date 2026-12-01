# Cloning strategies and scope budget

| Mode | Depth | Output | Acceptance |
|---|---|---|---|
| foundation | bounded representative pages | audited design system + extensible scaffold | observed archetypes covered; no claim all routes |
| selective | only explicit routes and necessary shared shell | focused route reproduction | selected routes/states have reference/local/diff evidence |
| full | exhaustive reachable scope, bounded by explicit budgets | near 1:1 route/state reproduction | no remaining unverified in-scope accessible route |
| extend | existing foundation + user-requested new modules | new product features | tests + clear OBSERVED vs NEW distinction |

## Crawl strategy

Before collecting, normalize origin and redirects and inventory top-level navigation. Group URLs by template pattern (e.g. /article/:slug); sample structurally distinct pages rather than choosing the first N links. Prioritize landing, list/gallery, detail, dashboard, form, settings, editor and actual observed types. Use budget cap on page count, link depth, action count and time. Do not present finite sampling as exhaustive coverage. Record excluded/blocked paths, dynamic URLs and why. Never follow login/logout/delete/pay/publish actions automatically.

## Content and asset licenses

Respect site and owner permissions; license to view != license to mirror. Download only eligible authorized files. Do not scrape private APIs or account data from unrelated users. Avoid transmitting private dashboard screenshots to third-party QA tools without explicit consent.

## Quality by mode

Foundation: exact matching only on observed sample states, reusable accessible implementation, provenance and scoped report. Selective: screenshots and functional checks for selected routes and key states. Full: content and state parity over documented accessible scope. Extend: engineering, security, function, responsive tests; visually distinguish extension from cloned reference in reports.
