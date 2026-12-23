"""Make the compact archive the Claude skill and connector read.

  python3 export_lite.py site/dead-ends.json
writes skills/dead-end-finder/data/dead-ends-lite.json.gz and connector/data/dead-ends-lite.json.gz
"""
import gzip, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP = ("s", "id", "t", "r", "why", "yr", "st", "ph", "c", "k", "d", "sp", "n", "res", "tg")

def main(src):
    with open(src, encoding="utf-8") as f:
        d = json.load(f)
    lite = {"built": d["built"], "drugs": d["drugs"], "targets": d.get("targets", []), "trials": [{k: t[k] for k in KEEP if t.get(k) not in (None, "", [])} for t in d["trials"]]}
    a = os.path.join(HERE, "skills", "dead-end-finder", "data", "dead-ends-lite.json.gz")
    os.makedirs(os.path.dirname(a), exist_ok=True)
    with gzip.open(a, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(lite, f, separators=(",", ":"), ensure_ascii=False)
    b = os.path.join(HERE, "connector", "data", "dead-ends-lite.json.gz")
    os.makedirs(os.path.dirname(b), exist_ok=True)
    shutil.copyfile(a, b)
    print(f"{len(lite['trials']):,} records -> {a} ({os.path.getsize(a)/1e6:.1f} MB) and {b}")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "site", "dead-ends.json"))
