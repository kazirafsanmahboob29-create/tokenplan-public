#!/usr/bin/env python3
"""Shrink the public Chutes trace (6.1 billion requests, 45 files) to hourly totals per user, for Paper D.

Source: harvardMadsys/chutes_metadata on Hugging Face, CC BY 4.0 (Nixon et al., arXiv:2608.13573).
Each file is downloaded, checked against its published SHA-256, summarized and deleted. Finished files are skipped, so a
stopped job can be submitted again. The log shows only coverage (rows, users, dates), never how many requests users make a day.
Usage:  python chutes_extract.py --out DIR [--workers 4]
        python chutes_extract.py --selftest
"""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
import urllib.request
from multiprocessing import get_context
from pathlib import Path

import duckdb

REPO = "harvardMadsys/chutes_metadata"
API = f"https://huggingface.co/api/datasets/{REPO}"
TEXT = "('chat', 'chat_stream', 'completion', 'completion_stream')"
COLUMNS = {"invocation_id", "function_name", "chute_id", "user_id", "rehash_round", "started_at", "completed_at", "it", "ot"}
HOURLY = """
WITH t AS (
    SELECT rehash_round AS round, split_part(user_id, '_', 2)::INTEGER AS usr, hash(chute_id) AS model,
           (epoch_us(started_at) // 3600000000)::INTEGER AS hour, completed_at IS NOT NULL AS done,
           function_name IN {text} AS is_text, "it" AS tokens_in, "ot" AS tokens_out, started_at, invocation_id
    FROM read_parquet('{source}')),
marked AS (
    SELECT round, usr, hour, tokens_in, tokens_out,
           tokens_in = lag(tokens_in) OVER (PARTITION BY round, usr, model ORDER BY started_at, invocation_id) AS same
    FROM t WHERE done AND is_text),
texts AS (
    SELECT round, usr, hour, count(*) AS n_text, count(*) FILTER (WHERE same) AS repeats,
           sum(tokens_in) AS tokens_in, sum(tokens_out) AS tokens_out
    FROM marked GROUP BY ALL),
everything AS (
    SELECT round, usr, hour, count(*) AS n_started, count(*) FILTER (WHERE done) AS n_done FROM t GROUP BY ALL)
SELECT e.round, e.usr, e.hour, e.n_started, e.n_done, coalesce(x.n_text, 0) AS n_text, coalesce(x.repeats, 0) AS repeats,
       coalesce(x.tokens_in, 0) AS tokens_in, coalesce(x.tokens_out, 0) AS tokens_out
FROM everything e LEFT JOIN texts x USING (round, usr, hour)
ORDER BY 1, 2, 3
"""


def fetch(url, tries=4):
    for attempt in range(tries):
        try:
            return urllib.request.urlopen(url, timeout=120)
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(20 * (attempt + 1))


def summarize(source, target, threads, memory, scratch):
    """Write the hourly table for one file and return its coverage."""
    con = duckdb.connect(config={"threads": threads, "memory_limit": memory, "temp_directory": str(scratch)})
    found = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{source}')").fetchall()}
    if not COLUMNS <= found:
        raise RuntimeError(f"columns missing: {sorted(COLUMNS - found)}")
    part = target.with_suffix(".part")
    con.execute(f"COPY ({HOURLY.format(source=source, text=TEXT)}) TO '{part}' (FORMAT parquet, COMPRESSION zstd)")
    rows, users, first, last = con.execute(
        f"SELECT sum(n_started)::BIGINT, count(DISTINCT (round, usr)), min(hour), max(hour) FROM read_parquet('{part}')").fetchone()
    expected = con.execute(f"SELECT count(*) FROM read_parquet('{source}')").fetchone()[0]
    if rows != expected:
        raise RuntimeError(f"{source}: {expected} rows in, {rows} out")
    part.rename(target)
    con.close()
    return {"rows": rows, "users": users, "first day": first // 24, "last day": last // 24}


def one(job):
    item, revision, out, threads, memory = job
    target = out / (Path(item["path"]).stem + ".parquet")
    note = target.with_suffix(".json")
    if note.exists() and target.exists():
        return item["path"], json.loads(note.read_text()), True
    scratch = Path(tempfile.mkdtemp(prefix="chutes-"))
    try:
        started, local, digest = time.time(), scratch / "in.parquet", hashlib.sha256()
        with fetch(f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{item['path']}") as r, local.open("wb") as f:
            while block := r.read(1 << 22):
                f.write(block)
                digest.update(block)
        if digest.hexdigest() != item["sha256"]:
            raise RuntimeError(f"{item['path']}: SHA-256 does not match")
        loaded = time.time()
        info = summarize(local, target, threads, memory, scratch)
        info |= {"download s": round(loaded - started), "summary s": round(time.time() - loaded), "sha256": item["sha256"]}
        note.write_text(json.dumps(info))
        return item["path"], info, False
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def file_list(out):
    """The dataset's files at one fixed revision, saved on the first run and reused after that."""
    saved = out / "SOURCE.json"
    if saved.exists():
        return json.loads(saved.read_text())
    with fetch(API) as r:
        revision = json.load(r)["sha"]
    with fetch(f"{API}/tree/{revision}/data/trace") as r:
        listed = json.load(r)
    files = [{"path": f["path"], "size": f["size"], "sha256": f["lfs"]["oid"]} for f in listed if f["path"].endswith(".parquet")]
    source = {"repo": REPO, "revision": revision, "files": sorted(files, key=lambda f: f["path"])}
    saved.write_text(json.dumps(source, indent=1))
    return source


def selftest():
    """Six invented requests with known hourly totals."""
    folder = Path(tempfile.mkdtemp())
    con = duckdb.connect()
    con.execute(f"""COPY (SELECT * FROM (VALUES
        (1, 'chat', 'm1', 'u1_0000007', 1, TIMESTAMP '1970-01-01 00:10:00', TIMESTAMP '1970-01-01 00:10:05', 50.0, 9.0),
        (2, 'chat', 'm1', 'u1_0000007', 1, TIMESTAMP '1970-01-01 00:20:00', TIMESTAMP '1970-01-01 00:20:05', 50.0, 8.0),
        (3, 'chat', 'm2', 'u1_0000007', 1, TIMESTAMP '1970-01-01 00:30:00', TIMESTAMP '1970-01-01 00:30:05', 50.0, 7.0),
        (4, 'chat', 'm1', 'u1_0000007', 1, TIMESTAMP '1970-01-01 00:40:00', NULL, 50.0, NULL),
        (5, 'image', 'm3', 'u1_0000007', 1, TIMESTAMP '1970-01-02 01:00:00', TIMESTAMP '1970-01-02 01:00:05', NULL, NULL),
        (6, 'chat', 'm1', 'u2_0000007', 2, TIMESTAMP '1970-01-02 01:00:00', TIMESTAMP '1970-01-02 01:00:05', 60.0, 1.0)
        ) v(invocation_id, function_name, chute_id, user_id, rehash_round, started_at, completed_at, "it", "ot"))
        TO '{folder}/in.parquet' (FORMAT parquet)""")
    info = summarize(folder / "in.parquet", folder / "out.parquet", 2, "2GB", folder)
    got = con.execute(f"SELECT * FROM read_parquet('{folder}/out.parquet') ORDER BY 1, 2, 3").fetchall()
    want = [(1, 7, 0, 4, 3, 3, 1, 150.0, 24.0), (1, 7, 25, 1, 1, 0, 0, 0.0, 0.0), (2, 7, 25, 1, 1, 1, 0, 60.0, 1.0)]
    if got != want or info["rows"] != 6 or info["users"] != 2:
        raise SystemExit(f"SELF-TEST FAILED\n got {got}\nwant {want}\n{info}")
    print("self-test passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    args.out.mkdir(parents=True, exist_ok=True)
    source = file_list(args.out)
    files = source["files"]
    print(f"{REPO} at {source['revision']}: {len(files)} files, {sum(f['size'] for f in files) / 1e9:.1f} GB", flush=True)
    threads = max(1, int(os.environ.get("SLURM_CPUS_PER_TASK", os.cpu_count() or 1)) // args.workers)
    jobs = [(f, source["revision"], args.out, threads, "24GB") for f in files]
    start, total = time.time(), 0
    with get_context("spawn").Pool(args.workers, maxtasksperchild=1) as pool:
        for i, (path, info, skipped) in enumerate(pool.imap_unordered(one, jobs), 1):
            total += info["rows"]
            print(f"[chutes {time.strftime('%H:%M:%SZ', time.gmtime())}] {i}/{len(files)} {Path(path).name}: {info['rows']:,} rows, "
                  f"{info['users']:,} users, days {info['first day']} to {info['last day']}, download {info['download s']}s, "
                  f"summary {info['summary s']}s{' (already done)' if skipped else ''} | {time.time() - start:.0f}s", flush=True)
    con = duckdb.connect()
    print(f"\nrequests in all files: {total:,}\n\nuser-id rounds (coverage only)")
    for row in con.execute(f"""SELECT round, min(hour) // 24, max(hour) // 24, count(DISTINCT usr), count(*)
                               FROM read_parquet('{args.out}/*.parquet') GROUP BY 1 ORDER BY 1""").fetchall():
        print("  round {}: days {} to {}, {:,} users, {:,} user-hours".format(*row))
    print(f"output {sum(p.stat().st_size for p in args.out.glob('*.parquet')) / 1e9:.2f} GB in {args.out}")


if __name__ == "__main__":
    main()
