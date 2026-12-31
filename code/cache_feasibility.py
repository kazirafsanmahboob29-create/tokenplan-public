#!/usr/bin/env python3
"""Aggregate coverage and session counts for the public Chutes trace."""

import argparse
import hashlib
import json
import sys
import tempfile
from collections.abc import Iterator
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import duckdb
from chutes_extract import REPO, TEXT, fetch
from chutes_launch import names

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from launch_study import identify  # noqa: E402

START, SPLIT, END = 258, 298, 321
DAY = 86_400_000_000
GAPS = (10, 30, 60)
ELIGIBLE = f"completed_at IS NOT NULL AND function_name IN {TEXT}"


def download(item: dict, revision: str, folder: Path) -> Path:
    """Stage one verified shard from the launcher's pinned manifest."""
    path = item["path"]
    local = folder / Path(path).name
    digest = hashlib.sha256()
    with fetch(f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{path}") as r:
        with local.open("xb") as f:
            while block := r.read(1 << 22):
                f.write(block)
                digest.update(block)
    if digest.hexdigest() != item["sha256"]:
        raise RuntimeError("Trace SHA-256 mismatch")
    return local


def selected(source: Path, files: list[dict]) -> list[dict]:
    """Use the hourly extractor's inclusive shard bounds before any trace downloads."""
    chosen = []
    for item in files:
        note = json.loads((source / (Path(item["path"]).stem + ".json")).read_text())
        if note["sha256"] != item["sha256"] or note["first day"] > note["last day"]:
            raise ValueError("Hourly shard metadata does not match the manifest")
        if note["first day"] <= END and note["last day"] >= START:
            chosen.append(item)
    if not chosen:
        raise ValueError("No overlapping trace shards")
    return chosen


def shards(items: list[dict], revision: str, root: Path) -> Iterator[Path]:
    """Release each verified raw file before downloading its successor."""
    for item in items:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            yield download(item, revision, Path(tmp))


def models(con: duckdb.DuckDBPyConnection, pattern: str, column: str) -> None:
    """Assign one integer per launch-study (maker, model) tuple."""
    con.read_parquet(pattern).create_view("catalog")
    rows = con.execute(f"""
        SELECT chute_id, any_value(trim("{column}")) FROM catalog
        WHERE trim("{column}") <> '' GROUP BY chute_id
    """).fetchall()
    if not rows:
        raise ValueError("Empty model catalog")
    ids = {}
    con.execute("CREATE TABLE models(chute_id VARCHAR, model INTEGER)")
    con.executemany(
        "INSERT INTO models VALUES (?, ?)",
        [(chute, ids.setdefault(identify(name), len(ids))) for chute, name in rows],
    )


def stage(con: duckdb.DuckDBPyConnection, paths: Iterator[Path], root: Path) -> int | None:
    """Measure cache coverage independently and retain only event keys for counting."""
    first = None
    for i, path in enumerate(paths):
        con.read_parquet(str(path)).create_view("trace", replace=True)
        where = f"{ELIGIBLE} AND epoch_us(started_at) // {DAY} BETWEEN {START} AND {END}"
        day = con.execute(f"""
            SELECT min(epoch_us(started_at)) // {DAY} FROM trace
            WHERE {where} AND isfinite(ct) AND ct > 0
        """).fetchone()[0]
        if day is not None:
            first = day if first is None else min(first, day)
        dest = str(root / f"part{i}").replace("'", "''")
        con.execute(f"""
            COPY (
                SELECT rehash_round, user_id, epoch_us(started_at) AS t, invocation_id,
                       model, hash(rehash_round, user_id) % 32 AS bucket
                FROM trace JOIN models USING (chute_id) WHERE {where}
            ) TO '{dest}' (FORMAT parquet, PARTITION_BY (bucket))
        """)
        con.execute("DROP VIEW trace")
    return first


def counts(paths: Iterator[Path], root: Path, pattern: str, column: str) -> dict:
    """Combine all shards for each user before applying the daily cap or session gaps."""
    labels = (f"{START}-{SPLIT - 1}", f"{SPLIT}-{END}")
    periods = {
        k: {
            "users": 0,
            "users_active_in_both": 0,
            "gaps_minutes": {g: dict(sessions=0, switches=0, switching_users=0) for g in GAPS},
        }
        for k in labels
    }
    removed = dict(users=0, requests=0)
    metrics = ", ".join(
        f"count(*) FILTER (WHERE dt IS NULL OR dt > {g * 60000000}) AS s{g}, "
        f"count(*) FILTER (WHERE dt <= {g * 60000000} AND changed) AS c{g}"
        for g in GAPS
    )
    totals = ", ".join(f"sum(s{g}), sum(c{g}), countif(c{g} > 0)" for g in GAPS)
    config = {"threads": 16, "memory_limit": "88GB", "temp_directory": str(root / "spill")}
    with duckdb.connect(config=config) as con:
        con.execute("SET enable_progress_bar = false")
        con.execute("SET preserve_insertion_order = false")
        models(con, pattern, column)
        first = stage(con, paths, root)
        for bucket in range(32):
            parts = [str(p) for p in root.glob(f"part*/bucket={bucket}/*.parquet")]
            if not parts:
                continue
            con.read_parquet(parts).create_view("events", replace=True)
            con.execute(f"""
                CREATE OR REPLACE TEMP TABLE excluded AS
                WITH daily AS (
                    SELECT rehash_round, user_id, t // {DAY} AS d, count(*) AS n
                    FROM events GROUP BY ALL
                )
                SELECT rehash_round, user_id, sum(n) AS requests
                FROM daily GROUP BY 1, 2 HAVING max(n) > 1000
            """)
            n, requests = con.execute(
                "SELECT count(*), coalesce(sum(requests), 0) FROM excluded"
            ).fetchone()
            removed["users"] += n
            removed["requests"] += requests
            rows = con.execute(f"""
                WITH kept AS (
                    SELECT *, t >= {SPLIT * DAY} AS later FROM events
                    ANTI JOIN excluded USING (rehash_round, user_id)
                ), adjacent AS (
                    SELECT later, rehash_round, user_id, t - lag(t) OVER w AS dt,
                           model <> lag(model) OVER w AS changed
                    FROM kept
                    WINDOW w AS (PARTITION BY rehash_round, user_id, later ORDER BY t, invocation_id)
                ), per_user AS (
                    SELECT later, rehash_round, user_id, {metrics},
                           count(*) OVER (PARTITION BY rehash_round, user_id) AS periods
                    FROM adjacent GROUP BY 1, 2, 3
                )
                SELECT later, count(*), countif(periods = 2), {totals}
                FROM per_user GROUP BY later
            """).fetchall()
            for later, users, both, *values in rows:
                period = periods[labels[later]]
                period["users"] += users
                period["users_active_in_both"] += both
                for i, gap in enumerate(GAPS):
                    for j, key in enumerate(("sessions", "switches", "switching_users")):
                        period["gaps_minutes"][gap][key] += values[3 * i + j]
    return {"first_trace_day": first, "removed": removed, "periods": periods}


def selftest() -> None:
    """Exercise inclusive bounds, quota, aliases, rotation, ties and period resets."""
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as con:
        root = Path(tmp)
        files = []
        for i, (a, b) in enumerate([(0, 257), (257, 258), (258, 321), (321, 322), (322, 350)]):
            files.append(dict(path=f"trace/{i}.parquet", sha256=str(i)))
            (root / f"{i}.json").write_text(
                json.dumps({"first day": a, "last day": b, "sha256": str(i)})
            )
        if selected(root, files) != files[1:4]:
            raise RuntimeError("Shard bounds failed")
        catalog = root / "names.parquet"
        con.sql("""SELECT * FROM (VALUES ('a','qwen/Qwen-X'), ('b','other/QWEN-X-FP8-TEE'),
                  ('c','org/other'), ('d',' ')) m(chute_id,name)""").write_parquet(str(catalog))
        con.execute("""
            CREATE TABLE fixture AS SELECT id AS invocation_id, r AS rehash_round,
                u AS user_id, m AS chute_id, to_timestamp(d*86400 + minutes*60) AS started_at,
                IF(id=0,NULL,true) AS completed_at, IF(id=1,'image','chat') AS function_name, ct
            FROM (VALUES
                (0,1,'x','a',258,0,1), (1,1,'x','a',258,0,1),
                (2,1,'x','c',257,1439,1), (3,1,'x','a',258,0,NULL),
                (4,1,'x','b',258,10,0), (5,1,'x','c',258,40,0),
                (6,1,'x','a',258,100,0), (7,1,'x','c',258,161,0),
                (8,1,'x','a',297,1439,0), (9,1,'x','c',298,0,1),
                (10,1,'x','a',298,0,0), (11,1,'x','b',298,10,0),
                (12,2,'x','a',321,1439,0), (13,1,'x','c',322,0,0),
                (14,1,'y','d',298,0,0), (15,1,'y','missing',298,1,0),
                (16,1,'heavy','a',258,0,0)
            ) f(id,r,u,m,d,minutes,ct)
            UNION ALL SELECT 100+i,1,'heavy','a',to_timestamp(300*86400),true,'chat',0
                      FROM range(1001) t(i)
            UNION ALL SELECT 2000+i,1,'limit','a',to_timestamp(321*86400),true,'chat',0
                      FROM range(1000) t(i)
        """)
        paths = [root / "a.parquet", root / "b.parquet"]
        for i, path in enumerate(paths):
            con.table("fixture").filter(f"invocation_id % 2 = {i}").write_parquet(str(path))
        got = counts(iter(paths), root, str(catalog), "name")
        if got != {
            "first_trace_day": 298,
            "removed": {"users": 1, "requests": 1002},
            "periods": {
                "258-297": {
                    "users": 1,
                    "users_active_in_both": 1,
                    "gaps_minutes": {
                        10: dict(sessions=5, switches=0, switching_users=0),
                        30: dict(sessions=4, switches=1, switching_users=1),
                        60: dict(sessions=3, switches=2, switching_users=1),
                    },
                },
                "298-321": {
                    "users": 3,
                    "users_active_in_both": 1,
                    "gaps_minutes": {
                        g: dict(sessions=3, switches=1, switching_users=1) for g in GAPS
                    },
                },
            },
        }:
            raise RuntimeError(f"Unexpected fixture counts: {got}")
    print("self-test passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source", type=Path)
    mode.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    source = json.loads((args.source / "SOURCE.json").read_text())
    if source["repo"] != REPO:
        raise ValueError("Unexpected trace repository")
    items = selected(args.source, source["files"])
    revision = source["revision"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with redirect_stdout(StringIO()):
            pattern, column = names(revision, root / "names")
        print(json.dumps(counts(shards(items, revision, root), root, pattern, column), indent=2))


if __name__ == "__main__":
    main()
