# Notebooks: the pipeline behind the app

Run in this order, from this folder, in an environment built from `requirements.txt` in this folder (Python 3.12):

| Notebook | What it does | Reads | Writes |
|---|---|---|---|
| `01_raw_data_retrieval.ipynb` | Lists the 21 open data sources, checks the files against their recorded fingerprints (or downloads them again), unpacks the archives | `data/raw/`, `reference/` | `data/raw/` (only when downloading), `data/unpacked/` |
| `02_feature_engineering.ipynb` | Cleans and types the sources, links them over the building, builds the target and the 55 features at each reference date (31 Dec 2019 to 2025), checks the table against the project run | `data/raw/`, `data/unpacked/`, `reference/` | `data/work/`, `data/model/features_2019_2025.parquet`, `data/model/features.csv` |
| `03_final_model.ipynb` | Fits the final model, ranks today's buildings and writes `../data/solarfinder.parquet` for the app | `data/model/`, `data/evaluation/`, `../tests/check_data.py` | `../data/solarfinder.parquet` |
| `04_evaluation.ipynb` | Final test, benchmarks and the charts for the slides | `data/evaluation/`, `reference/` | `../docs/figures/` |

The executed notebooks in the repository show every output, so they can be read without the data.

Notebook 01 needs the command-line program `unzip` for the Sonnendach archive (packed with Deflate64, which Python's
`zipfile` cannot read). macOS and Linux include it; on Windows, run the notebooks in WSL.

## Data folders

Everything under `data/` stays out of the repository (`.gitignore`): it is too large for GitHub (3.4 GB of downloads,
8 GB unpacked), and several tables hold one row per building. The project's own raw files are not published either; a
reader gets the data with a new download (see below).

| Folder | Content |
|---|---|
| `data/raw/<source>/<date>/` | the files as published, one folder per source (q01 to q24) and retrieval date |
| `data/unpacked/<source>/<date>/` | the archives, unpacked unchanged |
| `data/work/kern/`, `data/work/umfeld/`, `data/work/modell/`, `data/work/modell/heute/` | intermediate tables of notebook 02: core sources and links, surroundings, features per reference date (`heute/`: the dates 2024 and 2025, built after the final test). The folder and table names are the German ones of the project run, so each table can be compared with it |
| `data/model/` | the feature table and the feature list (notebook 02); the building facts and reasons for notebook 03, prepared from the project run |
| `data/evaluation/` | the recorded predictions of the final test and the area estimates for notebooks 03 and 04, prepared from the project run |

`reference/` is in the repository. It holds what the notebooks check their results against: `raw_files.csv` (size and
sha256 of each of the 76 raw files, notebook 01), `features_2019_2025_columns.csv` (a fingerprint of each column of the
feature table, notebook 02) and the frozen results of the final test (notebook 04, German column names as written then).

Notebooks 01 and 02 take their paths from environment variables: `SOLARFINDER_RAW`, `SOLARFINDER_UNPACKED`,
`SOLARFINDER_WORK` and `SOLARFINDER_MODEL`. The project ran them with these pointing to its own folders. A fifth one,
`SOLARFINDER_LOCKED`, must be set in the project folder (see below); leave it unset anywhere else. Notebooks 03 and 04
always read `data/model/` and `data/evaluation/` in this folder.

## Reproducing the project's results

With the files of the project's retrieval (18 November 2026) in `data/raw/`, notebook 01 reports all 76 files as identical,
and notebook 02 rebuilds the feature table exactly (verified in the project folder): its last cell compares every column
with the project run and prints `ALL CHECKS PASSED`. Notebook 03 then checks that its inputs, predictions, ranks, classes
and hit rates are the same as in the project run.

A new download (`DOWNLOAD = True` in notebook 01) gives a newer state of the data, because the publishers update most
sources, some daily. Notebook 02 then no longer rebuilds the project's table: its comparisons with the project run report
differences, and a publisher's change of format may need changes in the code (see "Update for a new year" in the
repository's README). Notebook 04 is not affected: it reads the frozen results of the final test.

**The year 2025 was locked.** Until the final test on 1 December 2026 the project did not look at the PV systems
commissioned from 1 January 2025, nor at the Energie Reporter's states from that day on. It split them off on disk before
anyone read the data and kept them in a separate folder (`SOLARFINDER_LOCKED`); in the project folder the notebooks read
only the visible part of the Energie Reporter. A reader gets the full archives from notebook 01, and notebook 02 makes the
same split in memory. Notebook 02 tests the split on invented rows in a cell of its own (each rule, the row order, and that
the two parts put together and split again give both parts back). Before the final test, the project's split checked on the
real register that both parts together hold every row of the original and that the visible part holds no date from 2025; on
3 December 2026 the split in memory was compared with the split files, row for row. Not run: notebook 02 on the full
archives of the PV register and the Energie Reporter, because the project never opened those archives. If the files found
are the split parts of the project folder, notebook 02 stops and asks for `SOLARFINDER_LOCKED`.

**Run time and disk** (Mac with Apple M4 Pro, 24 GB memory, SSD): notebook 01 takes seconds when the files are already
unpacked and a few minutes otherwise (a new download about five more minutes); the unpacked files take about 8 GB, and
before unpacking an archive it checks that twice the size of the files still to unpack is free. Notebook 02 takes about
three minutes and up to 8 GB of memory; notebooks 03 and 04 take a few minutes each.

## What the notebooks take over from the project run

Notebook 03 reads the feature table from notebook 02. The facts per building that the app shows (register, roof,
heating, tariff, flags), the reasons per building (SHAP values, about an hour of computing), the area ranges and some further
facts come from the project run's scripts, which are not in this repository; notebook 03 lists them in its first cell and
checks their fingerprints.

Notebook 04 does not refit anything. The final test ran once, on 1 December 2026: the predictions of the app's model for the
buildings of 31 December 2024 were written down and fingerprinted before the PV systems of 2025 were read. The benchmarks
were fitted again on 3 December 2026 from the same reference dates and measured on 2025 a second time. Notebook 04 reads
these recorded predictions, the PV systems of 2025 and the area estimates from `data/evaluation/`, and checks every
result against the frozen results in `reference/`. Its charts and their numbers go to `../docs/figures/`.
