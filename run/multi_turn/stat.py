import json
import argparse
from collections import Counter, defaultdict


def _is_repo(problem, dataset):
    if dataset != "auto":
        return dataset == "repo"
    tag = str(problem.get("dataset", "")).lower()
    if tag in ("comp", "codeflowbench-comp") or "problem-url" in problem:
        return False
    return (
        tag in ("repo", "codeflowbench-repo")
        or "domain" in problem
        or "source_file" in problem
        or str(problem.get("problem-id", "")).count("__") >= 2
    )


def _depth_metadata(subproblems, total_depth, turns, repo):
    """Index each level's final member and flag questionable source labels."""
    last_turn = {}
    warnings = set()
    if len(subproblems) < turns:
        warnings.add("truncated-trace")
    levels = {}
    previous = -1
    for index, subproblem in enumerate(subproblems):
        raw = subproblem.get("depth")
        if type(raw) is not int or not 0 <= raw < total_depth:
            warnings.add("invalid-label")
            continue
        # Repo counts up from leaves, while Comp counts down toward the root.
        level = raw if repo else total_depth - 1 - raw
        if level < previous:
            warnings.add("nonmonotone-levels")
        previous = level
        last_turn[level] = index
        for name in subproblem.get("dependencies") or []:
            if name in levels and levels[name] >= level:
                warnings.add("dependency-level-conflict")
        if "name" in subproblem:
            levels[subproblem["name"]] = level
    if len(last_turn) < total_depth:
        warnings.add("missing-level")
    return last_turn, sorted(warnings)


def score_problem(problem, dataset="auto"):
    """Score a fail-stop trace using the depth labels in the harness output."""
    if dataset not in ("auto", "comp", "repo"):
        raise ValueError(f"Unknown dataset: {dataset}")
    total_depth = problem["overall-depth"]
    turns = problem["overall-turns"]
    subproblems = problem.get("subproblems") or []
    if total_depth < 1 or turns < 1 or len(subproblems) > turns:
        raise ValueError(f"Inconsistent counts for {problem['problem-id']}")

    passed = 0
    for subproblem in subproblems:
        results = subproblem.get("harness_result")
        if not isinstance(results, list) or not results or any(x != 1 for x in results):
            break
        passed += 1

    last_turn, warnings = _depth_metadata(
        subproblems, total_depth, turns, _is_repo(problem, dataset)
    )
    solved = passed == turns
    if solved:
        # Some released rows omit a depth label (e.g. System__core__chunked_or_all).
        # Completing the entire problem still earns its declared depth.
        depth = total_depth
    elif "invalid-label" in warnings:
        # The missing label may belong to the earliest unfinished level.
        depth = 0
    else:
        # Count consecutive complete levels only. Members of a level can
        # appear in different parts of the same topological ordering.
        depth = 0
        while depth < total_depth and last_turn.get(depth, turns) < passed:
            depth += 1
        # A truncated trace cannot establish completion of the final level.
        depth = min(depth, total_depth - 1)

    detail = {
        "problem-id": problem["problem-id"],
        "all-pass": int(solved),
        "pass-depth": depth,
        "wrong-turn": None if solved else passed + 1,
        "overall-depth": total_depth,
        "overall-turns": turns,
    }
    if warnings:
        detail["depth-warnings"] = warnings
    return detail


def main(input_path, output_path, dataset="auto"):
    with open(input_path, encoding="utf-8") as f:
        data = json.load(f)
    if not data:
        raise ValueError("No problems to score")
    output_data = []
    pass_count = defaultdict(int)  # Store all-pass counts by "overall-turns"
    depth_count = defaultdict(int)  # Store pass-depth counts by "overall-depth"
    pass_depth_count = defaultdict(int)  # Store all-pass counts by turn/depth ratio

    for problem in data:
        over_depth = problem["overall-depth"]
        over_turn = problem["overall-turns"]
        detail = score_problem(problem, dataset)
        output_data.append(detail)
        all_pass = detail["all-pass"]
        right_depth = detail["pass-depth"]

        pass_count[f"turn-{over_turn}_pass1"] += all_pass
        pass_count[f"turn-{over_turn}_number"] += 1
        pass_depth_count[f"turn/depth-{over_turn / over_depth:.2f}_pass1"] += all_pass
        pass_depth_count[f"turn/depth-{over_turn / over_depth:.2f}_number"] += 1
        depth_count[f"depth-{over_depth}_pass-depth"] += right_depth
        depth_count[f"depth-{over_depth}_number"] += 1

    depth_count = {
        key.replace("_pass-depth", ""): {
            "pass-depth": depth_count[key] / depth_count.get(key.replace("_pass-depth", "_number"), 1),
            "number": depth_count.get(key.replace("_pass-depth", "_number"), 1)
        }
        for key in depth_count if "_pass-depth" in key
    }

    pass_count = {
        key.replace("_pass1", ""): {
            "pass1": pass_count[key] / pass_count.get(key.replace("_pass1", "_number"), 1),
            "number": pass_count.get(key.replace("_pass1", "_number"), 1)
        }
        for key in pass_count if "_pass1" in key
    }

    pass_depth_count = {
        key.replace("_pass1", ""): {
            "pass1": pass_depth_count[key] / pass_depth_count.get(key.replace("_pass1", "_number"), 1),
            "number": pass_depth_count.get(key.replace("_pass1", "_number"), 1)
        }
        for key in pass_depth_count if "_pass1" in key
    }

    i = len(output_data)
    all_pass1_total = sum(o["all-pass"] for o in output_data)
    all_depth_total = sum(o["pass-depth"] for o in output_data)

    all_pass1 = all_pass1_total / i
    all_depth = all_depth_total / i

    warnings = Counter(w for o in output_data for w in o.get("depth-warnings", []))
    summary = {
        "overall": {
            "all_pass1": round(all_pass1, 8),
            "all_depth": round(all_depth, 8),
            "all_number": i
        },
        "turn": {**pass_count},
        "depth": {**depth_count},
        "turn/depth": {**pass_depth_count},
        "depth_warnings": {
            "problem_count": sum("depth-warnings" in o for o in output_data),
            "counts": dict(warnings),
        },
    }

    with open(output_path, "w") as f:
        json.dump({"summary": summary, "detail": output_data}, f, indent=4)

    print(f"Results saved to {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Summarize harness results.")
    parser.add_argument('--input', type=str, required=True, help="Path to input JSON file")
    parser.add_argument('--output', type=str, required=True, help="Path to output JSON file")
    parser.add_argument('--dataset', choices=("auto", "comp", "repo"), default="auto",
                        help="Depth convention. Auto detects Repo per problem and otherwise uses Comp.")
    args = parser.parse_args()

    main(args.input, args.output, args.dataset)
