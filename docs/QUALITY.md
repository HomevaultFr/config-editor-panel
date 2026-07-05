# Quality Gate

Config Editor Panel is treated as release-grade when every required GitHub
Actions workflow passes on the commit that is being released.

## Automated Checks

The `Checks` workflow runs these gates on push, pull request, and manual
`workflow_dispatch` runs from the GitHub Actions tab:

- Python unit and contract tests with
  `python -m coverage run -m unittest discover -s tests`.
- Python coverage reporting with the configured 95% `coverage.py` threshold.
- Python bytecode compilation for the integration modules.
- Ruff lint and Ruff format checks.
- Pyright strict-mode type checking for the integration modules.
- Python dependency health with `python -m pip check`.
- Python dependency vulnerability audit with `python -m pip_audit -r requirements-dev.txt --strict`.
- JavaScript syntax checks, ESLint, Prettier, module regression tests, and c8 coverage reports.
- Node dependency vulnerability audit with `npm audit --audit-level=moderate`.
- Managed Home Assistant browser e2e tests through Playwright against the
  supported pinned image and the upstream `stable` image.
- HACS readiness validation and Hassfest validation in dedicated workflows. The
  official HACS action is skipped while the repository is private because it
  reads manifests through public raw GitHub URLs.
- Manual release packaging with version consistency checks and an installable
  zip asset.

## Runtime Coverage

The browser e2e suite starts real Home Assistant test instances and covers:

- administrator access to the panel;
- non-administrator API rejection;
- file listing, edit, save, and stale-hash conflict behavior;
- lazy direct-directory file-tree loading;
- backup preview and restore without SSH;
- ignored `/config/deps` entries;
- XSS-safe rendering for filenames and backend messages;
- YAML reload and restart request wiring.

## Security Boundaries

- The panel is registered with `require_admin=True`.
- API handlers reject non-admin users.
- File access is confined below `/config`.
- Symlink paths are rejected.
- `.storage`, `.cloud`, `.config_editor_backups`, `.trash`, `deps`, and other internal paths stay blocked.
- `allow_all_files` still blocks internal backup, trash, and dependency directories.
- Saves and restores require the current SHA-256 hash to avoid overwriting concurrent changes.
- Admin mutations are logged by action and relative path without logging file contents.

## Release Notes

Before publishing a release, confirm the Checks, HACS, and Hassfest workflows
pass on GitHub for the release commit, update `CHANGELOG.md`, and use the manual
Release workflow to validate the version and attach the component zip from that
same commit.

The local integration quality checklist is tracked in
`docs/QUALITY_SCALE_CHECKLIST.md`.
