"""Cache shares after requested model changes (S3 and S3-R).

Python 3.11+, numpy, pandas >= 2 and pyarrow. Run
    python cache_switching.py /path/to/release
using the processed requests.parquet files from Harvard MaDSys, FreeInference
agentic trace (CC BY 4.0), https://huggingface.co/datasets/harvardMadsys/freeinference_agentic_trace
revision 8e19f778bea4574b727df4f3b6f3faf598fa3dd4.
Paper https://opendata.agentic-system.org/pdf/paper/from-requests-to-sessions.pdf

b1 through b4 start at idle gaps of 0, 60, 300 and 3600 seconds. Primary
pairs require nondecreasing input. The counterpart drops that condition.
Only later-call input enters the ratios. M_obs prices cache reads at rho
and all residual input at full rate. M_cold prices the change arm entirely
at full rate. Output and reasoning are excluded. These are descriptive
associations and tariff scenarios, with no causal or billing interpretation.

The original bootstrap sorted by randomly salted session identifiers.
Public IDs give a reproducible order but finite-draw intervals can differ.
"""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

_VALIDATION_WEEKS = (
    "2026-05-24_2026-05-30",
    "2026-05-31_2026-06-06",
    "2026-06-14_2026-06-20",
    "2026-06-21_2026-06-27",
    "2026-06-28_2026-07-04",
    "2026-07-19_2026-07-25",
)
_REPLICATION_WEEKS = (
    "2026-05-17_2026-05-23",
    "2026-07-05_2026-07-11",
    "2026-07-12_2026-07-18",
    "2026-07-26_2026-08-01",
    "2026-08-02_2026-08-08",
    "2026-08-09_2026-08-15",
    "2026-08-16_2026-08-22",
    "2026-08-23_2026-08-29",
    "2026-08-30_2026-09-05",
)
_COUNTERS = ["cached_read", "input_total"]
_ARMS = ("change", "stay")
_MIN_SESSIONS = 20
_SEED = 20261206
_DRAWS = 1000
_MIN_VALID_DRAWS = 900
_RHO = (0.10, 0.25)

_COLUMNS = [
    "session_id",
    "step",
    "model",
    "start_ms",
    "end_ms",
    "prompt_tokens",
    "cache_read_tokens",
]


def _week(path: Path) -> tuple[int, pd.DataFrame]:
    """Form adjacent pairs before filtering, with step order local to each session."""
    rows = pd.read_parquet(path, columns=_COLUMNS, engine="pyarrow", dtype_backend="numpy_nullable")
    keys = ["session_id", "step"]
    if rows[keys].isna().any().any() or rows.duplicated(keys).any():
        raise ValueError("Missing or duplicate session/step")
    rows = rows.sort_values(keys, ignore_index=True).rename(
        columns={"prompt_tokens": "input_total", "cache_read_tokens": "cached_read"}
    )
    rows["model"] = rows["model"].astype("string")
    rows["usable"] = rows.cached_read.ge(0) & rows.cached_read.le(rows.input_total)
    prev = rows.groupby("session_id", sort=False)[
        ["model", "start_ms", "end_ms", "input_total", "usable"]
    ].shift()
    gap = rows.start_ms - prev.end_ms
    rows["switched"] = rows.model.ne(prev.model)
    keep = (
        rows.switched.notna()
        & rows.usable
        & prev.usable
        & rows.input_total.gt(0)
        & rows.start_ms.ne(prev.start_ms)
        & gap.ge(0)
    ).fillna(False)
    pairs = rows.loc[keep, ["session_id", "switched", *_COUNTERS]].copy()
    pairs["continuation"] = rows.input_total[keep].ge(prev.input_total[keep])
    pairs["gap_bucket"] = np.searchsorted(
        [60000, 300000, 3600000], gap[keep].to_numpy(dtype=np.int64), side="right"
    )
    return rows.session_id.nunique(), pairs


def _merge_buckets(primary: pd.DataFrame) -> list[list[int]]:
    buckets = [[0], [1], [2], [3]]
    changes = primary.loc[primary["switched"]]
    while len(buckets) > 1:
        for index, members in enumerate(buckets):
            sessions = changes.loc[changes["gap_bucket"].isin(members), "session_id"].nunique()
            if sessions < _MIN_SESSIONS:
                right = index < (len(buckets) - 1) / 2
                left_index = index if right else index - 1
                buckets[left_index : left_index + 2] = [
                    buckets[left_index] + buckets[left_index + 1]
                ]
                break
        else:
            break
    return buckets


def _bootstrap_weights(rng: np.random.Generator, frame_size: int) -> np.ndarray:
    weights = np.zeros((_DRAWS, frame_size), dtype=np.int64)
    if frame_size:
        for draw in weights:
            sample = rng.integers(0, frame_size, size=frame_size)
            draw[:] = np.bincount(sample, minlength=frame_size)
    return weights


def _measures(shares: np.ndarray, session_shares: np.ndarray) -> dict[str, np.ndarray]:
    change, stay = shares.T
    session_change, session_stay = session_shares.T
    measures = {
        "s_change": change,
        "s_stay": stay,
        "diff": change - stay,
        "session_weighted_s_change": session_change,
        "session_weighted_s_stay": session_stay,
        "session_weighted_diff": session_change - session_stay,
    }
    for rho in _RHO:
        stay_rate = (1 - stay) + stay * rho
        measures[f"M_obs_{rho:.2f}"] = ((1 - change) + change * rho) / stay_rate
        measures[f"M_cold_{rho:.2f}"] = 1 / stay_rate
    return measures


def _ratios(numerators: np.ndarray, denominators: np.ndarray) -> np.ndarray:
    return np.divide(
        numerators,
        denominators,
        out=np.full(denominators.shape, np.nan),
        where=denominators > 0,
    )


def _cell(pairs: pd.DataFrame, weights: np.ndarray) -> dict[str, Any]:
    totals = np.zeros((weights.shape[1], 2, 3), dtype=np.int64)
    by_session = pairs.groupby(["session_id", "switched"], sort=False)
    sums = by_session[_COUNTERS].sum()
    sizes = by_session.size()
    session_ids = sums.index.get_level_values("session_id").to_numpy(dtype=np.intp)
    arms = (~sums.index.get_level_values("switched").to_numpy(dtype=bool)).astype(np.intp)
    totals[session_ids, arms, :2] = sums.to_numpy(dtype=np.int64)
    totals[session_ids, arms, 2] = sizes.to_numpy(dtype=np.int64)
    cached, inputs, counts = totals.transpose(2, 0, 1)
    sessions = (counts > 0).sum(axis=0)
    input_totals = inputs.sum(axis=0)
    stats = {
        arm: {
            "sessions": int(sessions[index]),
            "pairs": int(counts[:, index].sum()),
            "cached_read": int(cached[:, index].sum()),
            "input_total": int(input_totals[index]),
        }
        for index, arm in enumerate(_ARMS)
    }

    positive_input = inputs > 0
    session_ratios = np.nan_to_num(_ratios(cached, inputs), nan=0.0)
    point = _measures(
        _ratios(cached.sum(axis=0), input_totals)[None, :],
        _ratios(session_ratios.sum(axis=0), positive_input.sum(axis=0))[None, :],
    )
    draw_inputs = weights @ inputs
    valid = (draw_inputs > 0).all(axis=1) & ((weights @ counts) > 0).all(axis=1)
    valid_draws = int(valid.sum())
    intervals = dict.fromkeys(point)
    if valid_draws >= _MIN_VALID_DRAWS:
        draws = weights[valid]
        draw_measures = _measures(
            _ratios(draws @ cached, draw_inputs[valid]),
            _ratios(draws @ session_ratios, draws @ positive_input),
        )
        intervals = {
            name: np.quantile(values, (0.025, 0.975)).tolist()
            for name, values in draw_measures.items()
        }
    return {
        "supported": bool(((sessions >= _MIN_SESSIONS) & (input_totals > 0)).all()),
        "arms": stats,
        "estimands": {
            name: float(value[0]) if np.isfinite(value[0]) else None
            for name, value in point.items()
        },
        "intervals": intervals,
        "valid_draws": valid_draws,
    }


def _session_band(count: int) -> str:
    for limit, band in ((50, "20-49"), (100, "50-99"), (500, "100-499")):
        if count < limit:
            return band
    return "500+"


def _replication_verdict(primary: dict[str, Any]) -> str:
    supported = [cell for cell in primary.values() if cell["supported"]]
    if not supported:
        return "untestable"
    if any(cell["estimands"]["diff"] >= 0 for cell in supported):
        return "does not replicate"
    intervals = [cell["intervals"]["diff"] for cell in supported]
    below_zero = [interval is not None and interval[1] < 0 for interval in intervals]
    if all(below_zero):
        return "replicates"
    if any(below_zero):
        return "partly replicates"
    # Plan amendment A6: negative point estimates without a qualifying interval are inconclusive.
    return "inconclusive"


def _public_cell(cell: dict[str, Any]) -> dict[str, Any]:
    if not cell["supported"]:
        return {"suppressed": True}
    return {
        "estimands": cell["estimands"],
        "intervals": cell["intervals"],
        "valid_draws": cell["valid_draws"],
        "session_count_bands": {arm: _session_band(cell["arms"][arm]["sessions"]) for arm in _ARMS},
    }


def analyze(release: Path, weeks: tuple[str, ...]) -> dict[str, Any]:
    """Compute both tables with shared draws from all timing-eligible sessions."""
    sessions = 0
    frames = []
    frame_size = 0
    for week in sorted(weeks):
        count, pairs = _week(release / week / "processed" / "requests.parquet")
        sessions += count
        codes, unique = pd.factorize(pairs.session_id, sort=True)
        pairs["session_id"] = codes + frame_size
        frame_size += len(unique)
        frames.append(pairs)
    counterpart = pd.concat(frames, ignore_index=True)
    primary = counterpart.loc[counterpart.continuation]
    seed = np.random.SeedSequence(_SEED).spawn(3)[0]
    weights = _bootstrap_weights(np.random.default_rng(seed), frame_size)
    bucket_map = {}
    primary_cells = {}
    counterpart_cells = {}
    sign_check: dict[str, list[str]] = {"eligible": [], "counts_against_h7": [], "unsupported": []}
    for index, members in enumerate(_merge_buckets(primary), start=1):
        key = f"cell_{index}"
        bucket_map[key] = [f"b{member + 1}" for member in members]
        cell = _cell(primary.loc[primary["gap_bucket"].isin(members)], weights)
        if cell["supported"]:
            sign_check["eligible"].append(key)
            cell["counts_against_h7"] = cell["estimands"]["diff"] >= 0
            if cell["counts_against_h7"]:
                sign_check["counts_against_h7"].append(key)
        else:
            sign_check["unsupported"].append(key)
        primary_cells[key] = cell
        counterpart_cells[key] = _cell(
            counterpart.loc[counterpart["gap_bucket"].isin(members)], weights
        )

    report = {
        "sessions": sessions,
        "bucket_map": bucket_map,
        "primary": {k: _public_cell(v) for k, v in primary_cells.items()},
        "counterpart": {k: _public_cell(v) for k, v in counterpart_cells.items()},
        "h7_sign_check": sign_check,
    }
    if weeks == _REPLICATION_WEEKS:
        report["r1_verdict"] = _replication_verdict(primary_cells)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="FreeInference release directory")
    args = parser.parse_args()
    print(
        json.dumps(
            {
                "S3": analyze(args.release, _VALIDATION_WEEKS),
                "S3-R": analyze(args.release, _REPLICATION_WEEKS),
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
