import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.metrics import summarize


def main(input_path, output_path):
    with open(input_path, encoding="utf-8") as source:
        data = json.load(source)
    if not data:
        raise ValueError("No problems to score")
    output_data = []
    for problem in data:
        tasks = problem["subproblems"]
        final = tasks[-1] if tasks else {}
        results = final.get("harness_result")
        detail = {
            "problem-id": problem["problem-id"],
            "all-pass": int(bool(results) and all(x == 1 for x in results)),
            "overall-depth": problem["overall-depth"],
            "overall-turns": problem["overall-turns"],
        }
        if final.get("harness_status") == ["unscorable"]:
            detail["all-pass"] = None
            detail["unscorable-turns"] = [problem["overall-turns"]]
        output_data.append(detail)
    summary = summarize(output_data, multi=False)

    with open(output_path, "w") as f:
        json.dump({"summary": summary, "detail": output_data}, f, indent=4)

    print(f"Results saved to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate and summarize harness results")
    parser.add_argument("--input", type=str, required=True, help="Path to input JSON file")
    parser.add_argument("--output", type=str, required=True, help="Path to output JSON file")

    args = parser.parse_args()
    main(args.input, args.output)
