# RaceCheck 0.1.0

Can an older build cancel a newer deployment even with `cancel-in-progress: false`? Yes. In the default GitHub Actions queue, the running job keeps its slot. The next arrival can replace the waiting job.

RaceCheck is a local command-line checker written in [Blood](https://github.com/anomalyco/blood). It reads GitHub Actions workflows and uses Blood's model checker to find a shortest sequence that leaves an older revision live. It makes no network requests during a scan and never executes the workflows.

**Try the simulator.** [Download the source](https://github.com/ejoliet/racecheck/archive/refs/heads/main.zip), unzip it and open `RaceCheck.html` in your browser. Switch between one waiting job, a longer queue and a queue with a freshness check. No installation required.

[Read the experiment](RaceCheck.md) · [Review the 25 matches](results/RaceCheck-findings.csv) · [See the model](src/model.blood)

We scanned 7,609 workflow paths from 1,000 repositories. Two jobs matched the shared queue model. A separate check found 23 workflows that invoke a Pages publisher without an explicit concurrency group. These are configurations worth reviewing. **No production rollback was established.**

## Start with the evidence

Run this from the project directory. Python 3.12, Git 2.28+ and Make suffice for the offline audit. Use a normal Python interpreter with assertions enabled.

```sh
make audit
```

This checks the frozen outputs, enumerates legal schedules independently, checks each shortest witness and replays a synthetic publication in disposable local Git repositories. The normal publisher ends on B. The guarded publisher ends on C. The audit checks saved digest comparisons. Fetch fresh copies with the separate command below.

## Build the native scanner

Use the [Blood 0.0.23 release](https://github.com/anomalyco/blood/releases/tag/v0.0.23) with the matching standard store next to the executable. Blood is pre-alpha. Other releases may break this source. Install Clang 16 or newer and point `BLOOD_CC` at it if it isn't named `clang`. The two Blood dependencies are vendored so the build needs no Git clone. Tested on Linux x86-64 with Blood 0.0.23, Clang 19.1.7, Python 3.12.16, PyYAML 6.0.3 and Git 2.56.1. macOS was not tested.

```sh
blood --version
make test
make verify
./racecheck --models
./racecheck --branch main tests/publish.yml
```

For a local checkout, pass the workflow paths and the actual branch name.

```sh
./racecheck --branch main /path/to/project/.github/workflows/*.yml
```

Include .yaml paths if present. The output is one JSON object per file. Each site has a job, one-based publishing step (0 denotes the job itself), trigger classification, concurrency settings, and a model report. A Pages job with its own gate and prerequisites can have both site types. Exit 0 means all files were parsed. Exit 1 means an input failed to read or parse or had no jobs mapping. Exit 2 indicates missing arguments. A counterexample is a review prompt and does not set an error exit code.

`parsed` never means safe. `unknown` or `unmodeled` means the rule did not establish the preconditions. No sites means the narrow patterns were absent or unrecognized. The native scanner runs only the direct Blood pass. The bulk research driver also tries one explicit normalization pass.

## Reproduce the study

Install [uv](https://docs.astral.sh/uv/), Python 3.12, curl and the build prerequisites above. Allow roughly 1.75 GB for the downloads, plus working space. The tar stream is scanned without unpacking millions of files. Retain at least 4 GB of free disk. Reuse an existing directory containing the three original downloads with `make reproduce DATA=/absolute/path`.

```sh
make reproduce
```

This command uses the frozen GitHub search projection and the original research archive. It rebuilds the path index, selects the sample, verifies the input hashes, runs Blood and compares the results with a separate YAML reader and Python schedule enumerator. Finally it runs the offline audit. Existing downloads are verified before use. If Zenodo wraps an object in an extra gzip layer, remove just that outer layer and check the published digest before rerunning. Uncompressed .csv or .tar files will not match.

To skip the downloads and extraction after a complete run, use `make scan`. To regenerate the HTML from the draft and saved results, use `make article`. For an independent byte comparison, save a copy of `results` before running and compare with `diff -rq`. Only the archival scan is deterministic. Network checks are intentionally separate.

### Optional online checks

```sh
python3 study/recheck.py fresh-commits.csv
uv run --no-project --python 3.12 --with pyyaml==6.0.3 python study/current.py fresh-heads.csv
```

These commands make up to 25 ordinary GitHub contents requests each before retries. Anonymous rate limits apply. The first compares the pinned commits against archived SHA-256 digests. The second reads the original paths at the current default HEAD, rescans the same job and action, and retains the original branch filter. It records the returned Git blob IDs. It doesn't search for renamed jobs, changed default branches or replacement workflows. A missing match says nothing about a fix.

## Sample and evidence

* The archive is Guillaume Cardoen's [A dataset of GitHub Actions workflow histories](https://doi.org/10.5281/zenodo.20340547), version 2026-05-22, University of Mons, with Tom Mens and Alexandre Decan. The source snapshot was collected March 26, 2026. The archive metadata is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This package contains a filtered, joined and annotated subset of metadata, file digests and derived results. Original repository workflows remain at their sources.
* `study/extract.py` verifies the three Zenodo MD5 checksums, reduces the scope to at least 8,000 archived stars, and keeps the highest committer timestamp per direct, lowercase .yml or .yaml workflow path. It uses first occurrence on ties, removes deleted paths and treats a rename as deleting the old path. It verifies each selected body against its SHA-256 name. This estimates a historical checkout. Merges, clock skew and non-default branches can affect reconstruction.
* `study/snapshot/github.csv` projects repository names, licenses and stars from public GitHub search on December 25, 2026. We used four non-fork star bands covering 18,000 through 2,000,000 stars. Search results can move between pages. The 2,785 distinct names were matched case-insensitively to the archive. `study/sample.py` lists the accepted license identifiers. The filter is a metadata screen, not a legal assessment. Of 1,006 eligible matches, we took 1,000 by descending archived stars with a name tie-breaker. This excludes renamed projects and projects whose licenses GitHub couldn't classify. It is a selected sample, not the global top 1,000.
* `study/search.py` can repeat the live search in an empty directory. To build a new projection in a **separate copy** of the project, run `python3 study/sample.py data /absolute/search/directory 18000`. This replaces that copy's frozen projection and changes the study cohort. The supplied manual labels and expected results only apply to the original cohort.

| Evidence | Contents |
| --- | --- |
| `results/RaceCheck-findings.csv` | Joined review notes, pinned workflow links, digest checks and December follow-up for the 25 matches |
| `results/repositories.csv` | 1,000 repositories, March branch and stars, December license and stars |
| `results/workflows.csv` | 7,609 paths, commit IDs, Unix timestamps and 7,571 distinct content digests |
| `results/scan.jsonl` | Every file, direct and final status, site flags and model output |
| `results/sites.csv` | 161 sites, links to source revisions and independent scope checks |
| `results/exceptions.csv` | Three parse failures and a comments-only file |
| `results/models.json` | Blood witnesses and history counts |
| `results/git-replay.json` | Disposable local Git experiment |
| `results/github-recheck.csv` | Pinned content comparisons for all 25 candidates |
| `results/current-2026-12-25.csv` | Same-path follow-up at live default HEAD |
| `study/review.tsv` | Manual review notes and limits for each candidate |
| `results/summary.json` | Frozen totals, checked by `study/audit.py` |

## What the model assumes

The [GitHub concurrency documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) defines the queue by arrival time. This experiment applies the documented December behavior to March configurations. The longer queue is a comparison policy. No claim is made that it was enabled in March.

All three builds are already in flight for pushes A, B, C to the same branch. There are no extra runs. A ready event admits a job or places it on the queue. A finish event atomically publishes a successful job's revision. A waiting job starts immediately when the slot opens. The invariant checks only the **final** revision. It doesn't exclude transient regressions. Instant cancellation happens before publication. The guarded policy combines a non-dropping queue with an atomic increasing revision check. A stale publish request is ignored. No probability distribution or timing model is assumed.

`src/model.blood` uses the Blood verification library to explore states, and separately traverses histories without merging states. `study/oracle.py` permutes all six candidate events, discards invalid schedules and removes canceled completions before deduplication. It checks witness legality and minimality. `study/git_replay.py` demonstrates one longer-queue witness with real Git operations and synthetic files. The serial guard in this fixture isn't sufficient for simultaneous writers.

`src/scan.blood` looks for jobs with both needs and concurrency, plus direct invocations of actions/deploy-pages, peaceiris/actions-gh-pages and JamesIves/github-pages-deploy-action. It recognizes push triggers on an explicit default branch, lists and unrestricted pushes. Path filters require three qualifying pushes. An explicit branch can coexist with other positive patterns. Negative filters and unmatched complex patterns are unknown. Groups must be literal or use only the recognized github.repository, github.ref and github.ref_name spellings, held constant across the modeled pushes.

Workflow-level locks, job conditions, target step conditions, target job strategies, unresolved expressions and nonqualifying triggers are left outside the model. Upstream jobs are assumed successful and allowed to finish in any order. Other workflows, environments, provider behavior, branch protections, arbitrary shell code, matrix effects upstream, action internals, retries and manual approvals remain outside scope. The 23 Pages candidates all lack an explicit group. The other two illustrate pending job replacement. None of these classifications proves an incident.

The independent reader checks the same trigger, workflow gate presence, site, position, job gate, needs, conditional and policy fields. The two implementations share the same intended rules and can share blind spots. 63 files required a PyYAML reserialization before Blood parsing. That fallback isn't an independent syntax check. All 25 flagged inputs parsed directly. The four exclusions are retained. All 1,000 repositories had at least one usable workflow.

## License

Original RaceCheck code is available under the [MIT license](LICENSE). The Blood packages retain their [upstream license](pkg/LICENSE). The archive metadata retains its original attribution and terms listed above.

## Third-party code

`pkg/yaml` and `pkg/verify` are copied from [anomalyco/blood v0.0.23](https://github.com/anomalyco/blood/tree/v0.0.23/pkg). See `pkg/LICENSE` for the MIT license. The upstream source tarball had SHA-256 `0c2fd699b09525d0cae2f31167295baea5dd85db3b13fd4337db675c0cb7272c`. The tested Linux compiler archive had SHA-256 `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a`. The compiler is not redistributed.
