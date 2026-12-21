# dead-ends.json — field reference

The whole archive, one file, ~10.8 MB:
`https://kyob23.github.io/dead-end-finder/dead-ends.json`

Served with `access-control-allow-origin: *`, so it can be fetched from a browser, a notebook or
an agent with no key and no sign-up. The keys are short because the file is downloaded by every
visitor; this page is the legend.

## Top level

| Key | Type | What it is |
|---|---|---|
| `built` | string | ISO date the file was generated |
| `trials` | array | every record (16,095). "Trials" is historical — papers are in here too |
| `drugs` | array of arrays | the drug table. `drugs[i]` is one drug's names, preferred name first |
| `aka` | object | alias → index into `drugs`, for lookup by any known name |
| `pmDrugs` | array | indexes of the drugs that were searched in PubMed |
| `targets` | array | the target table that record `tg` indexes point into |
| `wide` | array | indexes of drugs in such wide use that their dead ends say little (chemo backbones) |

## A record in `trials`

Every record has all of these:

| Key | Type | Meaning |
|---|---|---|
| `s` | string | source: `t` stopped trial · `c` completed but missed its endpoint · `p` paper |
| `id` | string | NCT number (`t`, `c`) or PMID (`p`) |
| `t` | string | title |
| `st` | string | registry status: `TERMINATED`, `WITHDRAWN`, `SUSPENDED`, `COMPLETED`, `Published` |
| `why` | string | **the sponsor's or author's own words.** Quote this, not the label |
| `r` | string | reason label — see below |
| `ph` | array | phases, e.g. `["Phase 2", "Phase 3"]`. Empty for most papers |
| `yr` | string | start year (trials) or publication year (papers) |
| `sp` | string | sponsor (trials) or journal (papers) |
| `n` | number | participants enrolled. **0 means nobody was ever dosed** |
| `c` | array | conditions, as the registry words them |
| `k` | array | normalised cancer keywords, for grouping |
| `d` | array | indexes into `drugs` |
| `fs` | string | date this record first appeared here |

Sometimes present:

| Key | On | Meaning |
|---|---|---|
| `res` | 5,137 records | posted results: `o` outcomes, `ae` adverse events, `lim` limitations |
| `tg` | 3,175 records | indexes into `targets` |
| `calc`, `pmin`, `ntest` | the 686 `c` records | whether significance was computed, the smallest primary p-value, and how many primary endpoints were tested |

## Reason labels (`r`)

`efficacy` · `safety` · `enrollment` · `business` · `supply` · `logistics` · `other` · `unknown`

**Only `efficacy` and `safety` are evidence against a drug.** `enrollment`, `business`, `supply`
and `logistics` mean the trial ended for reasons unrelated to whether the drug worked — 9,810 of
the 15,132 stopped trials (65%) are in that group, and those ideas were never tested.

**The labels are 89% accurate**, measured by hand on 300 records drawn after the rules were frozen
(95% CI 85–92). Seven of the eight labels score 88–100%. **`other` scores 63% and should be treated
as unread** — go by `why`. The method and all 300 judgements are in [`audit/`](audit/).

## Two things to carry through to your users

**An empty result is not a green light.** It means nothing is on record here. Most negative
results are never published, so absence of evidence is close to meaningless.

**A stopped trial is not a failed drug.** Check `r` before saying anything failed.

## Smaller files

If you do not need all 16,095 records, [`api/`](api/) has `targets.json` (28 KB) and `drugs.json`
(248 KB) with UniProt accessions, ChEMBL ids and per-reason counts already aggregated.

## Worked example

```python
import urllib.request, json
d = json.load(urllib.request.urlopen("https://kyob23.github.io/dead-end-finder/dead-ends.json"))
names = {n.lower(): i for i, g in enumerate(d["drugs"]) for n in g}

i = names["sotorasib"]
hits = [r for r in d["trials"] if i in r["d"]]
hard = [r for r in hits if r["r"] in ("efficacy", "safety")]
print(len(hits), "records,", len(hard), "of them evidence against the drug")
for r in hard:
    print(f'  {r["id"]} {r["r"]}: {r["why"]}')
```
