"""Runtime option helpers for Config Editor Panel."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from homeassistant.core import HomeAssistant

from .const import (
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
    DEFAULT_ALLOW_ALL_FILES,
    DEFAULT_ALLOW_RESTART,
    DEFAULT_ALLOW_SECRETS,
    DEFAULT_ALLOW_YAML_RELOAD,
    DEFAULT_ALLOWED_EXTENSIONS,
    DEFAULT_BACKUP_KEEP_PER_FILE,
    DEFAULT_BACKUP_SECRETS,
    DEFAULT_EDITABLE_PATHS,
    DEFAULT_IGNORED_DIRECTORIES,
    DEFAULT_READ_ONLY_MODE,
    DOMAIN,
)
from .storage_errors import ConfigEditorError

ALLOW_ALL_FILES_ISSUE = "allow_all_files_enabled"


@dataclass(frozen=True)
class ConfigEditorRuntimeOptions:
    """Resolved runtime options for storage/API calls."""

    allow_secrets: bool
    allow_all_files: bool
    backup_keep_per_file: int
    read_only_mode: bool
    allow_restart: bool
    allow_yaml_reload: bool
    editable_paths: tuple[str, ...]
    ignored_directories: tuple[str, ...]
    allowed_extensions: tuple[str, ...]
    backup_secrets: bool


def _default_runtime_options() -> ConfigEditorRuntimeOptions:
    """Return default runtime options."""
    return ConfigEditorRuntimeOptions(
        allow_secrets=DEFAULT_ALLOW_SECRETS,
        allow_all_files=DEFAULT_ALLOW_ALL_FILES,
        backup_keep_per_file=DEFAULT_BACKUP_KEEP_PER_FILE,
        read_only_mode=DEFAULT_READ_ONLY_MODE,
        allow_restart=DEFAULT_ALLOW_RESTART,
        allow_yaml_reload=DEFAULT_ALLOW_YAML_RELOAD,
        editable_paths=DEFAULT_EDITABLE_PATHS,
        ignored_directories=DEFAULT_IGNORED_DIRECTORIES,
        allowed_extensions=DEFAULT_ALLOWED_EXTENSIONS,
        backup_secrets=DEFAULT_BACKUP_SECRETS,
    )


@dataclass
class ConfigEditorRuntimeData:
    """Typed runtime state shared by config entries and API views."""

    mutation_lock: asyncio.Lock
    options: ConfigEditorRuntimeOptions = field(default_factory=_default_runtime_options)
    yaml_configured: bool = False
    loaded: bool = False


class ConfigEditorConfigEntry(Protocol):
    """Typed Home Assistant config entry surface used by this integration."""

    data: Mapping[str, Any]
    options: Mapping[str, Any]
    runtime_data: ConfigEditorRuntimeData | None


def _list_from_value(value: Any, *, extensions: bool = False) -> list[str]:
    """Return a deduplicated list from UI text or YAML list values."""
    if value is None:
        raw_values: list[Any] = []
    elif isinstance(value, str):
        raw_values = value.replace("\n", ",").split(",")
    elif isinstance(value, (list, tuple, set)):
        raw_values = list(value)
    else:
        raw_values = []

    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_values:
        if not isinstance(item, str):
            continue
        item = item.strip()
        if not item:
            continue
        if extensions:
            item = item.lower()
            if not item.startswith("."):
                item = f".{item}"
        if item in seen:
            continue
        seen.add(item)
        normalized.append(item)
    return normalized


def options_from_mapping(data: dict[str, Any]) -> dict[str, Any]:
    """Normalise Home Assistant config/options values."""
    return {
        CONF_ALLOW_SECRETS: data.get(CONF_ALLOW_SECRETS, DEFAULT_ALLOW_SECRETS) is True,
        CONF_ALLOW_ALL_FILES: data.get(CONF_ALLOW_ALL_FILES, DEFAULT_ALLOW_ALL_FILES) is True,
        CONF_BACKUP_KEEP_PER_FILE: int(data.get(CONF_BACKUP_KEEP_PER_FILE, DEFAULT_BACKUP_KEEP_PER_FILE)),
        CONF_READ_ONLY_MODE: data.get(CONF_READ_ONLY_MODE, DEFAULT_READ_ONLY_MODE) is True,
        CONF_ALLOW_RESTART: data.get(CONF_ALLOW_RESTART, DEFAULT_ALLOW_RESTART) is True,
        CONF_ALLOW_YAML_RELOAD: data.get(CONF_ALLOW_YAML_RELOAD, DEFAULT_ALLOW_YAML_RELOAD) is True,
        CONF_EDITABLE_PATHS: _list_from_value(data.get(CONF_EDITABLE_PATHS, DEFAULT_EDITABLE_PATHS)),
        CONF_IGNORED_DIRECTORIES: _list_from_value(data.get(CONF_IGNORED_DIRECTORIES, DEFAULT_IGNORED_DIRECTORIES)),
        CONF_ALLOWED_EXTENSIONS: _list_from_value(
            data.get(CONF_ALLOWED_EXTENSIONS, DEFAULT_ALLOWED_EXTENSIONS),
            extensions=True,
        ),
        CONF_BACKUP_SECRETS: data.get(CONF_BACKUP_SECRETS, DEFAULT_BACKUP_SECRETS) is True,
    }


def _options_from_mapping(data: dict[str, Any]) -> ConfigEditorRuntimeOptions:
    """Return typed runtime options from Home Assistant config/options values."""
    values = options_from_mapping(data)
    return ConfigEditorRuntimeOptions(
        allow_secrets=values[CONF_ALLOW_SECRETS],
        allow_all_files=values[CONF_ALLOW_ALL_FILES],
        backup_keep_per_file=values[CONF_BACKUP_KEEP_PER_FILE],
        read_only_mode=values[CONF_READ_ONLY_MODE],
        allow_restart=values[CONF_ALLOW_RESTART],
        allow_yaml_reload=values[CONF_ALLOW_YAML_RELOAD],
        editable_paths=tuple(values[CONF_EDITABLE_PATHS]),
        ignored_directories=tuple(values[CONF_IGNORED_DIRECTORIES]),
        allowed_extensions=tuple(values[CONF_ALLOWED_EXTENSIONS]),
        backup_secrets=values[CONF_BACKUP_SECRETS],
    )


def _sync_runtime_data(hass: HomeAssistant, runtime: ConfigEditorRuntimeData) -> None:
    """Keep legacy hass.data keys in sync for API compatibility."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    domain_data["runtime_data"] = runtime
    domain_data["mutation_lock"] = runtime.mutation_lock
    domain_data["yaml_configured"] = runtime.yaml_configured
    domain_data["loaded"] = runtime.loaded
    domain_data[CONF_ALLOW_SECRETS] = runtime.options.allow_secrets
    domain_data[CONF_ALLOW_ALL_FILES] = runtime.options.allow_all_files
    domain_data[CONF_BACKUP_KEEP_PER_FILE] = runtime.options.backup_keep_per_file
    domain_data[CONF_READ_ONLY_MODE] = runtime.options.read_only_mode
    domain_data[CONF_ALLOW_RESTART] = runtime.options.allow_restart
    domain_data[CONF_ALLOW_YAML_RELOAD] = runtime.options.allow_yaml_reload
    domain_data[CONF_EDITABLE_PATHS] = runtime.options.editable_paths
    domain_data[CONF_IGNORED_DIRECTORIES] = runtime.options.ignored_directories
    domain_data[CONF_ALLOWED_EXTENSIONS] = runtime.options.allowed_extensions
    domain_data[CONF_BACKUP_SECRETS] = runtime.options.backup_secrets


def _issue_registry():
    """Import Home Assistant repair issue registry when available."""
    try:
        from homeassistant.helpers import issue_registry as ir
    except (ImportError, AttributeError):
        return None
    return ir


def _sync_repair_issue(hass: HomeAssistant, runtime: ConfigEditorRuntimeData) -> None:
    """Create or clear the actionable repair issue for broad file access."""
    ir = _issue_registry()
    if ir is None:
        return
    if runtime.loaded and runtime.options.allow_all_files:
        severity = getattr(getattr(ir, "IssueSeverity", object), "WARNING", "warning")
        ir.async_create_issue(
            hass,
            DOMAIN,
            ALLOW_ALL_FILES_ISSUE,
            is_fixable=False,
            issue_domain=DOMAIN,
            severity=severity,
            translation_key=ALLOW_ALL_FILES_ISSUE,
        )
        return
    ir.async_delete_issue(hass, DOMAIN, ALLOW_ALL_FILES_ISSUE)


def runtime_data(hass: HomeAssistant) -> ConfigEditorRuntimeData:
    """Return typed runtime data, preserving existing hass.data state."""
    had_domain_data = DOMAIN in hass.data
    domain_data = hass.data.setdefault(DOMAIN, {})
    runtime = domain_data.get("runtime_data")
    if isinstance(runtime, ConfigEditorRuntimeData):
        return runtime

    lock = domain_data.get("mutation_lock")
    if lock is None:
        lock = asyncio.Lock()
    loaded = domain_data.get("loaded")
    if loaded is None:
        loaded = had_domain_data
    runtime = ConfigEditorRuntimeData(
        mutation_lock=lock,
        options=_options_from_mapping(domain_data),
        yaml_configured=domain_data.get("yaml_configured") is True,
        loaded=loaded is True,
    )
    _sync_runtime_data(hass, runtime)
    return runtime


def apply_options(hass: HomeAssistant, options: dict[str, Any], *, yaml_configured: bool) -> ConfigEditorRuntimeData:
    """Apply runtime options, letting UI config entries override YAML bootstrap values."""
    runtime = runtime_data(hass)
    if yaml_configured:
        runtime.yaml_configured = True
    runtime.options = _options_from_mapping(options)
    runtime.loaded = True
    _sync_runtime_data(hass, runtime)
    _sync_repair_issue(hass, runtime)
    return runtime


def unload_entry_options(hass: HomeAssistant) -> ConfigEditorRuntimeData:
    """Unload options owned by a config entry while preserving YAML setup."""
    runtime = runtime_data(hass)
    if not runtime.yaml_configured:
        runtime.options = _default_runtime_options()
        runtime.loaded = False
    _sync_runtime_data(hass, runtime)
    _sync_repair_issue(hass, runtime)
    return runtime


def runtime_options(hass: HomeAssistant) -> ConfigEditorRuntimeOptions:
    """Return resolved options for the current request."""
    runtime = runtime_data(hass)
    if not runtime.loaded:
        raise ConfigEditorError("not_loaded", "Config Editor Panel is not loaded", 503)
    return runtime.options


def mutation_lock(hass: HomeAssistant) -> asyncio.Lock:
    """Return the shared mutation lock."""
    return runtime_data(hass).mutation_lock
