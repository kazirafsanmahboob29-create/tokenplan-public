#!/usr/bin/env python3
"""Does the Chutes result depend on how conversations are inferred? Repeats the main comparison with other length allowances. Exploratory.
Usage: python chutes_cache_vary.py --slim DIR"""

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import chutes_cache as C  # noqa: E402

ALLOWED = (0, 200, 500, 1000, 2000, 5000, 20000)  # tokens the later input may add beyond the earlier reply; the paper uses 2,000


def totals(r):
    """Cached tokens, input tokens and pairs, by allowance, pause group, and stay or switch to a new model."""
    out = np.zeros((len(ALLOWED), 4, 2, 3))
    for a, slack in enumerate(ALLOWED):
        C.SLACK = slack
        q = C.pairs(r)
        keep = q["same_text"] & (~q["switch"] | ~q["back"])
        for g in range(4):
            for k in (0, 1):
                x = keep & (q["group"] == g) & (q["switch"] == bool(k))
                out[a, g, k] = q["cached"][x].sum(), q["tokens_in"][x].sum(), x.sum()
    return out


def main():
    from chutes_cache_run import batches

    t = sum(totals(r) for r in batches(Path(sys.argv[2])))
    for g, name in enumerate(C.GROUPS):
        print(f"\n{name}\n{'allowance':>10}{'stays':>13}{'switches':>11}{'stay':>8}{'switch':>8}{'gap':>8}")
        for a, slack in enumerate(ALLOWED):
            stay, switch = t[a, g, :, 0] / t[a, g, :, 1]
            print(f"{slack:>10,}{int(t[a, g, 0, 2]):>13,}{int(t[a, g, 1, 2]):>11,}{stay:>8.1%}{switch:>8.1%}{switch - stay:>8.1%}")


if __name__ == "__main__":
    main()
