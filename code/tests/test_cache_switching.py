"""Invented FreeInference-style requests only."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cache_switching as study  # noqa: E402


def write_week(root: Path, week: str, rows: list[tuple]) -> Path:
    path = root / week / "processed" / "requests.parquet"
    path.parent.mkdir(parents=True)
    pd.DataFrame(rows[::-1], columns=study._COLUMNS).to_parquet(path, index=False)
    return path


def test_paired_bootstrap_and_weighting(tmp_path: Path) -> None:
    # Repeated IDs across weeks must still give twenty independent sessions.
    for week, size, cached in [("a", 100, 0), ("b", 300, 150)]:
        rows = []
        for i in range(10):
            rows.extend(
                [
                    (str(i), 1, "a", 0, 10, 10, 0),
                    (str(i), 2, "b", 10, 20, size, cached),
                    (str(i), 3, "b", 21, 30, size, size),
                    (str(i), 4, "a", 31, 40, 50, 50),
                ]
            )
        write_week(tmp_path, week, rows)
    report = study.analyze(tmp_path, ("a", "b"))
    assert report["sessions"] == 20
    assert report["bucket_map"] == {"cell_1": ["b1", "b2", "b3", "b4"]}
    cell = report["primary"]["cell_1"]
    assert cell["valid_draws"] == 1000
    estimates = cell["estimands"]
    assert estimates["diff"] == -0.625
    assert estimates["session_weighted_diff"] == -0.75
    assert estimates["M_obs_0.10"] == pytest.approx(6.625)
    assert estimates["M_cold_0.25"] == 4
    assert report["counterpart"]["cell_1"]["estimands"]["diff"] == -0.5
    assert study.analyze(tmp_path, ("a",))["primary"]["cell_1"] == {"suppressed": True}


def test_boundaries_and_adjacency(tmp_path: Path) -> None:
    rows = []
    for i, gap in enumerate([0, 60000, 300000, 3600000, -1]):
        rows.extend([(str(i), 1, "a", 0, 1, 10, 0), (str(i), 3, "b", gap + 1, gap + 2, 10, 1)])
    for i, bad in enumerate([None, 11, -1]):
        key = f"bad{i}"
        rows.extend(
            [(key, 1, "a", 0, 1, 10, 0), (key, 2, "a", 2, 3, 10, bad), (key, 3, "b", 4, 5, 10, 0)]
        )
    rows.extend([("tie", 1, "a", 0, 0, 10, 0), ("tie", 2, "b", 0, 1, 10, 1)])
    _, pairs = study._week(write_week(tmp_path, "a", rows))
    assert pairs.gap_bucket.tolist() == [0, 1, 2, 3]
    assert pairs.switched.all()


def test_merge_recounts_distinct_sessions() -> None:
    changes = pd.DataFrame(
        {
            "session_id": list(range(20)) * 2 + list(range(10)) * 2,
            "gap_bucket": [0] * 20 + [1] * 20 + [2] * 10 + [3] * 10,
            "switched": True,
        }
    )
    assert study._merge_buckets(changes) == [[0], [1, 2, 3]]
