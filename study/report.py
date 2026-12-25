"""Join the archive, inspection notes, exact fetch and same-path follow-up."""

import csv
from pathlib import Path

from audit import rows
from sample import write_csv


def report():
    with open("study/review.tsv") as stream:
        notes = {row["repo"]: row for row in csv.DictReader(stream, delimiter="\t")}
    fetch = {r["repo"]: r for r in rows("github-recheck.csv")}
    now = {r["repo"]: r for r in rows("current-2026-12-25.csv")}
    repos = {r["repo"]: r for r in rows("repositories.csv")}
    out = []
    for s in rows("sites.csv"):
        if s["verdict"] != "counterexample" or s["agree"] != "True":
            continue
        name = s["repo"]
        cur = now[name]
        assert cur["path"] == s["path"] == fetch[name]["path"]
        status = (
            "unavailable"
            if cur["content"] == "unavailable"
            else (
                "still matched"
                if s["model"] in cur["policy"].split(",")
                else "no longer matched"
            )
        )
        out.append(
            dict(
                repository=name,
                category="job queue" if s["model"] == "single" else "parallel Pages",
                github_stars_dec_25=repos[name]["github_stars"],
                branch=s["branch"],
                job=s["job"],
                archived_action=s["action"],
                trigger=s["trigger"],
                archived_policy=s["model"],
                pinned_content=fetch[name]["status"],
                dec_25_same_path=status,
                evidence=notes[name]["evidence"],
                limit=notes[name]["limit"],
                pinned_workflow=s["url"],
            )
        )
    assert len(out) == len(notes)
    write_csv(
        Path("results/RaceCheck-findings.csv"),
        sorted(out, key=lambda r: (r["category"], r["repository"].lower())),
    )


if __name__ == "__main__":
    report()
