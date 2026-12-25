PY = uv run --no-project --python 3.12 --with pyyaml==6.0.3 python
DATA ?= data

.PHONY: build test audit verify scan reproduce article
build:
	blood build racecheck.main -o ./racecheck

test:
	blood check src
	blood lint src
	blood test src

audit:
	python3 study/report.py
	python3 study/audit.py
	python3 study/git_replay.py | diff - results/git-replay.json

verify: build
	./racecheck --models | python3 -c 'import json,sys; assert [json.loads(line) for line in sys.stdin] == json.load(open("results/models.json"))'
	./racecheck tests/publish.yml
	$(MAKE) audit

scan: build
	python3 study/sample.py "$(DATA)"
	$(PY) study/run.py "$(DATA)"
	$(PY) study/verify.py "$(DATA)"
	$(MAKE) audit

reproduce:
	bash study/download.sh "$(DATA)"
	$(MAKE) scan

article:
	uv run --no-project --with markdown==3.9 python3 study/render.py
