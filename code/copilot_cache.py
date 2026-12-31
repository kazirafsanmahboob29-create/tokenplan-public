#!/usr/bin/env python3
"""Third service: cached input after a change of model on GitHub Copilot, where sessions are recorded. Rules: docs/copilot_cache_plan.md.

Data: Azure/AzurePublicDataset, release ghcp-coding-agent-2026 (June 1-7, 2026), CC BY 4.0, Liu et al., arXiv:2608.00101. Prints totals only.
Usage:  python copilot_cache.py selftest | python copilot_cache.py run DIR OUT.csv
"""

import csv
import gzip
import json
import sys
import tarfile
import tempfile
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

GROUPS = ("under 1 min", "1 to 5 min", "5 to 60 min", "over 1 hour")
KINDS = ("stay", "new model", "return")
FADE = (0, 1, 2, 5, 10, 15, 20, 30, 45, 60, 1e9)  # minutes, stays only
DRAWS, SEED, SHOW, SESSIONS = 1000, 20261231, 20, 301026  # sessions as counted in docs/copilot_feasibility.md


def seconds(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def usable(call):
    """(cached, input) if the call succeeded and its counts are valid, else None. A missing cached count stays unknown."""
    t = call.get("tokens") or {}
    cached, size = t.get("cached"), t.get("prompt")
    good = str(call["result"]).lower() == "success" and cached is not None and size and 0 <= cached <= size
    return (cached, size) if good else None


def session(record):
    """Pairs from the last call of each turn to the first call of the next: (group, kind, minutes, cached, input)."""
    out, used, last = [], set(), None
    for turn in record["turns"]:
        calls = [c for c in turn.get("llm_calls") or [] if c.get("timestamp") and c.get("model")]
        if not calls:
            continue
        first, final = min(calls, key=lambda c: c["timestamp"]), max(calls, key=lambda c: c["timestamp"])
        if last:
            a, b = usable(last), usable(first)
            # A timestamp is the END of a call, so its start is that minus its duration.
            gap = seconds(first["timestamp"]) - (first.get("duration_ms") or 0) / 1000 - seconds(last["timestamp"])
            if a and b and gap >= 0 and b[1] >= a[1]:
                kind = 0 if first["model"] == last["model"] else 2 if first["model"] in used else 1
                out.append((int(np.searchsorted((60, 300, 3600), gap, side="right")), kind, gap / 60, *b))
        used |= {c["model"] for c in calls}
        last = final
    return out


def archive(path):
    """One table row per session with a usable pair, plus stays by length of pause."""
    rows, fade, seen = [], np.zeros((len(FADE) - 1, 3)), 0
    with tarfile.open(path, "r:gz") as tar:
        for member in tar:
            if not member.isfile() or ".jsonl" not in member.name:  # other files in the archive describe it
                continue
            raw = tar.extractfile(member)
            for line in gzip.open(raw) if member.name.endswith(".gz") else raw:
                if not line.strip():
                    continue
                seen += 1
                pairs = session(json.loads(line))
                if pairs:
                    t = np.zeros((4, 3, 3))
                    for g, k, minutes, cached, size in pairs:
                        t[g, k] += (cached, size, 1)
                        if k == 0:
                            fade[np.searchsorted(FADE, minutes, side="right") - 1] += (cached, size, 1)
                    rows.append(t)
    return seen, np.array(rows).reshape(-1, 4, 3, 3), fade


def results(table):
    rng, flat = np.random.default_rng(SEED), table.reshape(len(table), -1)
    draws = np.array([rng.poisson(1, len(flat)) @ flat for _ in range(DRAWS)]).reshape(-1, 4, 3, 3)
    point, rows = table.sum(0), []
    for g, name in enumerate(GROUPS):
        for kind, take in (("any switch", [1, 2]), ("switch to a model new to the session", [1]), ("return to an earlier model", [2])):
            s, d = point[g, take].sum(0), draws[:, g, take].sum(1)
            sessions = [int((table[:, g, 0, 2] > 0).sum()), int((table[:, g, take, 2].sum(1) > 0).sum())]
            if min(sessions) < SHOW:
                continue
            gap = d[:, 0] / d[:, 1] - draws[:, g, 0, 0] / draws[:, g, 0, 1]
            stay, switch = point[g, 0, 0] / point[g, 0, 1], s[0] / s[1]
            rows.append([name, kind, *sessions, int(s[2]), stay, switch, switch - stay, *np.nanpercentile(gap, [2.5, 97.5])])
    return rows


def run(folder, out):
    paths = sorted(Path(folder).rglob("*.tar.gz"))
    if len(paths) != 7:
        raise SystemExit(f"expected 7 archives, found {len(paths)}")
    if Path(out).exists():
        raise SystemExit(f"{out} exists: this result was already opened")
    with Pool(min(7, 4)) as pool:
        parts = pool.map(archive, paths, chunksize=1)
    if sum(p[0] for p in parts) != SESSIONS:
        raise SystemExit(f"read {sum(p[0] for p in parts):,} sessions, expected {SESSIONS:,}; nothing was saved")
    rows, fade = results(np.concatenate([p[1] for p in parts])), sum(p[2] for p in parts)
    head = ["pause", "comparison", "sessions_stayed", "sessions_switched", "switches", "share_stayed", "share_switched", "gap", "ci95_low", "ci95_high"]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows([[f"{x:.4f}" if isinstance(x, float) else x for x in r] for r in rows])
    print(f"sessions read: {sum(p[0] for p in parts):,}\n")
    print(f"{'pause':<13}{'comparison':<38}{'sessions':>10}{'switches':>10}{'stay':>8}{'switch':>8}{'gap':>8}   95% interval")
    for r in rows:
        print(f"{r[0]:<13}{r[1]:<38}{r[3]:>10,}{r[4]:>10,}{r[5]:>8.1%}{r[6]:>8.1%}{r[7]:>8.1%}   {r[8]:.1%} to {r[9]:.1%}")
    print("\nSame model kept, share cached by minutes since the last request")
    for i, t in enumerate(fade):
        if t[2] >= 1000:
            print(f"  {FADE[i]:>3} to {'more' if FADE[i + 1] > 1e6 else FADE[i + 1]:<5}{t[0] / t[1]:>7.1%}  {int(t[2]):>9,} pairs")


def selftest():
    def call(end, ms, model, size, cached, result="Success"):
        return {"timestamp": f"2026-06-01T00:{end // 60:02d}:{end % 60:02d}.000Z", "duration_ms": ms, "model": model, "result": result,
                "tokens": {"prompt": size, "completion": 5, "cached": cached}}

    record = {"session_id": "s", "turns": [
        {"llm_calls": [call(1, 500, "A", 90, 0), call(10, 1000, "A", 100, 90)]}, {"llm_calls": [call(70, 5000, "A", 120, 60)]},  # 55 s: under a minute
        {"llm_calls": [call(200, 1000, "B", 130, 13)]}, {"llm_calls": [call(230, 1000, "A", 140, 70)]},  # new model, then a return
        {"llm_calls": [call(300, 1000, "B", 50, 0)]}, {"llm_calls": [call(310, 1000, "C", 60, 0, "Error")]}, {"llm_calls": []}]}
    got = [(g, k, round(m * 60), c, n) for g, k, m, c, n in session(record)]
    if got != [(0, 0, 55, 60, 120), (1, 1, 129, 13, 130), (0, 2, 29, 70, 140)]:
        raise SystemExit(f"SELF-TEST FAILED: {got}")
    with tempfile.TemporaryDirectory() as tmp:
        shard, tar_path = Path(tmp) / "x.jsonl.gz", Path(tmp) / "d.tar.gz"
        shard.write_bytes(gzip.compress((json.dumps(record) + "\n").encode() * 30))
        with tarfile.open(tar_path, "w:gz") as tar:
            tar.add(shard, "day/x.jsonl.gz")
        seen, table, fade = archive(tar_path)
        rows = results(table)
        if seen != 30 or fade[0].tolist() != [1800, 3600, 30] or [r[:5] for r in rows] != [
                ["under 1 min", "any switch", 30, 30, 30], ["under 1 min", "return to an earlier model", 30, 30, 30]] or abs(rows[0][7]) > 1e-12:
            raise SystemExit(f"SELF-TEST FAILED: {seen} {rows}")
    print("self-test passed")


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 4:
        run(*sys.argv[2:])
    else:
        selftest()
