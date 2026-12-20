# How the accuracy figure was measured

300 records read one by one and marked right or wrong against what the source actually says.

Three samples of 100, each 8 records from every reason label, 24 papers and 12 missed-endpoint
trials. All three were drawn **after** the sorting rules were frozen, on seeds never used while
tuning them, and judged before anything else was changed. Earlier samples were used to find and
fix mistakes, so scoring on those same records would have measured the fixes, not the tool.

Result: **268 / 300 (89%, 95% CI 85-92)**. The error is not spread evenly — seven of the eight
reason labels score 88-100%, while `other` scores 63%.

## Reproduce it

    python3 audit/audit.py draw site/dead-ends.json          # seed 90210 by default
    AUDIT_SEED=11235 python3 audit/audit.py draw ...          # the three published samples
    python3 audit/pooled.py                                   # pool the judgements files

The judgements files carry one row per record: id, bucket, label, verdict, and for every record
marked wrong, a note saying why. Disagree with any of them and get your own number.

Seeds used for the published figure: 11235, 86420, 59049.
Seeds used earlier, while tuning (do not reuse for a fresh measurement): 20261220, 777, 31337,
90210, 4242, 8080, 19283, 55512, 7777, 61803.
