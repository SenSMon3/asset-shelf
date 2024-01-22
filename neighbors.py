"""Look up 64-bit image fingerprints at a configurable Hamming distance."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field


def fingerprint(text: str) -> int:
    if not isinstance(text, str) or not re.fullmatch("[0-9a-fA-F]{16}", text):
        raise ValueError("需要 16 位十六进制图像指纹")
    return int(text, 16)


def distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def radius(number: int) -> int:
    if type(number) is not int or not 0 <= number <= 64:
        raise ValueError("距离应为 0 到 64 之间的整数")
    return number


@dataclass
class Node:
    value: int
    names: list[str] = field(default_factory=list)
    children: dict[int, Node] = field(default_factory=dict)


class Index:
    def __init__(self):
        self.root = None
        self.names = set()

    def insert(self, path: str, ph: str) -> None:
        val = fingerprint(ph)
        if path in self.names:
            raise ValueError(f"重复路径 {path}")
        self.names.add(path)
        current = self.root
        if current is None:
            self.root = Node(val, [path])
            return
        while True:
            step = distance(val, current.value)
            if step == 0:
                current.names.append(path)
                return
            if step not in current.children:
                current.children[step] = Node(val, [path])
                return
            current = current.children[step]


def walk(index: Index, ph: str, limit: int):
    val, reach = fingerprint(ph), radius(limit)
    stack = [index.root] if index.root is not None else []
    while stack:
        node = stack.pop()
        gap = distance(val, node.value)
        if gap <= reach:
            for name in node.names:
                yield gap, name
        for edge, child in node.children.items():
            if gap - reach <= edge <= gap + reach:
                stack.append(child)


def search(index: Index, ph: str, limit: int = 6, *, exclude=None):
    return sorted((d, path) for d, path in walk(index, ph, limit) if path != exclude)


def build(rows) -> Index:
    index = Index()
    for row in rows:
        index.insert(row["path"], row["ph"])
    return index


def families(rows):
    groups = defaultdict(list)
    paths = set()
    for row in rows:
        path = row["path"]
        if path in paths:
            raise ValueError(f"重复路径 {path}")
        paths.add(path)
        groups[row["digest"]].append(row)
    grouped = [sorted(items, key=lambda r: r["path"]) for items in groups.values()]
    return sorted(grouped, key=lambda g: g[0]["path"])


def closest(groups, limit=6):
    index = Index()
    radius(limit)
    for group in groups:
        row = group[0]
        for gap, path in search(index, row["ph"], limit):
            yield path, row["path"], gap
        index.insert(row["path"], row["ph"])


def edges(rows, limit=6):
    groups = families(rows)
    for group in groups:
        for copy in group[1:]:
            yield group[0]["path"], copy["path"], 0, "copy"
    for a, b, gap in closest(groups, limit):
        yield a, b, gap, "similar"


def components(pairs):
    links = defaultdict(set)
    for a, b, *_ in pairs:
        if a == b:
            continue
        links[a].add(b)
        links[b].add(a)
    visited = set()
    for start in sorted(links):
        if start in visited:
            continue
        stack, found = [start], []
        visited.add(start)
        while stack:
            node = stack.pop()
            found.append(node)
            for other in links[node]:
                if other not in visited:
                    visited.add(other)
                    stack.append(other)
        yield sorted(found)


def review(rows, limit=6):
    pairs = list(edges(rows, limit))
    indexed = defaultdict(list)
    for a, b, gap, kind in pairs:
        indexed[a].append({"a": a, "b": b, "distance": gap, "kind": kind})
    return [
        {"images": group, "links": [link for name in group for link in indexed[name]]}
        for group in components(pairs)
    ]
