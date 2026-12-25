"""Read the same workflows with PyYAML and compare every scope decision."""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import yaml
from oracle import verify
from sample import write_csv

PAGES = {
    "actions/deploy-pages",
    "peaceiris/actions-gh-pages",
    "jamesives/github-pages-deploy-action",
}
OUT = Path("results")


def trigger(on, branch):
    if isinstance(on, str):
        return "yes" if on == "push" else "no"
    if isinstance(on, list):
        return "yes" if "push" in on else "no"
    if not isinstance(on, dict):
        return "unknown"
    if "push" not in on:
        return "no"
    p = on["push"] or {}
    if isinstance(p, str) and p.lower() in ("null", "~"):
        return "yes"
    if not isinstance(p, dict) or "branches-ignore" in p:
        return "unknown"
    if "branches" in p:
        b = p["branches"]
        if not isinstance(b, list) or any(not x or "!" in x for x in b):
            return "unknown"
        if branch not in b:
            return "unknown" if any(set(x) & set("*?[+\\") for x in b) else "no"
    elif "tags" in p or "tags-ignore" in p:
        return "no"
    return "paths" if {"paths", "paths-ignore"} & set(p) else "yes"


def gate(job):
    if "concurrency" not in job:
        return "parallel"
    v = job["concurrency"]
    if isinstance(v, str):
        v = {"group": v}
    if not isinstance(v, dict) or not v.get("group"):
        return "unknown"
    key = v["group"]
    for field in ("repository", "ref_name", "ref"):
        key = key.replace("${{ github." + field + " }}", "fixed")
    if "$" in key:
        return "unknown"
    c = v.get("cancel-in-progress", "false").lower() or "false"
    q = v.get("queue", "single") or "single"
    return {
        ("true", "single"): "cancel",
        ("false", "single"): "single",
        ("false", "max"): "max",
    }.get((c, q), "unknown")


def reference(d, branch):
    if not isinstance(d, dict) or not isinstance(d.get("jobs"), dict):
        return None
    tg = trigger(d.get("on"), branch)
    wf = "concurrency" in d
    sites = []
    for name, j in d["jobs"].items():
        if not isinstance(j, dict):
            continue
        needs = "needs" in j
        g = gate(j)
        steps = [(0, "dependent-job", {})] if needs and "concurrency" in j else []
        for pos, step in enumerate(j.get("steps") or [], 1):
            if not isinstance(step, dict):
                continue
            parts = step.get("uses", "").lower().split("@")
            if len(parts) == 2 and parts[0] in PAGES and parts[1]:
                steps.append((pos, parts[0], step))
        for pos, action, step in steps:
            cond = "if" in j or "strategy" in j or "if" in step
            ok = (
                tg in ("yes", "paths")
                and not wf
                and not cond
                and (needs or g == "parallel")
            )
            sites.append((name, action, pos, g, needs, cond, g if ok else "unmodeled"))
    return tg, wf, sites


def run(root):
    with (OUT / "workflows.csv").open() as f:
        files = list(csv.DictReader(f))
    models = json.loads((OUT / "models.json").read_text())
    verify(models)
    records = [
        json.loads(line) for line in (OUT / "scan.jsonl").read_text().splitlines()
    ]
    stats = Counter()
    sites = []
    exceptions = []
    for row, r in zip(files, records, strict=True):
        assert (r["repo"], r["path"]) == (row["repo"], row["path"])
        src = (root / "files" / row["sha256"]).read_bytes()
        assert hashlib.sha256(src).hexdigest() == row["sha256"]
        try:
            ref = reference(
                yaml.load(src, Loader=getattr(yaml, "CBaseLoader", yaml.BaseLoader)),
                row["branch"],
            )
        except (yaml.YAMLError, UnicodeError):
            ref = None
        seen = (
            (
                r["trigger"],
                r["workflow_gate"],
                [
                    (
                        s["job"],
                        s["action"],
                        s["step"],
                        s["gate"],
                        s["needs"],
                        s["conditional"],
                        s["model"]["policy"],
                    )
                    for s in r["sites"]
                ],
            )
            if r["status"] == "parsed"
            else None
        )
        match = ref == seen and seen is not None
        stats[r["status"]] += 1
        if match:
            stats["agree"] += 1
        else:
            exceptions.append(
                dict(
                    repo=r["repo"],
                    path=r["path"],
                    blood_status=r["status"],
                    line=r["error_line"],
                    blood_sites=len(r["sites"]),
                    pyyaml_sites=len(ref[2]) if ref else "unknown",
                    blood_push=r["trigger"],
                    pyyaml_push=ref[0] if ref else "unknown",
                )
            )
        for s in r["sites"]:
            if s["model"]["verdict"] != "unknown":
                assert s["model"] in models
            sites.append(
                dict(
                    repo=row["repo"],
                    path=row["path"],
                    branch=row["branch"],
                    job=s["job"],
                    action=s["action"],
                    step=s["step"],
                    trigger=r["trigger"],
                    workflow_gate=r["workflow_gate"],
                    job_gate=s["gate"],
                    needs=s["needs"],
                    conditional=s["conditional"],
                    model=s["model"]["policy"],
                    verdict=s["model"]["verdict"],
                    agree=match,
                    url=f"https://github.com/{row['repo']}/blob/{row['commit']}/{row['path']}",
                )
            )
    write_csv(OUT / "sites.csv", sites)
    if exceptions:
        write_csv(OUT / "exceptions.csv", exceptions)
    print("Files", stats, "exceptions", len(exceptions))
    for category in ("pages", "dependent"):
        a = [
            s
            for s in sites
            if (s["action"] == "dependent-job") == (category == "dependent")
        ]
        b = [s for s in a if s["agree"] and s["verdict"] == "counterexample"]
        print(
            category,
            len(a),
            len({s["repo"] for s in a}),
            Counter(s["model"] for s in a),
            "modeled",
            len(b),
            "in",
            len({s["repo"] for s in b}),
            "repos",
        )
    print(
        "Excluded by parser disagreement or unavailable",
        sum(
            bool(x["blood_sites"]) or x["pyyaml_sites"] not in (0, "unknown")
            for x in exceptions
        ),
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
