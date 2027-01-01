"""CodeFlowBench-Comp evaluator. Run only inside an isolated evaluation runner.

Each sample gets a fresh Python process. Process boundaries, -I and timeouts do
not sandbox model code. Never run untrusted submissions on a workstation.
"""
import argparse
from decimal import Decimal, DecimalException
import re
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .comp_cases import DRIVER_IMPORTS, normalize_call
from .prepare import prepare_comp
from .utils import extract_code


def build_driver(name, case, final):
    # Use a module attribute so absent functions cannot resolve to builtins.
    # The model never receives the expected answer in this driver.
    expression = normalize_call(name, "()" if final else case["input"])
    # A positional function may legitimately return None on some inputs.
    # The stdin routines instead communicate via stdout or a non-None result.
    emit = ("if _answer is not None:\n    print(_answer)\n"
            if final or case.get("stdin") else "print(_answer)\n")
    return (
        "import sys\n"
        "sys.path.insert(0, '.')\n"
        "import candidate\n"
        + DRIVER_IMPORTS
        + f"_answer = candidate.{expression}\n"
        + emit
    )


_REAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def matches_sample(output, expected, case_insensitive=False, tolerance=None):
    """Token matching, with opt-in rules from the problem's output section."""
    if case_insensitive:
        output, expected = output.casefold(), expected.casefold()
    actual, reference = output.split(), expected.split()
    if tolerance is None:
        return actual == reference
    if len(actual) != len(reference):
        return False
    eps = Decimal(tolerance)
    try:
        for a, b in zip(actual, reference):
            if not (_REAL.fullmatch(a) and _REAL.fullmatch(b)):
                return False
            value, target = Decimal(a), Decimal(b)
            if abs(value - target) > eps * max(1, abs(target)):
                return False
    except (DecimalException, ValueError):
        return False
    return True


def check_case(folder, name, case, final, timeout, case_insensitive=False, tolerance=None):
    driver = build_driver(name, case, final)
    path = folder / "check.py"
    path.write_text(driver, encoding="utf-8")
    stdin = case["input"] if final else case["stdin"]
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "check.py"], cwd=folder,
            input=stdin, capture_output=True, text=True, encoding="utf-8",
            timeout=timeout,
            # Do not forward inference credentials to generated programs.
            env={k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "SYSTEMROOT") if k in os.environ},
        )
    except subprocess.TimeoutExpired:
        return 0, "timeout"
    except UnicodeError:
        return 0, "invalid-output"
    if proc.returncode:
        return 0, "runtime-error"
    output, expected = proc.stdout.strip(), case["output"].strip()
    if final:
        ok = matches_sample(output, expected, case_insensitive, tolerance)
    else:
        # Non-None results use the recorded str(return_value) representation.
        # A stdout-only function returns None, which must not add a second line.
        ok = output == expected
    return (1, "passed") if ok else (0, "wrong-output")


def evaluate(problem, multi_turn, timeout=5, temp_dir=None):
    """Evaluate only the final program in single-turn, every function in multi-turn."""
    row, info = prepare_comp(problem)
    if info["warnings"]:
        row["data_warnings"] = info["warnings"]
    tasks = row["subproblems"]
    history = []
    case_insensitive = "any case" in row.get("output", "").lower()
    with tempfile.TemporaryDirectory(dir=temp_dir) as tmp:
        folder = Path(tmp)
        for i, task in enumerate(tasks):
            task.pop("harness_result", None)
            task.pop("harness_status", None)
            final = i == len(tasks) - 1
            if not multi_turn and not final:
                continue
            code = extract_code(task.get("generated") or "")
            if code:
                # Even an untested helper can be required by later functions.
                history.append(code)
            cases = task["test_code"]
            if task.get("test_issues"):
                task["harness_result"] = []
                task["harness_status"] = ["unscorable"]
                continue
            if not code:
                checks = [(0, "empty-generation")] * len(cases)
            else:
                program = "\n\n".join(history) + "\n"
                try:
                    compile(program, "candidate.py", "exec")
                except (SyntaxError, ValueError, OverflowError, RecursionError):
                    checks = [(0, "syntax-error")] * len(cases)
                else:
                    (folder / "candidate.py").write_text(program, encoding="utf-8")
                    checks = [check_case(folder, task["name"], case, final, timeout,
                                         case_insensitive, info["public_tolerance"]) for case in cases]
            task["harness_result"] = [ok for ok, _ in checks]
            task["harness_status"] = [status for _, status in checks]
    return row


def run_harness(input_path, output_dir, multi_turn, timeout=None, temp_dir=None):
    with open(input_path, encoding="utf-8") as f:
        problems = json.load(f)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    if temp_dir is not None:
        Path(temp_dir).mkdir(parents=True, exist_ok=True)
    if timeout is None:
        timeout = 5 if multi_turn else 2
    ids = set()
    for problem in problems:
        pid = problem["problem-id"]
        if not pid or Path(pid).name != pid or pid in ids:
            raise ValueError(f"Invalid or duplicate ID {pid!r}")
        ids.add(pid)
    for problem in problems:
        pid = problem["problem-id"]
        result = evaluate(problem, multi_turn, timeout, temp_dir)
        target = output / f"{pid}.json"
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)
        print(f"Scored {pid}", flush=True)


def cli(multi_turn):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input_path", required=True)
    parser.add_argument("--output_dir", required=True)
    parser.add_argument("--model_name", required=True)
    parser.add_argument("--timeout", type=float, default=5 if multi_turn else 2)
    # Use a private subdirectory instead of sharing legacy fixed scratch files.
    parser.add_argument("--main_code")
    if multi_turn:
        parser.add_argument("--temp_code")
        parser.add_argument("--assert_code")
    args = parser.parse_args()
    scratch = getattr(args, "temp_code", None) or args.main_code
    run_harness(args.input_path, args.output_dir, multi_turn, args.timeout,
                Path(scratch).parent if scratch else None)
