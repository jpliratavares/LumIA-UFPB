"""Audit a single complete run. Accepts an extracted directory or Compose ZIP."""
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).parent


def read(path):
    if path.is_dir():
        for file in path.rglob("execution.json"):
            yield json.loads(file.read_bytes())
    else:
        with ZipFile(path) as archive:
            for name in archive.namelist():
                if name.replace(chr(92), "/").split("/")[-1] == "execution.json":
                    yield json.loads(archive.read(name))


def score(records):
    ref = json.loads((ROOT / "reference.json").read_text(encoding="utf8"))
    pilot = json.loads((ROOT / "pilot.json").read_text(encoding="utf8"))
    texts = {c["id"]: c["task"] for c in pilot["cases"]}
    rows = {}
    configs = set()
    for r in records:
        key = r["sample"]
        if key in rows and rows[key] == r:
            continue
        if key in rows or key not in ref or r["original"]["text"] != texts[key]:
            raise ValueError(f"Conflicting, unknown or modified sample {key}")
        if r["outcome"] not in {"general", "insufficient", "unmapped_requirement"}:
            raise ValueError(f"Incomplete execution {key}")
        if r["rubric_version"] != pilot["rubric_version"]:
            raise ValueError("Wrong rubric")
        configs.add((r["architecture"], r["model"], r.get("catalog_sha256")))
        rows[key] = r
    if len(configs) != 1 or rows.keys() != ref.keys():
        raise ValueError(f"Mixed configurations or missing cases: {sorted(ref.keys()-rows.keys())}")
    matrix = {label: dict(general=0, unmapped_requirement=0, insufficient=0)
              for label in ("general", "unmapped_requirement")}
    pairs = {}
    details = {}
    for key, target in ref.items():
        r = rows[key]
        expected = target["expected_outcome"]
        actual = r["outcome"]
        matrix[expected][actual] += 1
        pairs.setdefault(target["pair"], []).append(expected == actual)
        if expected != actual:
            details[key] = dict(expected=expected, actual=actual, reason=r.get("reason"),
                                routes=[x["state"] for x in r["routes"]])
    return dict(configuration=next(iter(configs)), cases=len(rows), expected_by_observed=matrix,
                exact=len(rows)-len(details), complete_pairs=sum(map(all, pairs.values())),
                abstained=sum(r["outcome"] == "insufficient" for r in rows.values()),
                discrepancies=details)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(json.dumps(score(read(parser.parse_args().path)), indent=2, ensure_ascii=False))
