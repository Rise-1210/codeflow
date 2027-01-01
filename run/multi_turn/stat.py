import argparse
import json
import sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.metrics import summarize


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

    last_turn, warnings = _depth_metadata(
        subproblems, total_depth, turns, _is_repo(problem, dataset)
    )

    def completed_depth(passed):
        if passed == turns:
            return total_depth
        if "invalid-label" in warnings:
            return 0
        depth = 0
        while depth < total_depth and last_turn.get(depth, turns) < passed:
            depth += 1
        return min(depth, total_depth - 1)

    # Missing inference output remains a failure. Only explicit test-data
    # gaps allow more than one possible prefix length.
    gaps = []
    first_failure = len(subproblems)
    for index, subproblem in enumerate(subproblems):
        if subproblem.get("harness_status") == ["unscorable"]:
            gaps.append(index + 1)
            continue
        results = subproblem.get("harness_result")
        if not isinstance(results, list) or not results or any(x != 1 for x in results):
            first_failure = min(first_failure, index)
    passed = min(gaps[0] - 1, first_failure) if gaps else first_failure
    solved = None if gaps and first_failure == turns else int(first_failure == turns)
    wrong_turn = first_failure + 1 if first_failure == passed < turns else None

    detail = {
        "problem-id": problem["problem-id"],
        "all-pass": solved,
        "pass-depth": completed_depth(passed),
        "wrong-turn": wrong_turn,
        "overall-depth": total_depth,
        "overall-turns": turns,
    }
    if gaps:
        detail["unscorable-turns"] = gaps
        detail["pass-depth-upper"] = completed_depth(first_failure)
    if warnings:
        detail["depth-warnings"] = warnings
    return detail


def main(input_path, output_path, dataset="auto"):
    with open(input_path, encoding="utf-8") as f:
        data = json.load(f)
    if not data:
        raise ValueError("No problems to score")
    output_data = [score_problem(problem, dataset) for problem in data]
    summary = summarize(output_data, multi=True)
    warnings = Counter(w for o in output_data for w in o.get("depth-warnings", []))
    summary["depth_warnings"] = {
        "problem_count": sum("depth-warnings" in o for o in output_data),
        "counts": dict(warnings),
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
