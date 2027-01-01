"""Aggregate over every problem, reporting bounds when a test is unavailable."""
from collections import defaultdict


def _rates(rows, multi, overall=False):
    size = len(rows)
    passed = sum(row["all-pass"] == 1 for row in rows)
    unknown = sum(row["all-pass"] is None for row in rows)
    count_key = "all_number" if overall else "number"
    pass_key = "all_pass1" if overall else "pass1"
    depth_key = "all_depth" if overall else "pass-depth"
    result = {count_key: size}

    def mean(total):
        return round(total / size, 8) if overall and multi else total / size

    result[pass_key] = mean(passed)
    if multi:
        result[depth_key] = mean(sum(r["pass-depth"] for r in rows))
    gaps = sum(bool(r.get("unscorable-turns")) for r in rows)
    if gaps:
        # Keep the denominator fixed. A missing test supplies no evidence of
        # either success or failure, even when subsequent tests have passed.
        result["with_unscorable_turns"] = gaps
        result["unresolved"] = unknown
        result[pass_key + "_upper"] = mean(passed + unknown)
        if multi:
            result[depth_key + "_upper"] = mean(sum(
                r.get("pass-depth-upper", r["pass-depth"]) for r in rows
            ))
    return result


def summarize(rows, multi):
    groups = {name: defaultdict(list) for name in ("turn", "depth", "turn/depth")}
    for row in rows:
        t, d = row["overall-turns"], row["overall-depth"]
        groups["turn"][f"turn-{t}"].append(row)
        groups["depth"][f"depth-{d}"].append(row)
        groups["turn/depth"][f"turn/depth-{t / d:.2f}"].append(row)
    summary = {"overall": _rates(rows, multi, overall=True)}
    for name, buckets in groups.items():
        summary[name] = {}
        for key, group in buckets.items():
            stats = _rates(group, multi)
            if multi:
                metric = "pass1" if name == "depth" else "pass-depth"
                stats.pop(metric)
                stats.pop(metric + "_upper", None)
            summary[name][key] = stats
    if summary["overall"].get("with_unscorable_turns"):
        summary["coverage_note"] = (
            "All problems are included. Metrics with an _upper field give the "
            "confirmed lower bound and possible upper bound. An unresolved "
            "all-pass is null, not a failed submission."
        )
    return summary
