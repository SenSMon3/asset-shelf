from pathlib import Path
from random import Random

import pytest

import neighbors as n
from catalog import scan


def row(name, bits, content=None):
    return {"path": name, "ph": f"{bits:016x}", "digest": content or name}


def test_fingerprint():
    assert n.fingerprint("000000000000000A") == 10
    assert n.fingerprint("8" + "0" * 15) == 1 << 63
    for bad in ("", "1" * 15, "1" * 17, "0" * 15 + "z", None):
        with pytest.raises(ValueError):
            n.fingerprint(bad)


def test_distance():
    assert n.distance(17, 17) == 0
    assert n.distance(1 << 31, 1 << 63) == 2
    assert n.distance(0, 2**64 - 1) == 64


def test_radius():
    for invalid in (-1, 65, 2.5, True):
        with pytest.raises(ValueError):
            n.search(n.Index(), "a" * 16, invalid)
    assert n.search(n.Index(), "0" * 16, 0) == []


def test_reinsert():
    tree = n.build([row("coast.png", 0)])
    with pytest.raises(ValueError):
        tree.insert("coast.png", "F" * 16)
    assert n.search(tree, "0" * 16) == [(0, "coast.png")]


def test_exclusion():
    tree = n.build([row("b", 0), row("a", 0), row("c", 1)])
    assert n.search(tree, "0" * 16, 0, exclude="a") == [(0, "b")]
    assert n.search(tree, "0" * 16) == [(0, "a"), (0, "b"), (1, "c")]
