from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
INIT_PATH = ROOT / "custom_components" / "config_editor" / "__init__.py"
CONFIG_FLOW_PATH = ROOT / "custom_components" / "config_editor" / "config_flow.py"
MANIFEST_PATH = ROOT / "custom_components" / "config_editor" / "manifest.json"
QUALITY_SCALE_PATH = ROOT / "custom_components" / "config_editor" / "quality_scale.yaml"
README_PATH = ROOT / "README.md"
CHECKS_WORKFLOW_PATH = ROOT / ".github" / "workflows" / "checks.yml"
RELEASE_WORKFLOW_PATH = ROOT / ".github" / "workflows" / "release.yml"
PACKAGE_PATH = ROOT / "package.json"
PYPROJECT_PATH = ROOT / "pyproject.toml"
PYRIGHT_CONFIG_PATH = ROOT / "pyrightconfig.json"
STORAGE_PATH = ROOT / "custom_components" / "config_editor" / "storage.py"
OPTIONS_PATH = ROOT / "custom_components" / "config_editor" / "options.py"
DIAGNOSTICS_PATH = ROOT / "custom_components" / "config_editor" / "diagnostics.py"
WWW_SRC_PATH = ROOT / "custom_components" / "config_editor" / "www" / "src"
TRANSLATIONS_PATH = ROOT / "custom_components" / "config_editor" / "translations"


class IntegrationContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.source = INIT_PATH.read_text(encoding="utf-8")
        self.tree = ast.parse(self.source)

    def test_defines_config_schema_with_boolean_options(self) -> None:
        assigned_names = {
            target.id
            for node in self.tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }

        self.assertIn("CONFIG_SCHEMA", assigned_names)
        self.assertIn("cv.boolean", self.source)
        self.assertIn("CONF_ALLOW_SECRETS", self.source)
        self.assertIn("CONF_ALLOW_ALL_FILES", self.source)
        self.assertIn("CONF_BACKUP_KEEP_PER_FILE", self.source)

    def test_async_setup_handles_empty_domain_config_without_bool_string_coercion(self) -> None:
        self.assertIn("config.get(DOMAIN) or {}", self.source)
        self.assertNotIn('bool(domain_config.get("allow_secrets"', self.source)
        self.assertNotIn('bool(domain_config.get("allow_all_files"', self.source)

    def test_manifest_enables_config_flow_with_options_flow(self) -> None:
        manifest = MANIFEST_PATH.read_text(encoding="utf-8")
        config_flow = CONFIG_FLOW_PATH.read_text(encoding="utf-8")

        self.assertIn('"config_flow": true', manifest)
        self.assertIn("ConfigEditorConfigFlow", config_flow)
        self.assertIn("ConfigEditorOptionsFlow", config_flow)
        self.assertIn("CONF_BACKUP_KEEP_PER_FILE", config_flow)
        self.assertIn("async_step_reconfigure", config_flow)
        self.assertIn("async_update_reload_and_abort", config_flow)
        self.assertIn("OptionsFlowWithReload", config_flow)
        self.assertNotIn("add_update_listener", self.source)

    def test_config_flow_translations_describe_every_option_field(self) -> None:
        expected_fields = {
            "read_only_mode",
            "allow_secrets",
            "allow_all_files",
            "allow_restart",
            "allow_yaml_reload",
            "backup_keep_per_file",
            "editable_paths",
            "ignored_directories",
            "allowed_extensions",
            "backup_secrets",
        }

        for locale in ("en", "fr"):
            with self.subTest(locale=locale):
                translations = json.loads((TRANSLATIONS_PATH / f"{locale}.json").read_text(encoding="utf-8"))
                user_step = translations["config"]["step"]["user"]
                reconfigure_step = translations["config"]["step"]["reconfigure"]
                options_step = translations["options"]["step"]["init"]

                self.assertEqual(expected_fields, set(user_step["data"]))
                self.assertEqual(expected_fields, set(reconfigure_step["data"]))
                self.assertEqual(expected_fields, set(options_step["data"]))
                self.assertEqual(expected_fields, set(user_step["data_description"]))
                self.assertEqual(expected_fields, set(reconfigure_step["data_description"]))
                self.assertEqual(expected_fields, set(options_step["data_description"]))
                self.assertIn("allow_all_files_enabled", translations["issues"])

    def test_readme_documents_removal_instructions(self) -> None:
        readme = README_PATH.read_text(encoding="utf-8")

        self.assertIn("## Removal", readme)
        self.assertIn("HACS", readme)
        self.assertIn("/config/custom_components/config_editor", readme)

    def test_readme_documents_gold_user_facing_sections(self) -> None:
        readme = README_PATH.read_text(encoding="utf-8")

        for heading in (
            "## Supported functionality",
            "## Use cases",
            "## Data update behavior",
            "## Known limitations",
            "## Supported devices and entities",
            "## Troubleshooting",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, readme)

    def test_quality_scale_tracks_completed_bronze_rules(self) -> None:
        quality_scale = yaml.safe_load(QUALITY_SCALE_PATH.read_text(encoding="utf-8"))
        rules = quality_scale["rules"]

        self.assertEqual("done", rules["config-flow"])
        self.assertEqual("done", rules["docs-removal-instructions"])
        self.assertEqual("done", rules["runtime-data"])
        self.assertEqual("done", rules["config-entry-unloading"])
        self.assertEqual("done", rules["test-coverage"])
        self.assertEqual("done", rules["diagnostics"])
        self.assertEqual("done", rules["docs-data-update"])
        self.assertEqual("done", rules["docs-examples"])
        self.assertEqual("done", rules["docs-known-limitations"])
        self.assertEqual("done", rules["docs-supported-functions"])
        self.assertEqual("done", rules["docs-troubleshooting"])
        self.assertEqual("done", rules["docs-use-cases"])
        self.assertEqual("done", rules["reconfiguration-flow"])
        self.assertEqual("done", rules["repair-issues"])
        self.assertEqual("done", rules["strict-typing"])
        self.assertEqual("exempt", rules["exception-translations"]["status"])

    def test_python_coverage_gate_is_above_quality_scale_minimum(self) -> None:
        pyproject = PYPROJECT_PATH.read_text(encoding="utf-8")

        self.assertIn("fail_under = 95", pyproject)

    def test_ci_runs_dependency_security_checks(self) -> None:
        checks = CHECKS_WORKFLOW_PATH.read_text(encoding="utf-8")

        self.assertIn("python -m pip check", checks)
        self.assertIn("python -m pip_audit -r requirements-dev.txt --strict", checks)
        self.assertIn("npm audit --audit-level=moderate", checks)

    def test_backend_storage_is_split_into_focused_modules(self) -> None:
        expected_modules = {
            "storage_errors.py",
            "storage_paths.py",
            "storage_atomic.py",
            "storage_backups.py",
            "storage_directories.py",
            "storage_yaml.py",
        }

        for module in expected_modules:
            self.assertTrue((ROOT / "custom_components" / "config_editor" / module).exists(), module)

        storage_source = STORAGE_PATH.read_text(encoding="utf-8")
        self.assertIn("from .storage_paths import", storage_source)
        self.assertIn("from .storage_atomic import", storage_source)
        self.assertIn("from .storage_backups import", storage_source)
        self.assertIn("from .storage_directories import", storage_source)
        self.assertIn("from .storage_yaml import", storage_source)

    def test_backend_api_and_options_are_split_into_focused_modules(self) -> None:
        self.assertTrue((ROOT / "custom_components" / "config_editor" / "api.py").exists())
        self.assertTrue((ROOT / "custom_components" / "config_editor" / "options.py").exists())

        api_source = (ROOT / "custom_components" / "config_editor" / "api.py").read_text(encoding="utf-8")
        options_source = OPTIONS_PATH.read_text(encoding="utf-8")

        self.assertIn("class ConfigEditorEntriesView", api_source)
        self.assertIn("def register_api_views", api_source)
        self.assertIn("ConfigEditorEntriesView(hass)", api_source)
        self.assertIn("class ConfigEditorRuntimeOptions", options_source)
        self.assertIn("register_api_views(hass)", self.source)

    def test_runtime_data_and_config_entry_unload_are_explicit(self) -> None:
        options_source = OPTIONS_PATH.read_text(encoding="utf-8")

        self.assertIn("class ConfigEditorRuntimeData", options_source)
        self.assertIn("class ConfigEditorConfigEntry(Protocol)", options_source)
        self.assertIn("ALLOW_ALL_FILES_ISSUE", options_source)
        self.assertIn("async_create_issue", options_source)
        self.assertIn("def runtime_data", options_source)
        self.assertIn("def unload_entry_options", options_source)
        self.assertIn("entry.runtime_data = apply_options", self.source)
        self.assertIn("entry.runtime_data = None", self.source)
        self.assertIn("entry: ConfigEditorConfigEntry", self.source)
        self.assertIn("unload_entry_options(hass)", self.source)

    def test_diagnostics_module_returns_safe_metadata(self) -> None:
        diagnostics_source = DIAGNOSTICS_PATH.read_text(encoding="utf-8")

        self.assertIn("async_get_config_entry_diagnostics", diagnostics_source)
        self.assertIn("backup_directory", diagnostics_source)
        self.assertNotIn("read_text", diagnostics_source)
        self.assertNotIn("iterdir", diagnostics_source)

    def test_frontend_controller_uses_static_template_module(self) -> None:
        controller_path = WWW_SRC_PATH / "config-editor-panel.js"
        controller = controller_path.read_text(encoding="utf-8")
        entrypoint = (ROOT / "custom_components" / "config_editor" / "www" / "config-editor-panel.js").read_text(
            encoding="utf-8"
        )

        self.assertTrue(controller_path.exists())
        self.assertFalse((WWW_SRC_PATH / "ha-config-editor-panel.js").exists())
        self.assertLessEqual(len(controller.splitlines()), 400)
        self.assertIn('import "./src/config-editor-panel.js";', entrypoint)
        self.assertTrue((WWW_SRC_PATH / "panel-template.js").exists())
        self.assertIn("renderPanelTemplate", controller)
        self.assertNotIn("this.innerHTML =", controller)
        self.assertNotIn("this._editorHost.clear();", controller)

    def test_ci_runs_type_checks_and_coverage(self) -> None:
        checks = CHECKS_WORKFLOW_PATH.read_text(encoding="utf-8")
        package_json = PACKAGE_PATH.read_text(encoding="utf-8")
        pyright_config = json.loads(PYRIGHT_CONFIG_PATH.read_text(encoding="utf-8"))

        self.assertIn("python -m coverage run -m unittest discover -s tests", checks)
        self.assertIn("npm run typecheck", checks)
        self.assertIn("npm run coverage:js", checks)
        self.assertIn('"typecheck": "pyright"', package_json)
        self.assertEqual("strict", pyright_config["typeCheckingMode"])
        self.assertIn(
            '"coverage:js": "c8 node tests/js_modules.mjs && c8 node tests/js_panel_regressions.mjs"',
            package_json,
        )

    def test_ci_runs_home_assistant_e2e_flow_coverage(self) -> None:
        checks = CHECKS_WORKFLOW_PATH.read_text(encoding="utf-8")

        self.assertIn("home-assistant-e2e", checks)
        self.assertIn("ghcr.io/home-assistant/home-assistant:2026.6.0", checks)
        self.assertIn("ghcr.io/home-assistant/home-assistant:stable", checks)
        self.assertIn("npm run test:e2e", checks)

    def test_release_workflow_packages_custom_component(self) -> None:
        release = RELEASE_WORKFLOW_PATH.read_text(encoding="utf-8")

        self.assertIn("workflow_dispatch", release)
        self.assertIn("scripts/check_release_version.py", release)
        self.assertIn("config-editor-panel-v${{ inputs.version }}.zip", release)
        self.assertIn("custom_components/config_editor", release)


if __name__ == "__main__":
    unittest.main()
