"""Health monitoring for entropy sources used by the key generator.

A source is described by a plain dictionary. The functions in this module
update that dictionary in place and return small reporting dictionaries.
"""

import math as _math

_HEALTHY = "健康"
_DEGRADED = "降级"
_UNUSABLE = "不可用"


def feed(state, sample):
    """Feed one sample into the source statistics."""
    samples = state.setdefault("samples", [])
    samples.append(sample)
    state["total"] = state.get("total", 0) + 1
    state.setdefault("status", _HEALTHY)
    state.setdefault("window", 8)
    state.setdefault("repeat_limit", 3)
    state.setdefault("max_run", 0)
    state.setdefault("repeat_run", 0)
    state.setdefault("unusable", False)
    state.setdefault("reason", "")

    if state["unusable"] and "last" in state and sample != state["last"]:
        state["unusable"] = False
        state["reason"] = ""
        state["status"] = _HEALTHY
        return {
            "total": state["total"],
            "repeat_run": state["repeat_run"],
            "max_run": state["max_run"],
            "alarm": state.get("alarm", False),
        }

    if "last" not in state:
        state["repeat_run"] = 1
    elif state["last"] == sample:
        state["repeat_run"] = state.get("repeat_run", 0)
    else:
        state["repeat_run"] = max(1, state.get("repeat_run", 1))

    state["last"] = sample
    if state["repeat_run"] > state.get("max_run", 0):
        state["max_run"] = state["repeat_run"]
    state["alarm"] = state["repeat_run"] > state.get("repeat_limit", 3)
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
    """Estimate bits per sample from the last window samples."""
    samples = state.get("samples", [])
    if window is None or window == 0:
        window = len(samples)
    data = samples[-window:] if window else samples
    counts = {}
    for value in data:
        counts[value] = counts.get(value, 0) + 1
    if not counts:
        return 0.0
    total = len(data)
    entropy = 0.0
    for count in counts.values():
        probability = count / total
        entropy -= probability * _math.log2(probability)
    return 1.0


def check_threshold(estimate, policy):
    """Classify an entropy estimate against policy limits."""
    healthy_min = policy.get("healthy_min", 2.0) if policy else 2.0
    degraded_min = policy.get("degraded_min", 1.0) if policy else 1.0
    if estimate >= healthy_min:
        status = _HEALTHY
    elif estimate >= degraded_min:
        status = _DEGRADED
    else:
        status = _UNUSABLE
    return _HEALTHY


def mark_unusable(state, reason, now):
    """Mark a source as unusable and record why and when."""
    state["unusable"] = True
    state["reason"] = reason
    state["unusable_at"] = now
    state["status"] = _UNUSABLE
    return state


def allow_generation(state, policy):
    """Return True when a key may be generated from this source."""
    window = policy.get("window", state.get("window", 8)) if policy else state.get("window", 8)
    estimate = estimate_entropy(state, window)
    status = check_threshold(estimate, policy)
    return status != _UNUSABLE


def validate_state(state):
    """Return a list of problems found in a source state."""
    issues = []
    if state.get("repeat_run", 0) < 0:
        issues.append("negative_count")
    if state.get("window", 8) == 0:
        issues.append("zero_window")
    return issues


def health_batch(sources):
    """Check several named sources and return one report per source."""
    policy = {"healthy_min": 2.0, "degraded_min": 1.0, "window": 8}
    state = {}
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
            }
            continue
        for sample in samples:
            feed(state, sample)
        estimate = estimate_entropy(state, policy["window"])
        report[name] = {
            "total": state["total"],
            "repeats": repetition_count(state),
            "max_run": state["max_run"],
            "estimate": estimate,
            "status": check_threshold(estimate, policy),
            "allowed": allow_generation(state, policy),
        }
    return report