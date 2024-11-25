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


def test_broken_paths():
    assert inv.checked_path("草稿/海 报.png") == "草稿/海 报.png"
    for name in ("", ".", "..", "/ab", "a//b", "z:/a", r"a\b", "a/b/../c", "a\nb", None):
        with pytest.raises(ValueError):
            inv.checked_path(name)


def test_portable(tmp_path):
    source = row(str(tmp_path / "海.png"), fav=True, tags="test", meta="camera", stamp="12")
    assert inv.portable(tmp_path, source) == row("海.png")


def test_field_validation():
    for fields in ({"size": 0}, {"size": True}, {"digest": "bad"}, {"w": -1}, {"ph": ""}, {"meta": ""}):
        with pytest.raises(ValueError):
            inv.validate({**row("a"), **fields})


def test_canonical():
    a, b = row("a"), row("b")
    assert inv.canonical(iter([b, a])) == [a, b]
    with pytest.raises(ValueError, match="重复"):
        inv.canonical([a, a])
    with pytest.raises(ValueError, match="尺寸"):
        inv.canonical([a, {**b, "h": 8}])


def test_broken_image(tmp_path):
    Image.new("RGB", (32, 24)).save(tmp_path / "yes.png")
    (tmp_path / "no.png").write_bytes(b"broken")
    data = inv.snapshot(tmp_path)
    assert len(data["files"]) == 1 and data["skipped"] == 1
    assert tmp_path.name not in json.dumps(data)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["no.png", "yes.png"]


def test_read(tmp_path):
    path = tmp_path / "old.json"
    for data in ([], {}, {**doc(), "version": 2}, {**doc(), "skipped": -1}, {**doc(), "files": {}}):
        path.write_text(json.dumps(data), "utf8")
        with pytest.raises(ValueError):
            inv.read(path)


def test_shapes():
    data = doc(row("a.PnG"), row("b.png", "b", h=4), row("c.JPG", "c", h=5))
    summary = inv.summary(data)
    assert summary["formats"] == {".png": 2, ".jpg": 1}
    assert summary["orientation"] == {"landscape": 1, "square": 1, "portrait": 1}


def test_copy_bytes():
    data = doc(row("a"), row("b"), row("c"), row("d", "d", size=31))
    result = inv.summary(data)
    assert (result["count"], result["unique"]) == (4, 2)
    assert result["bytes"] == 331 and result["copy_bytes"] == 200


def test_compare():
    old = doc(row("a"), row("x", "b"), row("y", "c"))
    new = doc(row("z"), row("x", "d"), row("j", "f"))
    assert inv.compare(old, new) == {
        "added": ["j"], "missing": ["y"], "changed": ["x"],
        "renamed": [{"from": "a", "to": "z"}], "ambiguous": [], "skipped": [0, 0],
    }


def test_uncertain_moves():
    result = inv.compare(doc(row("b"), row("a")), doc(row("c")))
    assert result["ambiguous"] == [{"from": ["a", "b"], "to": ["c"]}]
    assert not any(result[k] for k in ("renamed", "added", "missing"))


def test_exclusive(tmp_path):
    path = tmp_path / "sample.json"
    data = doc(row("草图.png"))
    inv.save(path, data)
    with pytest.raises(FileExistsError):
        inv.save(path, doc())
    assert inv.read(path) == data


def test_commands(tmp_path, capsys):
    file = str(tmp_path / "demo.json")
    inv.main(["save", str(ROOT), file])
    data = json.loads(capsys.readouterr().out)
    assert data["count"] == 14 and data["unique"] == 13
    inv.main(["stats", file])
    assert json.loads(capsys.readouterr().out) == data
    inv.main(["review", file])
    assert len(json.loads(capsys.readouterr().out)) == 2
    inv.main(["diff", file, file])
    assert not json.loads(capsys.readouterr().out)["changed"]
