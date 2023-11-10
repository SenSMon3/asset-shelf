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
