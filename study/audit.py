"""Check saved evidence offline without downloading workflows or using GitHub."""

import csv
import json
from collections import Counter
from pathlib import Path

from oracle import verify

OUT = Path("results")


def rows(name):
    with (OUT / name).open() as f:
        return list(csv.DictReader(f))


def counts(xs):
    return dict(sorted(Counter(xs).items()))


def audit():
    repos = rows("repositories.csv")
    files = rows("workflows.csv")
    scans = [json.loads(x) for x in (OUT / "scan.jsonl").read_text().splitlines()]
    sites = rows("sites.csv")
    models = json.loads((OUT / "models.json").read_text())
    verify(models)
    key = lambda r: (r["repo"], r["path"])
    bykey = {key(x): x for x in files}
    assert len(bykey) == len(files) == len(scans)
    assert len({r["repo"].lower() for r in repos}) == len(repos) == 1000
    assert {r["repo"]: int(r["workflows"]) for r in repos} == counts(
        r["repo"] for r in files
    )
    assert {x["repo"] for x in scans if x["status"] == "parsed"} == {
        x["repo"] for x in repos
    }
    expected = []
    for s, f in zip(scans, files, strict=True):
        assert key(s) == key(f)
        for site in s["sites"]:
            if site["model"]["verdict"] != "unknown":
                assert site["model"] in models
            expected.append(
                (
                    *key(s),
                    site["job"],
                    site["step"],
                    site["action"],
                    site["model"]["policy"],
                )
            )
    assert expected == [
        (*key(x), x["job"], int(x["step"]), x["action"], x["model"]) for x in sites
    ]
    candidates = [
        x for x in sites if x["agree"] == "True" and x["verdict"] == "counterexample"
    ]
    checks = rows("github-recheck.csv")
    assert set(map(key, candidates)) == set(map(key, checks))
    for x in checks:
        assert (
            x["status"] == "identical"
            and x["expected"] == x["retrieved"] == bykey[key(x)]["sha256"]
        )
        assert x["commit"] == bykey[key(x)]["commit"]
    notes = {
        x["repo"]: x for x in csv.DictReader(open("study/review.tsv"), delimiter="\t")
    }
    assert set(notes) == {x["repo"] for x in candidates}
    assert len(candidates) == len(notes) == len(checks)
    current = rows("current-2026-12-25.csv")
    assert list(map(key, candidates)) == list(map(key, current))
    now = counts(
        "unavailable"
        if cur["content"] == "unavailable"
        else "same pattern"
        if orig["model"] in cur["policy"].split(",")
        else "no longer matched"
        for orig, cur in zip(candidates, current)
    )
    summary = dict(
        repositories=len(repos),
        workflows=len(files),
        distinct_bodies=len({x["sha256"] for x in files}),
        github_stars_min=min(int(x["github_stars"]) for x in repos),
        raw=counts(r["raw_status"] for r in scans),
        final=counts(r["status"] for r in scans),
        matched_files=len(files) - len(rows("exceptions.csv")),
        candidates=len(candidates),
        confirmed_digests=len(checks),
        current=now,
        current_contents=counts(x["content"] for x in current),
    )
    for kind in ("pages", "dependent"):
        x = [
            s
            for s in sites
            if (s["action"] == "dependent-job") == (kind == "dependent")
        ]
        summary[kind] = dict(
            sites=len(x),
            repositories=len({s["repo"] for s in x}),
            policies=counts(s["model"] for s in x),
        )
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    summary = audit()
    assert summary == json.loads((OUT / "summary.json").read_text())
