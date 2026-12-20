"""Pool the hand-judged samples and print the figures the About page quotes.

One sample of 100 swings by several points either way, which is why there are three. All of
them were drawn after the sorting rules were frozen, on seeds never used while tuning them.
"""
import csv, glob, math, os, collections

def wilson(k, n):
    if not n:
        return (0.0, 0.0, 0.0)
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * p, 100 * max(0.0, c - h), 100 * min(1.0, c + h))

rows = []
here = os.path.dirname(os.path.abspath(__file__))
for path in sorted(glob.glob(os.path.join(here, "judgements-*.csv"))):
    with open(path, encoding="utf-8") as f:
        rows += list(csv.DictReader(f))

def tally(name, keep):
    sel = [r for r in rows if keep(r)]
    k = sum(1 for r in sel if r["verdict"] == "ok")
    pct, lo, hi = wilson(k, len(sel))
    print(f"  {name:34} {k:4} / {len(sel):<4} {pct:5.1f}%  ({lo:.0f}-{hi:.0f}%)")

print(f"Pooled over {len(glob.glob(os.path.join(here, 'judgements-*.csv')))} samples, "
      f"{len(rows)} records read by hand\n")
tally("Stopped trials, reason label", lambda r: r["bucket"] == "trial")
tally("Negative papers", lambda r: r["bucket"] == "paper")
tally("Missed endpoint vs posted p-value", lambda r: r["bucket"] == "completed")
tally("ALL", lambda r: True)
print("\nBy reason label (stopped trials):")
for label in sorted({r["label"] for r in rows if r["bucket"] == "trial"}):
    tally(label, lambda r, L=label: r["bucket"] == "trial" and r["label"] == L)
