"""Admin-only Home Assistant Config Editor Panel."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .api import (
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
    register_api_views,
)
from .const import (
    API_BASE,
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
    DEFAULT_ALLOW_RESTART,
    DEFAULT_ALLOW_YAML_RELOAD,
    DEFAULT_BACKUP_KEEP_PER_FILE,
    DEFAULT_BACKUP_SECRETS,
    DEFAULT_READ_ONLY_MODE,
    DOMAIN,
    MAX_BACKUP_KEEP_PER_FILE,
    MIN_BACKUP_KEEP_PER_FILE,
    PANEL_ASSET_VERSION,
    PANEL_NAME,
    PANEL_URL_PATH,
    STATIC_URL,
)
from .options import ConfigEditorConfigEntry, apply_options, runtime_data, unload_entry_options

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = vol.Schema(
    {
        vol.Optional(DOMAIN, default={}): vol.Any(
            None,
            vol.Schema(
                {
                    vol.Optional(CONF_READ_ONLY_MODE, default=DEFAULT_READ_ONLY_MODE): cv.boolean,
                    vol.Optional(CONF_ALLOW_SECRETS, default=False): cv.boolean,
                    vol.Optional(CONF_ALLOW_ALL_FILES, default=False): cv.boolean,
                    vol.Optional(CONF_ALLOW_RESTART, default=DEFAULT_ALLOW_RESTART): cv.boolean,
                    vol.Optional(CONF_ALLOW_YAML_RELOAD, default=DEFAULT_ALLOW_YAML_RELOAD): cv.boolean,
                    vol.Optional(CONF_BACKUP_KEEP_PER_FILE, default=DEFAULT_BACKUP_KEEP_PER_FILE): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_BACKUP_KEEP_PER_FILE, max=MAX_BACKUP_KEEP_PER_FILE),
                    ),
                    vol.Optional(CONF_EDITABLE_PATHS, default=[]): vol.Any(str, [str]),
                    vol.Optional(CONF_IGNORED_DIRECTORIES, default=[]): vol.Any(str, [str]),
                    vol.Optional(CONF_ALLOWED_EXTENSIONS, default=[]): vol.Any(str, [str]),
                    vol.Optional(CONF_BACKUP_SECRETS, default=DEFAULT_BACKUP_SECRETS): cv.boolean,
                }
            ),
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def _async_import_yaml_config(hass: HomeAssistant, domain_config: dict[str, Any]) -> None:
    """Import YAML options into a config entry after setup has returned."""
    try:
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_IMPORT},
            data=domain_config,
        )
    except Exception:
        _LOGGER.exception("Failed to import Config Editor Panel YAML configuration")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Config Editor Panel integration."""
    domain_config = config.get(DOMAIN) or {}
    yaml_configured = DOMAIN in config
    apply_options(hass, domain_config, yaml_configured=yaml_configured)
    if yaml_configured:
        hass.async_create_task(_async_import_yaml_config(hass, dict(domain_config)))
    await _async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEditorConfigEntry) -> bool:
    """Set up Config Editor Panel from the integrations UI."""
    options = dict(getattr(entry, "options", {}) or getattr(entry, "data", {}) or {})
    entry.runtime_data = apply_options(hass, options, yaml_configured=False)
    await _async_register_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEditorConfigEntry) -> bool:
    """Unload a config entry and disable UI-owned runtime access."""
    unload_entry_options(hass)
    if hasattr(entry, "runtime_data"):
        entry.runtime_data = None
    return True


async def _async_register_panel(hass: HomeAssistant) -> None:
    domain_data = hass.data.setdefault(DOMAIN, {})
    runtime_data(hass)
    if domain_data.get("registered"):
        return

    static_dir = Path(__file__).parent / "www"
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(static_dir), cache_headers=False)])
    register_api_views(hass)

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_NAME,
        sidebar_title="Configuration",
        sidebar_icon="mdi:file-document-edit",
        module_url=f"{STATIC_URL}/config-editor-panel.js?v={PANEL_ASSET_VERSION}",
        require_admin=True,
    )
    domain_data["registered"] = True


__all__ = [
    "API_BASE",
    "CONF_ALLOW_ALL_FILES",
    "CONF_ALLOW_RESTART",
    "CONF_ALLOW_SECRETS",
    "CONF_ALLOW_YAML_RELOAD",
    "CONF_ALLOWED_EXTENSIONS",
    "CONF_BACKUP_KEEP_PER_FILE",
    "CONF_BACKUP_SECRETS",
    "CONF_EDITABLE_PATHS",
    "CONF_IGNORED_DIRECTORIES",
    "CONF_READ_ONLY_MODE",
    "CONFIG_SCHEMA",
    "DOMAIN",
    "ConfigEditorCapabilitiesView",
    "ConfigEditorBackupRestoreView",
    "ConfigEditorBackupsView",
    "ConfigEditorBackupView",
    "ConfigEditorDirectoryDeleteView",
    "ConfigEditorDirectoryRenameView",
    "ConfigEditorDirectoryView",
    "ConfigEditorEntriesView",
    "ConfigEditorFileDeleteView",
    "ConfigEditorFileRenameView",
    "ConfigEditorFileUpdateView",
    "ConfigEditorFileView",
    "ConfigEditorFilesView",
    "ConfigEditorValidateView",
    "async_setup",
    "async_setup_entry",
    "async_unload_entry",
]
