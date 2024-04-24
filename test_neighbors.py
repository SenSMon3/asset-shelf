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


def test_random_search():
    rng = Random(17)
    dataset = [row(str(i), rng.getrandbits(64)) for i in range(250)]
    tree = n.build(dataset)
    for limit in [0, 3, 6, 12, 24, 32, 64]:
        for q in dataset[::13]:
            answer = sorted(
                ((int(q["ph"], 16) ^ int(r["ph"], 16)).bit_count(), r["path"])
                for r in dataset
            )
            assert n.search(tree, q["ph"], limit) == [x for x in answer if x[0] <= limit]


def test_neighborhood():
    tree = n.build(row(str(i), i) for i in range(256))
    for i in range(256):
        result = n.search(tree, f"{i:016x}", 1)
        assert len(result) == 9 and result[0] == (0, str(i))


def test_order():
    data = [row("z", 12, "raw"), row("a", 12, "raw"), row("m", 13)]
    assert n.review(data) == n.review(reversed(data))
    assert list(n.closest(n.families(data))) == [("a", "m", 1)]


def test_collision():
    assert list(n.edges([row("red", 0), row("blue", 0)], 0)) == [
        ("blue", "red", 0, "similar")
    ]


def test_copies():
    rows = [row(f"{i:03}", 1, "same") for i in range(100)]
    pairs = list(n.edges(rows))
    assert len(pairs) == 99
    assert all(a == "000" and label == "copy" for a, _, _, label in pairs)


def test_components():
    pairs = [("x", "x"), ("c", "b"), ("b", "a"), ("a", "b"), ("e", "f")]
    assert list(n.components(pairs)) == [["a", "b", "c"], ["e", "f"]]


def test_bridge():
    g, = n.review([row("a", 0), row("b", 1), row("c", 3)], 1)
    assert g["images"] == ["a", "b", "c"]
    assert [(e["a"], e["b"]) for e in g["links"]] == [("a", "b"), ("b", "c")]


def test_example(tmp_path):
    from catalog import matches

    rows, _, errors = scan(Path(__file__).parent / "examples", tmp_path)
    assert not errors
    groups = n.review(rows)
    assert len(groups) == 2
    assert {name for g in groups for name in g["images"]} == set(matches(rows))
    assert sorted(x["kind"] for g in groups for x in g["links"]) == ["copy", "similar"]
