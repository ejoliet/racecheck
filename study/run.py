"""Run every selected body in the Blood executable. Never run a workflow."""

import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import yaml
from oracle import verify

OUT = Path("results")
EXE = Path("racecheck").resolve()


def invoke(args):
    run = subprocess.run([EXE, *args], capture_output=True, timeout=90)
    if run.returncode not in (0, 1):
        raise RuntimeError((run.returncode, run.stderr[:200]))
    return [json.loads(line) for line in run.stdout.splitlines()]


def retry_block_form(file, branch):
    # Only retry a failed lexical parse. Preserve words like "on" as strings.
    try:
        d = yaml.load(
            file.read_bytes(), Loader=getattr(yaml, "CBaseLoader", yaml.BaseLoader)
        )
    except (yaml.YAMLError, UnicodeError):
        return None
    if not isinstance(d, dict):
        return None
    if isinstance(d.get("on"), dict) and d["on"].get("push", "missing") in (
        "",
        "~",
        "null",
    ):
        d["on"]["push"] = None
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "normalized.yml"
        p.write_text(
            yaml.safe_dump(
                d, sort_keys=False, allow_unicode=True, default_flow_style=False
            )
        )
        (retry,) = invoke(["--branch", branch, p])
        retry.pop("path")
        if retry["status"] == "parsed":
            return retry
    return None


def scan(root):
    models = invoke(["--models"])
    verify(models)
    (OUT / "models.json").write_text(json.dumps(models, indent=2) + "\n")
    with (OUT / "workflows.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len({r["repo"].lower() for r in rows}) == 1000
    batches = defaultdict(list)
    for i, row in enumerate(rows):
        path = root / "files" / row["sha256"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(path)
        batches[row["branch"]].append((i, path))
    output = {}
    for branch, batch in batches.items():
        for start in range(0, len(batch), 100):
            group = batch[start : start + 100]
            found = invoke(["--branch", branch, *[p for _, p in group]])
            for (i, p), r in zip(group, found, strict=True):
                assert Path(r.pop("path")) == p
                assert r["status"] != "read-error"
                original = r["status"]
                line = r["error_line"]
                if original == "parse-error":
                    retry = retry_block_form(p, branch)
                    if retry:
                        r = retry
                r["raw_status"] = original
                r["raw_error_line"] = line
                for site in r["sites"]:
                    if site["model"]["verdict"] != "unknown":
                        assert site["model"] in models
                output[i] = dict(repo=rows[i]["repo"], path=rows[i]["path"], **r)
    with (OUT / "scan.jsonl").open("w") as f:
        for i in range(len(rows)):
            print(json.dumps(output[i], separators=(",", ":")), file=f)
    print(f"Processed {len(output)} workflow files from 1,000 repositories.")


if __name__ == "__main__":
    scan(Path(sys.argv[1]))
