# data/generators/

A seeded generator for synthetic alumni data. The same seed always gives the same data.

```powershell
python -m data.generators                       # write CSV files to data/generated/
python -m data.generators --load                # also load into the database (tables must exist)
python -m data.generators --load --replace      # empty the generator's tables first
python -m data.generators --seed 7 --alumni 1000 --duplicate-rate 0.1
```

The default is 5,000 alumni rows, 5% of them planted duplicates, plus 1% "lookalikes" (different people with the same name, to catch over-merging).

**The answer key** is written to `duplicate_truth.csv` and `lookalike_truth.csv` next to the table files. It is never loaded into the database, so the dedupe agent cannot read it.

Planted duplicate types: `nickname`, `typo` (in the last name), `email_change`, `moved`, `name_change` (new last name, old one kept as `former_last_name`), and `missing_fields`. A duplicate can have one to three of these. Gifts and event attendance are split across the two records, like in a real office.

Files: `constants.py` (fixed lists), `generate.py` (the data and the answer key), `output.py` (CSV writer and database loader).
