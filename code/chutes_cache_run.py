#!/usr/bin/env python3
"""Feed the public Chutes trace to chutes_cache.py. Rules: docs/chutes_cache_plan.md.

prepare  keeps ordinary users' text requests from the weeks with cached-token counts, and prints how many switches can be studied. It never
         prints a cached share.
run      the registered result, from the prepared files. Opened once: it refuses to overwrite.
Usage:  python chutes_cache_run.py selftest
        python chutes_cache_run.py prepare --source DIR_WITH_SOURCE_JSON --slim DIR
        python chutes_cache_run.py run --slim DIR --out FILE.json
"""

import argparse
import json
import sys
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import chutes_cache as C  # noqa: E402
from cache_feasibility import DAY, ELIGIBLE, models, shards  # noqa: E402
from chutes_launch import names  # noqa: E402

START, BUCKETS, HEAVY, REPORTS = 290, 64, 1000, 0.01  # day 290 is 2026-01-26, before cached tokens were first recorded
PREPARED = (104722151, [20195, 25804, 16807, 11856])  # requests, and switches by idle time, in docs/chutes_cache_plan.md section 7


def prepare(paths, root, pattern, column, slim):
    """Write one file per bucket of whole users, sorted for chutes_cache.pairs(); return counts only."""
    config = {"threads": 16, "memory_limit": "88GB", "temp_directory": str(root / "spill")}
    with duckdb.connect(config=config) as con:
        con.execute("SET enable_progress_bar = false")
        con.execute("SET preserve_insertion_order = false")
        models(con, pattern, column)
        for i, path in enumerate(paths):
            con.read_parquet(str(path)).create_view("trace", replace=True)
            con.execute(f"""COPY (SELECT rehash_round, user_id, epoch_us(started_at) AS s, epoch_us(completed_at) AS e, invocation_id, model,
                    coalesce("it"::DOUBLE, 'nan'::DOUBLE) AS tokens_in, coalesce("ot"::DOUBLE, 0) AS tokens_out,
                    coalesce(ct::DOUBLE, 'nan'::DOUBLE) AS cached, hash(rehash_round, user_id) % {BUCKETS} AS bucket
                FROM trace JOIN models USING (chute_id) WHERE {ELIGIBLE} AND epoch_us(started_at) >= {START * DAY})
                TO '{root}/part{i}' (FORMAT parquet, COMPRESSION zstd, PARTITION_BY (bucket))""")
            con.execute("DROP VIEW trace")
            print(f"shard {i + 1} staged", file=sys.stderr, flush=True)
        for b in range(BUCKETS):
            parts = [str(p) for p in root.glob(f"part*/bucket={b}/*.parquet")]
            if not parts:
                continue
            con.read_parquet(parts).create_view("events", replace=True)
            con.execute(f"""COPY (
                WITH heavy AS (SELECT DISTINCT rehash_round, user_id FROM events GROUP BY rehash_round, user_id, s // {DAY} HAVING count(*) > {HEAVY})
                SELECT {b * 10**7} + dense_rank() OVER (ORDER BY rehash_round, user_id) AS usr, s, e, model, tokens_in, tokens_out, cached
                FROM events ANTI JOIN heavy USING (rehash_round, user_id) ORDER BY usr, s, invocation_id)
                TO '{slim}/b{b:02d}.parquet' (FORMAT parquet, COMPRESSION zstd)""")
        kept = f"read_parquet('{slim}/b*.parquet')"
        found = con.execute(f"""SELECT model, count(*) FILTER (WHERE cached > 0 AND isfinite(cached)) AS hits, count(*) FILTER (WHERE isfinite(cached)) AS n
            FROM {kept} GROUP BY 1""").fetchall()
        reporting = sorted(m for m, hits, n in found if n and hits >= REPORTS * n)
        (slim / "reports.json").write_text(json.dumps(reporting))
        requests, users, first = con.execute(f"""SELECT count(*), count(DISTINCT usr), min(s) FILTER (WHERE cached > 0 AND isfinite(cached)) // {DAY}
            FROM {kept}""").fetchone()
    out = {"requests kept": requests, "users kept": users, "first day with cached tokens": first, "models": len(found), "models that report cache use": len(reporting)}
    table = {rule: np.zeros((4, 2), np.int64) for rule in C.RULES[:3]}
    switches = {rule: np.zeros(4, np.int64) for rule in table}
    for r in batches(slim):
        for rule, t in C.tally(r)["sums"].items():
            table[rule] += (t[..., 2] > 0).sum(0)
            switches[rule] += t[:, :, 1, 2].sum(0).astype(np.int64)
    out["what can be studied"] = {rule: [{"idle": g, "users who stayed": int(t[k, 0]), "users who switched": int(t[k, 1]), "switches": int(switches[rule][k])}
                                         for k, g in enumerate(C.GROUPS)] for rule, t in table.items()}
    return out


def batches(slim):
    """Prepared rows, one bucket of whole users at a time."""
    reporting = np.array(json.loads((slim / "reports.json").read_text()))
    with duckdb.connect() as con:
        for path in sorted(slim.glob("b*.parquet")):
            got = con.read_parquet(str(path)).fetchnumpy()
            if len(got["usr"]) < 2:
                continue
            r = {k: np.asarray(got[v]) for k, v in (("user", "usr"), ("start", "s"), ("end", "e"), ("model", "model"), ("tokens_in", "tokens_in"),
                                                    ("tokens_out", "tokens_out"), ("cached", "cached"))}
            order = np.lexsort((np.arange(len(r["user"])), r["start"], r["user"]))
            r = {k: v[order] for k, v in r.items()}
            yield r | {"reports": np.isin(r["model"], reporting)}


def selftest():
    """Three users through the whole path: a kept switch, a user over the daily limit, and requests that must not count."""
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as con:
        root, slim = Path(tmp), Path(tmp) / "slim"
        slim.mkdir()
        con.sql("SELECT * FROM (VALUES ('a', 'qwen/one'), ('b', 'qwen/one-TEE'), ('c', 'other/two')) m(chute_id, name)").write_parquet(str(root / "names.parquet"))
        base = 300 * 86400
        con.execute(f"""CREATE TABLE f AS SELECT id AS invocation_id, 1 AS rehash_round, u AS user_id, m AS chute_id, to_timestamp({base} + sec) AS started_at,
            CASE WHEN done THEN to_timestamp({base} + sec + 1) END AS completed_at, fn AS function_name, tin AS "it", 10.0 AS "ot", ct
            FROM (VALUES (1, 'x', 'a', 0, true, 'chat', 100.0, NULL), (2, 'x', 'a', 10, true, 'chat', 110.0, 50.0), (3, 'x', 'b', 20, true, 'chat', 120.0, 100.0),
                (4, 'x', 'c', 30, true, 'chat', 130.0, 13.0), (5, 'x', 'c', 35, false, 'chat', 130.0, 13.0), (6, 'x', 'c', 36, true, 'image', 130.0, 13.0))
                v(id, u, m, sec, done, fn, tin, ct)
            UNION ALL SELECT 100 + i, 1, 'heavy', 'a', to_timestamp({base} + i), to_timestamp({base} + i), 'chat', 10.0, 1.0, 5.0 FROM range(1001) t(i)""")
        con.table("f").write_parquet(str(root / "in.parquet"))
        got = prepare(iter([root / "in.parquet"]), root, str(root / "names.parquet"), "name", slim)
        rows = [r for r in batches(slim)]
        first = got["what can be studied"]["main"][0]
        q = C.pairs(rows[0])
        if (got["requests kept"], got["users kept"], got["first day with cached tokens"], first["switches"], len(rows), q["switch"].tolist(), q["cached"].tolist()) \
                != (4, 1, 300, 1, 1, [False, True], [100.0, 13.0]):
            raise RuntimeError(f"SELF-TEST FAILED: {got} {q}")
    print("self-test passed", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("selftest", "prepare", "run"))
    parser.add_argument("--source", type=Path)
    parser.add_argument("--slim", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "selftest":
        return selftest()
    if args.mode == "run":
        if args.out is None or args.out.exists():
            raise SystemExit("run needs --out, and that file must not exist: the result is opened once")
        result, rows = None, 0
        tallies = []
        for r in batches(args.slim):
            rows += len(r["user"])
            tallies.append(C.tally(r))
        result = C.combine(tallies)
        found = (rows, [g.get("switches") for g in result["main"]])
        if found != PREPARED:  # the plan names the data by these counts, printed by job 11607688 before any result was seen
            raise SystemExit("the prepared data are not the data named in the plan; nothing was saved")
        args.out.write_text(json.dumps(result, indent=1), encoding="utf-8")
        print(json.dumps(result, indent=1))
        return
    source = json.loads((args.source / "SOURCE.json").read_text())
    items = [f for f in source["files"] if json.loads((args.source / (Path(f["path"]).stem + ".json")).read_text())["last day"] >= START]
    args.slim.mkdir(parents=True, exist_ok=True)
    for old in args.slim.glob("b*.parquet"):
        old.unlink()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with redirect_stdout(StringIO()):
            pattern, column = names(source["revision"], root / "names")
        print(json.dumps(prepare(shards(items, source["revision"], root), root, pattern, column, args.slim), indent=1))


if __name__ == "__main__":
    main()
