import hashlib
import json
import os
import sqlite3
from pathlib import Path

from PIL import Image, ImageOps

import imagehash


def connect(home):
    home.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(home / "shelf.db")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS files (
      path TEXT PRIMARY KEY, stamp TEXT, digest TEXT, ph TEXT, w INTEGER,h INTEGER, size INTEGER,
      meta TEXT, fav INTEGER DEFAULT 0,tags TEXT DEFAULT '')""")
    return db


def scan(root, home, progress=lambda *args: None, cancelled=lambda: False):
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("请选择有效的目录")
    if root.is_relative_to(home.resolve()):
        raise ValueError("请选择缓存目录之外的目录")
    rows = []
    skipped = []
    fresh = 0
    db = connect(home)
    for folder, dirs, files in os.walk(root, onerror=lambda e: skipped.append(str(e))):
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and (Path(folder) / d).resolve() != home.resolve()
            and not (Path(folder) / d).is_junction()
        )
        for filename in sorted(files):
            if cancelled():
                db.commit()
                db.close()
                raise InterruptedError("扫描已停止")
            path = Path(folder) / filename
            if (
                path.suffix.lower()
                not in {
                    ".jpg",
                    ".jpeg",
                    ".webp",
                    ".png",
                    ".bmp",
                    ".tif",
                    ".tiff",
                    ".gif",
                }
                or path.is_symlink()
            ):
                continue
            try:
                stat = path.stat()
                stamp = f"{stat.st_mtime_ns}:{stat.st_size}"
                row = db.execute(
                    "SELECT * FROM files WHERE path=?", (str(path),)
                ).fetchone()
                if (
                    not row
                    or row["stamp"] != stamp
                    or not (home / (row["digest"] + ".jpg")).exists()
                ):
                    with path.open("rb") as f:
                        digest = hashlib.file_digest(f, "sha256").hexdigest()
                    with Image.open(path) as raw:
                        if raw.width * raw.height > 80_000_000:
                            raise ValueError("图片过大")
                        info = {
                            str(k): str(v)[:1500]
                            for k, v in raw.info.items()
                            if isinstance(v, (str, int, float))
                        }
                        info.update(
                            {
                                "EXIF " + str(k): str(v)[:200]
                                for k, v in raw.getexif().items()
                                if not isinstance(v, bytes)
                            }
                        )
                        im = ImageOps.exif_transpose(raw)
                        w, h = im.size
                        im.thumbnail((640, 480))
                        im = im.convert("RGB")
                        ph = str(imagehash.phash(im))
                        im.save(home / (digest + ".jpg"), quality=92)
                    db.execute(
                        """INSERT INTO files(path,stamp,digest,ph,w,h,size,meta) VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(path) DO UPDATE SET stamp=excluded.stamp,digest=excluded.digest,
                    ph=excluded.ph,w=excluded.w,h=excluded.h,size=excluded.size,meta=excluded.meta""",
                        (
                            str(path),
                            stamp,
                            digest,
                            ph,
                            w,
                            h,
                            stat.st_size,
                            json.dumps(info, ensure_ascii=False),
                        ),
                    )
                    row = db.execute(
                        "SELECT * FROM files WHERE path=?", (str(path),)
                    ).fetchone()
                    fresh += 1
                rows.append(dict(row))
                if len(rows) % 50 == 0:
                    db.commit()
                    progress(len(rows))
            except (
                OSError,
                ValueError,
                SyntaxError,
                Image.DecompressionBombError,
            ) as e:
                skipped.append(f"{path.name} · {e}")
    db.commit()
    db.close()
    return rows, fresh, skipped


def matches(rows):
    # Seven bands guarantee a shared band for hashes differing in at most six bits.
    buckets = {}
    exact = {}
    found = {}

    def pair(a, b, reason):
        found.setdefault(a["path"], {})[b["path"]] = reason
        found.setdefault(b["path"], {})[a["path"]] = reason

    for row in rows:
        if row["digest"] in exact:
            first = exact[row["digest"]]
            pair(first, row, "完全相同")
            continue
        exact[row["digest"]] = row
        n = int(row["ph"], 16)
        seen = set()
        for i in range(7):
            key = i, (n >> (9 * i)) & (1023 if i == 6 else 511)
            bucket = buckets.setdefault(key, [])
            for other in bucket:
                if other["path"] in seen:
                    continue
                seen.add(other["path"])
                if (n ^ int(other["ph"], 16)).bit_count() <= 6:
                    pair(row, other, "画面相似")
            bucket.append(row)
    return found


def save_note(home, path, fav, tags):
    db = connect(home)
    with db:
        db.execute("UPDATE files SET fav=?,tags=? WHERE path=?", (fav, tags, path))
    db.close()
