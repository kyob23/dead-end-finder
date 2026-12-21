# Machine-readable endpoints

Three static JSON files, served over HTTPS with `access-control-allow-origin: *`, so they can be
fetched from a browser, a notebook or another system with no key and no sign-up.

| URL | What it is |
|---|---|
| `https://kyob23.github.io/dead-end-finder/api/targets.json` | 83 targets with UniProt accessions (28 KB) |
| `https://kyob23.github.io/dead-end-finder/api/drugs.json` | 1,140 drugs with ChEMBL ids and InChIKeys (248 KB) |
| `https://kyob23.github.io/dead-end-finder/dead-ends.json` | the whole archive, 16,095 records (10.8 MB) |

## Start at the target, not the drug

If you are generating or simulating novel molecules, matching on a drug name will nearly always
miss: a compound your model just proposed has never been in a trial under any name. The join that
works is the **target**. "Has anything against this protein already failed in this cancer, and did
it fail because it did not work or because it was toxic?" is answerable, and it is the question
worth asking before committing compute.

```python
import urllib.request, json
B = "https://kyob23.github.io/dead-end-finder/api/"
targets = json.load(urllib.request.urlopen(B + "targets.json"))["targets"]

by_uniprot = {}
for t in targets:
    for acc in ([t["uniprot"]] if isinstance(t.get("uniprot"), str) else t.get("uniprot") or []):
        by_uniprot[acc] = t

hit = by_uniprot.get("P01116")              # KRAS
print(hit["target"], hit["records"], hit["by_reason"])
# KRAS 103 {'business': 34, 'enrollment': 27, 'efficacy': 18, 'safety': 5, ...}
```

**Read `by_reason` before concluding anything.** In that example 18 of 103 records stopped for
efficacy and 5 for safety — but 34 stopped for business reasons and 27 could not enrol. Those are
not dead ends. They are trials that never answered the question, which usually means the target is
still open rather than closed.

## Fields

**targets.json** — `target`, `kind`, `records`, `by_reason` (counts per reason label), and for
gene products `uniprot`, `uniprot_id`, `protein`. Protein families (MEK, FGFR, JAK, PI3K, AKT,
CDK4/6, VEGFR …) instead carry `family`, a list of `{gene, uniprot, uniprot_id, protein}`, and
`uniprot` as a list of accessions. 53 of 83 resolve to a UniProt entry; the rest are families or
concepts like "Angiogenesis" and "Microtubule" that have no single accession.

**drugs.json** — `name`, `aliases`, `records`, and where ChEMBL's preferred name matches exactly,
`chembl_id`, `inchikey`, `smiles`, `max_phase`, `atc`. 646 of 1,140 resolve. Only drugs with three
or more records are looked up; below that an entry is usually a lab code ChEMBL has never heard of.

**dead-ends.json** — the full archive behind the site. `drugs` is the alias table that record
`d` indexes point into, `targets` the same for `tg`, and `trials` holds every record: `s` is the
source (`t` stopped trial, `c` completed-missed-endpoint, `p` paper), `r` the reason label, `why`
the sponsor's own words.

## Two things to carry through to your users

**An empty result is not a green light.** It means nothing is on record here. Most negative
results are never published at all, so absence of evidence is close to meaningless.

**The reason labels are 89% right, and the error is not spread evenly.** Seven of the eight score
88–100%; `other` scores 63% and should be treated as unread. `why` carries the sponsor's exact
words, so show those rather than the label wherever a person will read the output. The method and
all 300 judgements are in `audit/`.

Data from ClinicalTrials.gov and PubMed. Identifiers from UniProt and ChEMBL.
