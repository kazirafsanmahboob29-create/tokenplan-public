#!/usr/bin/env python3
"""Launch study: build one table of who used which AI model each day, and list the model launches that can be studied.
Prints launch names, dates and sizes only; never where a new model's users came from, which is the question to be registered.
Usage:  python chutes_launch.py --out DIR --source DIR_WITH_SOURCE_JSON [--workers 4]
        python chutes_launch.py --selftest
"""

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
from multiprocessing import get_context
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chutes_extract import API, REPO, TEXT, fetch  # noqa: E402

BEFORE, AFTER = 14, 21  # days needed on each side of a launch, all inside one user-id round
DAILY = """SELECT rehash_round AS round, split_part(user_id, '_', 2)::INTEGER AS usr, (epoch_us(started_at) // 86400000000)::INTEGER AS day,
    chute_id, count(*) AS n, sum("it") AS tokens_in, sum("ot") AS tokens_out
    FROM read_parquet('{source}') WHERE completed_at IS NOT NULL AND function_name IN {text} GROUP BY ALL"""


def one(job):
    item, revision, out = job
    target = out / (Path(item["path"]).stem + ".parquet")
    if target.exists():
        return item["path"]
    scratch = Path(tempfile.mkdtemp(prefix="chutes-"))
    try:
        local, digest = scratch / "in.parquet", hashlib.sha256()
        with fetch(f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{item['path']}") as r, local.open("wb") as f:
            while block := r.read(1 << 22):
                f.write(block)
                digest.update(block)
        if digest.hexdigest() != item["sha256"]:
            raise RuntimeError(f"{item['path']}: SHA-256 does not match")
        con = duckdb.connect(config={"memory_limit": "24GB", "temp_directory": str(scratch), "threads": 8})
        part = target.with_suffix(".part")
        con.execute(f"COPY ({DAILY.format(source=local, text=TEXT)}) TO '{part}' (FORMAT parquet, COMPRESSION zstd)")
        part.rename(target)
        return item["path"]
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def names(revision, folder):
    """Download the release's table of public model names; return its path pattern and its name column."""
    folder.mkdir(exist_ok=True)
    with fetch(f"{API}/tree/{revision}?recursive=true") as r:
        paths = [f["path"] for f in json.load(r) if "chute_models" in f["path"] and f["path"].endswith(".parquet")]
    for i, path in enumerate(paths):
        with fetch(f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{path}") as r, (folder / f"{i}.parquet").open("wb") as f:
            shutil.copyfileobj(r, f)
    if not paths:
        raise RuntimeError("no model-name table found in the release")
    columns = [r[0] for r in duckdb.connect().execute(f"DESCRIBE SELECT * FROM read_parquet('{folder}/*.parquet')").fetchall()]
    print(f"model-name table: {paths}, columns {columns}")
    pick = next((c for c in ("model_name", "name", "model", "chute_name") if c in columns), None)
    if pick is None or "chute_id" not in columns:
        raise RuntimeError("cannot tell which column holds the model name; the daily tables are saved")
    return f"{folder}/*.parquet", pick


def launches(con):
    """Models first seen after the trace began, with both windows inside one user-id round. Needs table t(round, usr, day, model, n)."""
    return con.execute(f"""
        WITH edges AS (SELECT round, min(day) + 1 AS a, max(day) - 1 AS b FROM t GROUP BY 1),
        births AS (SELECT model, min(day) AS born FROM t GROUP BY 1),
        early AS (SELECT t.model, born, count(DISTINCT (round, usr)) AS users, sum(n)::BIGINT AS requests
                  FROM t JOIN births USING (model) WHERE day < born + {AFTER} GROUP BY 1, 2)
        SELECT e.model, e.born, e.users, e.requests,
               EXISTS (SELECT 1 FROM edges WHERE e.born - {BEFORE} >= a AND e.born + {AFTER} - 1 <= b) AS fits
        FROM early e WHERE e.born >= {BEFORE} ORDER BY e.users DESC""").fetchall()


def selftest():
    con = duckdb.connect()
    con.execute("""CREATE TABLE t AS
        SELECT 1 AS round, u::INTEGER AS usr, d::INTEGER AS day, 'old/a' AS model, 5 AS n FROM range(100) x(u), range(80) y(d)
        UNION ALL SELECT 1, u::INTEGER, d::INTEGER, 'new/b', 2 FROM range(30) x(u), range(30, 80) y(d)
        UNION ALL SELECT 1, u::INTEGER, d::INTEGER, 'late/c', 2 FROM range(20) x(u), range(70, 80) y(d)""")
    got = launches(con)
    if got != [("new/b", 30, 30, 30 * 21 * 2, True), ("late/c", 70, 20, 20 * 10 * 2, False)]:
        raise SystemExit(f"SELF-TEST FAILED: {got}")
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    args.out.mkdir(parents=True, exist_ok=True)
    source, start = json.loads((args.source / "SOURCE.json").read_text()), time.time()
    with get_context("spawn").Pool(args.workers, maxtasksperchild=1) as pool:
        for i, _ in enumerate(pool.imap_unordered(one, [(f, source["revision"], args.out) for f in source["files"]]), 1):
            if i % 5 == 0:
                print(f"[launch {time.strftime('%H:%M:%SZ', time.gmtime())}] {i}/{len(source['files'])} files | {time.time() - start:.0f}s", flush=True)
    pattern, column = names(source["revision"], args.out / "names")
    con = duckdb.connect(config={"memory_limit": "100GB", "temp_directory": str(args.out / "tmp")})
    con.execute("SET enable_progress_bar = false")
    con.execute(f"""CREATE TABLE t AS SELECT d.round, d.usr, d.day, lower(m.name) AS model, sum(d.n)::BIGINT AS n
        FROM read_parquet('{args.out}/*.parquet') d
        JOIN (SELECT chute_id, any_value("{column}") AS name FROM read_parquet('{pattern}') GROUP BY 1) m USING (chute_id) GROUP BY ALL""")
    rows, requests, models = con.execute("SELECT count(*), sum(n)::BIGINT, count(DISTINCT model) FROM t").fetchone()
    print(f"\nuser-day-model rows {rows:,}; requests to named models {requests:,}; named models {models:,}")
    found = launches(con)
    print(f"models first seen on day {BEFORE} or later: {len(found):,}")
    for least in (100, 500, 1000, 5000):
        good = [f for f in found if f[2] >= least and f[4]]
        print(f"  usable launches with {least:,}+ users in the first {AFTER} days: {len(good)} from {len({f[0].split('/')[0] for f in good})} makers")
    print("\nlargest launches (usable = both windows inside one user-id round)")
    for model, born, users, n, fits in found[:60]:
        print(f"  day {born:>3}  {users:>7,} users  {n:>12,} requests  {'usable' if fits else 'no    '}  {model}")


if __name__ == "__main__":
    main()
