# Dead End Finder

Check whether a cancer drug, combination or target has already hit a dead end before spending
time on it. One searchable archive of what did **not** work:

- **15,132 stopped cancer trials** from ClinicalTrials.gov, each with the sponsor's own words on
  why it stopped, sorted into eight reasons
- **686 completed trials** that posted statistics and missed a primary efficacy endpoint
- **277 published papers** whose conclusion is that a drug did not work

Why it exists: new trials cite a median of two earlier trials of the same treatment, however many
exist, and that does not improve as more accumulate (Robinson & Goodman, *Ann Intern Med* 2011).
Of terminated trials, 72% have primary outcome data on ClinicalTrials.gov but only 22% in the
literature, and 68% stopped for reasons other than the data — of which only 14% were ever
published (Williams et al., *PLoS ONE* 2015). So most of this is invisible at the point where the
next trial is designed.

**63% of stopped cancer trials never tested the drug at all.** They ran out of money, could not
recruit, or lost their site. A drug in that pile is not a dead end — it is an open question.

## Licence

The code and the compiled archive in this repository are MIT licensed (see `LICENSE`).

That covers this project's own work. The underlying records come from elsewhere and keep their
own terms: trial records are from ClinicalTrials.gov, a US government source in the public
domain, and the paper entries hold short quoted sentences from PubMed abstracts whose articles
remain under their publishers' copyright. Cite the original record or paper, not this project,
when the source is what matters.

## Use it inside Claude

Install the skill in Claude Code:

```
/plugin install dead-end-finder --marketplace kyob23/dead-end-finder
```

Then ask Claude whether a drug, combination or candidate list has already hit a dead end. The
skill carries its own offline copy of the archive, so it works without network access.

## Using it from code or an AI assistant

The site loads its data after the page opens, so fetching the HTML alone shows you nothing. Fetch
the JSON instead — it is CORS-open and needs no key.

- [`SCHEMA.md`](SCHEMA.md) — what every key in `dead-ends.json` means
- [`llms.txt`](llms.txt) — a short orientation for AI agents, at the site root
- [`api/`](api/) — smaller pre-aggregated files for targets and drugs
- [`connector/`](connector/) — an MCP server giving an assistant five read-only tools
- In the site's Export menu, **Copy for AI** copies any filtered view as a prompt-ready block,
  with the caveats about stopped-vs-failed included so a model cannot skip them.

## Accuracy

Measured, not asserted: 300 records read by hand across three samples, each drawn after the
sorting rules were frozen on seeds never used while tuning them. **268 of 300 (89%)**. The error
is not spread evenly — seven of the eight reason labels score 88–100%, while "something else"
scores 63% and should be treated as unread. Every record shows the sponsor's own words.

The samples, every judgement with a note on why, and the scoring script are in `audit/` in the
source repository, so you can redraw and get your own number.

## An empty result is not a green light

If nothing comes back, that means nothing is on record here — not that the idea is safe. Most
negative results are never published at all.

## Running it

A single HTML page plus one JSON file. Open `index.html`, or serve the folder.
