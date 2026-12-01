# GitHub test baseline / Hướng dẫn thử trên GitHub

This is a source-only export of v1.5.2-CI, not v1.6.0. Extract directly into a new repository root. The `.github` folder is essential. Generated `dist/` is omitted; Actions rebuilds extension packages. No provider secrets or AI API credentials are required by the baseline workflow.

## Upload / Đưa mã nguồn lên GitHub

1. Create an empty GitHub repository (private recommended initially; do not initialize with a README).
2. Extract this ZIP into a new local directory. Open a terminal there (PowerShell is fine).
3. Run `git init -b main`, `git add .`, `git status`, and check that no browser data, personal data or secrets are staged. Then run `git commit -m "Import DeepCloner v1.5.2 CI baseline"`.
4. Run `git remote add origin https://github.com/YOUR-ACCOUNT/YOUR-REPO.git` and `git push -u origin main`. Replace the placeholders with the real repository URL. Authenticate using GitHub's supported method. Do not force-push over an existing repository.
5. Open the repository's Actions tab and select **DeepCloner CI**. If Actions is disabled, enable it in repository settings. Push triggers the workflow; **Run workflow** can also start it manually.

## Expected checks / Kết quả mong đợi

- `core`: Python 3.11 and 3.12, unit tests, Node syntax and extension build.
- `browser-fixture`: Chromium, Firefox, WebKit on an isolated synthetic HTTP test site. Popup API is mocked, not an installed extension test.
- `quality-gate`: requires both jobs to succeed.
- Download browser ZIPs from the workflow run's `extension-packages-py3.12` artifact (or 3.11).
- Preserve failing logs; do not disable a test to make CI pass. A green run is not proof of native browser store compatibility or full website reconstruction.

## Audit handoff / Bàn giao audit

Send the repository URL, branch/commit SHA, and Actions run URL. For a private repository provide authorized read access or share redacted failing logs. No account password, API keys or browser session data. Review repository content before making it public. GitHub Actions usage limits may apply.

## Local tests

```sh
python -m unittest discover -s tests -v
python browser-extension/build.py --out dist/extensions
python -m pip install playwright==1.57.0
python -m playwright install chromium
python ci/browser_smoke.py --browser chromium
```

The npm application CI template is in `ci-templates/node-web/`; it must be adapted to an actual generated application. It is not a runnable website by itself. See CI-VALIDATION.md for scope and limitations.
