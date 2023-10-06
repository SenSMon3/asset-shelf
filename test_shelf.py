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


def test_controls(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = Shelf(ROOT, tmp_path / "cache")
    end = time.monotonic() + 15
    while not window.ready and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert window.ready and window.grid.count() == 14
    window.tabs[1].click()
    assert window.grid.count() == 4
    window.query.setText("tidepool")
    window.compare_button.click()
    assert window.comparison.isVisible()
    from PySide6.QtWidgets import QLabel

    details = " ".join(x.text() for x in window.comparison.findChildren(QLabel))
    assert "画面相似" in details
    assert "tidepool-small.jpg" in details and "tidepool.png" in details
    window.comparison.close()
    window.query.clear()
    window.jump.click()
    assert "copy" in window.name.text()
    window.switch(0)
    window.query.setText("ember")
    assert window.grid.count() == 1
    window.favorite.click()
    window.tags.setText("夜景")
    window.persist()
    window.query.setText("夜景")
    window.switch(2)
    assert window.grid.count() == 1
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path))
    window.export()
    dst = tmp_path / "ember.png"
    assert dst.read_bytes() == (ROOT / dst.name).read_bytes()
    dst.write_bytes(b"keep")
    window.export()
    assert dst.read_bytes() == b"keep"
    window.widths.setCurrentIndex(3)
    assert not window.grid.count()
    window.close()
