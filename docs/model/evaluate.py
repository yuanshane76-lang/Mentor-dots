"""Replicate a small offline question-routing experiment. Python stdlib only."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "desktop"))
import step_model as model


def checksum(path):
    """Normalized LF avoids false changes on Windows checkouts."""
    return hashlib.sha256(path.read_text(encoding="utf8").encode("utf8")).hexdigest()


def normalize(s):
    return "".join(re.findall(r'[\u3400-\u9fff0-9]', s))


def fixed(text):
    return dict(kind="denominator", question=model.QUESTIONS["denominator"],
                evidence="", confidence="")


def anchors_only(text):
    if model._UNSAFE.search(text):
        return model._reply()
    candidates = [(k, match[0]) for k, pattern in model._ANCHORS.items()
                  if (match := pattern.search(text))]
    if len(candidates) != 1:
        return model._reply()
    kind, phrase = candidates[0]
    return dict(kind=kind, question=model.QUESTIONS[kind],
                evidence=phrase, confidence="")


def grade(label, reply, message):
    chosen = reply["kind"]
    assert chosen in model.QUESTIONS
    assert reply["evidence"] in message
    literal = reply["question"]
    # Fixed, human-readable strings. This is a mechanical check of output
    # shape, not a general detector of answer leakage in free generation.
    leak = bool(re.search(r"[\d零一二三四五六七八九十=÷%/]", literal))
    assert literal == model.QUESTIONS[chosen]
    return dict(
        matched=int(chosen == label),
        targeted=int(chosen == label != "unknown"),
        unsupported=int(chosen != label and chosen != "unknown"),
        withheld=int(chosen == "unknown" and label != "unknown"),
        leaked=int(leak),
    )


def run(target):
    cases = list(csv.DictReader((ROOT / "holdout.csv").read_text(encoding="utf8").splitlines()))
    train = [normalize(text) for group in model.TRAIN.values() for text in group]
    test = [normalize(c["text"]) for c in cases]
    assert not set(train).intersection(test)
    assert len(set(train)) == len(train) and len(set(test)) == len(test)
    assert all(sum(c["kind"] == k for c in cases) == 12 for k in model.QUESTIONS)
    assert len(cases) == 48 and len({c["id"] for c in cases}) == len(cases)
    target.mkdir(parents=True, exist_ok=False)
    rows = []
    summary = dict(training=len(train), evaluation=len(test), timing_repeats=31,
                   protocol=checksum(ROOT/"protocol.md"), model=checksum(Path(model.__file__)),
                   cases=checksum(ROOT/"holdout.csv"), scorer=checksum(Path(__file__)),
                   runtime=sys.version.split()[0], systems={})
    cold = time.perf_counter_ns()
    model._fit()
    summary["training_ms"] = round((time.perf_counter_ns()-cold)/1e6, 4)
    for system, predict in [("fixed", fixed), ("anchors_only", anchors_only), ("adaptive", model.predict)]:
        samples = []
        records = []
        for case in cases:
            text = case["text"]
            expected = case["kind"]
            reply = predict(text)
            timings = []
            for _ in range(summary["timing_repeats"]):
                start = time.perf_counter_ns()
                out = predict(text)
                timings.append((time.perf_counter_ns()-start)/1e3)
                assert out == reply
            samples.extend(timings)
            flags = grade(expected, reply, text)
            records.append(dict(system=system, id=case["id"], explanation=text,
                                expected=expected, **reply, **flags,
                                median_us=round(statistics.median(timings), 3)))
        rows.extend(records)
        stats = {k:sum(row[k] for row in records)
                 for k in ("matched", "targeted", "unsupported", "withheld", "leaked")}
        stats["per_class"] = {
            k:sum(row["matched"] for row in records if row["expected"] == k)
            for k in model.QUESTIONS
        }
        stats["median_us"] = round(statistics.median(samples), 3)
        stats["p95_us"] = round(statistics.quantiles(samples, n=100, method="inclusive")[94], 3)
        stats["api_calls"] = 0
        stats["api_cost_cny"] = 0
        summary["systems"][system] = stats
    with (target/"predictions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (target/"summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n",
                                      encoding="utf8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    run(parser.parse_args().out)
