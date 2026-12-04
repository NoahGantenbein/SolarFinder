# Notebooks: the pipeline behind the app

Four notebooks rebuild the app's data file `../data/solarfinder.parquet` from open data. The executed notebooks in the
repository show every output, so they can be read without the data.

## How to run

1. Make an environment with Python 3.12 and `requirements.txt` from this folder (its first lines show how).
2. Notebook 01 needs the program `unzip` for the Sonnendach archive (Deflate64, which Python's `zipfile` cannot read).
   macOS and Linux include it. On Windows, use WSL.
3. Start Jupyter in this folder, because every path is relative to it. Run each notebook from top to bottom, in this order:

| Step | Notebook | What it does | Reads | Writes |
|---|---|---|---|---|
| 1 | `01_raw_data_retrieval.ipynb` | Lists the 21 open data sources, checks the 76 raw files against their recorded fingerprints (or downloads them again), unpacks the archives | `data/raw/`, `reference/` | `data/unpacked/`, and `data/raw/` only when downloading |
| 2 | `02_feature_engineering.ipynb` | Cleans and links the sources over the building, builds the target and the 55 features at each reference date (31 Dec 2019 to 2024) and for today's stock, checks the table against the project run | `data/raw/`, `data/unpacked/`, `reference/` | `data/work/`, `data/model/feature_table.parquet`, `data/model/feature_list.csv` |
| 3 | `04_evaluation.ipynb` | Fits the app's model again on the reference dates before each test year, measures the adoption rates per class for the app, recomputes the final test against five benchmarks and the area estimate, checks the rate per building within its class, draws the charts for the slides | `data/model/`, `data/evaluation/`, `reference/` | `results/hit_rates_by_class.csv`, `../docs/figures/` |
| 4 | `03_final_model.ipynb` | Fits the final model on the reference dates 2019 to 2024, ranks today's buildings, adds the adoption rates, the facts of the buildings built in 2026, this year's first PV systems nearby and the reasons per building, writes the app's data file and checks its data contract | `data/model/`, `data/work/`, `results/`, `../tests/check_data.py` | `../data/solarfinder.parquet`, `data/model/reasons_cache/` |

**Why 04 runs before 03.** Notebook 03 reads the adoption rates per class that notebook 04 measures. The numbers of the
notebooks follow the story (the model, then its evaluation). The order of running follows the files.

**Other folders.** Environment variables point the notebooks to other folders without changing the code:

| Variable | Default | Used by |
|---|---|---|
| `SOLARFINDER_RAW` | `data/raw` | 01, 02 |
| `SOLARFINDER_UNPACKED` | `data/unpacked` | 01, 02 |
| `SOLARFINDER_WORK` | `data/work` | 02, 03 |
| `SOLARFINDER_MODEL` | `data/model` | 02 only. Notebooks 03 and 04 always read `data/model/` in this folder |
| `SOLARFINDER_APP_FILE` | `../data/solarfinder.parquet` | 03, the data file it writes |
| `SOLARFINDER_FIG_DIR` | `../docs/figures` | 04, the charts it writes |

The unpacked folder must hold an unpack of exactly the archives in `data/raw/`. If it holds an older or a filtered unpack
of the same retrieval date, notebook 01 stops with an error that names the archive. Then point `SOLARFINDER_UNPACKED` to an
empty folder.

## Data folders

Everything under `data/` stays out of the repository (`.gitignore`). It is too large for GitHub (3.4 GB of downloads,
8.2 GB unpacked, 0.8 GB of intermediate tables), and several tables hold one row per building. A reader gets the data with
a new download (see below).

| Folder | Content |
|---|---|
| `data/raw/<source>/<date>/` | the files as published, one folder per source (q01 to q24, named as in the project) and retrieval date |
| `data/unpacked/<source>/<date>/` | the archives, unpacked unchanged |
| `data/work/core/`, `data/work/surroundings/`, `data/work/by_date/` | the intermediate tables of notebook 02: the core sources and their links, the surroundings, the features per reference date |
| `data/model/` | the feature table and the feature list (notebook 02). The inputs of notebook 03 prepared from the project run: the facts per building, the further metadata the app shows and the project run's ranking of 31 Dec 2025 (only for a comparison). `reasons_cache/` with the reasons per building (notebook 03) |
| `data/evaluation/` | the predictions recorded in the final test and its repetition, and the area estimates, prepared from the project run (notebook 04) |

Two folders are in the repository:

- `reference/` holds what the notebooks check against: the size and sha256 of each raw file (`raw_files.csv`, notebook
  01), a fingerprint of each column of the feature table (`feature_table_columns.csv`, notebook 02), and for notebook 04 the
  project's adoption rates, the frozen results of the final test (`final_test_*_2025.csv`) and the expected numbers in the
  app's situation. `column_names.csv` gives each column's English name next to its German name in the project run.
- `results/hit_rates_by_class.csv` holds the adoption rates per class: the share of a class's buildings that got a first
  PV system in the outcome year. Notebook 04 writes it and notebook 03 reads its one-year-old view. The name is from before
  the term "adoption rate" (decision E-056). Its 170 rows hold counts per view, outcome year, building type, class and group,
  and no single building.

## Run time

Measured on a Mac with Apple M4 Pro (14 cores, 24 GB memory, SSD) on 4 Dec 2026.

- **01:** a few seconds when the files are already unpacked. Unpacking all 124 files (8.2 GB) took about half a minute.
  A new download adds about five minutes. Before unpacking an archive, the notebook checks that twice the size of the files
  still to unpack is free on the disk.
- **02:** about three minutes, with up to about 8 GB of memory (measured on 3 Dec 2026).
- **04:** about five minutes, most of it for the four model fits.
- **03:** about two minutes when the reasons per building are in the cache. Without the cache it takes about two hours,
  almost all of it for the reasons (SHAP values in 12 processes). The cache keeps one file per block of 1'000 leads in the
  order of the building number. A block is computed again only when its key changes: its leads, their model rows and
  predictions, the comparison buildings or the versions of shap and scikit-learn. New leads shift the blocks after them, so
  they cost nearly a full run.

## Reproducing the project's results

With the files of the project's retrieval (18 November 2026) in `data/raw/`, every notebook ends with its own checks:

- **01** reports all 76 raw files as identical to the recorded fingerprints.
- **02** rebuilds the feature table exactly. Its last cell compares every column of the rows 2019 to 2024 with the project
  run and prints `ALL CHECKS PASSED`.
- **04** fits the app's model again and gets exactly the predictions recorded in the final test. Section 10 compares every
  result with `reference/` and prints `ALL CHECKS PASSED`.
- **03** checks the fingerprints of its inputs, that every lead has its reasons and that the data file meets the app's data
  contract, and prints `ALL CHECKS PASSED`. On 4 Dec 2026 the file it wrote matched the repository's data file in columns,
  types, values and metadata. Only the time of writing (`generated`) differed.

A new download (`DOWNLOAD = True` in notebook 01) gives a newer state of the data, because the publishers update most
sources, some daily. Notebook 02 then no longer rebuilds the project's table, and its comparisons report the differences.
A publisher's change of format may need changes in the code (see "Update for a new year" in the repository's README).

**The final test.** It ran once, on 1 December 2026. The predictions for the buildings of 31 December 2024 were
fingerprinted before the PV systems of 2025 were read. Since then all years are open for the final model and the app
(decision E-053). Notebook 04 recomputes the final test without changing it, with each model fitted on the reference
dates before the year it predicts. The PV systems of 2026 serve no model as a test, because the year is only partly
reported.

## What comes from the project run

Notebook 03 computes the model, the ranking, the classes, the expected numbers and the reasons per building itself. It
takes over the facts per building that the app shows (register, roof, heating, tariff, flags), the area ranges and further
facts the app quotes. The project run's scripts, which are not in this repository, prepared them for the buildings built
up to 2025. Notebook 03 checks their fingerprints and builds the facts of the buildings built in 2026 itself, with the same
rules (section 3.1, decision E-054). Notebook 04 fits the app's model itself and reads the recorded predictions of the five
benchmarks and the area estimates from `data/evaluation/`.
