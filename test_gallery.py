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


def test_thumbnail():
    buf = io.BytesIO()
    text = PngImagePlugin.PngInfo()
    text.add_text("note", "unshared note")
    Image.new("RGBA", (400, 200)).save(buf, format="PNG", pnginfo=text)
    result = g.thumbnail(buf.getvalue(), 160)
    assert b"unshared note" not in result
    with Image.open(io.BytesIO(result)) as im:
        assert im.size == (160, 80) and im.format == "JPEG"
        assert not im.getexif()


def test_invalid_cache_key(tmp_path):
    item = {"path": "a.png", "w": 2, "h": 2, "size": 50, "digest": "../abc", "ph": "0" * 16}
    with pytest.raises(ValueError, match="摘要"):
        g.embed(tmp_path, item, 200)


def test_card():
    title = '"<tag>&'
    view = g.card({"w": 192, "h": 108, "size": 1500}, title, "data:")
    assert title not in view
    assert view.count("&quot;&lt;tag&gt;&amp;") == 2
    assert "192 × 108" in view


def test_notes():
    info = {"a": "a", "b": "b", "distance": 0, "kind": "similar"}
    text = g.explain(info, {"a": "A&B", "b": "B"})
    assert "A&amp;B" in text and "相差 0 位" in text and "文件相同" not in text


def test_empty(tmp_path):
    page = g.render([], tmp_path, 3)
    assert "跳过 3 项" in page and "没有找到" in page
    assert "<img " not in page


def test_limits(tmp_path):
    for opts in ({"width": 95}, {"width": 641}, {"limit": 65}):
        with pytest.raises(ValueError):
            g.render([], tmp_path, **opts)


def test_images(tmp_path):
    out = tmp_path / "review.html"
    g.export(ROOT, out, width=120)
    html = out.read_text("utf8")
    images = re.findall(r'src="data:image/jpeg;base64,([^"]+)"', html)
    assert len(images) == 4 and html.count("<details open>") == 2
    for image in images:
        with Image.open(io.BytesIO(base64.b64decode(image, validate=True))) as im:
            assert max(im.size) <= 120
            im.verify()
    assert "http:" not in html and "https:" not in html and "<script" not in html


def test_private(tmp_path):
    out = tmp_path / "a.html"
    g.export(ROOT, out)
    html = out.read_text("utf8")
    assert "afterglow" not in html and "tidepool" not in html
    assert str(ROOT) not in html
    assert not re.search(r"[0-9a-f]{64}", html)


def test_output(tmp_path):
    out = tmp_path / "test.html"
    out.write_text("saved", "utf8")
    with pytest.raises(FileExistsError):
        g.export(ROOT, out)
    assert out.read_text("utf8") == "saved"
    with pytest.raises(ValueError):
        g.export(ROOT, tmp_path / "index.png")


def test_cli(tmp_path):
    out = tmp_path / "with-names.html"
    g.main([str(ROOT), str(out), "--names", "--distance", "6"])
    html = out.read_text("utf8")
    assert "exports/afterglow-copy.png" in html and "tidepool.png" in html
    assert ROOT.parent.name not in html
