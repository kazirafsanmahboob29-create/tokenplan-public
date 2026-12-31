"""Tests for chutes_cache.py, on invented requests only."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chutes_cache as C  # noqa: E402

S = C.SECOND


def requests(*rows):
    names = ("user", "start", "end", "model", "tokens_in", "tokens_out", "cached")
    r = {k: np.array(v) for k, v in zip(names, zip(*rows, strict=True), strict=True)}
    r["cached"] = r["cached"].astype(float)
    return r | {"reports": np.ones(len(rows), bool)}


def world(seed, users=1500, kept=0.1, staying=0.9, idle=20.0):
    """Invented chats of 12 requests. After a change of model a share `kept` of input is cached; otherwise `staying`."""
    rng, rows = np.random.default_rng(seed), []
    for u in range(users):
        t, model, size = int(rng.integers(0, 10**12)), int(rng.integers(0, 3)), int(rng.integers(500, 5000))
        for k in range(12):
            new = k > 0 and rng.random() < 0.08
            if new:
                model += 3
            share = 0 if k == 0 else kept if new else staying
            rows.append((u, t, t + 5 * S, model, size, 300, int(size * share)))
            t += 5 * S + int(rng.exponential(idle) * S) + 1
            size += 300 + int(rng.integers(0, 500))
    return requests(*rows)


def gap(rows, k=0):
    return rows[k]["gap"]


def test_planted_loss_is_recovered():
    out = C.combine([C.tally(world(1))])
    assert abs(gap(out["main"]) + 0.8) < 0.01 and out["verdict"] == "holds"
    assert abs(out["main"][0]["gap against staying on the same new model"] + 0.8) < 0.02


def test_no_loss_does_not_hold():
    r = world(2, kept=0.9)
    out = C.combine([C.tally(r)])
    assert abs(gap(out["main"])) < 0.01 and out["verdict"] != "holds"


def test_batches_give_the_same_answer_as_one_run():
    r = world(3)
    cut = r["user"] < 700
    parts = [C.tally({k: v[m] for k, v in r.items()}) for m in (cut, ~cut)]
    a, b = C.combine([C.tally(r)]), C.combine(parts)
    assert a == b


def test_which_pairs_count():
    r = requests((1, 0, S, 1, 100, 10, 0), (1, 30 * S, 31 * S, 2, 120, 10, 60), (1, 40 * S, 41 * S, 1, 130, 10, 90), (1, 50 * S, 51 * S, 1, 9000, 10, 0),
                 (1, 50 * S, 52 * S, 1, 9000, 10, 0), (1, 51 * S, 53 * S, 1, 9000, 10, 0), (2, 0, S, 1, 100, 10, np.nan), (2, 9 * S, 10 * S, 1, 100, 10, 50))
    q = C.pairs(r)
    assert q["i"].tolist() == [1, 2, 3]  # ties, overlaps, missing cache counts and first requests are out
    assert q["switch"].tolist() == [True, True, False] and q["back"].tolist() == [False, True, True]
    assert q["same_text"].tolist() == [True, True, False]
    assert C.choose(q, "main").tolist() == [True, False, False]
    assert C.choose(q, "returns").tolist() == [False, True, False]
    assert C.choose(q, "same rule as first study").tolist() == [True, True, True]


def test_idle_groups_and_silent_models():
    h = 3600 * S
    r = requests((1, 0, 0, 1, 10, 0, 1), (1, 59 * S, 59 * S, 1, 10, 0, 1), (1, 119 * S, 119 * S, 1, 10, 0, 1), (1, 419 * S, 419 * S, 1, 10, 0, 1),
                 (1, 419 * S + h, 419 * S + h, 1, 10, 0, 1))
    assert C.pairs(r)["group"].tolist() == [0, 1, 2, 3]
    r["reports"][2] = False
    assert C.pairs(r)["group"].tolist() == [0, 2, 3]


def test_a_model_used_over_a_day_ago_is_new_again():
    d = 24 * C.HOUR
    r = requests((1, 0, 1, 1, 10, 0, 0), (1, d + 5, d + 6, 2, 10, 0, 0), (1, d + 9, d + 10, 1, 10, 0, 0))
    assert not C.pairs(r)["back"][-1]


def test_small_groups_are_hidden():
    out = C.combine([C.tally(world(4, users=15))])
    assert "gap" not in out["main"][0] and out["verdict"] == "untestable"


def test_verdicts():
    def rows(*v):
        return [{"gap": g, "low": a, "high": b, "users who switched": 500, "users who stayed": 500} for g, a, b in v]

    assert C.verdict(rows((-0.5, -0.6, -0.4), (-0.1, -0.2, -0.05))) == "holds"
    assert C.verdict(rows((-0.5, -0.6, -0.4), (0.1, 0.0, 0.2))) == "does not hold"
    assert C.verdict(rows((-0.5, -0.6, -0.4), (-0.1, -0.2, 0.05))) == "mixed"
