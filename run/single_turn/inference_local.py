import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.inference import build_parser, run_inference


def main(args):
    run_inference(args, backend="local", multi_turn=False)


if __name__ == "__main__":
    main(build_parser("local", multi_turn=False).parse_args())
