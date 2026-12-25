"""Build the standalone article from Markdown and checked evidence."""

import csv
import json
from html import escape
from pathlib import Path

import markdown
from audit import rows
from oracle import schedules


def frames(mode):
    # Use the same build order for each policy, holding A active until both arrive.
    trace = ["ready A", "ready C", "ready B", "finish A"]
    if mode != "single":
        trace.append("finish C")
    trace.append("finish B")
    final, loss = schedules(mode)[tuple(trace)]
    events = [
        ("—", "—", "—", "A, B and C are building. C is the newest commit."),
        ("A", "—", "—", "A finishes building and takes the deployment slot."),
        ("A", "C", "—", "C finishes building next and waits for A."),
    ]
    if loss:
        events.extend(
            [
                (
                    "A",
                    "B",
                    "—",
                    "B replaces C in the only waiting slot. C is canceled.",
                ),
                ("B", "—", "A", "A publishes. B starts deploying."),
                ("—", "—", "B", "B publishes. C never ran."),
            ]
        )
    else:
        events.extend(
            [
                ("A", "C, B", "—", "B joins behind C. Both jobs keep their places."),
                ("C", "B", "A", "A publishes. C starts deploying."),
                ("B", "—", "C", "C publishes. B starts deploying."),
                (
                    "—",
                    "—",
                    final,
                    "The target refuses B. C stays live."
                    if final == "C"
                    else "B publishes after C. The older revision wins.",
                ),
            ]
        )
    assert events[-1][2] == final
    return events


def evidence():
    notes = {
        x["repo"]: x for x in csv.DictReader(open("study/review.tsv"), delimiter="\t")
    }
    current = {x["repo"]: x for x in rows("current-2026-12-25.csv")}
    items = []
    for s in sorted(
        rows("sites.csv"),
        key=lambda x: (x["action"] != "dependent-job", x["repo"].lower()),
    ):
        if s["verdict"] != "counterexample":
            continue
        repo = s["repo"]
        c = current[repo]
        label = (
            "Path unavailable"
            if c["content"] == "unavailable"
            else "Still matched"
            if s["model"] in c["policy"].split(",")
            else "No longer matched"
        )
        cat = "Queue" if s["action"] == "dependent-job" else "Pages"
        items.append(f"""<details data-kind="{cat}"><summary><span>{cat}</span><b>{escape(repo)}</b><small>{label}</small></summary>
        <p>{escape(notes[repo]["evidence"])} {escape(notes[repo]["limit"])}</p>
        <p><a href="{escape(s["url"])}" target="_blank" rel="noopener">Pinned workflow</a> · <code>{escape(s["job"])}</code></p></details>""")
    assert len(items) == 25
    return "\n".join(items)


root = Path("study")
md = Path("RaceCheck.md").read_text()
title = md.splitlines()[0][2:]
article = markdown.markdown(md[md.index("\n") :], extensions=["fenced_code", "tables"])
article = article.replace("<table>", '<div class="tablewrap"><table>').replace(
    "</table>", "</table></div>"
)
page = (root / "article.html").read_text()
article = article.replace("<!-- replay -->", (root / "replay.html").read_text())
assert article.count('id="lab"') == 1
data = {k: frames(k) for k in ["single", "max", "guarded-max"]}
page = (
    page.replace("@@TITLE@@", escape(title))
    .replace("@@BODY@@", article)
    .replace("@@EVIDENCE@@", evidence())
    .replace("@@FRAMES@@", json.dumps(data))
)
Path("RaceCheck.html").write_text(page)
