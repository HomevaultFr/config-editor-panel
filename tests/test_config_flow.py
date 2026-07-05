from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FLOW_PATH = ROOT / "custom_components" / "config_editor" / "config_flow.py"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _install_config_flow_stubs() -> None:
    homeassistant = sys.modules.setdefault("homeassistant", types.ModuleType("homeassistant"))
    config_entries = types.ModuleType("homeassistant.config_entries")
    core = sys.modules.setdefault("homeassistant.core", types.ModuleType("homeassistant.core"))
    voluptuous = sys.modules.setdefault("voluptuous", types.ModuleType("voluptuous"))

    class ConfigFlow:
        def __init_subclass__(cls, **_kwargs: object) -> None:
            super().__init_subclass__()

        def __init__(self) -> None:
            self.entries: list[object] = []
            self.current_entries = self.entries
            self.reconfigure_entry: object | None = None

        def _async_current_entries(self) -> list[object]:
            return self.entries

        def _get_reconfigure_entry(self) -> object:
            if self.reconfigure_entry is None:
                self.reconfigure_entry = types.SimpleNamespace(options={})
            return self.reconfigure_entry

        def async_abort(self, *, reason: str) -> dict[str, object]:
            return {"type": "abort", "reason": reason}

        def async_create_entry(
            self,
            *,
            title: str,
            data: dict[str, object],
            options: dict[str, object] | None = None,
        ) -> dict[str, object]:
            return {"type": "create_entry", "title": title, "data": data, "options": options}

        def async_show_form(self, *, step_id: str, data_schema: object) -> dict[str, object]:
            return {"type": "form", "step_id": step_id, "data_schema": data_schema}

        def async_update_reload_and_abort(
            self,
            entry: object,
            *,
            data_updates: dict[str, object],
            options: dict[str, object],
        ) -> dict[str, object]:
            return {
                "type": "abort",
                "reason": "reconfigure_successful",
                "entry": entry,
                "data_updates": data_updates,
                "options": options,
            }

    class OptionsFlow:
        handler: str | None = None
        hass: object | None = None

        @property
        def config_entry(self) -> object:
            if self.hass is None or self.handler is None:
                raise ValueError("The config entry is not available during initialisation")
            return self.hass.config_entries.async_get_known_entry(self.handler)

        def async_create_entry(self, *, title: str, data: dict[str, object]) -> dict[str, object]:
            return {"type": "create_entry", "title": title, "data": data}

        def async_show_form(self, *, step_id: str, data_schema: object) -> dict[str, object]:
            return {"type": "form", "step_id": step_id, "data_schema": data_schema}

    class OptionsFlowWithReload(OptionsFlow):
        automatic_reload = True

    class Schema:
        def __init__(self, schema: object) -> None:
            self.schema = schema

    class Optional:
        def __init__(self, key: str, *, default: object = None) -> None:
            self.key = key
            self.default = default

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

    def callback(func):
        return func

    class HomeAssistant:
        pass

    def all_validator(*validators):
        def validate(value: object) -> object:
            for validator in validators:
                value = validator(value)
            return value

        return validate

    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    config_entries.OptionsFlowWithReload = OptionsFlowWithReload
    homeassistant.config_entries = config_entries
    core.callback = callback
    core.HomeAssistant = HomeAssistant
    voluptuous.Schema = Schema
    voluptuous.Optional = Optional
    voluptuous.All = all_validator
    voluptuous.Coerce = lambda target_type: target_type
    voluptuous.Range = Range
    sys.modules["homeassistant.config_entries"] = config_entries


_install_config_flow_stubs()

custom_components = types.ModuleType("custom_components")
custom_components.__path__ = [str(ROOT / "custom_components")]
config_editor = types.ModuleType("custom_components.config_editor")
config_editor.__path__ = [str(ROOT / "custom_components" / "config_editor")]
sys.modules.setdefault("custom_components", custom_components)
sys.modules.setdefault("custom_components.config_editor", config_editor)
SPEC = importlib.util.spec_from_file_location("custom_components.config_editor.config_flow", CONFIG_FLOW_PATH)
config_flow = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules["custom_components.config_editor.config_flow"] = config_flow
SPEC.loader.exec_module(config_flow)
ConfigEditorConfigFlow = config_flow.ConfigEditorConfigFlow
ConfigEditorOptionsFlow = config_flow.ConfigEditorOptionsFlow
from custom_components.config_editor.const import (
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
)

sys.modules.pop("custom_components.config_editor", None)
sys.modules.pop("custom_components", None)


class FakeConfigEntries:
    def __init__(self, entry: object) -> None:
        self.entry = entry

    def async_get_known_entry(self, _entry_id: str) -> object:
        return self.entry


def attach_entry_to_options_flow(flow: ConfigEditorOptionsFlow, entry: object) -> ConfigEditorOptionsFlow:
    flow.handler = getattr(entry, "entry_id", "config-editor-entry")
    flow.hass = types.SimpleNamespace(config_entries=FakeConfigEntries(entry))
    return flow


class ConfigFlowTest(unittest.TestCase):
    def test_user_flow_forms_create_and_single_instance_abort(self) -> None:
        async def run() -> None:
            flow = ConfigEditorConfigFlow()
            form = await flow.async_step_user()
            self.assertEqual(form["type"], "form")
            self.assertEqual(form["step_id"], "user")

            options = {
                CONF_ALLOW_SECRETS: True,
                CONF_ALLOW_ALL_FILES: True,
                CONF_BACKUP_KEEP_PER_FILE: 7,
            }
            created = await flow.async_step_user(options)
            self.assertEqual(created["type"], "create_entry")
            self.assertEqual(created["options"], config_flow.options_from_mapping(options))

            blocked = ConfigEditorConfigFlow()
            blocked.entries = [object()]
            abort = await blocked.async_step_user(options)
            self.assertEqual(abort["type"], "abort")
            self.assertEqual(abort["reason"], "single_instance_allowed")

        asyncio.run(run())

    def test_options_flow_uses_existing_options_and_saves_updates(self) -> None:
        async def run() -> None:
            entry = types.SimpleNamespace(entry_id="config-editor-entry", options={CONF_BACKUP_KEEP_PER_FILE: 3})
            flow = attach_entry_to_options_flow(ConfigEditorOptionsFlow(), entry)

            form = await flow.async_step_init()
            self.assertEqual(form["type"], "form")
            self.assertEqual(form["step_id"], "init")

            options = {
                CONF_ALLOW_SECRETS: False,
                CONF_ALLOW_ALL_FILES: False,
                CONF_BACKUP_KEEP_PER_FILE: 5,
            }
            saved = await flow.async_step_init(options)
            self.assertEqual(saved["type"], "create_entry")
            self.assertEqual(saved["data"], config_flow.options_from_mapping(options))

        asyncio.run(run())

    def test_reconfigure_flow_updates_options_and_reloads_entry(self) -> None:
        async def run() -> None:
            entry = types.SimpleNamespace(options={CONF_BACKUP_KEEP_PER_FILE: 3})
            flow = ConfigEditorConfigFlow()
            flow.reconfigure_entry = entry

            form = await flow.async_step_reconfigure()
            self.assertEqual(form["type"], "form")
            self.assertEqual(form["step_id"], "reconfigure")

            options = {
                CONF_ALLOW_SECRETS: True,
                CONF_ALLOW_ALL_FILES: False,
                CONF_BACKUP_KEEP_PER_FILE: 8,
            }
            result = await flow.async_step_reconfigure(options)
            self.assertEqual(result["type"], "abort")
            self.assertEqual(result["reason"], "reconfigure_successful")
            self.assertIs(result["entry"], entry)
            self.assertEqual(result["data_updates"], {})
            self.assertEqual(result["options"], config_flow.options_from_mapping(options))

        asyncio.run(run())

    def test_advanced_options_flow_normalizes_text_lists(self) -> None:
        async def run() -> None:
            entry = types.SimpleNamespace(entry_id="config-editor-entry", options={})
            flow = attach_entry_to_options_flow(ConfigEditorOptionsFlow(), entry)
            options = {
                CONF_READ_ONLY_MODE: True,
                CONF_ALLOW_SECRETS: True,
                CONF_ALLOW_ALL_FILES: False,
                CONF_ALLOW_RESTART: False,
                CONF_ALLOW_YAML_RELOAD: False,
                CONF_BACKUP_KEEP_PER_FILE: 3,
                CONF_EDITABLE_PATHS: "packages\ncustom_components/demo/options.json",
                CONF_IGNORED_DIRECTORIES: "generated, node_modules",
                CONF_ALLOWED_EXTENSIONS: "json, .txt",
                CONF_BACKUP_SECRETS: True,
            }

            result = await flow.async_step_init(options)

            self.assertEqual(result["type"], "create_entry")
            self.assertEqual(
                result["data"],
                {
                    CONF_READ_ONLY_MODE: True,
                    CONF_ALLOW_SECRETS: True,
                    CONF_ALLOW_ALL_FILES: False,
                    CONF_ALLOW_RESTART: False,
                    CONF_ALLOW_YAML_RELOAD: False,
                    CONF_BACKUP_KEEP_PER_FILE: 3,
                    CONF_EDITABLE_PATHS: ["packages", "custom_components/demo/options.json"],
                    CONF_IGNORED_DIRECTORIES: ["generated", "node_modules"],
                    CONF_ALLOWED_EXTENSIONS: [".json", ".txt"],
                    CONF_BACKUP_SECRETS: True,
                },
            )

        asyncio.run(run())

    def test_config_flow_returns_options_flow(self) -> None:
        entry = types.SimpleNamespace(entry_id="config-editor-entry", options={})
        flow = ConfigEditorConfigFlow.async_get_options_flow(entry)

        self.assertIsInstance(flow, ConfigEditorOptionsFlow)


if __name__ == "__main__":
    unittest.main()
