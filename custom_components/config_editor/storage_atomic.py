"""Atomic filesystem primitives for Config Editor Panel storage."""

from __future__ import annotations

import ctypes
import errno
import os
import time
from pathlib import Path

from .storage_errors import ConfigEditorError, _filesystem_error
from .storage_paths import MAX_FILE_BYTES

AT_FDCWD = -100
RENAME_NOREPLACE = 1
LINK_UNSUPPORTED_ERRNOS = {
    errno.EPERM,
    errno.EXDEV,
    getattr(errno, "EOPNOTSUPP", errno.EPERM),
    getattr(errno, "ENOSYS", errno.EPERM),
}
RENAMEAT2_SYSCALLS = {
    "x86_64": 316,
    "amd64": 316,
    "aarch64": 276,
    "arm64": 276,
    "armv7l": 382,
    "armv6l": 382,
    "i386": 353,
    "i686": 353,
}


def _read_text(path: Path, operation: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as err:
        raise ConfigEditorError("invalid_encoding", "File is not valid UTF-8", 400) from err
    except OSError as err:
        raise _filesystem_error(operation, path, err) from err


def _stat(path: Path, operation: str) -> os.stat_result:
    try:
        return path.stat()
    except OSError as err:
        raise _filesystem_error(operation, path, err) from err


def _content_bytes(content: str) -> bytes:
    data = content.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise ConfigEditorError("too_large", "File is too large", 413)
    return data


def _secure_open_write(path: Path, *, mode: int, exclusive: bool) -> int:
    flags = os.O_WRONLY | os.O_CREAT
    if exclusive:
        flags |= os.O_EXCL
    flags |= getattr(os, "O_NOFOLLOW", 0)
    return os.open(path, flags, mode)


def _write_fd(fd: int, data: bytes) -> None:
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _cleanup_path(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _create_temp_file(path: Path, data: bytes, *, mode: int) -> Path:
    tmp_path = path.with_name(f".{path.name}.create-{os.getpid()}-{time.time_ns()}")
    try:
        fd = _secure_open_write(tmp_path, mode=mode, exclusive=True)
        _write_fd(fd, data)
    except OSError as err:
        _cleanup_path(tmp_path)
        raise _filesystem_error("prepare create", path, err) from err
    except Exception:
        _cleanup_path(tmp_path)
        raise
    return tmp_path


def _write_final_file_exclusive(path: Path, data: bytes, *, mode: int) -> None:
    try:
        fd = _secure_open_write(path, mode=mode, exclusive=True)
        _write_fd(fd, data)
    except FileExistsError as err:
        raise ConfigEditorError("target_exists", "File already exists", 409) from err
    except OSError as err:
        _cleanup_path(path)
        raise _filesystem_error("create", path, err) from err
    except Exception:
        _cleanup_path(path)
        raise


def _publish_new_file(tmp_path: Path, path: Path, data: bytes, *, mode: int) -> None:
    try:
        os.link(tmp_path, path, follow_symlinks=False)
    except FileExistsError as err:
        raise ConfigEditorError("target_exists", "File already exists", 409) from err
    except OSError as err:
        if err.errno == errno.EEXIST:
            raise ConfigEditorError("target_exists", "File already exists", 409) from err
        if err.errno in LINK_UNSUPPORTED_ERRNOS:
            _write_final_file_exclusive(path, data, mode=mode)
            return
        raise _filesystem_error("create", path, err) from err
    finally:
        _cleanup_path(tmp_path)


def _renameat2_no_replace(old_path: Path, new_path: Path) -> None:
    syscall_number = RENAMEAT2_SYSCALLS.get(os.uname().machine.lower())
    if syscall_number is None:
        raise ConfigEditorError(
            "operation_not_supported",
            "Atomic no-overwrite rename is not supported on this platform",
            500,
        )
    libc = ctypes.CDLL(None, use_errno=True)
    result = libc.syscall(
        syscall_number,
        AT_FDCWD,
        os.fsencode(old_path),
        AT_FDCWD,
        os.fsencode(new_path),
        RENAME_NOREPLACE,
    )
    if result == 0:
        return
    err_no = ctypes.get_errno()
    if err_no == errno.EEXIST:
        raise ConfigEditorError("target_exists", "Target already exists", 409)
    if err_no in (errno.ENOSYS, errno.EINVAL):
        raise ConfigEditorError(
            "operation_not_supported",
            "Atomic no-overwrite rename is not supported on this platform",
            500,
        )
    raise _filesystem_error("rename", old_path, OSError(err_no, os.strerror(err_no)))


def _rename_file_no_replace(old_path: Path, new_path: Path) -> None:
    try:
        _renameat2_no_replace(old_path, new_path)
        return
    except ConfigEditorError as err:
        if err.code not in {"operation_not_supported"}:
            raise
    try:
        os.link(old_path, new_path, follow_symlinks=False)
    except FileExistsError as err:
        raise ConfigEditorError("target_exists", "Target file already exists", 409) from err
    except OSError as err:
        if err.errno == errno.EEXIST:
            raise ConfigEditorError("target_exists", "Target file already exists", 409) from err
        raise _filesystem_error("rename", old_path, err) from err
    try:
        old_path.unlink()
    except OSError as err:
        _cleanup_path(new_path)
        raise _filesystem_error("rename", old_path, err) from err


def _rename_directory_no_replace(old_path: Path, new_path: Path) -> None:
    _renameat2_no_replace(old_path, new_path)


def _prepare_replacement(path: Path, data: bytes, original_stat: os.stat_result) -> Path:
    tmp_path = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time.time_ns()}")
    try:
        fd = _secure_open_write(tmp_path, mode=stat_mode(original_stat), exclusive=True)
        try:
            if hasattr(os, "chown") and (original_stat.st_uid != os.geteuid() or original_stat.st_gid != os.getegid()):
                os.chown(tmp_path, original_stat.st_uid, original_stat.st_gid)
            os.chmod(tmp_path, stat_mode(original_stat))
            _write_fd(fd, data)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
    except OSError as err:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise _filesystem_error("prepare save", path, err) from err
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    return tmp_path


def stat_mode(stat_result: os.stat_result) -> int:
    return stat_result.st_mode & 0o777
