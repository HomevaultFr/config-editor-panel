# Integration Quality Checklist

This checklist tracks the Home Assistant Integration Quality Scale rules for
Config Editor Panel.

It is a local evidence checklist, not an official Home Assistant grade claim.
Official status can only come from the Home Assistant review process.

Source checklist:
https://developers.home-assistant.io/docs/core/integration-quality-scale/checklist/

## Bronze

- [x] `action-setup` - Exempt: the integration does not register Home Assistant service actions.
- [x] `appropriate-polling` - Exempt: the integration does not poll a device or external service.
- [x] `brands` - Done: branding asset exists at `custom_components/config_editor/brand/icon.png`.
- [x] `common-modules` - Done: backend and frontend are split into focused modules.
- [x] `config-flow-test-coverage` - Done: config flow tests cover user, duplicate-entry, options, and reconfigure paths.
- [x] `config-flow` - Done: the integration can be set up from the UI.
- [x] `config-flow` / `data_description` - Done: option fields have translated descriptions.
- [x] `config-flow` / `ConfigEntry.data` and `ConfigEntry.options` - Done: runtime options use config-entry options; YAML can bootstrap the entry and UI options apply after setup.
- [x] `dependency-transparency` - Done: runtime `requirements` is empty.
- [x] `docs-actions` - Exempt: no service actions are provided.
- [x] `docs-triggers` - Exempt: no triggers are provided.
- [x] `docs-conditions` - Exempt: no conditions are provided.
- [x] `docs-high-level-description` - Done: README describes the admin-only YAML editor scope.
- [x] `docs-installation-instructions` - Done: README documents HACS and manual installation.
- [x] `docs-removal-instructions` - Done: README documents HACS/manual removal and cleanup.
- [x] `entity-event-setup` - Exempt: the integration does not create entities.
- [x] `entity-unique-id` - Exempt: the integration does not create entities.
- [x] `has-entity-name` - Exempt: the integration does not create entities.
- [x] `runtime-data` - Done: `ConfigEditorRuntimeData` is attached to config entries and shared with API runtime state.
- [x] `test-before-configure` - Exempt: there is no external service, device, or credential to test in the config flow.
- [x] `test-before-setup` - Exempt: there is no external service, device, or credential to validate before setup.
- [x] `unique-config-entry` - Done: duplicate config entries are rejected.

## Silver

- [x] `action-exceptions` - Exempt: no service actions are provided.
- [x] `config-entry-unloading` - Done: unloading clears UI-owned runtime data and disables API access when no YAML setup remains.
- [x] `docs-configuration-parameters` - Done: README documents UI and YAML options for read-only mode, secret access, broad file access, reload/restart controls, editable paths, ignored directories, extra extensions, backup retention, and secret backups.
- [x] `docs-installation-parameters` - Done: README documents YAML and UI configuration paths.
- [x] `entity-unavailable` - Exempt: the integration does not create entities.
- [x] `integration-owner` - Done: manifest includes a code owner.
- [x] `log-when-unavailable` - Exempt: there is no external device or service availability loop.
- [x] `parallel-updates` - Exempt: the integration does not create polling entities.
- [x] `reauthentication-flow` - Exempt: the integration does not authenticate to an external service.
- [x] `test-coverage` - Done: Python coverage gate is 95%; current local report stays above that gate.

## Gold

- [x] `devices` - Exempt: the integration does not create devices.
- [x] `diagnostics` - Done: diagnostics return safe metadata only.
- [x] `discovery-update-info` - Exempt: the integration has no discovery source.
- [x] `discovery` - Exempt: no devices are discovered.
- [x] `docs-data-update` - Done: README documents lazy file-tree loading, refresh behavior, conflicts, and backup rotation.
- [x] `docs-examples` - Done: README documents container, recovery, split YAML, and admin maintenance use cases.
- [x] `docs-known-limitations` - Done: README documents known limits and unsafe option risks.
- [x] `docs-supported-devices` - Exempt: no supported devices exist.
- [x] `docs-supported-functions` - Done: README documents supported and unsupported functionality.
- [x] `docs-troubleshooting` - Done: README includes troubleshooting guidance.
- [x] `docs-use-cases` - Done: README includes concrete use cases.
- [x] `dynamic-devices` - Exempt: the integration does not create devices.
- [x] `entity-category` - Exempt: the integration does not create entities.
- [x] `entity-device-class` - Exempt: the integration does not create entities.
- [x] `entity-disabled-by-default` - Exempt: the integration does not create entities.
- [x] `entity-translations` - Exempt: the integration does not create entities.
- [x] `exception-translations` - Exempt: no service-action `HomeAssistantError` exceptions are exposed; API errors are handled by the custom panel and repair issue text is translated.
- [x] `icon-translations` - Exempt: the integration does not create entities.
- [x] `reconfiguration-flow` - Done: config flow implements reconfiguration and reloads updated options.
- [x] `repair-issues` - Done: `allow_all_files` creates a repair issue while broad file access is enabled.
- [x] `stale-devices` - Exempt: the integration does not create devices.

## Platinum

- [x] `async-dependency` - Exempt: the integration declares no runtime Python dependency.
- [x] `inject-websession` - Exempt: there is no runtime network dependency requiring an aiohttp websession.
- [x] `strict-typing` - Done: `pyrightconfig.json` uses strict mode and `npm run typecheck` passes with 0 errors.
