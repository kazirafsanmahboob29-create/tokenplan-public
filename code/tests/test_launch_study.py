"""Tests for launch_study.py, on invented data only. Rules: docs/launch_prereg.md."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import launch_study as L  # noqa: E402


def market(seed, own_loss=0.3, rival_loss=0.3, trend=0.0, users=12000):
    """One invented launch: a tenth of users adopt and cut the maker's older models and rivals' models by the given shares."""
    r = np.random.default_rng(seed)
    base, own = np.exp(r.normal(2.5, 1.4, users)), r.beta(0.5, 1, users) * (r.random(users) < 0.6)
    adopt, often, parts = r.random(users) < 0.1, r.beta(2, 2, users), []
    for d in range(-14, 21):
        use = base * (r.random(users) < often) * np.where(adopt, np.exp(trend * (d + 14) / 14), 1) * np.exp(r.normal(0, 0.5, users))
        a, b = use * own, use * (1 - own)
        cut_a, cut_b = (np.where(adopt, x, 0) if d >= 0 else np.zeros(users) for x in (own_loss, rival_loss))
        for kind, x in ((L.NEW, a * cut_a + b * cut_b), (L.OWN, a * (1 - cut_a)), (L.RIVAL, b * (1 - cut_b))):
            q = r.poisson(x)
            i = np.flatnonzero(q)
            parts.append(np.stack([i, np.full(len(i), d), np.full(len(i), kind), q[i]]))
    return np.concatenate(parts, axis=1)


def test_hosting_labels_do_not_make_a_new_model():
    assert L.identify("zai-org/GLM-4.7-TEE") == L.identify("zai-org/glm-4.7-fp8") == ("Zhipu", "glm-4.7")
    assert L.identify("zai-org/glm-4.7-flash") == ("Zhipu", "glm-4.7-flash")
    assert L.identify("tngtech/deepseek-r1t-chimera")[0] == "TNG"
    assert L.identify("someone/other")[0] == "someone"


def test_events_need_users_and_a_full_window_and_merge_same_week():
    births = {"a": ("X", 20), "b": ("X", 22), "c": ("X", 30), "d": ("Y", 21), "early": ("Y", 5), "edge": ("Y", 45), "small": ("Z", 25)}
    users = dict.fromkeys(births, 600) | {"small": 10}
    got = L.find_events(births, users, [(1, 60)])
    assert [(e["maker"], e["day"], e["models"]) for e in got] == [("X", 20, ["a", "b"]), ("Y", 21, ["d"]), ("X", 30, ["c"])]


def test_models_are_sorted_relative_to_the_launch():
    births = {"new": ("X", 30), "old": ("X", 3), "rival": ("Y", 16), "young": ("X", 17), "next": ("Y", 40)}
    assert L.kind_of({"maker": "X", "day": 30, "models": ["new"]}, births) == {
        "new": L.NEW, "old": L.OWN, "rival": L.RIVAL, "young": L.RECENT, "next": L.RECENT}


def test_gap_is_recovered():
    for own, rival in ((0.3, 0.3), (0.5, 0.2), (0.1, 0.4)):
        gaps = [L.measure(*market([s, 1], own, rival))["gap"] for s in range(4)]
        assert abs(np.mean(gaps) - (own - rival)) < 0.07


def test_rising_use_among_adopters_does_not_fake_a_gap():
    got = [L.measure(*market([s, 2], trend=0.3)) for s in range(4)]
    assert abs(np.mean([g["gap"] for g in got])) < 0.07
    assert np.mean([g["placebo growth"] for g in got]) > 0.1


def test_too_few_adopters_gives_no_estimate():
    assert L.measure(*market(3, users=600))["gap"] is None


def test_heavy_use_of_the_new_model_does_not_shrink_older_use():
    cube = np.zeros((220, 4, 35), np.int64)
    cube[:, L.OWN], cube[:, L.RIVAL] = 1, 1
    cube[:110, L.NEW, 14:] = 1000
    m = L.match(cube, *L.groups(cube), L.PRE)
    assert np.allclose(L.change(cube, m, L.PRE, L.POST), [L.CAP, 0, 0, 0])


def test_users_with_equal_use_share_a_group():
    cube = np.zeros((300, 4, 35), np.int64)
    cube[:, L.OWN, :3], cube[:, L.RIVAL, 3:7] = 1, [1, 2, 3, 3]
    cube[:, L.RIVAL, 14:] = 1
    cube[:150, L.NEW, 14:] = 1
    m = L.match(cube, *L.groups(cube), L.PRE)
    assert len(set(m["group"])) == 1 and m["group"][0] // 10 % 10 == 2


def test_only_models_that_are_gone_count_as_withdrawn():
    day, model, n = [-5, 15, -5, 15, -5, 15], ["a", "a", "b", "b", "r", "r"], [1000, 0, 1000, 100, 1000, 900]
    kinds = {"a": L.OWN, "b": L.OWN, "r": L.RIVAL}
    assert L.withdrawn(day, model, n, kinds)
    assert not L.withdrawn(day[2:], model[2:], n[2:], kinds)
    assert L.withdrawn([-5, 15, -5], ["b", "b", "r"], [1000, 900, 1000], kinds)


def results(gap, spread=0.05, fake=0.0, k=12, gone=False, rounds=(2, 3)):
    return [{"gap": gap + spread * (-1) ** i, "placebo gap": fake + 0.01 * (-1) ** i, "withdrawn": gone, "maker": "ab"[i % 2],
             "round": rounds[i // 2 % len(rounds)]} for i in range(k)]


def test_verdicts():
    def label(*a, **k):
        return L.verdict(results(*a, **k))["label"]

    assert label(0.2) == "larger cut to its own"
    assert label(-0.2) == "larger cut to rivals"
    assert label(0.0) == "no meaningful difference"
    assert label(0.05, spread=0.3) == "unclear"
    assert label(0.2, fake=0.1) == "not trustworthy"
    assert label(0.2, k=9) == label(0.2, gone=True) == "untestable"


def test_a_direction_must_hold_in_every_round():
    r = results(0.3, spread=0.01, k=22) + [{**x, "round": 4} for x in results(-0.05, spread=0.01, k=2)]
    v = L.verdict(r)
    assert v["low"] > L.MATERIAL and v["label"] == "unclear"


def test_report_hides_growth_when_the_check_fails():
    r = {**L.measure(*market(5)), "day": 20, "round": 2, "maker": "X", "models": ["X/new"], "withdrawn": False}
    r |= {"growth": 0.77, "placebo growth": 0.2}
    assert "0.77" not in L.report([r] * 12, L.verdict([r] * 12))
    r["placebo growth"] = 0.01
    assert "0.77" in L.report([r] * 12, L.verdict([r] * 12))
