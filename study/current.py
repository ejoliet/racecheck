"""Optional follow-up on the same file paths at each repository's default HEAD."""

import base64
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import yaml
from run import invoke
from sample import write_csv
from verify import reference


def main():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("current.csv")
    with open("results/sites.csv") as f:
        sites = [
            s
            for s in csv.DictReader(f)
            if s["verdict"] == "counterexample" and s["agree"] == "True"
        ]
    with open("results/workflows.csv") as f:
        files = {(x["repo"], x["path"]): x for x in csv.DictReader(f)}
    rows = []
    for s in sites:
        repo, path = s["repo"], s["path"]
        url = "https://api.github.com/repos/" + quote(repo) + "/contents/" + quote(path)
        call = subprocess.run(
            ["curl", "-sSL", "--max-time", "30", "-w", "\n%{http_code}", url],
            capture_output=True,
        )
        data, _, code = call.stdout.rpartition(b"\n")
        row = dict(
            repo=repo,
            path=path,
            http_status=code.decode(),
            git_blob="",
            sha256="",
            content="unavailable",
            policy="unknown",
        )
        if code == b"200":
            d = json.loads(data)
            raw = base64.b64decode(d["content"])
            digest = hashlib.sha256(raw).hexdigest()
            row.update(
                git_blob=d["sha"],
                sha256=digest,
                content="identical"
                if digest == files[repo, path]["sha256"]
                else "changed",
            )
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / "current.yml"
                p.write_bytes(raw)
                (res,) = invoke(["--branch", s["branch"], p])
                if res["status"] == "parsed":
                    policies = [
                        x["model"]["policy"]
                        for x in res["sites"]
                        if x["job"] == s["job"] and x["action"] == s["action"]
                    ]
                    row["policy"] = "absent" if not policies else ",".join(policies)
                    check = reference(
                        yaml.load(raw, Loader=yaml.CBaseLoader), s["branch"]
                    )
                    assert policies == [
                        x[-1]
                        for x in check[2]
                        if x[0] == s["job"] and x[1] == s["action"]
                    ]
        rows.append(row)
        write_csv(output, rows)
        print(repo, row["content"], row["policy"], flush=True)
        if code in (b"403", b"429"):
            break
        time.sleep(1)


if __name__ == "__main__":
    main()
