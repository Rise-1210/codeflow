"""Comp multi-turn. Each generated function has its own tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.comp_harness import cli


def main():
    cli(multi_turn=True)


if __name__ == "__main__":
    main()
