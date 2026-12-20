#!/usr/bin/env python3
"""Search the Dead End Finder archive: stopped cancer trials, negative-result papers
and reviewed lab reports, with every known name for each drug.

  python3 dead_ends.py search "sotorasib + cetuximab"     records matching every term
  python3 dead_ends.py drug "MK-3475"                      one drug's profile
  python3 dead_ends.py target "KRAS"                       everything that failed against a target
  python3 dead_ends.py check "vorinostat, BI-3406, ..."     verdict for each candidate
  python3 dead_ends.py check --file candidates.txt
  python3 dead_ends.py record NCT01234567                  one record in full

Add --json to any command for machine-readable output, --limit N to show more rows.
"""
import argparse
import gzip
import json
import os
import re
import sys
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DEAD_ENDS_DATA") or os.path.join(HERE, "..", "data", "dead-ends-lite.json.gz")

REASONS = {"efficacy": "Didn't work", "safety": "Safety problems", "enrollment": "Couldn't enroll",
           "business": "Business or funding", "supply": "Drug supply", "logistics": "Site or staff",
           "other": "Other reason", "unknown": "No reason given"}
NOT_FAILED = {"enrollment", "business", "supply", "logistics"}
RANK = {k: i for i, k in enumerate(REASONS)}


def nm(s):
    return re.sub(r"\s+", " ", str(s).lower()).strip()


def load():
    opener = gzip.open if DATA.endswith(".gz") else open
    with opener(DATA, "rt", encoding="utf-8") as f:
        d = json.load(f)
    T, D = d["trials"], d["drugs"]
    DN = [[nm(n) for n in g] for g in D]
    by = [[] for _ in D]
    for t in T:
        t["txt"] = nm(" ".join([t.get("t", ""), " ".join(t.get("c", [])), " ".join(t.get("k", [])),
                                " ".join(" ".join(D[g]) for g in t.get("d", []))]))
        for g in t.get("d", []):
            by[g].append(t)
    TG = [t[0] for t in d.get("targets", [])]
    byTG = [[] for _ in TG]
    for t in T:
        for i in t.get("tg", []):
            if i < len(byTG):
                byTG[i].append(t)
    return d, T, D, DN, by, TG, byTG


def terms(q):
    parts = re.split(r"\s*(?:\+|,|&|\bvs\.?\b|\bversus\b|\band\b|\bwith\b|\bplus\b)\s*", q, flags=re.I)
    return [nm(p) for p in parts if len(nm(p)) >= 2]


def starts(n, term):
    return n.startswith(term) or (" " + term) in n or ("-" + term) in n or ("(" + term) in n


def groups_for(DN, term):
    return [i for i, g in enumerate(DN) if any(n == term or (len(term) >= 3 and starts(n, term)) for n in g)]


def search(ctx, q):
    _, T, D, DN, by, TG, byTG = ctx
    info = []
    for term in terms(q):
        info.append((term, set(groups_for(DN, term)), re.compile(r"(^|[^a-z0-9])" + re.escape(term), re.I)))
    if not info:
        return [], info
    hits = [t for t in T if all(any(g in gs for g in t.get("d", [])) or rx.search(t["txt"]) for _, gs, rx in info)]
    return hits, info


def match_drug(ctx, term):
    _, T, D, DN, by, TG, byTG = ctx
    t = nm(term)
    best = -1
    for i, g in enumerate(DN):
        if by[i] and t in g and (best < 0 or len(by[i]) > len(by[best])):
            best = i
    if best < 0 and len(t) >= 4:
        for i in groups_for(DN, t):
            if by[i] and (best < 0 or len(by[i]) > len(by[best])):
                best = i
    return best


def url(t):
    if t["s"] == "p":
        return f"https://pubmed.ncbi.nlm.nih.gov/{t['id']}/"
    if t["s"] == "r":
        return ""
    return f"https://clinicaltrials.gov/study/{t['id']}"


def kind(t):
    return {"p": "Paper", "r": "Lab report", "c": "Completed, missed endpoint"}.get(
        t["s"], (t.get("st") or "Trial").capitalize())


def summary(recs):
    c = {k: 0 for k in REASONS}
    for t in recs:
        c[t["r"]] = c.get(t["r"], 0) + 1
    return {"records": len(recs), "stopped_trials": sum(t["s"] == "t" for t in recs),
            "completed_missed_endpoint": sum(t["s"] == "c" for t in recs),
            "papers": sum(t["s"] == "p" for t in recs), "lab_reports": sum(t["s"] == "r" for t in recs), "by_reason": {REASONS[k]: v for k, v in c.items() if v}}


def row(t, D):
    return {"id": t["id"], "type": kind(t), "reason": REASONS.get(t["r"], t["r"]), "year": t.get("yr", ""),
            "title": t.get("t", ""), "why": t.get("why", ""), "phase": ", ".join(t.get("ph", [])),
            "drugs": [D[g][0] for g in t.get("d", [])][:6], "url": url(t), "has_results": bool(t.get("res")),
            **({"verdict_computed": "every superiority test on a primary outcome was above p=0.05; "
                                    "no sponsor statement says the endpoint was missed"} if t.get("calc") else {})}


def order(recs):
    return sorted(recs, key=lambda t: (RANK.get(t["r"], 9), -int(t.get("yr") or 0)))


def show_rows(rows, limit):
    for r in rows[:limit]:
        why = f' — "{r["why"][:220]}"' if r["why"] else ""
        print(f'- [{r["reason"]}] {r["title"][:160]} ({r["type"]}, {r["year"] or "n.d."}{", " + r["phase"] if r["phase"] else ""}) {r["id"]}{why} {r["url"]}')
    if len(rows) > limit:
        print(f"  ...and {len(rows) - limit} more (use --limit)")


def cmd_search(ctx, a):
    d, T, D, DN, by, TG, byTG = ctx
    hits, info = search(ctx, a.query)
    rows = [row(t, D) for t in order(hits)]
    out = {"query": a.query, "matched_names": {term: sorted({n for g in gs for n in D[g]})[:12] for term, gs, _ in info},
           "summary": summary(hits), "records": rows[:a.limit]}
    if a.json:
        return print(json.dumps(out, indent=1))
    print(f'Search "{a.query}": {out["summary"]["records"]} dead ends ({out["summary"]["by_reason"]})')
    for term, names in out["matched_names"].items():
        if names:
            print(f"  '{term}' also matches: {', '.join(names)}")
    show_rows(rows, a.limit)


def cmd_drug(ctx, a):
    d, T, D, DN, by, TG, byTG = ctx
    g = match_drug(ctx, a.name)
    if g < 0:
        out = {"query": a.name, "found": False,
               "note": "No FAILURE on record. This archive holds only stopped trials and negative "
                       "papers, so it cannot tell you whether this has been tried: trials that "
                       "finished and trials still running are not in it. Search ClinicalTrials.gov "
                       "and PubMed directly to find out.",
               "clinicaltrials": "https://clinicaltrials.gov/search?cond=cancer&intr=" + quote(a.name),
               "pubmed": "https://pubmed.ncbi.nlm.nih.gov/?term=" + quote(f'"{a.name}" AND cancer')}
        return print(json.dumps(out, indent=1) if a.json else out["note"])
    recs = order(by[g])
    conds = {}
    for t in recs:
        for c in set(t.get("c", [])):
            conds[c] = conds.get(c, 0) + 1
    partners = {}
    for t in recs:
        for x in t.get("d", []):
            if x != g:
                partners[D[x][0]] = partners.get(D[x][0], 0) + 1
    out = {"drug": D[g][0], "other_names": D[g][1:40], "summary": summary(recs),
           "stopped_not_failed": sum(t["s"] == "t" and t["r"] in NOT_FAILED for t in recs),
           "top_conditions": sorted(conds.items(), key=lambda kv: -kv[1])[:8],
           "often_paired_with": sorted(partners.items(), key=lambda kv: -kv[1])[:8],
           "records": [row(t, D) for t in recs[:a.limit]]}
    if a.json:
        return print(json.dumps(out, indent=1))
    print(f'{out["drug"]}: {out["summary"]["records"]} dead ends ({out["summary"]["by_reason"]})')
    if out["other_names"]:
        print("Also known as: " + ", ".join(out["other_names"][:20]))
    print(f'Stopped for reasons unrelated to whether it worked: {out["stopped_not_failed"]}')
    print("Most tested in: " + "; ".join(f"{c} ({n})" for c, n in out["top_conditions"]))
    if out["often_paired_with"]:
        print("Often paired with: " + "; ".join(f"{c} ({n})" for c, n in out["often_paired_with"]))
    show_rows(out["records"], a.limit)


def parse_list(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for part in re.split(r"[;,\t|]", line):
            part = re.sub(r"^\s*\d+[.)]\s*", "", part).strip()
            if part and not re.fullmatch(r"[-+]?\d*\.?\d+(e-?\d+)?%?", part, re.I) and part.lower() not in out:
                out.append(part.lower())
    return out[:300]


def cmd_check(ctx, a):
    d, T, D, DN, by, TG, byTG = ctx
    text = open(a.file, encoding="utf-8").read() if a.file else (a.names or "")
    res = []
    for term in parse_list(text):
        g = match_drug(ctx, term)
        if g < 0:
            res.append({"candidate": term, "verdict": "No failure on record", "matched": None, "failed": 0, "stopped_not_failed": 0, "all": 0})
            continue
        recs = by[g]
        fail = sum(t["r"] in ("efficacy", "safety") for t in recs)
        unf = sum(t["s"] == "t" and t["r"] in NOT_FAILED for t in recs)
        v = "Failed before" if fail else "Stopped, not failed" if unf else "Stopped, reason unclear"
        res.append({"candidate": term, "verdict": v, "matched": D[g][0], "failed": fail, "stopped_not_failed": unf, "all": len(recs)})
    rank = {"Failed before": 0, "Stopped, not failed": 1, "Stopped, reason unclear": 2, "No failure on record": 3}
    res.sort(key=lambda r: (rank[r["verdict"]], -r["failed"], -r["all"]))
    if a.json:
        return print(json.dumps(res, indent=1))
    print("candidate\tverdict\tmatched drug\tdidn't work or unsafe\tstopped, not failed\tall dead ends")
    for r in res:
        print(f'{r["candidate"]}\t{r["verdict"]}\t{r["matched"] or ""}\t{r["failed"]}\t{r["stopped_not_failed"]}\t{r["all"]}')


def cmd_target(ctx, a):
    d, T, D, DN, by, TG, byTG = ctx
    want = nm(a.name)
    hits = [i for i, n in enumerate(TG) if nm(n) == want] or [i for i, n in enumerate(TG) if want in nm(n)]
    if not hits:
        close = sorted(TG, key=lambda n: 0 if want[:3] in nm(n) else 1)[:12]
        out = {"query": a.name, "found": False, "known_targets": close,
               "note": "No target of that name. Targets are matched by pattern, not a curated field."}
        return print(json.dumps(out, indent=1) if a.json else out["note"] + " Known: " + ", ".join(close))
    i = hits[0]
    recs = order(byTG[i])
    drugs = {}
    for t in recs:
        for g in t.get("d", []):
            drugs[D[g][0]] = drugs.get(D[g][0], 0) + 1
    conds = {}
    for t in recs:
        for c in set(t.get("c", [])):
            conds[c] = conds.get(c, 0) + 1
    out = {"target": TG[i], "summary": summary(recs),
           "drugs_most_often_tried": sorted(drugs.items(), key=lambda kv: -kv[1])[:10],
           "top_conditions": sorted(conds.items(), key=lambda kv: -kv[1])[:8],
           "records": [row(t, D) for t in recs[:a.limit]],
           "caveat": "trials have no target field; these were found by pattern in the title, keywords, conditions and drug names"}
    if a.json:
        return print(json.dumps(out, indent=1))
    print(f'{out["target"]}: {out["summary"]["records"]} dead ends ({out["summary"]["by_reason"]})')
    print("Drugs most often tried: " + "; ".join(f"{k} ({v})" for k, v in out["drugs_most_often_tried"]))
    print("Most tested in: " + "; ".join(f"{k} ({v})" for k, v in out["top_conditions"]))
    show_rows(out["records"], a.limit)
    print(f'NOTE: {out["caveat"]}')


def cmd_record(ctx, a):
    d, T, D, DN, by, TG, byTG = ctx
    t = next((t for t in T if str(t["id"]).lower() == a.id.lower()), None)
    if not t:
        return print(f"No record {a.id}")
    out = row(t, D)
    out.update({k: t[k] for k in ("c", "sp", "n", "res", "tried", "wy") if t.get(k) is not None})
    print(json.dumps(out, indent=1, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("search", "drug", "target", "check", "record"):
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true")
        p.add_argument("--limit", type=int, default=15)
        if name == "search":
            p.add_argument("query")
        elif name in ("drug", "target"):
            p.add_argument("name")
        elif name == "check":
            p.add_argument("names", nargs="?")
            p.add_argument("--file")
        else:
            p.add_argument("id")
    a = ap.parse_args()
    ctx = load()
    print(f"[archive built {ctx[0]['built']}]", file=sys.stderr)
    {"search": cmd_search, "drug": cmd_drug, "target": cmd_target,
     "check": cmd_check, "record": cmd_record}[a.cmd](ctx, a)


if __name__ == "__main__":
    main()
