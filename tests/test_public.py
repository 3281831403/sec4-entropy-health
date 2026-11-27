import pytest

from ent import (
    check_threshold,
    estimate_entropy,
    feed,
    health_batch,
    repetition_count,
)


def test_feed_updates_statistics():
    state = {}
    first = feed(state, 11)
    second = feed(state, 11)

    assert first["total"] == 1
    assert second["total"] == 2
    assert second["repeat_run"] == 2
    assert state["last"] == 11
    assert state["samples"] == [11, 11]


def test_repetition_count_accumulates():
    state = {}
    for _ in range(4):
        feed(state, 7)

    assert repetition_count(state) == 4


def test_estimate_entropy():
    state = {}
    for value in (1, 2, 3, 4):
        feed(state, value)

    assert estimate_entropy(state, 4) == pytest.approx(2.0)


def test_check_threshold_states():
    policy = {"healthy_min": 2.0, "degraded_min": 1.0}

    assert check_threshold(2.5, policy) == "健康"
    assert check_threshold(1.5, policy) == "降级"
    assert check_threshold(0.5, policy) == "不可用"


def test_health_batch_sources_independent():
    report = health_batch({"left": [3, 3, 3, 3], "right": [1, 2, 3, 4]})

    assert report["left"]["total"] == 4
    assert report["right"]["total"] == 4
    assert report["left"]["repeats"] == 4
    assert report["right"]["repeats"] == 1
    assert report["left"]["status"] == "不可用"
    assert report["right"]["status"] == "健康"