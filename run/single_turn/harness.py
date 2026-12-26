"""Comp single-turn. Only the final program is evaluated."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.comp_harness import cli, run_harness as _run


def run_harness(input_path, output_dir, model_name, main_code_path):
    _run(input_path, output_dir, False, temp_dir=Path(main_code_path).parent)


if __name__ == "__main__":
    cli(multi_turn=False)
