#!/usr/bin/env python3
"""How fast does a cache fade? Real requests on Chutes by users who kept the same model, by length of pause. Exploratory.

Uses the files made by `chutes_cache_run.py prepare`. Only pairs that look like one conversation moving on are kept, as in
docs/chutes_cache_plan.md section 3. Switches are never read, so the unopened part of that plan stays unopened.
Usage:  python cache_fade.py selftest | python cache_fade.py run --slim DIR
"""

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import chutes_cache as C  # noqa: E402

EDGES = [0, 1, 2, 5, 10, 15, 20, 30, 45, 60, 90, 120, 240, 480, 1440]  # minutes
DRAWS, SHOW = 1000, 20


def stays(r):
    """Per user and pause: cached tokens, input tokens and pairs, for the same model only."""
    q = C.pairs(r)
    pause = (r["start"][q["i"]] - r["end"][q["i"] - 1]) / (60 * C.SECOND)
    k = ~q["switch"] & q["same_text"] & (pause < EDGES[-1])
    ids, u = np.unique(q["user"][k], return_inverse=True)
    out = np.zeros((len(ids), len(EDGES) - 1, 3))
    b = np.searchsorted(EDGES, pause[k], side="right") - 1
    for j, x in enumerate((q["cached"][k], q["tokens_in"][k], np.ones(k.sum()))):
        np.add.at(out, (u, b, j), x)
    return out


def curve(table):
    """Rows of (from, to, users, pairs, share by tokens, low, high, average user's share)."""
    w = np.random.default_rng(C.SEED).poisson(1, (DRAWS, len(table)))
    rows = []
    for b in range(len(EDGES) - 1):
        t = table[:, b]
        used = t[:, 2] > 0
        if used.sum() < SHOW:
            continue
        draws = (w @ t[:, 0]) / (w @ t[:, 1])
        rows.append((EDGES[b], EDGES[b + 1], int(used.sum()), int(t[:, 2].sum()), t[:, 0].sum() / t[:, 1].sum(), *np.percentile(draws, [2.5, 97.5]),
                     (t[used, 0] / t[used, 1]).mean()))
    return rows


def selftest():
    """Invented users whose cache is 90% for pauses under 5 minutes and gone after that."""
    S, rows = C.SECOND, []
    for u in range(60):
        t, size = 0, 1000
        for k, wait in enumerate((0, 30, 90, 400, 30, 4000)):
            t += wait * S
            rows.append((u, t, t, 1, size, 100, 0 if k == 0 or wait >= 300 else 0.9 * size))
            size += 100
    names = ("user", "start", "end", "model", "tokens_in", "tokens_out", "cached")
    r = {k: np.array(v) for k, v in zip(names, zip(*rows, strict=True), strict=True)} | {"reports": np.ones(len(rows), bool)}
    got = [(a, round(s, 6), n) for a, _, _, n, s, *_ in curve(stays(r))]
    if got != [(0, 0.9, 120), (1, 0.9, 60), (5, 0.0, 60), (60, 0.0, 60)]:
        raise SystemExit(f"SELF-TEST FAILED: {got}")
    print("self-test passed")


def main():
    if sys.argv[1:2] == ["selftest"]:
        return selftest()
    from chutes_cache_run import batches

    rows = curve(np.concatenate([stays(r) for r in batches(Path(sys.argv[3]))]))
    print("Same model kept. Share of input read from cache, by minutes since the last request\n")
    print(f"{'pause (min)':<14}{'users':>9}{'requests':>12}{'cached':>9}{'95% interval':>18}{'average user':>14}")
    for a, b, users, n, s, low, high, each in rows:
        print(f"{f'{a} to {b}':<14}{users:>9,}{n:>12,}{s:>9.1%}{f'{low:.1%} to {high:.1%}':>18}{each:>14.1%}")


if __name__ == "__main__":
    main()
