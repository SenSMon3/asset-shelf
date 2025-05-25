import base64
import io
import re
from pathlib import Path

import pytest
from PIL import Image, PngImagePlugin

import gallery as g


ROOT = Path(__file__).parent / "examples"


def test_size():
    assert [g.size_text(n) for n in (1023, 1024, 1536, 2**20)] == [
        "1023 B", "1.0 KiB", "1.5 KiB", "1.0 MiB"
    ]


def test_labels():
    data = [{"path": "z.png"}, {"path": "a.png"}]
    assert g.labels(data) == {"a.png": "图 01", "z.png": "图 02"}
    assert g.labels(data, True)["z.png"] == "z.png"
    assert data[0]["path"] == "z.png"
