import json
import pathlib
import subprocess
import time
from urllib.parse import urlencode


def page(lo, hi, n):
    name = pathlib.Path(f"gh_{lo}_{hi}_{n}.json")
    if not name.exists():
        uri = "https://api.github.com/search/repositories?" + urlencode(
            dict(
                q=f"stars:{lo}..{hi} fork:false",
                sort="stars",
                order="desc",
                per_page=100,
                page=n,
            )
        )
        for t in (8, 30, 60, 120, 120):
            res = subprocess.run(
                ["curl", "--max-time", "30", "-fsSL", uri], capture_output=True
            )
            if not res.returncode and not json.loads(res.stdout)["incomplete_results"]:
                name.write_bytes(res.stdout)
                time.sleep(7)
                break
            print(res.stderr, flush=True)
            time.sleep(t)
    return json.loads(name.read_text())


def collect(lo, hi):
    d = page(lo, hi, 1)
    print(lo, hi, d["total_count"], flush=True)
    if d["total_count"] > 1000:
        mid = min((lo + hi) // 2, int(lo * 1.35))
        collect(mid + 1, hi)
        collect(lo, mid)
    else:
        for p in range(2, 1 + (d["total_count"] + 99) // 100):
            page(lo, hi, p)


for lo, hi in [(45000, 2000000), (30000, 44999), (23000, 29999), (18000, 22999)]:
    collect(lo, hi)
