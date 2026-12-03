# Notebooks: the pipeline behind the app

Run in this order, in an environment built from `requirements.txt` in this folder (Python 3.12):

| Notebook | What it does |
|---|---|
| `01_raw_data_retrieval.ipynb` | Downloads the open data, or checks files already there against their recorded fingerprints |
| `02_feature_engineering.ipynb` | Cleans, joins and prepares the data; builds the features at each reference date |
| `03_final_model.ipynb` | Fits the final model, ranks today's buildings and writes `../data/solarfinder.parquet` for the app |
| `04_evaluation.ipynb` | Final test, benchmarks and the charts for the slides (saved to `../docs/figures/`) |

Notebooks 01 and 02 write their intermediate files to `notebooks/data/`, and notebooks 03 and 04 read from there (not in the
repository: too large, and one row per building). The executed notebooks in the repository show every output, so they can be
read without the data.

Notebook 03 fits the model on the reference dates 2019 to 2024, predicts for 31 December 2025, computes ranks, classes and
hit rates, and writes the data file. It reads the feature table and the building facts from `data/model/`, prepared from the
project run, and checks that its predictions, ranks, classes and hit rates are the same as in that run. Facts, reasons, area
ranges, the figures of the final test and some further facts come from the project run's scripts, which are not in this
repository; the notebook lists them in its first cell.

Notebook 04 does not refit anything. The final test ran once, on 1 December 2026: the predictions of the app's model for the
buildings of 31 December 2024 were written down and fingerprinted before the installations of 2025 were read. The benchmarks
were fitted again on 3 December 2026 from the same reference dates and measured on 2025 a second time. Notebook 04 reads these
recorded predictions, the installations of 2025 and the area estimates from `data/evaluation/`, prepared from the
project run, and checks every result against the frozen results of that run in `reference/` (aggregates only, German column
names as written then). Its charts and their numbers go to `../docs/figures/`.

> **Status (3 Dec 2026):** `03_final_model.ipynb` and `04_evaluation.ipynb` are in place. Notebooks 01 and 02 follow.
