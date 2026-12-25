"""Freeze the public metadata projection, then rank matched repositories."""

import csv
import json
import sys
from itertools import groupby
from pathlib import Path

LICENSES = set(
    """MIT Apache-2.0 BSD-2-Clause BSD-3-Clause GPL-2.0 GPL-3.0
LGPL-2.1 LGPL-3.0 AGPL-3.0 MPL-2.0 ISC Zlib Unlicense EPL-2.0 EUPL-1.2
BSD-3-Clause-Clear BSL-1.0 Artistic-2.0""".split()
)
HERE = Path(__file__).resolve().parent
SNAP = HERE / "snapshot" / "github.csv"


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def freeze(root, low):
    rows = []
    for p in sorted(root.glob("gh_*.json")):
        _, lo, hi, page = p.stem.split("_")
        d = json.loads(p.read_text())
        if int(lo) < low or d["total_count"] > 1000:
            continue
        assert not d["incomplete_results"]
        for x in d["items"]:
            assert not x["private"] and not x["fork"]
            rows.append(
                dict(
                    query=p.stem,
                    repo=x["full_name"],
                    stars=x["stargazers_count"],
                    spdx=(x.get("license") or {}).get("spdx_id") or "",
                )
            )
    write_csv(SNAP, rows)


def sample(root):
    with SNAP.open() as f:
        gh = {r["repo"].lower(): r for r in csv.DictReader(f)}
    rows = json.loads((root / "index.json").read_text())
    grouped = {k: list(g) for k, g in groupby(rows, lambda r: r["repo"])}
    eligible = []
    for repo, files in grouped.items():
        x = gh.get(repo.lower())
        if x and x["spdx"] in LICENSES:
            eligible.append(
                dict(
                    repo=repo,
                    branch=files[0]["branch"],
                    stars=int(files[0]["stars"]),
                    spdx=x["spdx"],
                    github_stars=int(x["stars"]),
                    workflows=len(files),
                )
            )
    eligible.sort(key=lambda r: (-r["stars"], r["repo"].lower()))
    print("GitHub names", len(gh), "eligible", len(eligible))
    sample = eligible[:1000]
    assert len({r["repo"].lower() for r in sample}) == 1000
    selected = [x for r in sample for x in grouped[r["repo"]]]
    print(
        "Selected",
        len(sample),
        "stars",
        sample[0]["stars"],
        sample[-1]["stars"],
        "files",
        len(selected),
    )
    write_csv(Path("results/repositories.csv"), sample)
    write_csv(Path("results/workflows.csv"), selected)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        freeze(Path(sys.argv[2]), int(sys.argv[3]))
    sample(Path(sys.argv[1]))
