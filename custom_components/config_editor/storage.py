"""Safe storage helpers for the Home Assistant Config Editor Panel."""

from __future__ import annotations

import hashlib
import os
import shutil
import time
from pathlib import Path, PurePosixPath
from typing import Any

from .storage_atomic import (
    _cleanup_path,
    _content_bytes,
    _create_temp_file,
    _prepare_replacement,
    _publish_new_file,
    _read_text,
    _rename_directory_no_replace,
    _rename_file_no_replace,
    _stat,
)
from .storage_backups import (
    _backup_entry,
    _existing_backup_bucket,
    _read_backup_text,
    _trash_root,
    _write_backup,
)
from .storage_directories import _ensure_directory_tree_allowed, _require_directory_version, directory_version
from .storage_errors import ConfigEditorError, _filesystem_error
from .storage_paths import (
    BACKUP_KEEP_PER_FILE,
    MAX_FILE_BYTES,
    _bytes_sha256,
    _is_directory_allowed,
    _is_relative_to,
    _is_write_allowed,
    _normalise_relative_path,
    _require_hash,
    file_sha256,
    resolve_allowed_directory,
    resolve_allowed_file,
)
from .storage_yaml import validate_yaml as validate_yaml


def _secret_backups_disabled(rel: PurePosixPath, backup_secrets: bool) -> bool:
    return rel.name.casefold() == "secrets.yaml" and not backup_secrets


def _require_secret_backup_access(rel: PurePosixPath, backup_secrets: bool) -> None:
    if _secret_backups_disabled(rel, backup_secrets):
        raise ConfigEditorError("not_allowed", "Backups for secrets.yaml are disabled", 403)


def read_file(
    config_root: str | Path,
    relative_path: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Read a whitelisted config file."""
    path = resolve_allowed_file(
        config_root,
        relative_path,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    stat_result = _stat(path, "read")
    if stat_result.st_size > MAX_FILE_BYTES:
        raise ConfigEditorError("too_large", "File is too large", 413)
    content = _read_text(path, "read")
    return {
        "path": _normalise_relative_path(relative_path).as_posix(),
        "content": content,
        "sha256": file_sha256(content),
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def create_file(
    config_root: str | Path,
    relative_path: str,
    content: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Create a whitelisted config file without overwriting."""
    data = _content_bytes(content)
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_file(
        config_root,
        rel.as_posix(),
        write=True,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )
    if path.exists():
        raise ConfigEditorError("target_exists", "File already exists", 409)
    tmp_path: Path | None = None
    try:
        tmp_path = _create_temp_file(path, data, mode=0o600)
        _publish_new_file(tmp_path, path, data, mode=0o600)
    except FileExistsError as err:
        if tmp_path is not None:
            _cleanup_path(tmp_path)
        raise ConfigEditorError("target_exists", "File already exists", 409) from err
    stat_result = _stat(path, "inspect")
    return {
        "path": rel.as_posix(),
        "sha256": _bytes_sha256(data),
        "backup": None,
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def update_file(
    config_root: str | Path,
    relative_path: str,
    content: str,
    expected_sha256: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    backup_keep_per_file: int = BACKUP_KEEP_PER_FILE,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
    backup_secrets: bool = False,
) -> dict[str, Any]:
    """Atomically update an existing whitelisted config file after a hash check."""
    _require_hash(expected_sha256)
    data = _content_bytes(content)
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_file(
        config_root,
        rel.as_posix(),
        write=True,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    previous = _read_text(path, "read before save")
    if file_sha256(previous) != expected_sha256:
        raise ConfigEditorError("conflict", "File changed since it was read", 409)
    original_stat = _stat(path, "inspect before save")
    tmp_path = _prepare_replacement(path, data, original_stat)
    try:
        latest = _read_text(path, "read before replace")
        if file_sha256(latest) != expected_sha256:
            raise ConfigEditorError("conflict", "File changed since it was read", 409)
        backup = None
        if not _secret_backups_disabled(rel, backup_secrets):
            backup = _write_backup(config_root, rel, previous, backup_keep_per_file=backup_keep_per_file)
        os.replace(tmp_path, path)
    except OSError as err:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise _filesystem_error("save", path, err) from err
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise

    stat_result = _stat(path, "inspect")
    return {
        "path": rel.as_posix(),
        "sha256": _bytes_sha256(data),
        "backup": backup,
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def create_directory(
    config_root: str | Path,
    relative_path: str,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Create an allowed directory below /config."""
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_directory(
        config_root,
        rel.as_posix(),
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    )
    created = False
    if not path.exists():
        try:
            path.mkdir(mode=0o755)
        except OSError as err:
            raise _filesystem_error("create folder", path, err) from err
        created = True
    stat_result = _stat(path, "inspect")
    return {
        "path": rel.as_posix(),
        "created": created,
        "modified": stat_result.st_mtime,
        "version": directory_version(
            config_root,
            rel.as_posix(),
            allow_all_files=allow_all_files,
            editable_paths=editable_paths,
            ignored_directories=ignored_directories,
            allowed_extensions=allowed_extensions,
        ),
    }


def directory_info(
    config_root: str | Path,
    relative_path: str,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Return metadata and a conflict token for a directory tree."""
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_directory(
        config_root,
        rel.as_posix(),
        must_exist=True,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    )
    stat_result = _stat(path, "inspect")
    return {
        "path": rel.as_posix(),
        "modified": stat_result.st_mtime,
        "version": directory_version(
            config_root,
            rel.as_posix(),
            allow_all_files=allow_all_files,
            editable_paths=editable_paths,
            ignored_directories=ignored_directories,
            allowed_extensions=allowed_extensions,
        ),
    }


def rename_directory(
    config_root: str | Path,
    old_relative_path: str,
    new_relative_path: str,
    *,
    version: str | None = None,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Rename an allowed directory tree below /config without overwriting."""
    old_rel = _normalise_relative_path(old_relative_path)
    new_rel = _normalise_relative_path(new_relative_path)
    old_path = resolve_allowed_directory(
        config_root,
        old_rel.as_posix(),
        must_exist=True,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    )
    new_path = resolve_allowed_directory(
        config_root,
        new_rel.as_posix(),
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    )
    _require_directory_version(
        config_root,
        old_rel.as_posix(),
        version,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )
    if new_path.exists():
        if old_path == new_path:
            stat_result = _stat(old_path, "inspect")
            return {
                "path": new_rel.as_posix(),
                "renamed": False,
                "modified": stat_result.st_mtime,
                "version": directory_version(
                    config_root,
                    new_rel.as_posix(),
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                    allowed_extensions=allowed_extensions,
                ),
            }
        raise ConfigEditorError("target_exists", "Target directory already exists", 409)

    old_real = old_path.resolve(strict=True)
    new_real = new_path.resolve(strict=False)
    if _is_relative_to(new_real, old_real):
        raise ConfigEditorError("invalid_path", "Directory cannot be moved inside itself", 400)

    _ensure_directory_tree_allowed(
        config_root,
        old_path,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        destination_rel=new_rel,
        source_rel=old_rel,
    )
    try:
        _rename_directory_no_replace(old_path, new_path)
    except OSError as err:
        raise _filesystem_error("rename folder", old_path, err) from err

    stat_result = _stat(new_path, "inspect")
    return {
        "path": new_rel.as_posix(),
        "renamed": True,
        "modified": stat_result.st_mtime,
        "version": directory_version(
            config_root,
            new_rel.as_posix(),
            allow_all_files=allow_all_files,
            editable_paths=editable_paths,
            ignored_directories=ignored_directories,
            allowed_extensions=allowed_extensions,
        ),
    }


def delete_directory(
    config_root: str | Path,
    relative_path: str,
    *,
    version: str | None = None,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Delete an allowed directory tree below /config."""
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_directory(
        config_root,
        rel.as_posix(),
        must_exist=True,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    )
    _require_directory_version(
        config_root,
        rel.as_posix(),
        version,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )
    _ensure_directory_tree_allowed(
        config_root,
        path,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )
    trash_root = _trash_root(config_root)
    quarantine = trash_root / f"{hashlib.sha256(rel.as_posix().encode('utf-8')).hexdigest()}-{time.time_ns()}"
    try:
        _rename_directory_no_replace(path, quarantine)
        shutil.rmtree(quarantine)
    except OSError as err:
        raise _filesystem_error("delete folder", path, err) from err
    return {"path": rel.as_posix(), "deleted": True}


def rename_file(
    config_root: str | Path,
    old_relative_path: str,
    new_relative_path: str,
    expected_sha256: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Rename an allowed file below /config without overwriting."""
    _require_hash(expected_sha256)
    old_rel = _normalise_relative_path(old_relative_path)
    new_rel = _normalise_relative_path(new_relative_path)
    old_path = resolve_allowed_file(
        config_root,
        old_rel.as_posix(),
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    new_path = resolve_allowed_file(
        config_root,
        new_rel.as_posix(),
        write=True,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )
    previous = _read_text(old_path, "read before rename")
    if file_sha256(previous) != expected_sha256:
        raise ConfigEditorError("conflict", "File changed since it was read", 409)
    if old_path == new_path:
        stat_result = _stat(old_path, "inspect")
        return {
            "path": new_rel.as_posix(),
            "sha256": file_sha256(previous),
            "size": stat_result.st_size,
            "modified": stat_result.st_mtime,
        }
    if new_path.exists():
        raise ConfigEditorError("target_exists", "Target file already exists", 409)
    try:
        _rename_file_no_replace(old_path, new_path)
    except OSError as err:
        raise _filesystem_error("rename", old_path, err) from err
    stat_result = _stat(new_path, "inspect")
    return {
        "path": new_rel.as_posix(),
        "sha256": file_sha256(previous),
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def delete_file(
    config_root: str | Path,
    relative_path: str,
    expected_sha256: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Delete an allowed file below /config after a hash check."""
    _require_hash(expected_sha256)
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_file(
        config_root,
        rel.as_posix(),
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    previous = _read_text(path, "read before delete")
    if file_sha256(previous) != expected_sha256:
        raise ConfigEditorError("conflict", "File changed since it was read", 409)
    try:
        path.unlink()
    except OSError as err:
        raise _filesystem_error("delete", path, err) from err
    return {"path": rel.as_posix(), "deleted": True}


def list_entries(
    config_root: str | Path,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """List editable files and visible directories."""
    root = Path(config_root).resolve()
    files: list[Path] = []
    directories: list[Path] = []

    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        try:
            current_rel = current_path.relative_to(root)
        except ValueError:
            continue

        safe_dirnames = []
        for dirname in dirnames:
            child = current_path / dirname
            rel_path = PurePosixPath((current_rel / dirname).as_posix())
            if child.is_symlink() or not _is_directory_allowed(
                rel_path,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
            ):
                continue
            safe_dirnames.append(dirname)
        dirnames[:] = safe_dirnames

        if current_path != root and _is_relative_to(current_path.resolve(strict=True), root):
            directories.append(current_path)

        for filename in filenames:
            rel_path = PurePosixPath((current_rel / filename).as_posix())
            if not _is_write_allowed(
                rel_path,
                allow_secrets=allow_secrets,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
                allowed_extensions=allowed_extensions,
            ):
                continue
            path = current_path / filename
            if path.is_symlink():
                continue
            if path.is_file() and _is_relative_to(path.resolve(strict=True), root):
                files.append(path)

    file_entries = []
    for path in sorted(set(files), key=lambda item: item.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix()
        stat_result = _stat(path, "inspect")
        file_entries.append({"path": rel, "size": stat_result.st_size, "modified": stat_result.st_mtime})

    directory_entries = []
    for path in sorted(set(directories), key=lambda item: item.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix()
        stat_result = _stat(path, "inspect")
        directory_entries.append(
            {
                "path": rel,
                "modified": stat_result.st_mtime,
            }
        )
    return {"files": file_entries, "directories": directory_entries}


def _entry_for_path(root: Path, path: Path) -> dict[str, Any]:
    rel = path.relative_to(root).as_posix()
    stat_result = _stat(path, "inspect")
    return {
        "path": rel,
        "name": path.name,
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def list_directory_entries(
    config_root: str | Path,
    relative_path: str = "",
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> dict[str, Any]:
    """List editable direct children for one visible directory."""
    root = Path(config_root).resolve()
    if relative_path.strip():
        rel = _normalise_relative_path(relative_path)
        path = resolve_allowed_directory(
            root,
            rel.as_posix(),
            must_exist=True,
            allow_all_files=allow_all_files,
            editable_paths=editable_paths,
            ignored_directories=ignored_directories,
        )
    else:
        rel = PurePosixPath("")
        path = root

    files: list[Path] = []
    directories: list[Path] = []
    try:
        children = list(path.iterdir())
    except OSError as err:
        raise _filesystem_error("list folder", path, err) from err

    for child in children:
        child_rel = PurePosixPath(child.relative_to(root).as_posix())
        if child.is_symlink():
            continue
        try:
            if child.is_dir():
                if _is_directory_allowed(
                    child_rel,
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                ):
                    directories.append(child)
            elif child.is_file() and _is_write_allowed(
                child_rel,
                allow_secrets=allow_secrets,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
                allowed_extensions=allowed_extensions,
            ):
                files.append(child)
        except OSError as err:
            raise _filesystem_error("inspect", child, err) from err

    return {
        "path": rel.as_posix(),
        "files": [_entry_for_path(root, item) for item in sorted(files, key=lambda entry: entry.name)],
        "directories": [_entry_for_path(root, item) for item in sorted(directories, key=lambda entry: entry.name)],
    }


def list_backups(
    config_root: str | Path,
    relative_path: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
    backup_secrets: bool = False,
) -> dict[str, Any]:
    """List internal backups for an editable file."""
    rel = _normalise_relative_path(relative_path)
    resolve_allowed_file(
        config_root,
        rel.as_posix(),
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    if _secret_backups_disabled(rel, backup_secrets):
        return {"path": rel.as_posix(), "backups": []}
    bucket = _existing_backup_bucket(config_root, rel)
    if bucket is None:
        return {"path": rel.as_posix(), "backups": []}
    try:
        backups = sorted(
            (path for path in bucket.iterdir() if path.is_file() and not path.is_symlink()),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        )
    except OSError as err:
        raise _filesystem_error("list backups", bucket, err) from err
    return {"path": rel.as_posix(), "backups": [_backup_entry(config_root, rel, path) for path in backups]}


def read_backup(
    config_root: str | Path,
    relative_path: str,
    backup_id: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
    backup_secrets: bool = False,
) -> dict[str, Any]:
    """Read an internal backup for preview."""
    rel = _normalise_relative_path(relative_path)
    resolve_allowed_file(
        config_root,
        rel.as_posix(),
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    _require_secret_backup_access(rel, backup_secrets)
    backup_path, content, stat_result = _read_backup_text(config_root, rel, backup_id)
    return {
        **_backup_entry(config_root, rel, backup_path),
        "content": content,
        "sha256": file_sha256(content),
        "modified": stat_result.st_mtime,
    }


def restore_backup(
    config_root: str | Path,
    relative_path: str,
    backup_id: str,
    expected_sha256: str,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    backup_keep_per_file: int = BACKUP_KEEP_PER_FILE,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
    backup_secrets: bool = False,
) -> dict[str, Any]:
    """Restore an internal backup after checking the current file hash."""
    _require_hash(expected_sha256)
    rel = _normalise_relative_path(relative_path)
    path = resolve_allowed_file(
        config_root,
        rel.as_posix(),
        write=True,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
        must_exist=True,
    )
    _require_secret_backup_access(rel, backup_secrets)
    _backup_path, content, _backup_stat = _read_backup_text(config_root, rel, backup_id)
    data = _content_bytes(content)
    current = _read_text(path, "read before restore")
    if file_sha256(current) != expected_sha256:
        raise ConfigEditorError("conflict", "File changed since it was read", 409)
    original_stat = _stat(path, "inspect before restore")
    tmp_path = _prepare_replacement(path, data, original_stat)
    try:
        latest = _read_text(path, "read before replace")
        if file_sha256(latest) != expected_sha256:
            raise ConfigEditorError("conflict", "File changed since it was read", 409)
        backup = _write_backup(config_root, rel, current, backup_keep_per_file=backup_keep_per_file)
        os.replace(tmp_path, path)
    except OSError as err:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise _filesystem_error("restore", path, err) from err
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise

    stat_result = _stat(path, "inspect")
    return {
        "path": rel.as_posix(),
        "content": content,
        "sha256": _bytes_sha256(data),
        "backup": backup,
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def list_files(
    config_root: str | Path,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """List writable config files."""
    return list_entries(
        config_root,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )["files"]
