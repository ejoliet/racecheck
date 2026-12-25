"""Reconstruct last recorded path events and select archived workflow bodies by digest."""

import csv
import gzip
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path

MD5 = {
    "repositories.csv.gz": "a345384e924083ae4da327e4fdf3af74",
    "workflows.csv.gz": "b557752520849d50a99d3750a8f62b68",
    "workflows.tar.gz": "6b1f38ba8327734f8d155f25e3011507",
}


def verify(folder, name):
    p = folder / name
    with p.open("rb") as f:
        if hashlib.file_digest(f, "md5").hexdigest() != MD5[name]:
            raise ValueError(f"archive checksum mismatch for {name}")
    return p


def paths(folder):
    with gzip.open(verify(folder, "repositories.csv.gz"), "rt", newline="") as f:
        repos = {
            x["name"]: {k: x[k] for k in ("stars", "branch")}
            for x in csv.DictReader(f)
            if int(x["stars"]) >= 8000
        }
    active = {}
    with gzip.open(verify(folder, "workflows.csv.gz"), "rt", newline="") as f:
        rows = csv.reader(f)
        fields = next(rows)
        cols = [
            fields.index(k)
            for k in [
                "repository",
                "commit_hash",
                "committed_date",
                "file_path",
                "previous_file_path",
                "file_hash",
                "git_change_type",
            ]
        ]
        for x in rows:
            if not x or x[0] not in repos:
                continue
            repo, commit, stamp, path, old, digest, kind = (x[i] for i in cols)
            events = [(path, digest)]
            if kind in ("D", "R"):
                events.append((old, ""))
            for file, h in events:
                if not re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", file):
                    continue
                key = (repo, file)
                # Newer committer time wins. Keep the first row on a tie.
                if key not in active or int(stamp) > active[key][0]:
                    active[key] = (int(stamp), commit, h)
    index = [
        dict(repo=repo, path=path, commit=commit, time=stamp, sha256=h, **repos[repo])
        for (repo, path), (stamp, commit, h) in sorted(active.items())
        if h
    ]
    (folder / "index.json").write_text(json.dumps(index))
    print(
        "Paths", len(index), "repositories", len({r["repo"] for r in index}), flush=True
    )


def bodies(folder):
    wanted = {x["sha256"] for x in json.loads((folder / "index.json").read_text())}
    dest = folder / "files"
    dest.mkdir(exist_ok=True)
    # Never extract archive paths. Only write digest-named files we have checked.
    with tarfile.open(verify(folder, "workflows.tar.gz"), mode="r:gz") as tf:
        for i, m in enumerate(tf):
            if i % 250000 == 0:
                print("Members", i, "remaining", len(wanted), flush=True)
            if i % 10000 == 0:
                tf.members.clear()
            h = m.name.split("/")[-1]
            if h in wanted and m.isfile():
                data = tf.extractfile(m).read()
                if hashlib.sha256(data).hexdigest() != h:
                    raise ValueError(m.name)
                (dest / h).write_bytes(data)
                wanted.remove(h)
                if not wanted:
                    break
    if wanted:
        raise ValueError(f"missing {len(wanted)} digests")
    print("All requested bodies checked.")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) == 2 or sys.argv[2] == "index":
        paths(root)
    if len(sys.argv) == 2 or sys.argv[2] == "bodies":
        bodies(root)
