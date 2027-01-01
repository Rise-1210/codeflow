"""Normalize tests in source order without removing problems."""
import ast
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .comp_cases import argument_key, normalize_call

VERSIONS = {"comp": "full-v1", "repo": "reviewed-v1"}
# The submitted task is a helper, not the end-to-end problem on these rows.
# Guard by both ID and name so a future corrected decomposition can be used.
INCOMPLETE_TARGETS = {("1841C", "evaluate"), ("2043B", "fact")}


def public_tolerance(problem):
    """Only enable the explicit, uniform numeric rule in the five reviewed tasks."""
    powers = {"1730B": 6, "1841F": 9, "1874D": 9, "1886B": 6, "2023D": 6}
    digits = powers.get(problem["problem-id"])
    if not digits:
        return None
    output = problem.get("output", "").lower().replace("−", "-")
    if ("10^{-" + str(digits) + "}") not in output or "error" not in output:
        raise ValueError("Changed tolerance specification for " + problem["problem-id"])
    return "1e-" + str(digits)


def _intermediate(case):
    raw = case["input"]
    if not isinstance(raw, str) or not isinstance(case["output"], str):
        raise ValueError("invalid I/O fields")
    stdin = case.get("stdin", "")
    if raw.lstrip().startswith("["):
        # The recorder stored lines read by a zero-argument routine as a
        # list with literal LF inside quoted strings. A list argument would
        # instead be inside a tuple, e.g. ([1, 2],).
        if "stdin" in case:
            raise ValueError("ambiguous stdin record")
        lines = ast.literal_eval(raw.replace("\r", "\\r").replace("\n", "\\n"))
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            raise ValueError("expected captured lines")
        stdin, raw = "".join(lines), "()"
    if not isinstance(stdin, str):
        raise ValueError("invalid stdin")
    return {"input": argument_key(raw), "stdin": stdin, "output": case["output"]}


def public_cases(problem):
    """Final tests are full public I/O pairs, never per-call trace entries."""
    samples = problem.get("sample-test") or {}
    inputs, outputs = samples.get("input"), samples.get("output")
    if (not isinstance(inputs, list) or not isinstance(outputs, list)
            or not inputs or len(inputs) != len(outputs)):
        raise ValueError("missing or unpaired public samples")
    answer = {}
    for stdin, expected in zip(inputs, outputs):
        if not isinstance(stdin, str) or not isinstance(expected, str) or not expected.strip():
            raise ValueError("missing public I/O")
        if answer.setdefault(stdin, expected) != expected:
            raise ValueError("conflicting public samples")
    return [{"input": x, "output": y} for x, y in zip(inputs, outputs)]


def prepare_comp(problem):
    """Record data issues without excluding the problem or its other turns."""
    pid = problem["problem-id"]
    tasks = problem["subproblems"]
    if not tasks or len(tasks) != problem["overall-turns"] or "domain" in problem:
        raise ValueError(f"{pid}: invalid Comp row or wrong dataset")
    issues = []
    final = tasks[-1]
    steps = []
    fixed = 0
    count_stdin = 0
    for index, task in enumerate(tasks):
        name = task["name"]
        errors = set()
        try:
            normalize_call(task["name"], "()")
        except ValueError:
            errors.add("invalid-target")
        if index == len(tasks) - 1:
            try:
                samples = public_cases(problem)
            except ValueError:
                samples = []
                errors.add("invalid-public-samples")
            steps.append(dict(task, test_code=samples))
        else:
            records = task.get("test_code") or []
            normalized = []
            seen = {}
            if not records:
                errors.add("empty")
            for case in records:
                try:
                    entry = _intermediate(case)
                except (ValueError, TypeError, SyntaxError, KeyError, RecursionError):
                    errors.add("invalid-input")
                    continue
                key = entry["input"], entry["stdin"]
                if seen.setdefault(key, entry["output"]) != entry["output"]:
                    errors.add("conflict")
                if case["input"] != entry["input"]:
                    fixed += 1
                count_stdin += bool(entry["stdin"])
                normalized.append(entry)
            if normalized and all(c["output"].strip() == "None" for c in normalized):
                errors.add("unobserved-state")
            # Keep the raw records on a parse error so a second preparation
            # cannot silently convert an incomplete test set into a valid one.
            steps.append(dict(task, test_code=records if "invalid-input" in errors else normalized))
        steps[-1].pop("test_issues", None)
        if errors:
            steps[-1]["test_issues"] = sorted(errors)
            issues.extend(reason + ":" + name for reason in errors)
    description = problem.get("problem-description", "").strip()
    if not description or description.lower() == "view the statement as a pdf.":
        issues.append("missing-background")
    if pid == "1952G" and "can't fix the samples" in description.lower():
        issues.append("unreliable-public-samples")
    if pid == "1912E" and "2023-12-13" in description:
        # The problem itself supplies a scored expression, and the helper
        # specification explicitly suggests special-casing the same example.
        issues.append("embedded-answer")
    if (pid, final["name"]) in INCOMPLETE_TARGETS:
        issues.append("missing-target:" + final["name"])
    # Parse flags are for manual inspection only, never accepted as extra answers.
    output = problem.get("output", "").lower()
    tolerance = public_tolerance(problem)
    review = bool(re.search(
        r"(?:print|output) any|any (?:suitable|valid array|possible color)|in any order",
        output,
    )) or ("error" in output and not tolerance)
    info = {
        "id": pid,
        "turns": len(tasks),
        "warnings": sorted(set(issues)),
        "old_final_records": len(final.get("test_code") or []),
        "public_cases": len(samples),
        "updated_arguments": fixed,
        "stdin_calls": count_stdin,
        "check_output_policy": review,
        "public_tolerance": tolerance,
    }
    return dict(problem, subproblems=steps), info


def prepare_records(rows, dataset):
    if not rows:
        raise ValueError("Empty source")
    prepared, manifest = [], []
    counts = Counter(row["problem-id"] for row in rows)
    used = set()
    for row in rows:
        pid = row["problem-id"]
        if not pid or Path(pid).name != pid:
            raise ValueError(f"Invalid ID {pid!r}")
        if dataset == "comp":
            if counts[pid] > 1:
                raise ValueError(f"Duplicate Comp ID {pid!r}")
            result, info = prepare_comp(row)
        elif dataset == "repo":
            if "domain" not in row:
                raise ValueError(f"{pid}: expected Repo input")
            result = row.copy()
            if counts[pid] > 1:
                # Both original rows are distinct. Do not let one overwrite the other.
                digest = hashlib.sha256(row["solution"].encode()).hexdigest()[:12]
                result["source-problem-id"] = pid
                result["problem-id"] = f"{pid}--{digest}"
            info = {"id": result["problem-id"], "source": pid, "held_out": []}
        else:
            raise ValueError("Unknown dataset")
        identifier = result["problem-id"]
        if identifier in used:
            raise ValueError(f"ID collision {identifier}")
        used.add(identifier)
        manifest.append(info)
        prepared.append(result)
    return prepared, manifest


def prepare_file(source, out, dataset):
    source, out = Path(source), Path(out)
    raw = source.read_bytes()
    records, rows = prepare_records(json.loads(raw), dataset)
    out.mkdir(parents=True, exist_ok=True)
    data_path = out / (dataset + ".json")
    report_path = out / (dataset + ".manifest.json")
    if source.resolve() in (data_path.resolve(), report_path.resolve()):
        raise ValueError("Refusing to replace source data")
    content = json.dumps(records, ensure_ascii=False, indent=2).encode("utf-8")
    summary = {
        "version": "codeflow-" + VERSIONS[dataset],
        "dataset": dataset,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "prepared_sha256": hashlib.sha256(content).hexdigest(),
        "source_rows": len(rows),
        "included": len(records),
        "held_out": len(rows) - len(records),
        "reason_counts_by_problem": dict(Counter(
            reason for row in rows for reason in
            sorted({issue.split(":")[0] for issue in row.get("warnings", [])})
        )),
    }
    if dataset == "comp":
        summary["public_cases_included"] = sum(r["public_cases"] for r in rows)
        summary["rows_with_warnings"] = sum(bool(r["warnings"]) for r in rows)
    report = json.dumps(dict(summary, records=rows), indent=2, ensure_ascii=False)
    # Do not silently replace a different split or overwrite older experiments.
    for path, data in [(report_path, report.encode("utf-8")), (data_path, content)]:
        if path.exists() and path.read_bytes() != data:
            raise FileExistsError(f"{path} differs. Use a new --output_dir.")
    report_path.write_text(report, encoding="utf-8")
    data_path.write_bytes(content)
    return summary
