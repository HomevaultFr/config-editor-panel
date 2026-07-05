"""Backup storage helpers for Config Editor Panel."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path, PurePosixPath
from typing import Any

from .storage_atomic import _read_text, _secure_open_write, _stat, _write_fd
from .storage_errors import ConfigEditorError, _filesystem_error
from .storage_paths import (
    BACKUP_DIR_NAME,
    BACKUP_KEEP_PER_FILE,
    MAX_FILE_BYTES,
    TRASH_DIR_NAME,
    _backup_keep,
    _normalise_backup_id,
)


def _backup_root(config_root: str | Path) -> Path:
    root = Path(config_root).resolve()
    backup_root = root / BACKUP_DIR_NAME
    if backup_root.exists() or backup_root.is_symlink():
        try:
            backup_root.lstat()
        except OSError as err:
            raise _filesystem_error("inspect backups", backup_root, err) from err
        if backup_root.is_symlink() or not backup_root.is_dir():
            raise ConfigEditorError("not_allowed", "Backup path is not a safe directory", 403)
    else:
        try:
            backup_root.mkdir(mode=0o700)
        except OSError as err:
            raise _filesystem_error("create backups", backup_root, err) from err
    try:
        backup_root.chmod(0o700)
    except OSError as err:
        raise _filesystem_error("secure backups", backup_root, err) from err
    return backup_root


def _backup_bucket(config_root: str | Path, rel: PurePosixPath) -> Path:
    root = _backup_root(config_root)
    bucket = root / _backup_bucket_name(rel)
    if bucket.exists() or bucket.is_symlink():
        try:
            bucket.lstat()
        except OSError as err:
            raise _filesystem_error("inspect backups", bucket, err) from err
        if bucket.is_symlink() or not bucket.is_dir():
            raise ConfigEditorError("not_allowed", "Backup path is not a safe directory", 403)
    else:
        try:
            bucket.mkdir(mode=0o700)
        except OSError as err:
            raise _filesystem_error("create backups", bucket, err) from err
    return bucket


def _backup_bucket_name(rel: PurePosixPath) -> str:
    return hashlib.sha256(rel.as_posix().encode("utf-8")).hexdigest()


def _existing_backup_bucket(config_root: str | Path, rel: PurePosixPath) -> Path | None:
    bucket = Path(config_root).resolve() / BACKUP_DIR_NAME / _backup_bucket_name(rel)
    try:
        bucket.lstat()
    except FileNotFoundError:
        return None
    except OSError as err:
        raise _filesystem_error("inspect backups", bucket, err) from err
    if bucket.is_symlink() or not bucket.is_dir():
        raise ConfigEditorError("not_allowed", "Backup path is not a safe directory", 403)
    return bucket


def _backup_file(config_root: str | Path, rel: PurePosixPath, backup_id: str) -> Path:
    backup_id = _normalise_backup_id(backup_id)
    bucket = _existing_backup_bucket(config_root, rel)
    if bucket is None:
        raise ConfigEditorError("not_found", "Backup does not exist", 404)
    backup_path = bucket / backup_id
    try:
        backup_path.lstat()
    except FileNotFoundError as err:
        raise ConfigEditorError("not_found", "Backup does not exist", 404) from err
    except OSError as err:
        raise _filesystem_error("inspect backup", backup_path, err) from err
    if backup_path.is_symlink() or not backup_path.is_file():
        raise ConfigEditorError("not_allowed", "Backup path is not a safe file", 403)
    return backup_path


def _backup_entry(config_root: str | Path, rel: PurePosixPath, backup_path: Path) -> dict[str, Any]:
    stat_result = _stat(backup_path, "inspect backup")
    return {
        "id": backup_path.name,
        "path": rel.as_posix(),
        "backup": backup_path.relative_to(Path(config_root).resolve()).as_posix(),
        "size": stat_result.st_size,
        "modified": stat_result.st_mtime,
    }


def _read_backup_text(config_root: str | Path, rel: PurePosixPath, backup_id: str) -> tuple[Path, str, os.stat_result]:
    backup_path = _backup_file(config_root, rel, backup_id)
    stat_result = _stat(backup_path, "inspect backup")
    if stat_result.st_size > MAX_FILE_BYTES:
        raise ConfigEditorError("too_large", "Backup is too large", 413)
    return backup_path, _read_text(backup_path, "read backup"), stat_result


def _write_backup(
    config_root: str | Path,
    rel: PurePosixPath,
    previous: str,
    *,
    backup_keep_per_file: int = BACKUP_KEEP_PER_FILE,
) -> str:
    bucket = _backup_bucket(config_root, rel)
    timestamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    backup_path = bucket / f"{timestamp}-{rel.name}"
    data = previous.encode("utf-8")
    try:
        fd = _secure_open_write(backup_path, mode=0o600, exclusive=True)
        _write_fd(fd, data)
        backup_path.chmod(0o600)
    except FileExistsError:
        backup_path = bucket / f"{timestamp}-{time.time_ns()}-{rel.name}"
        try:
            fd = _secure_open_write(backup_path, mode=0o600, exclusive=True)
            _write_fd(fd, data)
            backup_path.chmod(0o600)
        except OSError as err:
            raise _filesystem_error("backup", backup_path, err) from err
    except OSError as err:
        raise _filesystem_error("backup", backup_path, err) from err
    _rotate_backups(bucket, backup_keep_per_file=backup_keep_per_file)
    return backup_path.relative_to(Path(config_root).resolve()).as_posix()


def _rotate_backups(bucket: Path, *, backup_keep_per_file: int = BACKUP_KEEP_PER_FILE) -> None:
    keep = _backup_keep(backup_keep_per_file)
    try:
        backups = sorted(
            (path for path in bucket.iterdir() if path.is_file() and not path.is_symlink()),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        )
        for stale in backups[keep:]:
            stale.unlink()
    except OSError as err:
        raise _filesystem_error("rotate backups", bucket, err) from err


def _trash_root(config_root: str | Path) -> Path:
    root = _backup_root(config_root)
    trash_root = root / TRASH_DIR_NAME
    if trash_root.exists() or trash_root.is_symlink():
        try:
            trash_root.lstat()
        except OSError as err:
            raise _filesystem_error("inspect trash", trash_root, err) from err
        if trash_root.is_symlink() or not trash_root.is_dir():
            raise ConfigEditorError("not_allowed", "Trash path is not a safe directory", 403)
    else:
        try:
            trash_root.mkdir(mode=0o700)
        except OSError as err:
            raise _filesystem_error("create trash", trash_root, err) from err
    try:
        trash_root.chmod(0o700)
    except OSError as err:
        raise _filesystem_error("secure trash", trash_root, err) from err
    return trash_root
