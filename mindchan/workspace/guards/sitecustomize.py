"""Defense-in-depth guard loaded automatically in Mindchan Python children.

This is not an OS sandbox. It blocks ordinary Python file and SQLite access to
Mindchan's protected workspace database storage.
"""
from __future__ import annotations

import builtins
import io
import os
import sqlite3
from pathlib import Path

_ROOT = os.environ.get("MINDCHAN_PROTECTED_DB_ROOT")
if _ROOT:
    _root = Path(_ROOT).resolve()
    _original_open = builtins.open
    _original_io_open = io.open
    _original_os_open = os.open
    _original_sqlite_connect = sqlite3.connect
    _original_unlink = os.unlink
    _original_remove = os.remove
    _original_rename = os.rename
    _original_replace = os.replace

    def _check_path(value):
        if isinstance(value, int):
            return
        try:
            Path(os.fspath(value)).expanduser().resolve().relative_to(_root)
        except (TypeError, ValueError, OSError, RuntimeError):
            return
        raise PermissionError("Protected workspace databases require manage_database and human approval.")

    def guarded_open(file, *args, **kwargs):
        _check_path(file)
        return _original_open(file, *args, **kwargs)

    def guarded_io_open(file, *args, **kwargs):
        _check_path(file)
        return _original_io_open(file, *args, **kwargs)

    def guarded_os_open(file, *args, **kwargs):
        _check_path(file)
        return _original_os_open(file, *args, **kwargs)

    def guarded_sqlite_connect(database, *args, **kwargs):
        _check_path(database)
        return _original_sqlite_connect(database, *args, **kwargs)

    def guarded_unlink(path, *args, **kwargs):
        _check_path(path)
        return _original_unlink(path, *args, **kwargs)

    def guarded_rename(src, dst, *args, **kwargs):
        _check_path(src)
        _check_path(dst)
        return _original_rename(src, dst, *args, **kwargs)

    def guarded_replace(src, dst, *args, **kwargs):
        _check_path(src)
        _check_path(dst)
        return _original_replace(src, dst, *args, **kwargs)

    builtins.open = guarded_open
    io.open = guarded_io_open
    os.open = guarded_os_open
    os.unlink = guarded_unlink
    os.remove = guarded_unlink
    os.rename = guarded_rename
    os.replace = guarded_replace
    sqlite3.connect = guarded_sqlite_connect
