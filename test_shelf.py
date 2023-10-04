import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path

from catalog import matches, save_note, scan
from PIL import Image
from shelf import QApplication, QFileDialog, Shelf

ROOT = Path(__file__).resolve().parent / "examples"


def test_readonly(tmp_path):
    before = {p: p.read_bytes() for p in ROOT.rglob("*") if p.is_file()}
    rows, n, errors = scan(ROOT, tmp_path)
    assert len(rows) == n == 14 and not errors
    found = matches(rows)
    assert len(found) == 4 and {next(iter(d.values())) for d in found.values()} == {
        "完全相同",
        "画面相似",
    }
    save_note(tmp_path, rows[0]["path"], True, "海边")
    after, count, _ = scan(ROOT, tmp_path)
    assert count == 0 and after[0]["fav"] and after[0]["tags"] == "海边"
    assert all(p.read_bytes() == v for p, v in before.items())


def test_incremental(tmp_path):
    path = tmp_path / "tiny.png"
    index = tmp_path / ".index"
    Image.new("RGB", (16, 20)).save(path)
    assert scan(tmp_path, index)[1] == 1
    path.write_bytes(b"bad")
    assert len(scan(tmp_path, index)[2]) == 1
    Image.new("RGB", (25, 14)).save(path)
    assert scan(tmp_path, index)[0][0]["w"] == 25
    assert scan(tmp_path, index)[1] == 0
