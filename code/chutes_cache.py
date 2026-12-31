"""Second-service test of the cache finding: cached input after a change of model, on the public Chutes trace.
Rules: docs/chutes_cache_plan.md. This file holds the calculation only; cluster/chutes_cache_run.py feeds it. NumPy only."""

import numpy as np

SECOND, HOUR = 1_000_000, 3_600_000_000
EDGES = np.array([60, 300, 3600]) * SECOND  # idle time: under 1 min, 1-5 min, 5-60 min, over 1 hour
GROUPS = ("under 1 min", "1 to 5 min", "5 to 60 min", "over 1 hour")
RULES = ("main", "same rule as first study", "returns", "main, equal weight per user")
SLACK, LOOKBACK, MIN_USERS, SHOW_USERS, DRAWS, SEED = 2000, 24 * HOUR, 100, 20, 1000, 20261230
BINS = np.linspace(0, 7, 701)  # log10 of uncached tokens + 1, for medians


def pairs(r):
    """Consecutive requests of one user. r: user, start, end (microseconds), model, tokens_in, tokens_out, cached (NaN if missing),
    reports (the model reports cache use), sorted by user, start and request id."""
    n = len(r["user"])
    i = np.arange(1, n)
    i = i[r["user"][1:] == r["user"][:-1]]
    p = i - 1
    gap = r["start"][i] - r["end"][p]
    ok = (r["cached"] >= 0) & (r["cached"] <= r["tokens_in"])
    keep = ok[i] & ok[p] & (gap >= 0) & (r["start"][i] != r["start"][p]) & (r["tokens_in"][i] > 0) & r["reports"][i]
    i, p, gap = i[keep], p[keep], gap[keep]
    grown = r["tokens_in"][i] - r["tokens_in"][p]
    return {"i": i, "user": r["user"][i], "group": np.searchsorted(EDGES, gap, side="right"), "switch": r["model"][i] != r["model"][p],
            "same_text": (grown >= 0) & (grown <= r["tokens_out"][p] + SLACK), "not_smaller": grown >= 0, "model": r["model"][i],
            "tokens_in": r["tokens_in"][i].astype(float), "cached": r["cached"][i].astype(float), "back": seen_before(r)[i]}


def seen_before(r):
    """True where the user already sent a request to this model in the 24 hours before."""
    order = np.lexsort((np.arange(len(r["user"])), r["model"], r["user"]))
    u, m, s = r["user"][order], r["model"][order], r["start"][order]
    out = np.zeros(len(u), bool)
    out[order[1:]] = (u[1:] == u[:-1]) & (m[1:] == m[:-1]) & (s[1:] - s[:-1] <= LOOKBACK)
    return out


def choose(q, rule):
    stay = ~q["switch"]
    if rule == "same rule as first study":
        return q["not_smaller"]
    if rule == "returns":
        return q["same_text"] & (stay | q["back"])
    return q["same_text"] & (stay | ~q["back"])


def tally(r):
    """Totals for one batch of whole users. Batches add up in combine()."""
    q = pairs(r)
    ids, u = np.unique(q["user"], return_inverse=True)
    out = {"users": ids, "sums": {}, "hist": np.zeros((4, 2, len(BINS) - 1)), "by_model": {}}
    for rule in RULES[:3]:
        k = choose(q, rule)
        table = np.zeros((len(ids), 4, 2, 3))
        cell = (u[k], q["group"][k], q["switch"][k].astype(int))
        for j, x in enumerate((q["cached"][k], q["tokens_in"][k], np.ones(k.sum()))):
            np.add.at(table, (*cell, j), x)
        out["sums"][rule] = table
    k = choose(q, "main")
    g, s, un = q["group"][k], q["switch"][k].astype(int), np.log10(q["tokens_in"][k] - q["cached"][k] + 1)
    np.add.at(out["hist"], (g, s, np.clip(np.digitize(un, BINS) - 1, 0, len(BINS) - 2)), 1)
    models, m = np.unique(q["model"][k], return_inverse=True)
    t = np.zeros((len(models), 4, 2, 2))
    for j, x in enumerate((q["cached"][k], q["tokens_in"][k])):
        np.add.at(t, (m, g, s, j), x)
    out["by_model"] = dict(zip(models.tolist(), t, strict=True))
    return out


def shares(table, weights, equal):
    """Cached share for stay and switch in each group, for each row of user weights."""
    if equal:
        with np.errstate(invalid="ignore"):
            each = np.nan_to_num(table[..., 0] / table[..., 1])
        top, bottom = np.tensordot(weights, each, 1), np.tensordot(weights, (table[..., 1] > 0).astype(float), 1)
    else:
        top, bottom = np.tensordot(weights, table[..., 0], 1), np.tensordot(weights, table[..., 1], 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return top / bottom


def combine(batches):
    """Results from all batches. Users never span batches."""
    n = sum(len(b["users"]) for b in batches)
    w = np.random.default_rng(SEED).poisson(1, (DRAWS, n)).astype(np.float32)
    result = {}
    for rule in RULES:
        equal = rule == RULES[3]
        table = np.concatenate([b["sums"]["main" if equal else rule] for b in batches])
        point, draws = shares(table, np.ones((1, n)), equal)[0], shares(table, w, equal)
        rows = []
        for g, name in enumerate(GROUPS):
            users = (table[:, g, :, 2] > 0).sum(0)
            row = {"idle": name, "users who stayed": int(users[0]), "users who switched": int(users[1])}
            if users.min() >= SHOW_USERS:
                d = draws[:, g, 1] - draws[:, g, 0]
                low, high = np.nanpercentile(d, [2.5, 97.5])
                row |= {"switches": int(table[:, g, 1, 2].sum()), "stay": float(point[g, 0]), "switch": float(point[g, 1]),
                        "gap": float(point[g, 1] - point[g, 0]), "low": float(low), "high": float(high)}
            else:
                row |= {"users who switched": "under 20"} if users[1] < SHOW_USERS else {}
            rows.append(row)
        result[rule] = rows
    hist, models = sum(b["hist"] for b in batches), {}
    for b in batches:
        for m, t in b["by_model"].items():
            models[m] = models.get(m, 0) + t
    t = np.array(list(models.values()))
    for g, row in enumerate(result["main"]):
        if "gap" not in row:
            continue
        for s, arm in enumerate(("stay", "switch")):
            c = np.cumsum(hist[g, s])
            row[f"median uncached tokens, {arm}"] = float(10 ** BINS[np.searchsorted(c, c[-1] / 2) + 1] - 1)
        both = (t[:, g, 0, 1] > 0) & (t[:, g, 1, 1] > 0)
        size = t[both, g, 1, 1]
        row["gap against staying on the same new model"] = float(
            (t[both, g, 1, 0].sum() - (size * t[both, g, 0, 0] / t[both, g, 0, 1]).sum()) / size.sum()) if both.any() else None
    result["verdict"] = verdict(result["main"])
    return result


def verdict(rows):
    used = [r for r in rows if "gap" in r and min(r["users who switched"], r["users who stayed"]) >= MIN_USERS]
    if not used:
        return "untestable"
    if all(r["high"] < 0 for r in used):
        return "holds"
    return "does not hold" if any(r["gap"] >= 0 for r in used) else "mixed"
