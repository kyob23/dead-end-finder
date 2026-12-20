---
name: dead-end-finder
description: Check whether a cancer drug, combination or target has already hit a dead end (stopped clinical trials, negative-result papers) before proposing or testing it. Use for drug repurposing ideas, candidate lists from screens or models, combination ideas, or "has anyone tried X in Y cancer".
---

# Dead End Finder

An offline archive of what didn't work in cancer research:

- every interventional cancer trial on ClinicalTrials.gov that was terminated, withdrawn or suspended, with the sponsor's stated reason and, where posted, the results (primary outcomes, statistics, serious adverse events, limitations)
- cancer trials that **ran to the end** and missed their primary endpoint. ClinicalTrials.gov has no "endpoint met" field, so this verdict is computed here: a trial counts only when every superiority test it posted on a primary outcome came back above p=0.05. Say so when you cite one — nobody stated it. Four in five completed trials post no statistics and can't be judged, so this is a floor
- PubMed papers whose abstracts say a drug didn't work or wasn't safe, with the sentence that says so
- drug names merged across brand names, generic names and lab codes, so `MK-3475`, `Keytruda` and `pembrolizumab` find the same records
- about 80 drug targets (KRAS, EGFR, PD-1, BCMA…), found by pattern in each record's title, keywords, conditions and drug names. Trials carry no target field, so a target page is a good search rather than a curated list: say that when you cite one

The archive's build date prints on every run. Lab reports that researchers log on the Dead End Finder page are not in this offline copy.

## How to use it

Run the script with Python 3 (no packages needed):

```bash
python3 scripts/dead_ends.py drug "MK-3475"                    # one drug: counts by reason, other names, cancers, partners, records
python3 scripts/dead_ends.py target "KRAS"                     # one target: which drugs were tried against it and what happened
python3 scripts/dead_ends.py search "sotorasib + cetuximab"    # records matching every term (drugs, genes, cancers, words)
python3 scripts/dead_ends.py check "vorinostat, BI-3406, ..."   # verdict for each candidate in a list
python3 scripts/dead_ends.py check --file candidates.txt       # a list in a file; scores and extra columns are ignored
python3 scripts/dead_ends.py record NCT00487552                # one record in full, with posted results
```

Add `--json` for structured output and `--limit N` to show more records.

## How accurate is it

Accuracy is measured, not asserted: **300 records across three samples** were read by hand,
each sample drawn after the sorting rules were frozen on a seed never used while tuning them.
268 were right (90% of trial reason labels, 82% of papers, 100% of missed-endpoint verdicts).
The error is not spread evenly. Seven of the eight reason labels score 88-100%. The eighth,
**`other`, scores 63%** — it is where a record lands when nothing recognisable is in the
sponsor's note, and about a third of it states a reason the archive already has a name for.
So treat an `other` label as unread, and always quote the sponsor's own words rather than the
label. For papers, distrust results about contrast agents, vaccines or other non-cancer drugs,
and findings about a biomarker or a subgroup rather than the drug: those are the usual misses.
All three samples, the judgements and the scoring script are in the project's `audit/` folder.

## Workflow

1. When the person names a drug, combination or candidate list, run `drug`, `search` or `check` before giving an opinion on the idea.
2. For each record that matters, read the quoted reason. Reasons were sorted by keywords and can be wrong. Run `record <id>` when the reason is vague and results were posted (`has_results: true`), and judge from the outcomes and p-values.
3. Separate two kinds of dead end in your answer:
   - **Didn't work or unsafe** (efficacy, safety): evidence against the idea, in that setting.
   - **Stopped, not failed** (enrollment, business, supply, site or staff): the idea was never properly tested. These can be reasons to try again, not to give up.
4. Say what setting each record covers (cancer type, phase, combination partner, line of therapy). A failure in one setting doesn't settle another.
5. Give each record's link so the person can check it.

## What to say about gaps

**An empty result is not a green light, and this is the easiest way to misuse the archive.** It holds only trials that were stopped and papers reporting a drug didn't work — about 15,000 records, against more than 100,000 interventional cancer trials registered. Trials that finished, and trials still running, are not in it at all. So finding nothing means no *failure* is on record. It does not mean the idea is untested, and it is not evidence for trying it.

When a search comes back empty, say that plainly and point the person to ClinicalTrials.gov and PubMed to find out whether it has been done. Most lab-stage failures are never published or registered anywhere, so those are invisible too.

This is a research aid, not medical advice. If the person seems to be a patient, encourage them to talk with their care team.
