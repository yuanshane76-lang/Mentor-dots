"""Check the frozen experiment and the serving rule without overwriting outputs."""
import csv
import hashlib
import json
import tempfile
from pathlib import Path
import evaluate


def read_rows(folder):
    with (folder / "predictions.csv").open(encoding="utf-8-sig", newline="") as f:
        return [{k:v for k,v in row.items() if k != "median_us"} for row in csv.DictReader(f)]


def main():
    root = Path(__file__).resolve().parent
    original = root / "first"
    summary = json.loads((original / "summary.json").read_text(encoding="utf8"))
    for path, key in [("holdout.csv", "cases"), ("evaluate.py", "scorer"), ("protocol.md", "protocol")]:
        assert evaluate.checksum(root/path) == summary[key], key
    # The only post-evaluation addition is the public suggest() wrapper.
    source = Path(evaluate.model.__file__).read_text(encoding="utf8")
    trained_source = source.split("\ndef suggest(", 1)[0].rstrip() + "\n"
    assert hashlib.sha256(trained_source.encode("utf8")).hexdigest() == summary["model"]
    expected = read_rows(original)
    with tempfile.TemporaryDirectory() as scratch:
        result = Path(scratch) / "replay"
        evaluate.run(result)
        assert read_rows(result) == expected, "offline outputs changed"
    selected = [r for r in expected if r["system"] == "anchors_only"]
    assert len(selected) == 48
    for r in selected:
        reply = evaluate.model.suggest(r["explanation"])
        for key in ("kind", "question", "evidence"):
            assert reply[key] == r[key], (r["id"], key)
    print("All 144 judgments and all 48 serving questions match the preserved first run.")


if __name__ == "__main__":
    main()
