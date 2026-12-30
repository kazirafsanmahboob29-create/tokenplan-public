#!/usr/bin/env python3
"""Launch study: do early adopters of a new AI model cut its maker's older models by a larger share than rivals' models?
Rules: docs/launch_prereg.md. Only totals over users are printed.
Usage:  python launch_study.py list --data DIR               launches that qualify, from use before each launch and who adopted
        python launch_study.py run  --data DIR --out FILE.md  the registered result; refuses to run twice
"""

import argparse
import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

PRE, POST = (-14, -1), (7, 20)
FAKE_PRE, FAKE_POST = (-14, -8), (-7, -1)
MIN_USERS, MIN_ADOPTERS, MIN_OWN, MIN_EVENTS, MIN_CHECKED = 500, 100, 50, 10, 8
MIN_ACTIVE, MIN_TRY, CAP, MATERIAL, SAME = 3, 5, 5.0, 0.05, 0.10
NEW, OWN, RIVAL, RECENT = range(4)
MAKERS = (("tngtech", "TNG"), ("deepseek", "DeepSeek"), ("qwen", "Alibaba"), ("qwq", "Alibaba"), ("tongyi", "Alibaba"), ("glm", "Zhipu"), ("kimi", "Moonshot"),
          ("minimax", "MiniMax"), ("mistral", "Mistral"), ("devstral", "Mistral"), ("magistral", "Mistral"), ("gemma", "Google"), ("gpt-oss", "OpenAI"),
          ("hermes", "Nous"), ("nemotron", "NVIDIA"), ("llama", "Meta"), ("ling-", "InclusionAI"), ("ring-", "InclusionAI"), ("mimo", "Xiaomi"))
LABELS = re.compile(r"-(tee|fp8|fp16|bf16|fp4|nvfp4|int4|int8|awq|gptq|gguf|turbo|fast)$")
T975 = (12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14, 2.13, 2.12, 2.11, 2.10, 2.09, 2.09,
        2.08, 2.07, 2.07, 2.06, 2.06, 2.06, 2.05, 2.05, 2.05, 2.04)


def identify(name):
    """(maker, model) with hosting labels removed, so a re-hosted copy is the same model."""
    name = name.lower()
    maker = next((m for key, m in MAKERS if key in name), name.split("/")[0])
    model = name.split("/")[-1]
    while LABELS.search(model):
        model = LABELS.sub("", model)
    return maker, model


def find_events(births, users, rounds):
    """Launches from {model: (maker, day)}, {model: users in 21 days} and [(first full day, last full day)]. Same maker within 3 days: one."""
    events = []
    for model, (maker, day) in sorted(births.items(), key=lambda x: (x[1][1], x[0])):
        inside = [i for i, (a, b) in enumerate(rounds, 1) if day + PRE[0] >= a and day + POST[1] <= b]
        if day < 14 or users.get(model, 0) < MIN_USERS or not inside:
            continue
        same = next((e for e in events if e["maker"] == maker and day - e["day"] <= 3), None)
        if same:
            same["models"].append(model)
        else:
            events.append({"maker": maker, "day": day, "round": inside[0], "models": [model]})
    return events


def kind_of(event, births):
    """Group of every model relative to one launch. Models under 14 days old at the launch, or newer, are kept apart as recent."""
    out = {}
    for model, (maker, day) in births.items():
        if model in event["models"]:
            out[model] = NEW
        elif day > event["day"] - 14:
            out[model] = RECENT
        else:
            out[model] = OWN if maker == event["maker"] else RIVAL
    return out


def per_user(user, day, kind, n):
    ids, index = np.unique(user, return_inverse=True)
    cube = np.zeros((len(ids), 4, 35), np.int64)
    np.add.at(cube, (index, kind, day + 14), n)
    return cube


def total(cube, window):
    return cube[:, :, window[0] + 14:window[1] + 15].sum(2)


def groups(cube, late=False):
    """Adopters: active before and in the first week, at least 5 requests to the new model that week. Others: same activity, no use of it
    through day 20, or only through day 6 if `late`."""
    active = cube.sum(1) > 0
    ready = (active[:, :14].sum(1) >= MIN_ACTIVE) & active[:, 14:21].any(1) & (cube[:, NEW, :14].sum(1) == 0)
    return ready & (cube[:, NEW, 14:21].sum(1) >= MIN_TRY), ready & (cube[:, NEW, :21 if late else 35].sum(1) == 0)


def match(cube, adopter, other, before):
    """Pair adopters with similar users, from use in the `before` window only. Sums stay whole numbers, so ties fall in one group."""
    x = total(cube, before)
    use = x.sum(1)
    keep = np.flatnonzero((adopter | other) & (use > 0))
    x, use, a = x[keep], use[keep], adopter[keep]
    if a.sum() < MIN_ADOPTERS:
        return None
    share = x / use[:, None]
    days = (cube[keep].sum(1)[:, before[0] + 14:before[1] + 15] > 0).mean(1)
    level = np.searchsorted(np.quantile(use, [0.2, 0.4, 0.6, 0.8]), use)
    group = level * 100 + np.digitize(share[:, OWN], [1e-9, 0.25, 0.5, 0.75, 1 - 1e-9]) * 10 + np.digitize(days, [0.34, 0.67])
    others = np.bincount(group[~a], minlength=600)
    paired = a & (others[group] >= 10)
    if paired.sum() < MIN_ADOPTERS:
        return None
    return {"rows": keep, "use": use, "share": share, "group": group, "adopter": a, "paired": paired, "base": share[paired].mean(0),
            "own users": int((x[paired, OWN] > 0).sum())}


def enough(m):
    return m is not None and m["own users"] >= MIN_OWN and min(m["base"][OWN], m["base"][RIVAL]) >= 0.02


def change(cube, m, before, after):
    """Adopters' change minus that of similar users, in shares of each user's own earlier use. Older and recent models are capped together at
    5 times earlier use and the new model separately, so heavy use of the new model cannot shrink the others."""
    y = total(cube, after)[m["rows"]] / m["use"][:, None] * (before[1] - before[0] + 1) / (after[1] - after[0] + 1)
    old = [OWN, RIVAL, RECENT]
    y[:, old] *= np.minimum(1, CAP / np.maximum(y[:, old].sum(1), 1e-12))[:, None]
    y[:, NEW] = np.minimum(y[:, NEW], CAP)
    d = y - m["share"]
    out = np.zeros(4)
    for g in np.unique(m["group"][m["paired"]]):
        t = m["paired"] & (m["group"] == g)
        out += t.sum() * (d[t].mean(0) - d[(m["group"] == g) & ~m["adopter"]].mean(0))
    return out / m["paired"].sum()


def gap_of(cube, m, before, after):
    if not enough(m):
        return None, None, None
    d = change(cube, m, before, after)
    own, rival = -d[OWN] / m["base"][OWN], -d[RIVAL] / m["base"][RIVAL]
    return float(own - rival), float(own), float(rival)


def measure(user, day, kind, n):
    """One launch. gap > 0: adopters cut the maker's older models by a larger share than rivals' models."""
    cube = per_user(user, day, kind, n)
    adopter, other = groups(cube)
    out = {"adopters": int(adopter.sum()), "others": int(other.sum())}
    m, fake = match(cube, adopter, other, PRE), match(cube, adopter, other, FAKE_PRE)
    out["matched"] = int(m["paired"].sum()) if m else 0
    out["gap"], out["own loss"], out["rival loss"] = gap_of(cube, m, PRE, POST)
    out["placebo gap"] = gap_of(cube, fake, FAKE_PRE, FAKE_POST)[0]
    out["gap late"] = gap_of(cube, match(cube, *groups(cube, late=True), PRE), PRE, POST)[0]
    d, f = (change(cube, x, *w) if x else None for x, w in ((m, (PRE, POST)), (fake, (FAKE_PRE, FAKE_POST))))
    new = d is not None and d[NEW] > 0
    out |= {k: float(-d[i] / d[NEW]) if new else None for k, i in (("from own", OWN), ("from rivals", RIVAL), ("from recent", RECENT))}
    out["growth"], out["placebo growth"] = float(d.sum() / d[NEW]) if new else None, None if f is None else float(f.sum())
    return out


def withdrawn(day, model, n, kinds):
    """True if a model with 20% or more of the own or the rival group's earlier use was gone in days 14 to 20 (under 1% of its earlier
    daily use), so its users had no choice."""
    before, after = defaultdict(float), defaultdict(float)
    for d, m, k in zip(day, model, n, strict=True):
        before[m] += k * (d < 0) / 14
        after[m] += k * (d >= 14) / 7
    for kind in (OWN, RIVAL):
        mine = {m: b for m, b in before.items() if kinds.get(m) == kind}
        if any(b >= 0.2 * sum(mine.values()) and after[m] < 0.01 * b for m, b in mine.items() if b):
            return True
    return False


def interval(values):
    v = np.asarray(values, float)
    half = T975[min(len(v) - 2, 29)] * v.std(ddof=1) / math.sqrt(len(v))
    return float(v.mean()), float(v.mean() - half), float(v.mean() + half)


def verdict(results):
    """Launches count equally. Launches with a withdrawn model are left out. A direction must also hold in every user-id round."""
    used = [r for r in results if r["gap"] is not None and not r["withdrawn"]]
    fakes = [r["placebo gap"] for r in used if r["placebo gap"] is not None]
    out = {"launches": len(used), "checked": len(fakes)}
    if len(used) < MIN_EVENTS or len(fakes) < MIN_CHECKED:
        return {**out, "label": "untestable"}
    mean, low, high = interval([r["gap"] for r in used])
    fake = interval(fakes)
    rounds = {k: float(np.mean([r["gap"] for r in used if r["round"] == k])) for k in sorted({r["round"] for r in used})}
    makers = sorted({r["maker"] for r in used})
    out |= {"gap": mean, "low": low, "high": high, "placebo": fake, "rounds": rounds,
            "without one maker": {m: float(np.mean([r["gap"] for r in used if r["maker"] != m])) for m in makers if len(makers) > 1}}
    if abs(fake[0]) >= MATERIAL and not fake[1] <= 0 <= fake[2]:
        out["label"] = "not trustworthy"
    elif low > MATERIAL and min(rounds.values()) > 0:
        out["label"] = "larger cut to its own"
    elif high < -MATERIAL and max(rounds.values()) < 0:
        out["label"] = "larger cut to rivals"
    elif low >= -SAME and high <= SAME:
        out["label"] = "no meaningful difference"
    else:
        out["label"] = "unclear"
    return out


def connect(folder):
    """Load the daily table with one row per user, day and model. A model is its maker plus its name without hosting labels."""
    import duckdb

    con = duckdb.connect(config={"memory_limit": "100GB", "temp_directory": f"{folder}/tmp"})
    con.execute("SET enable_progress_bar = false")
    con.execute(f"CREATE TABLE names AS SELECT chute_id, lower(any_value(name)) AS name FROM read_parquet('{folder}/names/*.parquet') GROUP BY 1")
    con.execute("CREATE TABLE ids (name VARCHAR, maker VARCHAR, model VARCHAR)")
    rows = [(n, *identify(n)) for (n,) in con.execute("SELECT DISTINCT name FROM names").fetchall()]
    con.executemany("INSERT INTO ids VALUES (?, ?, ?)", [(n, maker, f"{maker}/{model}") for n, maker, model in rows])
    con.execute(f"""CREATE TABLE t AS SELECT d.round, d.usr, d.day, i.model, any_value(i.maker) AS maker, sum(d.n)::BIGINT AS n
        FROM read_parquet('{folder}/*.parquet') d JOIN names USING (chute_id) JOIN ids i USING (name) GROUP BY 1, 2, 3, 4""")
    rounds = con.execute("SELECT min(day) + 1, max(day) - 1 FROM t GROUP BY round ORDER BY 1").fetchall()
    births = {m: (k, d) for m, k, d in con.execute("""SELECT model, any_value(maker), min(day) FROM (SELECT model, day, any_value(maker) AS maker
        FROM t GROUP BY 1, 2 HAVING count(DISTINCT (round, usr)) >= 20) GROUP BY 1""").fetchall()}
    con.execute("CREATE TABLE born (model VARCHAR, day0 INTEGER)")
    con.executemany("INSERT INTO born VALUES (?, ?)", [(m, d) for m, (_, d) in births.items()])
    users = dict(con.execute("""SELECT model, count(DISTINCT (round, usr)) FROM t JOIN born USING (model)
        WHERE day BETWEEN day0 AND day0 + 20 GROUP BY 1""").fetchall())
    return con, births, users, rounds


def rows_for(con, event, births):
    """One launch's rows. Models that never had 20 users in a day count as recent, so all use is included."""
    b = event["day"]
    con.execute("CREATE OR REPLACE TABLE k (model VARCHAR, kind INTEGER)")
    con.executemany("INSERT INTO k VALUES (?, ?)", list(kind_of(event, births).items()))
    got = con.execute(f"""SELECT usr, day - {b} AS day, coalesce(kind, {RECENT}) AS kind, sum(n)::BIGINT AS n FROM t LEFT JOIN k USING (model)
        WHERE day BETWEEN {b - 14} AND {b + 20} AND round = (SELECT round FROM t GROUP BY 1 HAVING min(day) < {b - 14} AND max(day) > {b + 20})
        GROUP BY 1, 2, 3""").fetchnumpy()
    return [np.asarray(got[c]).astype(np.int64) for c in ("usr", "day", "kind", "n")]


def was_withdrawn(con, event, births):
    b = event["day"]
    daily = con.execute(f"SELECT day - {b}, model, sum(n)::BIGINT FROM t WHERE day BETWEEN {b - 14} AND {b + 20} GROUP BY 1, 2").fetchall()
    return withdrawn(*zip(*daily, strict=True), kind_of(event, births))


def show_list(con, births, users, rounds):
    """Launches, their labels on the host and whether they can give a gap. Uses use before the launch, first-week adoption, and whether
    comparison users touched the new model through day 20. Never shows a change in use of older models."""
    events = find_events(births, users, rounds)
    print(f"qualifying launches: {len(events)} from {len({e['maker'] for e in events})} makers")
    usable, checked = defaultdict(int), 0
    for e in events:
        cube = per_user(*rows_for(con, e, births))
        adopter, other = groups(cube)
        m, fake = match(cube, adopter, other, PRE), match(cube, adopter, other, FAKE_PRE)
        usable[e["round"]] += enough(m)
        checked += enough(m) and enough(fake)
        names = [r[0] for r in con.execute("SELECT name FROM ids WHERE model IN (SELECT unnest(?)) ORDER BY 1", [e["models"]]).fetchall()]
        detail = f"matched {int(m['paired'].sum()):,}, own users {m['own users']:,}, own share {m['base'][OWN]:.1%}, rival share {m['base'][RIVAL]:.1%}" if m else "too few matched"
        print(f"  day {e['day']:>3} round {e['round']} {e['maker']:<12} adopters {int(adopter.sum()):,}, {detail} | {'usable' if enough(m) else 'not usable'}"
              f"{'' if enough(fake) or not enough(m) else ', no before-launch check'}\n      {', '.join(names)}")
    print(f"usable: {sum(usable.values())} (needs {MIN_EVENTS}), by round {dict(usable)}; with a before-launch check: {checked} (needs {MIN_CHECKED})")
    print("Launches with a withdrawn model are still to be removed when the result opens.")


def report(results, v):
    def num(x):
        return "" if x is None else f"{x:.2f}"

    lines = ["# Launch study: registered result", "", "Totals over users only. Rules: docs/launch_prereg.md.", "",
             f"**Verdict: {v['label']}** ({v['launches']} launches, {v['checked']} with a before-launch check)", ""]
    if "gap" in v:
        late = [r["gap late"] for r in results if r["gap"] is not None and not r["withdrawn"] and r["gap late"] is not None]
        everyone = [r["gap"] for r in results if r["gap"] is not None]
        lines += [f"- Gap: {v['gap']:.3f} (95% interval {v['low']:.3f} to {v['high']:.3f})",
                  f"- Same measure in the two weeks before launch: {v['placebo'][0]:.3f} ({v['placebo'][1]:.3f} to {v['placebo'][2]:.3f})",
                  "- Mean gap by user-id round: " + ", ".join(f"{k}: {g:.3f}" for k, g in v["rounds"].items()),
                  "- Leaving out one maker: " + ", ".join(f"{m} {g:.3f}" for m, g in v["without one maker"].items()),
                  "- Comparing with everyone who had not adopted by day 6: {:.3f} ({:.3f} to {:.3f})".format(*interval(late)),
                  "- Including launches with a withdrawn model: {:.3f} ({:.3f} to {:.3f}), {} launches".format(*interval(everyone), len(everyone)), ""]
    keys = ("gap", "placebo gap", "gap late", "own loss", "rival loss", "from own", "from rivals", "from recent", "growth", "placebo growth")
    lines += ["Shares \"from\" and growth are signed accounting terms that add to 1. Growth is shown only if the check before launch is under 0.05.", "",
              "| Day | Round | Maker | Models | Adopters | Matched | Others | Withdrawn | " + " | ".join(keys) + " |", "|" + "---|" * (8 + len(keys))]
    for r in results:
        clean = r["placebo growth"] is not None and abs(r["placebo growth"]) < MATERIAL
        shown = {**r, "growth": r["growth"] if clean else None}
        lines.append(f"| {r['day']} | {r['round']} | {r['maker']} | {', '.join(m.split('/')[-1] for m in r['models'])} | {r['adopters']:,} | {r['matched']:,} "
                     f"| {r['others']:,} | {'yes' if r['withdrawn'] else 'no'} | " + " | ".join(num(shown[k]) for k in keys) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("list", "run"))
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "run" and (args.out is None or args.out.exists()):
        raise SystemExit("run needs --out, and that file must not exist yet: the result is opened once")
    con, births, users, rounds = connect(args.data)
    if args.mode == "list":
        return show_list(con, births, users, rounds)
    results = [{**e, "withdrawn": was_withdrawn(con, e, births), **measure(*rows_for(con, e, births))} for e in find_events(births, users, rounds)]
    text = report(results, verdict(results))
    args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
