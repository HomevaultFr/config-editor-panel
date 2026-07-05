"""Directory conflict tokens and tree validation for Config Editor Panel."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath

from .storage_errors import ConfigEditorError, _filesystem_error
from .storage_paths import (
    SHA256_RE,
    _is_directory_allowed,
    _is_legacy_backup_allowed,
    _is_relative_to,
    _is_write_allowed,
    resolve_allowed_directory,
)


def _directory_entries_for_version(
    root: Path,
    directory: Path,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> list[str]:
    entries: list[str] = []
    for current, dirnames, filenames in os.walk(directory, followlinks=False):
        current_path = Path(current)
        safe_dirnames = []
        for dirname in dirnames:
            child = current_path / dirname
            rel = PurePosixPath(child.relative_to(root).as_posix())
            if child.is_symlink():
                continue
            if not _is_directory_allowed(
                rel,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
            ):
                continue
            safe_dirnames.append(dirname)
        dirnames[:] = sorted(safe_dirnames)
        for dirname in dirnames:
            child = current_path / dirname
            stat_result = child.stat()
            entries.append(
                f"d:{child.relative_to(root).as_posix()}:{stat_result.st_mtime_ns}:{stat_result.st_mode & 0o777}"
            )
        for filename in sorted(filenames):
            child = current_path / filename
            rel = PurePosixPath(child.relative_to(root).as_posix())
            if not (
                _is_write_allowed(
                    rel,
                    allow_secrets=True,
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                    allowed_extensions=allowed_extensions,
                )
                or _is_legacy_backup_allowed(
                    rel,
                    allow_secrets=True,
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                    allowed_extensions=allowed_extensions,
                )
            ):
                continue
            if child.is_symlink():
                entries.append(f"s:{child.relative_to(root).as_posix()}")
                continue
            try:
                stat_result = child.stat()
                if not os.path.isfile(child):
                    continue
                digest = _file_digest_for_version(child)
            except OSError as err:
                raise _filesystem_error("version folder", child, err) from err
            entries.append(
                f"f:{child.relative_to(root).as_posix()}:{stat_result.st_size}:"
                f"{stat_result.st_mtime_ns}:{stat_result.st_mode & 0o777}:{digest}"
            )
    return entries


def _file_digest_for_version(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(64 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def directory_version(
    config_root: str | Path,
    relative_path: str,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> str:
    """Return a stable version token for a directory tree."""
    root = Path(config_root).resolve()
    path = resolve_allowed_directory(
        config_root,
        relative_path,
        must_exist=True,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    )
    entries = _directory_entries_for_version(
        root,
        path,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )
    payload = "\n".join(entries).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _require_directory_version(
    config_root: str | Path,
    relative_path: str,
    version: str | None,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> None:
    if not version:
        raise ConfigEditorError("missing_version", "Directory version is required", 400)
    if SHA256_RE.fullmatch(version) is None:
        raise ConfigEditorError("invalid_version", "Directory version is invalid", 400)
    if (
        directory_version(
            config_root,
            relative_path,
            allow_all_files=allow_all_files,
            editable_paths=editable_paths,
            ignored_directories=ignored_directories,
            allowed_extensions=allowed_extensions,
        )
        != version
    ):
        raise ConfigEditorError("conflict", "Directory changed since it was listed", 409)


def _destination_rel(source_rel: PurePosixPath, old_rel: PurePosixPath, new_rel: PurePosixPath) -> PurePosixPath:
    suffix = source_rel.parts[len(old_rel.parts) :]
    return PurePosixPath(new_rel.as_posix(), *suffix)


def _ensure_directory_tree_allowed(
    config_root: str | Path,
    directory: Path,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
    destination_rel: PurePosixPath | None = None,
    source_rel: PurePosixPath | None = None,
) -> None:
    """Ensure every descendant in a directory tree is safe for bulk operations."""
    root = Path(config_root).resolve()
    try:
        real_directory = directory.resolve(strict=True)
    except FileNotFoundError as err:
        raise ConfigEditorError("not_found", "Directory does not exist", 404) from err

    if directory.is_symlink():
        raise ConfigEditorError("not_allowed", "Symlinked directories are not allowed", 403)
    if not _is_relative_to(real_directory, root):
        raise ConfigEditorError("outside_config", "Path resolves outside /config", 403)
    if not directory.is_dir():
        raise ConfigEditorError("not_directory", "Path is not a directory", 400)

    for current, dirnames, filenames in os.walk(directory, followlinks=False):
        current_path = Path(current)
        try:
            current_rel = PurePosixPath(current_path.relative_to(root).as_posix())
        except ValueError as err:
            raise ConfigEditorError("outside_config", "Path resolves outside /config", 403) from err

        if current_path != root and not _is_directory_allowed(
            current_rel,
            allow_all_files=allow_all_files,
            editable_paths=editable_paths,
            ignored_directories=ignored_directories,
        ):
            raise ConfigEditorError("not_allowed", "Directory is not allowed by Config Editor Panel", 403)
        if destination_rel is not None and source_rel is not None:
            new_current = _destination_rel(current_rel, source_rel, destination_rel)
            if not _is_directory_allowed(
                new_current,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
            ):
                raise ConfigEditorError("not_allowed", "Destination directory is not allowed", 403)

        for dirname in list(dirnames):
            child = current_path / dirname
            if child.is_symlink():
                raise ConfigEditorError("not_allowed", "Symlinked directories are not allowed", 403)
            rel = PurePosixPath(child.relative_to(root).as_posix())
            if not _is_directory_allowed(
                rel,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
            ):
                raise ConfigEditorError("not_allowed", "Directory is not allowed by Config Editor Panel", 403)
            if destination_rel is not None and source_rel is not None:
                new_rel = _destination_rel(rel, source_rel, destination_rel)
                if not _is_directory_allowed(
                    new_rel,
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                ):
                    raise ConfigEditorError("not_allowed", "Destination directory is not allowed", 403)
            if not _is_relative_to(child.resolve(strict=True), root):
                raise ConfigEditorError("outside_config", "Path resolves outside /config", 403)

        for filename in filenames:
            child = current_path / filename
            if child.is_symlink():
                raise ConfigEditorError("not_allowed", "Symlinked files are not allowed", 403)
            rel = PurePosixPath(child.relative_to(root).as_posix())
            source_allowed = _is_write_allowed(
                rel,
                allow_secrets=allow_secrets,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
                allowed_extensions=allowed_extensions,
            ) or _is_legacy_backup_allowed(
                rel,
                allow_secrets=allow_secrets,
                allow_all_files=allow_all_files,
                editable_paths=editable_paths,
                ignored_directories=ignored_directories,
                allowed_extensions=allowed_extensions,
            )
            if not source_allowed:
                raise ConfigEditorError("not_allowed", "File is not allowed by Config Editor Panel", 403)
            if not child.is_file():
                raise ConfigEditorError("not_file", "Path is not a regular file", 400)
            if not _is_relative_to(child.resolve(strict=True), root):
                raise ConfigEditorError("outside_config", "Path resolves outside /config", 403)
            if destination_rel is not None and source_rel is not None:
                new_rel = _destination_rel(rel, source_rel, destination_rel)
                destination_allowed = _is_write_allowed(
                    new_rel,
                    allow_secrets=allow_secrets,
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                    allowed_extensions=allowed_extensions,
                ) or _is_legacy_backup_allowed(
                    new_rel,
                    allow_secrets=allow_secrets,
                    allow_all_files=allow_all_files,
                    editable_paths=editable_paths,
                    ignored_directories=ignored_directories,
                    allowed_extensions=allowed_extensions,
                )
                if not destination_allowed:
                    raise ConfigEditorError("not_allowed", "Destination file is not allowed", 403)
