"""Health monitoring for entropy sources used by the key generator.

A source is described by a plain dictionary. The functions in this module
update that dictionary in place and return small reporting dictionaries.

State machine
-------------
- 健康 (healthy): entropy estimates meet the healthy policy limit and no
  repetition alarm is active.
- 降级 (degraded): the entropy estimate is below ``healthy_min`` but still at
  or above ``degraded_min``. Key generation is blocked until the source
  recovers and fresh samples have been re-accumulated.
- 不可用 (unusable): the entropy estimate is below ``degraded_min`` or a
  repetition limit was exceeded. The condition is sticky: it persists across
  further :func:`feed` calls until an operator explicitly resets the source,
  after which statistics are re-accumulated from scratch.
"""

import math as _math

_HEALTHY = "健康"
_DEGRADED = "降级"
_UNUSABLE = "不可用"

_DEFAULT_WINDOW = 8
_DEFAULT_REPEAT_LIMIT = 3


def _ensure_defaults(state):
    """Populate the bookkeeping fields a fresh source state relies on."""
    state.setdefault("status", _HEALTHY)
    state.setdefault("window", _DEFAULT_WINDOW)
    state.setdefault("repeat_limit", _DEFAULT_REPEAT_LIMIT)
    state.setdefault("max_run", 0)
    state.setdefault("repeat_run", 0)
    state.setdefault("unusable", False)
    state.setdefault("reason", "")
    state.setdefault("alarm", False)
    state.setdefault("samples", [])


def feed(state, sample):
    """Feed one sample into the source statistics.

    Consecutive identical samples extend the repetition run. A run longer
    than the source's ``repeat_limit`` raises a sticky alarm and marks the
    source unusable. A different sample breaks the run and clears the
    instantaneous alarm; an unusable source stays unusable until it is
    explicitly reset, so statistics cannot silently self-heal.
    """
    _ensure_defaults(state)

    samples = state["samples"]
    samples.append(sample)
    state["total"] = state.get("total", 0) + 1

    if "last" not in state:
        state["repeat_run"] = 1
    elif state["last"] == sample:
        state["repeat_run"] = state["repeat_run"] + 1
    else:
        state["repeat_run"] = 1
    state["last"] = sample

    if state["repeat_run"] > state["max_run"]:
        state["max_run"] = state["repeat_run"]

    if state["repeat_run"] > state["repeat_limit"]:
        # Repetition test failure: sticky until an explicit reset.
        state["alarm"] = True
        state["unusable"] = True
        if not state.get("reason"):
            state["reason"] = "repetition_limit"
        state["status"] = _UNUSABLE
    elif not state["unusable"]:
        state["alarm"] = False

    return {
        "total": state["total"],
        "repeat_run": state["repeat_run"],
        "max_run": state["max_run"],
        "alarm": state["alarm"],
    }


def repetition_count(state):
    """Return the length of the current run of identical samples."""
    return int(state.get("repeat_run", 0))


def estimate_entropy(state, window):
    """Estimate bits per sample from the last window samples.

    The estimate is the Shannon entropy (base 2) of the empirical symbol
    frequencies, which doubles as the required frequency test. A window of
    ``None`` or zero means "every sample collected so far".
    """
    samples = state.get("samples", [])
    if window is None or window == 0:
        window = len(samples)
    data = samples[-window:] if window else samples
    if not data:
        return 0.0

    counts = {}
    for value in data:
        counts[value] = counts.get(value, 0) + 1

    total = len(data)
    entropy = 0.0
    for count in counts.values():
        probability = count / total
        entropy -= probability * _math.log2(probability)
    return entropy


def check_threshold(estimate, policy):
    """Classify an entropy estimate against policy limits."""
    healthy_min = policy.get("healthy_min", 2.0) if policy else 2.0
    degraded_min = policy.get("degraded_min", 1.0) if policy else 1.0
    if estimate >= healthy_min:
        return _HEALTHY
    if estimate >= degraded_min:
        return _DEGRADED
    return _UNUSABLE


def mark_unusable(state, reason, now):
    """Mark a source as unusable and record why and when."""
    _ensure_defaults(state)
    state["unusable"] = True
    state["alarm"] = True
    state["reason"] = reason
    state["unusable_at"] = now
    state["status"] = _UNUSABLE
    return state


def allow_generation(state, policy):
    """Return True when a key may be generated from this source.

    Generation is admitted only from a healthy source. Unusable sources
    (repetition alarm, explicit marking, or entropy below the degraded
    limit) are always rejected, and degraded sources are blocked as well
    until they recover and fresh statistics have been accumulated.
    """
    _ensure_defaults(state)

    if state.get("unusable", False) or state.get("alarm", False):
        return False

    window = (
        policy.get("window", state.get("window", _DEFAULT_WINDOW))
        if policy
        else state.get("window", _DEFAULT_WINDOW)
    )
    estimate = estimate_entropy(state, window)
    status = check_threshold(estimate, policy)
    if status == _UNUSABLE:
        state["unusable"] = True
        state["status"] = _UNUSABLE
        if not state.get("reason"):
            state["reason"] = "entropy_below_degraded_min"
        return False
    if status == _DEGRADED:
        state["status"] = _DEGRADED
        return False

    state["status"] = _HEALTHY
    return True


def validate_state(state):
    """Return a list of problems found in a source state."""
    issues = []
    if state.get("repeat_run", 0) < 0:
        issues.append("negative_count")
    if state.get("window", _DEFAULT_WINDOW) == 0:
        issues.append("zero_window")
    if state.get("repeat_limit", _DEFAULT_REPEAT_LIMIT) <= 0:
        issues.append("invalid_repeat_limit")
    if state.get("alarm", False) and not state.get("unusable", False):
        issues.append("alarm_without_unusable")
    return issues


def health_batch(sources):
    """Check several named sources and return one report per source.

    Each source gets its own independent state so statistics never leak
    between sources.
    """
    policy = {"healthy_min": 2.0, "degraded_min": 1.0, "window": 8}
    report = {}
    for name, samples in sources.items():
        if not samples:
            report[name] = {
                "total": 0,
                "repeats": 0,
                "max_run": 0,
                "estimate": 0.0,
                "status": _UNUSABLE,
                "allowed": False,
                "alarm": False,
            }
            continue

        state = {}
        for sample in samples:
            feed(state, sample)
        estimate = estimate_entropy(state, policy["window"])
        status = check_threshold(estimate, policy)
        report[name] = {
            "total": state["total"],
            "repeats": repetition_count(state),
            "max_run": state["max_run"],
            "estimate": estimate,
            "status": status,
            "allowed": allow_generation(state, policy),
            "alarm": state["alarm"],
        }
    return report
