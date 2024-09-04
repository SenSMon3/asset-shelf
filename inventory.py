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


def validate(row: dict) -> dict:
    fields = {"path", "w", "h", "size", "digest", "ph"}
    if not isinstance(row, dict) or set(row) != fields:
        raise ValueError("不认识这条图片记录")
    checked_path(row["path"])
    for key in ("w", "h", "size"):
        if type(row[key]) is not int or row[key] <= 0:
            raise ValueError("清单尺寸不正确")
    if not isinstance(row["digest"], str) or not re.fullmatch("[0-9a-f]{64}", row["digest"]):
        raise ValueError("文件摘要不正确")
    neighbors.fingerprint(row["ph"])
    return row


def canonical(rows):
    rows = list(rows)
    seen, copies = set(), {}
    for item in rows:
        validate(item)
        if item["path"] in seen:
            raise ValueError("清单内有重复路径")
        seen.add(item["path"])
        signature = item["size"], item["w"], item["h"]
        if copies.setdefault(item["digest"], signature) != signature:
            raise ValueError("同一文件的尺寸不一致")
    return sorted(rows, key=lambda item: item["path"])


def snapshot(root: Path) -> dict:
    with tempfile.TemporaryDirectory() as home:
        rows, _, skipped = catalog.scan(root, Path(home))
        files = canonical([portable(root, r) for r in rows])
    return {"version": 1, "skipped": len(skipped), "files": files}


def read(path: Path) -> dict:
    doc = json.loads(path.read_text("utf-8-sig"))
    if (
        not isinstance(doc, dict)
        or set(doc) != {"version", "skipped", "files"}
        or type(doc["version"]) is not int
        or doc["version"] != 1
        or not isinstance(doc["files"], list)
        or type(doc["skipped"]) is not int
        or doc["skipped"] < 0
    ):
        raise ValueError("不支持的清单格式")
    doc["files"] = canonical(doc["files"])
    return doc


def orientation(row) -> str:
    if row["w"] == row["h"]:
        return "square"
    return "landscape" if row["w"] > row["h"] else "portrait"


def summary(document) -> dict:
    rows = document["files"]
    groups = neighbors.families(rows)
    total = sum(r["size"] for r in rows)
    return {
        "count": len(rows),
        "skipped": document["skipped"],
        "unique": len(groups),
        "bytes": total,
        "copy_bytes": total - sum(g[0]["size"] for g in groups),
        "formats": dict(Counter(PurePosixPath(r["path"]).suffix.lower() for r in rows)),
        "orientation": dict(Counter(map(orientation, rows))),
    }


def by_content(rows):
    mapping = defaultdict(list)
    for row in rows:
        mapping[row["digest"]].append(row["path"])
    return {key: sorted(names) for key, names in mapping.items()}


def moves(missing, added):
    old, new = by_content(missing), by_content(added)
    matched, ambiguous = [], []
    for digest in sorted(old.keys() & new.keys()):
        left, right = old[digest], new[digest]
        if len(left) == len(right) == 1:
            matched.append({"from": left[0], "to": right[0]})
        else:
            ambiguous.append({"from": left, "to": right})
    return matched, ambiguous


def compare(before, after):
    previous = {r["path"]: r for r in before["files"]}
    current = {r["path"]: r for r in after["files"]}
    missing = previous.keys() - current.keys()
    added = current.keys() - previous.keys()
    matched, ambiguous = moves([previous[p] for p in missing], [current[p] for p in added])
    used_old = {r["from"] for r in matched} | {p for r in ambiguous for p in r["from"]}
    used_new = {r["to"] for r in matched} | {p for r in ambiguous for p in r["to"]}
    return {
        "skipped": [before["skipped"], after["skipped"]],
        "added": sorted(added - used_new),
        "missing": sorted(missing - used_old),
        "changed": sorted(
            p for p in previous.keys() & current.keys()
            if previous[p]["digest"] != current[p]["digest"]
        ),
        "renamed": matched,
        "ambiguous": ambiguous,
    }


def save(path: Path, data) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("save")
    create.add_argument("folder", type=Path)
    create.add_argument("output", type=Path)
    stats = actions.add_parser("stats")
    stats.add_argument("file", type=Path)
    diff = actions.add_parser("diff")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    review = actions.add_parser("review")
    review.add_argument("file", type=Path)
    review.add_argument("--distance", type=int, default=6)
    args = parser.parse_args(argv)
    try:
        if args.action == "save":
            data = snapshot(args.folder)
            save(args.output, data)
            result = summary(data)
        elif args.action == "stats":
            result = summary(read(args.file))
        elif args.action == "diff":
            result = compare(read(args.before), read(args.after))
        else:
            result = neighbors.review(read(args.file)["files"], args.distance)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
