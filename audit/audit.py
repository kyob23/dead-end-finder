"""Measure how often the archive's labels are right, on a sample anyone can redraw.

The point is that the accuracy number on the About page is checkable. This script draws the
same stratified sample every time from a fixed seed, pairs it with the judgements recorded in
judgements.csv, and prints the score. Anyone can re-draw the sample, disagree with a
judgement, edit the file, and get a different number.

  python3 -I audit/audit.py draw   site/hosted/dead-ends.json   # print the sample to judge
  python3 -I audit/audit.py score  site/hosted/dead-ends.json   # score it against judgements.csv
"""
import csv
import json
import math
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
JUDGEMENTS = os.path.join(HERE, "judgements.csv")
# The published figures come from this seed, which was never used while tuning the sorting
# rules. Three earlier seeds were, so scoring on those would measure the fixes, not the tool.
SEED = int(os.environ.get("AUDIT_SEED", "90210"))
PER_REASON = 8      # stopped trials, per reason label
N_PAPERS = 24
N_COMPLETED = 12


def sample(path, seed=None):
    d = json.load(open(path, encoding="utf-8"))
    T = d["trials"]
    rng = random.Random(SEED if seed is None else seed)
    by = defaultdict(list)
    for t in T:
        if t["s"] == "t":
            by[t["r"]].append(t)
    out = []
    for reason in sorted(by):
        pool = sorted(by[reason], key=lambda t: t["id"])
        out += [("trial", reason, t) for t in rng.sample(pool, min(PER_REASON, len(pool)))]
    papers = sorted([t for t in T if t["s"] == "p"], key=lambda t: t["id"])
    out += [("paper", t["r"], t) for t in rng.sample(papers, min(N_PAPERS, len(papers)))]
    comp = sorted([t for t in T if t["s"] == "c"], key=lambda t: t["id"])
    out += [("completed", t["r"], t) for t in rng.sample(comp, min(N_COMPLETED, len(comp)))]
    return out


def load_judgements():
    if not os.path.exists(JUDGEMENTS):
        return {}
    with open(JUDGEMENTS, encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def wilson(k, n):
    """95% interval, so a number from 100 records isn't read as more precise than it is"""
    if not n:
        return (0.0, 0.0)
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def cmd_draw(path):
    for kind, label, t in sample(path):
        text = t.get("why", "")
        print(f'{t["id"]}\t{kind}\t{label}\t{text[:300]}')


def cmd_score(path):
    j = load_judgements()
    rows = sample(path)
    missing = [t["id"] for _, _, t in rows if t["id"] not in j]
    if missing:
        print(f"{len(missing)} sampled records have no judgement yet: {missing[:6]}")
    buckets = defaultdict(lambda: [0, 0])
    for kind, label, t in rows:
        r = j.get(t["id"])
        if not r:
            continue
        good = r["verdict"].strip().lower() in ("ok", "correct", "y")
        for key in (kind, "all"):
            buckets[key][1] += 1
            buckets[key][0] += good
    print(f"{'bucket':<12}{'right':>7}{'of':>5}  accuracy (95% interval)")
    for key in ["trial", "paper", "completed", "all"]:
        k, n = buckets[key]
        if not n:
            continue
        lo, hi = wilson(k, n)
        print(f"{key:<12}{k:>7}{n:>5}  {k / n * 100:5.1f}%  ({lo * 100:.0f}-{hi * 100:.0f}%)")
    wrong = [(j[t["id"]]["note"], t["id"]) for _, _, t in rows
             if t["id"] in j and j[t["id"]]["verdict"].strip().lower() not in ("ok", "correct", "y")]
    if wrong:
        print("\nwhat was wrong:")
        for note, rid in wrong:
            print(f"  {rid}  {note}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "score"
    src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "site", "hosted", "dead-ends.json")
    (cmd_draw if cmd == "draw" else cmd_score)(src)
