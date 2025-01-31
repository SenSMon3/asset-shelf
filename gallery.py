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
