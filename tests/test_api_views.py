from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeResponse:
    def __init__(self, status: int, data: object) -> None:
        self.status = status
        self.data = data
        self.text = json.dumps(data)


class FakeHomeAssistantView:
    def json(self, data: object) -> FakeResponse:
        return FakeResponse(200, data)

    def json_message(
        self,
        message: str,
        *,
        status_code: int = 200,
        message_code: str | None = None,
    ) -> FakeResponse:
        return FakeResponse(status_code, {"message": message, "code": message_code})


def _install_homeassistant_stubs() -> None:
    aiohttp = types.ModuleType("aiohttp")
    web = types.ModuleType("aiohttp.web")
    voluptuous = types.ModuleType("voluptuous")
    homeassistant = types.ModuleType("homeassistant")
    config_entries = types.ModuleType("homeassistant.config_entries")
    components = types.ModuleType("homeassistant.components")
    panel_custom = types.ModuleType("homeassistant.components.panel_custom")
    http = types.ModuleType("homeassistant.components.http")
    core = types.ModuleType("homeassistant.core")
    helpers = types.ModuleType("homeassistant.helpers")
    config_validation = types.ModuleType("homeassistant.helpers.config_validation")
    issue_registry = types.ModuleType("homeassistant.helpers.issue_registry")
    typing_module = types.ModuleType("homeassistant.helpers.typing")

    async def async_register_panel(*_args, **_kwargs) -> None:
        return None

    class StaticPathConfig:
        def __init__(self, url_path: str, path: str, cache_headers: bool) -> None:
            self.url_path = url_path
            self.path = path
            self.cache_headers = cache_headers

    class HomeAssistant:
        pass

    class ConfigFlow:
        def __init_subclass__(cls, **_kwargs) -> None:
            super().__init_subclass__()

        def __init__(self) -> None:
            self.current_entries = []
            self.reconfigure_entry = None

        def _async_current_entries(self):
            return self.current_entries

        def _get_reconfigure_entry(self):
            return self.reconfigure_entry

        def async_abort(self, *, reason: str):
            return {"type": "abort", "reason": reason}

        def async_create_entry(self, *, title: str, data: dict, options: dict | None = None):
            return {"type": "create_entry", "title": title, "data": data, "options": options or {}}

        def async_show_form(self, *, step_id: str, data_schema):
            return {"type": "form", "step_id": step_id, "data_schema": data_schema}

        def async_update_reload_and_abort(self, entry, *, data_updates: dict, options: dict):
            return {
                "type": "abort",
                "reason": "reconfigure_successful",
                "entry": entry,
                "data_updates": data_updates,
                "options": options,
            }

    class OptionsFlow:
        pass

    def callback(func):
        return func

    class IssueSeverity:
        WARNING = "warning"

    class HTTPForbidden(Exception):
        def __init__(self, *, reason: str = "Forbidden") -> None:
            super().__init__(reason)

    def boolean(value: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lowered = value.lower()
            if lowered in {"true", "yes", "on", "1"}:
                return True
            if lowered in {"false", "no", "off", "0"}:
                return False
        raise ValueError("invalid boolean")

    class Schema:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def __call__(self, data: object) -> object:
            return data

    class Optional:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

    def any_validator(*_args) -> object:
        return object()

    def all_validator(*validators) -> object:
        def validate(value):
            for validator in validators:
                value = validator(value)
            return value

        return validate

    def coerce(target_type):
        return target_type

    class Range:
        def __init__(self, *, min: int | None = None, max: int | None = None) -> None:
            self.min = min
            self.max = max

        def __call__(self, value: int) -> int:
            if self.min is not None and value < self.min:
                raise ValueError("value too small")
            if self.max is not None and value > self.max:
                raise ValueError("value too large")
            return value

    voluptuous.Schema = Schema
    voluptuous.Optional = Optional
    voluptuous.Any = any_validator
    voluptuous.All = all_validator
    voluptuous.Coerce = coerce
    voluptuous.Range = Range
    voluptuous.ALLOW_EXTRA = object()
    web.HTTPForbidden = HTTPForbidden
    web.Request = object
    web.Response = FakeResponse
    aiohttp.web = web
    panel_custom.async_register_panel = async_register_panel
    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    config_entries.SOURCE_IMPORT = "import"
    http.HomeAssistantView = FakeHomeAssistantView
    http.StaticPathConfig = StaticPathConfig
    core.callback = callback
    core.HomeAssistant = HomeAssistant
    config_validation.boolean = boolean
    issue_registry.IssueSeverity = IssueSeverity

    def async_create_issue(hass, domain, issue_id, **kwargs) -> None:
        hass.created_issues.append((domain, issue_id, kwargs))

    def async_delete_issue(hass, domain, issue_id) -> None:
        hass.deleted_issues.append((domain, issue_id))

    issue_registry.async_create_issue = async_create_issue
    issue_registry.async_delete_issue = async_delete_issue
    helpers.issue_registry = issue_registry
    typing_module.ConfigType = dict
    homeassistant.config_entries = config_entries

    sys.modules["aiohttp"] = aiohttp
    sys.modules["aiohttp.web"] = web
    sys.modules["voluptuous"] = voluptuous
    sys.modules["homeassistant"] = homeassistant
    sys.modules["homeassistant.config_entries"] = config_entries
    sys.modules["homeassistant.components"] = components
    sys.modules["homeassistant.components.panel_custom"] = panel_custom
    sys.modules["homeassistant.components.http"] = http
    sys.modules["homeassistant.core"] = core
    sys.modules["homeassistant.helpers"] = helpers
    sys.modules["homeassistant.helpers.config_validation"] = config_validation
    sys.modules["homeassistant.helpers.issue_registry"] = issue_registry
    sys.modules["homeassistant.helpers.typing"] = typing_module


_install_homeassistant_stubs()

from custom_components.config_editor import (
    CONF_ALLOW_ALL_FILES,
    CONF_ALLOW_RESTART,
    CONF_ALLOW_SECRETS,
    CONF_ALLOW_YAML_RELOAD,
    CONF_ALLOWED_EXTENSIONS,
    CONF_BACKUP_KEEP_PER_FILE,
    CONF_BACKUP_SECRETS,
    CONF_EDITABLE_PATHS,
    CONF_IGNORED_DIRECTORIES,
    CONF_READ_ONLY_MODE,
    DOMAIN,
    ConfigEditorBackupRestoreView,
    ConfigEditorBackupsView,
    ConfigEditorBackupView,
    ConfigEditorCapabilitiesView,
    ConfigEditorDirectoryDeleteView,
    ConfigEditorDirectoryRenameView,
    ConfigEditorDirectoryView,
    ConfigEditorEntriesView,
    ConfigEditorFileDeleteView,
    ConfigEditorFileRenameView,
    ConfigEditorFilesView,
    ConfigEditorFileUpdateView,
    ConfigEditorFileView,
    ConfigEditorValidateView,
    async_setup,
    async_setup_entry,
    async_unload_entry,
    storage,
)
from custom_components.config_editor import options as options_module
from custom_components.config_editor.config_flow import ConfigEditorConfigFlow
from custom_components.config_editor.diagnostics import async_get_config_entry_diagnostics
from custom_components.config_editor.options import ALLOW_ALL_FILES_ISSUE


class FakeUser:
    def __init__(self, *, is_admin: bool) -> None:
        self.is_admin = is_admin


class FakeRequest(dict):
    def __init__(
        self,
        body: object,
        *,
        query: dict[str, str] | None = None,
        is_admin: bool = True,
    ) -> None:
        super().__init__()
        self["hass_user"] = FakeUser(is_admin=is_admin)
        self._body = body
        self.query = query or {}

    async def json(self) -> object:
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeConfig:
    def __init__(self, config_dir: Path) -> None:
        self.config_dir = str(config_dir)


class FakeHass:
    def __init__(
        self,
        config_dir: Path,
        *,
        allow_secrets: bool = False,
        allow_all_files: bool = False,
        backup_keep_per_file: int = 10,
        read_only_mode: bool = False,
        allow_restart: bool = True,
        allow_yaml_reload: bool = True,
        editable_paths: tuple[str, ...] = (),
        ignored_directories: tuple[str, ...] = (),
        allowed_extensions: tuple[str, ...] = (),
        backup_secrets: bool = False,
    ) -> None:
        self.config = FakeConfig(config_dir)
        self.created_issues = []
        self.deleted_issues = []
        self.data = {
            DOMAIN: {
                CONF_ALLOW_SECRETS: allow_secrets,
                CONF_ALLOW_ALL_FILES: allow_all_files,
                CONF_BACKUP_KEEP_PER_FILE: backup_keep_per_file,
                CONF_READ_ONLY_MODE: read_only_mode,
                CONF_ALLOW_RESTART: allow_restart,
                CONF_ALLOW_YAML_RELOAD: allow_yaml_reload,
                CONF_EDITABLE_PATHS: editable_paths,
                CONF_IGNORED_DIRECTORIES: ignored_directories,
                CONF_ALLOWED_EXTENSIONS: allowed_extensions,
                CONF_BACKUP_SECRETS: backup_secrets,
                "mutation_lock": asyncio.Lock(),
            }
        }

    async def async_add_executor_job(self, target):
        return target()


class FakeHttp:
    def __init__(self) -> None:
        self.static_paths = []
        self.views = []

    async def async_register_static_paths(self, paths) -> None:
        self.static_paths.extend(paths)

    def register_view(self, view) -> None:
        self.views.append(view)


class FakeConfigEntryFlow:
    def __init__(self) -> None:
        self.imports = []
        self.block_import = False
        self.import_started = asyncio.Event()
        self.release_import = asyncio.Event()

    async def async_init(self, domain: str, *, context: dict[str, str], data: dict[str, object]):
        self.import_started.set()
        if self.block_import:
            await self.release_import.wait()
        self.imports.append((domain, context, data))
        return {"type": "create_entry"}


class FakeConfigEntries:
    def __init__(self) -> None:
        self.flow = FakeConfigEntryFlow()


class FakeSetupHass(FakeHass):
    def __init__(self, config_dir: Path, *, allow_all_files: bool = False) -> None:
        super().__init__(config_dir, allow_all_files=allow_all_files)
        self.http = FakeHttp()
        self.config_entries = FakeConfigEntries()
        self.tasks = []

    def async_create_task(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.append(task)
        return task


class FakeConfigEntry:
    def __init__(self, options: dict[str, object]) -> None:
        self.options = options
        self.data = {}
        self.update_listeners = []
        self.unload_callbacks = []

    def add_update_listener(self, listener):
        self.update_listeners.append(listener)

        def remove_listener() -> None:
            self.update_listeners.remove(listener)

        return remove_listener

    def async_on_unload(self, callback) -> None:
        self.unload_callbacks.append(callback)


class ConfigFlowImportTest(unittest.TestCase):
    def test_yaml_import_creates_ui_config_entry_with_imported_options(self) -> None:
        flow = ConfigEditorConfigFlow()

        result = asyncio.run(
            flow.async_step_import(
                {
                    CONF_ALLOW_ALL_FILES: True,
                    CONF_ALLOW_SECRETS: True,
                    CONF_BACKUP_KEEP_PER_FILE: 7,
                }
            )
        )

        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["title"], "Config Editor Panel")
        self.assertEqual(result["data"], {})
        self.assertEqual(
            result["options"],
            {
                CONF_ALLOW_ALL_FILES: True,
                CONF_ALLOW_RESTART: True,
                CONF_ALLOW_SECRETS: True,
                CONF_ALLOW_YAML_RELOAD: True,
                CONF_ALLOWED_EXTENSIONS: [],
                CONF_BACKUP_KEEP_PER_FILE: 7,
                CONF_BACKUP_SECRETS: False,
                CONF_EDITABLE_PATHS: [],
                CONF_IGNORED_DIRECTORIES: [],
                CONF_READ_ONLY_MODE: False,
            },
        )

    def test_yaml_import_normalizes_advanced_options(self) -> None:
        flow = ConfigEditorConfigFlow()

        result = asyncio.run(
            flow.async_step_import(
                {
                    CONF_READ_ONLY_MODE: True,
                    CONF_ALLOW_RESTART: False,
                    CONF_ALLOW_YAML_RELOAD: False,
                    CONF_EDITABLE_PATHS: "packages, www/panel.json",
                    CONF_IGNORED_DIRECTORIES: "node_modules\n.snapshots",
                    CONF_ALLOWED_EXTENSIONS: "json, .txt",
                    CONF_BACKUP_SECRETS: True,
                }
            )
        )

        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(
            result["options"],
            {
                CONF_ALLOW_ALL_FILES: False,
                CONF_ALLOW_RESTART: False,
                CONF_ALLOW_SECRETS: False,
                CONF_ALLOW_YAML_RELOAD: False,
                CONF_ALLOWED_EXTENSIONS: [".json", ".txt"],
                CONF_BACKUP_KEEP_PER_FILE: 10,
                CONF_BACKUP_SECRETS: True,
                CONF_EDITABLE_PATHS: ["packages", "www/panel.json"],
                CONF_IGNORED_DIRECTORIES: ["node_modules", ".snapshots"],
                CONF_READ_ONLY_MODE: True,
            },
        )

    def test_yaml_import_aborts_when_config_entry_already_exists(self) -> None:
        flow = ConfigEditorConfigFlow()
        flow.current_entries.append(object())

        result = asyncio.run(flow.async_step_import({}))

        self.assertEqual(result, {"type": "abort", "reason": "single_instance_allowed"})


class ApiFileViewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.hass = FakeHass(self.root)
        self.view = ConfigEditorFileView(self.hass)
        self.capabilities_view = ConfigEditorCapabilitiesView(self.hass)
        self.files_view = ConfigEditorFilesView(self.hass)
        self.update_view = ConfigEditorFileUpdateView(self.hass)
        self.rename_view = ConfigEditorFileRenameView(self.hass)
        self.delete_view = ConfigEditorFileDeleteView(self.hass)
        self.validate_view = ConfigEditorValidateView(self.hass)
        self.entries_view = ConfigEditorEntriesView(self.hass)
        self.directory_view = ConfigEditorDirectoryView(self.hass)
        self.directory_rename_view = ConfigEditorDirectoryRenameView(self.hass)
        self.directory_delete_view = ConfigEditorDirectoryDeleteView(self.hass)
        self.backups_view = ConfigEditorBackupsView(self.hass)
        self.backup_view = ConfigEditorBackupView(self.hass)
        self.restore_view = ConfigEditorBackupRestoreView(self.hass)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_text(self, relative_path: str, content: str) -> Path:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_file_and_directory_views_do_not_expose_rest_mutation_methods(self) -> None:
        for view in (self.view, self.directory_view):
            with self.subTest(view=type(view).__name__):
                self.assertFalse(hasattr(view, "put"))
                self.assertFalse(hasattr(view, "patch"))
                self.assertFalse(hasattr(view, "delete"))

    def test_files_view_lists_editable_files(self) -> None:
        self.write_text("configuration.yaml", "root: true\n")
        self.write_text("folder/nested.yaml", "nested: true\n")

        response = asyncio.run(self.files_view.get(FakeRequest(None)))

        self.assertEqual(response.status, 200)
        self.assertEqual(
            [entry["path"] for entry in response.data["files"]],
            ["configuration.yaml", "folder/nested.yaml"],
        )

    def test_file_create_rename_and_delete_views(self) -> None:
        created = asyncio.run(self.view.post(FakeRequest({"path": "created.yaml", "content": "created: true\n"})))
        renamed = asyncio.run(
            self.rename_view.post(
                FakeRequest(
                    {
                        "path": "created.yaml",
                        "new_path": "renamed.yaml",
                        "sha256": created.data["sha256"],
                    }
                )
            )
        )
        deleted = asyncio.run(
            self.delete_view.post(
                FakeRequest(
                    {
                        "path": "renamed.yaml",
                        "sha256": renamed.data["sha256"],
                    }
                )
            )
        )

        self.assertEqual(created.status, 200)
        self.assertEqual(renamed.data["path"], "renamed.yaml")
        self.assertTrue(deleted.data["deleted"])
        self.assertFalse((self.root / "renamed.yaml").exists())

    def test_file_view_get_reads_file(self) -> None:
        self.write_text("configuration.yaml", "root: true\n")

        response = asyncio.run(self.view.get(FakeRequest(None, query={"path": "configuration.yaml"})))

        self.assertEqual(response.status, 200)
        self.assertEqual(response.data["content"], "root: true\n")

    def test_capabilities_view_reports_effective_runtime_options(self) -> None:
        hass = FakeHass(
            self.root,
            read_only_mode=True,
            allow_restart=False,
            allow_yaml_reload=True,
            editable_paths=("packages",),
            ignored_directories=("generated",),
            allowed_extensions=(".json",),
            backup_secrets=True,
        )
        view = ConfigEditorCapabilitiesView(hass)

        response = asyncio.run(view.get(FakeRequest(None)))

        self.assertEqual(response.status, 200)
        self.assertTrue(response.data["read_only_mode"])
        self.assertFalse(response.data["can_write_files"])
        self.assertFalse(response.data["can_reload_yaml"])
        self.assertFalse(response.data["can_restart"])
        self.assertEqual(response.data["editable_paths"], ["packages"])
        self.assertEqual(response.data["ignored_directories"], ["generated"])
        self.assertEqual(response.data["allowed_extensions"], [".json"])
        self.assertTrue(response.data["backup_secrets"])

    def test_read_only_mode_rejects_mutations_but_allows_reads_and_backup_preview(self) -> None:
        target = self.write_text("configuration.yaml", "old: true\n")
        update = storage.update_file(
            self.root,
            "configuration.yaml",
            "new: true\n",
            storage.file_sha256("old: true\n"),
        )
        backup_id = storage.list_backups(self.root, "configuration.yaml")["backups"][0]["id"]
        hass = FakeHass(self.root, read_only_mode=True)
        file_view = ConfigEditorFileView(hass)
        update_view = ConfigEditorFileUpdateView(hass)
        validate_view = ConfigEditorValidateView(hass)
        backup_view = ConfigEditorBackupView(hass)
        restore_view = ConfigEditorBackupRestoreView(hass)

        read_response = asyncio.run(file_view.get(FakeRequest(None, query={"path": "configuration.yaml"})))
        validate_response = asyncio.run(validate_view.post(FakeRequest({"content": "ok: true\n"})))
        preview_response = asyncio.run(
            backup_view.get(FakeRequest(None, query={"path": "configuration.yaml", "id": backup_id}))
        )
        update_response = asyncio.run(
            update_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "content": "blocked: true\n",
                        "sha256": update["sha256"],
                    }
                )
            )
        )
        restore_response = asyncio.run(
            restore_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "id": backup_id,
                        "sha256": update["sha256"],
                    }
                )
            )
        )

        self.assertEqual(read_response.status, 200)
        self.assertEqual(validate_response.status, 200)
        self.assertEqual(preview_response.data["content"], "old: true\n")
        self.assertEqual(update_response.status, 403)
        self.assertEqual(update_response.data["code"], "read_only_mode")
        self.assertEqual(restore_response.status, 403)
        self.assertEqual(restore_response.data["code"], "read_only_mode")
        self.assertEqual(target.read_text(encoding="utf-8"), "new: true\n")

    def test_api_passes_advanced_storage_options(self) -> None:
        hass = FakeHass(
            self.root,
            editable_paths=("custom_components/demo/options.json",),
            ignored_directories=("generated",),
            allowed_extensions=(".json",),
        )
        files_view = ConfigEditorFilesView(hass)
        file_view = ConfigEditorFileView(hass)
        self.write_text("dashboards/main.json", "{}\n")
        self.write_text("generated/hidden.yaml", "hidden: true\n")
        self.write_text("custom_components/demo/options.json", "{}\n")

        files_response = asyncio.run(files_view.get(FakeRequest(None)))
        custom_response = asyncio.run(
            file_view.get(FakeRequest(None, query={"path": "custom_components/demo/options.json"}))
        )
        hidden_response = asyncio.run(file_view.get(FakeRequest(None, query={"path": "generated/hidden.yaml"})))

        paths = {entry["path"] for entry in files_response.data["files"]}
        self.assertIn("dashboards/main.json", paths)
        self.assertIn("custom_components/demo/options.json", paths)
        self.assertNotIn("generated/hidden.yaml", paths)
        self.assertEqual(custom_response.status, 200)
        self.assertEqual(hidden_response.data["code"], "not_allowed")

    def test_api_error_branches_return_structured_responses(self) -> None:
        self.write_text("old.yaml", "value\n")
        self.write_text("existing.yaml", "value\n")
        self.write_text("folder/file.yaml", "value\n")

        empty_path = asyncio.run(
            self.update_view.post(
                FakeRequest(
                    {
                        "path": "",
                        "content": "new\n",
                        "sha256": storage.file_sha256("value\n"),
                    }
                )
            )
        )
        create_existing = asyncio.run(self.view.post(FakeRequest({"path": "old.yaml", "content": "new\n"})))
        rename_existing = asyncio.run(
            self.rename_view.post(
                FakeRequest(
                    {
                        "path": "old.yaml",
                        "new_path": "existing.yaml",
                        "sha256": storage.file_sha256("value\n"),
                    }
                )
            )
        )
        delete_stale = asyncio.run(self.delete_view.post(FakeRequest({"path": "old.yaml", "sha256": "0" * 64})))
        directory_rename_stale = asyncio.run(
            self.directory_rename_view.post(FakeRequest({"path": "folder", "new_path": "renamed", "version": "0" * 64}))
        )
        directory_delete_missing_version = asyncio.run(
            self.directory_delete_view.post(FakeRequest({"path": "folder", "version": ""}))
        )
        entries_denied = asyncio.run(self.entries_view.get(FakeRequest(None, query={"path": "deps"})))
        file_denied = asyncio.run(self.view.get(FakeRequest(None, query={"path": "secrets.yaml"})))

        self.assertEqual(empty_path.data["code"], "invalid_request")
        self.assertEqual(create_existing.data["code"], "target_exists")
        self.assertEqual(rename_existing.data["code"], "target_exists")
        self.assertEqual(delete_stale.data["code"], "conflict")
        self.assertEqual(directory_rename_stale.data["code"], "conflict")
        self.assertEqual(directory_delete_missing_version.data["code"], "invalid_request")
        self.assertEqual(entries_denied.data["code"], "not_allowed")
        self.assertEqual(file_denied.data["code"], "not_allowed")

    def test_directory_create_rename_and_delete_views(self) -> None:
        created = asyncio.run(self.directory_view.post(FakeRequest({"path": "folder"})))
        self.write_text("folder/file.yaml", "value\n")
        info = asyncio.run(self.directory_view.get(FakeRequest(None, query={"path": "folder"})))
        renamed = asyncio.run(
            self.directory_rename_view.post(
                FakeRequest(
                    {
                        "path": "folder",
                        "new_path": "renamed",
                        "version": info.data["version"],
                    }
                )
            )
        )
        renamed_info = asyncio.run(self.directory_view.get(FakeRequest(None, query={"path": "renamed"})))
        deleted = asyncio.run(
            self.directory_delete_view.post(
                FakeRequest(
                    {
                        "path": "renamed",
                        "version": renamed_info.data["version"],
                    }
                )
            )
        )

        self.assertTrue(created.data["created"])
        self.assertTrue(renamed.data["renamed"])
        self.assertTrue(deleted.data["deleted"])
        self.assertFalse((self.root / "renamed").exists())

    def test_validate_view_reports_yaml_syntax_errors(self) -> None:
        response = asyncio.run(self.validate_view.post(FakeRequest({"content": "broken: [\n"})))

        self.assertEqual(response.status, 200)
        self.assertFalse(response.data["valid"])
        self.assertEqual(response.data["kind"], "syntax")

    def test_json_body_errors_are_structured(self) -> None:
        invalid_json = asyncio.run(self.update_view.post(FakeRequest(ValueError("bad json"))))
        non_object = asyncio.run(self.update_view.post(FakeRequest(["not", "an", "object"])))

        self.assertEqual(invalid_json.status, 400)
        self.assertEqual(invalid_json.data["code"], "invalid_json")
        self.assertEqual(non_object.status, 400)
        self.assertEqual(non_object.data["code"], "invalid_json")

    def test_post_update_file_updates_existing_file(self) -> None:
        target = self.write_text("configuration.yaml", "old: true\n")

        response = asyncio.run(
            self.update_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "content": "new: true\n",
                        "sha256": storage.file_sha256("old: true\n"),
                    }
                )
            )
        )

        self.assertEqual(response.status, 200)
        self.assertEqual(target.read_text(encoding="utf-8"), "new: true\n")
        self.assertEqual(response.data["sha256"], storage.file_sha256("new: true\n"))
        self.assertFalse((self.root / "configuration.yaml.bak").exists())
        self.assertTrue((self.root / ".config_editor_backups").exists())

    def test_post_update_file_logs_action_without_content(self) -> None:
        self.write_text("configuration.yaml", "secret_token: old\n")

        with self.assertLogs("custom_components.config_editor.api", level="INFO") as logs:
            response = asyncio.run(
                self.update_view.post(
                    FakeRequest(
                        {
                            "path": "configuration.yaml",
                            "content": "secret_token: new\n",
                            "sha256": storage.file_sha256("secret_token: old\n"),
                        }
                    )
                )
            )

        self.assertEqual(response.status, 200)
        output = "\n".join(logs.output)
        self.assertIn("action=update_file", output)
        self.assertIn("path=configuration.yaml", output)
        self.assertNotIn("secret_token", output)

    def test_post_update_file_honors_allow_all_files(self) -> None:
        hass = FakeHass(self.root, allow_all_files=True)
        view = ConfigEditorFileUpdateView(hass)
        target = self.write_text("notes.txt", "old\n")

        response = asyncio.run(
            view.post(
                FakeRequest(
                    {
                        "path": "notes.txt",
                        "content": "new\n",
                        "sha256": storage.file_sha256("old\n"),
                    }
                )
            )
        )

        self.assertEqual(response.status, 200)
        self.assertEqual(target.read_text(encoding="utf-8"), "new\n")

    def test_post_update_file_rejects_non_string_content_without_writing(self) -> None:
        target = self.write_text("configuration.yaml", "old: true\n")

        response = asyncio.run(
            self.update_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "content": {"parsed": True},
                        "sha256": storage.file_sha256("old: true\n"),
                    }
                )
            )
        )

        self.assertEqual(response.status, 400)
        self.assertEqual(response.data["code"], "invalid_request")
        self.assertEqual(target.read_text(encoding="utf-8"), "old: true\n")

    def test_post_update_file_rejects_path_traversal(self) -> None:
        self.write_text("configuration.yaml", "old: true\n")
        outside = self.root.parent / f"{self.root.name}-outside.yaml"
        outside.write_text("outside: true\n", encoding="utf-8")
        try:
            response = asyncio.run(
                self.update_view.post(
                    FakeRequest(
                        {
                            "path": "../configuration.yaml",
                            "content": "new: true\n",
                            "sha256": storage.file_sha256("old: true\n"),
                        }
                    )
                )
            )

            self.assertEqual(response.status, 400)
            self.assertEqual(response.data["code"], "invalid_path")
            self.assertEqual(outside.read_text(encoding="utf-8"), "outside: true\n")
        finally:
            outside.unlink()

    def test_post_update_file_requires_admin(self) -> None:
        self.write_text("configuration.yaml", "old: true\n")

        with self.assertRaises(Exception) as context:
            asyncio.run(
                self.update_view.post(
                    FakeRequest(
                        {
                            "path": "configuration.yaml",
                            "content": "new: true\n",
                            "sha256": storage.file_sha256("old: true\n"),
                        },
                        is_admin=False,
                    )
                )
            )

        self.assertIn("Forbidden", type(context.exception).__name__)

    def test_directory_get_returns_lazy_version_for_mutations(self) -> None:
        self.write_text("folder/file.yaml", "value\n")

        response = asyncio.run(self.directory_view.get(FakeRequest(None, query={"path": "folder"})))

        self.assertEqual(response.status, 200)
        self.assertEqual(response.data["path"], "folder")
        self.assertEqual(len(response.data["version"]), 64)

    def test_entries_view_lists_only_direct_children(self) -> None:
        self.write_text("configuration.yaml", "root: true\n")
        self.write_text("folder/nested.yaml", "nested: true\n")
        self.write_text("folder/deep/hidden.yaml", "deep: true\n")

        root_response = asyncio.run(self.entries_view.get(FakeRequest(None, query={"path": ""})))
        folder_response = asyncio.run(self.entries_view.get(FakeRequest(None, query={"path": "folder"})))

        self.assertEqual(root_response.status, 200)
        self.assertEqual([entry["path"] for entry in root_response.data["files"]], ["configuration.yaml"])
        self.assertEqual([entry["path"] for entry in root_response.data["directories"]], ["folder"])
        self.assertEqual([entry["path"] for entry in folder_response.data["files"]], ["folder/nested.yaml"])
        self.assertEqual([entry["path"] for entry in folder_response.data["directories"]], ["folder/deep"])

    def test_entries_view_requires_admin(self) -> None:
        with self.assertRaises(Exception) as context:
            asyncio.run(self.entries_view.get(FakeRequest(None, query={"path": ""}, is_admin=False)))

        self.assertIn("Forbidden", type(context.exception).__name__)

    def test_backup_views_list_preview_and_restore(self) -> None:
        target = self.write_text("configuration.yaml", "old: true\n")
        update = asyncio.run(
            self.update_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "content": "new: true\n",
                        "sha256": storage.file_sha256("old: true\n"),
                    }
                )
            )
        )

        backups = asyncio.run(self.backups_view.get(FakeRequest(None, query={"path": "configuration.yaml"})))
        backup_id = backups.data["backups"][0]["id"]
        preview = asyncio.run(
            self.backup_view.get(FakeRequest(None, query={"path": "configuration.yaml", "id": backup_id}))
        )
        restored = asyncio.run(
            self.restore_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "id": backup_id,
                        "sha256": update.data["sha256"],
                    }
                )
            )
        )

        self.assertEqual(preview.data["content"], "old: true\n")
        self.assertEqual(restored.status, 200)
        self.assertEqual(target.read_text(encoding="utf-8"), "old: true\n")

    def test_backup_restore_rejects_stale_hash(self) -> None:
        target = self.write_text("configuration.yaml", "old: true\n")
        asyncio.run(
            self.update_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "content": "new: true\n",
                        "sha256": storage.file_sha256("old: true\n"),
                    }
                )
            )
        )
        backups = asyncio.run(self.backups_view.get(FakeRequest(None, query={"path": "configuration.yaml"})))

        response = asyncio.run(
            self.restore_view.post(
                FakeRequest(
                    {
                        "path": "configuration.yaml",
                        "id": backups.data["backups"][0]["id"],
                        "sha256": "0" * 64,
                    }
                )
            )
        )

        self.assertEqual(response.status, 409)
        self.assertEqual(target.read_text(encoding="utf-8"), "new: true\n")


class SetupEntryOptionsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_config_entry_setup_applies_options_without_legacy_update_listener(self) -> None:
        hass = FakeSetupHass(self.root)
        entry = FakeConfigEntry(
            {
                CONF_ALLOW_ALL_FILES: False,
                CONF_ALLOW_SECRETS: False,
                CONF_BACKUP_KEEP_PER_FILE: 2,
            }
        )

        self.assertTrue(asyncio.run(async_setup_entry(hass, entry)))
        self.assertEqual(len(entry.update_listeners), 0)
        self.assertEqual(len(entry.unload_callbacks), 0)
        self.assertFalse(hass.data[DOMAIN][CONF_ALLOW_ALL_FILES])
        self.assertEqual(hass.data[DOMAIN][CONF_BACKUP_KEEP_PER_FILE], 2)
        self.assertIs(entry.runtime_data, hass.data[DOMAIN]["runtime_data"])
        self.assertTrue(entry.runtime_data.loaded)
        self.assertFalse(entry.runtime_data.options.allow_all_files)
        self.assertEqual(entry.runtime_data.options.backup_keep_per_file, 2)
        self.assertIn((DOMAIN, ALLOW_ALL_FILES_ISSUE), hass.deleted_issues)

    def test_config_entry_diagnostics_return_safe_metadata_only(self) -> None:
        hass = FakeSetupHass(self.root)
        entry = FakeConfigEntry(
            {
                CONF_ALLOW_ALL_FILES: True,
                CONF_ALLOW_SECRETS: False,
                CONF_BACKUP_KEEP_PER_FILE: 4,
                CONF_READ_ONLY_MODE: True,
                CONF_ALLOW_RESTART: False,
                CONF_ALLOW_YAML_RELOAD: True,
                CONF_BACKUP_SECRETS: True,
                CONF_EDITABLE_PATHS: ("private/packages",),
                CONF_IGNORED_DIRECTORIES: ("private/generated",),
                CONF_ALLOWED_EXTENSIONS: (".json", ".txt"),
            }
        )
        self.assertTrue(asyncio.run(async_setup_entry(hass, entry)))

        diagnostics = asyncio.run(async_get_config_entry_diagnostics(hass, entry))
        encoded = json.dumps(diagnostics)

        self.assertEqual(diagnostics["domain"], DOMAIN)
        self.assertTrue(diagnostics["runtime"]["loaded"])
        self.assertTrue(diagnostics["options"]["allow_all_files"])
        self.assertTrue(diagnostics["options"]["read_only_mode"])
        self.assertFalse(diagnostics["options"]["allow_restart"])
        self.assertTrue(diagnostics["options"]["allow_yaml_reload"])
        self.assertTrue(diagnostics["options"]["backup_secrets"])
        self.assertEqual(diagnostics["options"]["editable_paths_count"], 1)
        self.assertEqual(diagnostics["options"]["ignored_directories_count"], 1)
        self.assertEqual(diagnostics["options"]["allowed_extensions_count"], 2)
        self.assertEqual(diagnostics["storage"]["backup_directory"], "not_created")
        self.assertNotIn(str(self.root), encoded)
        self.assertNotIn("private", encoded)
        self.assertNotIn("content", encoded)

    def test_config_entry_diagnostics_report_backup_directory_health(self) -> None:
        hass = FakeSetupHass(self.root)
        entry = FakeConfigEntry({CONF_BACKUP_KEEP_PER_FILE: 4})
        self.assertTrue(asyncio.run(async_setup_entry(hass, entry)))
        entry.runtime_data = "invalid"

        backup_root = self.root / ".config_editor_backups"
        backup_root.mkdir()
        diagnostics = asyncio.run(async_get_config_entry_diagnostics(hass, entry))
        self.assertEqual(diagnostics["storage"]["backup_directory"], "ok")

        backup_root.rmdir()
        backup_root.write_text("not a directory\n", encoding="utf-8")
        diagnostics = asyncio.run(async_get_config_entry_diagnostics(hass, entry))
        self.assertEqual(diagnostics["storage"]["backup_directory"], "unsafe")

        backup_root.unlink()
        outside = self.root.parent / f"{self.root.name}-backups"
        outside.mkdir()
        try:
            backup_root.symlink_to(outside, target_is_directory=True)
            diagnostics = asyncio.run(async_get_config_entry_diagnostics(hass, entry))
            self.assertEqual(diagnostics["storage"]["backup_directory"], "unsafe")
        finally:
            backup_root.unlink()
            outside.rmdir()

    def test_runtime_data_defaults_without_domain_and_ignores_missing_issue_registry(self) -> None:
        hass = types.SimpleNamespace(data={}, config=FakeConfig(self.root), created_issues=[], deleted_issues=[])

        runtime = options_module.runtime_data(hass)
        with mock.patch.object(options_module, "_issue_registry", return_value=None):
            options_module._sync_repair_issue(hass, runtime)

        self.assertFalse(runtime.loaded)
        self.assertIn(DOMAIN, hass.data)
        self.assertEqual(hass.created_issues, [])
        self.assertEqual(hass.deleted_issues, [])

    def test_yaml_setup_requests_config_entry_import_for_ui_management(self) -> None:
        async def run() -> None:
            hass = FakeSetupHass(self.root)
            yaml_options = {
                CONF_ALLOW_ALL_FILES: True,
                CONF_ALLOW_SECRETS: True,
                CONF_BACKUP_KEEP_PER_FILE: 6,
            }

            self.assertTrue(await async_setup(hass, {DOMAIN: yaml_options}))
            self.assertEqual(len(hass.tasks), 1)
            await hass.tasks[0]

            self.assertEqual(
                hass.config_entries.flow.imports,
                [(DOMAIN, {"source": "import"}, yaml_options)],
            )
            self.assertTrue(hass.data[DOMAIN][CONF_ALLOW_ALL_FILES])
            self.assertTrue(hass.data[DOMAIN][CONF_ALLOW_SECRETS])
            self.assertEqual(hass.data[DOMAIN][CONF_BACKUP_KEEP_PER_FILE], 6)

        asyncio.run(run())

    def test_yaml_setup_schedules_import_without_blocking_panel_registration(self) -> None:
        async def run() -> None:
            hass = FakeSetupHass(self.root)
            hass.config_entries.flow.block_import = True

            result = await asyncio.wait_for(async_setup(hass, {DOMAIN: {CONF_BACKUP_KEEP_PER_FILE: 6}}), timeout=1)

            self.assertTrue(result)
            self.assertEqual(len(hass.tasks), 1)
            self.assertGreaterEqual(len(hass.http.views), 1)
            self.assertEqual(hass.config_entries.flow.imports, [])

            await asyncio.wait_for(hass.config_entries.flow.import_started.wait(), timeout=1)
            hass.config_entries.flow.release_import.set()
            await asyncio.wait_for(hass.tasks[0], timeout=1)
            self.assertEqual(
                hass.config_entries.flow.imports,
                [(DOMAIN, {"source": "import"}, {CONF_BACKUP_KEEP_PER_FILE: 6})],
            )

        asyncio.run(run())

    def test_runtime_data_normalizes_advanced_option_defaults_and_lists(self) -> None:
        hass = FakeSetupHass(self.root)
        runtime = options_module.apply_options(
            hass,
            {
                CONF_EDITABLE_PATHS: ["packages", "", "packages"],
                CONF_IGNORED_DIRECTORIES: "node_modules, generated",
                CONF_ALLOWED_EXTENSIONS: ["json", ".TXT", ".json"],
            },
            yaml_configured=False,
        )

        self.assertFalse(runtime.options.read_only_mode)
        self.assertTrue(runtime.options.allow_restart)
        self.assertTrue(runtime.options.allow_yaml_reload)
        self.assertEqual(runtime.options.editable_paths, ("packages",))
        self.assertEqual(runtime.options.ignored_directories, ("node_modules", "generated"))
        self.assertEqual(runtime.options.allowed_extensions, (".json", ".txt"))
        self.assertFalse(runtime.options.backup_secrets)

    def test_ui_options_override_yaml_bootstrap_runtime_options(self) -> None:
        hass = FakeSetupHass(self.root)
        runtime = options_module.apply_options(
            hass,
            {
                CONF_READ_ONLY_MODE: False,
                CONF_ALLOW_RESTART: True,
                CONF_ALLOW_YAML_RELOAD: True,
            },
            yaml_configured=True,
        )

        runtime = options_module.apply_options(
            hass,
            {
                CONF_READ_ONLY_MODE: True,
                CONF_ALLOW_RESTART: False,
                CONF_ALLOW_YAML_RELOAD: False,
                CONF_ALLOWED_EXTENSIONS: "json",
            },
            yaml_configured=False,
        )

        self.assertTrue(runtime.yaml_configured)
        self.assertTrue(runtime.options.read_only_mode)
        self.assertFalse(runtime.options.allow_restart)
        self.assertFalse(runtime.options.allow_yaml_reload)
        self.assertEqual(runtime.options.allowed_extensions, (".json",))

    def test_config_entry_unload_clears_runtime_data_and_disables_api(self) -> None:
        hass = FakeSetupHass(self.root)
        entry = FakeConfigEntry(
            {
                CONF_ALLOW_ALL_FILES: True,
                CONF_ALLOW_SECRETS: True,
                CONF_BACKUP_KEEP_PER_FILE: 4,
            }
        )
        (self.root / "configuration.yaml").write_text("root: true\n", encoding="utf-8")

        self.assertTrue(asyncio.run(async_setup_entry(hass, entry)))
        self.assertTrue(entry.runtime_data.loaded)
        self.assertTrue(asyncio.run(async_unload_entry(hass, entry)))

        self.assertIsNone(entry.runtime_data)
        self.assertFalse(hass.data[DOMAIN]["runtime_data"].loaded)
        self.assertFalse(hass.data[DOMAIN]["loaded"])
        self.assertFalse(hass.data[DOMAIN][CONF_ALLOW_ALL_FILES])
        self.assertFalse(hass.data[DOMAIN][CONF_ALLOW_SECRETS])
        self.assertEqual(hass.data[DOMAIN][CONF_BACKUP_KEEP_PER_FILE], 10)
        self.assertIn((DOMAIN, ALLOW_ALL_FILES_ISSUE), hass.deleted_issues)

        response = asyncio.run(ConfigEditorFileView(hass).get(FakeRequest(None, query={"path": "configuration.yaml"})))

        self.assertEqual(response.status, 503)
        self.assertEqual(response.data["code"], "not_loaded")

    def test_ui_options_override_yaml_bootstrap_options(self) -> None:
        hass = FakeSetupHass(self.root)
        self.assertTrue(
            asyncio.run(
                async_setup(
                    hass,
                    {
                        DOMAIN: {
                            CONF_ALLOW_ALL_FILES: False,
                            CONF_ALLOW_SECRETS: False,
                            CONF_BACKUP_KEEP_PER_FILE: 3,
                        }
                    },
                )
            )
        )
        entry = FakeConfigEntry(
            {
                CONF_ALLOW_ALL_FILES: True,
                CONF_ALLOW_SECRETS: True,
                CONF_BACKUP_KEEP_PER_FILE: 99,
            }
        )

        self.assertTrue(asyncio.run(async_setup_entry(hass, entry)))

        self.assertTrue(hass.data[DOMAIN][CONF_ALLOW_ALL_FILES])
        self.assertTrue(hass.data[DOMAIN][CONF_ALLOW_SECRETS])
        self.assertEqual(hass.data[DOMAIN][CONF_BACKUP_KEEP_PER_FILE], 99)
        self.assertTrue(entry.runtime_data.loaded)

    def test_config_entry_unload_preserves_active_runtime_when_yaml_configured(self) -> None:
        hass = FakeSetupHass(self.root)
        self.assertTrue(
            asyncio.run(
                async_setup(
                    hass,
                    {
                        DOMAIN: {
                            CONF_ALLOW_ALL_FILES: True,
                            CONF_ALLOW_SECRETS: False,
                            CONF_BACKUP_KEEP_PER_FILE: 3,
                        }
                    },
                )
            )
        )
        entry = FakeConfigEntry(
            {
                CONF_ALLOW_ALL_FILES: False,
                CONF_ALLOW_SECRETS: True,
                CONF_BACKUP_KEEP_PER_FILE: 9,
            }
        )
        (self.root / "notes.txt").write_text("visible through YAML\n", encoding="utf-8")

        self.assertTrue(asyncio.run(async_setup_entry(hass, entry)))
        self.assertTrue(asyncio.run(async_unload_entry(hass, entry)))
        response = asyncio.run(ConfigEditorFileView(hass).get(FakeRequest(None, query={"path": "notes.txt"})))

        self.assertIsNone(entry.runtime_data)
        self.assertTrue(hass.data[DOMAIN]["runtime_data"].loaded)
        self.assertFalse(hass.data[DOMAIN][CONF_ALLOW_ALL_FILES])
        self.assertTrue(hass.data[DOMAIN][CONF_ALLOW_SECRETS])
        self.assertEqual(hass.data[DOMAIN][CONF_BACKUP_KEEP_PER_FILE], 9)
        self.assertEqual(response.status, 403)
        self.assertEqual(response.data["code"], "not_allowed")


if __name__ == "__main__":
    unittest.main()
