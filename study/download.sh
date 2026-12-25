#!/usr/bin/env bash
set -euo pipefail
out=${1:-data}
mkdir -p "$out"
for name in repositories.csv.gz workflows.csv.gz workflows.tar.gz; do
    if [[ ! -f "$out/$name" ]]; then
        curl -fLSs --retry 3 -o "$out/$name.part" "https://zenodo.org/records/20340547/files/$name?download=1"
        mv "$out/$name.part" "$out/$name"
    fi
done
python3 study/extract.py "$out"
