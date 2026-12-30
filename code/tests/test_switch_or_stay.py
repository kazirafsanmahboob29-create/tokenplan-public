"""Tests for switch_or_stay.py. All prices are invented."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import switch_or_stay as S  # noqa: E402

A, B = S.Price(3, 0.3, 15), S.Price(1, 0.1, 5)


def test_one_request_by_hand():
    task = S.Task(context=1_000_000, new=100_000, output=10_000, reasoning=1_000)
    # 900k cached at 0.30, 100k + 100k at 3, 10k output and 1k reasoning at 15
    assert S.costs(task, A, 1, 0.9)[0] == pytest.approx(0.27 + 0.6 + 0.15 + 0.015)


def test_the_conversation_grows():
    c = S.costs(S.Task(1000, 100, 50), S.Price(1, 1, 0), 3, 0.5, 0.5)
    assert [round(x * 1e6) for x in c] == [1100, 1250, 1400]


def test_break_even_matches_the_totals():
    task = S.Task(80_000, 1500, 500)
    n = S.break_even(task, A, B, 0.1)
    assert n > 1
    for calls, cheaper in ((n - 1, False), (n, True)):
        assert (sum(S.costs(task, B, calls, 0.1)) <= sum(S.costs(task, A, calls, S.STAYING))) is cheaper


def test_same_prices_never_pay_off_and_keeping_more_never_hurts():
    task = S.Task(50_000, 500, 500)
    assert S.break_even(task, A, A, 0.1) is None
    assert S.break_even(task, A, B, 0.71) <= S.break_even(task, A, B, 0.1)


def test_advice():
    task = S.Task(80_000, 1500, 500)
    low, high = S.break_even(task, A, B, S.KEPT_LOW), S.break_even(task, A, B, S.KEPT_HIGH)
    assert high < low
    assert S.advise(task, A, B, low + 1)["advice"] == "switch"
    assert S.advise(task, A, B, low - 1)["advice"] == "depends"
    assert S.advise(task, B, A, 10)["advice"] == "stay"


def test_bad_input_is_refused():
    with pytest.raises(ValueError):
        S.Price(-1, 0, 0)
    with pytest.raises(ValueError):
        S.Task(-1, 0, 0)
    with pytest.raises(ValueError):
        S.costs(S.Task(1, 1, 1), A, 1, 1.5)
