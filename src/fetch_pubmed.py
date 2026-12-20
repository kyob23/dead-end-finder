"""Search PubMed for negative results on a named list of drugs and cache what comes back.

build.py's own PubMed step takes the top N drugs by record count, which is right for a first
pass but can't fill in a gap. This takes an explicit list, so a later run can cover only the
drugs no earlier run reached, and writes the same {ids, papers} cache those runs produce.
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # so -I still finds the siblings
import pubmed


def main(names_path, out_path, per_drug=40):
    with open(names_path, encoding="utf-8") as f:
        groups = json.load(f)          # [[name, alias, ...], ...]
    ids, pmids = {}, set()
    for n, names in enumerate(groups, 1):
        try:
            hits = pubmed.search(names, per_drug)
        except Exception as e:
            print(f"  {names[0]}: {e}", file=sys.stderr)
            continue
        if hits:
            ids[names[0]] = hits
            pmids.update(hits)
        if n % 50 == 0:
            print(f"  {n}/{len(groups)} drugs, {len(pmids):,} papers to fetch", flush=True)
        time.sleep(0.4)                # NCBI allows 3 a second without a key; stay under it
    print(f"  searched {len(groups)}, {len(ids)} had hits, {len(pmids):,} distinct papers")

    order = sorted(pmids)
    papers = pubmed.fetch(order)          # pubmed.fetch already batches by 200 and retries
    print(f"  fetched {len(papers):,} of {len(order):,}")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"ids": ids, "papers": papers}, f)
    print(f"\n{len(papers):,} papers -> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
