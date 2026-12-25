# How an older build can cancel a newer deployment in GitHub Actions

I simulated three pushes to the same branch, A, B and C. A deployed, B deployed, and C's deploy job never ran. The deploy job had `cancel-in-progress: false`.

That setting protects the running job. In the default queue, another job can still replace the one waiting behind it.

I wanted to know if an **older** build could be the one to cancel the **newest**. I built a command-line tool called RaceCheck in [Blood](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and ran it over 7,609 workflow files from 1,000 open-source repositories.

Two projects, Elixir and Rancher, had the queue configuration I was looking for. I could reproduce the ordering problem locally. I didn't examine either project's deployment history.

## The five events that convinced me

Suppose I push commits A, B and C, in that order. All three builds start. Only the deploy job has a concurrency group. It waits for its build to finish.

```yaml
needs: build
concurrency:
  group: docs
  cancel-in-progress: false
```

Here's the shortest failing sequence Blood gave me for that model.

| Event | Running | Waiting | Published |
| --- | --- | --- | --- |
| A finishes building | A | — | — |
| C finishes building | A | C | — |
| B finishes building | A | B | — |
| A finishes deploying | B | — | A |
| B finishes deploying | — | — | B |

Go back to the third row. B is older than C, but B arrived at the queue later. C never gets to run.

<!-- replay -->

The [GitHub documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) explains why. Jobs are ordered by when they start waiting for the concurrency group. The order I pushed the commits doesn't decide who gets there first.

## What happens if I make the queue longer?

I tried `queue: max` with the same build order. Now C gets its turn. The publication order is A, C, B. I still end up with B.

I wanted to see this happen in Git. I created a temporary bare Git repository, disabled non-fast-forward updates and had three publishers write a one-line `index.html`. Each publisher cloned the publishing branch **after** its build was ready.

```text
publish A
publish C
publish B
final file: B
```

Git accepted all three pushes. The last commit on the publishing branch was a perfectly good descendant of the previous one. Its contents came from an older build.

In a second run I skipped B when the publishing branch already contained C. The file stayed at C. This was a controlled local Git experiment with one writer at a time. I didn't run a third-party action or deploy to GitHub Pages.

## Why I used Blood

I was curious about the [model checker that ships with Blood](https://github.com/anomalyco/blood/tree/v0.0.23/pkg/verify). I gave it a small state containing the builds still in progress, the active and waiting jobs, and the revision currently published. At each step it could finish any remaining build or complete an active publication.

This is the interesting bit of the actual checker. I used 1, 2 and 4 as bit flags for A, B and C.

```blood
if terminal(s) && s.live != 4 {
    broken.push(verify.FailureId.invariant("final", .Custom("newest build is absent")))
}
```

Blood's `verify` library found the shortest traces. I wrote a separate walk to count complete histories, because two different histories can reach the same state. Then I checked the numbers and replayed the witnesses in Python by permuting the six possible events and throwing out illegal orders.

| Publishing rule | Histories | End on A or B | C canceled |
| --- | ---: | ---: | ---: |
| Parallel writers | 90 | 60 | 0 |
| One pending job | 30 | 20 | 2 |
| Longer queue | 30 | 20 | 0 |
| Cancel running job immediately | 24 | 16 | 8 |
| Longer queue and an atomic freshness check | 30 | 0 | 0 |

Why did both queues produce 20 stale outcomes? In this model, every order of build completion has a corresponding order with the revision labels swapped. With no preference for the newest revision, any of the three can be last.

**20 out of 30 isn't a failure rate.** The model knows nothing about build durations. It starts after all three pushes, assumes the jobs succeed unless canceled, and treats publication as a single write. The cancellation experiment assumes a canceled job has made no external change. The last row assumes a single target that can atomically reject older revisions, and that C gets to run.

## Finding those jobs on GitHub

I looked for two different things. First, a job that waited on another job and had its own concurrency group. Then, as a separate experiment, direct uses of three common Pages publishing actions.

| What I looked for | Occurrences | Repositories | Matched the model |
| --- | ---: | ---: | ---: |
| Jobs with both `needs` and `concurrency` | 28 | 17 | 2 |
| Steps invoking a recognized Pages action | 133 | 109 | 23 |

The first pass actually missed both queue examples. I found them while reviewing jobs the scanner had set aside.

[Elixir's release workflow](https://github.com/elixir-lang/elixir/blob/445895c98ab7b0f6b4f6a693eb865ef0b4281e9d/.github/workflows/release.yml#L316-L321) waits for a build and a signing job, then uses a fixed group for the upload. My first pass missed the explicit `main` entry because the same branch list also contained a wildcard. A positive wildcard doesn't invalidate an explicit match.

[Rancher's chart job](https://github.com/rancher/rancher/blob/807ec3653d9208455d504ca9bf2420f2c32a3409/.github/workflows/push.yml#L76-L86) waits for its image job. Its group includes the repository and ref name. Both stay constant across three pushes to the same branch. I added support for those expressions and reran the scan.

In both cases, the question is whether the newest job can lose its waiting slot **if all three runs reach that job in the modeled order**. I don't know how often that happens, whether every build needs to be published or what additional controls the release environment applies.

The 23 Pages matches are weaker evidence. I looked for `actions/deploy-pages`, `peaceiris/actions-gh-pages` and `JamesIves/github-pages-deploy-action`. Each of the 23 workflows had a qualifying push trigger and no explicit workflow or publishing job concurrency group. That makes parallel publication worth checking. The publishing service might reject an old request. A checkout might even use the latest branch contents. The [core-js workflow](https://github.com/zloirock/core-js/blob/847bc3c63a616f89712bcb031f96466ab56fdc5e/.github/workflows/build-and-deploy-pages.yml) assembles artifacts from several branches, so the idea of a single revision representing the finished site breaks down.

I reviewed all 25 candidates and fetched each workflow at its recorded GitHub commit. All 25 matched the archive byte for byte. On December 25 I checked those same paths on GitHub's default branches, keeping the original branch filter and job name. Seventeen still matched, including both queue examples. Seven no longer matched and one path returned a 404. A changed match can mean a job moved or was renamed.

## How I picked the 1,000

I used Guillaume Cardoen's [GitHub Actions workflow histories](https://doi.org/10.5281/zenodo.20340547), collected on March 26, 2026. I kept the latest recorded change for each workflow path, accounting for deletions and renames. That's a reconstruction from history. A merge can make it differ from a checkout of the default branch.

I joined those records to a December 25 GitHub search by repository name, screened for recognized open-source licenses and ranked the matches by their March star counts. Every selected repository had at least 18,016 stars in the December search. The sample favors long-lived projects that use Actions and kept the same name. It isn't a ranking of all GitHub repositories.

Blood parsed 7,542 files directly. PyYAML rewrote another 63 into a form Blood could read. Blood and a separate Python checker agreed on the fields I checked across all 7,605 usable files. For those 63 rewrites, they shared a parser at the first step. The remaining four were three parse failures and one commented-out file. All 25 candidates came from the direct Blood pass.

I excluded workflow-level concurrency, unresolved group expressions, conditional publishing steps and other cases I couldn't model. RaceCheck doesn't follow arbitrary shell scripts or reusable workflows. An empty result tells you only what this version looked for.

## Try it

The [source and results](https://github.com/ejoliet/racecheck) are public. With Blood 0.0.23, Clang 16 or later, Python 3.12, Git and Make installed, run the small experiment first.

```sh
git clone https://github.com/ejoliet/racecheck.git
cd racecheck
make verify
./racecheck --models
./racecheck --branch main tests/publish.yml
```

`make verify` checks the frozen results and replays the local Git experiment. To rerun the archive scan, install `uv` and run `make reproduce`. The download is about 1.75 GB. The accompanying package includes the repository list, file hashes, manual review notes and the four exceptions.

The question I'm going to ask in code review is simple. **If yesterday's build arrives after today's, what stops it from becoming the version people see?**

For a site that should always serve the newest successful release, I'd give each release an ordered revision before the build starts. I'd check that revision at the point of publication, under the same lock as the write or with a conditional update. A deliberate rollback can get its own new release number.
