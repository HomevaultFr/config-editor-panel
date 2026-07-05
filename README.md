<p align="center"><img width="512px" src="custom_components/config_editor/brand/icon.png"></p>

# Config Editor Panel

Config Editor Panel is an admin-only Home Assistant custom integration that adds a
sidebar panel for editing YAML files inside `/config`.

<b>It is intentionally scoped for container-based Home Assistant deployments:</b>
there is no terminal, shell execution, chmod/chown, or arbitrary write access.
The panel edits YAML files, creates folders, creates new YAML include files,
renames and deletes editable files and folders, checks the Home Assistant configuration,
reloads YAML, and can request a Home Assistant restart.

<p align="center"><img width="100%" src="docs/screenshots/editor.png"></p>

## Features

- Browse editable YAML files and folders under `/config` with lazy folder
  loading for large configuration trees.
- Create folders and YAML files for `!include` workflows.
- Rename and delete editable files and folders.
- Edit with the Home Assistant code editor when it is available.
- Track saved and unsaved state before system actions.
- Validate YAML syntax, including Home Assistant tags such as `!input`.
- Run Home Assistant `check_config`, reload YAMLs, or restart the server.
- Admin-only panel registration through Home Assistant.
- Localized UI strings for English, French, German, Spanish, Italian,
  Portuguese, Dutch, Polish, Chinese, and Japanese.

## HACS installation

1. Open Home Assistant.
2. Go to **HACS**.
3. Open the three-dot menu and select **Custom repositories**.
4. Add `https://github.com/HomeVaultFr/config-editor-panel`.
5. Select **Integration** as the repository category.
6. Install **Config Editor Panel**.
7. Restart Home Assistant.
8. Go to **Settings > Devices & services > Add integration**.
9. Search for **Config Editor Panel**.
10. Choose the options you want and submit the form.

The **Configuration** entry appears in the sidebar for administrator users.
HACS installs the custom integration files, but Home Assistant still requires
the integration to be added once from the UI.

<p align="center"><img width="250px" src="docs/screenshots/menu.png"></p>

## Manual installation

Copy this folder:

```text
custom_components/config_editor
```

to:

```text
/config/custom_components/config_editor
```

Restart Home Assistant, then add **Config Editor Panel** from **Settings >
Devices & services > Add integration**.

## Removal

For a HACS installation, delete the **Config Editor Panel** integration entry
from **Settings > Devices & services**, remove **Config Editor Panel** from
HACS, remove any legacy `config_editor:` block from `configuration.yaml`, and
restart Home Assistant.

For a manual installation, remove this directory:

```text
/config/custom_components/config_editor
```

Then delete the integration entry from **Settings > Devices & services**, remove
any legacy `config_editor:` block from `configuration.yaml`, and restart Home
Assistant. Internal backups are stored under `/config/.config_editor_backups`;
review that directory before deleting it if you may need to recover edited
files.

## Optional settings

Settings are managed from **Settings > Devices & services > Config Editor Panel > Configure**:

- **Read-only mode** allows browsing, validation, and backup preview while
  disabling save, create, rename, delete, backup restore, YAML reload, and
  restart actions.
- **Allow editing secrets.yaml** controls access to `secrets.yaml`.
- **Allow all UTF-8 files under /config** expands editing beyond the default
  allowlist while still blocking protected internal directories.
- **Allow YAML reload** controls the panel's YAML reload action.
- **Allow restart** controls the panel's Home Assistant restart action.
- **Editable paths** accepts comma- or newline-separated relative files or
  directories to allow explicitly.
- **Ignored directories** accepts directory names or relative directory paths to
  hide and block from the panel.
- **Extra allowed extensions** accepts comma- or newline-separated extensions
  such as `.json` or `.txt`.
- **Backups to keep per file** accepts values from 1 through 100.
- **Back up secrets.yaml** controls whether internal backups and previews are
  created for `secrets.yaml` when secret editing is enabled.

YAML is still supported for legacy installs and migration. When a
`config_editor:` block is present in `configuration.yaml`, Home Assistant imports
it into a UI config entry at startup. The YAML block provides bootstrap values,
then the integration options page applies live settings once the config entry is
loaded or updated. Remove the YAML block after migration if you want to avoid
re-importing old values on future restarts.

Legacy YAML example:

```yaml
config_editor:
  read_only_mode: false
  allow_secrets: true
  allow_all_files: false
  allow_yaml_reload: true
  allow_restart: true
  editable_paths:
    - packages
    - custom_components/demo/options.json
  ignored_directories:
    - generated
    - node_modules
  allowed_extensions:
    - .json
    - .txt
  backup_keep_per_file: 10
  backup_secrets: false
```

Keep `allow_secrets` disabled unless your deployment model requires it. Anyone
with administrator access to Home Assistant and this panel could then edit
secrets. By default, `secrets.yaml` can be edited only when `allow_secrets` is
enabled, and internal backups for it are not created unless `backup_secrets` is
also enabled.

`allow_all_files` is intentionally the user's responsibility. It can expose and
modify Home Assistant internals such as `.storage`, custom components, JSON
files, frontend assets, custom integration code, dashboards, and any readable
text file that can break the instance if edited incorrectly. Prefer
`editable_paths` plus `allowed_extensions` when you only need specific extra
files. The panel still confines access to `/config`, rejects symlinks, keeps
`.config_editor_backups`, `.trash`, and `deps` hidden and blocked, enforces the
file size limit, and requires UTF-8 text.

## Editable files

Config Editor Panel is designed for YAML configuration work. It allows YAML files
under `/config`. By default, it hides paths that should not be edited through a
web panel, including `custom_components`, `deps`, `.storage`, `.cloud`,
`.HA_VERSION`, and Python or database files.

Files below `/config/www` may also use `.json`, `.txt`, `.js`, `.css`, and
`.html` for static Home Assistant assets. If a folder is renamed, every file is
checked again against its destination path before the move is allowed.

`allowed_extensions` adds extra editable extensions without enabling broad
access. `editable_paths` can explicitly allow a relative file or directory, for
example a specific JSON options file under a custom component. An explicit path
still needs an allowed extension unless `allow_all_files` is enabled.

`ignored_directories` hides and blocks matching directory names or relative
directory paths. For example, `generated` blocks every directory named
`generated`, while `packages/generated` blocks only that subtree.

When `allow_all_files: true` is enabled, the extension and protected-directory
allowlist is replaced by the user's responsibility model: every regular UTF-8
file under `/config` can be listed and edited except the panel's internal backup
storage, temporary trash, and dependency cache directories.

Backups are stored in an internal `.config_editor_backups` directory below
`/config`. The panel does not list or edit that directory. Backup files are
created with restrictive permissions and rotated according to
`backup_keep_per_file`.

## Restoring backups

Open a file, select **Backups**, choose a saved copy, inspect the read-only
preview, and use **Restore backup**. Restoring does not require SSH.

The restore request includes the current SHA-256 of the file. If another process
changed the file after it was opened, the panel refuses the restore with a
conflict instead of overwriting the unseen change. Before replacing the current
file, the panel also creates a new backup of the current content.

For `secrets.yaml`, backup creation, listing, preview, and restore are disabled
unless both `allow_secrets` and `backup_secrets` are enabled.

<p align="center"><img width="400px" src="docs/screenshots/backups.png"></p>

## Supported functionality

| Supported                                         | Notes                                                                                                  |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Browse editable files and folders                 | Uses lazy `/entries` loading so large `/config` trees do not require a full recursive scan at startup. |
| Create YAML include files and folders             | Creation refuses to overwrite existing paths.                                                          |
| Edit, rename, and delete editable files           | File mutations require the expected SHA-256 to reduce accidental overwrites.                           |
| Rename and delete folders                         | Folder mutations require a fresh folder version token.                                                 |
| Preview and restore internal backups              | Restores are available from the panel and do not require SSH.                                          |
| Validate YAML syntax                              | Syntax validation accepts common Home Assistant tags.                                                  |
| Run Home Assistant config checks and YAML reloads | System actions are available from the panel toolbar for admins.                                        |
| Configure read-only operation                     | Read-only mode allows browsing and validation while disabling write and power actions.                 |

| Unsupported                                                   | Reason                                                                                                                   |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Terminal commands, shell scripts, chmod, or chown             | Deliberately outside the web panel security model.                                                                       |
| Editing symlinks or files outside `/config`                   | Rejected by backend path validation.                                                                                     |
| Editing `.config_editor_backups`, `.trash`, or `/config/deps` | Internal and dependency directories are always hidden and blocked.                                                       |
| Cross-tool filesystem locking                                 | The panel uses optimistic SHA/folder-version checks, not an operating-system lock across SSH, add-ons, or other editors. |

## Use cases

- Container deployments where Home Assistant has no SSH add-on or terminal
  access, but administrators still need to adjust YAML includes.
- Quick recovery after a bad edit by opening a file's backup preview and
  restoring a previous copy from the browser.
- Safer editing of split YAML setups where `configuration.yaml` includes
  `automations.yaml`, package files, dashboards, or `/config/www` assets.
- Admin maintenance sessions that need to check configuration, reload YAML, or
  request a restart without switching tools.

## Data update behavior

The file tree loads lazily. Opening a folder calls `/api/config_editor/entries`
for that folder only. The refresh action reloads the current tree data from disk.
The older `/files` endpoint still exists for compatibility and returns the full
recursive editable file list.

File contents are read when a file is opened or explicitly reloaded. Saving,
renaming, deleting, or restoring a file includes the SHA-256 value that the
browser last saw. If the file changed on disk, the backend returns a conflict and
the panel asks the administrator to reload before trying again.

Backups are created before replacing existing file contents. The backup list is
read on demand for the selected file, and rotation keeps the configured number of
copies per source file.

## Known limitations

- The panel cannot unregister its Home Assistant sidebar entry after the custom
  panel has been registered. When a UI config entry is unloaded, the backend
  disables UI-owned file API access unless YAML configuration remains active.
- YAML validation in the editor checks syntax, not full Home Assistant semantic
  configuration. Use **Check config** for Home Assistant validation.
- `allow_all_files` can expose Home Assistant internals under `/config`. A repair
  issue is raised while this option is enabled.
- `read_only_mode` disables panel writes and power actions, but it does not make
  the underlying `/config` filesystem read-only for other tools.
- The panel does not lock files against external tools. SSH, add-ons, or other
  editors can still change files between read and save.
- Files must be UTF-8 text and are limited to the backend maximum file size.

## Supported devices and entities

Config Editor Panel does not create devices, entities, platforms, triggers,
conditions, or service actions. It is an admin panel integration only.

## Troubleshooting

| Symptom                                     | Check                                                                                                      |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Sidebar entry is missing                    | Confirm the integration is installed, enabled, and Home Assistant was restarted after installation.        |
| Non-admin users cannot open the panel       | Expected behavior. The panel and API require administrator access.                                         |
| Save returns a conflict                     | Reload the file; another process changed it after the browser opened it.                                   |
| Save returns read-only or permission denied | Check the `/config` mount mode and container/user ownership.                                               |
| A file is not listed                        | Confirm its path and extension are allowed, and that it is not under a protected directory such as `deps`. |
| Backup restore is unavailable               | Open a file first, then use **Backups** for that selected file.                                            |
| YAML reload fails                           | Run **Check config** and inspect Home Assistant logs for the semantic configuration error.                 |

## Security model

- The Home Assistant panel is registered with `require_admin=True`.
- Backend API routes reject non-admin users.
- Browser-facing API routes use only `GET` for reads and `POST` for create,
  update, rename, delete, validation, and system actions. Reverse proxies do not
  need to allow `PUT`, `PATCH`, or `DELETE` for this panel.
- `allow_all_files` is disabled by default. If enabled, administrators are
  responsible for any file exposed under `/config`; symlink, backup-directory,
  trash-directory, and `/config/deps` protections still apply.
- `editable_paths`, `allowed_extensions`, and `ignored_directories` are enforced
  by the backend API, not only by the frontend tree.
- `read_only_mode` is enforced by the backend for all file mutation and restore
  endpoints.
- File paths are resolved under the Home Assistant config directory.
- Path traversal is rejected.
- Symlinks are rejected for edited files, folders, and backups.
- Creating a file is create-only and refuses to overwrite an existing file.
- Updating, renaming, or deleting a file requires the expected SHA-256 value.
  Saves re-check that value just before replacement, which reduces the risk of
  overwriting a file changed on disk by another process. It is still an
  optimistic check, not a cross-tool filesystem lock.
- Renaming or deleting a folder requires a fresh folder version calculated just
  before the mutation.
- Filesystem permission, read-only, and storage quota failures are returned as
  structured API errors and shown in the browser.
- Admin file mutations are logged with the action, relative path, result, and
  structured error code. File contents are not logged.
- No terminal or command execution is exposed.

The YAML check in the editor is a syntax check only. Use Home Assistant
`check_config` from the panel for Home Assistant's own configuration validation.

## API transport

The panel intentionally uses `GET` and `POST` only. This keeps deployments
compatible with restrictive Cloudflare, nginx, or WAF policies that block
browser `PUT`, `PATCH`, or `DELETE` requests.

Mutation endpoints are explicit POST routes:

```text
POST /api/config_editor/file
POST /api/config_editor/file/update
POST /api/config_editor/file/rename
POST /api/config_editor/file/delete
POST /api/config_editor/directory
POST /api/config_editor/directory/rename
POST /api/config_editor/directory/delete
POST /api/config_editor/backup/restore
POST /api/config_editor/validate
```

Read endpoints use `GET`:

```text
GET /api/config_editor/entries?path=...
GET /api/config_editor/capabilities
GET /api/config_editor/files
GET /api/config_editor/file?path=...
GET /api/config_editor/directory?path=...
GET /api/config_editor/backups?path=...
GET /api/config_editor/backup?path=...&id=...
```

`/entries` is the panel's scalable tree API. It returns only the direct files
and folders for the requested directory. `/files` remains available for
compatibility and returns the recursive listing.

## Notes for hardened containers

For read-only or hardened Home Assistant containers, the integration should still
load and allow browsing/validation. Write operations return a clear error if
`/config` is mounted read-only or the container policy prevents the needed file
operation.

The integration does not require privileged container mode or extra Linux
capabilities. It is designed to run with `cap_drop: all`; if ownership
preservation is impossible without an extra capability, the write is refused
before replacing the target file.

## Compatibility

| Surface                       | Current project target                                                                     |
| ----------------------------- | ------------------------------------------------------------------------------------------ |
| Home Assistant runtime        | `2026.6.0` and the upstream `stable` image are covered by the managed Playwright e2e suite |
| Home Assistant support policy | Recent Home Assistant releases with custom integrations and `panel_custom` support         |
| HACS                          | Custom repository integration install flow                                                 |
| Python checks                 | Python `3.12` in CI                                                                        |
| Node checks                   | Node `22` in CI                                                                            |

Older or newer Home Assistant releases may work, but the automated compatibility
claim is limited to the images in the CI matrix.

## Validation

The authoritative validation gate is GitHub Actions. Pushes, pull requests, and
manual runs from the GitHub **Actions** tab execute the `Checks` workflow, which
covers dependency health, vulnerability audits, Python unit tests with coverage,
bytecode compilation, Ruff, Pyright, JavaScript syntax/lint/format checks,
JavaScript tests with coverage, and HACS local readiness.

The same workflow also runs the managed Playwright e2e suite in the
`home-assistant-e2e` job. That job starts Home Assistant containers, completes
onboarding in temporary config directories, opens the panel with Playwright, and
covers admin/non-admin access, lazy file-tree loading, save conflicts, backup
restore, ignored dependency directories, XSS-safe rendering, YAML reload, and
restart request wiring. The matrix currently covers `2026.6.0` and the upstream
`stable` image.

Local commands are useful for quick preflight work, but release and compatibility
evidence should come from the GitHub Actions runs for the exact commit being
released.

Use the integration quality checklist in
[`docs/QUALITY_SCALE_CHECKLIST.md`](docs/QUALITY_SCALE_CHECKLIST.md) to track
Home Assistant quality-scale rules.

The dedicated HACS workflow runs the official HACS action when the repository is
public. While the repository is private, it records an explicit skip because the
official validator fetches integration manifests through public
`raw.githubusercontent.com` URLs.

## Release packaging

The manual `Release` GitHub workflow validates that the requested version matches
`manifest.json`, `package.json`, `package-lock.json`, `const.py`, and
`CHANGELOG.md`. It then attaches an installable
`config-editor-panel-vX.Y.Z.zip` containing only `custom_components/config_editor`.
