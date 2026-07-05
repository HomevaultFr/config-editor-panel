"""Stable storage errors for Config Editor Panel."""

from __future__ import annotations

import errno
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class ConfigEditorError(Exception):
    """Error raised for rejected file operations."""

    code: str
    message: str
    status: int = 400


def _filesystem_error(operation: str, path: Path, err: OSError) -> ConfigEditorError:
    """Translate filesystem errors to stable API errors."""
    if err.errno == errno.EROFS:
        return ConfigEditorError(
            "read_only_filesystem",
            f"Filesystem is read-only while trying to {operation}: {path.name}",
            403,
        )
    if err.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)):
        return ConfigEditorError(
            "insufficient_storage",
            f"Not enough storage while trying to {operation}: {path.name}",
            507,
        )
    if err.errno in (errno.EACCES, errno.EPERM):
        return ConfigEditorError(
            "permission_denied",
            f"Permission denied while trying to {operation}: {path.name}",
            403,
        )
    return ConfigEditorError(
        "filesystem_error",
        f"Filesystem error while trying to {operation}: {path.name}",
        500,
    )
