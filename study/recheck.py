"""Optional online audit of the pinned candidate files. Never starts an Action."""

import base64
import csv
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

from sample import write_csv


def fetch(repo, path, rev):
    url = (
        "https://api.github.com/repos/"
        + quote(repo)
        + "/contents/"
        + quote(path)
        + "?ref="
        + quote(rev)
    )
    for delay in [1, 3, 8]:
        call = subprocess.run(
            ["curl", "-sSfL", "--max-time", "30", url], capture_output=True
        )
        if call.returncode == 0:
            d = json.loads(call.stdout)
            return hashlib.sha256(base64.b64decode(d["content"])).hexdigest()
        if b"403" in call.stderr or b"404" in call.stderr:
            break
        time.sleep(delay)
    return "unavailable"


def main():
    with open("results/workflows.csv") as f:
        rows = {(x["repo"], x["path"]): x for x in csv.DictReader(f)}
    with open("results/sites.csv") as f:
        keys = dict.fromkeys(
            (x["repo"], x["path"])
            for x in csv.DictReader(f)
            if x["agree"] == "True" and x["verdict"] == "counterexample"
        )
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("recheck.csv")
    cache = {}
    if output.exists():
        with output.open() as f:
            cache = {
                (x["repo"], x["path"], x["commit"]): x["retrieved"]
                for x in csv.DictReader(f)
            }
    results = []
    for key in keys:
        x = rows[key]
        rev = x["commit"]
        digest = cache.get((*key, rev))
        if not digest or digest == "unavailable":
            digest = fetch(*key, rev)
            time.sleep(1)
        status = (
            "identical"
            if digest == x["sha256"]
            else "unavailable"
            if digest == "unavailable"
            else "different"
        )
        print(key, status, flush=True)
        results.append(
            dict(
                repo=key[0],
                path=key[1],
                commit=rev,
                expected=x["sha256"],
                retrieved=digest,
                status=status,
            )
        )
        write_csv(output, results)


if __name__ == "__main__":
    main()
