"""Diagnostics support for Config Editor Panel."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN, PANEL_ASSET_VERSION
from .options import ConfigEditorConfigEntry, ConfigEditorRuntimeData, runtime_data
from .storage_paths import BACKUP_DIR_NAME


def _backup_directory_status(config_root: str | Path) -> str:
    """Return backup directory health without exposing paths or contents."""
    backup_root = Path(config_root) / BACKUP_DIR_NAME
    if not backup_root.exists() and not backup_root.is_symlink():
        return "not_created"
    if backup_root.is_symlink():
        return "unsafe"
    if not backup_root.is_dir():
        return "unsafe"
    return "ok"


def _entry_runtime_data(hass: HomeAssistant, entry: ConfigEditorConfigEntry) -> ConfigEditorRuntimeData:
    """Return runtime data from the entry when available, otherwise hass data."""
    entry_runtime = getattr(entry, "runtime_data", None)
    if isinstance(entry_runtime, ConfigEditorRuntimeData):
        return entry_runtime
    return runtime_data(hass)


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEditorConfigEntry) -> dict[str, Any]:
    """Return safe diagnostics for a config entry."""
    runtime = _entry_runtime_data(hass, entry)
    options = runtime.options
    return {
        "domain": DOMAIN,
        "version": PANEL_ASSET_VERSION,
        "runtime": {
            "loaded": runtime.loaded,
            "yaml_configured": runtime.yaml_configured,
        },
        "options": {
            "allow_secrets": options.allow_secrets,
            "allow_all_files": options.allow_all_files,
            "backup_keep_per_file": options.backup_keep_per_file,
            "read_only_mode": options.read_only_mode,
            "allow_restart": options.allow_restart,
            "allow_yaml_reload": options.allow_yaml_reload,
            "backup_secrets": options.backup_secrets,
            "editable_paths_count": len(options.editable_paths),
            "ignored_directories_count": len(options.ignored_directories),
            "allowed_extensions_count": len(options.allowed_extensions),
        },
        "features": {
            "backup_preview": True,
            "backup_restore": True,
            "lazy_file_tree": True,
            "yaml_validation": True,
        },
        "storage": {
            "backup_directory": _backup_directory_status(hass.config.config_dir),
        },
    }
