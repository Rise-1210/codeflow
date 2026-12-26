"""Prepare one immutable evaluation split without running solutions or models."""
import argparse
import json
from pathlib import Path

from src.prepare import prepare_file


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, choices=["comp", "repo"])
    parser.add_argument("--input_file", type=Path)
    parser.add_argument("--output_dir", type=Path, default=Path("data/reviewed-v1"))
    args = parser.parse_args()
    name = "codeflowbench_comp_test.json" if args.dataset == "comp" else "codeflowbench_repo.json"
    summary = prepare_file(args.input_file or Path("data") / name, args.output_dir, args.dataset)
    print(json.dumps(summary, indent=2))
    if not summary["included"]:
        raise SystemExit("No eligible tasks. Check the manifest.")
