"""Prepare one immutable evaluation split without running solutions or models."""
import argparse
import json
from pathlib import Path

from src.prepare import VERSIONS, prepare_file


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, choices=["comp", "repo"])
    parser.add_argument("--input_file", type=Path)
    parser.add_argument("--output_dir", type=Path, help="Defaults to the dataset-specific directory under data/")
    args = parser.parse_args()
    name = "codeflowbench_comp_test.json" if args.dataset == "comp" else "codeflowbench_repo.json"
    output = args.output_dir or Path("data") / VERSIONS[args.dataset]
    summary = prepare_file(args.input_file or Path("data") / name, output, args.dataset)
    print(json.dumps(summary, indent=2))
