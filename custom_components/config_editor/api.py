"""HTTP API views for Config Editor Panel."""

from __future__ import annotations

import logging
from functools import partial
from pathlib import Path
from typing import Any

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from . import storage
from .const import API_BASE
from .options import ConfigEditorRuntimeOptions, mutation_lock, runtime_options

_LOGGER = logging.getLogger(__name__)


def _config_root(hass: HomeAssistant) -> Path:
    return Path(hass.config.config_dir)


def _require_admin(request: web.Request) -> None:
    user = request.get("hass_user")
    if user is None or not getattr(user, "is_admin", False):
        raise web.HTTPForbidden(reason="Admin access required")


def _json_error(view: HomeAssistantView, err: storage.ConfigEditorError) -> web.Response:
    return view.json_message(err.message, status_code=err.status, message_code=err.code)


def _require_mutation_allowed(options: ConfigEditorRuntimeOptions) -> None:
    if options.read_only_mode:
        raise storage.ConfigEditorError("read_only_mode", "Config Editor Panel is in read-only mode", 403)


def _storage_options(options: ConfigEditorRuntimeOptions) -> dict[str, Any]:
    return {
        "allow_secrets": options.allow_secrets,
        "allow_all_files": options.allow_all_files,
        "editable_paths": options.editable_paths,
        "ignored_directories": options.ignored_directories,
        "allowed_extensions": options.allowed_extensions,
    }


def _directory_options(options: ConfigEditorRuntimeOptions) -> dict[str, Any]:
    return {
        "allow_all_files": options.allow_all_files,
        "editable_paths": options.editable_paths,
        "ignored_directories": options.ignored_directories,
        "allowed_extensions": options.allowed_extensions,
    }


def _backup_options(options: ConfigEditorRuntimeOptions) -> dict[str, Any]:
    return {
        **_storage_options(options),
        "backup_secrets": options.backup_secrets,
    }


def _capabilities(options: ConfigEditorRuntimeOptions) -> dict[str, Any]:
    writable = not options.read_only_mode
    return {
        "read_only_mode": options.read_only_mode,
        "allow_restart": options.allow_restart,
        "allow_yaml_reload": options.allow_yaml_reload,
        "can_write_files": writable,
        "can_create": writable,
        "can_rename": writable,
        "can_delete": writable,
        "can_restore_backup": writable,
        "can_reload_yaml": writable and options.allow_yaml_reload,
        "can_restart": writable and options.allow_restart,
        "backup_secrets": options.backup_secrets,
        "editable_paths": list(options.editable_paths),
        "ignored_directories": list(options.ignored_directories),
        "allowed_extensions": list(options.allowed_extensions),
    }


async def _json_body(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except Exception as err:
        raise storage.ConfigEditorError("invalid_json", "Request body must be valid JSON", 400) from err
    if not isinstance(data, dict):
        raise storage.ConfigEditorError("invalid_json", "Request body must be a JSON object", 400)
    return data


def _string_field(data: dict[str, Any], name: str, *, allow_empty: bool = False) -> str:
    value = data.get(name)
    if not isinstance(value, str):
        raise storage.ConfigEditorError("invalid_request", f"{name} must be a string", 400)
    if not allow_empty and not value:
        raise storage.ConfigEditorError("invalid_request", f"{name} is required", 400)
    return value


def _request_user(request: web.Request) -> str:
    user = request.get("hass_user")
    if user is None:
        return "unknown"
    for attr in ("id", "name", "email"):
        value = getattr(user, attr, None)
        if value:
            return str(value)
    return "unknown"


def _log_admin_action(
    request: web.Request,
    action: str,
    path: str,
    *,
    ok: bool,
    code: str | None = None,
) -> None:
    level = logging.INFO if ok else logging.WARNING
    _LOGGER.log(
        level,
        "config_editor action=%s path=%s result=%s code=%s user=%s",
        action,
        path,
        "success" if ok else "error",
        code or "",
        _request_user(request),
    )


async def _update_file(view: HomeAssistantView, request: web.Request) -> web.Response:
    _require_admin(request)
    path = ""
    try:
        data = await _json_body(request)
        path = _string_field(data, "path")
        options = runtime_options(view.hass)
        _require_mutation_allowed(options)
        async with mutation_lock(view.hass):
            result = await view.hass.async_add_executor_job(
                partial(
                    storage.update_file,
                    _config_root(view.hass),
                    path,
                    _string_field(data, "content", allow_empty=True),
                    _string_field(data, "sha256"),
                    **_storage_options(options),
                    backup_keep_per_file=options.backup_keep_per_file,
                    backup_secrets=options.backup_secrets,
                )
            )
    except storage.ConfigEditorError as err:
        _log_admin_action(request, "update_file", path, ok=False, code=err.code)
        return _json_error(view, err)
    _log_admin_action(request, "update_file", result["path"], ok=True)
    return view.json(result)


async def _rename_file(view: HomeAssistantView, request: web.Request) -> web.Response:
    _require_admin(request)
    path = ""
    try:
        data = await _json_body(request)
        path = _string_field(data, "path")
        options = runtime_options(view.hass)
        _require_mutation_allowed(options)
        async with mutation_lock(view.hass):
            result = await view.hass.async_add_executor_job(
                partial(
                    storage.rename_file,
                    _config_root(view.hass),
                    path,
                    _string_field(data, "new_path"),
                    _string_field(data, "sha256"),
                    **_storage_options(options),
                )
            )
    except storage.ConfigEditorError as err:
        _log_admin_action(request, "rename_file", path, ok=False, code=err.code)
        return _json_error(view, err)
    _log_admin_action(request, "rename_file", result["path"], ok=True)
    return view.json(result)


async def _delete_file(view: HomeAssistantView, request: web.Request) -> web.Response:
    _require_admin(request)
    path = ""
    try:
        data = await _json_body(request)
        path = _string_field(data, "path")
        options = runtime_options(view.hass)
        _require_mutation_allowed(options)
        async with mutation_lock(view.hass):
            result = await view.hass.async_add_executor_job(
                partial(
                    storage.delete_file,
                    _config_root(view.hass),
                    path,
                    _string_field(data, "sha256"),
                    **_storage_options(options),
                )
            )
    except storage.ConfigEditorError as err:
        _log_admin_action(request, "delete_file", path, ok=False, code=err.code)
        return _json_error(view, err)
    _log_admin_action(request, "delete_file", result["path"], ok=True)
    return view.json(result)


async def _rename_directory(view: HomeAssistantView, request: web.Request) -> web.Response:
    _require_admin(request)
    path = ""
    try:
        data = await _json_body(request)
        path = _string_field(data, "path")
        options = runtime_options(view.hass)
        _require_mutation_allowed(options)
        async with mutation_lock(view.hass):
            result = await view.hass.async_add_executor_job(
                partial(
                    storage.rename_directory,
                    _config_root(view.hass),
                    path,
                    _string_field(data, "new_path"),
                    version=_string_field(data, "version"),
                    **_storage_options(options),
                )
            )
    except storage.ConfigEditorError as err:
        _log_admin_action(request, "rename_directory", path, ok=False, code=err.code)
        return _json_error(view, err)
    _log_admin_action(request, "rename_directory", result["path"], ok=True)
    return view.json(result)


async def _delete_directory(view: HomeAssistantView, request: web.Request) -> web.Response:
    _require_admin(request)
    path = ""
    try:
        data = await _json_body(request)
        path = _string_field(data, "path")
        options = runtime_options(view.hass)
        _require_mutation_allowed(options)
        async with mutation_lock(view.hass):
            result = await view.hass.async_add_executor_job(
                partial(
                    storage.delete_directory,
                    _config_root(view.hass),
                    path,
                    version=_string_field(data, "version"),
                    **_storage_options(options),
                )
            )
    except storage.ConfigEditorError as err:
        _log_admin_action(request, "delete_directory", path, ok=False, code=err.code)
        return _json_error(view, err)
    _log_admin_action(request, "delete_directory", result["path"], ok=True)
    return view.json(result)


class ConfigEditorEntriesView(HomeAssistantView):
    """List direct editable children for a config directory."""

    url = f"{API_BASE}/entries"
    name = "api:config_editor:entries"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
            entries = await self.hass.async_add_executor_job(
                partial(
                    storage.list_directory_entries,
                    _config_root(self.hass),
                    request.query.get("path", ""),
                    **_storage_options(options),
                )
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(entries)


class ConfigEditorCapabilitiesView(HomeAssistantView):
    """Return effective runtime capabilities for the panel UI."""

    url = f"{API_BASE}/capabilities"
    name = "api:config_editor:capabilities"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(_capabilities(options))


class ConfigEditorFilesView(HomeAssistantView):
    """List editable files."""

    url = f"{API_BASE}/files"
    name = "api:config_editor:files"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
            entries = await self.hass.async_add_executor_job(
                partial(
                    storage.list_entries,
                    _config_root(self.hass),
                    **_storage_options(options),
                )
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(entries)


class ConfigEditorFileView(HomeAssistantView):
    """Read or create an editable file."""

    url = f"{API_BASE}/file"
    name = "api:config_editor:file"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
            result = await self.hass.async_add_executor_job(
                partial(
                    storage.read_file,
                    _config_root(self.hass),
                    request.query.get("path", ""),
                    **_storage_options(options),
                )
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(result)

    async def post(self, request: web.Request) -> web.Response:
        """Create an editable file without overwriting."""
        _require_admin(request)
        path = ""
        try:
            data = await _json_body(request)
            path = _string_field(data, "path")
            options = runtime_options(self.hass)
            _require_mutation_allowed(options)
            async with mutation_lock(self.hass):
                result = await self.hass.async_add_executor_job(
                    partial(
                        storage.create_file,
                        _config_root(self.hass),
                        path,
                        _string_field(data, "content", allow_empty=True),
                        **_storage_options(options),
                    )
                )
        except storage.ConfigEditorError as err:
            _log_admin_action(request, "create_file", path, ok=False, code=err.code)
            return _json_error(self, err)
        _log_admin_action(request, "create_file", result["path"], ok=True)
        return self.json(result)


class ConfigEditorFileUpdateView(HomeAssistantView):
    """Update editable files using POST."""

    url = f"{API_BASE}/file/update"
    name = "api:config_editor:file:update"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Update an existing editable file."""
        return await _update_file(self, request)


class ConfigEditorFileRenameView(HomeAssistantView):
    """Rename editable files using POST."""

    url = f"{API_BASE}/file/rename"
    name = "api:config_editor:file:rename"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Rename an editable file."""
        return await _rename_file(self, request)


class ConfigEditorFileDeleteView(HomeAssistantView):
    """Delete editable files using POST."""

    url = f"{API_BASE}/file/delete"
    name = "api:config_editor:file:delete"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Delete an editable file."""
        return await _delete_file(self, request)


class ConfigEditorValidateView(HomeAssistantView):
    """Validate YAML content."""

    url = f"{API_BASE}/validate"
    name = "api:config_editor:validate"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            data = await _json_body(request)
            result = await self.hass.async_add_executor_job(
                partial(storage.validate_yaml, _string_field(data, "content", allow_empty=True))
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(result)


class ConfigEditorDirectoryView(HomeAssistantView):
    """Create an editable config directory."""

    url = f"{API_BASE}/directory"
    name = "api:config_editor:directory"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
            result = await self.hass.async_add_executor_job(
                partial(
                    storage.directory_info,
                    _config_root(self.hass),
                    request.query.get("path", ""),
                    **_directory_options(options),
                )
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(result)

    async def post(self, request: web.Request) -> web.Response:
        _require_admin(request)
        path = ""
        try:
            data = await _json_body(request)
            path = _string_field(data, "path")
            options = runtime_options(self.hass)
            _require_mutation_allowed(options)
            async with mutation_lock(self.hass):
                result = await self.hass.async_add_executor_job(
                    partial(
                        storage.create_directory,
                        _config_root(self.hass),
                        path,
                        **_directory_options(options),
                    )
                )
        except storage.ConfigEditorError as err:
            _log_admin_action(request, "create_directory", path, ok=False, code=err.code)
            return _json_error(self, err)
        _log_admin_action(request, "create_directory", result["path"], ok=True)
        return self.json(result)


class ConfigEditorBackupsView(HomeAssistantView):
    """List internal backups for an editable file."""

    url = f"{API_BASE}/backups"
    name = "api:config_editor:backups"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
            result = await self.hass.async_add_executor_job(
                partial(
                    storage.list_backups,
                    _config_root(self.hass),
                    request.query.get("path", ""),
                    **_backup_options(options),
                )
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(result)


class ConfigEditorBackupView(HomeAssistantView):
    """Preview an internal backup."""

    url = f"{API_BASE}/backup"
    name = "api:config_editor:backup"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        _require_admin(request)
        try:
            options = runtime_options(self.hass)
            result = await self.hass.async_add_executor_job(
                partial(
                    storage.read_backup,
                    _config_root(self.hass),
                    request.query.get("path", ""),
                    request.query.get("id", ""),
                    **_backup_options(options),
                )
            )
        except storage.ConfigEditorError as err:
            return _json_error(self, err)
        return self.json(result)


class ConfigEditorBackupRestoreView(HomeAssistantView):
    """Restore an internal backup."""

    url = f"{API_BASE}/backup/restore"
    name = "api:config_editor:backup:restore"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        _require_admin(request)
        path = ""
        try:
            data = await _json_body(request)
            path = _string_field(data, "path")
            options = runtime_options(self.hass)
            _require_mutation_allowed(options)
            async with mutation_lock(self.hass):
                result = await self.hass.async_add_executor_job(
                    partial(
                        storage.restore_backup,
                        _config_root(self.hass),
                        path,
                        _string_field(data, "id"),
                        _string_field(data, "sha256"),
                        **_backup_options(options),
                        backup_keep_per_file=options.backup_keep_per_file,
                    )
                )
        except storage.ConfigEditorError as err:
            _log_admin_action(request, "restore_backup", path, ok=False, code=err.code)
            return _json_error(self, err)
        _log_admin_action(request, "restore_backup", result["path"], ok=True)
        return self.json(result)


class ConfigEditorDirectoryRenameView(HomeAssistantView):
    """Rename editable directories using POST."""

    url = f"{API_BASE}/directory/rename"
    name = "api:config_editor:directory:rename"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Rename an editable directory."""
        return await _rename_directory(self, request)


class ConfigEditorDirectoryDeleteView(HomeAssistantView):
    """Delete editable directories using POST."""

    url = f"{API_BASE}/directory/delete"
    name = "api:config_editor:directory:delete"

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Delete an editable directory."""
        return await _delete_directory(self, request)


def register_api_views(hass: HomeAssistant) -> None:
    """Register Config Editor Panel API views."""
    hass.http.register_view(ConfigEditorCapabilitiesView(hass))
    hass.http.register_view(ConfigEditorEntriesView(hass))
    hass.http.register_view(ConfigEditorFilesView(hass))
    hass.http.register_view(ConfigEditorFileView(hass))
    hass.http.register_view(ConfigEditorFileUpdateView(hass))
    hass.http.register_view(ConfigEditorFileRenameView(hass))
    hass.http.register_view(ConfigEditorFileDeleteView(hass))
    hass.http.register_view(ConfigEditorValidateView(hass))
    hass.http.register_view(ConfigEditorDirectoryView(hass))
    hass.http.register_view(ConfigEditorBackupsView(hass))
    hass.http.register_view(ConfigEditorBackupView(hass))
    hass.http.register_view(ConfigEditorBackupRestoreView(hass))
    hass.http.register_view(ConfigEditorDirectoryRenameView(hass))
    hass.http.register_view(ConfigEditorDirectoryDeleteView(hass))
