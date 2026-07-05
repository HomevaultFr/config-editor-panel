"""Config flow for Config Editor Panel."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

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
    DEFAULT_BACKUP_KEEP_PER_FILE,
    DEFAULT_BACKUP_SECRETS,
    DEFAULT_READ_ONLY_MODE,
    DOMAIN,
    MAX_BACKUP_KEEP_PER_FILE,
    MIN_BACKUP_KEEP_PER_FILE,
)
from .options import options_from_mapping

_OPTIONS_FLOW_BASE = getattr(config_entries, "OptionsFlowWithReload", config_entries.OptionsFlow)


def _list_value_for_form(values: dict[str, Any], key: str) -> str:
    value = values.get(key, "")
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple, set)):
        return ", ".join(item for item in value if isinstance(item, str))
    return ""


def _options_schema(options: dict[str, Any] | None = None) -> vol.Schema:
    values = options or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_READ_ONLY_MODE,
                default=values.get(CONF_READ_ONLY_MODE, DEFAULT_READ_ONLY_MODE),
            ): bool,
            vol.Optional(
                CONF_ALLOW_SECRETS,
                default=values.get(CONF_ALLOW_SECRETS, DEFAULT_ALLOW_SECRETS),
            ): bool,
            vol.Optional(
                CONF_ALLOW_ALL_FILES,
                default=values.get(CONF_ALLOW_ALL_FILES, DEFAULT_ALLOW_ALL_FILES),
            ): bool,
            vol.Optional(
                CONF_ALLOW_RESTART,
                default=values.get(CONF_ALLOW_RESTART, DEFAULT_ALLOW_RESTART),
            ): bool,
            vol.Optional(
                CONF_ALLOW_YAML_RELOAD,
                default=values.get(CONF_ALLOW_YAML_RELOAD, DEFAULT_ALLOW_YAML_RELOAD),
            ): bool,
            vol.Optional(
                CONF_BACKUP_KEEP_PER_FILE,
                default=values.get(CONF_BACKUP_KEEP_PER_FILE, DEFAULT_BACKUP_KEEP_PER_FILE),
            ): vol.All(vol.Coerce(int), vol.Range(min=MIN_BACKUP_KEEP_PER_FILE, max=MAX_BACKUP_KEEP_PER_FILE)),
            vol.Optional(
                CONF_EDITABLE_PATHS,
                default=_list_value_for_form(values, CONF_EDITABLE_PATHS),
            ): str,
            vol.Optional(
                CONF_IGNORED_DIRECTORIES,
                default=_list_value_for_form(values, CONF_IGNORED_DIRECTORIES),
            ): str,
            vol.Optional(
                CONF_ALLOWED_EXTENSIONS,
                default=_list_value_for_form(values, CONF_ALLOWED_EXTENSIONS),
            ): str,
            vol.Optional(
                CONF_BACKUP_SECRETS,
                default=values.get(CONF_BACKUP_SECRETS, DEFAULT_BACKUP_SECRETS),
            ): bool,
        }
    )


class ConfigEditorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):  # pyright: ignore[reportCallIssue,reportGeneralTypeIssues]
    """Handle a config flow for Config Editor Panel."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Create a single Config Editor Panel config entry."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(
                title="Config Editor Panel", data={}, options=options_from_mapping(user_input)
            )
        return self.async_show_form(step_id="user", data_schema=_options_schema())

    async def async_step_import(self, user_input: dict[str, Any]):
        """Import YAML configuration into a UI-managed config entry."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return self.async_create_entry(
            title="Config Editor Panel",
            data={},
            options=options_from_mapping(user_input),
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None):
        """Handle reconfiguration from the integrations UI."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_reload_and_abort(entry, data_updates={}, options=options_from_mapping(user_input))
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_options_schema(dict(entry.options)),
        )

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry: Any):
        """Create the options flow."""
        return ConfigEditorOptionsFlow()


class ConfigEditorOptionsFlow(_OPTIONS_FLOW_BASE):  # pyright: ignore[reportGeneralTypeIssues]
    """Handle Config Editor Panel options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=options_from_mapping(user_input))
        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(dict(self.config_entry.options)),
        )
