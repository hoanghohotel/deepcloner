# Validation of this package

- PASS: inherited 32 Python unittest tests; JavaScript syntax; Python CI script compilation; YAML syntax parsing.
- PASS: actual Chromium in-memory DOM/dialog and inspector checks with synthetic HTML; optional text off, test input value not captured. This is not HTTP E2E.
- BLOCKED: full local HTTP browser fixture. Installed Chromium returned ERR_BLOCKED_BY_ADMINISTRATOR for localhost. Firefox/WebKit browser binaries are not installed in this environment.
- NOT RUN: GitHub-hosted Actions, native extension permission flows, generated app workflow (requires actual application), optional Semgrep/Lighthouse workflows, real devices or deployment.
- The original v1.5.2 release is unchanged. This add-on does not implement the planned v1.6.0 capture engine. The sample npm app template requires adaptation. No guarantee of passing cloud CI or actual application readiness.
