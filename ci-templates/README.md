# Multi-Stack CI Templates (`ci-templates/`)

DeepCloner generates and audits applications across multiple frameworks and languages. **Never assume every generated application uses Node.js.** Select the CI template that matches your target application stack and copy its `.github/workflows/` file into the generated repository.

## Available Stack Templates

| Stack | Template Path | Key Checks & Services |
| --- | --- | --- |
| **Generic Node Web** | [`node-web/.github/workflows/deepcloner-app-ci.yml`](node-web/.github/workflows/deepcloner-app-ci.yml) | Lint, typecheck, unit/integration/i18n tests, `npm audit`, Playwright 6-profile matrix |
| **Next.js / React** | [`nextjs-react/.github/workflows/ci.yml`](nextjs-react/.github/workflows/ci.yml) | ESLint, TypeScript check, unit tests, Next.js/React build, `npm audit`, Playwright E2E |
| **Vue / Nuxt** | [`vue-nuxt/.github/workflows/ci.yml`](vue-nuxt/.github/workflows/ci.yml) | `nuxi prepare` (when Nuxt), lint, `vue-tsc`/typecheck, Vitest, build, `npm audit`, Playwright E2E |
| **Laravel / PHP** | [`laravel-php/.github/workflows/ci.yml`](laravel-php/.github/workflows/ci.yml) | PostgreSQL 16 service container, PHP 8.3, Artisan migrations, PHPUnit (`php artisan test`), `composer audit` |
| **Python Backend** | [`python-backend/.github/workflows/ci.yml`](python-backend/.github/workflows/ci.yml) | PostgreSQL 16 service container, Ruff lint, Alembic/Django migrations, `pytest` with coverage, `pip-audit` |
| **Node.js Backend** | [`node-backend/.github/workflows/ci.yml`](node-backend/.github/workflows/ci.yml) | PostgreSQL 16 service container, lint, typecheck, Prisma migrate (if present), Vitest, build, `npm audit` |
| **Flutter** | [`flutter/.github/workflows/ci.yml`](flutter/.github/workflows/ci.yml) | Flutter SDK (stable), `flutter pub get`, `flutter analyze --fatal-infos`, `flutter test --coverage` |

## Design & Security Standards

- **Runner**: Linux jobs pin `ubuntu-24.04` for reproducible environments.
- **Pinned Actions**: Stack templates use commit-SHA-pinned official GitHub Actions (`actions/checkout`, `actions/setup-node`, `actions/setup-python`, `actions/upload-artifact`) matching `.github/workflows/deepcloner-ci.yml`, with `persist-credentials: false` and `permissions: contents: read`.
- **Real Tests Required**: Templates run actual unit, integration, and E2E suites—never placeholder/skipped tests.
- **Configuration Comments**: Each template documents required package scripts, environment variables, and optional repository secrets at the top of the file.
