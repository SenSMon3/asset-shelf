"""Export a self-contained, read-only contact sheet of matching pictures."""

from __future__ import annotations

import argparse
import base64
import io
import tempfile
from html import escape
from pathlib import Path

from PIL import Image

import catalog
import inventory
import neighbors


def size_text(count: int) -> str:
    if count < 1024:
        return f"{count} B"
    if count < 1024 * 1024:
        return f"{count / 1024:.1f} KiB"
    return f"{count / (1024 * 1024):.1f} MiB"


def labels(rows, names=False):
    ordered = sorted(item["path"] for item in rows)
    return {path: path if names else f"图 {i:02d}" for i, path in enumerate(ordered, 1)}


def thumbnail(data: bytes, width: int) -> bytes:
    if not 96 <= width <= 640:
        raise ValueError("预览边长应在 96 到 640 之间")
    with Image.open(io.BytesIO(data)) as im:
        im.thumbnail((width, width), Image.Resampling.LANCZOS)
        rgb = im.convert("RGB")
        rgb.info.clear()
        out = io.BytesIO()
        rgb.save(out, format="JPEG", quality=87, optimize=True)
        return out.getvalue()


def embed(cache: Path, item, width: int) -> str:
    inventory.validate(item)
    preview = cache / (item["digest"] + ".jpg")
    if preview.is_symlink() or not preview.resolve().is_relative_to(cache.resolve()):
        raise ValueError("缩略图路径无效")
    raw = thumbnail(preview.read_bytes(), width)
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def card(row, name: str, uri: str) -> str:
    title = escape(name)
    dimensions = f"{row['w']} × {row['h']}"
    return (
        f'<figure><img src="{escape(uri)}" alt="{title}">'
        f'<figcaption><b>{title}</b><span>{dimensions} · {size_text(row["size"])}</span>'
        "</figcaption></figure>"
    )


def explain(link, captions):
    left, right = (escape(captions[link[k]]) for k in ("a", "b"))
    note = "文件相同" if link["kind"] == "copy" else f"画面相近，指纹相差 {link['distance']} 位"
    return f"<li>{left} 和 {right} <strong>{note}</strong></li>"


def panel(number, group, index, captions, pictures):
    cards = "".join(card(index[p], captions[p], pictures[p]) for p in group["images"])
    notes = "".join(explain(link, captions) for link in group["links"])
    return (
        f'<details open><summary>第 {number} 组 · {len(group["images"])} 张</summary>'
        f'<div class="grid">{cards}</div><ul>{notes}</ul></details>'
    )


STYLE = """
* { box-sizing:border-box }
body { margin:0 auto; width:min(94%,980px); padding:36px 0;
       font:16px/1.6 system-ui,sans-serif; background:#f4f3ef; color:#263535 }
header { margin:0 0 24px; padding:0 4px }
small { color:#207563; font-weight:700; letter-spacing:.12em }
h1 { margin:8px 0 0; font-size:clamp(26px,5vw,42px); letter-spacing:-.04em }
p, span { color:#526360 }
p { margin:4px 0 }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr)); gap:16px }
details { background:#fff; border:1px solid #e0e1da; padding:18px; margin:20px 0; border-radius:14px }
summary { padding:0; font-weight:650; cursor:pointer }
figure { margin:16px 0 0; min-width:0 }
img { width:100%; height:clamp(150px,30vw,285px); object-fit:contain; background:#f4f3ef; border-radius:7px }
figcaption { display:flex; flex-wrap:wrap; justify-content:space-between; gap:2px 10px; margin-top:4px }
figcaption,li { overflow-wrap:anywhere }
span, li { font-size:14px }
strong { font-weight:600; color:#196351 }
ul { margin:14px 0 0; padding:12px 0 0 22px; border-top:1px solid #e1e7e4 }
@media print { details { break-inside:avoid } body { background:white; padding:0 } }
"""


def page(total, skipped, sections, limit):
    count = len(sections)
    content = "".join(sections) if sections else "<p>没有找到需要复查的图。</p>"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>相似图片复查 · Asset Shelf</title><style>{STYLE}</style></head>
<body><header><small>ASSET SHELF</small><h1>{count} 组图片待复查</h1>
<p>已读 {total} 张 · 跳过 {skipped} 项 · 指纹最多相差 {limit} 位</p></header>
<main>{content}</main></body></html>
"""


def render(rows, cache, skipped=0, *, limit=6, width=480, names=False):
    neighbors.radius(limit)
    if not 96 <= width <= 640:
        raise ValueError("预览边长应在 96 到 640 之间")
    rows = inventory.canonical(rows)
    index = {r["path"]: r for r in rows}
    captions = labels(rows, names)
    sections = []
    for i, group in enumerate(neighbors.review(rows, limit), 1):
        pictures = {p: embed(cache, index[p], width) for p in group["images"]}
        sections.append(panel(i, group, index, captions, pictures))
    return page(len(rows), skipped, sections, limit)


def export(root: Path, output: Path, **options):
    if output.suffix.lower() != ".html":
        raise ValueError("输出文件请用 .html")
    if output.exists() or output.is_symlink():
        raise FileExistsError("换个文件名，已有文件不会覆盖")
    with tempfile.TemporaryDirectory() as home:
        cache = Path(home)
        rows, _, skipped = catalog.scan(root, cache)
        clean = [inventory.portable(root, r) for r in rows]
        result = render(clean, cache, len(skipped), **options)
    with output.open("x", encoding="utf-8", newline="\n") as target:
        target.write(result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--names", action="store_true", help="显示相对路径")
    parser.add_argument("--width", type=int, default=480)
    parser.add_argument("--distance", type=int, default=6)
    args = parser.parse_args(argv)
    try:
        export(args.folder, args.output, limit=args.distance, width=args.width, names=args.names)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
