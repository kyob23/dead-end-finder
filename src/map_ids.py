"""Attach standard identifiers to the archive so other systems can join on it.

A simulation or generative-chemistry platform does not think in drug names. It thinks in UniProt
accessions for proteins and ChEMBL IDs or InChIKeys for compounds. Matching on a string like
"Regorafenib" is fragile, and for a novel molecule it fails outright — which is exactly the case
those platforms care about. So the useful join is at the target: "has anything against this
protein already failed in this cancer, and did it fail for efficacy or for toxicity?"

Writes api/targets.json and api/drugs.json beside the site.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import targets as T

UA = {"User-Agent": "dead-end-finder/0.2 (research tool; identifier mapping)"}
# these aren't gene products, so they have no UniProt entry
NOT_A_PROTEIN = {"DNA", "cytoskeleton", "metabolism"}

# Only look up drugs with at least this many records. A one-record entry is usually a lab code
# that ChEMBL has never heard of, and the useful join for a novel molecule is the target anyway.
MIN_RECORDS = 3

# Several entries are protein families rather than single genes, and they are the ones a
# simulation is most likely to be working on: a model with a MEK1 structure should match a
# trial that called the target "MEK". Map each to its members so the join still lands.
FAMILIES = {
    "MEK": ["MAP2K1", "MAP2K2"],
    "ERK": ["MAPK1", "MAPK3"],
    "NTRK": ["NTRK1", "NTRK2", "NTRK3"],
    "FGFR": ["FGFR1", "FGFR2", "FGFR3", "FGFR4"],
    "VEGF / VEGFR": ["VEGFA", "KDR", "FLT1", "FLT4"],
    "PDGFR": ["PDGFRA", "PDGFRB"],
    "JAK": ["JAK1", "JAK2", "JAK3", "TYK2"],
    "PI3K": ["PIK3CA", "PIK3CB", "PIK3CD", "PIK3CG"],
    "AKT": ["AKT1", "AKT2", "AKT3"],
    "CDK4/6": ["CDK4", "CDK6"],
    "CDK": ["CDK1", "CDK2", "CDK4", "CDK6", "CDK9"],
    "HDAC": ["HDAC1", "HDAC2", "HDAC3", "HDAC6"],
    "PARP": ["PARP1", "PARP2"],
    "BCL-2": ["BCL2", "BCL2L1"],
    "IGF-1R": ["IGF1R"],
    "TGF-beta": ["TGFB1", "TGFBR1", "TGFBR2"],
    "Aurora kinase": ["AURKA", "AURKB"],
    "PD-1 / PD-L1": ["PDCD1", "CD274"],
    "HER2": ["ERBB2"], "HER3": ["ERBB3"], "EGFR": ["EGFR"],
}


def get(url, tries=4):
    req = urllib.request.Request(url, headers=UA)
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            if n == tries - 1:
                print(f"    gave up: {e}", file=sys.stderr)
                return None
            time.sleep(1.5 * (n + 1))


def uniprot(symbol):
    """The reviewed human entry for a gene symbol, if there is exactly one obvious match."""
    q = f"gene:{symbol} AND organism_id:9606 AND reviewed:true"
    url = ("https://rest.uniprot.org/uniprotkb/search?query=" + urllib.parse.quote(q)
           + "&fields=accession,id,protein_name,gene_names&size=5&format=json")
    d = get(url) or {}
    for r in d.get("results", []):
        genes = {g.get("geneName", {}).get("value", "").upper() for g in r.get("genes", [])}
        syns = {s.get("value", "").upper() for g in r.get("genes", []) for s in g.get("synonyms", [])}
        if symbol.upper() in genes | syns:
            name = (((r.get("proteinDescription") or {}).get("recommendedName") or {})
                    .get("fullName") or {}).get("value", "")
            return {"uniprot": r["primaryAccession"], "uniprot_id": r.get("uniProtkbId", ""),
                    "protein": name}
    return None


def chembl(name):
    """ChEMBL id and InChIKey for a drug name, when the preferred name matches exactly."""
    url = ("https://www.ebi.ac.uk/chembl/api/data/molecule/search?q="
           + urllib.parse.quote(name) + "&format=json&limit=5")
    d = get(url, tries=3) or {}
    want = re.sub(r"[^a-z0-9]", "", name.lower())
    for m in d.get("molecules", []):
        pref = m.get("pref_name") or ""
        if re.sub(r"[^a-z0-9]", "", pref.lower()) == want:
            st = m.get("molecule_structures") or {}
            return {"chembl_id": m.get("molecule_chembl_id"),
                    "inchikey": st.get("standard_inchi_key"),
                    "smiles": st.get("canonical_smiles"),
                    "max_phase": m.get("max_phase"),
                    "atc": m.get("atc_classifications") or []}
    return None


def main(site_json, out_dir):
    with open(site_json, encoding="utf-8") as f:
        data = json.load(f)
    drugs, trials = data["drugs"], data["trials"]
    tnames = [t[0] for t in T.TARGETS]

    # ---- targets
    counts, by_reason = {}, {}
    for r in trials:
        for gi in (r.get("tg") or []):
            counts[gi] = counts.get(gi, 0) + 1
            by_reason.setdefault(gi, {})
            k = r.get("r") or r.get("s")
            by_reason[gi][k] = by_reason[gi].get(k, 0) + 1
    out_t = []
    for i, (name, kind, _) in enumerate(T.TARGETS):
        if counts.get(i, 0) == 0:
            continue
        rec = {"target": name, "kind": kind, "records": counts[i],
               "by_reason": by_reason.get(i, {})}
        if kind not in NOT_A_PROTEIN:
            members = FAMILIES.get(name)
            if members:
                found = []
                for sym in members:
                    u = uniprot(sym)
                    if u:
                        found.append({"gene": sym, **u})
                    time.sleep(0.25)
                if found:
                    rec["family"] = found
                    rec["uniprot"] = [x["uniprot"] for x in found]
            else:
                u = uniprot(name)
                if u:
                    rec.update(u)
                time.sleep(0.25)
        out_t.append(rec)
        got = rec.get("uniprot") or "(no UniProt match)"
        print(f"  target {len(out_t)}: {name} -> {got}", flush=True)

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "targets.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": data.get("built", ""), "count": len(out_t), "targets": out_t}, f, indent=1)
    print(f"  wrote targets.json ({len(out_t)})", flush=True)

    # ---- drugs
    dcount = {}
    for r in trials:
        for gi in (r.get("d") or []):
            dcount[gi] = dcount.get(gi, 0) + 1
    out_d, n = [], 0
    for i, names in enumerate(drugs):
        if not names or dcount.get(i, 0) < MIN_RECORDS:
            continue
        n += 1
        rec = {"name": names[0], "aliases": names[1:], "records": dcount[i]}
        c = chembl(names[0])
        if c:
            rec.update(c)
        out_d.append(rec)
        if n % 100 == 0:
            hit = sum(1 for x in out_d if x.get("chembl_id"))
            print(f"  drug {n}: {hit:,} matched in ChEMBL so far", flush=True)
        time.sleep(0.15)

    with open(os.path.join(out_dir, "drugs.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": data.get("built", ""), "count": len(out_d), "drugs": out_d}, f)
    tm = sum(1 for x in out_t if x.get("uniprot"))
    cm = sum(1 for x in out_d if x.get("chembl_id"))
    print(f"\ntargets: {tm}/{len(out_t)} have a UniProt accession")
    print(f"drugs:   {cm:,}/{len(out_d):,} have a ChEMBL id")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
