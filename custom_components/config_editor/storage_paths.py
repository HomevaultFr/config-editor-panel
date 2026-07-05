"""Path validation and hashing helpers for Config Editor Panel storage."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from .storage_errors import ConfigEditorError, _filesystem_error

MAX_FILE_BYTES = 1024 * 1024
BACKUP_KEEP_PER_FILE = 10
BACKUP_KEEP_MIN = 1
BACKUP_KEEP_MAX = 100
BACKUP_DIR_NAME = ".config_editor_backups"
TRASH_DIR_NAME = ".trash"
YAML_SUFFIXES = {".yaml", ".yml"}
WWW_SUFFIXES = {".yaml", ".yml", ".json", ".txt", ".js", ".css", ".html"}
DEFAULT_DENIED_PARTS = {".storage", ".cache", "custom_components", "deps", BACKUP_DIR_NAME, TRASH_DIR_NAME}
ALWAYS_DENIED_PARTS = {"deps", BACKUP_DIR_NAME, TRASH_DIR_NAME}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def file_sha256(content: str) -> str:
    """Return the SHA-256 digest for UTF-8 text."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _bytes_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _decode_path(path: str) -> str:
    decoded = path
    for _ in range(3):
        next_decoded = unquote(decoded)
        if next_decoded == decoded:
            break
        decoded = next_decoded
    return decoded


def _normalise_relative_path(path: str) -> PurePosixPath:
    path = _decode_path(path.strip())
    if not path:
        raise ConfigEditorError("invalid_path", "Path is required")
    if "\\" in path or "\x00" in path:
        raise ConfigEditorError("invalid_path", "Path must stay inside /config")
    raw_parts = path.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise ConfigEditorError("invalid_path", "Path must stay inside /config")

    rel = PurePosixPath(path)
    if rel.is_absolute():
        raise ConfigEditorError("invalid_path", "Path must stay inside /config")
    if rel.parts and (":" in rel.parts[0] or rel.parts[0] != raw_parts[0]):
        raise ConfigEditorError("invalid_path", "Path must stay inside /config")
    return rel


def _normalise_option_paths(paths: tuple[str, ...] = ()) -> tuple[PurePosixPath, ...]:
    normalised: list[PurePosixPath] = []
    seen: set[str] = set()
    for value in paths:
        try:
            rel = _normalise_relative_path(value)
        except ConfigEditorError:
            continue
        rel_key = rel.as_posix().casefold()
        if rel_key in seen:
            continue
        seen.add(rel_key)
        normalised.append(rel)
    return tuple(normalised)


def _normalise_extensions(extensions: tuple[str, ...] = ()) -> frozenset[str]:
    normalised: set[str] = set()
    for value in extensions:
        extension = value.strip().lower()
        if not extension or "/" in extension or "\\" in extension or "\x00" in extension:
            continue
        if not extension.startswith("."):
            extension = f".{extension}"
        if extension == ".":
            continue
        normalised.add(extension)
    return frozenset(normalised)


def _path_parts_key(rel: PurePosixPath) -> tuple[str, ...]:
    return tuple(part.casefold() for part in rel.parts)


def _is_posix_relative_to(child: PurePosixPath, parent: PurePosixPath) -> bool:
    child_parts = _path_parts_key(child)
    parent_parts = _path_parts_key(parent)
    return len(child_parts) >= len(parent_parts) and child_parts[: len(parent_parts)] == parent_parts


def _looks_like_file_path(rel: PurePosixPath) -> bool:
    return bool(rel.suffix)


def _matches_editable_path(rel: PurePosixPath, editable_paths: tuple[str, ...] = ()) -> bool:
    for allowed in _normalise_option_paths(editable_paths):
        if _looks_like_file_path(allowed):
            if _path_parts_key(rel) == _path_parts_key(allowed):
                return True
            continue
        if _is_posix_relative_to(rel, allowed):
            return True
    return False


def _is_directory_visible_by_editable_path(rel: PurePosixPath, editable_paths: tuple[str, ...] = ()) -> bool:
    for allowed in _normalise_option_paths(editable_paths):
        if _looks_like_file_path(allowed):
            if _is_posix_relative_to(allowed, rel):
                return True
            continue
        if _is_posix_relative_to(rel, allowed) or _is_posix_relative_to(allowed, rel):
            return True
    return False


def _matches_ignored_directory(rel: PurePosixPath, ignored_directories: tuple[str, ...] = ()) -> bool:
    rel_parts = _path_parts_key(rel)
    for ignored in _normalise_option_paths(ignored_directories):
        ignored_parts = _path_parts_key(ignored)
        if len(ignored_parts) == 1:
            if ignored_parts[0] in rel_parts:
                return True
            continue
        if _is_posix_relative_to(rel, ignored):
            return True
    return False


def _is_denied_part(part: str, *, allow_all_files: bool = False, explicit_path: bool = False) -> bool:
    part_key = part.casefold()
    broad_access = allow_all_files or explicit_path
    denied_parts = ALWAYS_DENIED_PARTS if broad_access else DEFAULT_DENIED_PARTS
    return (
        (not broad_access and part_key.startswith("."))
        or part_key in denied_parts
        or any(part_key.startswith(f"{denied}.") for denied in denied_parts)
    )


def _has_denied_part(
    rel: PurePosixPath,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    explicit_path: bool = False,
) -> bool:
    if _matches_ignored_directory(rel, ignored_directories):
        return True
    explicit = explicit_path or _matches_editable_path(rel, editable_paths)
    return any(_is_denied_part(part, allow_all_files=allow_all_files, explicit_path=explicit) for part in rel.parts)


def _is_write_allowed(
    rel: PurePosixPath,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> bool:
    if _has_denied_part(
        rel,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    ):
        return False
    if allow_all_files:
        return True

    suffix = rel.suffix.lower()
    extra_extensions = _normalise_extensions(allowed_extensions)
    if len(rel.parts) == 1:
        if rel.name.casefold() == "secrets.yaml":
            return allow_secrets
        if suffix in YAML_SUFFIXES:
            return True
        return suffix in extra_extensions

    top = rel.parts[0].casefold()
    if top == "www":
        if suffix in WWW_SUFFIXES:
            return True
        return suffix in extra_extensions
    if suffix in YAML_SUFFIXES or suffix in extra_extensions:
        return True
    if _matches_editable_path(rel, editable_paths):
        return suffix in YAML_SUFFIXES or suffix in extra_extensions
    return False


def _is_legacy_backup_allowed(
    rel: PurePosixPath,
    *,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
) -> bool:
    name = rel.name.lower()
    if not (name.endswith(".yaml.bak") or name.endswith(".yml.bak")):
        return False
    source_rel = PurePosixPath(rel.as_posix()[:-4])
    return _is_write_allowed(
        source_rel,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    )


def _is_directory_allowed(
    rel: PurePosixPath,
    *,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
) -> bool:
    explicit_path = _matches_editable_path(rel, editable_paths) or _is_directory_visible_by_editable_path(
        rel,
        editable_paths,
    )
    return not _has_denied_part(
        rel,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        explicit_path=explicit_path,
    )


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _path_from_rel(root: Path, rel: PurePosixPath) -> Path:
    return root.joinpath(*rel.parts)


def _ensure_no_symlink_path(root: Path, rel: PurePosixPath, *, leaf_may_be_missing: bool) -> Path:
    current = root
    for index, part in enumerate(rel.parts):
        current = current / part
        is_leaf = index == len(rel.parts) - 1
        try:
            current.lstat()
        except FileNotFoundError as err:
            if is_leaf and leaf_may_be_missing:
                return current
            raise ConfigEditorError("not_found", "File or parent directory does not exist", 404) from err
        if current.is_symlink():
            raise ConfigEditorError("not_allowed", "Symlinks are not allowed", 403)
    return current


def _require_existing_regular_file(path: Path) -> None:
    try:
        if not path.is_file():
            raise ConfigEditorError("not_file", "Path is not a regular file", 400)
    except OSError as err:
        raise _filesystem_error("inspect", path, err) from err


def _require_hash(expected_sha256: str) -> None:
    if not expected_sha256:
        raise ConfigEditorError("missing_sha256", "sha256 is required", 400)
    if SHA256_RE.fullmatch(expected_sha256) is None:
        raise ConfigEditorError("invalid_sha256", "sha256 must be a 64 character hex digest", 400)


def _backup_keep(backup_keep_per_file: int = BACKUP_KEEP_PER_FILE) -> int:
    try:
        keep = int(backup_keep_per_file)
    except (TypeError, ValueError) as err:
        raise ConfigEditorError("invalid_request", "backup_keep_per_file must be an integer", 400) from err
    if keep < BACKUP_KEEP_MIN or keep > BACKUP_KEEP_MAX:
        raise ConfigEditorError("invalid_request", "backup_keep_per_file must be between 1 and 100", 400)
    return keep


def _normalise_backup_id(backup_id: str) -> str:
    backup_id = backup_id.strip()
    if not backup_id or backup_id in {".", ".."} or "/" in backup_id or "\\" in backup_id or "\x00" in backup_id:
        raise ConfigEditorError("invalid_path", "Backup id is invalid", 400)
    return backup_id


def resolve_allowed_file(
    config_root: str | Path,
    relative_path: str,
    *,
    write: bool = False,
    allow_secrets: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
    allowed_extensions: tuple[str, ...] = (),
    must_exist: bool = False,
) -> Path:
    """Resolve and validate a file path below /config."""
    root = Path(config_root).resolve()
    rel = _normalise_relative_path(relative_path)

    if not _is_write_allowed(
        rel,
        allow_secrets=allow_secrets,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
        allowed_extensions=allowed_extensions,
    ):
        raise ConfigEditorError("not_allowed", "File is not allowed by Config Editor Panel", 403)

    target = _ensure_no_symlink_path(root, rel, leaf_may_be_missing=write and not must_exist)
    real_target = target.resolve(strict=False)
    if not _is_relative_to(real_target, root):
        raise ConfigEditorError("outside_config", "Path resolves outside /config", 403)
    if target.exists() or must_exist:
        _require_existing_regular_file(target)
    return target


def resolve_allowed_directory(
    config_root: str | Path,
    relative_path: str,
    *,
    must_exist: bool = False,
    allow_all_files: bool = False,
    editable_paths: tuple[str, ...] = (),
    ignored_directories: tuple[str, ...] = (),
) -> Path:
    """Resolve and validate a writable directory path below /config."""
    root = Path(config_root).resolve()
    rel = _normalise_relative_path(relative_path)

    if not _is_directory_allowed(
        rel,
        allow_all_files=allow_all_files,
        editable_paths=editable_paths,
        ignored_directories=ignored_directories,
    ):
        raise ConfigEditorError("not_allowed", "Directory is not allowed by Config Editor Panel", 403)

    target = _ensure_no_symlink_path(root, rel, leaf_may_be_missing=not must_exist)
    real_target = target.resolve(strict=False)
    if not _is_relative_to(real_target, root):
        raise ConfigEditorError("outside_config", "Path resolves outside /config", 403)
    if target.exists():
        if not target.is_dir():
            raise ConfigEditorError("not_directory", "Path is not a directory", 400)
    elif must_exist:
        raise ConfigEditorError("not_found", "Directory does not exist", 404)
    return target
