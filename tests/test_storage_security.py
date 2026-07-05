from __future__ import annotations

import errno
import importlib.util
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
STORAGE_PATH = ROOT / "custom_components" / "config_editor" / "storage.py"
custom_components = types.ModuleType("custom_components")
custom_components.__path__ = [str(ROOT / "custom_components")]
config_editor = types.ModuleType("custom_components.config_editor")
config_editor.__path__ = [str(ROOT / "custom_components" / "config_editor")]
sys.modules.setdefault("custom_components", custom_components)
sys.modules.setdefault("custom_components.config_editor", config_editor)
SPEC = importlib.util.spec_from_file_location("custom_components.config_editor.storage", STORAGE_PATH)
storage = importlib.util.module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules["custom_components.config_editor.storage"] = storage
SPEC.loader.exec_module(storage)
from custom_components.config_editor import (
    storage_atomic,
    storage_backups,
    storage_directories,
    storage_paths,
    storage_yaml,
)

sys.modules.pop("custom_components.config_editor", None)
sys.modules.pop("custom_components", None)


class StorageSecurityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_text(self, relative_path: str, content: str, mode: int = 0o644) -> Path:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        path.chmod(mode)
        return path

    def assert_error(self, code: str, func, *args, **kwargs) -> storage.ConfigEditorError:
        with self.assertRaises(storage.ConfigEditorError) as cm:
            func(*args, **kwargs)
        self.assertEqual(cm.exception.code, code)
        return cm.exception

    def test_create_file_is_create_only_and_uses_exclusive_semantics(self) -> None:
        existing = self.write_text("automations.yaml", "old: true\n")

        self.assert_error("target_exists", storage.create_file, self.root, "automations.yaml", "")

        self.assertEqual(existing.read_text(encoding="utf-8"), "old: true\n")

    def test_create_file_removes_partial_target_after_write_failure(self) -> None:
        def partial_write(fd: int, data: bytes) -> None:
            os.write(fd, data[:4])
            os.close(fd)
            raise OSError(errno.ENOSPC, "No space left on device")

        with mock.patch.object(storage_atomic, "_write_fd", side_effect=partial_write):
            self.assert_error(
                "insufficient_storage",
                storage.create_file,
                self.root,
                "automations.yaml",
                "partial: true\n",
            )

        self.assertFalse((self.root / "automations.yaml").exists())

    def test_create_file_falls_back_when_hardlinks_are_not_supported(self) -> None:
        with mock.patch("os.link", side_effect=OSError(errno.EOPNOTSUPP, "Operation not supported")):
            result = storage.create_file(self.root, "automations.yaml", "value: true\n")

        self.assertEqual(result["sha256"], storage.file_sha256("value: true\n"))
        self.assertEqual((self.root / "automations.yaml").read_text(encoding="utf-8"), "value: true\n")
        leftovers = [path for path in self.root.iterdir() if path.name.startswith(".automations.yaml.create-")]
        self.assertEqual(leftovers, [])

    def test_create_file_cleans_temp_file_if_publish_reports_existing_target(self) -> None:
        with mock.patch.object(storage, "_publish_new_file", side_effect=FileExistsError()):
            self.assert_error("target_exists", storage.create_file, self.root, "automations.yaml", "value: true\n")

        self.assertFalse((self.root / "automations.yaml").exists())
        self.assertEqual([path for path in self.root.iterdir() if path.name.startswith(".automations.yaml.")], [])

    def test_content_size_and_encoding_errors_are_structured(self) -> None:
        invalid = self.root / "invalid.yaml"
        invalid.write_bytes(b"\xff")
        large = self.root / "large.yaml"
        large.write_text("x" * (storage.MAX_FILE_BYTES + 1), encoding="utf-8")

        self.assert_error("too_large", storage.create_file, self.root, "huge.yaml", "x" * (storage.MAX_FILE_BYTES + 1))
        self.assert_error("too_large", storage.read_file, self.root, "large.yaml")
        self.assert_error("invalid_encoding", storage.read_file, self.root, "invalid.yaml")

    def test_atomic_read_stat_and_open_errors_are_structured(self) -> None:
        missing = self.root / "missing.yaml"

        self.assert_error("filesystem_error", storage_atomic._read_text, missing, "read")
        self.assert_error("filesystem_error", storage_atomic._stat, missing, "inspect")

        fd = storage_atomic._secure_open_write(self.root / "plain.yaml", mode=0o600, exclusive=False)
        os.close(fd)
        self.assertTrue((self.root / "plain.yaml").exists())

    def test_update_file_requires_sha_and_preserves_mode_with_internal_backup(self) -> None:
        target = self.write_text("automations.yaml", "old: true\n", 0o640)
        old_hash = storage.file_sha256("old: true\n")

        self.assert_error("missing_sha256", storage.update_file, self.root, "automations.yaml", "new: true\n", "")
        result = storage.update_file(self.root, "automations.yaml", "new: true\n", old_hash)

        self.assertEqual(target.read_text(encoding="utf-8"), "new: true\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
        self.assertEqual(result["sha256"], storage.file_sha256("new: true\n"))
        self.assertFalse((self.root / "automations.yaml.bak").exists())
        backups = list((self.root / ".config_editor_backups").rglob("*"))
        backup_files = [path for path in backups if path.is_file()]
        self.assertEqual(len(backup_files), 1)
        self.assertEqual(backup_files[0].read_text(encoding="utf-8"), "old: true\n")
        self.assertEqual(stat.S_IMODE(backup_files[0].stat().st_mode), 0o600)

    def test_update_file_rejects_stale_initial_hash_before_creating_backup(self) -> None:
        self.write_text("automations.yaml", "old: true\n")

        self.assert_error("conflict", storage.update_file, self.root, "automations.yaml", "new: true\n", "0" * 64)

        self.assertFalse((self.root / ".config_editor_backups").exists())

    def test_update_and_restore_cleanup_temp_file_after_replace_failure(self) -> None:
        self.write_text("automations.yaml", "old: true\n")
        old_hash = storage.file_sha256("old: true\n")

        with mock.patch("os.replace", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error(
                "permission_denied",
                storage.update_file,
                self.root,
                "automations.yaml",
                "new: true\n",
                old_hash,
            )

        self.assertEqual((self.root / "automations.yaml").read_text(encoding="utf-8"), "old: true\n")
        self.assertEqual([path for path in self.root.iterdir() if path.name.startswith(".automations.yaml.tmp-")], [])

        storage.update_file(self.root, "automations.yaml", "new: true\n", old_hash)
        backup_id = storage.list_backups(self.root, "automations.yaml")["backups"][0]["id"]
        with mock.patch("os.replace", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assert_error(
                "insufficient_storage",
                storage.restore_backup,
                self.root,
                "automations.yaml",
                backup_id,
                storage.file_sha256("new: true\n"),
            )

        self.assertEqual((self.root / "automations.yaml").read_text(encoding="utf-8"), "new: true\n")
        self.assertEqual([path for path in self.root.iterdir() if path.name.startswith(".automations.yaml.tmp-")], [])

    def test_update_and_restore_ignore_temp_cleanup_failure_before_reraising(self) -> None:
        self.write_text("automations.yaml", "old: true\n")
        old_hash = storage.file_sha256("old: true\n")

        with (
            mock.patch("os.replace", side_effect=OSError(errno.EACCES, "Permission denied")),
            mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            self.assert_error(
                "permission_denied",
                storage.update_file,
                self.root,
                "automations.yaml",
                "new: true\n",
                old_hash,
            )

        storage.update_file(self.root, "automations.yaml", "new: true\n", old_hash)
        backup_id = storage.list_backups(self.root, "automations.yaml")["backups"][0]["id"]

        with (
            mock.patch("os.replace", side_effect=OSError(errno.EACCES, "Permission denied")),
            mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            self.assert_error(
                "permission_denied",
                storage.restore_backup,
                self.root,
                "automations.yaml",
                backup_id,
                storage.file_sha256("new: true\n"),
            )

    def test_update_and_restore_cleanup_after_unexpected_replace_error(self) -> None:
        self.write_text("automations.yaml", "old: true\n")
        old_hash = storage.file_sha256("old: true\n")

        with (
            mock.patch("os.replace", side_effect=RuntimeError("boom")),
            mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            with self.assertRaises(RuntimeError):
                storage.update_file(self.root, "automations.yaml", "new: true\n", old_hash)

        storage.update_file(self.root, "automations.yaml", "new: true\n", old_hash)
        backup_id = storage.list_backups(self.root, "automations.yaml")["backups"][0]["id"]

        with (
            mock.patch("os.replace", side_effect=RuntimeError("boom")),
            mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            with self.assertRaises(RuntimeError):
                storage.restore_backup(
                    self.root,
                    "automations.yaml",
                    backup_id,
                    storage.file_sha256("new: true\n"),
                )

    def test_backup_listing_preview_restore_and_configurable_rotation(self) -> None:
        target = self.write_text("automations.yaml", "one: true\n")
        first = storage.update_file(
            self.root,
            "automations.yaml",
            "two: true\n",
            storage.file_sha256("one: true\n"),
            backup_keep_per_file=2,
        )
        storage.update_file(
            self.root,
            "automations.yaml",
            "three: true\n",
            storage.file_sha256("two: true\n"),
            backup_keep_per_file=2,
        )
        storage.update_file(
            self.root,
            "automations.yaml",
            "four: true\n",
            storage.file_sha256("three: true\n"),
            backup_keep_per_file=2,
        )

        backups = storage.list_backups(self.root, "automations.yaml")
        self.assertEqual(len(backups["backups"]), 2)
        self.assertNotIn(first["backup"].split("/")[-1], {backup["id"] for backup in backups["backups"]})

        preview = storage.read_backup(self.root, "automations.yaml", backups["backups"][-1]["id"])
        self.assertEqual(preview["content"], "two: true\n")

        result = storage.restore_backup(
            self.root,
            "automations.yaml",
            backups["backups"][-1]["id"],
            storage.file_sha256("four: true\n"),
            backup_keep_per_file=2,
        )
        self.assertEqual(target.read_text(encoding="utf-8"), "two: true\n")
        self.assertEqual(result["sha256"], storage.file_sha256("two: true\n"))
        self.assertEqual(len(storage.list_backups(self.root, "automations.yaml")["backups"]), 2)

    def test_allowed_extensions_and_editable_paths_allow_extra_files_without_allow_all(self) -> None:
        self.write_text("dashboards/main.json", "{}\n")
        self.write_text("custom_components/demo/options.json", "{}\n")
        self.write_text("packages/readme.txt", "notes\n")

        self.assert_error("not_allowed", storage.read_file, self.root, "dashboards/main.json")
        result = storage.read_file(self.root, "dashboards/main.json", allowed_extensions=(".json",))
        self.assertEqual(result["content"], "{}\n")

        self.assert_error(
            "not_allowed",
            storage.read_file,
            self.root,
            "custom_components/demo/options.json",
            allowed_extensions=(".json",),
        )
        explicit = storage.read_file(
            self.root,
            "custom_components/demo/options.json",
            editable_paths=("custom_components/demo/options.json",),
            allowed_extensions=(".json",),
        )
        self.assertEqual(explicit["content"], "{}\n")

        self.assert_error(
            "not_allowed",
            storage.read_file,
            self.root,
            "packages/readme.txt",
            editable_paths=("packages",),
        )
        package_entries = storage.list_directory_entries(
            self.root,
            "packages",
            editable_paths=("packages",),
            allowed_extensions=(".txt",),
        )
        self.assertEqual([entry["path"] for entry in package_entries["files"]], ["packages/readme.txt"])

    def test_ignored_directories_hide_and_block_matching_subtrees(self) -> None:
        self.write_text("packages/generated/file.yaml", "hidden\n")
        self.write_text("packages/visible.yaml", "visible\n")
        self.write_text("other/generated.yaml", "visible\n")

        entries = storage.list_entries(self.root, ignored_directories=("packages/generated",))
        paths = {entry["path"] for entry in entries["files"]}

        self.assertIn("packages/visible.yaml", paths)
        self.assertIn("other/generated.yaml", paths)
        self.assertNotIn("packages/generated/file.yaml", paths)
        self.assert_error(
            "not_allowed",
            storage.read_file,
            self.root,
            "packages/generated/file.yaml",
            ignored_directories=("packages/generated",),
        )

        entries_by_name = storage.list_directory_entries(self.root, "packages", ignored_directories=("generated",))
        self.assertEqual([entry["path"] for entry in entries_by_name["files"]], ["packages/visible.yaml"])
        self.assertEqual(entries_by_name["directories"], [])

    def test_hard_denied_directories_ignore_extra_allow_options(self) -> None:
        self.write_text("deps/file.json", "{}\n")

        self.assert_error(
            "not_allowed",
            storage.read_file,
            self.root,
            "deps/file.json",
            allow_all_files=True,
            editable_paths=("deps",),
            allowed_extensions=(".json",),
        )

    def test_secret_backups_are_disabled_until_explicitly_allowed(self) -> None:
        target = self.write_text("secrets.yaml", "api_key: old\n")
        old_hash = storage.file_sha256("api_key: old\n")

        result = storage.update_file(
            self.root,
            "secrets.yaml",
            "api_key: new\n",
            old_hash,
            allow_secrets=True,
            backup_secrets=False,
        )

        self.assertIsNone(result["backup"])
        self.assertFalse((self.root / ".config_editor_backups").exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "api_key: new\n")
        self.assertEqual(
            storage.list_backups(self.root, "secrets.yaml", allow_secrets=True, backup_secrets=False),
            {"path": "secrets.yaml", "backups": []},
        )
        self.assert_error(
            "not_allowed",
            storage.read_backup,
            self.root,
            "secrets.yaml",
            "missing.yaml",
            allow_secrets=True,
            backup_secrets=False,
        )

        enabled = storage.update_file(
            self.root,
            "secrets.yaml",
            "api_key: newest\n",
            storage.file_sha256("api_key: new\n"),
            allow_secrets=True,
            backup_secrets=True,
        )
        self.assertIsNotNone(enabled["backup"])

    def test_backup_helpers_reject_unsafe_storage_and_missing_backups(self) -> None:
        rel = PurePosixPath("automations.yaml")

        self.assert_error("not_found", storage_backups._backup_file, self.root, rel, "missing")
        self.assert_error("invalid_path", storage_backups._backup_file, self.root, rel, "../missing")

        backup_root = self.root / ".config_editor_backups"
        backup_root.write_text("not a directory\n", encoding="utf-8")
        self.assert_error("not_allowed", storage_backups._backup_root, self.root)
        backup_root.unlink()

        bucket = storage_backups._backup_bucket(self.root, rel)
        unsafe = bucket / "unsafe"
        unsafe.mkdir()
        self.assert_error("not_allowed", storage_backups._backup_file, self.root, rel, "unsafe")
        self.assert_error("not_found", storage_backups._backup_file, self.root, rel, "missing.yaml")

        with (
            mock.patch.object(storage_backups, "_existing_backup_bucket", return_value=bucket),
            mock.patch.object(Path, "lstat", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            self.assert_error("permission_denied", storage_backups._backup_file, self.root, rel, "blocked.yaml")

    def test_backup_root_bucket_and_trash_report_lstat_and_chmod_errors(self) -> None:
        rel = PurePosixPath("automations.yaml")
        backup_root = self.root / ".config_editor_backups"
        backup_root.mkdir()

        empty_root = tempfile.TemporaryDirectory()
        self.addCleanup(empty_root.cleanup)
        with mock.patch.object(Path, "mkdir", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._backup_root, Path(empty_root.name))

        with mock.patch.object(Path, "lstat", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._backup_root, self.root)

        with mock.patch.object(Path, "chmod", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._backup_root, self.root)

        bucket = backup_root / storage_backups._backup_bucket_name(rel)
        bucket.mkdir()
        with (
            mock.patch.object(storage_backups, "_backup_root", return_value=backup_root),
            mock.patch.object(Path, "lstat", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            self.assert_error("permission_denied", storage_backups._backup_bucket, self.root, rel)

        bucket.rmdir()
        bucket.write_text("not a directory\n", encoding="utf-8")
        with mock.patch.object(storage_backups, "_backup_root", return_value=backup_root):
            self.assert_error("not_allowed", storage_backups._backup_bucket, self.root, rel)
        self.assert_error("not_allowed", storage_backups._existing_backup_bucket, self.root, rel)
        bucket.unlink()

        with (
            mock.patch.object(storage_backups, "_backup_root", return_value=backup_root),
            mock.patch.object(Path, "mkdir", side_effect=OSError(errno.ENOSPC, "No space left on device")),
        ):
            self.assert_error("insufficient_storage", storage_backups._backup_bucket, self.root, rel)

        with mock.patch.object(Path, "lstat", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._existing_backup_bucket, self.root, rel)

        trash = backup_root / ".trash"
        trash.mkdir()
        with (
            mock.patch.object(storage_backups, "_backup_root", return_value=backup_root),
            mock.patch.object(Path, "lstat", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            self.assert_error("permission_denied", storage_backups._trash_root, self.root)

        with (
            mock.patch.object(storage_backups, "_backup_root", return_value=backup_root),
            mock.patch.object(Path, "chmod", side_effect=OSError(errno.EACCES, "Permission denied")),
        ):
            self.assert_error("permission_denied", storage_backups._trash_root, self.root)

    def test_backup_write_handles_name_collisions_and_write_errors(self) -> None:
        rel = PurePosixPath("automations.yaml")
        original_open = storage_backups._secure_open_write
        calls = 0

        def collide_once(path: Path, *, mode: int, exclusive: bool) -> int:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise FileExistsError()
            return original_open(path, mode=mode, exclusive=exclusive)

        with mock.patch.object(storage_backups, "_secure_open_write", side_effect=collide_once):
            backup = storage_backups._write_backup(self.root, rel, "old: true\n")

        self.assertIn("automations.yaml", backup)
        self.assertEqual(len(list((self.root / ".config_editor_backups").rglob("*.yaml"))), 1)

        calls = 0

        def collide_then_fail(_path: Path, *, mode: int, exclusive: bool) -> int:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise FileExistsError()
            raise OSError(errno.ENOSPC, "No space left on device")

        with mock.patch.object(storage_backups, "_secure_open_write", side_effect=collide_then_fail):
            self.assert_error("insufficient_storage", storage_backups._write_backup, self.root, rel, "old: true\n")

        with mock.patch.object(storage_backups, "_secure_open_write", side_effect=OSError(errno.ENOSPC, "full")):
            self.assert_error("insufficient_storage", storage_backups._write_backup, self.root, rel, "old: true\n")

    def test_backup_read_and_rotation_errors_are_structured(self) -> None:
        rel = PurePosixPath("automations.yaml")
        bucket = storage_backups._backup_bucket(self.root, rel)
        big = bucket / "big.yaml"
        big.write_bytes(b"x" * (storage_paths.MAX_FILE_BYTES + 1))

        self.assert_error("too_large", storage_backups._read_backup_text, self.root, rel, "big.yaml")

        with mock.patch.object(Path, "iterdir", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._rotate_backups, bucket)

    def test_trash_root_rejects_unsafe_path_and_reports_create_errors(self) -> None:
        trash = self.root / ".config_editor_backups" / ".trash"
        trash.parent.mkdir()
        trash.write_text("not a directory\n", encoding="utf-8")

        self.assert_error("not_allowed", storage_backups._trash_root, self.root)
        trash.unlink()

        with mock.patch.object(Path, "mkdir", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._trash_root, self.root)

        trash.parent.mkdir(exist_ok=True)
        trash.mkdir()
        with mock.patch.object(Path, "chmod", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage_backups._trash_root, self.root)

    def test_restore_backup_requires_current_file_hash(self) -> None:
        target = self.write_text("automations.yaml", "one: true\n")
        storage.update_file(
            self.root,
            "automations.yaml",
            "two: true\n",
            storage.file_sha256("one: true\n"),
        )
        backup = storage.list_backups(self.root, "automations.yaml")["backups"][0]

        self.assert_error(
            "conflict",
            storage.restore_backup,
            self.root,
            "automations.yaml",
            backup["id"],
            "0" * 64,
        )
        self.assertEqual(target.read_text(encoding="utf-8"), "two: true\n")

    def test_update_file_rechecks_hash_after_preparing_replacement(self) -> None:
        target = self.write_text("automations.yaml", "old: true\n")
        old_hash = storage.file_sha256("old: true\n")
        original_prepare = storage._prepare_replacement

        def prepare_and_modify(path, data, original_stat):
            tmp_path = original_prepare(path, data, original_stat)
            target.write_text("external: true\n", encoding="utf-8")
            return tmp_path

        with mock.patch.object(storage, "_prepare_replacement", side_effect=prepare_and_modify):
            self.assert_error(
                "conflict",
                storage.update_file,
                self.root,
                "automations.yaml",
                "new: true\n",
                old_hash,
            )

        self.assertEqual(target.read_text(encoding="utf-8"), "external: true\n")
        self.assertFalse((self.root / ".config_editor_backups").exists())

    def test_restore_backup_rechecks_hash_after_preparing_replacement(self) -> None:
        target = self.write_text("automations.yaml", "old: true\n")
        old_hash = storage.file_sha256("old: true\n")
        storage.update_file(self.root, "automations.yaml", "new: true\n", old_hash)
        backup_id = storage.list_backups(self.root, "automations.yaml")["backups"][0]["id"]
        current_hash = storage.file_sha256("new: true\n")
        original_prepare = storage._prepare_replacement

        def prepare_and_modify(path, data, original_stat):
            tmp_path = original_prepare(path, data, original_stat)
            target.write_text("external: true\n", encoding="utf-8")
            return tmp_path

        with mock.patch.object(storage, "_prepare_replacement", side_effect=prepare_and_modify):
            self.assert_error(
                "conflict",
                storage.restore_backup,
                self.root,
                "automations.yaml",
                backup_id,
                current_hash,
            )

        self.assertEqual(target.read_text(encoding="utf-8"), "external: true\n")

    def test_update_file_refuses_backup_directory_symlink(self) -> None:
        self.write_text("automations.yaml", "old: true\n")
        outside = self.root.parent / f"{self.root.name}-outside"
        outside.mkdir()
        try:
            (self.root / ".config_editor_backups").symlink_to(outside, target_is_directory=True)

            self.assert_error(
                "not_allowed",
                storage.update_file,
                self.root,
                "automations.yaml",
                "new: true\n",
                storage.file_sha256("old: true\n"),
            )
            self.assertEqual((self.root / "automations.yaml").read_text(encoding="utf-8"), "old: true\n")
        finally:
            outside.rmdir()

    def test_rejects_path_traversal_and_backslash_forms(self) -> None:
        for candidate in (
            "../configuration.yaml",
            "folder/../../configuration.yaml",
            "./configuration.yaml",
            "folder//configuration.yaml",
            "/tmp/configuration.yaml",
            "C:\\configuration.yaml",
            "\\\\server\\share\\configuration.yaml",
            "folder\\..\\configuration.yaml",
            "%2e%2e/configuration.yaml",
            "%252e%252e/configuration.yaml",
            "folder/%00/configuration.yaml",
        ):
            with self.subTest(candidate=candidate):
                self.assert_error("invalid_path", storage.resolve_allowed_file, self.root, candidate)

    def test_denied_names_are_case_insensitive(self) -> None:
        for candidate in (
            "Custom_Components/integration/manifest.json",
            ".Config_Editor_Backups/old.yaml",
            "Secrets.yaml",
        ):
            with self.subTest(candidate=candidate):
                self.assert_error(
                    "not_allowed",
                    storage.resolve_allowed_file,
                    self.root,
                    candidate,
                    write=True,
                )

    def test_allow_all_files_exposes_non_yaml_text_files_but_not_internal_backups(self) -> None:
        storage_file = self.write_text(".storage/core.config_entries", "{}\n")
        text_file = self.write_text("notes.txt", "hello\n")
        backup_file = self.write_text(".config_editor_backups/old.yaml", "secret\n")

        self.assert_error("not_allowed", storage.read_file, self.root, ".storage/core.config_entries")
        self.assert_error("not_allowed", storage.read_file, self.root, "notes.txt")

        storage_result = storage.read_file(
            self.root,
            ".storage/core.config_entries",
            allow_all_files=True,
        )
        text_result = storage.read_file(self.root, "notes.txt", allow_all_files=True)

        self.assertEqual(storage_result["content"], storage_file.read_text(encoding="utf-8"))
        self.assertEqual(text_result["content"], text_file.read_text(encoding="utf-8"))
        entries = storage.list_entries(self.root, allow_all_files=True)
        paths = {entry["path"] for entry in entries["files"]}
        self.assertIn(".storage/core.config_entries", paths)
        self.assertIn("notes.txt", paths)
        self.assertNotIn(".config_editor_backups/old.yaml", paths)
        self.assert_error(
            "not_allowed",
            storage.read_file,
            self.root,
            ".config_editor_backups/old.yaml",
            allow_all_files=True,
        )
        self.assertTrue(backup_file.exists())

    def test_deps_directory_is_always_hidden_and_blocked(self) -> None:
        deps_file = self.write_text("deps/lib/generated.yaml", "ignored: true\n")

        default_entries = storage.list_entries(self.root)
        allow_all_entries = storage.list_entries(self.root, allow_all_files=True)

        self.assertNotIn("deps/lib/generated.yaml", {entry["path"] for entry in default_entries["files"]})
        self.assertNotIn("deps/lib/generated.yaml", {entry["path"] for entry in allow_all_entries["files"]})
        self.assertNotIn("deps", {entry["path"] for entry in allow_all_entries["directories"]})
        self.assert_error(
            "not_allowed",
            storage.read_file,
            self.root,
            "deps/lib/generated.yaml",
            allow_all_files=True,
        )
        self.assertTrue(deps_file.exists())

    def test_path_helpers_reject_missing_parents_not_files_and_bad_options(self) -> None:
        directory = self.root / "folder"
        directory.mkdir()

        self.assert_error("not_found", storage.resolve_allowed_file, self.root, "missing/child.yaml")
        (self.root / "folder.yaml").mkdir()
        self.write_text("filedir.yaml", "not a directory\n")
        self.assert_error("not_file", storage.resolve_allowed_file, self.root, "folder.yaml")
        self.assert_error("invalid_sha256", storage.delete_file, self.root, "folder", "not-a-hash")
        self.assert_error("invalid_request", storage_paths._backup_keep, "not-int")
        self.assert_error("invalid_request", storage_paths._backup_keep, 0)
        self.assert_error("invalid_path", storage.resolve_allowed_file, self.root, "")
        self.assert_error("invalid_path", storage.resolve_allowed_file, self.root, "C:folder.yaml")
        self.assertEqual(
            storage_paths._path_from_rel(self.root, PurePosixPath("folder/file.yaml")),
            self.root / "folder" / "file.yaml",
        )

        with mock.patch.object(Path, "is_file", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage.resolve_allowed_file, self.root, "folder.yaml")

        self.assert_error("not_directory", storage.resolve_allowed_directory, self.root, "filedir.yaml")
        self.assert_error("not_found", storage.resolve_allowed_directory, self.root, "missing", must_exist=True)

    def test_list_entries_does_not_compute_recursive_directory_versions(self) -> None:
        self.write_text("folder/file.yaml", "value\n")

        with mock.patch.object(storage, "directory_version", side_effect=AssertionError("too slow")):
            entries = storage.list_entries(self.root)

        self.assertEqual(
            entries["directories"], [{"path": "folder", "modified": (self.root / "folder").stat().st_mtime}]
        )

    def test_list_entries_skips_unwanted_and_unreachable_walk_entries(self) -> None:
        self.write_text("configuration.yaml", "root: true\n")
        self.write_text("notes.txt", "ignored\n")
        outside = self.root.parent / f"{self.root.name}-outside-list.yaml"
        outside.write_text("outside\n", encoding="utf-8")
        link = self.root / "link.yaml"
        link.symlink_to(outside)
        try:
            entries = storage.list_entries(self.root)
        finally:
            link.unlink()
            outside.unlink()

        self.assertEqual([entry["path"] for entry in entries["files"]], ["configuration.yaml"])

        with mock.patch.object(storage.os, "walk", return_value=[(str(self.root.parent), [], [])]):
            self.assertEqual(storage.list_entries(self.root), {"files": [], "directories": []})

        self.assertEqual([entry["path"] for entry in storage.list_files(self.root)], ["configuration.yaml"])

    def test_list_directory_entries_only_reads_direct_children(self) -> None:
        self.write_text("configuration.yaml", "root: true\n")
        self.write_text("folder/nested.yaml", "nested: true\n")
        self.write_text("folder/deep/hidden.yaml", "deep: true\n")
        self.write_text("deps/generated/hidden.yaml", "ignored: true\n")

        with mock.patch("os.walk", side_effect=AssertionError("recursive walk is too slow")):
            root_entries = storage.list_directory_entries(self.root, "")
            folder_entries = storage.list_directory_entries(self.root, "folder")

        self.assertEqual([entry["path"] for entry in root_entries["files"]], ["configuration.yaml"])
        self.assertEqual([entry["path"] for entry in root_entries["directories"]], ["folder"])
        self.assertEqual([entry["path"] for entry in folder_entries["files"]], ["folder/nested.yaml"])
        self.assertEqual([entry["path"] for entry in folder_entries["directories"]], ["folder/deep"])

    def test_list_directory_entries_and_backups_report_filesystem_errors(self) -> None:
        self.write_text("configuration.yaml", "root: true\n")

        with mock.patch.object(Path, "iterdir", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage.list_directory_entries, self.root, "")

        with mock.patch.object(Path, "is_dir", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage.list_directory_entries, self.root, "")

        self.assertEqual(
            storage.list_backups(self.root, "configuration.yaml"),
            {"path": "configuration.yaml", "backups": []},
        )
        storage.update_file(
            self.root,
            "configuration.yaml",
            "changed: true\n",
            storage.file_sha256("root: true\n"),
        )
        with mock.patch.object(Path, "iterdir", side_effect=OSError(errno.EACCES, "Permission denied")):
            self.assert_error("permission_denied", storage.list_backups, self.root, "configuration.yaml")

    def test_allow_all_files_can_update_non_yaml_files_with_hash(self) -> None:
        target = self.write_text("notes.txt", "old\n")

        result = storage.update_file(
            self.root,
            "notes.txt",
            "new\n",
            storage.file_sha256("old\n"),
            allow_all_files=True,
        )

        self.assertEqual(target.read_text(encoding="utf-8"), "new\n")
        self.assertEqual(result["sha256"], storage.file_sha256("new\n"))

    def test_directory_create_info_rename_and_delete_edge_cases(self) -> None:
        self.write_text("folder/file.yaml", "value\n")
        same_version = storage.directory_version(self.root, "folder")

        existing = storage.create_directory(self.root, "folder")
        self.assertFalse(existing["created"])

        with mock.patch.object(Path, "mkdir", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assert_error("insufficient_storage", storage.create_directory, self.root, "newfolder")

        self.assert_error("invalid_version", storage.rename_directory, self.root, "folder", "other", version="bad")
        same = storage.rename_directory(self.root, "folder", "folder", version=same_version)
        self.assertFalse(same["renamed"])

        self.write_text("existing/file.yaml", "value\n")
        self.assert_error(
            "target_exists", storage.rename_directory, self.root, "folder", "existing", version=same_version
        )

        self.assert_error(
            "invalid_path",
            storage.rename_directory,
            self.root,
            "folder",
            "folder/child",
            version=same_version,
        )

        with mock.patch.object(storage, "_rename_directory_no_replace", side_effect=OSError(errno.EACCES, "denied")):
            self.assert_error(
                "permission_denied", storage.rename_directory, self.root, "folder", "renamed", version=same_version
            )

        with mock.patch.object(storage, "_rename_directory_no_replace", side_effect=OSError(errno.EACCES, "denied")):
            self.assert_error("permission_denied", storage.delete_directory, self.root, "folder", version=same_version)

    def test_directory_tree_validation_rejects_unsafe_descendants(self) -> None:
        self.write_text("folder/file.yaml", "value\n")
        self.write_text("folder/secret.txt", "blocked\n")

        self.assert_error(
            "not_allowed",
            storage.delete_directory,
            self.root,
            "folder",
            version=storage.directory_version(self.root, "folder"),
        )
        (self.root / "folder" / "secret.txt").unlink()

        outside = self.root.parent / f"{self.root.name}-outside-dir"
        outside.mkdir()
        try:
            (self.root / "folder" / "linked").symlink_to(outside, target_is_directory=True)
            self.assert_error(
                "not_allowed",
                storage.delete_directory,
                self.root,
                "folder",
                version=storage.directory_version(self.root, "folder"),
            )
        finally:
            (self.root / "folder" / "linked").unlink()
            outside.rmdir()

        self.write_text("folder/www/app.js", "console.log('x');\n")
        self.assert_error(
            "not_allowed",
            storage.rename_directory,
            self.root,
            "folder",
            "deps/folder",
            version=storage.directory_version(self.root, "folder"),
            allow_all_files=True,
        )

    def test_directory_tree_helper_rejects_direct_invalid_roots(self) -> None:
        outside = self.root.parent / f"{self.root.name}-outside-tree"
        outside.mkdir()
        file_path = self.write_text("file.yaml", "value\n")
        symlink = self.root / "linked"
        symlink.symlink_to(outside, target_is_directory=True)
        disallowed = self.root / "custom_components"
        disallowed.mkdir()
        (self.root / "folder").mkdir()
        try:
            self.assert_error(
                "not_found", storage_directories._ensure_directory_tree_allowed, self.root, self.root / "missing"
            )
            self.assert_error("not_allowed", storage_directories._ensure_directory_tree_allowed, self.root, symlink)
            self.assert_error("outside_config", storage_directories._ensure_directory_tree_allowed, self.root, outside)
            self.assert_error("not_directory", storage_directories._ensure_directory_tree_allowed, self.root, file_path)
            self.assert_error(
                "not_allowed",
                storage_directories._ensure_directory_tree_allowed,
                self.root,
                disallowed,
            )
            with mock.patch.object(storage_directories.os, "walk", return_value=[(str(outside), [], [])]):
                self.assert_error(
                    "outside_config",
                    storage_directories._ensure_directory_tree_allowed,
                    self.root,
                    self.root,
                )
            self.assert_error(
                "not_allowed",
                storage_directories._ensure_directory_tree_allowed,
                self.root,
                self.root / "folder",
                destination_rel=PurePosixPath("deps/folder"),
                source_rel=PurePosixPath("folder"),
                allow_all_files=True,
            )
        finally:
            symlink.unlink()
            outside.rmdir()

    def test_directory_tree_helper_rejects_bad_child_entries(self) -> None:
        folder = self.root / "folder"
        folder.mkdir()
        (folder / "deps").mkdir()
        self.assert_error("not_allowed", storage_directories._ensure_directory_tree_allowed, self.root, folder)
        (folder / "deps").rmdir()

        (folder / "sub").mkdir()
        with mock.patch.object(storage_directories, "_is_directory_allowed", side_effect=[True, True, True, False]):
            self.assert_error(
                "not_allowed",
                storage_directories._ensure_directory_tree_allowed,
                self.root,
                folder,
                destination_rel=PurePosixPath("renamed"),
                source_rel=PurePosixPath("folder"),
            )
        with mock.patch.object(storage_directories, "_is_relative_to", side_effect=[True, False]):
            self.assert_error("outside_config", storage_directories._ensure_directory_tree_allowed, self.root, folder)
        (folder / "sub").rmdir()

        outside = self.root.parent / f"{self.root.name}-outside-file"
        outside.write_text("outside\n", encoding="utf-8")
        link = folder / "link.yaml"
        link.symlink_to(outside)
        try:
            self.assert_error("not_allowed", storage_directories._ensure_directory_tree_allowed, self.root, folder)
        finally:
            link.unlink()
            outside.unlink()

        if hasattr(os, "mkfifo"):
            fifo = folder / "pipe.yaml"
            os.mkfifo(fifo)
            self.assert_error("not_file", storage_directories._ensure_directory_tree_allowed, self.root, folder)
            fifo.unlink()

    def test_directory_version_handles_symlinks_and_digest_errors(self) -> None:
        self.write_text("folder/file.yaml", "value\n")
        self.write_text("folder/ignored.txt", "ignored\n")
        outside = self.root.parent / f"{self.root.name}-outside.yaml"
        outside.write_text("outside\n", encoding="utf-8")
        link = self.root / "folder" / "link.yaml"
        link.symlink_to(outside)
        try:
            version = storage.directory_version(self.root, "folder")
            self.assertEqual(len(version), 64)
        finally:
            link.unlink()
            outside.unlink()

        with mock.patch.object(
            storage_directories, "_file_digest_for_version", side_effect=OSError(errno.EACCES, "denied")
        ):
            self.assert_error("permission_denied", storage.directory_version, self.root, "folder")

        if hasattr(os, "mkfifo"):
            fifo = self.root / "folder" / "pipe.yaml"
            os.mkfifo(fifo)
            version = storage.directory_version(self.root, "folder")
            self.assertEqual(len(version), 64)
            fifo.unlink()

        with mock.patch.object(storage_directories, "_is_relative_to", side_effect=[True, False]):
            self.assert_error(
                "outside_config",
                storage_directories._ensure_directory_tree_allowed,
                self.root,
                self.root / "folder",
                allow_all_files=True,
            )

    def test_rejects_symlinked_file_and_parent(self) -> None:
        outside = self.root.parent / f"{self.root.name}-outside.yaml"
        outside.write_text("outside: true\n", encoding="utf-8")
        link = self.root / "link.yaml"
        link.symlink_to(outside)
        real_dir = self.root.parent / f"{self.root.name}-outside-dir"
        real_dir.mkdir()
        parent_link = self.root / "linked"
        parent_link.symlink_to(real_dir, target_is_directory=True)
        try:
            self.assert_error("not_allowed", storage.read_file, self.root, "link.yaml")
            self.assert_error("not_allowed", storage.create_file, self.root, "linked/file.yaml", "content\n")
            self.assertEqual(outside.read_text(encoding="utf-8"), "outside: true\n")
        finally:
            outside.unlink()
            real_dir.rmdir()

    def test_directory_rename_revalidates_destination_extensions(self) -> None:
        self.write_text("www/app.js", "console.log('x');\n")
        version = storage.directory_version(self.root, "www")

        self.assert_error("not_allowed", storage.rename_directory, self.root, "www", "assets", version=version)

        self.assertTrue((self.root / "www" / "app.js").exists())
        self.assertFalse((self.root / "assets").exists())

    def test_legacy_adjacent_backup_does_not_block_directory_delete(self) -> None:
        self.write_text("folder/file.yaml", "current\n")
        self.write_text("folder/file.yaml.bak", "legacy backup\n")
        version = storage.directory_version(self.root, "folder")

        result = storage.delete_directory(self.root, "folder", version=version)

        self.assertTrue(result["deleted"])
        self.assertFalse((self.root / "folder").exists())

    def test_folder_versions_are_required_for_directory_mutations(self) -> None:
        self.write_text("folder/file.yaml", "value\n")
        version = storage.directory_version(self.root, "folder")

        self.assert_error("missing_version", storage.rename_directory, self.root, "folder", "renamed")
        self.assert_error("conflict", storage.rename_directory, self.root, "folder", "renamed", version="0" * 64)

        result = storage.rename_directory(self.root, "folder", "renamed", version=version)
        self.assertTrue(result["renamed"])
        self.assertTrue((self.root / "renamed" / "file.yaml").exists())

    def test_file_rename_reports_conflict_if_destination_appears_during_rename(self) -> None:
        self.write_text("old.yaml", "value\n")
        expected_hash = storage.file_sha256("value\n")

        with (
            mock.patch.object(
                storage_atomic,
                "_renameat2_no_replace",
                side_effect=storage.ConfigEditorError(
                    "operation_not_supported",
                    "unsupported",
                    500,
                ),
            ),
            mock.patch("os.link", side_effect=FileExistsError()),
        ):
            self.assert_error(
                "target_exists",
                storage.rename_file,
                self.root,
                "old.yaml",
                "new.yaml",
                expected_hash,
            )

        self.assertEqual((self.root / "old.yaml").read_text(encoding="utf-8"), "value\n")

    def test_file_rename_and_delete_edge_cases_are_safe(self) -> None:
        self.write_text("old.yaml", "value\n")
        expected_hash = storage.file_sha256("value\n")

        self.assert_error("conflict", storage.rename_file, self.root, "old.yaml", "renamed.yaml", "0" * 64)
        same = storage.rename_file(self.root, "old.yaml", "old.yaml", expected_hash)
        self.assertEqual(same["path"], "old.yaml")

        self.write_text("existing.yaml", "value\n")
        self.assert_error("target_exists", storage.rename_file, self.root, "old.yaml", "existing.yaml", expected_hash)

        with mock.patch.object(storage, "_rename_file_no_replace", side_effect=OSError(errno.EACCES, "denied")):
            self.assert_error(
                "permission_denied", storage.rename_file, self.root, "old.yaml", "new.yaml", expected_hash
            )

        self.assert_error("conflict", storage.delete_file, self.root, "old.yaml", "0" * 64)
        with mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "denied")):
            self.assert_error("permission_denied", storage.delete_file, self.root, "old.yaml", expected_hash)

    def test_atomic_helpers_cover_fallback_and_error_paths(self) -> None:
        target = self.root / "target.yaml"
        target.write_text("value\n", encoding="utf-8")
        tmp_path = self.root / ".target.yaml.tmp"
        tmp_path.write_text("tmp\n", encoding="utf-8")

        storage_atomic._cleanup_path(self.root / "missing.yaml")
        with mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "denied")):
            storage_atomic._cleanup_path(tmp_path)
        self.assertTrue(tmp_path.exists())
        tmp_path.unlink()

        with mock.patch.object(storage_atomic, "_write_fd", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                storage_atomic._create_temp_file(target, b"value\n", mode=0o600)
        self.assertEqual([path for path in self.root.iterdir() if path.name.startswith(".target.yaml.create-")], [])

        with mock.patch.object(storage_atomic, "_secure_open_write", side_effect=FileExistsError()):
            self.assert_error(
                "target_exists", storage_atomic._write_final_file_exclusive, target, b"value\n", mode=0o600
            )

        with mock.patch.object(storage_atomic, "_secure_open_write", side_effect=OSError(errno.EACCES, "denied")):
            self.assert_error(
                "permission_denied",
                storage_atomic._write_final_file_exclusive,
                self.root / "new.yaml",
                b"value\n",
                mode=0o600,
            )

        with mock.patch.object(storage_atomic, "_write_fd", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                storage_atomic._write_final_file_exclusive(self.root / "runtime.yaml", b"value\n", mode=0o600)

        tmp_path = self.root / ".target.yaml.tmp"
        tmp_path.write_text("tmp\n", encoding="utf-8")
        with mock.patch("os.link", side_effect=FileExistsError()):
            self.assert_error(
                "target_exists",
                storage_atomic._publish_new_file,
                tmp_path,
                self.root / "other.yaml",
                b"value\n",
                mode=0o600,
            )

        tmp_path = self.root / ".target.yaml.tmp-eexist"
        tmp_path.write_text("tmp\n", encoding="utf-8")
        exists_err = OSError("exists")
        exists_err.errno = errno.EEXIST
        with mock.patch("os.link", side_effect=exists_err):
            self.assert_error(
                "target_exists",
                storage_atomic._publish_new_file,
                tmp_path,
                self.root / "other.yaml",
                b"value\n",
                mode=0o600,
            )

        with mock.patch("os.link", side_effect=OSError(errno.EACCES, "denied")):
            self.assert_error(
                "permission_denied",
                storage_atomic._publish_new_file,
                self.root / "missing-tmp.yaml",
                self.root / "new.yaml",
                b"value\n",
                mode=0o600,
            )

    def test_prepare_replacement_cleans_up_after_generic_write_failure(self) -> None:
        target = self.write_text("target.yaml", "old\n")

        with (
            mock.patch.object(storage_atomic, "_write_fd", side_effect=RuntimeError("boom")),
            mock.patch("os.close", side_effect=OSError(errno.EBADF, "bad fd")),
            mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "denied")),
        ):
            with self.assertRaises(RuntimeError):
                storage_atomic._prepare_replacement(target, b"new\n", target.stat())

    def test_renameat2_error_mapping_and_link_fallback_cleanup(self) -> None:
        old_path = self.write_text("old.yaml", "value\n")
        new_path = self.root / "new.yaml"

        with mock.patch.dict(storage_atomic.RENAMEAT2_SYSCALLS, {}, clear=True):
            self.assert_error("operation_not_supported", storage_atomic._renameat2_no_replace, old_path, new_path)

        class FakeLibc:
            def syscall(self, *_args):
                return -1

        for err_no, code in (
            (errno.EEXIST, "target_exists"),
            (errno.ENOSYS, "operation_not_supported"),
            (errno.EACCES, "permission_denied"),
        ):
            with (
                self.subTest(err_no=err_no),
                mock.patch.object(storage_atomic.ctypes, "CDLL", return_value=FakeLibc()),
                mock.patch.object(storage_atomic.ctypes, "get_errno", return_value=err_no),
            ):
                self.assert_error(code, storage_atomic._renameat2_no_replace, old_path, new_path)

        with (
            mock.patch.object(
                storage_atomic,
                "_renameat2_no_replace",
                side_effect=storage.ConfigEditorError("operation_not_supported", "unsupported", 500),
            ),
            mock.patch.object(Path, "unlink", side_effect=OSError(errno.EACCES, "denied")),
        ):
            self.assert_error("permission_denied", storage_atomic._rename_file_no_replace, old_path, new_path)

        self.assertTrue(old_path.exists())
        self.assertTrue(new_path.exists())
        new_path.unlink()

        with mock.patch.object(
            storage_atomic,
            "_renameat2_no_replace",
            side_effect=storage.ConfigEditorError("target_exists", "exists", 409),
        ):
            self.assert_error("target_exists", storage_atomic._rename_file_no_replace, old_path, new_path)

        eexist_err = OSError("exists")
        eexist_err.errno = errno.EEXIST
        with (
            mock.patch.object(
                storage_atomic,
                "_renameat2_no_replace",
                side_effect=storage.ConfigEditorError("operation_not_supported", "unsupported", 500),
            ),
            mock.patch("os.link", side_effect=eexist_err),
        ):
            self.assert_error("target_exists", storage_atomic._rename_file_no_replace, old_path, new_path)

        with (
            mock.patch.object(
                storage_atomic,
                "_renameat2_no_replace",
                side_effect=storage.ConfigEditorError("operation_not_supported", "unsupported", 500),
            ),
            mock.patch("os.link", side_effect=OSError(errno.EACCES, "denied")),
        ):
            self.assert_error("permission_denied", storage_atomic._rename_file_no_replace, old_path, new_path)

    def test_directory_rename_reports_conflict_if_destination_appears_during_rename(self) -> None:
        self.write_text("folder/file.yaml", "value\n")
        version = storage.directory_version(self.root, "folder")

        with mock.patch.object(
            storage,
            "_rename_directory_no_replace",
            side_effect=storage.ConfigEditorError("target_exists", "Target already exists", 409),
        ):
            self.assert_error(
                "target_exists",
                storage.rename_directory,
                self.root,
                "folder",
                "renamed",
                version=version,
            )

        self.assertTrue((self.root / "folder" / "file.yaml").exists())
        self.assertFalse((self.root / "renamed").exists())

    def test_yaml_validator_accepts_valid_three_space_indentation(self) -> None:
        result = storage.validate_yaml("outer:\n   inner: 1\n")

        self.assertTrue(result["valid"])

    def test_yaml_validator_accepts_home_assistant_custom_tag_shapes(self) -> None:
        result = storage.validate_yaml(
            "\n".join(
                [
                    "scalar: !secret api_key",
                    "sequence: !include_dir_merge_list",
                    "  - automations",
                    "mapping: !input",
                    "  entity: light.office",
                    "",
                ]
            )
        )

        self.assertTrue(result["valid"])

    def test_yaml_validator_reports_line_and_column_for_syntax_errors(self) -> None:
        result = storage.validate_yaml("valid: true\nbroken: [\n")

        self.assertFalse(result["valid"])
        self.assertEqual(result["kind"], "syntax")
        self.assertIsInstance(result["line"], int)
        self.assertIsInstance(result["column"], int)

    def test_yaml_validator_handles_errors_without_marks(self) -> None:
        with mock.patch.object(storage_yaml.yaml, "load", side_effect=storage_yaml.yaml.YAMLError("boom")):
            result = storage.validate_yaml("value: true\n")

        self.assertFalse(result["valid"])
        self.assertEqual(result["error"], "boom")
        self.assertIsNone(result["line"])
        self.assertIsNone(result["column"])

    def test_yaml_unknown_tag_constructor_ignores_unknown_node_shape(self) -> None:
        loader = storage_yaml.HomeAssistantTagSafeLoader("")
        node = storage_yaml.yaml.Node("!unknown", None, None, None)

        self.assertIsNone(storage_yaml._construct_unknown_tag(loader, "", node))

    def test_read_only_filesystem_errors_are_structured(self) -> None:
        self.write_text("automations.yaml", "old: true\n")
        old_hash = storage.file_sha256("old: true\n")

        with mock.patch("os.open", side_effect=OSError(errno.EROFS, "Read-only file system")):
            err = self.assert_error(
                "read_only_filesystem",
                storage.update_file,
                self.root,
                "automations.yaml",
                "new: true\n",
                old_hash,
            )

        self.assertEqual(err.status, 403)
        self.assertEqual((self.root / "automations.yaml").read_text(encoding="utf-8"), "old: true\n")

    def test_owner_preservation_failure_does_not_replace_file(self) -> None:
        target = self.write_text("automations.yaml", "old: true\n", 0o644)
        old_hash = storage.file_sha256("old: true\n")
        original_uid = target.stat().st_uid

        with (
            mock.patch("os.geteuid", return_value=original_uid + 1),
            mock.patch("os.chown", side_effect=PermissionError(errno.EPERM, "Operation not permitted")),
        ):
            err = self.assert_error(
                "permission_denied",
                storage.update_file,
                self.root,
                "automations.yaml",
                "new: true\n",
                old_hash,
            )

        self.assertEqual(err.status, 403)
        self.assertEqual(target.read_text(encoding="utf-8"), "old: true\n")
        self.assertFalse((self.root / ".config_editor_backups").exists())


if __name__ == "__main__":
    unittest.main()
