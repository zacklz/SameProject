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


@contextmanager
def open_regular_file(path):
    original = entry_stat(path)
    if original is None or not stat.S_ISREG(original.st_mode):
        raise ValueError(f"File is missing or is not a regular file: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as file:
        if not os.path.samestat(original, os.fstat(file.fileno())):
            raise ValueError(f"File changed while opening: {path}")
        yield file


def workspace_path(path):
    absolute = Path(os.path.abspath(path))
    if not absolute.name:
        raise ValueError("Choose a workspace below the filesystem root.")
    return absolute.parent.resolve() / absolute.name


def lock_path(destination, lock_dir=None):
    if lock_dir is not None:
        return Path(lock_dir) / "workspace.lock"
    return destination.with_name(f".{destination.name}.sameproject.lock")


@contextmanager
def workspace_lock(destination, *, lock_dir=None):
    """Keep a stable file for the OS lock. File presence does not mean it is held."""
    legacy = destination.with_name(f".{destination.name}.sameproject-lock")
    if entry_stat(legacy) is not None:
        raise ValueError(
            f"Legacy workspace lock at {legacy}. Stop older SameProject processes, "
            "then move this marker aside and retry."
        )

    path = lock_path(destination, lock_dir=lock_dir)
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


def sync_directory(directory):
    if os.name == "nt":
        return
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def link_into_workspace(source, root, relative, identity):
    """Publish a completed file, without overwriting a concurrent addition."""
    if os.name == "nt":
        info = entry_stat(root)
        if info is None or (info.st_dev, info.st_ino) != identity:
            raise ValueError(f"Workspace changed while applying: {root}")
        parent = root
        for part in relative.parts[:-1]:
            parent = parent / part
            try:
                parent.mkdir()
            except FileExistsError:
                pass
            info = entry_stat(parent)
            if info is None or not stat.S_ISDIR(info.st_mode):
                raise NotADirectoryError(parent)
        os.link(source, parent / relative.name)
        return

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent_fd = os.open(root, flags)
    try:
        info = os.fstat(parent_fd)
        if (info.st_dev, info.st_ino) != identity:
            raise ValueError(f"Workspace changed while applying: {root}")
        for part in relative.parts[:-1]:
            try:
                os.mkdir(part, dir_fd=parent_fd)
                os.fsync(parent_fd)
            except FileExistsError:
                pass
            next_fd = os.open(part, flags, dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = next_fd
        os.link(source, relative.name, dst_dir_fd=parent_fd)
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def replace_preserving(source, backup, root, relative, identity):
    """Replace an existing file and retain whatever was at its path."""
    if os.name == "nt":
        info = entry_stat(root)
        if info is None or (info.st_dev, info.st_ino) != identity:
            raise ValueError(f"Workspace changed while applying: {root}")
        target = root
        for part in relative.parts:
            target /= part
            if entry_stat(target) is None:
                raise FileNotFoundError(target)
        replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        replace.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                            ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)
        if not replace(str(target), str(source), str(backup), 0, None, None):
            raise ctypes.WinError(ctypes.get_last_error())
        return

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != identity:
            raise ValueError(f"Workspace changed while applying: {root}")
        for part in relative.parts[:-1]:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        target = os.stat(relative.name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(target.st_mode):
            raise ValueError(f"Workspace file changed type: {relative}")
        libc = ctypes.CDLL(None, use_errno=True)
        if sys.platform == "darwin":
            swap, flag = libc.renameatx_np, 2  # RENAME_SWAP
        elif sys.platform.startswith("linux"):
            swap, flag = libc.renameat2, 2  # RENAME_EXCHANGE
        else:
            raise OSError("Atomic workspace updates are unavailable on this platform.")
        swap.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        at_fdcwd = -2 if sys.platform == "darwin" else -100
        if swap(at_fdcwd, os.fsencode(source), fd, os.fsencode(relative.name), flag):
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), relative)
        # If interrupted after the swap, recovery also checks the original at source.
        rename_new(source, backup)
        os.fsync(fd)
        sync_directory(source.parent)
    finally:
        os.close(fd)
