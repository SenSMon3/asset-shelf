import json
from pathlib import Path

import pytest
from PIL import Image

import inventory as inv


ROOT = Path(__file__).parent / "examples"


def row(path, d="a", **overrides):
    return {
        "path": path, "w": 4, "h": 3, "size": 100, "digest": d * 64, "ph": "4" * 16,
        **overrides,
    }


def doc(*rows):
    return {"version": 1, "skipped": 0, "files": list(rows)}


def test_outside(tmp_path):
    root = tmp_path / "album"
    root.mkdir()
    assert inv.relative(root, str(root / "sub" / "a.jpg")) == "sub/a.jpg"
    with pytest.raises(ValueError):
        inv.relative(root, str(tmp_path / "a.jpg"))
