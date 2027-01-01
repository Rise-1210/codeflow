"""Merge only a complete run, in manifest order. Keep all per-task files."""
import argparse
import json
from pathlib import Path


def merge(source, directory, dest):
    manifest = json.loads(Path(source).read_text(encoding="utf-8"))
    expected = [item["id"] for item in manifest["records"]]
    if any(manifest.get(key, len(expected)) != len(expected) for key in ("source_rows", "included")):
        raise ValueError("Incomplete manifest. Run prepare.py on the full source file.")
    paths = {p.stem: p for p in Path(directory).glob("*.json")}
    missing, extra = set(expected) - paths.keys(), paths.keys() - set(expected)
    if missing or extra or len(paths) != len(expected) or not expected:
        raise ValueError(f"Mismatched split. Missing {sorted(missing)}, extra {sorted(extra)}")
    target = Path(dest)
    temp = target.with_suffix(".json.tmp")
    with temp.open("w", encoding="utf-8") as out:
        out.write("[")
        for i, pid in enumerate(expected):
            entry = json.loads(paths[pid].read_text(encoding="utf-8"))
            if entry.get("problem-id") != pid:
                raise ValueError(f"ID mismatch for {pid}")
            if i:
                out.write(",\n")
            json.dump(entry, out, ensure_ascii=False)
        out.write("]\n")
    temp.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("directory")
    parser.add_argument("dest")
    args = parser.parse_args()
    merge(args.manifest, args.directory, args.dest)
