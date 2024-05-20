"""Save a portable listing of an image folder, or compare two listings."""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath, PureWindowsPath

import catalog
import neighbors


def relative(root: Path, filename: str) -> str:
    return Path(filename).resolve().relative_to(root.resolve()).as_posix()


def checked_path(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name.isprintable()
        or "\\" in name
        or ":" in name
        or PureWindowsPath(name).drive
        or PurePosixPath(name).is_absolute()
        or any(part in ("", ".", "..") for part in name.split("/"))
    ):
        raise ValueError("清单里有无效路径")
    return name


def portable(root: Path, row) -> dict:
    return {
        "path": checked_path(relative(root, row["path"])),
        "size": row["size"],
        "w": row["w"],
        "h": row["h"],
        "digest": row["digest"],
        "ph": row["ph"],
    }
