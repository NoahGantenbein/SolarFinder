# Notebooks: the pipeline behind the app

Run them from this folder, in an environment built from `requirements.txt` in this folder (Python 3.12), in this order:

| Order | Notebook | What it does | Reads | Writes |
|---|---|---|---|---|
| 1 | `01_raw_data_retrieval.ipynb` | Lists the 21 open data sources, checks the files against their recorded fingerprints (or downloads them again), unpacks the archives | `data/raw/`, `reference/` | `data/raw/` (only when downloading), `data/unpacked/` |
| 2 | `02_feature_engineering.ipynb` | Cleans and types the sources, links them over the building, builds the target and the 55 features at each reference date (31 Dec 2019 to 2024) and for today's stock (reference year 2026), checks the table against the project run | `data/raw/`, `data/unpacked/`, `reference/` | `data/work/`, `data/model/feature_table.parquet`, `data/model/feature_list.csv` |
| 3 | `04_evaluation.ipynb` | The adoption rates per class for the app, the final test against five benchmarks (from its recorded predictions), the charts for the slides | `data/model/`, `data/evaluation/`, `reference/` | `results/hit_rates_by_class.csv`, `../docs/figures/` |
| 4 | `03_final_model.ipynb` | Fits the final model on the reference dates 2019 to 2024, ranks today's buildings, builds the facts of the buildings built this year and the signal of this year's first PV systems nearby, explains each prediction, writes the app's data file | `data/model/`, `data/work/`, `results/`, `../tests/check_data.py` | `../data/solarfinder.parquet`, `data/model/reasons_cache/` |

Notebook 04 runs before notebook 03 because notebook 03 reads the adoption rates per class that notebook 04 measures. The numbers
follow the story (the model, then its evaluation), the order of running follows the files.

The executed notebooks in the repository show every output, so they can be read without the data.

Notebook 01 needs the command-line program `unzip` for the Sonnendach archive (packed with Deflate64, which Python's
`zipfile` cannot read). macOS and Linux include it; on Windows, run the notebooks in WSL.

## Data folders

Everything under `data/` stays out of the repository (`.gitignore`): it is too large for GitHub (3.4 GB of downloads,
8 GB unpacked), and several tables hold one row per building. The project's own raw files are not published either; a
reader gets the data with a new download (see below).

| Folder | Content |
|---|---|
| `data/raw/<source>/<date>/` | the files as published, one folder per source (q01 to q24, named as in the project) and retrieval date |
| `data/unpacked/<source>/<date>/` | the archives, unpacked unchanged |
| `data/work/core/`, `data/work/surroundings/`, `data/work/by_date/` | intermediate tables of notebook 02: the core sources and the links between them, the surroundings, the features per reference date |
| `data/model/` | the feature table and the feature list (notebook 02); the building facts, the further metadata the app shows and the project run's ranking of 31 Dec 2025, prepared from the project run (inputs of notebook 03; the ranking only for a comparison); `reasons_cache/`, the reasons per building, written and read by notebook 03 |
| `data/evaluation/` | the predictions recorded in the final test and its repetition, and the area estimates (notebook 04), prepared from the project run |

Two folders are in the repository:

- `reference/` holds what the notebooks check their results against: `raw_files.csv` (size and sha256 of each of the 76 raw
  files, notebook 01), `feature_table_columns.csv` (a fingerprint of each column of the feature table, notebook 02),
  `column_names.csv` (the English name of each column next to its German name in the project run; for the frozen results of
  the final test also each file name and text value), `adoption_rates_project.csv` (the adoption rates per class the project
  measured), the frozen results of the final test and its repetition (`final_test_measures_2025.csv`,
  `final_test_top_of_list_2025.csv`, `final_test_ranges_2025.csv`, `final_test_expected_vs_actual_2025.csv` and
  `final_test_area_estimates_2025.csv`: the project's files `wiederholung_2025_*_v4.csv` with English file names, column names
  and text values, the numbers unchanged; notebook 04) and `expected_app_situation_2025.csv` (the expected against the actual
  installations of 2025 in the app's situation, written down after the project run of 3 Dec 2026, to six decimals on 4 Dec;
  notebook 04, section 8).
- `results/hit_rates_by_class.csv`: the adoption rates per class (the share of a class's buildings that got a first PV system in
  the outcome year, from any installer), written by notebook 04 and read by notebook 03, which reads it by this name from before
  the term "adoption rate". One row per view (fresh, one year old), outcome year, building type, class and group (all buildings
  of the class, its new builds, its other buildings), with counts only; no building. Notebook 03 uses the one-year-old view.

Notebooks 01 and 02 take their paths from environment variables: `SOLARFINDER_RAW`, `SOLARFINDER_UNPACKED`,
`SOLARFINDER_WORK` and `SOLARFINDER_MODEL`. The project ran them with these pointing to its own folders. Notebook 03 reads
five tables of notebook 02 from `SOLARFINDER_WORK` as well (default `data/work/`). Notebooks 03 and 04 always read
`data/model/` and `data/evaluation/` in this folder.

## Reproducing the project's results

With the files of the project's retrieval (18 November 2026) in `data/raw/`, notebook 01 reports all 76 files as identical,
and notebook 02 rebuilds the feature table exactly: its last cell compares every column of the rows 2019 to 2024 with the
project run and prints `ALL CHECKS PASSED`. Notebook 04 fits the app's model again and gets exactly the predictions recorded
in the final test; it checks every result against the frozen results in `reference/`. Notebook 03 checks the fingerprints of
its inputs, that every lead has its reasons and that the data file meets the app's data contract.

A new download (`DOWNLOAD = True` in notebook 01) gives a newer state of the data, because the publishers update most
sources, some daily. Notebook 02 then no longer rebuilds the project's table: its comparisons with the project run report
differences, and a publisher's change of format may need changes in the code (see "Update for a new year" in the
repository's README).

**The final test.** Until 1 December 2026 the project did not look at the PV systems commissioned from 1 January 2025, nor at
the Energie Reporter's states from that day on. The final test ran once, on that day: the predictions of the app's model for
the buildings of 31 December 2024 were written down and fingerprinted before the PV systems of 2025 were read. Since then the
lock is lifted for the final model and the app (decision E-053): notebook 02 reads every year the sources publish, and the
split by years exists only in notebook 04, which fits each model on the reference dates before the year it predicts and
recomputes the final test without changing it. Only its check of the expected numbers in the app's situation (section 8) uses
adoption rates measured anew from the feature table; section 10 reports when they change. The PV systems of 2026 serve no model as a
test, because the year is only partly reported.

**Run time and disk** (Mac with Apple M4 Pro, 14 cores, 24 GB memory, SSD): notebook 01 takes seconds when the files are already
unpacked and a few minutes otherwise (a new download about five more minutes); the unpacked files take about 8 GB, and
before unpacking an archive it checks that twice the size of the files still to unpack is free. Notebook 02 takes about
three minutes and up to 8 GB of memory, notebook 04 about five minutes. Notebook 03 takes about two hours the first time,
almost all of it for the reasons per building (12 processes). It keeps them in `data/model/reasons_cache/`, one file per block
of 1'000 leads in the order of the building number, and computes a block again only when its leads or their predictions
change; a second run with the same predictions takes about two minutes. New leads shift the blocks after them, so they cost
nearly a full run. For the version with the new builds of 2026 the project filled the cache beforehand with the reasons of
its previous run for the unchanged leads; notebook 03 then computed the 11 blocks that hold new builds, in ten minutes.

## What the notebooks take over from the project run

Notebook 03 computes the model, the ranking, the classes, the expected numbers and the reasons per building itself. The facts
per building that the app shows (register, roof, heating, tariff, flags), the area ranges and some further facts (parcel
rates, typical system sizes, election results, planned buildings, tariffs, area outlines, the figures of the final test the app
quotes, and the dates `facts_as_of` and `pv_register_as_of`) come from the project run's scripts, which are not in this
repository; notebook 03 lists them in its first cell and checks their fingerprints. The project prepared the facts for its
ranking of 31 Dec 2025: the residential buildings of the register of 18 Nov 2026 built up to 2025, with their PV status of
12 Nov 2026. Notebook 03 builds the facts of the buildings built in 2026 itself, from the tables of notebook 02 with the
rules of the project's scripts; it first checks each rule against the facts of the buildings already there (section 3.1,
decision E-054).

Notebook 04 fits the app's model itself. The benchmarks were fitted again on 3 December 2026 from the same reference dates
and measured on 2025 a second time; notebook 04 reads their recorded predictions and the area estimates from
`data/evaluation/`.
