"""Workspace locks and atomic no-replace publication."""

from contextlib import contextmanager
import ctypes
import errno
import os
from pathlib import Path
import stat
import sys


def entry_stat(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Symbolic links and reparse points are unsupported: {path}")
    return info


def workspace_path(path):
    absolute = Path(os.path.abspath(path))
    if not absolute.name:
        raise ValueError("Choose a workspace below the filesystem root.")
    return absolute.parent.resolve() / absolute.name


def lock_path(destination):
    return destination.with_name(f".{destination.name}.sameproject.lock")


@contextmanager
def workspace_lock(destination):
    """Keep a stable file for the OS lock. File presence does not mean it is held."""
    legacy = destination.with_name(f".{destination.name}.sameproject-lock")
    if entry_stat(legacy) is not None:
        raise ValueError(
            f"Legacy workspace lock at {legacy}. Stop older SameProject processes, "
            "then move this marker aside and retry."
        )

    path = lock_path(destination)
    existing = entry_stat(path)
    if existing is not None and not stat.S_ISREG(existing.st_mode):
        raise ValueError(f"Invalid workspace lock file: {path}")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags, 0o600)
    try:
        opened = os.fstat(fd)
        existing = entry_stat(path)
        if existing is None or not stat.S_ISREG(opened.st_mode) or not os.path.samestat(opened, existing):
            raise ValueError(f"Workspace lock changed while opening: {path}")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise
            raise BlockingIOError(
                f"Workspace lock is active at {path}. Wait for the other operation to finish, then retry."
            ) from error
        yield
    finally:
        os.close(fd)


def rename_new(source, destination):
    """Publish a directory atomically while protecting even an empty target."""
    if os.name == "nt":
        source.rename(destination)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    old, new = os.fsencode(source), os.fsencode(destination)
    try:
        if sys.platform == "darwin":
            rename = libc.renamex_np
            rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
            result = rename(old, new, 4)  # RENAME_EXCL
        elif sys.platform.startswith("linux"):
            rename = libc.renameat2
            rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            result = rename(-100, old, -100, new, 1)  # AT_FDCWD, RENAME_NOREPLACE
        else:
            raise OSError("Atomic no-replace directory moves are unavailable on this platform.")
    except AttributeError as error:
        raise OSError("Atomic no-replace directory moves are unavailable on this platform.") from error
    if result:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), destination)
